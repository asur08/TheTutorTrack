"""Monthly student report — HTML→PDF via WeasyPrint.

Usage:
    from services.report_pdf import generate_monthly_report_pdf
    pdf_bytes = generate_monthly_report_pdf(student_profile, batch, ...)
"""

import datetime
from pathlib import Path
from typing import Optional

from flask import render_template


def _calc_attendance(student_profile, attendance_model, db) -> int:
    """Return attendance percentage for a student profile."""
    total = attendance_model.query.filter(
        attendance_model.student_id == student_profile.id
    ).count()
    if not total:
        return 100
    present = attendance_model.query.filter(
        attendance_model.student_id == student_profile.id,
        attendance_model.is_present.is_(True),
    ).count()
    return round(present / total * 100)


def _calc_avg_score(quiz_attempts: list) -> int:
    """Return average quiz score percentage."""
    scores = [
        round(a.score / a.total_marks * 100)
        for a in quiz_attempts
        if a.total_marks and a.total_marks > 0
    ]
    if not scores:
        return 0
    return round(sum(scores) / len(scores))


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
    return results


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
    attendance_pct = _calc_attendance(student_profile, attendance_model, db)
    avg_score = _calc_avg_score(quiz_attempts)
    tests = _format_tests(quiz_attempts)
    badges = _format_badges(earned_badges)

    # Resolve logo path for WeasyPrint (file:// URI)
    static_dir = Path(__file__).resolve().parent.parent / "static" / "images"
    logo_file = static_dir / "logo_v9_orange.png"
    logo_path = f"file://{logo_file}" if logo_file.exists() else ""

    # Self-hosted Poppins / Open Sans (static/fonts/report.css), also as file://
    fonts_css = static_dir.parent / "fonts" / "report.css"
    fonts_css_path = f"file://{fonts_css}" if fonts_css.exists() else ""

    today = datetime.date.today()

    context = {
        "logo_path": logo_path,
        "fonts_css_path": fonts_css_path,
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
