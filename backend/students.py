from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import SessionLocal
import models
from schemas.user_schema import ClassResponse
from auth import get_current_user
from typing import List

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/student/my-classes")
def get_my_classes(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # 1. Ensure the user is a student
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can access this endpoint")

    # 2. Find their profile
    student_profile = db.query(models.StudentProfile).filter(models.StudentProfile.user_id == current_user.id).first()
    if not student_profile:
        raise HTTPException(status_code=404, detail="Student profile not found")

    # 3. Find all enrolments for this student
    enrolments = db.query(models.ClassEnrolment).filter(models.ClassEnrolment.student_profile_id == student_profile.id).all()

    # 4. Build the list of classes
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