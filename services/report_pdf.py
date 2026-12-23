"""Monthly student report — HTML→PDF via WeasyPrint.

Usage:
    from services.report_pdf import generate_monthly_report_pdf
    pdf_bytes = generate_monthly_report_pdf(student_profile, batch, ...)
"""

import datetime
from pathlib import Path
from typing import Optional

from flask import render_template


def _calc_attendance(student_profile, attendance_model, db) -> Optional[int]:
    """Attendance percentage for a student profile, or None with no records.

    It used to say 100% when nothing was marked yet (plan A6).
    """
    total = attendance_model.query.filter(
        attendance_model.student_id == student_profile.id
    ).count()
    if not total:
        return None
    present = attendance_model.query.filter(
        attendance_model.student_id == student_profile.id,
        attendance_model.is_present.is_(True),
    ).count()
    return round(present / total * 100)


def _calc_avg_score(tests: list) -> Optional[int]:
    """Average percentage across tests, or None when there are no marks.

    It used to average only online quiz attempts, which students can't take
    yet, so every report said 0% (plan A6).
    """
    scores = [
        round(t["obtained"] / t["total"] * 100)
        for t in tests
        if t.get("total")
    ]
    if not scores:
        return None
    return round(sum(scores) / len(scores))


def _exam_tests(student_profile, limit: int = 10) -> list[dict]:
    """The child's exam marks entered by the teacher, newest first."""
    from app.models.assessment import Exam, Score

    rows = (
        Score.query.join(Exam, Score.exam_id == Exam.id)
        .filter(Score.student_id == student_profile.id)
        .order_by(Exam.date.desc())
        .all()
    )
    by_exam: dict = {}
    for score in rows:
        exam = score.exam if hasattr(score, "exam") else None
        if exam is None:
            from app.extensions import db

            exam = db.session.get(Exam, score.exam_id)
        entry = by_exam.setdefault(exam.id, {
            "name": exam.name,
            "date": exam.date.strftime("%d %b %Y") if exam.date else "—",
            "sort": exam.date or datetime.date.min,
            "obtained": 0.0,
            "total": exam.total_marks,
        })
        # Sectioned exams store one row per section: add them up.
        entry["obtained"] += float(score.marks_obtained or 0)
    tests = sorted(by_exam.values(), key=lambda e: e["sort"], reverse=True)[:limit]
    for entry in tests:
        entry.pop("sort", None)
        if float(entry["obtained"]).is_integer():
            entry["obtained"] = int(entry["obtained"])
    return tests


def report_numbers(student_profile, quiz_attempts, attendance_model, db=None):
    """(attendance %, average %, tests) used by both the PDF and its AI note."""
    tests = _exam_tests(student_profile) + _format_tests(quiz_attempts)
    return (
        _calc_attendance(student_profile, attendance_model, db),
        _calc_avg_score(tests),
        tests,
    )


def _format_tests(quiz_attempts: list) -> list[dict]:
    """Build test table data from QuizAttempt rows."""
    results = []
    for a in quiz_attempts:
        results.append({
            "name": getattr(a, "quiz_title", None) or f"Quiz #{a.id}",
            "date": (
                a.attempted_at.strftime("%d %b %Y")
                if hasattr(a, "attempted_at") and a.attempted_at
                else "—"
            ),
            "obtained": a.score,
            "total": a.total_marks,
        })
    return [r for r in results if r["total"]]


def _format_badges(earned_badges: list) -> list[dict]:
    """Build badge chip data from StudentBadge rows."""
    return [
        {"name": sb.badge.name, "icon": sb.badge.icon_name}
        for sb in earned_badges
        if sb.badge
    ]


def generate_monthly_report_pdf(
    student_profile,
    batch,
    quiz_attempts: list,
    earned_badges: list,
    teacher,
    attendance_model,
    db,
    ai_narrative: Optional[str] = None,
    teacher_comment: Optional[str] = None,
) -> bytes:
    """Render the monthly report HTML and convert to PDF bytes.

    Args:
        student_profile: StudentProfile ORM instance.
        batch: Batch ORM instance the student belongs to.
        quiz_attempts: List of QuizAttempt for this student.
        earned_badges: List of StudentBadge awarded this month.
        teacher: User ORM instance (teacher).
        attendance_model: Attendance model class (passed to avoid circular imports).
        db: SQLAlchemy db instance.
        ai_narrative: AI-generated performance summary (optional).
        teacher_comment: Teacher's personal remark (optional).

    Returns:
        PDF file content as bytes.
    """
    attendance_pct, avg_score, tests = report_numbers(
        student_profile, quiz_attempts, attendance_model, db
    )
    badges = _format_badges(earned_badges)

    # Resolve logo path for WeasyPrint (file:// URI)
    static_dir = Path(__file__).resolve().parent.parent / "static" / "images"
    logo_file = static_dir / "logo_v9_orange.png"
    logo_path = f"file://{logo_file}" if logo_file.exists() else ""

    today = datetime.date.today()

    context = {
        "logo_path": logo_path,
        "student_name": student_profile.name,
        "student_age": student_profile.age,
        "batch_name": batch.name,
        "report_month": today.strftime("%B %Y"),
        "attendance_pct": attendance_pct,
        "avg_score": avg_score,
        "badges_earned": len(badges),
        "tests": tests,
        "badges": badges,
        "ai_narrative": ai_narrative,
        "teacher_comment": teacher_comment,
        "teacher_name": getattr(teacher, "name", None) or teacher.username,
        "teacher_phone": getattr(teacher, "phone", None) or "",
        "generated_date": today.strftime("%d %B %Y"),
    }

    html_string = render_template("reports/monthly_report.html", **context)

    # Lazy import — keeps app bootable even without system libs (macOS dev).
    from weasyprint import HTML  # noqa: E402

    pdf_bytes = HTML(string=html_string).write_pdf()
    return pdf_bytes
