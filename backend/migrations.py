from sqlalchemy import inspect, text


def run_migrations(engine):
    """Adds the new teacher columns to an existing database without deleting any data.
    Teachers who already exist are marked as approved so they keep their access."""
    inspector = inspect(engine)
    if "teacher_profiles" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("teacher_profiles")}

    with engine.begin() as conn:
        if "phone_number" not in existing:
            conn.execute(text("ALTER TABLE teacher_profiles ADD COLUMN phone_number VARCHAR"))

        if "approval_status" not in existing:
            conn.execute(text("ALTER TABLE teacher_profiles ADD COLUMN approval_status VARCHAR"))
            # Everyone registered before this update is treated as approved
            conn.execute(text("UPDATE teacher_profiles SET approval_status = 'approved', is_verified = TRUE"))