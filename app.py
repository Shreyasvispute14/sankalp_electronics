import os
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, make_response
from config import db, razorpay_client, RAZORPAY_KEY_ID
from werkzeug.security import generate_password_hash, check_password_hash
from firebase_admin import firestore
from config import db  # Imports initialized Firebase Firestore client

app = Flask(__name__)
# Change this:
# app.secret_key = os.urandom(24)

# To this:
app.secret_key = 'sankalp_electronics_dev_secret_key'

# ==============================================================================
# SECURITY DECORATORS (THE BOUNCERS)
# ==============================================================================

def login_required(f):
    """Restricts access to logged-in customers/users."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to view this page.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """Restricts access strictly to accounts with an 'admin' role."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or session.get('role') != 'admin':
            return "Access Denied: You do not have Super Admin privileges.", 403
        return f(*args, **kwargs)
    return decorated_function


# ==============================================================================
# AUTHENTICATION ROUTES
# ==============================================================================

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        name = request.form.get('name')

        # Check if user already exists
        users_ref = db.collection('users').where('email', '==', email).stream()
        if len(list(users_ref)) > 0:
            return render_template('signup.html', error="Email already exists.")

        # Encrypt the password and save the new user record
        hashed_password = generate_password_hash(password)
        new_user = {
            "name": name,
            "email": email,
            "password": hashed_password,
            "role": "customer"  # Standard signups default to customers
        }
        db.collection('users').add(new_user)
        return redirect(url_for('login'))
        
    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        users_ref = db.collection('users').where('email', '==', email).stream()
        for doc in users_ref:
            user_data = doc.to_dict()
            # Cryptographically verify the typed password against the hash
            if check_password_hash(user_data['password'], password):
                session['user_id'] = doc.id
                session['user_name'] = user_data['name']
                session['role'] = user_data.get('role', 'customer')
                
                if session['role'] == 'admin':
                    return redirect(url_for('admin_dashboard'))
                return redirect(url_for('home'))
                
        return render_template('login.html', error="Invalid email or password.")
        
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


# ==============================================================================
# CUSTOMER FRONTEND ROUTES
# ==============================================================================

@app.route('/')
def home():
    products_ref = db.collection('products').stream()
    products_list = []
    for doc in products_ref:
        p = doc.to_dict()
        p['id'] = doc.id
        products_list.append(p)
        
    cart_count = len(session.get('cart', []))
    return render_template('index.html', products=products_list, cart_count=cart_count)


@app.route('/product/<product_id>')
def product_detail(product_id):
    doc_ref = db.collection('products').document(product_id)
    doc = doc_ref.get()
    
    if doc.exists:
        product_data = doc.to_dict()
        product_data['id'] = doc.id
        cart_count = len(session.get('cart', []))
        return render_template('product_detail.html', product=product_data, cart_count=cart_count)
    else:
        return "Product not found", 404


@app.route('/add-to-cart/<product_id>', methods=['POST'])
def add_to_cart(product_id):
    if 'cart' not in session:
        session['cart'] = []
        
    cart = session['cart']
    cart.append({
        'id': product_id,
        'name': request.form.get('name'),
        'price': float(request.form.get('price', 0)),
        'image_url': request.form.get('image')
    })
    session['cart'] = cart
    session.modified = True  # <--- ADD THIS LINE HERE to force cookie update
    
    return redirect(url_for('home'))


@app.route('/cart')
def cart():
    cart_items = session.get('cart', [])
    total_price = sum(item['price'] for item in cart_items)
    return render_template('cart.html', cart=cart_items, total=total_price, cart_count=len(cart_items))


@app.route('/service')
def book_service():
    cart_count = len(session.get('cart', []))
    return render_template('service.html', cart_count=cart_count)


@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    cart_items = session.get('cart', [])
    if not cart_items:
        return redirect(url_for('home'))
        
    total_price = sum(item['price'] for item in cart_items)

    if request.method == 'POST':
        # 1. Grab transaction attributes returned from Razorpay frontend modal
        payment_id = request.form.get('razorpay_payment_id')
        order_id = request.form.get('razorpay_order_id')
        signature = request.form.get('razorpay_signature')
        
        # Assemble payload dictionary for confirmation validation
        params_dict = {
            'razorpay_order_id': order_id,
            'razorpay_payment_id': payment_id,
            'razorpay_signature': signature
        }
        
        try:
            # 2. Cryptographically verify signature token integrity
            razorpay_client.utility.verify_payment_signature(params_dict)
            
            # 3. Validation passed -> Record successful order data transaction structure
            new_order = {
                "user_id": session.get('user_id'),
                "customer_name": session.get('user_name'),
                "items": cart_items,
                "total_price": total_price,
                "status": "Paid",  # Updated state tracking tag
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "timestamp": firestore.SERVER_TIMESTAMP
            }
            db.collection('orders').add(new_order)
            session.pop('cart', None)  # Erase current session cart storage cleanly
            return render_template('success.html')
            
        except Exception as e:
            # Token signature manipulation or payment processing anomaly triggered
            return f"Payment tampering validation failed: {str(e)}", 400

    # GET Request Processing Context:
    # Generate unique Razorpay order record sequence. 
    # Amount metric tracking expects parameter value strictly measured in Paisa (INR * 100)
    payment_data = {
        "amount": int(total_price * 100),
        "currency": "INR",
        "payment_capture": 1  # Authorize and capture automatically
    }
    
    try:
        razorpay_order = razorpay_client.order.create(data=payment_data)
        razorpay_order_id = razorpay_order['id']
    except Exception as e:
        return f"Error initiating Razorpay tracking instance: {str(e)}", 500

    return render_template(
        'checkout.html', 
        total=total_price, 
        cart_count=len(cart_items),
        razorpay_order_id=razorpay_order_id,
        key_id=RAZORPAY_KEY_ID
    )

@app.route('/my-orders')
@login_required
def my_orders():
    user_id = session['user_id']
    
    # Enforces strict horizontal data isolation: queries match only this user's documents
    orders_ref = db.collection('orders').where('user_id', '==', user_id).stream()
    
    customer_orders = []
    for doc in orders_ref:
        order_data = doc.to_dict()
        order_data['id'] = doc.id
        customer_orders.append(order_data)
        
    cart_count = len(session.get('cart', []))
    return render_template('my_orders.html', orders=customer_orders, cart_count=cart_count)


# ==============================================================================
# PROTECTED ADMIN ROUTES
# ==============================================================================

@app.route('/admin')
@admin_required
def admin_dashboard():
    orders_ref = db.collection('orders').stream()
    services_ref = db.collection('services').stream()
    
    orders_list = [dict(doc.to_dict(), id=doc.id) for doc in orders_ref]
    services_list = [dict(doc.to_dict(), id=doc.id) for doc in services_ref]
    
    return render_template('admin.html', orders=orders_list, services=services_list)


@app.route('/admin/add-product', methods=['POST'])
@admin_required
def admin_add_product():
    product_data = {
        "name": request.form.get('name'),
        "price": float(request.form.get('price', 0)),
        "category": request.form.get('category'),
        "description": request.form.get('description'),
        "image_url": request.form.get('image_url')
    }
    db.collection('products').add(product_data)
    return redirect(url_for('admin_dashboard'))


# ==============================================================================
# AUTOMATED SEARCH ENGINE OPTIMIZATION (SEO)
# ==============================================================================

@app.route('/sitemap.xml', methods=['GET'])
def sitemap():
    # Base URL map array for public-facing static layout routes
    pages = [
        {"url": url_for('home', _external=True)},
        {"url": url_for('book_service', _external=True)}
    ]
    
    # Streams catalog product document entries directly out of the DB to assemble live links
    products_ref = db.collection('products').stream()
    dynamic_urls = []
    for doc in products_ref:
        url = url_for('product_detail', product_id=doc.id, _external=True)
        dynamic_urls.append({"url": url})
        
    sitemap_xml = render_template(
        'sitemap.xml', 
        pages=pages, 
        dynamic_urls=dynamic_urls, 
        date=datetime.today().strftime('%Y-%m-%d')
    )
    
    response = make_response(sitemap_xml)
    response.headers["Content-Type"] = "application/xml"
    return response


if __name__ == '__main__':
    app.run(debug=True)