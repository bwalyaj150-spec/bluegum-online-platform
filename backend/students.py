from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import SessionLocal
import models
from schemas.user_schema import ClassResponse, TopicListResponse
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

@router.get("/student/classes/{class_id}/topics", response_model=TopicListResponse)
def get_class_topics(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can access this endpoint")

    student_profile = db.query(models.StudentProfile).filter(models.StudentProfile.user_id == current_user.id).first()
    
    # Check if the student is enrolled in this class
    enrolment = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_id,
        models.ClassEnrolment.student_profile_id == student_profile.id
    ).first()

    if not enrolment:
        raise HTTPException(status_code=403, detail="You are not enrolled in this class")

    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    topics = db.query(models.Topic).filter(models.Topic.class_id == class_id).all()

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "total_topics": len(topics),
        "topics": topics
    }