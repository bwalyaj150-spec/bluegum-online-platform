from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from database import SessionLocal
import models
from schemas.user_schema import TopicListResponse
from auth import get_current_user, get_password_hash
from student_utils import generate_student_number, generate_temp_password

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------
# NEW: Teacher registers a brand new student into the system
# ---------------------------------------------------------------
class StudentRegisterRequest(BaseModel):
    full_name: str
    gender: str
    phone: str


@router.post("/students/register")
def register_new_student(
    request: StudentRegisterRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # Only teachers can register students
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can register students")

    full_name = request.full_name.strip()
    gender = request.gender.strip()
    phone = request.phone.strip()

    if not full_name or not gender or not phone:
        raise HTTPException(status_code=400, detail="Name, gender and phone number are required")

    # Stop the same person being registered twice.
    # (Brothers and sisters may share a parent's phone, so name + phone are checked together.)
    duplicate = db.query(models.StudentProfile).filter(
        models.StudentProfile.full_name.ilike(full_name),
        models.StudentProfile.phone_number == phone
    ).first()
    if duplicate:
        raise HTTPException(
            status_code=400,
            detail=f"This student is already registered. Student Number: {duplicate.student_number}"
        )

    student_number = generate_student_number(db)
    temp_password = generate_temp_password()

    new_user = models.User(
        email=f"{student_number}@student.local",
        password_hash=get_password_hash(temp_password),
        role="student"
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    profile = models.StudentProfile(
        user_id=new_user.id,
        student_number=student_number,
        full_name=full_name,
        gender=gender,
        phone_number=phone
    )
    db.add(profile)
    db.commit()

    return {
        "student_number": student_number,
        "temporary_password": temp_password,
        "full_name": full_name
    }


# ---------------------------------------------------------------
# EXISTING endpoints (unchanged)
# ---------------------------------------------------------------
@router.get("/student/my-classes")
def get_my_classes(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can access this endpoint")

    student_profile = db.query(models.StudentProfile).filter(models.StudentProfile.user_id == current_user.id).first()
    if not student_profile:
        raise HTTPException(status_code=404, detail="Student profile not found")

    enrolments = db.query(models.ClassEnrolment).filter(models.ClassEnrolment.student_profile_id == student_profile.id).all()

    classes_list = []
    for enrolment in enrolments:
        cls = enrolment.school_class
        teacher_profile = db.query(models.TeacherProfile).filter(models.TeacherProfile.user_id == cls.teacher_id).first()
        
        classes_list.append({
            "id": cls.id,
            "name": cls.name,
            "subject": cls.subject,
            "grade": cls.grade,
            "class_code": cls.class_code,
            "teacher_name": teacher_profile.full_name if teacher_profile else "Unknown Teacher"
        })

    return {
        "student_number": student_profile.student_number,
        "full_name": student_profile.full_name,
        "total_classes": len(classes_list),
        "classes": classes_list
    }

@router.get("/student/classes/{class_id}/topics", response_model=TopicListResponse)
def get_class_topics(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can access this endpoint")

    student_profile = db.query(models.StudentProfile).filter(models.StudentProfile.user_id == current_user.id).first()
    if not student_profile:
        raise HTTPException(status_code=404, detail="Student profile not found")
    
    # Check if the student is enrolled in this class
    enrolment = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_id,
        models.ClassEnrolment.student_profile_id == student_profile.id
    ).first()

    if not enrolment:
        raise HTTPException(status_code=403, detail="You are not enrolled in this class")

    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    topics = db.query(models.Topic).filter(models.Topic.class_id == class_id).all()

    # Build the list of topics manually to avoid validation errors
    topics_list = []
    for t in topics:
        topics_list.append({
            "id": t.id,
            "title": t.title,
            "notes_content": t.notes_content,
            "file_path": t.file_path,
            "message": None
        })

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "total_topics": len(topics),
        "topics": topics_list
    }