"""
Teacher blueprint (core): class management, batches, roster, moderation, syllabus.

All routes require @login_required. Teacher-role gating is inline per route.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, abort, current_app
)
from flask_login import login_required, current_user
import datetime
import secrets

from app import Batch, ClassSchedule, CourseClass, DashboardBatch, Enrollment, FeeLedger, Homework, HomeworkStatus, MasterSyllabus, Student, StudentPost, StudentProfile, StudentRoster, SyllabusTopic, TeacherCode, TestRecord, Topic, User, ParentInteraction, _generate_family_code, db, supabase_client, to_ist
from app.helpers import safe_commit, safe_int
bp = Blueprint('teacher', __name__)

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@bp.route('/teacher/dashboard')
@login_required
def teacher_dashboard():
# Local import removed
    import datetime

    if current_user.role != 'teacher':
        return redirect(url_for('dashboard'))

    # Check approval
    if not bool(current_user.is_approved):
        return render_template('index.html', unapproved_teacher=True)

    courses = CourseClass.query.filter(
        db.cast(CourseClass.user_id, db.String) == str(current_user.id)
    ).all()
    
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
    # Use localized time for week calculation
    now_ist = to_ist(datetime.datetime.now(datetime.UTC))
    today_ist = now_ist.date()
    start_week = today_ist - datetime.timedelta(days=today_ist.weekday())
    end_week = start_week + datetime.timedelta(days=6)
    
    # ClassSchedule uses UTC start_time
    start_week_utc = datetime.datetime.combine(start_week, datetime.time.min).replace(tzinfo=datetime.timezone.utc)
    end_week_utc = datetime.datetime.combine(end_week, datetime.time.max).replace(tzinfo=datetime.timezone.utc)

    sessions = ClassSchedule.query.filter(
        db.cast(ClassSchedule.teacher_id, db.String) == str(current_user.id),
        ClassSchedule.start_time >= start_week_utc,
        ClassSchedule.start_time <= end_week_utc
    ).order_by(ClassSchedule.start_time).all()
    
    this_week_sessions = []
    for s in sessions:
        s_start_ist = to_ist(s.start_time)
        this_week_sessions.append({
            'session': s,
            'batch': s.batch,
            'course': s.batch.course_class,
            'is_today': s_start_ist.date() == today_ist,
            'start_time_ist': s_start_ist
        })

    # Financials
    unpaid_dues = db.session.query(db.func.sum(FeeLedger.amount_due)).filter(
        FeeLedger.class_id.in_([c.id for c in courses]) if courses else False,
        FeeLedger.status == 'unpaid'
    ).scalar() or 0
    
    pending_fees_count = FeeLedger.query.filter(
        FeeLedger.class_id.in_([c.id for c in courses]) if courses else False,
        FeeLedger.status == 'unpaid'
    ).count()

    summary_metrics = {
        'overall_syllabus': overall_syllabus,
        'unpaid_dues': f"₹{unpaid_dues:,}"
    }

    # Teacher Code
    t_code_obj = TeacherCode.query.filter(
        db.cast(TeacherCode.teacher_id, db.String) == str(current_user.id)
    ).first()
    teacher_code = t_code_obj.code if t_code_obj else "N/A"

    return render_template('index.html',
                           courses=courses,
                           course_stats=course_stats,
                           this_week_sessions=this_week_sessions,
                           summary_metrics=summary_metrics,
                           pending_fees_count=pending_fees_count,
                           teacher_code=teacher_code,
                           unapproved_teacher=False)

@bp.route('/classes')
@login_required
def my_classes():
# Local import removed
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        return redirect(url_for('dashboard'))

    courses = CourseClass.query.filter(db.cast(CourseClass.user_id, db.String) == str(current_user.id)).all()

    from collections import defaultdict
    grouped_classes = defaultdict(list)
    for c in courses:
        grouped_classes[c.grade_level].append(c)

    unique_classes = []
    course_stats = {}
    for grade, grade_courses in sorted(grouped_classes.items()):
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
                'student_count': len(c.students),
                'batch_count': len(c.batches),
            }
            
            if syllabus_pct is not None:
                syllabus_pct_sum += syllabus_pct
                syllabus_count += 1

        avg_syllabus = round(syllabus_pct_sum / syllabus_count) if syllabus_count > 0 else 0
        primary_course = grade_courses[0]
        
        unique_classes.append({
            'grade_level': grade,
            'primary_course_id': primary_course.id,
            'student_count': student_count,
            'syllabus_pct': avg_syllabus,
            'batches': all_batches,
            'courses': grade_courses
        })

    return render_template('my_classes.html', courses=courses, unique_classes=unique_classes, course_stats=course_stats)


@bp.route('/student-records', methods=['GET', 'POST'])
@login_required
def student_records():
# Local import removed
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        if request.method == 'POST':
            return jsonify({"error": "Unauthorized"}), 403
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        try:
            data = request.get_json(silent=True)
            if not data:
                return jsonify({"error": "Bad Request", "message": "Request payload must be JSON"}), 400

            batch_id = data.get('batchId')
            if batch_id is None:
                return jsonify({"error": "Bad Request", "message": "Missing critical parameter: batchId"}), 400

            try:
                batch_id = int(batch_id)
            except ValueError:
                return jsonify({"error": "Bad Request", "message": "batchId must be an integer"}), 400

            batch = Batch.query.get(batch_id)
            if not batch:
                return jsonify({"error": "Bad Request", "message": f"Batch with ID {batch_id} not found"}), 400

            if str(batch.course_class.user_id) != str(current_user.id):
                return jsonify({"error": "Forbidden", "message": "You do not have permission to modify this batch"}), 403

            # Plan limit enforcement
            from app.plan_limits import can_add_student
            allowed, reason = can_add_student(current_user)
            if not allowed:
                return jsonify({"error": "Forbidden", "message": reason}), 403

            student_name = data.get('student_name')
            roll_number = data.get('roll_number')
            parent_contact = data.get('parent_contact') or data.get('parent_phone')

            if not student_name or not student_name.strip():
                return jsonify({"error": "Bad Request", "message": "Missing student_name"}), 400

            student_name = student_name.strip()

            # Enforce duplicate check in this batch
            existing_student = StudentProfile.query.filter_by(batch_id=batch_id, name=student_name).first()
            if existing_student:
                return jsonify({"error": "Bad Request", "message": f"Student '{student_name}' is already enrolled in this batch."}), 400

            family_code = _generate_family_code()
            sp = StudentProfile(
                name=student_name,
                age=None,
                batch_id=batch_id,
                parent_phone=parent_contact if parent_contact else None,
                family_access_code=family_code,
                account_status='pending'
            )
            db.session.add(sp)
            if not safe_commit():
                return jsonify({"error": "Internal Server Error", "message": "Failed to enroll student."}), 500

            return jsonify({
                "success": True,
                "message": f"Student '{student_name}' enrolled successfully",
                "student_id": sp.id
            }), 200

        except Exception as e:
            db.session.rollback()
            current_app.logger.error("Error in student-records POST: %s", e, exc_info=True)
            return jsonify({"error": "Internal Server Error", "message": "An unexpected error occurred while processing the request"}), 500

    courses = CourseClass.query.filter(db.cast(CourseClass.user_id, db.String) == str(current_user.id)).all()
    all_students = []
    for c in courses:
        all_students.extend(c.students)

    return render_template('student_records.html', courses=courses, all_students=all_students)


@bp.route('/create_course', methods=['POST'])
@login_required
def create_course():
# Local import removed
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        return "Unauthorized", 403

    # Plan limit enforcement
    from app.plan_limits import can_create_course
    allowed, reason = can_create_course(current_user)
    if not allowed:
        flash(reason, 'error')
        return redirect(url_for('teacher.teacher_dashboard'))

    import string

    grade_level_str = request.form.get('grade_level')
    subject = request.form.get('subject')
    _import_ncert = request.form.get('import_ncert') == 'on'

    if not grade_level_str or not subject:
        return jsonify({"error": "Bad Request", "details": "Missing grade_level or subject in payload"}), 400

    try:
        grade_level = int(grade_level_str)
    except ValueError:
        return jsonify({"error": "Bad Request", "details": "grade_level must be an integer"}), 400

    # Enforce unique class constraint per teacher
    existing = CourseClass.query.filter(
        CourseClass.grade_level == grade_level,
        CourseClass.user_id == current_user.id
    ).first()
    if existing:
        flash(f"Class {grade_level} already exists.", "warning")
        return redirect(url_for('teacher.my_classes'))
    # Generate unique 6-character code
    while True:
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        if not CourseClass.query.filter_by(class_code=code).first():
            break

    new_course = CourseClass(
        grade_level=grade_level, subject=subject, class_code=code, user_id=current_user.id)
    db.session.add(new_course)
    db.session.flush()  # Get ID before commit

    # Auto-populate syllabus for 2026-27 by default
    topics = MasterSyllabus.query.filter_by(grade_level=grade_level, subject=subject).all()
    if not topics:
        # Fallback topics for the subject if none found in MasterSyllabus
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

    if not safe_commit():
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))



@bp.route('/course/<int:course_id>')
@login_required
def view_course(course_id):
# Local import removed
    course = CourseClass.query.get_or_404(course_id)

    # Check access permissions
    if current_user.role == 'teacher':
        if str(course.user_id) != str(current_user.id):
            return "Unauthorized", 403
    elif current_user.role == 'student':
        enrollment = Enrollment.query.filter_by(
            student_id=current_user.id, class_id=course.id, status='approved').first()
        if not enrollment:
            return "Unauthorized. You are not approved for this class.", 403
    else:
        return "Unauthorized", 403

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
        if active_batch.course_class_id != course.id:
            abort(403)
        rendered_batches = [active_batch]
        
        # Scope students to StudentProfile belonging to this batch
        students = StudentProfile.query.filter_by(batch_id=active_batch.id).all()
        
        # Scope syllabus topics to SyllabusTopic belonging to this batch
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
        students = course.students
        topics = course.topics

    pending_topics = [t for t in topics if not t.is_completed]
    covered_topics = [t for t in topics if t.is_completed]

    # Analytics Logic
    class_average = 0.0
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

    current_date = datetime.datetime.now().strftime("%A, %B %d, %Y")
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    is_trial_expired = False
    if current_user.role == 'student' and current_user.trial_ends_at:
        if current_user.trial_ends_at < now:
            is_trial_expired = True

    return render_template('course.html', course=course, students=students,
                           pending_topics=pending_topics, covered_topics=covered_topics,
                           class_average=class_average, top_performers=top_performers,
                           needs_support=needs_support, current_date=current_date, 
                           is_trial_expired=is_trial_expired, active_batch=active_batch,
                           rendered_batches=rendered_batches)


@bp.route('/batch/<int:batch_id>')
@login_required
def view_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))


@bp.route('/course/<int:course_id>/add_student', methods=['POST'])
@login_required
def add_student(course_id):
# Local import removed
    # VULN-01 FIX: explicit role + ownership check prevents IDOR.
    # Without this, Teacher B could POST to /course/<Teacher A's id>/add_student.
    course = CourseClass.query.get_or_404(course_id)
    if current_user.role != 'teacher' or str(course.user_id) != str(current_user.id):
        return "Unauthorized", 403

    # Plan limit enforcement
    from app.plan_limits import can_add_student
    allowed, reason = can_add_student(current_user)
    if not allowed:
        flash(reason, 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    name = request.form.get('student_name', '').strip()
    if not name:
        flash('Student name is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))
    roll_number = request.form.get('roll_number', '')
    parent_phone = request.form.get('parent_phone', '')

    existing_student = Student.query.filter_by(course_id=course_id, name=name).first()
    if existing_student:
        flash(f'Student "{name}" is already enrolled in this class.', 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    new_student = Student(name=name, roll_number=roll_number,
                          parent_phone=parent_phone, course_id=course_id)
    db.session.add(new_student)
    safe_commit()
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/course/<int:course_id>/add_topic', methods=['POST'])
@login_required
def add_topic(course_id):
# Local import removed
    # VULN-02 FIX: previously had NO role check AND no ownership check.
    # A student could POST /course/999/add_topic and inject topics into any class.
    course = CourseClass.query.get_or_404(course_id)
    if current_user.role != 'teacher' or str(course.user_id) != str(current_user.id):
        return "Unauthorized", 403
    name = request.form.get('topic_name', '').strip()
    if not name:
        flash('Topic name is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    batch_id = request.args.get('batch_id', type=int) or request.form.get('batch_id', type=int)
    if batch_id:
        t = SyllabusTopic(topic_name=name, batch_id=batch_id, status='pending', order_index=99)
        db.session.add(t)
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=course_id, batch_id=batch_id))

    t = Topic(name=name, course_id=course_id, is_custom=True)
    db.session.add(t)
    safe_commit()
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/topic/<int:topic_id>/toggle', methods=['POST'])
@login_required
def toggle_topic(topic_id):
# Local import removed
    topic = Topic.query.get(topic_id)
    if topic:
        if str(topic.course.user_id) != str(current_user.id):
            return "Unauthorized", 403
        topic.is_completed = not topic.is_completed
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=topic.course_id))
    else:
        syllabus_topic = SyllabusTopic.query.get_or_404(topic_id)
        batch = Batch.query.get(syllabus_topic.batch_id)
        if not batch:
            flash('Batch not found.', 'error')
            return redirect(url_for('dashboard'))
        if str(batch.course_class.user_id) != str(current_user.id):
            return "Unauthorized", 403
        if syllabus_topic.status.lower() == 'completed':
            syllabus_topic.status = 'pending'
        else:
            syllabus_topic.status = 'completed'
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))


@bp.route('/topic/<int:topic_id>/delete', methods=['POST'])
@login_required
def delete_topic(topic_id):
# Local import removed
    topic = Topic.query.get(topic_id)
    if topic:
        if str(topic.course.user_id) != str(current_user.id):
            return "Unauthorized", 403
        course_id = topic.course_id
        db.session.delete(topic)
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=course_id))
    else:
        syllabus_topic = SyllabusTopic.query.get_or_404(topic_id)
        batch = Batch.query.get(syllabus_topic.batch_id)
        if not batch:
            flash('Batch not found.', 'error')
            return redirect(url_for('dashboard'))
        if str(batch.course_class.user_id) != str(current_user.id):
            return "Unauthorized", 403
        course_id = batch.course_class_id
        db.session.delete(syllabus_topic)
        safe_commit()
        return redirect(url_for('teacher.view_course', course_id=course_id, batch_id=batch.id))


@bp.route('/course/<int:course_id>/create_batch', methods=['POST'])
@login_required
def create_batch(course_id):
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    course = CourseClass.query.get_or_404(course_id)
    if str(course.user_id) != str(current_user.id):
        return "Unauthorized", 403

    # Plan limit enforcement (batches count as courses)
    from app.plan_limits import can_create_course
    allowed, reason = can_create_course(current_user)
    if not allowed:
        flash(reason, 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    batch_name = request.form.get('batch_name', '').strip()
    grade = request.form.get('grade') or request.form.get('grade_level') or str(course.grade_level)
    subject = request.form.get('subject') or course.subject

    if not batch_name:
        flash('Batch name is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    # A5 FIX: dual-write Batch + DashboardBatch atomically. Both inserts
    # share one SQLAlchemy session, so the single commit() at the bottom
    # of this block is the transaction boundary. If either flush() or
    # the topic insert raises, the global error handler rolls back the
    # session and neither row persists. Wrap explicitly so an unrelated
    # exception (e.g. NCERT_SYLLABUS lookup) cannot orphan one half.
    try:
        new_batch = Batch(name=batch_name, course_class_id=course_id)
        db.session.add(new_batch)
        db.session.flush()

        # Mirror in dashboard_batches
        db_batch = DashboardBatch(teacher_id=current_user.id, batch_name=batch_name, subject=subject)
        db.session.add(db_batch)
        db.session.flush()
    except Exception:
        db.session.rollback()
        raise

    from utils.curriculum_data import NCERT_SYLLABUS
    chapters = NCERT_SYLLABUS.get(str(grade), {}).get(subject, [])

    if chapters:
        topics_to_insert = []
        for idx, ch in enumerate(chapters):
            topics_to_insert.append(SyllabusTopic(
                batch_id=new_batch.id,
                topic_name=ch,
                status='Not Started',
                planned_hours=0,
                taught_hours=0,
                order_index=idx + 1
            ))
        db.session.add_all(topics_to_insert)

    if not safe_commit('Batch created successfully. Official NCERT Syllabus imported.'):
        return redirect(url_for('teacher.view_course', course_id=course_id))
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/api/batches/create', methods=['POST'])
@login_required
def api_create_batch():
# Local import removed
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    if request.is_json:
        payload = request.get_json(silent=True) or {}
    else:
        payload = request.form

    grade = str(payload.get('grade') or payload.get('grade_level') or '').strip()
    subject = str(payload.get('subject') or '').strip()
    batch_name = str(payload.get('batch_name') or '').strip()

    if not batch_name:
        if request.is_json:
            return jsonify({'error': 'Batch name is required.'}), 400
        else:
            flash('Batch name is required.', 'error')
            return redirect(request.referrer or url_for('dashboard'))

    course = CourseClass.query.filter(
        db.cast(CourseClass.user_id, db.String) == str(current_user.id),
        CourseClass.grade_level == (int(grade) if grade.isdigit() else 11),
        CourseClass.subject == subject
    ).first()
    if not course:
        course = CourseClass(user_id=current_user.id, grade_level=int(grade) if grade.isdigit() else 11, subject=subject)
        db.session.add(course)
        db.session.flush()

    # A5 FIX: same atomic dual-write pattern as the form-based handler.
    try:
        new_batch = Batch(name=batch_name, course_class_id=course.id)
        db.session.add(new_batch)
        db.session.flush()

        batch_id = new_batch.id

        db_batch = DashboardBatch(teacher_id=current_user.id, batch_name=batch_name, subject=subject)
        db.session.add(db_batch)
        db.session.flush()
    except Exception:
        db.session.rollback()
        raise

    from utils.curriculum_data import NCERT_SYLLABUS
    chapters = NCERT_SYLLABUS.get(grade, {}).get(subject, [])

    if chapters:
        topics_to_insert = []
        for idx, ch in enumerate(chapters):
            topics_to_insert.append(SyllabusTopic(
                batch_id=batch_id,
                topic_name=ch,
                status='Not Started',
                planned_hours=0,
                taught_hours=0,
                order_index=idx + 1
            ))
        db.session.add_all(topics_to_insert)

    if not safe_commit():
        if request.is_json:
            return jsonify({'error': 'Database error. Please try again.'}), 500
        flash('An error occurred. Please try again.', 'error')
        return redirect(request.referrer or url_for('dashboard'))

    if request.is_json:
        return jsonify({
            'success': True,
            'message': 'Batch created successfully. Official NCERT Syllabus imported.',
            'batch_id': batch_id
        }), 201
    else:
        flash('Batch created successfully. Official NCERT Syllabus imported.', 'success')
        return redirect(url_for('teacher.view_course', course_id=course.id))


@bp.route('/batch/edit/<int:batch_id>', methods=['GET', 'POST'])
@login_required
def edit_batch(batch_id):
# Local import removed
    batch = Batch.query.get_or_404(batch_id)
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)
    if request.method == 'POST':
        name = request.form.get('batch_name', '').strip()
        if not name:
            flash('Batch name is required.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch_id))
        batch.name = name
        if not safe_commit('Batch updated.'):
            return redirect(url_for('teacher.edit_batch', batch_id=batch_id))
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return render_template('edit_batch.html', batch=batch)


@bp.route('/batch/delete/<int:batch_id>', methods=['POST'])
@login_required
def delete_batch(batch_id):
# Local import removed
    batch = Batch.query.get_or_404(batch_id)
    course_id = batch.course_class_id
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)
    # Cascade-delete sessions (attendance cascades from ClassSession)
    for session in list(batch.sessions):
        db.session.delete(session)
    db.session.delete(batch)
    if not safe_commit('Batch and all its data deleted.'):
        return redirect(url_for('teacher.view_course', course_id=course_id))
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/batch/reset/<int:batch_id>', methods=['POST'])
@login_required
def reset_batch(batch_id):
# Local import removed
    batch = Batch.query.get_or_404(batch_id)
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)
    # Wipe all sessions + attendance (attendance cascades from ClassSession)
    for session in list(batch.sessions):
        db.session.delete(session)
    # Reset syllabus completion flags for this course
    Topic.query.filter_by(course_id=batch.course_class_id).update(
        {'is_completed': False}, synchronize_session=False)
    # Optional grade promotion
    if request.form.get('grade_bump') == '1':
        batch.course_class.grade_level += 1
    if not safe_commit('Batch reset for new year. Attendance cleared and syllabus reset.'):
        return redirect(url_for('teacher.edit_batch', batch_id=batch_id))
    return redirect(url_for('teacher.edit_batch', batch_id=batch_id))


@bp.route('/batch/<int:batch_id>/add_student', methods=['POST'])
@login_required
def add_student_to_batch(batch_id):
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    batch = Batch.query.get_or_404(batch_id)
    if str(batch.course_class.user_id) != str(current_user.id):
        return "Unauthorized", 403

    # Plan limit enforcement
    from app.plan_limits import can_add_student
    allowed, reason = can_add_student(current_user)
    if not allowed:
        flash(reason, 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    name = request.form.get('student_name', '').strip()
    age_raw = request.form.get('age', '').strip()
    parent_phone = request.form.get('parent_phone', '').strip()
    if not name:
        flash('Student name is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    existing_student = StudentProfile.query.filter_by(batch_id=batch_id, name=name).first()
    if existing_student:
        flash(f'Student "{name}" is already enrolled in this batch.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    family_code = _generate_family_code()
    sp = StudentProfile(
        name=name,
        age=int(age_raw) if age_raw.isdigit() else None,
        batch_id=batch_id,
        parent_phone=parent_phone if parent_phone else None,
        family_access_code=family_code,
        account_status='pending'
    )
    db.session.add(sp)
    if not safe_commit(f'Student "{name}" added. Share Family Code: {family_code}'):
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))


@bp.route('/batch/<int:batch_id>/bulk_onboard', methods=['POST'])
@login_required
def bulk_onboard(batch_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    batch = Batch.query.get_or_404(batch_id)
    if str(batch.course_class.user_id) != str(current_user.id):
        return "Unauthorized", 403

    # Premium gate
    if current_user.plan_type not in ['center', 'enterprise']:
        flash('Bulk CSV Student Onboarding is a premium feature exclusive to Center and Enterprise plans.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    file = request.files.get('csv_file')
    if not file or not file.filename.endswith('.csv'):
        flash('Please upload a valid CSV file.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    import csv
    import io
    
    try:
        # Read the file content
        stream = io.StringIO(file.stream.read().decode("utf-8-sig"), newline=None)
        csv_reader = csv.reader(stream)
        
        # Check headers
        header = next(csv_reader, None)
        if not header:
            flash('The CSV file is empty.', 'error')
            return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
        
        rows = []
        # Basic normalization to see if header exists
        h0 = str(header[0]).lower().strip()
        if 'name' in h0 or 'roll' in h0 or 'student' in h0:
            pass # Skip header row
        else:
            rows.append(header) # Treat it as actual data
            
        for r in csv_reader:
            if r:
                rows.append(r)
                
        if not rows:
            flash('No student records found in the CSV.', 'error')
            return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

        from app.plan_limits import can_add_student
        
        success_count = 0
        skipped_count = 0
        limit_reached = False
        reason = ""
        
        for row in rows:
            if not row:
                continue
            name = str(row[0]).strip()
            if not name:
                skipped_count += 1
                continue
                
            # Parse age
            age = None
            if len(row) > 1:
                age_str = str(row[1]).strip()
                if age_str.isdigit():
                    age = int(age_str)
                    
            # Check tier limit
            allowed, limit_reason = can_add_student(current_user)
            if not allowed:
                limit_reached = True
                reason = limit_reason
                break
                
            family_code = _generate_family_code()
            sp = StudentProfile(
                name=name,
                age=age,
                batch_id=batch_id,
                family_access_code=family_code,
                account_status='pending'
            )
            db.session.add(sp)
            success_count += 1

        if not safe_commit():
            flash("Failed to save bulk onboarding data. Please try again.", 'error')
            return redirect(request.referrer or url_for('teacher.teacher_dashboard'))

        if limit_reached:
            flash(f"Successfully onboarded {success_count} students. Limit reached: {reason}", 'warning')
        else:
            msg = f"Successfully bulk onboarded {success_count} students."
            if skipped_count > 0:
                msg += f" (Skipped {skipped_count} invalid records)"
            flash(msg, 'success')
            
    except Exception as e:
        db.session.rollback()
        current_app.logger.error("CSV parsing error: %s", e, exc_info=True)
        flash("Error parsing CSV. Please check the file format and try again.", 'error')
        
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))


@bp.route('/approve_request/<int:enrollment_id>', methods=['POST'])
@login_required
def approve_request(enrollment_id):
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403

    enrollment = Enrollment.query.get_or_404(enrollment_id)
    if str(enrollment.course.user_id) != str(current_user.id):
        return "Unauthorized", 403

    enrollment.status = 'approved'
    if not safe_commit(f'Approved student {enrollment.student_user.username}.'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))


@bp.route('/reject_request/<int:enrollment_id>', methods=['POST'])
@login_required
def reject_request(enrollment_id):
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403

    enrollment = Enrollment.query.get_or_404(enrollment_id)
    if str(enrollment.course.user_id) != str(current_user.id):
        return "Unauthorized", 403

    db.session.delete(enrollment)
    if not safe_commit('Rejected student request.'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))


@bp.route('/teacher/student/delete/<int:student_id>', methods=['POST', 'DELETE'])
@login_required
def delete_student_from_roster(student_id):
# Local import removed
    if current_user.role != 'teacher':
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'success': False, 'message': 'Permission denied.'}), 403
        flash('Permission denied.', 'error')
        return redirect(url_for('dashboard'))
        
    s = StudentProfile.query.filter_by(id=student_id).first()
    if s:
        b = db.session.get(Batch, s.batch_id)
        if b and b.course_class and str(b.course_class.user_id) == str(current_user.id):
            student_name = s.name
            db.session.delete(s)
            if not safe_commit():
                if request.is_json or request.headers.get('Accept') == 'application/json' or request.method == 'DELETE':
                    return jsonify({'success': False, 'message': 'Database error while removing student.'}), 500
                return redirect(url_for('dashboard'))
            if request.is_json or request.headers.get('Accept') == 'application/json' or request.method == 'DELETE':
                return jsonify({'success': True, 'message': f'Student {student_name} removed successfully.'}), 200
            flash(f'Student {student_name} removed successfully.', 'success')
            return redirect(url_for('dashboard'))

    std = Student.query.filter_by(id=student_id).first()
    if std:
        if std.course and str(std.course.user_id) == str(current_user.id):
            student_name = std.name
            db.session.delete(std)
            if not safe_commit():
                if request.is_json or request.headers.get('Accept') == 'application/json' or request.method == 'DELETE':
                    return jsonify({'success': False, 'message': 'Database error while removing student.'}), 500
                return redirect(url_for('dashboard'))
            if request.is_json or request.headers.get('Accept') == 'application/json' or request.method == 'DELETE':
                return jsonify({'success': True, 'message': f'Student {student_name} removed successfully.'}), 200
            flash(f'Student {student_name} removed successfully.', 'success')
            return redirect(url_for('dashboard'))

    sr = StudentRoster.query.filter_by(id=student_id, teacher_id=current_user.id).first()
    if sr:
        db.session.delete(sr)
        if not safe_commit():
            if request.is_json or request.headers.get('Accept') == 'application/json' or request.method == 'DELETE':
                return jsonify({'success': False, 'message': 'Database error while removing student.'}), 500
            return redirect(url_for('dashboard'))
        if request.is_json or request.headers.get('Accept') == 'application/json' or request.method == 'DELETE':
            return jsonify({'success': True, 'message': 'Student removed from roster successfully.'}), 200
        flash('Student removed from roster successfully.', 'success')
        return redirect(url_for('dashboard'))
        
    if request.is_json or request.headers.get('Accept') == 'application/json' or request.method == 'DELETE':
        return jsonify({'success': False, 'message': 'Student not found or access denied.'}), 404
    flash('Student not found or access denied.', 'error')
    return redirect(url_for('dashboard'))

@bp.route('/teacher/class/delete/<int:class_id>', methods=['POST'])
@login_required
def delete_class(class_id):
# Local import removed
    if current_user.role != 'teacher':
        flash('Permission denied.', 'error')
        return redirect(url_for('dashboard'))
        
    course = CourseClass.query.filter(
        CourseClass.id == class_id,
        db.cast(CourseClass.user_id, db.String) == str(current_user.id)
    ).first()
    if course:
        db.session.delete(course)
        if not safe_commit('Class removed successfully.'):
            pass  # flash already shown by safe_commit
    else:
        flash('Class not found or access denied.', 'error')
        
    return redirect(url_for('teacher.my_classes'))


@bp.route('/syllabus')
@login_required
def teacher_syllabus():
    """Syllabus overview — redirects to My Classes where syllabus is managed per-batch."""
    return redirect(url_for('teacher.my_classes'))


@bp.route('/batches/<int:batch_id>/toggle-dormant', methods=['POST'])
@login_required
def toggle_dormant(batch_id):
# Local import removed
    if current_user.role != 'teacher':
        flash('Unauthorized access.', 'error')
        return redirect(url_for('dashboard'))
    batch = Batch.query.get_or_404(batch_id)
    # verify ownership
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)

    is_dormant = request.form.get('is_dormant') == '1'
    dormant_until_str = request.form.get('dormant_until')

    if is_dormant:
        if not dormant_until_str:
            flash('Please select a valid "Dormant Until" date.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch.id))

        try:
            dormant_until = datetime.datetime.strptime(dormant_until_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch.id))

        today = datetime.date.today()
        diff_days = (dormant_until - today).days
        if diff_days < 15:
            flash('Dormant Mode requires a minimum period of 15 days.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch.id))

        # Check allowance days
        used = batch.dormant_allowance_used or 0
        if used >= 14:
            flash('Your annual 14-day dormant allowance has been exhausted. Purchase an extension pack.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch.id))

        batch.is_dormant = True
        batch.dormant_until = dormant_until
        batch.dormant_allowance_used = used + min(14 - used, diff_days)
    else:
        batch.is_dormant = False
        batch.dormant_until = None

    if not safe_commit('Batch dormant mode settings saved successfully.'):
        return redirect(url_for('teacher.edit_batch', batch_id=batch.id))
    return redirect(url_for('teacher.edit_batch', batch_id=batch.id))


@bp.route('/batches/<int:batch_id>/buy-extension', methods=['POST'])
@login_required
def buy_extension(batch_id):
# Local import removed
    if current_user.role != 'teacher':
        flash('Unauthorized access.', 'error')
        return redirect(url_for('dashboard'))
    batch = Batch.query.get_or_404(batch_id)
    # verify ownership
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)

    # H7 FIX: This route previously granted free extensions with no payment
    # verification. Until a real payment gateway is integrated, block the
    # action and show an informational message.
    flash(
        'Dormant Extension Packs require payment integration (₹150). '
        'This feature is coming soon — please contact support@thetutortrack.com '
        'to request an extension manually.',
        'info'
    )
    return redirect(url_for('teacher.edit_batch', batch_id=batch.id))


# --- Blueprint Registration ---
# Routes extracted from this file live in blueprints/. Registration MUST happen
# at the bottom so all helpers (calculate_teacher_bill, send_reset_email, etc.)
# are defined before blueprint modules import them.
@bp.route('/api/teacher/assign_roster_student', methods=['POST'])
@login_required
def assign_roster_student():
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    roster_id = request.form.get('roster_id')
    batch_id = request.form.get('batch_id')
    status = request.form.get('status', 'Active')

    if not roster_id:
        return jsonify({"error": "Bad Request", "details": "Missing roster_id in payload"}), 400

    entry = StudentRoster.query.get_or_404(roster_id)
    if str(entry.teacher_id) != str(current_user.id):
        return "Unauthorized", 403

    profile = StudentProfile.query.filter_by(parent_id=entry.student_id, batch_id=batch_id).first()
    if not profile and batch_id:
        batch = db.session.get(Batch, batch_id)
        if batch:
            import string
            code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
            student_user = db.session.get(User, entry.student_id)
            profile = StudentProfile(
                name=student_user.display_name or student_user.username.split('@')[0],
                batch_id=batch_id,
                parent_id=entry.student_id,
                family_access_code=code,
                account_status='active'
            )
            db.session.add(profile)

    entry.status = status
    if not safe_commit('Student roster entry updated successfully!'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))


@bp.route('/moderation')
@login_required
def moderate_student_corner():
    courses = CourseClass.query.filter(db.cast(CourseClass.user_id, db.String) == str(current_user.id)).all()
    batch_ids = [b.id for c in courses for b in c.batches]
    pending_posts = StudentPost.query.filter(
        StudentPost.batch_id.in_(batch_ids),
        StudentPost.status == "Pending"
    ).all()
    return render_template('moderation.html', pending_posts=pending_posts)


@bp.route('/api/posts/moderate', methods=['POST'])
@login_required
def moderate_post():
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    post_id = request.form.get('post_id')
    action = request.form.get('action') # 'approve' or 'reject'
    post = StudentPost.query.get_or_404(post_id)

    # Check that this post belongs to a batch the teacher owns
    course = CourseClass.query.get_or_404(post.batch.course_class_id)
    if str(course.user_id) != str(current_user.id):
        return "Unauthorized", 403

    if action == 'approve':
        post.status = 'Published'
    elif action == 'reject':
        post.status = 'Rejected'

    if not safe_commit(f'Post has been {post.status.lower()}ed.'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))


@bp.route('/student/<int:student_id>/add_marks', methods=['POST'])
@login_required
def add_marks(student_id):
# Local import removed
    # VULN-05 FIX: explicit teacher role guard. Implicit ownership check alone
    # is insufficient — an admin whose user.id coincidentally matches a course
    # owner would otherwise pass the second check.
    if current_user.role != 'teacher':
        return "Unauthorized", 403

    topic_name = request.form.get('topic_name', '').strip()
    marks_obtained = safe_int(request.form.get('marks_obtained'))
    total_marks = safe_int(request.form.get('total_marks', 100), default=100)
    test_date_str = request.form.get('test_date', '').strip()

    if not topic_name or marks_obtained is None or not test_date_str:
        flash('Topic name, marks, and test date are required.', 'error')
        return redirect(request.referrer or url_for('dashboard'))

    try:
        test_date = datetime.datetime.strptime(test_date_str, "%Y-%m-%d").date()
    except ValueError:
        flash('Invalid date format.', 'error')
        return redirect(request.referrer or url_for('dashboard'))

    student = Student.query.get(student_id)
    if student:
        if str(student.course.user_id) != str(current_user.id):
            return "Unauthorized", 403
        record = TestRecord(student_id=student.id, topic_name=topic_name, marks_obtained=marks_obtained,
                            total_marks=total_marks, test_date=test_date)
        db.session.add(record)
        if not safe_commit():
            return redirect(request.referrer or url_for('dashboard'))
        return redirect(url_for('teacher.view_course', course_id=student.course_id))
    else:
        from app.models.assessment import Exam, Score
        student_profile = StudentProfile.query.get_or_404(student_id)
        batch = Batch.query.get(student_profile.batch_id)
        if not batch:
            flash('Batch not found.', 'error')
            return redirect(url_for('dashboard'))
        if str(batch.course_class.user_id) != str(current_user.id):
            return "Unauthorized", 403

        exam = Exam.query.filter_by(batch_id=batch.id, name=topic_name).first()
        if not exam:
            exam = Exam(batch_id=batch.id, name=topic_name, date=test_date, total_marks=total_marks)
            db.session.add(exam)
            db.session.flush()

        score = Score.query.filter_by(exam_id=exam.id, student_id=student_profile.id).first()
        if not score:
            score = Score(exam_id=exam.id, student_id=student_profile.id, marks_obtained=marks_obtained)
            db.session.add(score)
        else:
            score.marks_obtained = marks_obtained

        if not safe_commit():
            return redirect(request.referrer or url_for('dashboard'))
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))


@bp.route('/homework/delete/<int:hw_id>', methods=['POST'])
@login_required
def delete_homework(hw_id):
# Local import removed
    hw = Homework.query.get_or_404(hw_id)
    batch = Batch.query.get_or_404(hw.batch_id)
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)
    
    course_id = batch.course_class_id
    title = hw.title
    file_hash = hw.file_hash
    
    if file_hash:
        other_hw = Homework.query.filter(Homework.file_hash == file_hash, Homework.id != hw.id).first()
        if not other_hw and supabase_client:
            try:
                import re
                match = re.search(r'homework-materials/([^?]+)', hw.resource_url or '')
                if match:
                    supa_path = match.group(1)
                    supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).remove([supa_path])
            except Exception as e:
                print(f"[SUPABASE] Cleanup on delete failed: {e}")

    HomeworkStatus.query.filter_by(homework_id=hw_id).delete()
    db.session.delete(hw)
    if not safe_commit(f'Homework "{title}" deleted.'):
        return redirect(url_for('teacher.view_course', course_id=course_id))
    return redirect(url_for('teacher.view_course', course_id=course_id))


# ---------------------------------------------------------------------------
# CSV Export (Pro + above)
# ---------------------------------------------------------------------------

@bp.route('/export/students.csv')
@login_required
def export_students_csv():
    """
    Download all students across all classes as a CSV file.
    Gated to Pro plan and above (max_courses >= 3 or None).
    """
    import csv
    import io
    from flask import Response
    from app.plan_limits import get_plan_config

    if current_user.role != 'teacher':
        abort(403)

    cfg = get_plan_config(current_user)
    plan_name = cfg['display_name']
    # Starter has max_courses == 1; Pro and above have 3 or None.
    if cfg['max_courses'] == 1:
        flash(
            f'CSV export is available on the Pro Tutor plan and above. '
            f'You are currently on the {plan_name} plan.', 'error'
        )
        return redirect(url_for('teacher.teacher_dashboard'))

    courses = CourseClass.query.filter(
        db.cast(CourseClass.user_id, db.String) == str(current_user.id)
    ).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Student Name', 'Roll Number', 'Parent Phone', 'Class Name', 'Grade', 'Subject'])

    for course in courses:
        class_label = f"Grade {course.grade_level} – {course.subject}"
        for student in course.students:
            writer.writerow([
                student.name,
                student.roll_number or '',
                student.parent_phone or '',
                class_label,
                course.grade_level,
                course.subject,
            ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=tutortrack_students.csv'}
    )


@bp.route('/teacher/inbox')
@login_required
def teacher_inbox():
    if current_user.role != 'teacher':
        return "Unauthorized", 403
        
    interactions = ParentInteraction.query.filter_by(teacher_id=current_user.id).order_by(
        ParentInteraction.is_resolved.asc(),
        ParentInteraction.created_at.desc()
    ).all()
    
    return render_template('teacher_inbox.html', interactions=interactions)


@bp.route('/teacher/interaction/<int:interaction_id>/reply', methods=['POST'])
@login_required
def reply_to_interaction(interaction_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
        
    interaction = ParentInteraction.query.get_or_404(interaction_id)
    if str(interaction.teacher_id) != str(current_user.id):
        return "Unauthorized", 403
        
    reply = request.form.get('reply', '').strip()
    if not reply:
        flash('Reply message cannot be empty.', 'error')
        return redirect(url_for('teacher.teacher_inbox'))
        
    interaction.reply = reply
    interaction.is_resolved = True
    interaction.resolved_at = datetime.datetime.now(datetime.UTC)
    if not safe_commit('Response recorded and conversation marked resolved successfully!'):
        return redirect(url_for('teacher.teacher_inbox'))
    return redirect(url_for('teacher.teacher_inbox'))


@bp.route('/batch/<int:batch_id>/link_student_by_code', methods=['POST'])
@login_required
def link_student_by_code(batch_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    batch = Batch.query.get_or_404(batch_id)
    if str(batch.course_class.user_id) != str(current_user.id):
        return "Unauthorized", 403

    # --- 1. Input validation ---
    student_code = request.form.get('student_code', '').strip().upper()
    if not student_code:
        flash('Student code is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))

    # --- 2. Locate the student user ---
    student_user = User.query.filter_by(student_code=student_code, role='student').first()
    if not student_user:
        flash(f"No student found with code '{student_code}'. Ask the student to share their code from the Student App.", 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))

    # --- 3. Duplicate-link guard: already linked to THIS batch ---
    if student_user.linked_batch_id == batch_id:
        flash(
            f"'{student_user.display_name or student_user.username}' is already linked to this batch.",
            'warning'
        )
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))

    # --- 4. Duplicate-link guard: linked to a DIFFERENT batch ---
    if student_user.linked_batch_id and student_user.linked_batch_id != batch_id:
        flash(
            f"'{student_user.display_name or student_user.username}' is already linked to another batch. "
            "They must unlink from their current batch first.",
            'warning'
        )
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))

    # --- 5. Write to DB inside try/except ---
    try:
        # Link the student User
        student_user.linked_teacher_id = current_user.id
        student_user.linked_batch_id = batch.id
        student_user.linked_at = datetime.datetime.now(datetime.UTC)

        # Also create a StudentProfile for them if it doesn't exist
        sp = StudentProfile.query.filter_by(parent_id=student_user.id, batch_id=batch.id).first()
        if not sp:
            family_code = _generate_family_code()
            safe_name = (
                student_user.display_name
                or (student_user.username.split('@')[0] if student_user.username else 'Student')
            )
            sp = StudentProfile(
                name=safe_name,
                batch_id=batch.id,
                parent_id=student_user.id,
                family_access_code=family_code,
                account_status='active',
                age=student_user.age
            )
            db.session.add(sp)

        if not safe_commit(f"Student '{student_user.display_name or student_user.username}' linked successfully."):
            flash("Failed to link student. Please try again.", 'error')
            return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))

    except Exception as exc:
        db.session.rollback()
        import sqlalchemy.exc
        if isinstance(exc, sqlalchemy.exc.IntegrityError):
            # Unique constraint on family_access_code or duplicate profile row
            current_app.logger.error("Link Student Failure [IntegrityError]: %s", exc)
            flash(
                "This student record is already linked to the class, or a database conflict occurred. "
                "Please try again.",
                'error'
            )
        else:
            current_app.logger.error("Link Student Failure: %s", exc)
            flash("An unexpected error occurred while linking the student. Please try again.", 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))



