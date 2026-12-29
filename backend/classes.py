from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import random
import re
import string
import uuid
from database import SessionLocal
import models
from schemas.user_schema import (
    ClassCreateRequest, ClassResponse, 
    NewStudentRequest, NewStudentResponse, 
    AddExistingStudentRequest, AddExistingStudentResponse,
    ClassRegisterResponse, TopicCreateRequest, TopicResponse,
    StartLiveRequest, StartLiveResponse
)
from auth import get_current_user
from auth import get_password_hash
from student_utils import generate_student_number, generate_temp_password

import os
import shutil
from fastapi import File, UploadFile, Form

router = APIRouter()

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".doc", ".docx"}

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def generate_class_code(db: Session, subject, grade):
    prefix = subject[:2].upper() + grade
    for _ in range(50):
        random_digits = ''.join(random.choices(string.digits, k=4))
        code = f"{prefix}-{random_digits}"
        if not db.query(models.Class).filter(models.Class.class_code == code).first():
            return code
    # Very unlikely: fall back to longer codes
    return f"{prefix}-{''.join(random.choices(string.digits, k=8))}"

def generate_live_code(db: Session):
    for _ in range(50):
        code = f"LIVE-{random.randint(1000, 9999)}"
        if not db.query(models.LiveSession).filter(models.LiveSession.live_code == code).first():
            return code
    return f"LIVE-{random.randint(100000, 999999)}"

def make_safe_filename(original_name: str) -> str:
    """Removes spaces/odd characters and adds a unique prefix so files never overwrite each other."""
    base = os.path.basename(original_name or "file")
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return f"{uuid.uuid4().hex[:8]}_{base}"

@router.post("/classes/create", response_model=ClassResponse)
def create_class(
    request: ClassCreateRequest, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can create classes.")

    new_code = generate_class_code(db, request.subject, request.grade)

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

    # 3. Generate the next student number and a random temporary password
    student_number = generate_student_number(db)
    temp_password = generate_temp_password()
    hashed_password = get_password_hash(temp_password)

    # 4. Create the User account (using Student Number as a fake email for login purposes)
    new_user = models.User(
        email=f"{student_number}@student.local",
        password_hash=hashed_password,
        role="student"
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # 5. Create the Student Profile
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

    # 6. Enroll the student in the class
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

@router.post("/classes/{class_id}/add-existing-student", response_model=AddExistingStudentResponse)
def add_existing_student(
    class_id: int,
    request: AddExistingStudentRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # 1. Check if the class exists and belongs to the teacher
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only add students to your own classes")

    # 2. Find the student by Student Number (only students already in the system)
    student_number = request.student_number.strip().upper()
    if not student_number:
        raise HTTPException(status_code=400, detail="Please enter a Student Number")

    student = db.query(models.StudentProfile).filter(models.StudentProfile.student_number == student_number).first()
    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found. Check the Student Number, or use Register New Student first."
        )

    # 3. Check if the student is already enrolled in this class
    existing_enrolment = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_obj.id,
        models.ClassEnrolment.student_profile_id == student.id
    ).first()
    
    if existing_enrolment:
        raise HTTPException(status_code=400, detail="Student is already in this class")

    # 4. Enroll the student
    new_enrolment = models.ClassEnrolment(
        class_id=class_obj.id,
        student_profile_id=student.id
    )
    db.add(new_enrolment)
    db.commit()

    return {
        "student_number": student.student_number,
        "full_name": student.full_name,
        "class_name": class_obj.name,
        "message": "Existing student added to class successfully!"
    }

@router.get("/classes/{class_id}/register", response_model=ClassRegisterResponse)
def view_class_register(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # 1. Check if class exists and belongs to teacher
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only view your own classes")

    # 2. Query the students enrolled in this class
    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_obj.id
    ).all()

    # 3. Extract and format the student data
    students_list = []
    for enrolment in enrolments:
        student = enrolment.student
        students_list.append({
            "student_number": student.student_number,
            "full_name": student.full_name
        })

    # Sort alphabetically by full_name
    students_list.sort(key=lambda x: x["full_name"])

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "total_students": len(students_list),
        "students": students_list
    }

@router.post("/classes/{class_id}/topics", response_model=TopicResponse)
def create_topic(
    class_id: int,
    title: str = Form(...),
    notes_content: str = Form(None),
    file: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # 1. Check if class belongs to teacher
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj or class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    # 2. Handle the file upload
    file_path = None
    if file and file.filename:
        extension = os.path.splitext(file.filename)[1].lower()
        if extension not in ALLOWED_UPLOAD_EXTENSIONS:
            raise HTTPException(status_code=400, detail="Only PDF, DOC and DOCX files are allowed")

        os.makedirs("uploads", exist_ok=True)
        safe_name = make_safe_filename(file.filename)
        file_location = f"uploads/{safe_name}"

        # Save the file to the server
        with open(file_location, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Save the file path to the database
        file_path = file_location

    # 3. Create the topic
    new_topic = models.Topic(
        class_id=class_obj.id,
        title=title,
        notes_content=notes_content,
        file_path=file_path
    )
    db.add(new_topic)
    db.commit()
    db.refresh(new_topic)

    # MODULE 4 HOOK — notify students
    from notifications import notify_note_uploaded
    notify_note_uploaded(db, new_topic)

    return {
        "id": new_topic.id,
        "title": new_topic.title,
        "notes_content": new_topic.notes_content,
        "file_path": new_topic.file_path,
        "message": "Topic created successfully!"
    }

@router.get("/teacher/my-classes")
def get_teacher_classes(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can view their classes")

    classes = db.query(models.Class).filter(models.Class.teacher_id == current_user.id).all()
    
    return {
        "total_classes": len(classes),
        "classes": classes
    }

@router.post("/classes/{class_id}/start-live", response_model=StartLiveResponse)
def start_live_session(
    class_id: int,
    request: StartLiveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj or class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to start this class")

    live_code = generate_live_code(db)

    new_session = models.LiveSession(
        class_id=class_obj.id,
        topic_id=request.topic_id,
        live_code=live_code,
        is_active=True
    )
    db.add(new_session)
    db.commit()
    db.refresh(new_session)

    # MODULE 4 HOOK — notify students
    from notifications import notify_live_class_started
    notify_live_class_started(db, new_session)

    return {
        "live_code": live_code,
        "message": "Live session started successfully! Share this code with your students."
    }