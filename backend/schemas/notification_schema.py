from pydantic import BaseModel
from typing import Optional, List


# ------------------------------------------------------------
# TEACHER — ANNOUNCEMENTS
# ------------------------------------------------------------

class AnnouncementCreateRequest(BaseModel):
    title: str
    body: Optional[str] = None
    target_student_profile_id: Optional[int] = None   # NULL -> whole class


class AnnouncementResponse(BaseModel):
    id: int
    class_id: int
    class_name: Optional[str] = None
    teacher_id: int
    title: str
    body: Optional[str]
    target_student_profile_id: Optional[int] = None
    target_student_name: Optional[str] = None
    created_at: Optional[str] = None
    message: Optional[str] = None


class AnnouncementListResponse(BaseModel):
    class_id: int
    class_name: str
    total: int
    announcements: List[AnnouncementResponse]


# ------------------------------------------------------------
# NOTIFICATIONS — COMMON
# ------------------------------------------------------------

class NotificationResponse(BaseModel):
    id: int
    user_id: int
    class_id: Optional[int] = None
    class_name: Optional[str] = None
    category: str
    title: str
    body: Optional[str] = None
    related_type: Optional[str] = None
    related_id: Optional[int] = None
    is_read: bool
    read_at: Optional[str] = None
    created_at: Optional[str] = None
    message: Optional[str] = None


class NotificationListResponse(BaseModel):
    total: int
    unread: int
    notifications: List[NotificationResponse]
    message: Optional[str] = None


class UnreadCountResponse(BaseModel):
    unread: int


class NotificationActionResponse(BaseModel):
    success: bool
    message: str