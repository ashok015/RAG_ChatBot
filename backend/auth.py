import bcrypt
import jwt
import random
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, EmailStr

from backend.config import JWT_SECRET, JWT_ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES
from backend.database import users_collection

router = APIRouter(prefix="/auth", tags=["auth"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

# Password hashing utilities
def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False

# JWT utilities
def create_access_token(data: dict, expires_delta: timedelta = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return encoded_jwt

# Dependency to secure API endpoints
async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    if not token:
        raise credentials_exception

    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
        
    user = await users_collection.find_one({"email": email})
    if user is None:
        raise credentials_exception
        
    # Standardize string ID for easy frontend usage
    user["id"] = str(user["_id"])
    return user


# Pydantic Schemas
class SignUpRequest(BaseModel):
    email: EmailStr
    username: str
    password: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: str
    email: str
    username: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str
    new_password: str


# Endpoints
@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(request: SignUpRequest):
    # Normalize email to lowercase
    email = request.email.lower().strip()
    
    # Check if user already exists
    existing_user = await users_collection.find_one({"email": email})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email address already exists."
        )

    # Hash the password
    hashed = hash_password(request.password)
    
    new_user = {
        "email": email,
        "username": request.username.strip(),
        "hashed_password": hashed,
        "created_at": datetime.now(timezone.utc)
    }
    
    await users_collection.insert_one(new_user)
    return {"status": "success", "message": "User registered successfully."}


@router.post("/login", response_model=TokenResponse)
async def login(request: LoginRequest):
    email = request.email.lower().strip()
    
    # Fetch user
    user = await users_collection.find_one({"email": email})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )
        
    # Verify password
    if not verify_password(request.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )
        
    # Generate token
    access_token = create_access_token(data={"sub": user["email"]})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": str(user["_id"]),
            "email": user["email"],
            "username": user["username"]
        }
    }


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    return {
        "id": current_user["id"],
        "email": current_user["email"],
        "username": current_user["username"]
    }


@router.post("/forgot-password")
async def forgot_password(request: ForgotPasswordRequest):
    email = request.email.lower().strip()
    user = await users_collection.find_one({"email": email})
    if not user:
        # Avoid user enumeration attacks: return success but don't do anything
        return {"status": "success", "message": "If the email exists, a reset code was generated."}

    # Generate a random 6-digit verification code
    code = f"{random.randint(100000, 999999)}"
    expiry = datetime.now(timezone.utc) + timedelta(minutes=15)
    
    # Save the code and expiry to the user's document
    await users_collection.update_one(
        {"email": email},
        {"$set": {"reset_code": code, "reset_code_expires": expiry}}
    )
    
    # Print the code to the terminal console (acting as simulated email service)
    print("\n" + "="*80)
    print(f" [SECURITY] Password reset code for {email} is: {code}")
    print("="*80 + "\n")
    
    return {"status": "success", "message": "Reset code generated."}


@router.post("/reset-password")
async def reset_password(request: ResetPasswordRequest):
    email = request.email.lower().strip()
    user = await users_collection.find_one({"email": email})
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
        
    # Check if reset code exists and is valid
    saved_code = user.get("reset_code")
    expiry = user.get("reset_code_expires")
    
    # Ensure expiry is timezone-aware
    if expiry and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
        
    if not saved_code or saved_code != request.code.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification code.")
        
    if not expiry or datetime.now(timezone.utc) > expiry:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification code has expired.")
        
    # Update password
    hashed_password = hash_password(request.new_password)
    await users_collection.update_one(
        {"email": email},
        {
            "$set": {"hashed_password": hashed_password},
            "$unset": {"reset_code": "", "reset_code_expires": ""}
        }
    )
    
    return {"status": "success", "message": "Password updated successfully."}

