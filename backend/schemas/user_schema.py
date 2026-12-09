from pydantic import BaseModel, EmailStr

class TeacherRegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    nrc_number: str
    teaching_certificate_number: str
    school_name: str

class UserResponse(BaseModel):
    id: int
    email: str
    role: str
    message: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class StudentLoginRequest(BaseModel):
    student_number: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    role: str
    message: str

class PasswordChangeRequest(BaseModel):
    new_password: str

class ClassCreateRequest(BaseModel):
    name: str
    subject: str
    grade: str

class ClassResponse(BaseModel):
    id: int
    name: str
    subject: str
    grade: str
    class_code: str
    message: str

class NewStudentRequest(BaseModel):
    full_name: str
    gender: str
    phone_number: str | None = None

class NewStudentResponse(BaseModel):
    student_number: str
    temporary_password: str
    full_name: str
    class_name: str
    message: str

class AddExistingStudentRequest(BaseModel):
    student_number: str

class AddExistingStudentResponse(BaseModel):
    student_number: str
    full_name: str
    class_name: str
    message: str

class RegisterStudentInfo(BaseModel):
    student_number: str
    full_name: str

class ClassRegisterResponse(BaseModel):
    class_id: int
    class_name: str
    total_students: int
    students: list[RegisterStudentInfo]

class TopicCreateRequest(BaseModel):
    title: str
    notes_content: str | None = None

class TopicResponse(BaseModel):
    id: int
    title: str
    notes_content: str | None
    file_path: str | None
    message: str | None = None # Optional to prevent validation errors on lists

class TopicListResponse(BaseModel):
    class_id: int
    class_name: str
    total_topics: int
    topics: list[TopicResponse]

class StartLiveRequest(BaseModel):
    topic_id: int

class StartLiveResponse(BaseModel):
    live_code: str
    message: str

class JoinLiveRequest(BaseModel):
    live_code: str

class JoinLiveResponse(BaseModel):
    token: str
    room_name: str
    identity: str

class EndLiveRequest(BaseModel):
    live_code: str