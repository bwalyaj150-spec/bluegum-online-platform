import os
from dotenv import load_dotenv
from fastapi import FastAPI
from database import engine, Base
import models
from auth import router as auth_router
from classes import router as classes_router
from students import router as students_router

models.Base.metadata.create_all(bind=engine)

app = FastAPI()

app.include_router(auth_router)
app.include_router(classes_router)
app.include_router(students_router)

@app.get("/")
def read_root():
    return {"message": "Hello! The Educational Platform backend is running!"}