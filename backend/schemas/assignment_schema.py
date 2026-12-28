from pydantic import BaseModel
from typing import Optional, List


# ------------------------------------------------------------
# ASSIGNMENTS
# ------------------------------------------------------------

class AssignmentCreateRequest(BaseModel):
    title: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    publication_date: Optional[str] = None
    deadline: Optional[str] = None
    status: Optional[str] = "draft"


class AssignmentUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    instructions: Optional[str] = None
    publication_date: Optional[str] = None
    deadline: Optional[str] = None
    status: Optional[str] = None


class AssignmentResponse(BaseModel):
    id: int
    class_id: int
    teacher_id: int
    title: str
    description: Optional[str]
    instructions: Optional[str]
    attachment_url: Optional[str]
    attachment_name: Optional[str]
    publication_date: Optional[str]
    deadline: Optional[str]
    status: str
    results_published: bool
    created_at: Optional[str]
    updated_at: Optional[str]
    message: Optional[str] = None


class AssignmentListResponse(BaseModel):
    class_id: int
    class_name: str
    total_assignments: int
    assignments: List[AssignmentResponse]


class AssignmentSubmissionResponse(BaseModel):
    id: int
    assignment_id: int
    student_profile_id: int
    student_number: Optional[str] = None
    student_name: Optional[str] = None
    submitted_at: Optional[str]
    file_url: Optional[str]
    file_name: Optional[str]
    answer_text: Optional[str]
    status: str
    mark: Optional[float]
    feedback: Optional[str]
    marked_at: Optional[str]
    message: Optional[str] = None


class SubmissionListResponse(BaseModel):
    assignment_id: int
    assignment_title: str
    total_submissions: int
    submissions: List[AssignmentSubmissionResponse]


class MarkSubmissionRequest(BaseModel):
    mark: float
    feedback: Optional[str] = None


# ------------------------------------------------------------
# EXAMINATIONS
# ------------------------------------------------------------

class ExaminationCreateRequest(BaseModel):
    title: str
    subject: Optional[str] = None
    instructions: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    time_limit_minutes: Optional[int] = None
    allow_multiple_attempts: Optional[bool] = False
    status: Optional[str] = "draft"


class ExaminationUpdateRequest(BaseModel):
    title: Optional[str] = None
    subject: Optional[str] = None
    instructions: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    time_limit_minutes: Optional[int] = None
    allow_multiple_attempts: Optional[bool] = None
    status: Optional[str] = None


class ExaminationResponse(BaseModel):
    id: int
    class_id: int
    teacher_id: int
    title: str
    subject: Optional[str]
    instructions: Optional[str]
    start_date: Optional[str]
    end_date: Optional[str]
    time_limit_minutes: Optional[int]
    total_marks: float
    allow_multiple_attempts: bool
    status: str
    results_published: bool
    question_count: Optional[int] = None
    created_at: Optional[str]
    updated_at: Optional[str]
    message: Optional[str] = None


class ExaminationListResponse(BaseModel):
    class_id: int
    class_name: str
    total_examinations: int
    examinations: List[ExaminationResponse]


class ExamQuestionCreateRequest(BaseModel):
    question_type: str
    question_text: str
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    marks: float = 1
    order_index: int = 0


class ExamQuestionUpdateRequest(BaseModel):
    question_type: Optional[str] = None
    question_text: Optional[str] = None
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    marks: Optional[float] = None
    order_index: Optional[int] = None


class ExamQuestionResponse(BaseModel):
    id: int
    examination_id: int
    question_type: str
    question_text: str
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    marks: float
    order_index: int
    message: Optional[str] = None


class ExamAttemptResponse(BaseModel):
    id: int
    examination_id: int
    student_profile_id: int
    student_number: Optional[str] = None
    student_name: Optional[str] = None
    attempt_number: int
    started_at: Optional[str]
    submitted_at: Optional[str]
    status: str
    total_score: Optional[float]
    message: Optional[str] = None


class ExamStartResponse(BaseModel):
    attempt_id: int
    examination_id: int
    title: str
    instructions: Optional[str]
    time_limit_minutes: Optional[int]
    started_at: str
    expires_at: Optional[str]
    total_marks: float
    questions: List[ExamQuestionResponse]
    message: Optional[str] = None


class ExamAnswerRequest(BaseModel):
    question_id: int
    answer: Optional[str] = None


class ExamSubmitRequest(BaseModel):
    answers: Optional[List[ExamAnswerRequest]] = None


class ExamSubmitResponse(BaseModel):
    attempt_id: int
    status: str
    auto_marked_score: Optional[float] = None
    requires_manual_marking: bool = False
    message: str


class ExamMarkResponse(BaseModel):
    id: int
    attempt_id: int
    question_id: int
    question_text: str
    student_answer: Optional[str]
    awarded_marks: Optional[float]
    is_correct: Optional[bool]
    feedback: Optional[str]
    marks_possible: float
    message: Optional[str] = None


class ExamAttemptDetailResponse(BaseModel):
    attempt_id: int
    examination_id: int
    examination_title: str
    student_number: Optional[str]
    student_name: Optional[str]
    status: str
    total_score: Optional[float]
    total_marks: float
    responses: List[ExamMarkResponse]
    message: Optional[str] = None


class MarkExamResponseRequest(BaseModel):
    awarded_marks: float
    feedback: Optional[str] = None


class StudentExamResultResponse(BaseModel):
    examination_id: int
    examination_title: str
    attempt_id: int
    total_marks: float
    total_score: Optional[float]
    status: str
    results_published: bool
    message: Optional[str] = None