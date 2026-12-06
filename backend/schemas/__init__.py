from pydantic import BaseModel, EmailStr
from typing import Optional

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