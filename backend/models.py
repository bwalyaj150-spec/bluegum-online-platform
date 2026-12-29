from sqlalchemy import (
    Column, Integer, String, Boolean, ForeignKey, DateTime,
    Text, Float, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False) # 'student', 'teacher', 'admin'
    is_active = Column(Boolean, default=True)

    # Relationships
    student_profile = relationship("StudentProfile", back_populates="user", uselist=False)
    teacher_profile = relationship("TeacherProfile", back_populates="user", uselist=False)

class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    student_number = Column(String, unique=True, index=True, nullable=False) # STU-2026-000001
    full_name = Column(String, nullable=False)
    gender = Column(String, nullable=False)
    phone_number = Column(String, nullable=True)

    user = relationship("User", back_populates="student_profile")

class TeacherProfile(Base):
    __tablename__ = "teacher_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    full_name = Column(String, nullable=False)
    phone_number = Column(String, nullable=True)                 # NEW
    nrc_number = Column(String, unique=True, nullable=False)
    teaching_certificate_number = Column(String, unique=True, nullable=False)
    school_name = Column(String, nullable=False)
    is_verified = Column(Boolean, default=False)                 # Used later by the admin part
    approval_status = Column(String, default="pending")          # NEW: 'pending', 'approved', 'rejected'

    user = relationship("User", back_populates="teacher_profile")

class Class(Base):
    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    subject = Column(String, nullable=False)
    grade = Column(String, nullable=False)
    class_code = Column(String, unique=True, index=True, nullable=False)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    teacher = relationship("User")

class ClassEnrolment(Base):
    __tablename__ = "class_enrolments"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False)
    student_profile_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False)
    
    # Relationships
    school_class = relationship("Class")
    student = relationship("StudentProfile")

class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False)
    title = Column(String, nullable=False)
    notes_content = Column(String, nullable=True)
    file_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    school_class = relationship("Class")

class LiveSession(Base):
    __tablename__ = "live_sessions"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    live_code = Column(String, unique=True, index=True, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    school_class = relationship("Class")
    topic = relationship("Topic")


# ============================================================
# MODULE 1: ASSIGNMENTS AND EXAMINATIONS
# New tables only. create_all() creates them automatically.
# Existing tables above are untouched.
# ============================================================

class Assignment(Base):
    __tablename__ = "assignments"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False, index=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    instructions = Column(Text, nullable=True)

    attachment_url = Column(String, nullable=True)
    attachment_name = Column(String, nullable=True)

    publication_date = Column(DateTime, nullable=True)
    deadline = Column(DateTime, nullable=True)

    status = Column(String, default="draft", nullable=False, index=True)
    results_published = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    school_class = relationship("Class")
    teacher = relationship("User")
    submissions = relationship(
        "AssignmentSubmission",
        back_populates="assignment",
        cascade="all, delete-orphan",
    )


class AssignmentSubmission(Base):
    __tablename__ = "assignment_submissions"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False, index=True)
    student_profile_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False, index=True)

    submitted_at = Column(DateTime, default=datetime.utcnow)

    file_url = Column(String, nullable=True)
    file_name = Column(String, nullable=True)
    answer_text = Column(Text, nullable=True)

    status = Column(String, default="submitted", nullable=False)

    mark = Column(Float, nullable=True)
    feedback = Column(Text, nullable=True)

    marked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    marked_at = Column(DateTime, nullable=True)

    assignment = relationship("Assignment", back_populates="submissions")
    student = relationship("StudentProfile")
    marker = relationship("User")

    __table_args__ = (
        UniqueConstraint("assignment_id", "student_profile_id", name="uq_assignment_submission"),
    )


class Examination(Base):
    __tablename__ = "examinations"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False, index=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    title = Column(String, nullable=False)
    subject = Column(String, nullable=True)
    instructions = Column(Text, nullable=True)

    start_date = Column(DateTime, nullable=True)
    end_date = Column(DateTime, nullable=True)
    time_limit_minutes = Column(Integer, nullable=True)

    total_marks = Column(Float, default=0, nullable=False)
    allow_multiple_attempts = Column(Boolean, default=False, nullable=False)

    status = Column(String, default="draft", nullable=False, index=True)
    results_published = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    school_class = relationship("Class")
    teacher = relationship("User")
    questions = relationship(
        "ExamQuestion",
        back_populates="examination",
        cascade="all, delete-orphan",
        order_by="ExamQuestion.order_index",
    )
    attempts = relationship(
        "ExamAttempt",
        back_populates="examination",
        cascade="all, delete-orphan",
    )


class ExamQuestion(Base):
    __tablename__ = "exam_questions"

    id = Column(Integer, primary_key=True, index=True)
    examination_id = Column(Integer, ForeignKey("examinations.id"), nullable=False, index=True)

    question_type = Column(String, nullable=False)
    question_text = Column(Text, nullable=False)

    options = Column(Text, nullable=True)
    correct_answer = Column(Text, nullable=True)

    marks = Column(Float, default=1, nullable=False)
    order_index = Column(Integer, default=0, nullable=False)

    examination = relationship("Examination", back_populates="questions")
    responses = relationship(
        "ExamResponse",
        back_populates="question",
        cascade="all, delete-orphan",
    )


class ExamAttempt(Base):
    __tablename__ = "exam_attempts"

    id = Column(Integer, primary_key=True, index=True)
    examination_id = Column(Integer, ForeignKey("examinations.id"), nullable=False, index=True)
    student_profile_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False, index=True)

    attempt_number = Column(Integer, default=1, nullable=False)

    started_at = Column(DateTime, default=datetime.utcnow)
    submitted_at = Column(DateTime, nullable=True)

    status = Column(String, default="in_progress", nullable=False, index=True)

    total_score = Column(Float, nullable=True)
    marked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    marked_at = Column(DateTime, nullable=True)

    examination = relationship("Examination", back_populates="attempts")
    student = relationship("StudentProfile")
    marker = relationship("User")
    responses = relationship(
        "ExamResponse",
        back_populates="attempt",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint(
            "examination_id", "student_profile_id", "attempt_number",
            name="uq_exam_attempt",
        ),
    )


class ExamResponse(Base):
    __tablename__ = "exam_responses"

    id = Column(Integer, primary_key=True, index=True)
    attempt_id = Column(Integer, ForeignKey("exam_attempts.id"), nullable=False, index=True)
    question_id = Column(Integer, ForeignKey("exam_questions.id"), nullable=False, index=True)

    student_answer = Column(Text, nullable=True)

    awarded_marks = Column(Float, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    feedback = Column(Text, nullable=True)

    marked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    marked_at = Column(DateTime, nullable=True)

    attempt = relationship("ExamAttempt", back_populates="responses")
    question = relationship("ExamQuestion", back_populates="responses")

    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_exam_response"),
    )


# ============================================================
# MODULE 2: ATTENDANCE MANAGEMENT
# New tables only. create_all() creates them automatically.
# Existing tables above are untouched.
# ============================================================

class LessonAttendance(Base):
    __tablename__ = "lesson_attendance"

    id = Column(Integer, primary_key=True, index=True)
    live_session_id = Column(Integer, ForeignKey("live_sessions.id"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False, index=True)
    student_profile_id = Column(Integer, ForeignKey("student_profiles.id"), nullable=False, index=True)

    joined_at = Column(DateTime, nullable=True)       # first join, backend UTC
    left_at = Column(DateTime, nullable=True)         # last leave, backend UTC
    total_seconds = Column(Integer, default=0, nullable=False)

    # 'present' | 'late' | 'absent' | 'excused'
    status = Column(String, default="present", nullable=False, index=True)

    # Manual override by teacher
    manual_override = Column(Boolean, default=False, nullable=False)
    manual_note = Column(String, nullable=True)
    marked_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    marked_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    live_session = relationship("LiveSession")
    school_class = relationship("Class")
    student = relationship("StudentProfile")
    marker = relationship("User")

    # One attendance row per student per live session
    __table_args__ = (
        UniqueConstraint("live_session_id", "student_profile_id", name="uq_attendance_session_student"),
    )


class AttendanceEvent(Base):
    __tablename__ = "attendance_events"

    id = Column(Integer, primary_key=True, index=True)
    attendance_id = Column(Integer, ForeignKey("lesson_attendance.id"), nullable=False, index=True)

    # 'joined' | 'left' | 'manual'
    event_type = Column(String, nullable=False)
    at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    source = Column(String, default="webhook", nullable=False)  # 'webhook' | 'manual'
    note = Column(String, nullable=True)

    attendance = relationship("LessonAttendance")


class AttendanceSettings(Base):
    __tablename__ = "attendance_settings"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), unique=True, nullable=False, index=True)

    # Percentage of lesson duration needed to be marked 'present' (default 60)
    present_threshold_percent = Column(Integer, default=60, nullable=False)
    # Joined more than this many minutes after lesson started -> 'late' (default 5)
    late_after_minutes = Column(Integer, default=5, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    school_class = relationship("Class")


# ============================================================
# MODULE 3: ACADEMIC PERFORMANCE TRACKING
# New table only. create_all() creates it automatically.
# Existing tables above are untouched.
# ============================================================

class GradingConfig(Base):
    __tablename__ = "grading_configs"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), unique=True, nullable=False, index=True)

    # JSON-encoded list of thresholds, e.g.:
    # [{"grade":"A","min":80},{"grade":"B","min":70},{"grade":"C","min":60},
    #  {"grade":"D","min":50},{"grade":"F","min":0}]
    grades_json = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    school_class = relationship("Class")


# ============================================================
# MODULE 4: COMMUNICATION & NOTIFICATIONS
# New tables only. create_all() creates them automatically.
# Existing tables above are untouched.
# ============================================================

class Announcement(Base):
    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False, index=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    body = Column(Text, nullable=True)

    # NULL = the entire class. Set = one specific student.
    target_student_profile_id = Column(
        Integer, ForeignKey("student_profiles.id"), nullable=True, index=True
    )

    created_at = Column(DateTime, default=datetime.utcnow)

    school_class = relationship("Class")
    teacher = relationship("User")
    target_student = relationship("StudentProfile")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    # Optional scoping — a class the notification relates to
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=True, index=True)

    # 'announcement' | 'new_material' | 'new_assignment' | 'assignment_deadline'
    # 'exam_announcement' | 'exam_result' | 'live_lesson' | 'academic_update' | 'deadline'
    category = Column(String, nullable=False, index=True)

    title = Column(String, nullable=False)
    body = Column(Text, nullable=True)

    # Reference to the related object — e.g. ('assignment', 17) → assignment id 17
    related_type = Column(String, nullable=True)   # 'assignment' | 'exam' | 'note' | 'live' | 'announcement'
    related_id = Column(Integer, nullable=True)

    is_read = Column(Boolean, default=False, nullable=False, index=True)
    read_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    user = relationship("User")
    school_class = relationship("Class")
