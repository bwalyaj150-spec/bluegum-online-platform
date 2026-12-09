import secrets
from datetime import datetime
from sqlalchemy.orm import Session
import models


def generate_student_number(db: Session) -> str:
    """Next permanent number, e.g. STU-2026-000005. Never reuses a number."""
    prefix = f"STU-{datetime.utcnow().year}-"
    last = (
        db.query(models.StudentProfile)
        .filter(models.StudentProfile.student_number.like(f"{prefix}%"))
        .order_by(models.StudentProfile.student_number.desc())
        .first()
    )
    next_number = int(last.student_number.split("-")[-1]) + 1 if last else 1
    return f"{prefix}{next_number:06d}"


def generate_temp_password(length: int = 8) -> str:
    # Leaves out look-alike characters (0/O, 1/l/I) so it is easy to write down
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(length))