"""
Script to make a user an admin
Usage: python make_admin.py <email>
"""
import sys
from pymongo import MongoClient
from dotenv import load_dotenv
import os

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")

if not MONGO_URI:
    print("Error: MONGO_URI not found in environment variables")
    sys.exit(1)

if len(sys.argv) < 2:
    print("Usage: python make_admin.py <user_email>")
    sys.exit(1)

user_email = sys.argv[1]

try:
    # Connect to MongoDB
    client = MongoClient(MONGO_URI)
    db = client["P16-DB"]
    users_collection = db["users"]
    
    # Update user role to admin
    result = users_collection.update_one(
        {"email": user_email},
        {"$set": {"role": "admin"}}
    )
    
    if result.matched_count == 0:
        print(f"❌ User with email '{user_email}' not found")
    elif result.modified_count > 0:
        print(f"✅ Successfully made '{user_email}' an admin")
    else:
        print(f"ℹ️  User '{user_email}' is already an admin")
    
    client.close()
    
except Exception as e:
    print(f"❌ Error: {e}")
    sys.exit(1)
