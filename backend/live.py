import os
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from livekit import api
from database import SessionLocal
import models
from schemas.user_schema import JoinLiveRequest, JoinLiveResponse, EndLiveRequest
from auth import get_current_user

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/live/join-room", response_model=JoinLiveResponse)
def join_live_room(
    request: JoinLiveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # 1. Find the active live session
    live_session = db.query(models.LiveSession).filter(
        models.LiveSession.live_code == request.live_code,
        models.LiveSession.is_active == True
    ).first()

    if not live_session:
        raise HTTPException(status_code=404, detail="Invalid or expired Live Code")

    # 2. Determine the identity name (Teacher or Student Number)
    if current_user.role == "teacher":
        identity = f"Teacher-{current_user.id}"
    else:
        student = db.query(models.StudentProfile).filter(models.StudentProfile.user_id == current_user.id).first()
        identity = student.student_number

    # 3. Generate the LiveKit Token
    token = api.AccessToken(
        os.getenv("LIVEKIT_API_KEY"), 
        os.getenv("LIVEKIT_API_SECRET")
    )
    
    # 4. Grant permissions
    token.with_identity(identity)
    token.with_name(identity)
    token.with_grants(api.VideoGrants(
        room_join=True,
        room=request.live_code,
        can_publish=True,
        can_subscribe=True
    ))

    jwt_token = token.to_jwt()

    return {
        "token": jwt_token,
        "room_name": request.live_code,
        "identity": identity
    }

@router.post("/live/end-session")
def end_live_session(
    request: EndLiveRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # 1. Only teachers can end a session
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can end sessions")

    # 2. Find the active session
    live_session = db.query(models.LiveSession).filter(
        models.LiveSession.live_code == request.live_code,
        models.LiveSession.is_active == True
    ).first()

    if not live_session:
        raise HTTPException(status_code=404, detail="Active session not found")

    # 3. Verify the teacher owns the class
    class_obj = db.query(models.Class).filter(models.Class.id == live_session.class_id).first()
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only end your own sessions")

    # 4. End the session
    live_session.is_active = False
    db.commit()

    return {"message": "Live session ended successfully. The Live Code has expired."}