"""Teacher dashboard route."""
import datetime
import logging

from flask import render_template, redirect, url_for, request
from flask_login import login_required, current_user
from sqlalchemy.orm import selectinload

from app import ClassSchedule, FeeLedger, CourseClass, Batch, ClassSession, db, to_ist
from app.services import DataScopingService
from . import bp
from app.helpers import public_base_url  # noqa: E402

log = logging.getLogger(__name__)


@bp.route('/teacher/dashboard')
@login_required
def teacher_dashboard():
    if current_user.role != 'teacher':
        return redirect(url_for('dashboard'))

    # Check approval
    if not bool(current_user.is_approved):
        return render_template('index.html', unapproved_teacher=True)

    # Eager-load the full relationship tree the KPI loops below walk
    # (topics, students, batches -> students, batches -> sessions -> attendance).
    # Without this, the nested Python loops trigger thousands of lazy SQL queries
    # (N+1 storm) — the dashboard's primary slowness. selectinload collapses it to
    # a handful of queries while keeping the loop logic (and KPI math) unchanged.
    courses = (
        DataScopingService.scope_courses(current_user)
        .options(
            selectinload(CourseClass.topics),
            selectinload(CourseClass.students),
            selectinload(CourseClass.batches).selectinload(Batch.students),
            selectinload(CourseClass.batches)
            .selectinload(Batch.sessions)
            .selectinload(ClassSession.attendance),
        )
        .all()
    )

    # KPIs and stats
    course_stats = {}
    total_students = 0
    total_covered = 0
    total_topics = 0

    for c in courses:
        c_total_topics = len(c.topics)
        c_covered = sum(1 for t in c.topics if t.is_completed)

        total_topics += c_total_topics
        total_covered += c_covered

        s_count = len(c.students)
        total_students += s_count

        course_stats[c.id] = {
            'syllabus_pct': round((c_covered / c_total_topics) * 100) if c_total_topics > 0 else 0,
            'student_count': s_count
        }

    overall_syllabus = round((total_covered / total_topics) * 100) if total_topics > 0 else 0

    # Sessions for this week
    now_ist = to_ist(datetime.datetime.now(datetime.UTC))
    today_ist = now_ist.date()
    start_week = today_ist - datetime.timedelta(days=today_ist.weekday())
    end_week = start_week + datetime.timedelta(days=6)

    start_week_utc = datetime.datetime.combine(start_week, datetime.time.min).replace(tzinfo=datetime.timezone.utc)
    end_week_utc = datetime.datetime.combine(end_week, datetime.time.max).replace(tzinfo=datetime.timezone.utc)

    sessions = ClassSchedule.query.filter(
        db.cast(ClassSchedule.teacher_id, db.String) == str(current_user.id),
        ClassSchedule.start_time >= start_week_utc,
        ClassSchedule.start_time <= end_week_utc
    ).order_by(ClassSchedule.start_time).all()

    this_week_sessions = []
    for s in sessions:
        try:
            batch = s.batch  # requires ClassSchedule.batch relationship
            if batch is None:
                # Orphaned schedule row — batch was deleted, skip gracefully
                log.warning(
                    "ClassSchedule id=%s has batch_id=%s but batch was not found; skipping.",
                    s.id, s.batch_id,
                )
                continue
            course = batch.course_class
            if course is None:
                log.warning(
                    "Batch id=%s has no course_class; skipping schedule id=%s.",
                    batch.id, s.id,
                )
                continue
            s_start_ist = to_ist(s.start_time)
            this_week_sessions.append({
                'session': s,
                'batch': batch,
                'course': course,
                'is_today': s_start_ist.date() == today_ist,
                'start_time_ist': s_start_ist,
            })
        except AttributeError as exc:
            # Defensive: model relationship missing or batch integrity broken
            log.error(
                "Failed to build session entry for ClassSchedule id=%s: %s",
                s.id, exc, exc_info=True,
            )
            continue
        except Exception as exc:  # noqa: BLE001
            log.error(
                "Unexpected error processing ClassSchedule id=%s: %s",
                s.id, exc, exc_info=True,
            )
            continue

    # Financials
    unpaid_dues = db.session.query(db.func.sum(FeeLedger.amount_due)).filter(
        FeeLedger.class_id.in_([c.id for c in courses]) if courses else False,
        FeeLedger.status == 'unpaid'
    ).scalar() or 0

    pending_fees_count = FeeLedger.query.filter(
        FeeLedger.class_id.in_([c.id for c in courses]) if courses else False,
        FeeLedger.status == 'unpaid'
    ).count()

    # Attendance calculation
    total_present = 0
    total_possible = 0
    try:
        for c in courses:
            for batch in c.batches:
                batch_size = len(batch.students)
                for sess in batch.sessions:
                    if batch_size > 0 and len(sess.attendance) > 0:
                        total_present += sum(1 for a in sess.attendance if a.is_present)
                        total_possible += batch_size
    except Exception as exc:  # noqa: BLE001
        log.error("Failed to compute attendance KPI: %s", exc, exc_info=True)

    overall_attendance = round((total_present / total_possible) * 100) if total_possible > 0 else None

    summary_metrics = {
        'overall_syllabus': overall_syllabus,
        'unpaid_dues': f"₹{unpaid_dues:,}",
        'overall_attendance': f"{overall_attendance}%" if overall_attendance is not None else "0%"
    }

    from app.services.referral_service import referral_service
    referral_stats = referral_service.get_teacher_referral_stats(current_user, public_base_url() + '/')

    return render_template('index.html',
                           courses=courses,
                           course_stats=course_stats,
                           this_week_sessions=this_week_sessions,
                           summary_metrics=summary_metrics,
                           pending_fees_count=pending_fees_count,
                           referral_stats=referral_stats,
                           unapproved_teacher=False)
