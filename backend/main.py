import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from database import engine, Base
import models
from migrations import run_migrations
from auth import router as auth_router
from classes import router as classes_router
from students import router as students_router
from live import router as live_router
from slides import router as slides_router
from assignments import router as assignments_router   # NEW (Module 1)
from attendance import router as attendance_router     # NEW (Module 2)
from academic import router as academic_router         # NEW (Module 3)
from notifications import router as notifications_router   # NEW (Module 4)

# --- DATABASE INITIALIZATION ---
# create_all ensures tables exist without deleting existing data
models.Base.metadata.create_all(bind=engine)
# adds the new teacher columns to an existing database (safe to run every time)
run_migrations(engine)
# -------------------------------

app = FastAPI()

# Allow Flutter to talk to FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve the uploaded PDF files so students can download them
os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# Include all the routers
app.include_router(auth_router)
app.include_router(classes_router)
app.include_router(students_router)
app.include_router(live_router)
app.include_router(slides_router)
app.include_router(assignments_router)                 # NEW (Module 1)
app.include_router(attendance_router)                  # NEW (Module 2)
app.include_router(academic_router)                    # NEW (Module 3)
app.include_router(notifications_router)                    # NEW (Module 4)

@app.get("/")
def read_root():
    return {"message": "Hello! The Educational Platform backend is running!"}