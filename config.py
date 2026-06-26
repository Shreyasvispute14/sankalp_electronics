# config.py
import firebase_admin
from firebase_admin import credentials, firestore

# Load the secret credentials file
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)

# This 'db' object is what we will use to read and write data
db = firestore.client()
import razorpay

# Paste your Test keys here. 
# (When you go live for real money later, you will swap these for Live keys)
RAZORPAY_KEY_ID = 'rzp_test_T6IFMXNicRoxl8'
RAZORPAY_KEY_SECRET = 'hnX6ruZDZ2KUWtOAKQ2QJoZu'

razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))