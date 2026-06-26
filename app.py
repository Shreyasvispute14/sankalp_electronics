# app.py
from flask import Flask, render_template, request, redirect, url_for, session, make_response
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session
from config import db 
from firebase_admin import firestore

app = Flask(__name__)
app.secret_key = 'sankalp_super_secret_key_2026' 
@app.route('/sitemap.xml', methods=['GET'])
def sitemap():
    # 1. Define your static public pages
    pages = [
        {"url": url_for('home', _external=True)},
        {"url": url_for('book_service', _external=True)}
    ]
    
    # 2. Fetch all products to create dynamic URLs
    products_ref = db.collection('products').stream()
    dynamic_urls = []
    for doc in products_ref:
        url = url_for('product_detail', product_id=doc.id, _external=True)
        dynamic_urls.append({"url": url})
        
    # 3. Render the XML template
    sitemap_xml = render_template(
        'sitemap.xml', 
        pages=pages, 
        dynamic_urls=dynamic_urls, 
        date=datetime.today().strftime('%Y-%m-%d')
    )
    
    # 4. Tell the browser/Google that this is an XML file, not a standard webpage
    response = make_response(sitemap_xml)
    response.headers["Content-Type"] = "application/xml"
    return response
@app.route('/')
def home():
    products_ref = db.collection('products')
    docs = products_ref.stream()
    
    products_list = []
    for doc in docs:
        product_data = doc.to_dict()
        product_data['id'] = doc.id
        products_list.append(product_data)
        
    cart_count = len(session.get('cart', []))
    return render_template('index.html', products=products_list, cart_count=cart_count)

@app.route('/add-to-cart/<product_id>', methods=['POST'])
def add_to_cart(product_id):
    if 'cart' not in session:
        session['cart'] = []
    item = {
        'id': product_id,
        'name': request.form.get('name'),
        'price': float(request.form.get('price')),
        'image': request.form.get('image')
    }
    session['cart'].append(item)
    session.modified = True 
    return redirect(url_for('home'))

@app.route('/cart')
def view_cart():
    cart_items = session.get('cart', [])
    total_price = sum(item['price'] for item in cart_items)
    return render_template('cart.html', cart=cart_items, total=total_price)

@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    cart_items = session.get('cart', [])
    if not cart_items:
        return redirect(url_for('home'))
    total_price = sum(item['price'] for item in cart_items)

    if request.method == 'POST':
        order_data = {
            "customer_name": request.form.get('full_name'),
            "phone": request.form.get('phone'),
            "delivery_address": request.form.get('address'),
            "items": cart_items,
            "total_amount": total_price,
            "status": "Order Placed",
            "order_date": firestore.SERVER_TIMESTAMP
        }
        db.collection('orders').add(order_data)
        session.pop('cart', None)
        return render_template('success.html', message="Your order has been placed successfully!")

    return render_template('checkout.html', total=total_price, cart_count=len(cart_items))

@app.route('/service', methods=['GET', 'POST'])
def book_service():
    cart_count = len(session.get('cart', []))
    if request.method == 'POST':
        service_request = {
            "customer_name": request.form.get('customer_name'),
            "phone": request.form.get('phone'),
            "device_model": request.form.get('device_model'),
            "issue_description": request.form.get('issue_description'),
            "preferred_date": request.form.get('preferred_date'),
            "status": "Pending",
            "created_at": firestore.SERVER_TIMESTAMP
        }
        db.collection('services').add(service_request)
        return render_template('service.html', success=True, cart_count=cart_count)
    return render_template('service.html', success=False, cart_count=cart_count)

# --- NEW ADMIN ROUTES BELOW ---
# Add this near your other routes
@app.route('/product/<product_id>')
def product_detail(product_id):
    # Fetch the single product from Firestore
    doc_ref = db.collection('products').document(product_id)
    doc = doc_ref.get()
    
    if doc.exists:
        product_data = doc.to_dict()
        product_data['id'] = doc.id
        cart_count = len(session.get('cart', []))
        return render_template('product_detail.html', product=product_data, cart_count=cart_count)
    else:
        return "Product not found", 404
@app.route('/admin')
def admin_dashboard():
    # 1. Fetch all Orders
    orders_docs = db.collection('orders').order_by('order_date', direction=firestore.Query.DESCENDING).stream()
    orders_list = []
    for doc in orders_docs:
        data = doc.to_dict()
        data['id'] = doc.id
        orders_list.append(data)

    # 2. Fetch all Service Requests
    services_docs = db.collection('services').order_by('created_at', direction=firestore.Query.DESCENDING).stream()
    services_list = []
    for doc in services_docs:
        data = doc.to_dict()
        data['id'] = doc.id
        services_list.append(data)

    return render_template('admin.html', orders=orders_list, services=services_list)

@app.route('/admin/add-product', methods=['POST'])
def admin_add_product():
    # Capture data from the product creation form
    new_product = {
        "name": request.form.get('name'),
        "price": float(request.form.get('price')),
        "description": request.form.get('description'),
        "image_url": request.form.get('image_url'),
        "category": request.form.get('category')
    }
    # Add directly into the products collection
    db.collection('products').add(new_product)
    return redirect(url_for('admin_dashboard'))

if __name__ == '__main__':
    app.run(debug=True)