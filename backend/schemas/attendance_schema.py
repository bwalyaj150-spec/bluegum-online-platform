from pydantic import BaseModel
from typing import Optional, List


# ------------------------------------------------------------
# LIVEKIT WEBHOOK
# ------------------------------------------------------------

class LiveKitWebhookEvent(BaseModel):
    event: Optional[str] = None
    room: Optional[dict] = None
    participant: Optional[dict] = None
    createdAt: Optional[str] = None


# ------------------------------------------------------------
# ATTENDANCE — TEACHER VIEWS
# ------------------------------------------------------------

class AttendanceStudentRow(BaseModel):
    attendance_id: Optional[int] = None
    student_profile_id: int
    student_number: str
    student_name: str
    status: str
    joined_at: Optional[str] = None
    left_at: Optional[str] = None
    total_seconds: int = 0
    total_minutes: float = 0
    manual_override: bool = False
    manual_note: Optional[str] = None
    marked_at: Optional[str] = None
    message: Optional[str] = None


class ClassAttendanceSummaryResponse(BaseModel):
    class_id: int
    class_name: str
    total_students: int
    total_sessions: int
    average_attendance_percent: float = 0
    students: List[dict]  # per-student summary {student_number, student_name, sessions_attended, sessions_total, percent}
    message: Optional[str] = None


class LessonAttendanceResponse(BaseModel):
    live_session_id: int
    live_code: str
    class_id: int
    class_name: str
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    is_active: bool
    total_students: int
    present_count: int
    absent_count: int
    late_count: int
    excused_count: int
    rows: List[AttendanceStudentRow]
    message: Optional[str] = None


# ------------------------------------------------------------
# MANUAL OVERRIDE
# ------------------------------------------------------------

class ManualAttendanceRequest(BaseModel):
    status: str          # 'present' | 'late' | 'absent' | 'excused'
    note: Optional[str] = None


class ManualAttendanceResponse(BaseModel):
    id: int
    live_session_id: int
    student_profile_id: int
    student_number: Optional[str] = None
    student_name: Optional[str] = None
    status: str
    manual_override: bool
    manual_note: Optional[str] = None
    marked_at: Optional[str] = None
    message: str


# ------------------------------------------------------------
# STUDENT VIEW
# ------------------------------------------------------------

class StudentAttendanceItem(BaseModel):
    attendance_id: int
    live_session_id: int
    live_code: Optional[str] = None
    class_id: int
    class_name: Optional[str] = None
    joined_at: Optional[str] = None
    left_at: Optional[str] = None
    total_seconds: int = 0
    total_minutes: float = 0
    status: str
    manual_override: bool = False
    manual_note: Optional[str] = None


class StudentAttendanceResponse(BaseModel):
    student_number: Optional[str] = None
    student_name: Optional[str] = None
    total_sessions: int = 0
    present: int = 0
    late: int = 0
    absent: int = 0
    excused: int = 0
    attendance_percent: float = 0
    items: List[StudentAttendanceItem]
    message: Optional[str] = None


# ------------------------------------------------------------
# PER-CLASS STUDENT SUMMARY (for student's own view per class)
# ------------------------------------------------------------

class StudentClassAttendanceResponse(BaseModel):
    class_id: int
    class_name: str
    total_sessions: int = 0
    present: int = 0
    late: int = 0
    absent: int = 0
    excused: int = 0
    attendance_percent: float = 0
    items: List[StudentAttendanceItem]
    message: Optional[str] = None