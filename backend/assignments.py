import os
import json
from datetime import datetime
from typing import Optional

import cloudinary
import cloudinary.uploader
from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Form
from sqlalchemy.orm import Session

from database import SessionLocal
import models
from auth import get_current_user
from schemas.assignment_schema import (
    AssignmentCreateRequest, AssignmentUpdateRequest, AssignmentResponse,
    AssignmentListResponse, AssignmentSubmissionResponse, SubmissionListResponse,
    MarkSubmissionRequest,
    ExaminationCreateRequest, ExaminationUpdateRequest, ExaminationResponse,
    ExaminationListResponse,
    ExamQuestionCreateRequest, ExamQuestionUpdateRequest, ExamQuestionResponse,
    ExamAttemptResponse, ExamStartResponse, ExamAnswerRequest,
    ExamSubmitRequest, ExamSubmitResponse,
    ExamMarkResponse, ExamAttemptDetailResponse,
    MarkExamResponseRequest, StudentExamResultResponse,
)

router = APIRouter()

# ------------------------------------------------------------
# CLOUDINARY CONFIG (reads env vars from Render / .env)
# ------------------------------------------------------------
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True,
)

ASSIGNMENT_ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt", ".png", ".jpg", ".jpeg"}
SUBMISSION_ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt", ".png", ".jpg", ".jpeg"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ------------------------------------------------------------
# HELPERS
# ------------------------------------------------------------
def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        cleaned = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is not None:
            dt = dt.astimezone(tz=None).replace(tzinfo=None)
        return dt
    except Exception:
        raise HTTPException(status_code=400, detail=f"Invalid date/time format: {value}")


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def _now() -> datetime:
    return datetime.utcnow()


def _upload_to_cloudinary(file: UploadFile, folder: str) -> dict:
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    ext = os.path.splitext(file.filename)[1].lower()
    allowed = ASSIGNMENT_ALLOWED_EXTENSIONS if folder.startswith("assignments") else SUBMISSION_ALLOWED_EXTENSIONS
    if ext not in allowed:
        raise HTTPException(status_code=400, detail=f"File type {ext} not allowed")

    contents = file.file.read()
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File is too large (max 20 MB)")

    if not os.getenv("CLOUDINARY_CLOUD_NAME"):
        raise HTTPException(status_code=500, detail="File storage is not configured on the server")

    try:
        result = cloudinary.uploader.upload(
            contents,
            folder=folder,
            resource_type="auto",
            use_filename=True,
            unique_filename=True,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File upload failed: {str(e)}")

    return {"url": result.get("secure_url"), "name": file.filename}


def _delete_from_cloudinary(url: Optional[str]) -> None:
    if not url or "cloudinary.com" not in url:
        return
    try:
        after_upload = url.split("/upload/")[-1]
        parts = after_upload.split("/", 1)
        public_id_with_ext = parts[1] if len(parts) == 2 and parts[0].startswith("v") else after_upload
        public_id = os.path.splitext(public_id_with_ext)[0]
        cloudinary.uploader.destroy(public_id, resource_type="auto")
    except Exception:
        pass


def _get_class_or_403(db: Session, class_id: int, teacher_user_id: int) -> models.Class:
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != teacher_user_id:
        raise HTTPException(status_code=403, detail="You can only manage your own classes")
    return class_obj


def _get_student_profile(db: Session, user: models.User) -> models.StudentProfile:
    profile = db.query(models.StudentProfile).filter(models.StudentProfile.user_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found")
    return profile


def _student_is_enrolled(db: Session, class_id: int, student_profile_id: int) -> bool:
    return db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_id,
        models.ClassEnrolment.student_profile_id == student_profile_id,
    ).first() is not None


def _assignment_to_dict(a: models.Assignment) -> dict:
    return {
        "id": a.id,
        "class_id": a.class_id,
        "teacher_id": a.teacher_id,
        "title": a.title,
        "description": a.description,
        "instructions": a.instructions,
        "attachment_url": a.attachment_url,
        "attachment_name": a.attachment_name,
        "publication_date": _iso(a.publication_date),
        "deadline": _iso(a.deadline),
        "status": a.status,
        "results_published": a.results_published,
        "created_at": _iso(a.created_at),
        "updated_at": _iso(a.updated_at),
        "message": None,
    }


def _submission_to_dict(s: models.AssignmentSubmission) -> dict:
    return {
        "id": s.id,
        "assignment_id": s.assignment_id,
        "student_profile_id": s.student_profile_id,
        "student_number": s.student.student_number if s.student else None,
        "student_name": s.student.full_name if s.student else None,
        "submitted_at": _iso(s.submitted_at),
        "file_url": s.file_url,
        "file_name": s.file_name,
        "answer_text": s.answer_text,
        "status": s.status,
        "mark": s.mark,
        "feedback": s.feedback,
        "marked_at": _iso(s.marked_at),
        "message": None,
    }


# ============================================================
# TEACHER — ASSIGNMENTS
# ============================================================

@router.post("/classes/{class_id}/assignments", response_model=AssignmentResponse)
def create_assignment(
    class_id: int,
    request: AssignmentCreateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can create assignments")
    class_obj = _get_class_or_403(db, class_id, current_user.id)

    if not request.title or not request.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")

    status = (request.status or "draft").lower()
    if status not in ("draft", "published"):
        raise HTTPException(status_code=400, detail="Status must be 'draft' or 'published'")

    new_assignment = models.Assignment(
        class_id=class_obj.id,
        teacher_id=current_user.id,
        title=request.title.strip(),
        description=request.description,
        instructions=request.instructions,
        publication_date=_parse_dt(request.publication_date),
        deadline=_parse_dt(request.deadline),
        status=status,
    )
    db.add(new_assignment)
    db.commit()
    db.refresh(new_assignment)

    # MODULE 4 HOOK — notify enrolled students when published
    if new_assignment.status == "published":
        from notifications import notify_assignment_published
        notify_assignment_published(db, new_assignment)

    result = _assignment_to_dict(new_assignment)
    result["message"] = "Assignment created successfully!"
    return result


@router.post("/classes/{class_id}/assignments/upload", response_model=AssignmentResponse)
def create_assignment_with_file(
    class_id: int,
    title: str = Form(...),
    description: str = Form(None),
    instructions: str = Form(None),
    publication_date: str = Form(None),
    deadline: str = Form(None),
    status: str = Form("draft"),
    file: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can create assignments")
    class_obj = _get_class_or_403(db, class_id, current_user.id)

    if not title or not title.strip():
        raise HTTPException(status_code=400, detail="Title is required")

    status_norm = (status or "draft").lower()
    if status_norm not in ("draft", "published"):
        raise HTTPException(status_code=400, detail="Status must be 'draft' or 'published'")

    attachment_url = None
    attachment_name = None
    if file and file.filename:
        uploaded = _upload_to_cloudinary(file, folder="assignments")
        attachment_url = uploaded["url"]
        attachment_name = uploaded["name"]

    new_assignment = models.Assignment(
        class_id=class_obj.id,
        teacher_id=current_user.id,
        title=title.strip(),
        description=description,
        instructions=instructions,
        attachment_url=attachment_url,
        attachment_name=attachment_name,
        publication_date=_parse_dt(publication_date),
        deadline=_parse_dt(deadline),
        status=status_norm,
    )
    db.add(new_assignment)
    db.commit()
    db.refresh(new_assignment)

    # MODULE 4 HOOK — notify enrolled students when published
    if new_assignment.status == "published":
        from notifications import notify_assignment_published
        notify_assignment_published(db, new_assignment)

    result = _assignment_to_dict(new_assignment)
    result["message"] = "Assignment created successfully!"
    return result


@router.get("/classes/{class_id}/assignments", response_model=AssignmentListResponse)
def list_class_assignments(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can use this endpoint")
    class_obj = _get_class_or_403(db, class_id, current_user.id)

    assignments = (
        db.query(models.Assignment)
        .filter(models.Assignment.class_id == class_obj.id)
        .order_by(models.Assignment.created_at.desc())
        .all()
    )

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "total_assignments": len(assignments),
        "assignments": [_assignment_to_dict(a) for a in assignments],
    }


@router.get("/assignments/{assignment_id}", response_model=AssignmentResponse)
def get_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if current_user.role != "teacher" or assignment.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    return _assignment_to_dict(assignment)


@router.patch("/assignments/{assignment_id}", response_model=AssignmentResponse)
def update_assignment(
    assignment_id: int,
    request: AssignmentUpdateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if current_user.role != "teacher" or assignment.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    if request.title is not None:
        if not request.title.strip():
            raise HTTPException(status_code=400, detail="Title cannot be empty")
        assignment.title = request.title.strip()
    if request.description is not None:
        assignment.description = request.description
    if request.instructions is not None:
        assignment.instructions = request.instructions
    if request.publication_date is not None:
        assignment.publication_date = _parse_dt(request.publication_date)
    if request.deadline is not None:
        assignment.deadline = _parse_dt(request.deadline)
    if request.status is not None:
        s = request.status.lower()
        if s not in ("draft", "published", "closed"):
            raise HTTPException(status_code=400, detail="Status must be 'draft', 'published' or 'closed'")
        assignment.status = s

    assignment.updated_at = _now()
    db.commit()
    db.refresh(assignment)

    result = _assignment_to_dict(assignment)
    result["message"] = "Assignment updated successfully!"
    return result


@router.delete("/assignments/{assignment_id}")
def delete_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if current_user.role != "teacher" or assignment.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    existing_submissions = db.query(models.AssignmentSubmission).filter(
        models.AssignmentSubmission.assignment_id == assignment.id
    ).count()
    if existing_submissions > 0:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete an assignment that already has student submissions. Close it instead.",
        )

    _delete_from_cloudinary(assignment.attachment_url)

    db.delete(assignment)
    db.commit()

    return {"message": "Assignment deleted successfully!"}


# ============================================================
# TEACHER — ASSIGNMENT SUBMISSIONS
# ============================================================

@router.get("/assignments/{assignment_id}/submissions", response_model=SubmissionListResponse)
def list_assignment_submissions(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if current_user.role != "teacher" or assignment.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    submissions = (
        db.query(models.AssignmentSubmission)
        .filter(models.AssignmentSubmission.assignment_id == assignment.id)
        .order_by(models.AssignmentSubmission.submitted_at.desc())
        .all()
    )

    return {
        "assignment_id": assignment.id,
        "assignment_title": assignment.title,
        "total_submissions": len(submissions),
        "submissions": [_submission_to_dict(s) for s in submissions],
    }


@router.post("/submissions/{submission_id}/mark", response_model=AssignmentSubmissionResponse)
def mark_submission(
    submission_id: int,
    request: MarkSubmissionRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can mark submissions")

    submission = db.query(models.AssignmentSubmission).filter(
        models.AssignmentSubmission.id == submission_id
    ).first()
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")

    assignment = db.query(models.Assignment).filter(
        models.Assignment.id == submission.assignment_id
    ).first()
    if not assignment or assignment.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to mark this submission")

    submission.mark = request.mark
    submission.feedback = request.feedback
    submission.status = "marked"
    submission.marked_by = current_user.id
    submission.marked_at = _now()

    db.commit()
    db.refresh(submission)

    result = _submission_to_dict(submission)
    result["message"] = "Submission marked successfully!"
    return result


@router.post("/assignments/{assignment_id}/publish-results", response_model=AssignmentResponse)
def publish_assignment_results(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if current_user.role != "teacher" or assignment.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    assignment.results_published = True
    assignment.updated_at = _now()
    db.commit()
    db.refresh(assignment)

    # MODULE 4 HOOK — notify students who submitted
    from notifications import notify_assignment_results_published
    notify_assignment_results_published(db, assignment)

    result = _assignment_to_dict(assignment)
    result["message"] = "Results published to students."
    return result


# ============================================================
# STUDENT — ASSIGNMENTS
# ============================================================

@router.get("/student/assignments")
def student_list_assignments(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can use this endpoint")
    profile = _get_student_profile(db, current_user)

    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.student_profile_id == profile.id
    ).all()
    class_ids = [e.class_id for e in enrolments]

    if not class_ids:
        return {"assignments": [], "total_assignments": 0}

    assignments = (
        db.query(models.Assignment)
        .filter(
            models.Assignment.class_id.in_(class_ids),
            models.Assignment.status == "published",
        )
        .order_by(models.Assignment.deadline.asc().nulls_last())
        .all()
    )

    submitted_ids = set(
        s.assignment_id
        for s in db.query(models.AssignmentSubmission).filter(
            models.AssignmentSubmission.student_profile_id == profile.id
        ).all()
    )

    now = _now()
    result = []
    for a in assignments:
        is_overdue = a.deadline is not None and now > a.deadline
        result.append({
            "id": a.id,
            "class_id": a.class_id,
            "title": a.title,
            "description": a.description,
            "deadline": _iso(a.deadline),
            "attachment_url": a.attachment_url,
            "attachment_name": a.attachment_name,
            "status": a.status,
            "is_overdue": is_overdue,
            "has_submitted": a.id in submitted_ids,
            "results_published": a.results_published,
        })

    return {"assignments": result, "total_assignments": len(result)}


@router.get("/student/assignments/{assignment_id}")
def student_get_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can use this endpoint")
    profile = _get_student_profile(db, current_user)

    assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if assignment.status != "published":
        raise HTTPException(status_code=403, detail="This assignment is not available")
    if not _student_is_enrolled(db, assignment.class_id, profile.id):
        raise HTTPException(status_code=403, detail="You are not enrolled in this class")

    submission = db.query(models.AssignmentSubmission).filter(
        models.AssignmentSubmission.assignment_id == assignment.id,
        models.AssignmentSubmission.student_profile_id == profile.id,
    ).first()

    result = _assignment_to_dict(assignment)
    result["class_name"] = assignment.school_class.name if assignment.school_class else None
    if submission:
        result["submission"] = {
            "id": submission.id,
            "submitted_at": _iso(submission.submitted_at),
            "file_url": submission.file_url,
            "file_name": submission.file_name,
            "answer_text": submission.answer_text,
            "status": submission.status,
            "mark": submission.mark if assignment.results_published else None,
            "feedback": submission.feedback if assignment.results_published else None,
            "marked_at": _iso(submission.marked_at),
        }
    else:
        result["submission"] = None

    return result


@router.post("/student/assignments/{assignment_id}/submit")
def student_submit_assignment(
    assignment_id: int,
    answer_text: str = Form(None),
    file: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can submit assignments")
    profile = _get_student_profile(db, current_user)

    assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if assignment.status != "published":
        raise HTTPException(status_code=403, detail="This assignment is not open for submission")
    if not _student_is_enrolled(db, assignment.class_id, profile.id):
        raise HTTPException(status_code=403, detail="You are not enrolled in this class")

    existing = db.query(models.AssignmentSubmission).filter(
        models.AssignmentSubmission.assignment_id == assignment.id,
        models.AssignmentSubmission.student_profile_id == profile.id,
    ).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail="You have already submitted this assignment. Ask your teacher if you need to resubmit.",
        )

    if not answer_text and (not file or not file.filename):
        raise HTTPException(status_code=400, detail="Provide an answer or attach a file")

    file_url = None
    file_name = None
    if file and file.filename:
        uploaded = _upload_to_cloudinary(file, folder="submissions")
        file_url = uploaded["url"]
        file_name = uploaded["name"]

    new_submission = models.AssignmentSubmission(
        assignment_id=assignment.id,
        student_profile_id=profile.id,
        file_url=file_url,
        file_name=file_name,
        answer_text=answer_text,
        status="submitted",
    )
    db.add(new_submission)
    db.commit()
    db.refresh(new_submission)

    # MODULE 4 HOOK — notify the teacher
    from notifications import notify_teacher_of_submission
    notify_teacher_of_submission(
        db,
        teacher_user_id=assignment.teacher_id,
        class_id=assignment.class_id,
        student_name=profile.full_name,
        assignment_id=assignment.id,
        assignment_title=assignment.title,
    )

    return {
        "id": new_submission.id,
        "assignment_id": new_submission.assignment_id,
        "submitted_at": _iso(new_submission.submitted_at),
        "file_url": new_submission.file_url,
        "file_name": new_submission.file_name,
        "status": new_submission.status,
        "message": "Assignment submitted successfully!",
    }


# ============================================================
# TEACHER — EXAMINATIONS
# ============================================================

@router.post("/classes/{class_id}/examinations", response_model=ExaminationResponse)
def create_examination(
    class_id: int,
    request: ExaminationCreateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can create examinations")
    class_obj = _get_class_or_403(db, class_id, current_user.id)

    if not request.title or not request.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")

    status = (request.status or "draft").lower()
    if status not in ("draft", "published"):
        raise HTTPException(status_code=400, detail="Status must be 'draft' or 'published'")

    new_exam = models.Examination(
        class_id=class_obj.id,
        teacher_id=current_user.id,
        title=request.title.strip(),
        subject=request.subject,
        instructions=request.instructions,
        start_date=_parse_dt(request.start_date),
        end_date=_parse_dt(request.end_date),
        time_limit_minutes=request.time_limit_minutes,
        allow_multiple_attempts=bool(request.allow_multiple_attempts),
        status=status,
        total_marks=0,
    )
    db.add(new_exam)
    db.commit()
    db.refresh(new_exam)

    # MODULE 4 HOOK — notify students when exam is published
    if new_exam.status == "published":
        from notifications import notify_exam_published
        notify_exam_published(db, new_exam)

    return _exam_to_dict(new_exam, message="Examination created successfully!")


def _exam_to_dict(exam: models.Examination, message: Optional[str] = None) -> dict:
    return {
        "id": exam.id,
        "class_id": exam.class_id,
        "teacher_id": exam.teacher_id,
        "title": exam.title,
        "subject": exam.subject,
        "instructions": exam.instructions,
        "start_date": _iso(exam.start_date),
        "end_date": _iso(exam.end_date),
        "time_limit_minutes": exam.time_limit_minutes,
        "total_marks": exam.total_marks,
        "allow_multiple_attempts": exam.allow_multiple_attempts,
        "status": exam.status,
        "results_published": exam.results_published,
        "question_count": len(exam.questions) if exam.questions is not None else 0,
        "created_at": _iso(exam.created_at),
        "updated_at": _iso(exam.updated_at),
        "message": message,
    }


@router.get("/classes/{class_id}/examinations", response_model=ExaminationListResponse)
def list_class_examinations(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can use this endpoint")
    class_obj = _get_class_or_403(db, class_id, current_user.id)

    exams = (
        db.query(models.Examination)
        .filter(models.Examination.class_id == class_obj.id)
        .order_by(models.Examination.created_at.desc())
        .all()
    )

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "total_examinations": len(exams),
        "examinations": [_exam_to_dict(e) for e in exams],
    }


@router.get("/examinations/{examination_id}", response_model=ExaminationResponse)
def get_examination(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    return _exam_to_dict(exam)


@router.patch("/examinations/{examination_id}", response_model=ExaminationResponse)
def update_examination(
    examination_id: int,
    request: ExaminationUpdateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    if request.title is not None:
        if not request.title.strip():
            raise HTTPException(status_code=400, detail="Title cannot be empty")
        exam.title = request.title.strip()
    if request.subject is not None:
        exam.subject = request.subject
    if request.instructions is not None:
        exam.instructions = request.instructions
    if request.start_date is not None:
        exam.start_date = _parse_dt(request.start_date)
    if request.end_date is not None:
        exam.end_date = _parse_dt(request.end_date)
    if request.time_limit_minutes is not None:
        exam.time_limit_minutes = request.time_limit_minutes
    if request.allow_multiple_attempts is not None:
        exam.allow_multiple_attempts = bool(request.allow_multiple_attempts)
    if request.status is not None:
        s = request.status.lower()
        if s not in ("draft", "published", "closed"):
            raise HTTPException(status_code=400, detail="Status must be 'draft', 'published' or 'closed'")
        exam.status = s

    exam.updated_at = _now()
    db.commit()
    db.refresh(exam)

    return _exam_to_dict(exam, message="Examination updated successfully!")


@router.delete("/examinations/{examination_id}")
def delete_examination(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    existing_attempts = db.query(models.ExamAttempt).filter(
        models.ExamAttempt.examination_id == exam.id
    ).count()
    if existing_attempts > 0:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete an examination that students have attempted. Close it instead.",
        )

    db.delete(exam)
    db.commit()

    return {"message": "Examination deleted successfully!"}


@router.post("/examinations/{examination_id}/publish-results", response_model=ExaminationResponse)
def publish_exam_results(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    exam.results_published = True
    exam.updated_at = _now()
    db.commit()
    db.refresh(exam)

    # MODULE 4 HOOK — notify students who attempted
    from notifications import notify_exam_results_published
    notify_exam_results_published(db, exam)

    return _exam_to_dict(exam, message="Results published to students.")


# ============================================================
# TEACHER — EXAM QUESTIONS
# ============================================================

def _recalc_exam_total(db: Session, exam: models.Examination) -> None:
    total = db.query(models.ExamQuestion).filter(
        models.ExamQuestion.examination_id == exam.id
    ).with_entities(models.ExamQuestion.marks).all()
    exam.total_marks = float(sum(row[0] or 0 for row in total))


def _question_to_dict(q: models.ExamQuestion, hide_answer: bool = False) -> dict:
    options = None
    if q.options:
        try:
            options = json.loads(q.options)
        except Exception:
            options = None
    return {
        "id": q.id,
        "examination_id": q.examination_id,
        "question_type": q.question_type,
        "question_text": q.question_text,
        "options": options,
        "correct_answer": None if hide_answer else q.correct_answer,
        "marks": q.marks,
        "order_index": q.order_index,
        "message": None,
    }


@router.post("/examinations/{examination_id}/questions", response_model=ExamQuestionResponse)
def add_exam_question(
    examination_id: int,
    request: ExamQuestionCreateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    qtype = (request.question_type or "").lower()
    if qtype not in ("mcq", "true_false", "short_answer", "structured"):
        raise HTTPException(status_code=400, detail="question_type must be mcq, true_false, short_answer or structured")

    options_json = None
    if qtype == "mcq":
        if not request.options or len(request.options) < 2:
            raise HTTPException(status_code=400, detail="MCQ needs at least 2 options")
        if not request.correct_answer:
            raise HTTPException(status_code=400, detail="MCQ needs a correct_answer")
        options_json = json.dumps(request.options)
    elif qtype == "true_false":
        if not request.correct_answer or request.correct_answer.lower() not in ("true", "false"):
            raise HTTPException(status_code=400, detail="true_false needs correct_answer 'true' or 'false'")

    new_q = models.ExamQuestion(
        examination_id=exam.id,
        question_type=qtype,
        question_text=request.question_text,
        options=options_json,
        correct_answer=request.correct_answer,
        marks=request.marks or 1,
        order_index=request.order_index or 0,
    )
    db.add(new_q)
    db.commit()
    db.refresh(new_q)

    _recalc_exam_total(db, exam)
    db.commit()

    return _question_to_dict(new_q, hide_answer=False)


@router.get("/examinations/{examination_id}/questions")
def list_exam_questions(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    questions = db.query(models.ExamQuestion).filter(
        models.ExamQuestion.examination_id == exam.id
    ).order_by(models.ExamQuestion.order_index).all()

    return {
        "examination_id": exam.id,
        "examination_title": exam.title,
        "total_questions": len(questions),
        "total_marks": exam.total_marks,
        "questions": [_question_to_dict(q, hide_answer=False) for q in questions],
    }


@router.patch("/exam-questions/{question_id}", response_model=ExamQuestionResponse)
def update_exam_question(
    question_id: int,
    request: ExamQuestionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    q = db.query(models.ExamQuestion).filter(models.ExamQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    exam = db.query(models.Examination).filter(models.Examination.id == q.examination_id).first()
    if not exam or current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    if request.question_type is not None:
        qt = request.question_type.lower()
        if qt not in ("mcq", "true_false", "short_answer", "structured"):
            raise HTTPException(status_code=400, detail="Invalid question_type")
        q.question_type = qt
    if request.question_text is not None:
        q.question_text = request.question_text
    if request.options is not None:
        q.options = json.dumps(request.options)
    if request.correct_answer is not None:
        q.correct_answer = request.correct_answer
    if request.marks is not None:
        q.marks = request.marks
    if request.order_index is not None:
        q.order_index = request.order_index

    db.commit()
    db.refresh(q)

    _recalc_exam_total(db, exam)
    db.commit()

    return _question_to_dict(q, hide_answer=False)


@router.delete("/exam-questions/{question_id}")
def delete_exam_question(
    question_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    q = db.query(models.ExamQuestion).filter(models.ExamQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    exam = db.query(models.Examination).filter(models.Examination.id == q.examination_id).first()
    if not exam or current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    db.delete(q)
    db.commit()
    db.refresh(exam)

    _recalc_exam_total(db, exam)
    db.commit()

    return {"message": "Question deleted successfully!"}


# ============================================================
# STUDENT — EXAMINATIONS
# ============================================================

@router.get("/student/examinations")
def student_list_examinations(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can use this endpoint")
    profile = _get_student_profile(db, current_user)

    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.student_profile_id == profile.id
    ).all()
    class_ids = [e.class_id for e in enrolments]
    if not class_ids:
        return {"examinations": [], "total_examinations": 0}

    exams = (
        db.query(models.Examination)
        .filter(
            models.Examination.class_id.in_(class_ids),
            models.Examination.status == "published",
        )
        .order_by(models.Examination.start_date.asc().nulls_last())
        .all()
    )

    now = _now()
    result = []
    for e in exams:
        attempt_count = db.query(models.ExamAttempt).filter(
            models.ExamAttempt.examination_id == e.id,
            models.ExamAttempt.student_profile_id == profile.id,
        ).count()
        can_start = (
            (e.start_date is None or now >= e.start_date)
            and (e.end_date is None or now <= e.end_date)
            and (e.allow_multiple_attempts or attempt_count == 0)
        )
        result.append({
            "id": e.id,
            "title": e.title,
            "subject": e.subject,
            "class_id": e.class_id,
            "start_date": _iso(e.start_date),
            "end_date": _iso(e.end_date),
            "time_limit_minutes": e.time_limit_minutes,
            "total_marks": e.total_marks,
            "allow_multiple_attempts": e.allow_multiple_attempts,
            "attempts_so_far": attempt_count,
            "can_start": can_start,
            "results_published": e.results_published,
        })

    return {"examinations": result, "total_examinations": len(result)}


@router.post("/student/examinations/{examination_id}/start", response_model=ExamStartResponse)
def student_start_exam(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can start examinations")
    profile = _get_student_profile(db, current_user)

    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if exam.status != "published":
        raise HTTPException(status_code=403, detail="This examination is not open")
    if not _student_is_enrolled(db, exam.class_id, profile.id):
        raise HTTPException(status_code=403, detail="You are not enrolled in this class")

    now = _now()
    if exam.start_date and now < exam.start_date:
        raise HTTPException(status_code=400, detail="This examination has not started yet")
    if exam.end_date and now > exam.end_date:
        raise HTTPException(status_code=400, detail="This examination has closed")

    existing_attempts = db.query(models.ExamAttempt).filter(
        models.ExamAttempt.examination_id == exam.id,
        models.ExamAttempt.student_profile_id == profile.id,
    ).all()

    in_progress = [a for a in existing_attempts if a.status == "in_progress"]
    if in_progress:
        attempt = in_progress[0]
    else:
        if existing_attempts and not exam.allow_multiple_attempts:
            raise HTTPException(
                status_code=400,
                detail="You have already attempted this examination. Multiple attempts are not allowed.",
            )
        attempt_number = len(existing_attempts) + 1
        attempt = models.ExamAttempt(
            examination_id=exam.id,
            student_profile_id=profile.id,
            attempt_number=attempt_number,
            started_at=now,
            status="in_progress",
        )
        db.add(attempt)
        db.commit()
        db.refresh(attempt)

    questions = db.query(models.ExamQuestion).filter(
        models.ExamQuestion.examination_id == exam.id
    ).order_by(models.ExamQuestion.order_index).all()

    expires_at = None
    if exam.time_limit_minutes:
        from datetime import timedelta
        expires_at = attempt.started_at + timedelta(minutes=exam.time_limit_minutes)
        if exam.end_date and expires_at > exam.end_date:
            expires_at = exam.end_date

    return {
        "attempt_id": attempt.id,
        "examination_id": exam.id,
        "title": exam.title,
        "instructions": exam.instructions,
        "time_limit_minutes": exam.time_limit_minutes,
        "started_at": _iso(attempt.started_at),
        "expires_at": _iso(expires_at),
        "total_marks": exam.total_marks,
        "questions": [_question_to_dict(q, hide_answer=True) for q in questions],
        "message": "Examination started. Good luck!",
    }


@router.post("/exam-attempts/{attempt_id}/answer")
def student_save_answer(
    attempt_id: int,
    request: ExamAnswerRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can save answers")
    profile = _get_student_profile(db, current_user)

    attempt = db.query(models.ExamAttempt).filter(models.ExamAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    if attempt.student_profile_id != profile.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    if attempt.status != "in_progress":
        raise HTTPException(status_code=400, detail="This attempt is no longer active")

    exam = db.query(models.Examination).filter(models.Examination.id == attempt.examination_id).first()
    if exam and exam.time_limit_minutes:
        from datetime import timedelta
        deadline = attempt.started_at + timedelta(minutes=exam.time_limit_minutes)
        if exam.end_date and deadline > exam.end_date:
            deadline = exam.end_date
        if _now() > deadline:
            raise HTTPException(status_code=400, detail="Time limit exceeded. Submit your exam now.")

    question = db.query(models.ExamQuestion).filter(
        models.ExamQuestion.id == request.question_id,
        models.ExamQuestion.examination_id == attempt.examination_id,
    ).first()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found for this examination")

    response = db.query(models.ExamResponse).filter(
        models.ExamResponse.attempt_id == attempt.id,
        models.ExamResponse.question_id == question.id,
    ).first()
    if response:
        response.student_answer = request.answer
    else:
        response = models.ExamResponse(
            attempt_id=attempt.id,
            question_id=question.id,
            student_answer=request.answer,
        )
        db.add(response)

    db.commit()
    return {"attempt_id": attempt.id, "question_id": question.id, "saved": True, "message": "Answer saved."}


@router.post("/exam-attempts/{attempt_id}/submit", response_model=ExamSubmitResponse)
def student_submit_exam(
    attempt_id: int,
    request: ExamSubmitRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can submit examinations")
    profile = _get_student_profile(db, current_user)

    attempt = db.query(models.ExamAttempt).filter(models.ExamAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    if attempt.student_profile_id != profile.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    if attempt.status != "in_progress":
        raise HTTPException(status_code=400, detail="This attempt is already submitted")

    exam = db.query(models.Examination).filter(models.Examination.id == attempt.examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")

    if exam.time_limit_minutes:
        from datetime import timedelta
        deadline = attempt.started_at + timedelta(minutes=exam.time_limit_minutes)
        if exam.end_date and deadline > exam.end_date:
            deadline = exam.end_date
        if _now() > deadline + timedelta(seconds=30):
            raise HTTPException(status_code=400, detail="Time limit exceeded")

    if request.answers:
        for ans in request.answers:
            q = db.query(models.ExamQuestion).filter(
                models.ExamQuestion.id == ans.question_id,
                models.ExamQuestion.examination_id == exam.id,
            ).first()
            if not q:
                continue
            response = db.query(models.ExamResponse).filter(
                models.ExamResponse.attempt_id == attempt.id,
                models.ExamResponse.question_id == q.id,
            ).first()
            if response:
                response.student_answer = ans.answer
            else:
                response = models.ExamResponse(
                    attempt_id=attempt.id,
                    question_id=q.id,
                    student_answer=ans.answer,
                )
                db.add(response)
        db.commit()

    questions = db.query(models.ExamQuestion).filter(
        models.ExamQuestion.examination_id == exam.id
    ).all()
    total_score = 0.0
    requires_manual = False

    for q in questions:
        response = db.query(models.ExamResponse).filter(
            models.ExamResponse.attempt_id == attempt.id,
            models.ExamResponse.question_id == q.id,
        ).first()
        if not response:
            continue

        if q.question_type == "mcq":
            if response.student_answer and q.correct_answer and response.student_answer.strip() == q.correct_answer.strip():
                response.is_correct = True
                response.awarded_marks = q.marks
                total_score += q.marks
            else:
                response.is_correct = False
                response.awarded_marks = 0
        elif q.question_type == "true_false":
            if response.student_answer and q.correct_answer and response.student_answer.strip().lower() == q.correct_answer.strip().lower():
                response.is_correct = True
                response.awarded_marks = q.marks
                total_score += q.marks
            else:
                response.is_correct = False
                response.awarded_marks = 0
        else:
            requires_manual = True

    attempt.submitted_at = _now()
    attempt.status = "submitted"
    attempt.total_score = total_score if not requires_manual else None
    db.commit()
    db.refresh(attempt)

    # MODULE 4 HOOK — notify the teacher
    from notifications import notify_teacher_of_exam_attempt
    notify_teacher_of_exam_attempt(
        db,
        teacher_user_id=exam.teacher_id,
        class_id=exam.class_id,
        student_name=profile.full_name,
        exam_id=exam.id,
        exam_title=exam.title,
    )

    return {
        "attempt_id": attempt.id,
        "status": attempt.status,
        "auto_marked_score": total_score,
        "requires_manual_marking": requires_manual,
        "message": "Examination submitted successfully!"
        if not requires_manual
        else "Examination submitted. Some answers will be marked by your teacher.",
    }


@router.get("/student/examinations/{examination_id}/result", response_model=StudentExamResultResponse)
def student_exam_result(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can view results")
    profile = _get_student_profile(db, current_user)

    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if not _student_is_enrolled(db, exam.class_id, profile.id):
        raise HTTPException(status_code=403, detail="Not authorized")
    if not exam.results_published:
        raise HTTPException(status_code=403, detail="Results have not been published yet")

    attempt = db.query(models.ExamAttempt).filter(
        models.ExamAttempt.examination_id == exam.id,
        models.ExamAttempt.student_profile_id == profile.id,
    ).order_by(models.ExamAttempt.attempt_number.desc()).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="You have not attempted this examination")

    return {
        "examination_id": exam.id,
        "examination_title": exam.title,
        "attempt_id": attempt.id,
        "total_marks": exam.total_marks,
        "total_score": attempt.total_score,
        "status": attempt.status,
        "results_published": exam.results_published,
        "message": None,
    }


# ============================================================
# TEACHER — EXAM ATTEMPTS & MANUAL MARKING
# ============================================================

@router.get("/examinations/{examination_id}/attempts")
def teacher_list_attempts(
    examination_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    exam = db.query(models.Examination).filter(models.Examination.id == examination_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found")
    if current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    attempts = db.query(models.ExamAttempt).filter(
        models.ExamAttempt.examination_id == exam.id
    ).order_by(models.ExamAttempt.started_at.desc()).all()

    result = []
    for a in attempts:
        result.append({
            "id": a.id,
            "examination_id": a.examination_id,
            "student_profile_id": a.student_profile_id,
            "student_number": a.student.student_number if a.student else None,
            "student_name": a.student.full_name if a.student else None,
            "attempt_number": a.attempt_number,
            "started_at": _iso(a.started_at),
            "submitted_at": _iso(a.submitted_at),
            "status": a.status,
            "total_score": a.total_score,
            "message": None,
        })

    return {
        "examination_id": exam.id,
        "examination_title": exam.title,
        "total_attempts": len(result),
        "attempts": result,
    }


@router.get("/exam-attempts/{attempt_id}", response_model=ExamAttemptDetailResponse)
def teacher_view_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    attempt = db.query(models.ExamAttempt).filter(models.ExamAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    exam = db.query(models.Examination).filter(models.Examination.id == attempt.examination_id).first()
    if not exam or current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    responses = db.query(models.ExamResponse).filter(
        models.ExamResponse.attempt_id == attempt.id
    ).all()

    response_dicts = []
    for r in responses:
        q = r.question
        response_dicts.append({
            "id": r.id,
            "attempt_id": r.attempt_id,
            "question_id": r.question_id,
            "question_text": q.question_text if q else "",
            "student_answer": r.student_answer,
            "awarded_marks": r.awarded_marks,
            "is_correct": r.is_correct,
            "feedback": r.feedback,
            "marks_possible": q.marks if q else 0,
            "message": None,
        })

    return {
        "attempt_id": attempt.id,
        "examination_id": attempt.examination_id,
        "examination_title": exam.title,
        "student_number": attempt.student.student_number if attempt.student else None,
        "student_name": attempt.student.full_name if attempt.student else None,
        "status": attempt.status,
        "total_score": attempt.total_score,
        "total_marks": exam.total_marks,
        "responses": response_dicts,
        "message": None,
    }


@router.post("/exam-responses/{response_id}/mark", response_model=ExamMarkResponse)
def teacher_mark_response(
    response_id: int,
    request: MarkExamResponseRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    response = db.query(models.ExamResponse).filter(models.ExamResponse.id == response_id).first()
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")
    attempt = db.query(models.ExamAttempt).filter(models.ExamAttempt.id == response.attempt_id).first()
    exam = db.query(models.Examination).filter(models.Examination.id == attempt.examination_id).first() if attempt else None
    if not exam or current_user.role != "teacher" or exam.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    response.awarded_marks = request.awarded_marks
    response.feedback = request.feedback
    response.marked_by = current_user.id
    response.marked_at = _now()
    db.commit()
    db.refresh(response)

    total = 0.0
    all_responses = db.query(models.ExamResponse).filter(
        models.ExamResponse.attempt_id == attempt.id
    ).all()
    all_marked = True
    for r in all_responses:
        if r.awarded_marks is not None:
            total += r.awarded_marks
        else:
            all_marked = False

    if all_marked:
        attempt.total_score = total
        attempt.status = "marked"
        attempt.marked_by = current_user.id
        attempt.marked_at = _now()
    else:
        attempt.total_score = total
    db.commit()

    q = response.question
    return {
        "id": response.id,
        "attempt_id": response.attempt_id,
        "question_id": response.question_id,
        "question_text": q.question_text if q else "",
        "student_answer": response.student_answer,
        "awarded_marks": response.awarded_marks,
        "is_correct": response.is_correct,
        "feedback": response.feedback,
        "marks_possible": q.marks if q else 0,
        "message": "Response marked successfully!",
    }