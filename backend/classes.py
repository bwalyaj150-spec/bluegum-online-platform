from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import random
import string
from database import SessionLocal
import models
from schemas.user_schema import ClassCreateRequest, ClassResponse, NewStudentRequest, NewStudentResponse
from auth import get_current_user
from auth import get_password_hash
import datetime

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def generate_class_code(subject, grade):
    prefix = subject[:2].upper() + grade
    random_digits = ''.join(random.choices(string.digits, k=4))
    return f"{prefix}-{random_digits}"

@router.post("/classes/create", response_model=ClassResponse)
def create_class(
    request: ClassCreateRequest, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can create classes.")

    new_code = generate_class_code(request.subject, request.grade)

    new_class = models.Class(
        name=request.name,
        subject=request.subject,
        grade=request.grade,
        class_code=new_code,
        teacher_id=current_user.id
    )
    db.add(new_class)
    db.commit()
    db.refresh(new_class)

    return {
        "id": new_class.id,
        "name": new_class.name,
        "subject": new_class.subject,
        "grade": new_class.grade,
        "class_code": new_class.class_code,
        "message": "Class created successfully!"
    }

@router.post("/classes/{class_id}/add-student", response_model=NewStudentResponse)
def add_new_student(
    class_id: int,
    request: NewStudentRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # 1. Check if the class exists
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")

    # 2. Ensure the teacher owns this class
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only add students to your own classes")

    # 3. Generate Sequential Student Number (e.g., STU-2026-000001)
    current_year = datetime.datetime.now().year
    student_count = db.query(models.StudentProfile).count() + 1
    student_number = f"STU-{current_year}-{student_count:06d}"

    # 4. Generate a temporary password
    temp_password = f"Temp-{student_number[-4:]}"
    hashed_password = get_password_hash(temp_password)

    # 5. Create the User account (using Student Number as a fake email for login purposes)
    new_user = models.User(
        email=f"{student_number}@student.local",
        password_hash=hashed_password,
        role="student"
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # 6. Create the Student Profile
    new_student = models.StudentProfile(
        user_id=new_user.id,
        student_number=student_number,
        full_name=request.full_name,
        gender=request.gender,
        phone_number=request.phone_number
    )
    db.add(new_student)
    db.commit()
    db.refresh(new_student)

    # 7. Enroll the student in the class
    new_enrolment = models.ClassEnrolment(
        class_id=class_obj.id,
        student_profile_id=new_student.id
    )
    db.add(new_enrolment)
    db.commit()

    return {
        "student_number": student_number,
        "temporary_password": temp_password,
        "full_name": new_student.full_name,
        "class_name": class_obj.name,
        "message": "Student registered and added to class successfully!"
    }