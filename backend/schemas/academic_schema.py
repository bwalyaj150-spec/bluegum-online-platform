from pydantic import BaseModel
from typing import Optional, List


# ------------------------------------------------------------
# GRADING CONFIG
# ------------------------------------------------------------

class GradeThreshold(BaseModel):
    grade: str
    min: float


class GradingConfigResponse(BaseModel):
    class_id: int
    grades: List[GradeThreshold]
    is_default: bool = False
    message: Optional[str] = None


class GradingConfigUpdate(BaseModel):
    grades: List[GradeThreshold]


# ------------------------------------------------------------
# TEACHER — CLASS PERFORMANCE OVERVIEW
# ------------------------------------------------------------

class StudentPerformanceRow(BaseModel):
    student_profile_id: int
    student_number: str
    student_name: str
    assignments_submitted: int = 0
    assignments_total: int = 0
    assignments_avg_percent: Optional[float] = None
    exams_attempted: int = 0
    exams_total: int = 0
    exams_avg_percent: Optional[float] = None
    overall_avg_percent: Optional[float] = None
    letter_grade: Optional[str] = None
    attendance_percent: Optional[float] = None


class ClassPerformanceResponse(BaseModel):
    class_id: int
    class_name: str
    subject: Optional[str] = None
    grade: Optional[str] = None
    total_students: int = 0
    total_assignments: int = 0
    total_exams: int = 0
    assignment_completion_rate: float = 0
    exam_participation_rate: float = 0
    class_average_percent: Optional[float] = None
    highest_percent: Optional[float] = None
    lowest_percent: Optional[float] = None
    students: List[StudentPerformanceRow]
    trend: List[dict] = []       # [{label, date, average_percent}]
    grade_distribution: List[dict] = []  # [{grade, count}]
    message: Optional[str] = None


# ------------------------------------------------------------
# TEACHER — ONE STUDENT DETAIL IN A CLASS
# ------------------------------------------------------------

class StudentAssessmentItem(BaseModel):
    kind: str                    # 'assignment' | 'exam'
    ref_id: int
    title: str
    score: Optional[float] = None
    total: Optional[float] = None
    percent: Optional[float] = None
    feedback: Optional[str] = None
    submitted_at: Optional[str] = None
    marked_at: Optional[str] = None


class StudentPerformanceDetailResponse(BaseModel):
    class_id: int
    class_name: str
    student_profile_id: int
    student_number: str
    student_name: str
    assignments_avg_percent: Optional[float] = None
    exams_avg_percent: Optional[float] = None
    overall_avg_percent: Optional[float] = None
    letter_grade: Optional[str] = None
    attendance_percent: Optional[float] = None
    items: List[StudentAssessmentItem]
    message: Optional[str] = None


# ------------------------------------------------------------
# STUDENT — OWN PERFORMANCE
# ------------------------------------------------------------

class StudentClassPerformance(BaseModel):
    class_id: int
    class_name: str
    subject: Optional[str] = None
    teacher_name: Optional[str] = None
    assignments_avg_percent: Optional[float] = None
    exams_avg_percent: Optional[float] = None
    overall_avg_percent: Optional[float] = None
    letter_grade: Optional[str] = None
    attendance_percent: Optional[float] = None
    items: List[StudentAssessmentItem] = []


class StudentOverallPerformanceResponse(BaseModel):
    student_number: Optional[str] = None
    student_name: Optional[str] = None
    overall_avg_percent: Optional[float] = None
    letter_grade: Optional[str] = None
    attendance_percent: Optional[float] = None
    classes: List[StudentClassPerformance] = []
    message: Optional[str] = None