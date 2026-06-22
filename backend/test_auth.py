import os
import sys
import asyncio
from fastapi.testclient import TestClient
from dotenv import load_dotenv

# Ensure backend directory is in path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.config import MONGODB_URI

# Check for placeholder credentials
if not MONGODB_URI or "<username>" in MONGODB_URI or "cluster0.xxxx" in MONGODB_URI:
    print("\n" + "="*70)
    print("WARNING: MongoDB Atlas placeholder detected in backend/.env!")
    print("Please set your real MONGODB_URI in backend/.env before running tests.")
    print("="*70 + "\n")
    sys.exit(0)

from backend.main import app
from backend.database import users_collection, chats_collection

client = TestClient(app)

# Helper to run async db cleanups in tests
def run_async(coro):
    return asyncio.get_event_loop().run_until_complete(coro)

def test_auth_flow():
    # Setup test credentials
    test_email = "testuser@example.com"
    test_username = "testuser"
    test_password = "SecurePassword123!"

    print("\n--- Starting Auth Flow Verification ---")

    # Clean up previous test users if any
    print("Cleaning up old test data...")
    run_async(users_collection.delete_many({"email": test_email}))
    run_async(chats_collection.delete_many({"user_id": test_email})) # Dummy check

    # 1. Verify signup endpoint
    print("1. Testing POST /auth/signup...")
    signup_payload = {
        "email": test_email,
        "username": test_username,
        "password": test_password
    }
    res_signup = client.post("/auth/signup", json=signup_payload)
    print(f"Signup response: {res_signup.status_code} - {res_signup.json()}")
    assert res_signup.status_code == 201
    assert res_signup.json()["status"] == "success"

    # Try duplicate signup
    print("Testing duplicate signup...")
    res_dup = client.post("/auth/signup", json=signup_payload)
    print(f"Duplicate signup response: {res_dup.status_code} - {res_dup.json()}")
    assert res_dup.status_code == 400

    # 2. Verify login endpoint
    print("2. Testing POST /auth/login...")
    login_payload = {
        "email": test_email,
        "password": test_password
    }
    res_login = client.post("/auth/login", json=login_payload)
    print(f"Login response: {res_login.status_code} - {res_login.json().get('user', {})}")
    assert res_login.status_code == 200
    
    data = res_login.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    token = data["access_token"]
    assert data["user"]["email"] == test_email
    assert data["user"]["username"] == test_username

    # Try invalid password
    res_bad_pw = client.post("/auth/login", json={"email": test_email, "password": "wrongpassword"})
    print(f"Bad password response: {res_bad_pw.status_code} - {res_bad_pw.json()}")
    assert res_bad_pw.status_code == 401

    # 3. Verify protected GET /auth/me route
    print("3. Testing GET /auth/me (authenticated)...")
    headers = {"Authorization": f"Bearer {token}"}
    res_me = client.get("/auth/me", headers=headers)
    print(f"Me response: {res_me.status_code} - {res_me.json()}")
    assert res_me.status_code == 200
    assert res_me.json()["email"] == test_email
    assert res_me.json()["username"] == test_username

    # Testing GET /auth/me (unauthenticated)
    print("Testing GET /auth/me (unauthenticated)...")
    res_me_bad = client.get("/auth/me")
    print(f"Me unauthenticated response: {res_me_bad.status_code} - {res_me_bad.json()}")
    assert res_me_bad.status_code == 401

    # Cleanup after test
    print("Cleaning up test user...")
    run_async(users_collection.delete_many({"email": test_email}))
    print("Auth flow verified successfully!\n")

if __name__ == "__main__":
    test_auth_flow()
