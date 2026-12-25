"""Teacher home ("Today") route."""
import datetime
import logging

from flask import render_template, redirect, url_for
from flask_login import login_required, current_user
from sqlalchemy.orm import joinedload, selectinload

from app import ClassSchedule, FeeLedger, CourseClass, ClassSession, db, to_ist
from app.helpers import public_base_url
from app.models import Attendance, StudentProfile, Topic
from app.services import DataScopingService
from app.utils import fee_month_key, ist_now, to_utc, whatsapp_chat_link
from services.attention_service import children_to_check
from . import bp

log = logging.getLogger(__name__)

DAYS_AHEAD = 7


def _naive_utc(day):
    """Midnight in India on ``day``, as the UTC time stored in the database."""
    return to_utc(datetime.datetime.combine(day, datetime.time.min)).replace(tzinfo=None)


def _scheduled_classes(teacher_id, batches, today):
    """(date, start, end, schedule, batch) for the next 7 days, today first.

    A weekly class is one row holding its first date, so it is repeated here on
    the same weekday of every later week.
    """
    rows = ClassSchedule.query.filter(
        db.cast(ClassSchedule.teacher_id, db.String) == str(teacher_id),
        ClassSchedule.start_time < _naive_utc(today + datetime.timedelta(days=DAYS_AHEAD)),
        db.or_(ClassSchedule.is_recurring.is_(True),
               ClassSchedule.start_time >= _naive_utc(today)),
    ).all()
    found = []
    for row in rows:
        batch = batches.get(row.batch_id)
        if batch is None:
            continue
        start, end = to_ist(row.start_time), to_ist(row.end_time)
        for offset in range(DAYS_AHEAD):
            day = today + datetime.timedelta(days=offset)
            if start.date() == day or (
                row.is_recurring and start.date() < day and start.weekday() == day.weekday()
            ):
                found.append((day, start.time(), end.time(), row, batch))
    found.sort(key=lambda f: (f[0], f[1]))
    return found


def _fees_to_collect(course_ids, teacher_name):
    """Unpaid fees added up per child, biggest first."""
    rows = (
        FeeLedger.query
        .filter(FeeLedger.class_id.in_(course_ids), FeeLedger.status == 'unpaid')
        .options(joinedload(FeeLedger.student_profile), joinedload(FeeLedger.student_user))
        .order_by(FeeLedger.id)
        .all()
    ) if course_ids else []
    children = {}
    for row in rows:
        key = (row.student_profile_id or f"u{row.student_id}", row.class_id)
        child = children.setdefault(key, {
            'name': row.payer_name, 'amount': 0, 'months': [], 'row': row,
            'phone': row.student_profile.parent_phone if row.student_profile else (
                row.student_user.phone_number if row.student_user else None),
        })
        child['amount'] += row.amount_due or 0
        child['months'].append(row.month_year)
    top = sorted(children.values(), key=lambda c: (-c['amount'], c['name']))[:5]
    for child in top:
        child['months'].sort(key=fee_month_key)
        _, upi = child.pop('row').payee
        text = (f"Hello, this is {teacher_name}. The tuition fee for {child['name']} is due: "
                f"₹{child['amount']:,} for {', '.join(child['months'])}.")
        if upi:
            text += f" You can pay by UPI to {upi}."
        child['wa_url'] = whatsapp_chat_link(child['phone'], text + " Thank you.")
    return {
        'total': sum(c['amount'] for c in children.values()),
        'count': len(children),
        'top': top,
    }


@bp.route('/teacher/dashboard')
@login_required
def teacher_dashboard():
    if current_user.role != 'teacher':
        return redirect(url_for('dashboard'))

    # Check approval
    if not bool(current_user.is_approved):
        return render_template('index.html', unapproved_teacher=True)

    now = ist_now()
    today = now.date()
    teacher_name = current_user.display_name or current_user.username.split('@')[0].title()

    # Counts come from grouped queries, so the number of queries stays the same
    # however many children, topics or classes there are.
    courses = (
        DataScopingService.scope_courses(current_user)
        .options(selectinload(CourseClass.batches))
        .order_by(CourseClass.grade_level, CourseClass.subject)
        .all()
    )
    course_ids = [c.id for c in courses]
    batches = {b.id: b for c in courses for b in c.batches}
    course_of = {b.id: c for c in courses for b in c.batches}

    student_counts = dict(
        db.session.query(StudentProfile.batch_id, db.func.count(StudentProfile.id))
        .filter(StudentProfile.batch_id.in_(list(batches)))
        .group_by(StudentProfile.batch_id).all()
    ) if batches else {}
    topic_counts = {
        cid: (total, done or 0) for cid, total, done in
        db.session.query(Topic.course_id, db.func.count(Topic.id),
                         db.func.sum(db.case((Topic.is_completed.is_(True), 1), else_=0)))
        .filter(Topic.course_id.in_(course_ids)).group_by(Topic.course_id).all()
    } if course_ids else {}

    # Today's attendance already taken: batch -> newest session with marks
    done_today = {}
    ever_marked = False
    if batches:
        for batch_id, session_id, total, came in (
            db.session.query(ClassSession.batch_id, ClassSession.id,
                             db.func.count(Attendance.id),
                             db.func.sum(db.case((Attendance.is_present.is_(True), 1), else_=0)))
            .join(Attendance, Attendance.session_id == ClassSession.id)
            .filter(ClassSession.batch_id.in_(list(batches)), ClassSession.date == today)
            .group_by(ClassSession.batch_id, ClassSession.id)
            .order_by(ClassSession.id).all()
        ):
            done_today[batch_id] = {'session_id': session_id, 'total': total, 'came': int(came or 0)}
        ever_marked = bool(done_today) or db.session.query(ClassSession.id).join(
            Attendance, Attendance.session_id == ClassSession.id
        ).filter(ClassSession.batch_id.in_(list(batches))).first() is not None

    def entry(batch, start=None, end=None, title=None):
        return {
            'batch': batch, 'course': course_of[batch.id], 'start': start, 'end': end,
            'title': title, 'students': student_counts.get(batch.id, 0),
            'done': done_today.get(batch.id),
        }

    today_classes, coming_up = [], []
    for day, start, end, row, batch in _scheduled_classes(current_user.id, batches, today):
        if batch.is_dormant:
            continue
        item = entry(batch, start, end, row.title)
        item['day'] = day
        (today_classes if day == today else coming_up).append(item)

    # Nothing on the timetable: offer every active batch of the teacher's own
    # classes (an institute owner sees everyone's classes, but teaches only some).
    other_batches = []
    if not today_classes:
        own = [b for b in batches.values() if course_of[b.id].user_id == current_user.id]
        other_batches = [entry(b) for b in (own or batches.values()) if not b.is_dormant]

    class_rows = []
    for c in courses:
        total, done = topic_counts.get(c.id, (0, 0))
        class_rows.append({
            'course': c,
            'students': sum(student_counts.get(b.id, 0) for b in c.batches),
            'batches': len(c.batches),
            'syllabus_pct': round(done / total * 100) if total else None,
        })

    from app.services.referral_service import referral_service

    return render_template(
        'index.html',
        unapproved_teacher=False,
        teacher_name=teacher_name,
        now_ist=now,
        courses=courses,
        class_rows=class_rows,
        batch_labels={b.id: f"Class {course_of[b.id].grade_level} {course_of[b.id].subject}, {b.name}"
                      for b in batches.values()},
        setup={'has_class': bool(courses), 'has_students': bool(student_counts),
               'has_attendance': ever_marked},
        today_classes=today_classes,
        other_batches=other_batches,
        coming_up=coming_up[:5],
        fees=_fees_to_collect(course_ids, teacher_name),
        attention=children_to_check(list(batches), teacher_name, today),
        referral_stats=referral_service.get_teacher_referral_stats(current_user, public_base_url() + '/'),
    )
