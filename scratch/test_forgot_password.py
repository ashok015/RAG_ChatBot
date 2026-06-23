import os
import sys
import json
import urllib.request
import urllib.error
from pymongo import MongoClient

# Add root directory to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.config import MONGODB_URI

def make_request(url, data):
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST'
    )
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        print(f"HTTP Error {e.code}: {e.read().decode('utf-8')}")
        sys.exit(1)
    except Exception as e:
        print(f"Connection Error: {e}")
        sys.exit(1)

def main():
    print("Starting password reset integration test...")
    
    # 1. Connect to MongoDB
    client = MongoClient(MONGODB_URI)
    db = client.get_default_database()
    users_col = db["users"]
    
    email = "testuser@example.com"
    
    # 2. Call forgot-password endpoint to generate a code
    print("Sending forgot-password request...")
    status, res = make_request("http://localhost:8000/auth/forgot-password", {"email": email})
    assert status == 200, "Forgot password failed"
    print("Forgot password request succeeded.")
    
    # 3. Retrieve the generated code from database
    user = users_col.find_one({"email": email})
    assert user is not None, "User not found in DB"
    code = user.get("reset_code")
    assert code is not None, "Reset code was not saved in DB"
    print(f"Retrieved reset code from DB: {code}")
    
    # 4. Reset the password
    print("Sending reset-password request...")
    status, res = make_request("http://localhost:8000/auth/reset-password", {
        "email": email,
        "code": code,
        "new_password": "NewPassword123"
    })
    assert status == 200, "Reset password failed"
    print("Reset password request succeeded.")
    
    # 5. Verify we can login with the new password
    print("Verifying login with new password...")
    status, res = make_request("http://localhost:8000/auth/login", {
        "email": email,
        "password": "NewPassword123"
    })
    assert status == 200, "Login failed"
    print("Login succeeded with new password! Test passed successfully.")

if __name__ == "__main__":
    main()
