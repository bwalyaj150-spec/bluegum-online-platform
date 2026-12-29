import json
from datetime import datetime, timedelta
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import SessionLocal
import models
from auth import get_current_user
from schemas.notification_schema import (
    AnnouncementCreateRequest,
    AnnouncementResponse,
    AnnouncementListResponse,
    NotificationResponse,
    NotificationListResponse,
    UnreadCountResponse,
    NotificationActionResponse,
)

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _now() -> datetime:
    return datetime.utcnow()


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


# ============================================================
# INTERNAL HELPER — create notifications (with dedupe)
# ============================================================

def _create_notification(
    db: Session,
    user_id: int,
    category: str,
    title: str,
    body: Optional[str] = None,
    class_id: Optional[int] = None,
    related_type: Optional[str] = None,
    related_id: Optional[int] = None,
) -> Optional[models.Notification]:
    """
    Creates a notification for the given user. Skips (returns None) if an
    identical notification already exists (same user + category + related_type + related_id).
    Caller is expected to commit.
    """
    # Dedupe check
    existing = db.query(models.Notification).filter(
        models.Notification.user_id == user_id,
        models.Notification.category == category,
        models.Notification.related_type == related_type,
        models.Notification.related_id == related_id,
    ).first()
    if existing:
        return None

    n = models.Notification(
        user_id=user_id,
        class_id=class_id,
        category=category,
        title=title,
        body=body,
        related_type=related_type,
        related_id=related_id,
        is_read=False,
    )
    db.add(n)
    return n


def _notify_class_students(
    db: Session,
    class_id: int,
    category: str,
    title: str,
    body: Optional[str] = None,
    related_type: Optional[str] = None,
    related_id: Optional[int] = None,
) -> int:
    """Notify every student enrolled in a class. Returns count created."""
    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_id
    ).all()
    count = 0
    for e in enrolments:
        sp = e.student
        if not sp:
            continue
        # Each StudentProfile has a linked User
        n = _create_notification(
            db,
            user_id=sp.user_id,
            category=category,
            title=title,
            body=body,
            class_id=class_id,
            related_type=related_type,
            related_id=related_id,
        )
        if n:
            count += 1
    return count


# ============================================================
# TEACHER — ANNOUNCEMENTS
# ============================================================

@router.post("/classes/{class_id}/announcements", response_model=AnnouncementResponse)
def create_announcement(
    class_id: int,
    request: AnnouncementCreateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can make announcements")

    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    if not request.title or not request.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")

    target_id = request.target_student_profile_id
    target_student = None
    if target_id is not None:
        target_student = db.query(models.StudentProfile).filter(
            models.StudentProfile.id == target_id
        ).first()
        if not target_student:
            raise HTTPException(status_code=404, detail="Target student not found")
        enrolment = db.query(models.ClassEnrolment).filter(
            models.ClassEnrolment.class_id == class_id,
            models.ClassEnrolment.student_profile_id == target_id,
        ).first()
        if not enrolment:
            raise HTTPException(status_code=400, detail="Target student is not in this class")

    ann = models.Announcement(
        class_id=class_id,
        teacher_id=current_user.id,
        title=request.title.strip(),
        body=request.body,
        target_student_profile_id=target_id,
    )
    db.add(ann)
    db.commit()
    db.refresh(ann)

    # Create notifications for the recipients
    notif_title = f"Announcement: {ann.title}"
    notif_body = ann.body or ""

    if target_id is not None:
        _create_notification(
            db,
            user_id=target_student.user_id,
            category="announcement",
            title=notif_title,
            body=notif_body,
            class_id=class_id,
            related_type="announcement",
            related_id=ann.id,
        )
    else:
        _notify_class_students(
            db,
            class_id=class_id,
            category="announcement",
            title=notif_title,
            body=notif_body,
            related_type="announcement",
            related_id=ann.id,
        )
    db.commit()

    return {
        "id": ann.id,
        "class_id": ann.class_id,
        "class_name": class_obj.name,
        "teacher_id": ann.teacher_id,
        "title": ann.title,
        "body": ann.body,
        "target_student_profile_id": ann.target_student_profile_id,
        "target_student_name": target_student.full_name if target_student else None,
        "created_at": _iso(ann.created_at),
        "message": "Announcement published.",
    }


@router.get("/classes/{class_id}/announcements", response_model=AnnouncementListResponse)
def list_class_announcements(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can view announcements")

    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    rows = db.query(models.Announcement).filter(
        models.Announcement.class_id == class_id
    ).order_by(models.Announcement.created_at.desc()).all()

    out = []
    for a in rows:
        ts = a.target_student
        out.append({
            "id": a.id,
            "class_id": a.class_id,
            "class_name": class_obj.name,
            "teacher_id": a.teacher_id,
            "title": a.title,
            "body": a.body,
            "target_student_profile_id": a.target_student_profile_id,
            "target_student_name": ts.full_name if ts else None,
            "created_at": _iso(a.created_at),
            "message": None,
        })

    return {
        "class_id": class_id,
        "class_name": class_obj.name,
        "total": len(out),
        "announcements": out,
    }


# ============================================================
# NOTIFICATIONS — COMMON ENDPOINTS
# ============================================================

@router.get("/notifications", response_model=NotificationListResponse)
def list_notifications(
    unread_only: bool = False,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    # ---- On-demand deadline reminders ----
    # For students: check for published assignments/exams with upcoming deadlines
    # that the student has not submitted/attempted yet. Create a 'deadline'
    # notification once, if it doesn't exist.
    if current_user.role == "student":
        _generate_deadline_reminders(db, current_user)

    query = db.query(models.Notification).filter(
        models.Notification.user_id == current_user.id
    )
    if unread_only:
        query = query.filter(models.Notification.is_read == False)

    rows = query.order_by(models.Notification.created_at.desc()).limit(200).all()

    total_unread = db.query(models.Notification).filter(
        models.Notification.user_id == current_user.id,
        models.Notification.is_read == False,
    ).count()

    items = []
    for n in rows:
        cls = n.school_class
        items.append({
            "id": n.id,
            "user_id": n.user_id,
            "class_id": n.class_id,
            "class_name": cls.name if cls else None,
            "category": n.category,
            "title": n.title,
            "body": n.body,
            "related_type": n.related_type,
            "related_id": n.related_id,
            "is_read": n.is_read,
            "read_at": _iso(n.read_at),
            "created_at": _iso(n.created_at),
            "message": None,
        })

    return {
        "total": len(items),
        "unread": total_unread,
        "notifications": items,
        "message": None,
    }


@router.get("/notifications/unread-count", response_model=UnreadCountResponse)
def unread_count(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    count = db.query(models.Notification).filter(
        models.Notification.user_id == current_user.id,
        models.Notification.is_read == False,
    ).count()
    return {"unread": count}


@router.post("/notifications/{notification_id}/read", response_model=NotificationActionResponse)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    n = db.query(models.Notification).filter(
        models.Notification.id == notification_id
    ).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    if n.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    if not n.is_read:
        n.is_read = True
        n.read_at = _now()
        db.commit()

    return {"success": True, "message": "Marked as read."}


@router.post("/notifications/mark-all-read", response_model=NotificationActionResponse)
def mark_all_read(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    now = _now()
    count = db.query(models.Notification).filter(
        models.Notification.user_id == current_user.id,
        models.Notification.is_read == False,
    ).update({"is_read": True, "read_at": now}, synchronize_session=False)
    db.commit()
    return {"success": True, "message": f"Marked {count} notification(s) as read."}


# ============================================================
# ON-DEMAND DEADLINE REMINDERS (student)
# ============================================================

def _generate_deadline_reminders(db: Session, student_user: models.User):
    """
    For the logged-in student:
      - Find published assignments with deadlines within the next 48 hours where
        the student has NOT submitted yet
      - Find published exams with end_dates within the next 48 hours where
        the student has NOT attempted yet
    Create a 'deadline' notification if one doesn't already exist for that
    assignment/exam.
    """
    sp = db.query(models.StudentProfile).filter(
        models.StudentProfile.user_id == student_user.id
    ).first()
    if not sp:
        return

    now = _now()
    horizon = now + timedelta(hours=48)

    # Enrolled class ids
    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.student_profile_id == sp.id
    ).all()
    class_ids = [e.class_id for e in enrolments]
    if not class_ids:
        return

    created = False

    # --- Assignments ---
    assignments = db.query(models.Assignment).filter(
        models.Assignment.class_id.in_(class_ids),
        models.Assignment.status == "published",
        models.Assignment.deadline.isnot(None),
        models.Assignment.deadline <= horizon,
        models.Assignment.deadline >= now,
    ).all()
    for a in assignments:
        submitted = db.query(models.AssignmentSubmission).filter(
            models.AssignmentSubmission.assignment_id == a.id,
            models.AssignmentSubmission.student_profile_id == sp.id,
        ).first()
        if submitted:
            continue
        n = _create_notification(
            db,
            user_id=student_user.id,
            category="deadline",
            title=f"Deadline soon: {a.title}",
            body=f"Due {a.deadline.strftime('%Y-%m-%d %H:%M') if a.deadline else ''}",
            class_id=a.class_id,
            related_type="assignment",
            related_id=a.id,
        )
        if n:
            created = True

    # --- Exams ---
    exams = db.query(models.Examination).filter(
        models.Examination.class_id.in_(class_ids),
        models.Examination.status == "published",
        models.Examination.end_date.isnot(None),
        models.Examination.end_date <= horizon,
        models.Examination.end_date >= now,
    ).all()
    for e in exams:
        attempted = db.query(models.ExamAttempt).filter(
            models.ExamAttempt.examination_id == e.id,
            models.ExamAttempt.student_profile_id == sp.id,
        ).first()
        if attempted:
            continue
        n = _create_notification(
            db,
            user_id=student_user.id,
            category="deadline",
            title=f"Exam closing soon: {e.title}",
            body=f"Closes {e.end_date.strftime('%Y-%m-%d %H:%M') if e.end_date else ''}",
            class_id=e.class_id,
            related_type="exam",
            related_id=e.id,
        )
        if n:
            created = True

    if created:
        db.commit()


# ============================================================
# EVENT HELPERS — imported by assignments.py / classes.py
# ============================================================
#
# Each helper creates the appropriate notifications and commits.
# Call them right after the triggering DB operation succeeds.
# They never raise — errors are swallowed so they cannot break
# the main action.

def notify_assignment_published(db: Session, assignment: models.Assignment):
    """Called when a teacher publishes an assignment."""
    try:
        _notify_class_students(
            db,
            class_id=assignment.class_id,
            category="new_assignment",
            title=f"New assignment: {assignment.title}",
            body=(assignment.description or
                  (f"Due {assignment.deadline.strftime('%Y-%m-%d')}"
                   if assignment.deadline else "")),
            related_type="assignment",
            related_id=assignment.id,
        )
        db.commit()
    except Exception:
        db.rollback()


def notify_assignment_results_published(db: Session, assignment: models.Assignment):
    """Called when a teacher publishes assignment results."""
    try:
        subs = db.query(models.AssignmentSubmission).filter(
            models.AssignmentSubmission.assignment_id == assignment.id
        ).all()
        for s in subs:
            sp = s.student
            if not sp:
                continue
            _create_notification(
                db,
                user_id=sp.user_id,
                category="academic_update",
                title=f"Results published: {assignment.title}",
                body=(f"Mark: {s.mark}" if s.mark is not None else "Check your result"),
                class_id=assignment.class_id,
                related_type="assignment",
                related_id=assignment.id,
            )
        db.commit()
    except Exception:
        db.rollback()


def notify_exam_published(db: Session, exam: models.Examination):
    """Called when a teacher publishes an examination."""
    try:
        body = None
        if exam.start_date and exam.end_date:
            body = (f"From {exam.start_date.strftime('%Y-%m-%d %H:%M')} "
                    f"to {exam.end_date.strftime('%Y-%m-%d %H:%M')}")
        elif exam.start_date:
            body = f"Starts {exam.start_date.strftime('%Y-%m-%d %H:%M')}"
        _notify_class_students(
            db,
            class_id=exam.class_id,
            category="exam_announcement",
            title=f"New examination: {exam.title}",
            body=body,
            related_type="exam",
            related_id=exam.id,
        )
        db.commit()
    except Exception:
        db.rollback()


def notify_exam_results_published(db: Session, exam: models.Examination):
    """Called when a teacher publishes exam results."""
    try:
        attempts = db.query(models.ExamAttempt).filter(
            models.ExamAttempt.examination_id == exam.id
        ).all()
        notified_student_ids = set()
        for a in attempts:
            sp = a.student
            if not sp:
                continue
            if sp.id in notified_student_ids:
                continue
            notified_student_ids.add(sp.id)
            _create_notification(
                db,
                user_id=sp.user_id,
                category="exam_result",
                title=f"Exam results published: {exam.title}",
                body=(f"Score: {a.total_score} / {exam.total_marks}"
                      if a.total_score is not None else "Check your result"),
                class_id=exam.class_id,
                related_type="exam",
                related_id=exam.id,
            )
        db.commit()
    except Exception:
        db.rollback()


def notify_note_uploaded(db: Session, topic: models.Topic):
    """Called when a teacher uploads a new note/topic to a class."""
    try:
        _notify_class_students(
            db,
            class_id=topic.class_id,
            category="new_material",
            title=f"New material: {topic.title}",
            body="A new note has been uploaded to your class.",
            related_type="note",
            related_id=topic.id,
        )
        db.commit()
    except Exception:
        db.rollback()


def notify_live_class_started(db: Session, live_session: models.LiveSession):
    """Called when a teacher starts a live class."""
    try:
        _notify_class_students(
            db,
            class_id=live_session.class_id,
            category="live_lesson",
            title="Live class is starting now",
            body=f"Join with code {live_session.live_code}",
            related_type="live",
            related_id=live_session.id,
        )
        db.commit()
    except Exception:
        db.rollback()


def notify_teacher_of_submission(
    db: Session,
    teacher_user_id: int,
    class_id: int,
    student_name: str,
    assignment_id: int,
    assignment_title: str,
):
    """Called when a student submits an assignment → notify the teacher."""
    try:
        _create_notification(
            db,
            user_id=teacher_user_id,
            category="academic_update",
            title=f"{student_name} submitted {assignment_title}",
            body="Open the assignment to mark the submission.",
            class_id=class_id,
            related_type="assignment",
            related_id=assignment_id,
        )
        db.commit()
    except Exception:
        db.rollback()


def notify_teacher_of_exam_attempt(
    db: Session,
    teacher_user_id: int,
    class_id: int,
    student_name: str,
    exam_id: int,
    exam_title: str,
):
    """Called when a student submits an exam → notify the teacher."""
    try:
        _create_notification(
            db,
            user_id=teacher_user_id,
            category="academic_update",
            title=f"{student_name} submitted {exam_title}",
            body="Open the exam to review attempts.",
            class_id=class_id,
            related_type="exam",
            related_id=exam_id,
        )
        db.commit()
    except Exception:
        db.rollback()
