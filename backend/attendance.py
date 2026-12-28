import os
import json
import time
import hashlib
import base64
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.orm import Session

from database import SessionLocal
import models
from auth import get_current_user
from schemas.attendance_schema import (
    ClassAttendanceSummaryResponse,
    LessonAttendanceResponse,
    AttendanceStudentRow,
    ManualAttendanceRequest,
    ManualAttendanceResponse,
    StudentAttendanceResponse,
    StudentAttendanceItem,
    StudentClassAttendanceResponse,
)

router = APIRouter()

# ============================================================
# CONFIG
# ============================================================

LIVEKIT_WEBHOOK_SECRET = os.getenv("LIVEKIT_WEBHOOK_SECRET", "")
DEFAULT_PRESENT_THRESHOLD_PERCENT = 60
DEFAULT_LATE_AFTER_MINUTES = 5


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
# LIVEKIT WEBHOOK SIGNATURE VERIFICATION
# ============================================================
# LiveKit signs every webhook request with the SHA-256 of the body,
# HMAC-keyed with the webhook signing secret, base64-encoded.
# It is sent in the "Authorization" header (and/or LiveKit-Signature).
#
# Reference: https://docs.livekit.io/home/server/webhooks/

def _verify_livekit_signature(body: bytes, auth_header: Optional[str]) -> bool:
    if not LIVEKIT_WEBHOOK_SECRET:
        # If no secret is configured, skip verification (dev convenience).
        # In production, set LIVEKIT_WEBHOOK_SECRET.
        return True
    if not auth_header:
        return False
    # Header format is just the base64 signature
    token = auth_header.strip()
    if token.startswith("Bearer "):
        token = token[len("Bearer "):].strip()
    # Accept the signature sent either as Authorization or a dedicated header
    digest = hashlib.sha256(body).digest()
    expected = base64.b64encode(
        __import__("hmac").new(LIVEKIT_WEBHOOK_SECRET.encode(), body, hashlib.sha256).digest()
    ).decode()
    return token == expected


# ============================================================
# HELPERS
# ============================================================

def _get_settings_for_class(db: Session, class_id: int) -> models.AttendanceSettings:
    settings = db.query(models.AttendanceSettings).filter(
        models.AttendanceSettings.class_id == class_id
    ).first()
    if not settings:
        # Return a transient default (not persisted) so callers can read thresholds
        settings = models.AttendanceSettings(
            class_id=class_id,
            present_threshold_percent=DEFAULT_PRESENT_THRESHOLD_PERCENT,
            late_after_minutes=DEFAULT_LATE_AFTER_MINUTES,
        )
    return settings


def _find_student_by_identity(db: Session, identity: str) -> Optional[models.StudentProfile]:
    """LiveKit identity for a student is their student_number (e.g. STU-2026-000001)."""
    if not identity:
        return None
    identity = identity.strip().upper()
    return db.query(models.StudentProfile).filter(
        models.StudentProfile.student_number == identity
    ).first()


def _resolve_live_session(db: Session, room_name: str) -> Optional[models.LiveSession]:
    """LiveKit room name == live_code."""
    if not room_name:
        return None
    return db.query(models.LiveSession).filter(
        models.LiveSession.live_code == room_name
    ).first()


def _update_status_if_needed(
    db: Session,
    attendance: models.LessonAttendance,
    session: models.LiveSession,
) -> None:
    """Recompute present/late/absent from timestamps and lesson duration."""
    if attendance.manual_override:
        return
    if attendance.joined_at is None:
        # Never joined
        if attendance.status not in ("excused",):
            attendance.status = "absent"
        return

    settings = _get_settings_for_class(db, session.class_id)
    late_minutes = settings.late_after_minutes or DEFAULT_LATE_AFTER_MINUTES
    present_threshold = settings.present_threshold_percent or DEFAULT_PRESENT_THRESHOLD_PERCENT

    session_start = session.created_at or attendance.joined_at

    # Late if joined more than N minutes after session started
    joined_delay_min = (attendance.joined_at - session_start).total_seconds() / 60.0
    is_late = joined_delay_min > late_minutes

    # Duration — session end (if exists) else now
    session_end = attendance.left_at or _now()
    if session_end < session_start:
        session_end = session_start
    session_duration_s = max(1, int((session_end - session_start).total_seconds()))
    joined_duration_s = attendance.total_seconds or 0

    percent_attended = 100.0 * joined_duration_s / session_duration_s

    # If they left and it's less than threshold, they were absent
    if attendance.left_at is not None and percent_attended < present_threshold:
        attendance.status = "absent"
    elif is_late:
        attendance.status = "late"
    else:
        attendance.status = "present"


def _attendance_to_student_row(a: models.LessonAttendance) -> dict:
    sp = a.student
    return {
        "attendance_id": a.id,
        "student_profile_id": a.student_profile_id,
        "student_number": sp.student_number if sp else "",
        "student_name": sp.full_name if sp else "",
        "status": a.status,
        "joined_at": _iso(a.joined_at),
        "left_at": _iso(a.left_at),
        "total_seconds": a.total_seconds or 0,
        "total_minutes": round((a.total_seconds or 0) / 60.0, 2),
        "manual_override": a.manual_override,
        "manual_note": a.manual_note,
        "marked_at": _iso(a.marked_at),
        "message": None,
    }


def _log_event(db: Session, attendance_id: int, event_type: str, source: str = "webhook", note: Optional[str] = None):
    ev = models.AttendanceEvent(
        attendance_id=attendance_id,
        event_type=event_type,
        source=source,
        note=note,
        at=_now(),
    )
    db.add(ev)


def _get_or_create_attendance(
    db: Session,
    session: models.LiveSession,
    student_profile: models.StudentProfile,
) -> models.LessonAttendance:
    att = db.query(models.LessonAttendance).filter(
        models.LessonAttendance.live_session_id == session.id,
        models.LessonAttendance.student_profile_id == student_profile.id,
    ).first()
    if att:
        return att
    att = models.LessonAttendance(
        live_session_id=session.id,
        class_id=session.class_id,
        student_profile_id=student_profile.id,
        status="present",
        joined_at=None,
        total_seconds=0,
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    return att


# ============================================================
# LIVEKIT WEBHOOK — POST /livekit/webhook
# ============================================================
# LiveKit Cloud calls this endpoint on participant_joined / participant_left.

@router.post("/livekit/webhook")
async def livekit_webhook(
    request: Request,
    authorization: Optional[str] = Header(None),
    livekit_signature: Optional[str] = Header(None, alias="LiveKit-Signature"),
    db: Session = Depends(get_db),
):
    # Read raw body (needed for HMAC verification and JSON parsing)
    body = await request.body()
    sig_header = authorization or livekit_signature

    if not _verify_livekit_signature(body, sig_header):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    event_type = payload.get("event") or ""
    room = payload.get("room") or {}
    participant = payload.get("participant") or {}

    room_name = room.get("name") or payload.get("roomName") or ""
    identity = participant.get("identity") or ""

    # Only handle student identities (STU-...). Teachers are not tracked.
    if not identity.upper().startswith("STU-"):
        return {"status": "ignored", "reason": "not_student_identity"}

    session = _resolve_live_session(db, room_name)
    if not session:
        return {"status": "ignored", "reason": "session_not_found"}

    student = _find_student_by_identity(db, identity)
    if not student:
        return {"status": "ignored", "reason": "student_not_found"}

    att = _get_or_create_attendance(db, session, student)

    now = _now()

    if event_type in ("participant_joined", "room_started"):
        if att.joined_at is None:
            att.joined_at = now
            _log_event(db, att.id, "joined")
        # recompute status
        _update_status_if_needed(db, att, session)
        att.updated_at = now
        db.commit()
        return {"status": "ok", "event": "joined", "attendance_id": att.id}

    elif event_type in ("participant_left", "room_finished"):
        # If they hadn't joined yet (rare — e.g., token issued but never connected), ignore.
        if att.joined_at is None:
            return {"status": "ignored", "reason": "never_joined"}

        # Compute duration since last recorded point
        last_point = att.left_at or att.joined_at
        # If re-joining after a disconnect, add the elapsed time
        delta_s = int((now - last_point).total_seconds())
        if delta_s > 0:
            att.total_seconds = (att.total_seconds or 0) + delta_s
        att.left_at = now
        _log_event(db, att.id, "left")
        _update_status_if_needed(db, att, session)
        att.updated_at = now
        db.commit()
        return {"status": "ok", "event": "left", "attendance_id": att.id}

    return {"status": "ignored", "reason": f"unhandled_event:{event_type}"}


# ============================================================
# TEACHER — ATTENDANCE VIEWS
# ============================================================

@router.get("/classes/{class_id}/attendance", response_model=ClassAttendanceSummaryResponse)
def class_attendance_summary(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can view attendance")
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    # Enrolled students
    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_obj.id
    ).all()
    student_ids = [e.student_profile_id for e in enrolments]

    # Completed/started sessions for this class
    sessions = db.query(models.LiveSession).filter(
        models.LiveSession.class_id == class_obj.id
    ).all()
    session_ids = [s.id for s in sessions]

    # All attendance rows for those sessions
    attendance_rows = db.query(models.LessonAttendance).filter(
        models.LessonAttendance.live_session_id.in_(session_ids)
    ).all() if session_ids else []

    # Build per-student summary
    by_student = {}
    for a in attendance_rows:
        by_student.setdefault(a.student_profile_id, []).append(a)

    students_summary = []
    total_percent = 0.0
    for e in enrolments:
        sp = e.student
        rows = by_student.get(sp.id, [])
        total = len(sessions)
        attended = sum(1 for r in rows if r.status in ("present", "late"))
        percent = (100.0 * attended / total) if total > 0 else 0.0
        total_percent += percent
        students_summary.append({
            "student_profile_id": sp.id,
            "student_number": sp.student_number,
            "student_name": sp.full_name,
            "sessions_attended": attended,
            "sessions_total": total,
            "percent": round(percent, 2),
        })

    avg = round(total_percent / len(enrolments), 2) if enrolments else 0.0
    students_summary.sort(key=lambda x: x["student_name"])

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "total_students": len(enrolments),
        "total_sessions": len(sessions),
        "average_attendance_percent": avg,
        "students": students_summary,
        "message": None,
    }


@router.get("/classes/{class_id}/live-sessions", response_model=dict)
def list_class_live_sessions(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """List live sessions for a class so the teacher can pick one to inspect attendance."""
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can use this endpoint")
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    sessions = db.query(models.LiveSession).filter(
        models.LiveSession.class_id == class_obj.id
    ).order_by(models.LiveSession.created_at.desc()).all()

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "total_sessions": len(sessions),
        "sessions": [
            {
                "live_session_id": s.id,
                "live_code": s.live_code,
                "created_at": _iso(s.created_at),
                "is_active": s.is_active,
            }
            for s in sessions
        ],
    }


@router.get("/live-sessions/{session_id}/attendance", response_model=LessonAttendanceResponse)
def lesson_attendance(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can view attendance")
    session = db.query(models.LiveSession).filter(models.LiveSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Live session not found")
    class_obj = db.query(models.Class).filter(models.Class.id == session.class_id).first()
    if not class_obj or class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    # Enrolled students
    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == session.class_id
    ).all()
    students = [e.student for e in enrolments]

    # Existing attendance rows
    rows = db.query(models.LessonAttendance).filter(
        models.LessonAttendance.live_session_id == session.id
    ).all()
    by_student = {r.student_profile_id: r for r in rows}

    # Build output list — include students who never connected as absent
    out_rows = []
    present_count = late_count = absent_count = excused_count = 0
    for sp in students:
        att = by_student.get(sp.id)
        if att:
            row = _attendance_to_student_row(att)
        else:
            row = {
                "attendance_id": None,
                "student_profile_id": sp.id,
                "student_number": sp.student_number,
                "student_name": sp.full_name,
                "status": "absent",
                "joined_at": None,
                "left_at": None,
                "total_seconds": 0,
                "total_minutes": 0.0,
                "manual_override": False,
                "manual_note": None,
                "marked_at": None,
                "message": None,
            }
        if row["status"] == "present":
            present_count += 1
        elif row["status"] == "late":
            late_count += 1
        elif row["status"] == "excused":
            excused_count += 1
        else:
            absent_count += 1
        out_rows.append(row)

    out_rows.sort(key=lambda r: r["student_name"])

    return {
        "live_session_id": session.id,
        "live_code": session.live_code,
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "started_at": _iso(session.created_at),
        "ended_at": None if session.is_active else _iso(session.created_at),
        "is_active": session.is_active,
        "total_students": len(students),
        "present_count": present_count,
        "absent_count": absent_count,
        "late_count": late_count,
        "excused_count": excused_count,
        "rows": out_rows,
        "message": None,
    }


@router.post("/attendance/{attendance_id}/manual", response_model=ManualAttendanceResponse)
def manual_override_attendance(
    attendance_id: int,
    request: ManualAttendanceRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can override attendance")
    att = db.query(models.LessonAttendance).filter(
        models.LessonAttendance.id == attendance_id
    ).first()
    if not att:
        raise HTTPException(status_code=404, detail="Attendance record not found")
    class_obj = db.query(models.Class).filter(models.Class.id == att.class_id).first()
    if not class_obj or class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    status_norm = (request.status or "").lower()
    if status_norm not in ("present", "late", "absent", "excused"):
        raise HTTPException(status_code=400, detail="Status must be present, late, absent or excused")

    att.status = status_norm
    att.manual_override = True
    att.manual_note = request.note
    att.marked_by = current_user.id
    att.marked_at = _now()
    att.updated_at = _now()

    _log_event(db, att.id, "manual", source="manual", note=f"set to {status_norm}")
    db.commit()
    db.refresh(att)

    sp = att.student
    return {
        "id": att.id,
        "live_session_id": att.live_session_id,
        "student_profile_id": att.student_profile_id,
        "student_number": sp.student_number if sp else None,
        "student_name": sp.full_name if sp else None,
        "status": att.status,
        "manual_override": att.manual_override,
        "manual_note": att.manual_note,
        "marked_at": _iso(att.marked_at),
        "message": "Attendance updated.",
    }


@router.post("/live-sessions/{session_id}/attendance/mark-absent/{student_profile_id}", response_model=ManualAttendanceResponse)
def mark_absent_for_missing_student(
    session_id: int,
    student_profile_id: int,
    request: ManualAttendanceRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Create/override an attendance row for a student who never connected (or to excuse)."""
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can override attendance")
    session = db.query(models.LiveSession).filter(models.LiveSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Live session not found")
    class_obj = db.query(models.Class).filter(models.Class.id == session.class_id).first()
    if not class_obj or class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    student = db.query(models.StudentProfile).filter(
        models.StudentProfile.id == student_profile_id
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    att = db.query(models.LessonAttendance).filter(
        models.LessonAttendance.live_session_id == session.id,
        models.LessonAttendance.student_profile_id == student.id,
    ).first()
    if not att:
        att = models.LessonAttendance(
            live_session_id=session.id,
            class_id=session.class_id,
            student_profile_id=student.id,
            status="absent",
            total_seconds=0,
        )
        db.add(att)
        db.commit()
        db.refresh(att)

    status_norm = (request.status or "absent").lower()
    if status_norm not in ("present", "late", "absent", "excused"):
        raise HTTPException(status_code=400, detail="Invalid status")

    att.status = status_norm
    att.manual_override = True
    att.manual_note = request.note
    att.marked_by = current_user.id
    att.marked_at = _now()
    att.updated_at = _now()
    _log_event(db, att.id, "manual", source="manual", note=f"set to {status_norm}")
    db.commit()
    db.refresh(att)

    return {
        "id": att.id,
        "live_session_id": att.live_session_id,
        "student_profile_id": att.student_profile_id,
        "student_number": student.student_number,
        "student_name": student.full_name,
        "status": att.status,
        "manual_override": att.manual_override,
        "manual_note": att.manual_note,
        "marked_at": _iso(att.marked_at),
        "message": "Attendance updated.",
    }


# ============================================================
# STUDENT — ATTENDANCE VIEWS
# ============================================================

@router.get("/student/attendance", response_model=StudentAttendanceResponse)
def student_attendance(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can view their attendance")
    profile = db.query(models.StudentProfile).filter(
        models.StudentProfile.user_id == current_user.id
    ).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found")

    rows = db.query(models.LessonAttendance).filter(
        models.LessonAttendance.student_profile_id == profile.id
    ).order_by(models.LessonAttendance.joined_at.desc().nulls_last()).all()

    items = []
    present = late = absent = excused = 0
    for a in rows:
        session = a.live_session
        class_obj = a.school_class
        if a.status == "present":
            present += 1
        elif a.status == "late":
            late += 1
        elif a.status == "excused":
            excused += 1
        else:
            absent += 1
        items.append({
            "attendance_id": a.id,
            "live_session_id": a.live_session_id,
            "live_code": session.live_code if session else None,
            "class_id": a.class_id,
            "class_name": class_obj.name if class_obj else None,
            "joined_at": _iso(a.joined_at),
            "left_at": _iso(a.left_at),
            "total_seconds": a.total_seconds or 0,
            "total_minutes": round((a.total_seconds or 0) / 60.0, 2),
            "status": a.status,
            "manual_override": a.manual_override,
            "manual_note": a.manual_note,
        })

    total = len(rows)
    attended = present + late
    percent = round((100.0 * attended / total), 2) if total > 0 else 0.0

    return {
        "student_number": profile.student_number,
        "student_name": profile.full_name,
        "total_sessions": total,
        "present": present,
        "late": late,
        "absent": absent,
        "excused": excused,
        "attendance_percent": percent,
        "items": items,
        "message": None,
    }


@router.get("/student/classes/{class_id}/attendance", response_model=StudentClassAttendanceResponse)
def student_class_attendance(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can view their attendance")
    profile = db.query(models.StudentProfile).filter(
        models.StudentProfile.user_id == current_user.id
    ).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found")

    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")

    # Must be enrolled in this class
    enrolment = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_id,
        models.ClassEnrolment.student_profile_id == profile.id,
    ).first()
    if not enrolment:
        raise HTTPException(status_code=403, detail="You are not enrolled in this class")

    rows = db.query(models.LessonAttendance).filter(
        models.LessonAttendance.student_profile_id == profile.id,
        models.LessonAttendance.class_id == class_id,
    ).order_by(models.LessonAttendance.joined_at.desc().nulls_last()).all()

    items = []
    present = late = absent = excused = 0
    for a in rows:
        session = a.live_session
        if a.status == "present":
            present += 1
        elif a.status == "late":
            late += 1
        elif a.status == "excused":
            excused += 1
        else:
            absent += 1
        items.append({
            "attendance_id": a.id,
            "live_session_id": a.live_session_id,
            "live_code": session.live_code if session else None,
            "class_id": a.class_id,
            "class_name": class_obj.name,
            "joined_at": _iso(a.joined_at),
            "left_at": _iso(a.left_at),
            "total_seconds": a.total_seconds or 0,
            "total_minutes": round((a.total_seconds or 0) / 60.0, 2),
            "status": a.status,
            "manual_override": a.manual_override,
            "manual_note": a.manual_note,
        })

    # Also count sessions where the student has no attendance record but was enrolled
    # (i.e., lessons they missed completely)
    sessions_in_class = db.query(models.LiveSession).filter(
        models.LiveSession.class_id == class_id
    ).all()
    session_ids = {s.id for s in sessions_in_class}
    recorded_session_ids = {a.live_session_id for a in rows}

    for s in sessions_in_class:
        if s.id not in recorded_session_ids:
            absent += 1
            items.append({
                "attendance_id": 0,
                "live_session_id": s.id,
                "live_code": s.live_code,
                "class_id": class_obj.id,
                "class_name": class_obj.name,
                "joined_at": None,
                "left_at": None,
                "total_seconds": 0,
                "total_minutes": 0.0,
                "status": "absent",
                "manual_override": False,
                "manual_note": None,
            })

    total = len(items)
    attended = present + late
    percent = round((100.0 * attended / total), 2) if total > 0 else 0.0

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "total_sessions": total,
        "present": present,
        "late": late,
        "absent": absent,
        "excused": excused,
        "attendance_percent": percent,
        "items": items,
        "message": None,
    }