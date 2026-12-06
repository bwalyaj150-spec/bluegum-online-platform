import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import engine, Base
import models
from auth import router as auth_router
from classes import router as classes_router
from students import router as students_router
from live import router as live_router

models.Base.metadata.create_all(bind=engine)

app = FastAPI()

# --- CORS MIDDLEWARE (ALLOWS FLUTTER WEB TO TALK TO BACKEND) ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, change this to your actual app domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# ---------------------------------------------------------------

app.include_router(auth_router)
app.include_router(classes_router)
app.include_router(students_router)
app.include_router(live_router)

@app.get("/")
def read_root():
    return {"message": "Hello! The Educational Platform backend is running!"}