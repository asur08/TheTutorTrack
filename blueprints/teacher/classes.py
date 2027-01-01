"""
Teacher class/course management routes.

Covers: my_classes, create_course, view_course, delete_class,
        teacher_syllabus, add_topic, toggle_topic, delete_topic.
"""
import secrets

from flask import render_template, request, redirect, url_for, flash, jsonify, abort
from flask_login import login_required, current_user

from app import (
    Batch, CourseClass, Enrollment, MasterSyllabus,
    StudentProfile, SyllabusTopic, Topic, db
)
from app.services import DataScopingService
from app.helpers import safe_commit
from app.utils import ist_now
from services.enrollment_service import delete_course, fees_block, ensure_profiles, first_batch
from . import bp


def _batch_exams(batches):
    """Every exam in these batches, newest first, for the class page."""
    from app import Exam, Score
    names = {b.id: b.name for b in batches}
    if not names:
        return []
    exams = Exam.query.filter(Exam.batch_id.in_(list(names))).order_by(
        Exam.date.desc(), Exam.id.desc()
    ).all()
    # Marks of children who have since moved to another batch still count
    # towards the average, never towards "x of y marked".
    marks = {
        row.exam_id: row for row in db.session.query(
            Score.exam_id,
            db.func.sum(db.case((StudentProfile.batch_id == Exam.batch_id, 1), else_=0)).label('graded'),
            db.func.avg(Score.marks_obtained).label('mean'),
        )
        .join(Exam, Exam.id == Score.exam_id)
        .join(StudentProfile, StudentProfile.id == Score.student_id)
        .filter(Exam.batch_id.in_(list(names)))
        .group_by(Score.exam_id)
    }
    sizes = dict(
        db.session.query(StudentProfile.batch_id, db.func.count(StudentProfile.id))
        .filter(StudentProfile.batch_id.in_(list(names)))
        .group_by(StudentProfile.batch_id).all()
    )
    return [{
        'id': e.id,
        'batch_id': e.batch_id,
        'batch_name': names[e.batch_id],
        'name': e.name,
        'date': e.date,
        'total_marks': e.total_marks,
        'graded': int(marks[e.id].graded) if e.id in marks else 0,
        'student_count': sizes.get(e.batch_id, 0),
        'average_pct': (
            round(marks[e.id].mean / e.total_marks * 100, 1)
            if e.id in marks and e.total_marks else None
        ),
    } for e in exams]


@bp.route('/classes')
@login_required
def my_classes():
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        return redirect(url_for('dashboard'))

    # Load the whole tree the loops below walk in a few queries, instead of
    # one query per topic, batch, session, exam and score (audit point 3).
    from sqlalchemy.orm import selectinload
    from app import ClassSession, Exam
    courses = (
        DataScopingService.scope_courses(current_user)
        .options(
            selectinload(CourseClass.topics),
            selectinload(CourseClass.batches).selectinload(Batch.students),
            selectinload(CourseClass.batches)
            .selectinload(Batch.sessions)
            .selectinload(ClassSession.attendance),
            selectinload(CourseClass.batches)
            .selectinload(Batch.exams)
            .selectinload(Exam.scores),
        )
        .all()
    )
    ensure_profiles(courses)

    # One card per class and subject. (Class 10 Maths and Class 10 Science used
    # to share a card, where "Delete" removed only the first of them.)
    unique_classes = []
    course_stats = {}
    seen_grades = set()
    for course in sorted(courses, key=lambda c: (c.grade_level, (c.subject or '').lower(), c.id)):
        grade, grade_courses = course.grade_level, [course]
        key = str(grade) if grade not in seen_grades else f'{grade}-{course.id}'
        seen_grades.add(grade)
        all_batches = []
        student_count = 0
        syllabus_pct_sum = 0
        syllabus_count = 0

        for c in grade_courses:
            total_topics = len(c.topics)
            covered = sum(1 for t in c.topics if t.is_completed)
            syllabus_pct = round((covered / total_topics) * 100) if total_topics > 0 else 0

            total_present = total_possible = 0
            for batch in c.batches:
                all_batches.append(batch)
                student_count += len(batch.students)
                for sess in batch.sessions:
                    batch_size = len(batch.students)
                    if batch_size > 0 and len(sess.attendance) > 0:
                        total_present += sum(1 for a in sess.attendance if a.is_present)
                        total_possible += batch_size
            attendance_pct = round((total_present / total_possible) * 100) if total_possible > 0 else None

            all_scores = []
            for batch in c.batches:
                for exam in batch.exams:
                    for score in exam.scores:
                        if exam.total_marks > 0:
                            all_scores.append((score.marks_obtained / exam.total_marks) * 100)
            avg_score = round(sum(all_scores) / len(all_scores)) if all_scores else None

            course_stats[c.id] = {
                'syllabus_pct': syllabus_pct,
                'attendance_pct': attendance_pct,
                'avg_score': avg_score,
                'student_count': sum(len(b.students) for b in c.batches),
                'batch_count': len(c.batches),
            }

            if syllabus_pct is not None:
                syllabus_pct_sum += syllabus_pct
                syllabus_count += 1

        avg_syllabus = round(syllabus_pct_sum / syllabus_count) if syllabus_count > 0 else 0
        primary_course = grade_courses[0]

        unique_classes.append({
            'key': key,
            'grade_level': grade,
            'primary_course_id': primary_course.id,
            'student_count': student_count,
            'syllabus_pct': avg_syllabus,
            'batches': all_batches,
            'courses': grade_courses
        })

    return render_template('my_classes.html', courses=courses, unique_classes=unique_classes, course_stats=course_stats)


@bp.route('/create_course', methods=['POST'])
@login_required
def create_course():
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        abort(403)

    from app.plan_limits import can_create_course
    allowed, reason = can_create_course(current_user)
    if not allowed:
        flash(reason, 'error')
        return redirect(url_for('teacher.teacher_dashboard'))

    import string

    grade_level_str = request.form.get('grade_level')
    subject = request.form.get('subject')

    if not grade_level_str or not subject:
        return jsonify({"error": "Bad Request", "details": "Missing grade_level or subject in payload"}), 400

    try:
        grade_level = int(grade_level_str)
    except ValueError:
        return jsonify({"error": "Bad Request", "details": "grade_level must be an integer"}), 400

    # The same class and subject twice is a slip. Another subject for the same
    # class is normal, and so is a colleague teaching the same class.
    subject = subject.strip()
    existing = CourseClass.query.filter(
        CourseClass.user_id == current_user.id,
        CourseClass.grade_level == grade_level,
        db.func.lower(CourseClass.subject) == subject.lower(),
    ).first()
    if existing:
        flash(f"You already have Class {grade_level} {subject}. Add a batch to it instead.", "warning")
        return redirect(url_for('teacher.my_classes'))

    # Generate unique 6-character code
    while True:
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        if not CourseClass.query.filter_by(class_code=code).first():
            break

    new_course = CourseClass(
        grade_level=grade_level, subject=subject, class_code=code, user_id=current_user.id,
        institute_id=current_user.primary_institute_id)
    db.session.add(new_course)
    db.session.flush()

    # Automatically create default batch for student enrollments & family access codes
    default_batch = Batch(
        name="Main Batch",
        course_class_id=new_course.id,
        institute_id=current_user.primary_institute_id
    )
    db.session.add(default_batch)
    db.session.flush()

    # Auto-populate syllabus for 2026-27 by default
    topics = MasterSyllabus.query.filter_by(grade_level=grade_level, subject=subject).all()
    if not topics:
        default_topics = [
            f"Core Concepts & Foundations in {subject} (2026-27)",
            f"Advanced Principles of {subject} (2026-27)",
            f"Critical Analysis & Case Studies in {subject} (2026-27)",
            f"Applications & Trends in {subject} (2026-27)",
            "Syllabus Review and Final Examination Prep (2026-27)"
        ]
        for t_name in default_topics:
            new_topic = Topic(name=t_name, course_id=new_course.id, is_custom=False)
            db.session.add(new_topic)
    else:
        for t in topics:
            new_topic = Topic(name=t.topic_name, course_id=new_course.id, is_custom=False)
            db.session.add(new_topic)

    if not safe_commit(f"Class {grade_level} {subject} created with Class Code {code}. Default batch ready for student enrollments."):
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))


@bp.route('/course/<int:course_id>')
@login_required
def view_course(course_id):
    from sqlalchemy.orm import subqueryload
    course = (
        CourseClass.query
        .options(
            subqueryload(CourseClass.batches),
            subqueryload(CourseClass.topics)
        )
        .get_or_404(course_id)
    )

    if current_user.role == 'teacher':
        if not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
            abort(403)
    elif current_user.role == 'student':
        enrollment = Enrollment.query.filter_by(
            student_id=current_user.id, class_id=course.id, status='approved').first()
        if not enrollment:
            abort(403)
    else:
        abort(403)

    ensure_profiles(course)
    if not course.batches:  # every class has at least one batch
        first_batch(course)
        safe_commit()

    class SimpleTopic:
        def __init__(self, id, name, is_completed, is_custom=False):
            self.id = id
            self.name = name
            self.is_completed = is_completed
            self.is_custom = is_custom

    batch_id = request.args.get('batch_id', type=int)
    active_batch = None

    rendered_batches = course.batches

    if batch_id:
        active_batch = Batch.query.get_or_404(batch_id)
        if current_user.role == 'teacher' and not DataScopingService.has_resource_access(current_user, Batch, active_batch.id):
            abort(403)
        if active_batch.course_class_id != course.id:
            abort(403)
        rendered_batches = [active_batch]

        db_topics = SyllabusTopic.query.filter_by(batch_id=active_batch.id).order_by(SyllabusTopic.order_index).all()
        topics = []
        for t in db_topics:
            topics.append(SimpleTopic(
                id=t.id,
                name=t.topic_name,
                is_completed=(t.status.lower() == 'completed'),
                is_custom=False
            ))
    else:
        active_batch = course.batches[0] if course.batches else None
        topics = course.topics

    students = StudentProfile.query.filter_by(
        batch_id=active_batch.id
    ).order_by(StudentProfile.name).all() if active_batch else []
    if current_user.role == 'student':
        # Classmates' names, marks and family codes are not for other students.
        students = [
            s for s in students if current_user.id in (s.student_user_id, s.parent_id)
        ]

    pending_topics = [t for t in topics if not t.is_completed]
    covered_topics = [t for t in topics if t.is_completed]

    class_average = 0.0
    # One query for every student's scores (was ~7 per student).
    StudentProfile.preload_scores(students)
    students_with_records = [s for s in students if len(s.test_records) > 0]

    top_performers = []
    needs_support = []

    if students_with_records:
        class_average = sum(
            s.average_percentage for s in students_with_records) / len(students_with_records)
        for s in students_with_records:
            if s.average_percentage < (class_average * 0.8):
                needs_support.append(s)
            elif s.average_percentage > (class_average * 1.1):
                top_performers.append(s)

    current_date = ist_now().strftime("%A, %B %d, %Y")
    is_trial_expired = (
        current_user.role == 'student'
        and bool(current_user.trial_ends_at)
        and not current_user.is_trial_active
    )

    fee_month = request.args.get('fee_month')
    fee_data = None
    if current_user.role == 'teacher':
        from services.class_fee_service import get_classroom_fee_reconciliation
        fee_data = get_classroom_fee_reconciliation(
            course=course,
            month_year=fee_month,
            batch_id=active_batch.id if active_batch else None
        )

    return render_template('course.html', course=course, students=students,
                           pending_topics=pending_topics, covered_topics=covered_topics,
                           class_average=class_average, top_performers=top_performers,
                           needs_support=needs_support, current_date=current_date,
                           is_trial_expired=is_trial_expired, active_batch=active_batch,
                           rendered_batches=rendered_batches, fee_data=fee_data,
                           batch_exams=(
                               _batch_exams(rendered_batches) if current_user.role == 'teacher' else []
                           ))


@bp.route('/course/<int:course_id>/add_topic', methods=['POST'])
@login_required
def add_topic(course_id):
    # VULN-02 FIX: previously had NO role check AND no ownership check.
    # A student could POST /course/999/add_topic and inject topics into any class.
    course = CourseClass.query.get_or_404(course_id)
    if current_user.role != 'teacher' or not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        abort(403)
    name = request.form.get('topic_name', '').strip()
    if not name:
        flash('Topic name is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    batch_id = request.args.get('batch_id', type=int) or request.form.get('batch_id', type=int)
    if batch_id:
        batch = Batch.query.get_or_404(batch_id)
        if batch.course_class_id != course.id:
            abort(403)
        t = SyllabusTopic(topic_name=name, batch_id=batch_id, status='pending', order_index=99)
        db.session.add(t)
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=course_id, batch_id=batch_id))

    unit = (request.form.get('unit_name') or '').strip()[:120] or None
    last = db.session.query(db.func.max(Topic.order_index)).filter(Topic.course_id == course_id).scalar()
    t = Topic(name=name, course_id=course_id, is_custom=True,
              order_index=(last or 0) + 1, unit_name=unit)
    db.session.add(t)
    safe_commit()
    return redirect(url_for('teacher.view_course', course_id=course_id))


def _own_course_topic(topic_id):
    """A class chapter this teacher may change, or abort."""
    topic = db.session.get(Topic, topic_id)
    if not topic:
        abort(404)
    if current_user.role != 'teacher' or not DataScopingService.has_resource_access(
            current_user, CourseClass, topic.course_id):
        abort(403)
    return topic


@bp.route('/topic/<int:topic_id>/move', methods=['POST'])
@login_required
def move_topic(topic_id):
    """Move a chapter one step up or down the Quest Map path."""
    topic = _own_course_topic(topic_id)
    step = -1 if request.form.get('direction') == 'up' else 1
    ordered = Topic.query.filter_by(course_id=topic.course_id).order_by(
        Topic.order_index, Topic.id).all()
    idx = next(i for i, t in enumerate(ordered) if t.id == topic.id)
    other = idx + step
    if 0 <= other < len(ordered):
        ordered[idx], ordered[other] = ordered[other], ordered[idx]
    # Renumber the whole list so old ties (everything at 0) stop mattering.
    for i, t in enumerate(ordered):
        t.order_index = i
    safe_commit()
    return redirect(url_for('teacher.view_course', course_id=topic.course_id, _anchor='syllabus'))


@bp.route('/topic/<int:topic_id>/unit', methods=['POST'])
@login_required
def set_topic_unit(topic_id):
    """Put a chapter in a unit (a region on the Quest Map). Blank clears it."""
    topic = _own_course_topic(topic_id)
    topic.unit_name = (request.form.get('unit_name') or '').strip()[:120] or None
    safe_commit()
    return redirect(url_for('teacher.view_course', course_id=topic.course_id, _anchor='syllabus'))


@bp.route('/topic/<int:topic_id>/toggle', methods=['POST'])
@login_required
def toggle_topic(topic_id):
    # The two kinds of chapter have separate, overlapping numbers, so the page
    # says which one it means.
    topic = None if request.form.get('kind') == 'batch' else db.session.get(Topic, topic_id)
    if topic:
        if not DataScopingService.has_resource_access(current_user, CourseClass, topic.course_id):
            abort(403)
        topic.is_completed = not topic.is_completed
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=topic.course_id))
    else:
        syllabus_topic = SyllabusTopic.query.get_or_404(topic_id)
        batch = db.session.get(Batch, syllabus_topic.batch_id)
        if not batch:
            flash('Batch not found.', 'error')
            return redirect(url_for('dashboard'))
        if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
            abort(403)
        if syllabus_topic.status.lower() == 'completed':
            syllabus_topic.status = 'pending'
        else:
            syllabus_topic.status = 'completed'
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))


@bp.route('/topic/<int:topic_id>/delete', methods=['POST'])
@login_required
def delete_topic(topic_id):
    # The two kinds of chapter have separate, overlapping numbers, so the page
    # says which one it means.
    topic = None if request.form.get('kind') == 'batch' else db.session.get(Topic, topic_id)
    if topic:
        if not DataScopingService.has_resource_access(current_user, CourseClass, topic.course_id):
            abort(403)
        course_id = topic.course_id
        db.session.delete(topic)
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=course_id))
    else:
        syllabus_topic = SyllabusTopic.query.get_or_404(topic_id)
        batch = db.session.get(Batch, syllabus_topic.batch_id)
        if not batch:
            flash('Batch not found.', 'error')
            return redirect(url_for('dashboard'))
        if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
            abort(403)
        course_id = batch.course_class_id
        db.session.delete(syllabus_topic)
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=course_id, batch_id=batch.id))


@bp.route('/syllabus')
@login_required
def teacher_syllabus():
    """Syllabus overview — displays global syllabus tracker metrics and batch breakdowns."""
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        return redirect(url_for('dashboard'))

    courses = DataScopingService.scope_courses(current_user).all()

    course_data = []
    total_topics_all = 0
    total_completed_all = 0

    for course in courses:
        total_topics = len(course.topics)
        completed_topics = sum(1 for t in course.topics if t.is_completed)

        total_topics_all += total_topics
        total_completed_all += completed_topics

        syllabus_pct = round((completed_topics / total_topics) * 100) if total_topics > 0 else 0

        # Retrieve batches and their syllabus progress details
        batches_data = []
        for batch in course.batches:
            batch_topics = SyllabusTopic.query.filter_by(batch_id=batch.id).all()
            b_total = len(batch_topics)
            b_completed = sum(1 for t in batch_topics if t.status.lower() == 'completed')
            b_pct = round((b_completed / b_total) * 100) if b_total > 0 else 0
            batches_data.append({
                'id': batch.id,
                'name': batch.name,
                'total_topics': b_total,
                'completed_topics': b_completed,
                'syllabus_pct': b_pct,
                'topics': batch_topics
            })

        course_data.append({
            'course': course,
            'syllabus_pct': syllabus_pct,
            'total_topics': total_topics,
            'completed_topics': completed_topics,
            'topics': course.topics,
            'batches': batches_data
        })

    overall_pct = round((total_completed_all / total_topics_all) * 100) if total_topics_all > 0 else 0

    current_date = ist_now().strftime("%A, %B %d, %Y")

    return render_template(
        'syllabus.html',
        courses=courses,
        course_data=course_data,
        overall_pct=overall_pct,
        total_topics=total_topics_all,
        total_completed=total_completed_all,
        current_date=current_date
    )



@bp.route('/teacher/class/delete/<int:class_id>', methods=['POST'])
@login_required
def delete_class(class_id):
    if current_user.role != 'teacher':
        flash('Permission denied.', 'error')
        return redirect(url_for('dashboard'))

    course = CourseClass.query.get_or_404(class_id)
    if DataScopingService.has_resource_access(current_user, CourseClass, class_id):
        kept = fees_block(CourseClass.id == course.id)
        if kept and request.form.get('confirm_fees') != '1':
            flash(kept, 'error')
            return redirect(url_for('teacher.my_classes', confirm_delete=course.id))
        elif delete_course(course.id):
            flash('Class deleted.', 'success')
        else:
            flash('We could not delete this class. Please try again.', 'error')
    else:
        flash('Class not found or access denied.', 'error')

    return redirect(url_for('teacher.my_classes'))


# ---------------------------------------------------------------------------
# Classroom In-Classroom Fee Reconciliation Routes
# ---------------------------------------------------------------------------

@bp.route('/course/<int:course_id>/fees/raise-request', methods=['POST'])
@login_required
def raise_classroom_fees(course_id):
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    course = CourseClass.query.get_or_404(course_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        flash('Unauthorized access to class.', 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    month_year = request.form.get('month_year', '').strip()
    amount_raw = request.form.get('monthly_fee', '').strip()
    amount_override = int(amount_raw) if amount_raw.isdigit() else None

    # Update course default monthly_fee if provided
    if amount_override is not None and amount_override > 0:
        course.monthly_fee = amount_override
        db.session.flush()

    from services.class_fee_service import raise_classroom_fee_request
    result = raise_classroom_fee_request(
        course=course,
        teacher=current_user,
        month_year=month_year or None,
        amount_override=amount_override,
        send_whatsapp=True,
        send_in_background=True,
    )

    if result['error']:
        flash(result['error'], 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id, tab='fees'))
    n = result['created_count']
    parts = [f"Fees for {result['month_year']} added for {n} student{'' if n == 1 else 's'}."
             if n else f"Everyone already has a fee for {result['month_year']}."]
    if result['notified_count'] is None:
        parts.append(f"Sending {result['queued_count']} WhatsApp message(s) to parents now.")
    elif result['notified_count']:
        parts.append(f"Sent {result['notified_count']} WhatsApp message(s) to parents.")
    else:
        parts.append('To remind parents, tap "Open WhatsApp" next to a name.')
    flash(' '.join(parts), 'success')
    return redirect(url_for('teacher.view_course', course_id=course_id, fee_month=result['month_year'], tab='fees'))


@bp.route('/course/<int:course_id>/fees/verify/<int:ledger_id>', methods=['POST'])
@login_required
def verify_classroom_fee(course_id, ledger_id):
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    course = CourseClass.query.get_or_404(course_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        return jsonify({"error": "Unauthorized"}), 403

    action = request.form.get('action') or (request.get_json(silent=True) or {}).get('action', 'confirm')
    payment_method = request.form.get('payment_method') or (request.get_json(silent=True) or {}).get('payment_method', 'cash')
    transaction_ref = request.form.get('transaction_ref') or (request.get_json(silent=True) or {}).get('transaction_ref', '')

    from services.class_fee_service import verify_or_record_payment
    ok, msg = verify_or_record_payment(
        ledger_id=ledger_id,
        teacher=current_user,
        action=action,
        payment_method=payment_method,
        transaction_ref=transaction_ref,
    )

    if request.is_json:
        return jsonify({"success": ok, "message": msg}), (200 if ok else 400)

    flash(msg, "success" if ok else "error")
    fee_month = request.args.get('fee_month') or request.form.get('fee_month')
    return redirect(url_for('teacher.view_course', course_id=course_id, fee_month=fee_month, tab='fees'))


@bp.route('/course/<int:course_id>/fees/nudge/<int:ledger_id>', methods=['POST'])
@login_required
def nudge_classroom_fee(course_id, ledger_id):
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    course = CourseClass.query.get_or_404(course_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        return jsonify({"error": "Unauthorized"}), 403

    from services.class_fee_service import nudge_student_fee
    ok, msg = nudge_student_fee(ledger_id=ledger_id, teacher=current_user)

    if request.is_json:
        return jsonify({"success": ok, "message": msg}), (200 if ok else 400)

    flash(msg, "success" if ok else "error")
    fee_month = request.args.get('fee_month') or request.form.get('fee_month')
    return redirect(url_for('teacher.view_course', course_id=course_id, fee_month=fee_month, tab='fees'))
