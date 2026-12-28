import io
import json
from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from database import SessionLocal
import models
from auth import get_current_user
from schemas.academic_schema import (
    GradeThreshold,
    GradingConfigResponse,
    GradingConfigUpdate,
    StudentPerformanceRow,
    ClassPerformanceResponse,
    StudentAssessmentItem,
    StudentPerformanceDetailResponse,
    StudentClassPerformance,
    StudentOverallPerformanceResponse,
)

router = APIRouter()

# ============================================================
# DEFAULT GRADING CONFIGURATION
# ============================================================

DEFAULT_GRADES = [
    {"grade": "A", "min": 80},
    {"grade": "B", "min": 70},
    {"grade": "C", "min": 60},
    {"grade": "D", "min": 50},
    {"grade": "F", "min": 0},
]


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _now() -> datetime:
    return datetime.utcnow()


def _iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


# ============================================================
# GRADING HELPERS
# ============================================================

def _get_grading(db: Session, class_id: int):
    cfg = db.query(models.GradingConfig).filter(
        models.GradingConfig.class_id == class_id
    ).first()
    if cfg and cfg.grades_json:
        try:
            grades = json.loads(cfg.grades_json)
            grades = sorted(grades, key=lambda g: -float(g.get("min", 0)))
            return grades, False
        except Exception:
            pass
    return DEFAULT_GRADES, True


def _letter_for(percent: Optional[float], grades: List[dict]) -> Optional[str]:
    if percent is None:
        return None
    for g in grades:
        if percent >= float(g.get("min", 0)):
            return str(g.get("grade", ""))
    return None


# ============================================================
# PURE COMPUTATION HELPERS
# ============================================================

def _avg(values: List[float]) -> Optional[float]:
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def _pct(score: Optional[float], total: Optional[float]) -> Optional[float]:
    if score is None or total is None or total <= 0:
        return None
    return round((score / total) * 100.0, 2)


def _assignment_percent(sub: models.AssignmentSubmission, assignment: models.Assignment) -> Optional[float]:
    if sub.mark is None:
        return None
    return round(float(sub.mark), 2)


def _exam_percent(attempt: models.ExamAttempt, exam: models.Examination) -> Optional[float]:
    if attempt.total_score is None or exam.total_marks is None or exam.total_marks <= 0:
        return None
    return round((float(attempt.total_score) / float(exam.total_marks)) * 100.0, 2)


def _student_assignment_data(db: Session, student_profile_id: int, class_id: int) -> List[Dict[str, Any]]:
    assignments = db.query(models.Assignment).filter(
        models.Assignment.class_id == class_id,
        models.Assignment.status == "published",
    ).order_by(models.Assignment.created_at.asc()).all()

    result = []
    for a in assignments:
        sub = db.query(models.AssignmentSubmission).filter(
            models.AssignmentSubmission.assignment_id == a.id,
            models.AssignmentSubmission.student_profile_id == student_profile_id,
        ).first()
        percent = _assignment_percent(sub, a) if (sub and a.results_published) else None
        result.append({
            "assignment": a,
            "submission": sub,
            "percent": percent,
            "marked": sub is not None and sub.mark is not None,
            "submitted": sub is not None,
        })
    return result


def _student_exam_data(db: Session, student_profile_id: int, class_id: int) -> List[Dict[str, Any]]:
    exams = db.query(models.Examination).filter(
        models.Examination.class_id == class_id,
        models.Examination.status == "published",
    ).order_by(models.Examination.created_at.asc()).all()

    result = []
    for e in exams:
        attempts = db.query(models.ExamAttempt).filter(
            models.ExamAttempt.examination_id == e.id,
            models.ExamAttempt.student_profile_id == student_profile_id,
        ).order_by(models.ExamAttempt.attempt_number.desc()).all()

        best_attempt = None
        for att in attempts:
            if att.total_score is not None:
                best_attempt = att
                break

        percent = None
        if best_attempt is not None and e.results_published:
            percent = _exam_percent(best_attempt, e)

        result.append({
            "exam": e,
            "attempts": attempts,
            "best_attempt": best_attempt,
            "percent": percent,
            "attempted": len(attempts) > 0,
            "marked": best_attempt is not None,
        })
    return result


def _attendance_percent(db: Session, student_profile_id: int, class_id: int) -> Optional[float]:
    rows = db.query(models.LessonAttendance).filter(
        models.LessonAttendance.student_profile_id == student_profile_id,
        models.LessonAttendance.class_id == class_id,
    ).all()
    if not rows:
        return None
    total = len(rows)
    attended = sum(1 for r in rows if r.status in ("present", "late"))
    return round(100.0 * attended / total, 2)


def _overall_for_student(
    db: Session,
    student_profile_id: int,
    class_id: int,
) -> Dict[str, Any]:
    a_data = _student_assignment_data(db, student_profile_id, class_id)
    e_data = _student_exam_data(db, student_profile_id, class_id)

    a_percents = [d["percent"] for d in a_data if d["percent"] is not None]
    e_percents = [d["percent"] for d in e_data if d["percent"] is not None]

    a_avg = _avg(a_percents)
    e_avg = _avg(e_percents)

    combined = a_percents + e_percents
    overall = _avg(combined)

    grades, _ = _get_grading(db, class_id)
    letter = _letter_for(overall, grades)
    attendance = _attendance_percent(db, student_profile_id, class_id)

    return {
        "assignments_avg_percent": a_avg,
        "exams_avg_percent": e_avg,
        "overall_avg_percent": overall,
        "letter_grade": letter,
        "attendance_percent": attendance,
        "assignment_count": len(a_data),
        "assignment_submitted": sum(1 for d in a_data if d["submitted"]),
        "exam_count": len(e_data),
        "exam_attempted": sum(1 for d in e_data if d["attempted"]),
        "a_data": a_data,
        "e_data": e_data,
    }


# ============================================================
# TEACHER — GRADING CONFIG
# ============================================================

@router.get("/classes/{class_id}/performance/grading", response_model=GradingConfigResponse)
def get_grading_config(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can view grading config")
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    grades, is_default = _get_grading(db, class_id)
    return {
        "class_id": class_id,
        "grades": grades,
        "is_default": is_default,
        "message": None,
    }


@router.put("/classes/{class_id}/performance/grading", response_model=GradingConfigResponse)
def set_grading_config(
    class_id: int,
    request: GradingConfigUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can set grading config")
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    if not request.grades or len(request.grades) == 0:
        raise HTTPException(status_code=400, detail="Provide at least one grade threshold")

    payload = [{"grade": g.grade, "min": g.min} for g in request.grades]

    cfg = db.query(models.GradingConfig).filter(
        models.GradingConfig.class_id == class_id
    ).first()
    if not cfg:
        cfg = models.GradingConfig(class_id=class_id, grades_json=json.dumps(payload))
        db.add(cfg)
    else:
        cfg.grades_json = json.dumps(payload)
        cfg.updated_at = _now()
    db.commit()
    db.refresh(cfg)

    grades, _ = _get_grading(db, class_id)
    return {
        "class_id": class_id,
        "grades": grades,
        "is_default": False,
        "message": "Grading configuration saved.",
    }


# ============================================================
# TEACHER — CLASS PERFORMANCE OVERVIEW
# ============================================================

@router.get("/classes/{class_id}/performance", response_model=ClassPerformanceResponse)
def class_performance(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can view performance")
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_obj.id
    ).all()
    students = [e.student for e in enrolments]

    published_assignments = db.query(models.Assignment).filter(
        models.Assignment.class_id == class_obj.id,
        models.Assignment.status == "published",
    ).count()
    published_exams = db.query(models.Examination).filter(
        models.Examination.class_id == class_obj.id,
        models.Examination.status == "published",
    ).count()

    students_rows = []
    all_overall_pcts: List[float] = []
    total_assignment_subs = 0
    total_exam_attempts = 0
    trend_points: List[dict] = []

    for sp in students:
        info = _overall_for_student(db, sp.id, class_obj.id)
        overall = info["overall_avg_percent"]
        if overall is not None:
            all_overall_pcts.append(overall)

        total_assignment_subs += info["assignment_submitted"]
        total_exam_attempts += info["exam_attempted"]

        students_rows.append({
            "student_profile_id": sp.id,
            "student_number": sp.student_number,
            "student_name": sp.full_name,
            "assignments_submitted": info["assignment_submitted"],
            "assignments_total": info["assignment_count"],
            "assignments_avg_percent": info["assignments_avg_percent"],
            "exams_attempted": info["exam_attempted"],
            "exams_total": info["exam_count"],
            "exams_avg_percent": info["exams_avg_percent"],
            "overall_avg_percent": overall,
            "letter_grade": info["letter_grade"],
            "attendance_percent": info["attendance_percent"],
        })

    denom_a = len(students) * published_assignments if students and published_assignments else 0
    denom_e = len(students) * published_exams if students and published_exams else 0
    completion_rate = round(100.0 * total_assignment_subs / denom_a, 2) if denom_a else 0
    participation_rate = round(100.0 * total_exam_attempts / denom_e, 2) if denom_e else 0

    class_avg = round(sum(all_overall_pcts) / len(all_overall_pcts), 2) if all_overall_pcts else None
    highest = round(max(all_overall_pcts), 2) if all_overall_pcts else None
    lowest = round(min(all_overall_pcts), 2) if all_overall_pcts else None

    grades, _ = _get_grading(db, class_obj.id)
    grade_counts = {g["grade"]: 0 for g in grades}
    for row in students_rows:
        lg = row["letter_grade"]
        if lg and lg in grade_counts:
            grade_counts[lg] += 1
    grade_distribution = [{"grade": g, "count": c} for g, c in grade_counts.items()]

    pub_a = db.query(models.Assignment).filter(
        models.Assignment.class_id == class_obj.id,
        models.Assignment.status == "published",
        models.Assignment.results_published == True,
    ).order_by(models.Assignment.created_at.asc()).all()
    for a in pub_a:
        subs = db.query(models.AssignmentSubmission).filter(
            models.AssignmentSubmission.assignment_id == a.id
        ).all()
        marks = [s.mark for s in subs if s.mark is not None]
        if marks:
            trend_points.append({
                "label": a.title,
                "date": _iso(a.created_at),
                "average_percent": round(sum(marks) / len(marks), 2),
            })

    pub_e = db.query(models.Examination).filter(
        models.Examination.class_id == class_obj.id,
        models.Examination.status == "published",
        models.Examination.results_published == True,
    ).order_by(models.Examination.created_at.asc()).all()
    for e in pub_e:
        attempts = db.query(models.ExamAttempt).filter(
            models.ExamAttempt.examination_id == e.id,
            models.ExamAttempt.total_score.isnot(None),
        ).all()
        pcts = []
        for att in attempts:
            p = _exam_percent(att, e)
            if p is not None:
                pcts.append(p)
        if pcts:
            trend_points.append({
                "label": e.title,
                "date": _iso(e.created_at),
                "average_percent": round(sum(pcts) / len(pcts), 2),
            })

    trend_points.sort(key=lambda t: t["date"] or "")
    students_rows.sort(key=lambda r: r["student_name"])

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "subject": class_obj.subject,
        "grade": class_obj.grade,
        "total_students": len(students),
        "total_assignments": published_assignments,
        "total_exams": published_exams,
        "assignment_completion_rate": completion_rate,
        "exam_participation_rate": participation_rate,
        "class_average_percent": class_avg,
        "highest_percent": highest,
        "lowest_percent": lowest,
        "students": students_rows,
        "trend": trend_points,
        "grade_distribution": grade_distribution,
        "message": None,
    }


# ============================================================
# TEACHER — ONE STUDENT'S DETAIL IN A CLASS
# ============================================================

@router.get(
    "/classes/{class_id}/performance/student/{student_profile_id}",
    response_model=StudentPerformanceDetailResponse,
)
def student_performance_detail(
    class_id: int,
    student_profile_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can view student performance")
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    sp = db.query(models.StudentProfile).filter(
        models.StudentProfile.id == student_profile_id
    ).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Student not found")

    enrolment = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_id,
        models.ClassEnrolment.student_profile_id == student_profile_id,
    ).first()
    if not enrolment:
        raise HTTPException(status_code=403, detail="Student is not enrolled in this class")

    info = _overall_for_student(db, sp.id, class_id)

    items = []
    for d in info["a_data"]:
        a = d["assignment"]
        sub = d["submission"]
        items.append({
            "kind": "assignment",
            "ref_id": a.id,
            "title": a.title,
            "score": sub.mark if sub else None,
            "total": 100.0 if sub else None,
            "percent": d["percent"],
            "feedback": sub.feedback if sub else None,
            "submitted_at": _iso(sub.submitted_at) if sub else None,
            "marked_at": _iso(sub.marked_at) if sub else None,
        })

    for d in info["e_data"]:
        e = d["exam"]
        att = d["best_attempt"]
        items.append({
            "kind": "exam",
            "ref_id": e.id,
            "title": e.title,
            "score": att.total_score if att else None,
            "total": e.total_marks if att else None,
            "percent": d["percent"],
            "feedback": None,
            "submitted_at": _iso(att.submitted_at) if att else None,
            "marked_at": _iso(att.marked_at) if att else None,
        })

    return {
        "class_id": class_obj.id,
        "class_name": class_obj.name,
        "student_profile_id": sp.id,
        "student_number": sp.student_number,
        "student_name": sp.full_name,
        "assignments_avg_percent": info["assignments_avg_percent"],
        "exams_avg_percent": info["exams_avg_percent"],
        "overall_avg_percent": info["overall_avg_percent"],
        "letter_grade": info["letter_grade"],
        "attendance_percent": info["attendance_percent"],
        "items": items,
        "message": None,
    }


# ============================================================
# TEACHER — PDF PERFORMANCE REPORT
# ============================================================

@router.get("/classes/{class_id}/performance/report.pdf")
def class_performance_pdf(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can download performance reports")
    class_obj = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not class_obj:
        raise HTTPException(status_code=404, detail="Class not found")
    if class_obj.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    # Build the same summary as the JSON endpoint
    summary = class_performance(class_id, db, current_user)

    # Build the PDF with fpdf2
    try:
        from fpdf import FPDF
    except Exception:
        raise HTTPException(status_code=500, detail="PDF library not installed on server")

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, "BLUEGUM Online Platform", ln=True, align="C")
    pdf.set_font("Helvetica", "", 12)
    pdf.cell(0, 8, "Academic Performance Report", ln=True, align="C")
    pdf.ln(4)

    # Class info
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, f"Class: {class_obj.name}", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 6, f"Subject: {class_obj.subject}    Grade: {class_obj.grade}", ln=True)
    teacher_name = ""
    if class_obj.teacher:
        tp = db.query(models.TeacherProfile).filter(
            models.TeacherProfile.user_id == class_obj.teacher_id
        ).first()
        if tp:
            teacher_name = tp.full_name
    if teacher_name:
        pdf.cell(0, 6, f"Teacher: {teacher_name}", ln=True)
    pdf.cell(0, 6, f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}", ln=True)
    pdf.ln(4)

    # Summary
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 6, "Summary", ln=True)
    pdf.set_font("Helvetica", "", 10)

    def _f(v):
        return "-" if v is None else f"{v:.2f}"

    pdf.cell(0, 6, f"Enrolled students: {summary['total_students']}", ln=True)
    pdf.cell(0, 6, f"Published assignments: {summary['total_assignments']}", ln=True)
    pdf.cell(0, 6, f"Published examinations: {summary['total_exams']}", ln=True)
    pdf.cell(0, 6, f"Assignment completion rate: {_f(summary['assignment_completion_rate'])}%", ln=True)
    pdf.cell(0, 6, f"Examination participation rate: {_f(summary['exam_participation_rate'])}%", ln=True)
    pdf.cell(0, 6, f"Class average: {_f(summary['class_average_percent'])}%", ln=True)
    pdf.cell(0, 6, f"Highest: {_f(summary['highest_percent'])}%   Lowest: {_f(summary['lowest_percent'])}%", ln=True)
    pdf.ln(4)

    # Table — per student
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 6, "Student Performance", ln=True)
    pdf.ln(1)

    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(50, 7, "Student", border=1)
    pdf.cell(30, 7, "Student No.", border=1)
    pdf.cell(25, 7, "Assign.", border=1)
    pdf.cell(25, 7, "Exams", border=1)
    pdf.cell(20, 7, "Avg %", border=1)
    pdf.cell(15, 7, "Grade", border=1)
    pdf.cell(20, 7, "Attend %", border=1, ln=True)

    pdf.set_font("Helvetica", "", 8)
    for s in summary["students"]:
        pdf.cell(50, 6, str(s["student_name"])[:30], border=1)
        pdf.cell(30, 6, str(s["student_number"]), border=1)
        pdf.cell(25, 6, f"{s['assignments_submitted']}/{s['assignments_total']}", border=1)
        pdf.cell(25, 6, f"{s['exams_attempted']}/{s['exams_total']}", border=1)
        pdf.cell(20, 6, _f(s["overall_avg_percent"]), border=1)
        pdf.cell(15, 6, str(s["letter_grade"] or "-"), border=1)
        pdf.cell(20, 6, _f(s["attendance_percent"]), border=1, ln=True)

    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(0, 5, "Unpublished results are excluded from this report.", ln=True)
    pdf.cell(0, 5, "Generated by BLUEGUM Online Platform", ln=True)

    buf = io.BytesIO()
    pdf.output(buf)
    buf.seek(0)

    filename = f"performance_{class_obj.id}.pdf"
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


# ============================================================
# STUDENT — OWN PERFORMANCE
# ============================================================

@router.get("/student/performance", response_model=StudentOverallPerformanceResponse)
def student_performance_overall(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can view their performance")
    sp = db.query(models.StudentProfile).filter(
        models.StudentProfile.user_id == current_user.id
    ).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Student profile not found")

    enrolments = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.student_profile_id == sp.id
    ).all()

    class_blocks: List[dict] = []
    all_pcts: List[float] = []
    attendances: List[float] = []

    for e in enrolments:
        cls = e.school_class
        if not cls:
            continue
        info = _overall_for_student(db, sp.id, cls.id)

        teacher_name = None
        tp = db.query(models.TeacherProfile).filter(
            models.TeacherProfile.user_id == cls.teacher_id
        ).first()
        if tp:
            teacher_name = tp.full_name

        items = []
        for d in info["a_data"]:
            a = d["assignment"]
            sub = d["submission"]
            items.append({
                "kind": "assignment",
                "ref_id": a.id,
                "title": a.title,
                "score": sub.mark if sub else None,
                "total": 100.0 if sub else None,
                "percent": d["percent"],
                "feedback": sub.feedback if sub else None,
                "submitted_at": _iso(sub.submitted_at) if sub else None,
                "marked_at": _iso(sub.marked_at) if sub else None,
            })
        for d in info["e_data"]:
            ex = d["exam"]
            att = d["best_attempt"]
            items.append({
                "kind": "exam",
                "ref_id": ex.id,
                "title": ex.title,
                "score": att.total_score if att else None,
                "total": ex.total_marks if att else None,
                "percent": d["percent"],
                "feedback": None,
                "submitted_at": _iso(att.submitted_at) if att else None,
                "marked_at": _iso(att.marked_at) if att else None,
            })

        if info["overall_avg_percent"] is not None:
            all_pcts.append(info["overall_avg_percent"])
        if info["attendance_percent"] is not None:
            attendances.append(info["attendance_percent"])

        class_blocks.append({
            "class_id": cls.id,
            "class_name": cls.name,
            "subject": cls.subject,
            "teacher_name": teacher_name,
            "assignments_avg_percent": info["assignments_avg_percent"],
            "exams_avg_percent": info["exams_avg_percent"],
            "overall_avg_percent": info["overall_avg_percent"],
            "letter_grade": info["letter_grade"],
            "attendance_percent": info["attendance_percent"],
            "items": items,
        })

    overall_avg = _avg(all_pcts)
    overall_attendance = _avg(attendances)

    # Overall letter — use the first class's grading config as representative
    first_grades = DEFAULT_GRADES
    if class_blocks:
        first_grades, _ = _get_grading(db, class_blocks[0]["class_id"])
    letter = _letter_for(overall_avg, first_grades)

    return {
        "student_number": sp.student_number,
        "student_name": sp.full_name,
        "overall_avg_percent": overall_avg,
        "letter_grade": letter,
        "attendance_percent": overall_attendance,
        "classes": class_blocks,
        "message": None,
    }


@router.get(
    "/student/classes/{class_id}/performance",
    response_model=StudentClassPerformance,
)
def student_performance_for_class(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can view their performance")
    sp = db.query(models.StudentProfile).filter(
        models.StudentProfile.user_id == current_user.id
    ).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Student profile not found")

    cls = db.query(models.Class).filter(models.Class.id == class_id).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found")

    enrolment = db.query(models.ClassEnrolment).filter(
        models.ClassEnrolment.class_id == class_id,
        models.ClassEnrolment.student_profile_id == sp.id,
    ).first()
    if not enrolment:
        raise HTTPException(status_code=403, detail="You are not enrolled in this class")

    info = _overall_for_student(db, sp.id, class_id)

    items = []
    for d in info["a_data"]:
        a = d["assignment"]
        sub = d["submission"]
        items.append({
            "kind": "assignment",
            "ref_id": a.id,
            "title": a.title,
            "score": sub.mark if sub else None,
            "total": 100.0 if sub else None,
            "percent": d["percent"],
            "feedback": sub.feedback if sub else None,
            "submitted_at": _iso(sub.submitted_at) if sub else None,
            "marked_at": _iso(sub.marked_at) if sub else None,
        })
    for d in info["e_data"]:
        ex = d["exam"]
        att = d["best_attempt"]
        items.append({
            "kind": "exam",
            "ref_id": ex.id,
            "title": ex.title,
            "score": att.total_score if att else None,
            "total": ex.total_marks if att else None,
            "percent": d["percent"],
            "feedback": None,
            "submitted_at": _iso(att.submitted_at) if att else None,
            "marked_at": _iso(att.marked_at) if att else None,
        })

    teacher_name = None
    tp = db.query(models.TeacherProfile).filter(
        models.TeacherProfile.user_id == cls.teacher_id
    ).first()
    if tp:
        teacher_name = tp.full_name

    return {
        "class_id": cls.id,
        "class_name": cls.name,
        "subject": cls.subject,
        "teacher_name": teacher_name,
        "assignments_avg_percent": info["assignments_avg_percent"],
        "exams_avg_percent": info["exams_avg_percent"],
        "overall_avg_percent": info["overall_avg_percent"],
        "letter_grade": info["letter_grade"],
        "attendance_percent": info["attendance_percent"],
        "items": items,
    }