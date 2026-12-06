import os
from dotenv import load_dotenv
from fastapi import FastAPI
from sqlalchemy import create_engine, text

# 1. Load the secret variables from the .env file
load_dotenv()

# 2. Get the database URL
DATABASE_URL = os.getenv("DATABASE_URL")

# 3. Create the database engine (the "phone line")
# Note: Render uses 'postgres://' but SQLAlchemy needs 'postgresql://'
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(DATABASE_URL)

app = FastAPI()

@app.get("/")
def read_root():
    return {"message": "Hello! The Educational Platform backend is running!"}

# 4. Create a new route to test the database connection
@app.get("/test-db")
def test_database():
    try:
        # Open a connection to the database and run a simple query
        with engine.connect() as connection:
            result = connection.execute(text("SELECT version();"))
            db_version = result.fetchone()[0]
            return {
                "status": "Success! Connected to the database.",
                "database_version": db_version
            }
    except Exception as e:
        return {
            "status": "Error connecting to the database.",
            "error": str(e)
        }