# config.py
import firebase_admin
from firebase_admin import credentials, firestore

# Load the secret credentials file
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)

# This 'db' object is what we will use to read and write data
db = firestore.client()