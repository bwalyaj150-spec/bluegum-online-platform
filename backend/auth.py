from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from database import SessionLocal
import models
from schemas.user_schema import (
    UserResponse, LoginRequest, TokenResponse,
    StudentLoginRequest
)
from datetime import datetime, timedelta
from jose import jwt, JWTError
import os
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "super_secret_fallback_key_change_this_later")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


class TeacherSignupRequest(BaseModel):
    full_name: str
    email: str
    phone_number: str
    nrc_number: str
    school_name: str
    teaching_certificate_number: str
    password: str


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_password_hash(password):
    return pwd_context.hash(password)

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
        
    user = db.query(models.User).filter(models.User.id == int(user_id)).first()
    if user is None or user.is_active is False:
        raise credentials_exception
    return user

@router.post("/register/teacher", response_model=UserResponse)
def register_teacher(request: TeacherSignupRequest, db: Session = Depends(get_db)):
    full_name = request.full_name.strip()
    email = request.email.strip().lower()
    phone = request.phone_number.strip()
    nrc = request.nrc_number.strip()
    school = request.school_name.strip()
    tcz = request.teaching_certificate_number.strip()

    if not all([full_name, email, phone, nrc, school, tcz, request.password]):
        raise HTTPException(status_code=400, detail="All fields are required")
    if "@" not in email:
        raise HTTPException(status_code=400, detail="Enter a valid email address")
    if len(request.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    if db.query(models.User).filter(func.lower(models.User.email) == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    if db.query(models.TeacherProfile).filter(models.TeacherProfile.nrc_number == nrc).first():
        raise HTTPException(status_code=400, detail="This NRC number is already registered")
    if db.query(models.TeacherProfile).filter(models.TeacherProfile.teaching_certificate_number == tcz).first():
        raise HTTPException(status_code=400, detail="This TCZ number is already registered")

    new_user = models.User(
        email=email,
        password_hash=get_password_hash(request.password),
        role="teacher"
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Saved as "pending" so the administrator part can be added later.
    # For now, teachers can log in straight after registering.
    new_teacher_profile = models.TeacherProfile(
        user_id=new_user.id,
        full_name=full_name,
        phone_number=phone,
        nrc_number=nrc,
        teaching_certificate_number=tcz,
        school_name=school,
        is_verified=False,
        approval_status="pending"
    )
    db.add(new_teacher_profile)
    db.commit()

    return {
        "id": new_user.id,
        "email": new_user.email,
        "role": new_user.role,
        "message": "Registration successful! You can now log in."
    }

@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    email = request.email.strip().lower()
    user = db.query(models.User).filter(func.lower(models.User.email) == email).first()
    
    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    if user.is_active is False:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is disabled.")
        
    access_token = create_access_token(data={"sub": str(user.id), "role": user.role})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": user.role,
        "message": "Login successful!"
    }

@router.post("/login/student", response_model=TokenResponse)
def login_student(request: StudentLoginRequest, db: Session = Depends(get_db)):
    student_number = request.student_number.strip().upper()
    fake_email = f"{student_number}@student.local"
    user = db.query(models.User).filter(models.User.email == fake_email).first()
    
    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect Student Number or password"
        )
        
    access_token = create_access_token(data={"sub": str(user.id), "role": user.role})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": user.role,
        "message": "Student login successful!"
    }