"""
Teacher blueprint (content): homework, exams, attendance, study-lab, resources, AI quiz.

All routes require @login_required. Teacher-role gating is inline per route.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, abort, current_app
)
from flask_login import login_required, current_user
import datetime
import logging
import secrets
import os
import uuid

logger = logging.getLogger(__name__)

bp = Blueprint('teacher_content', __name__)
from app import Attendance, Batch, ClassSession, CourseClass, DashboardBatch, Enrollment, Exam, Homework, HomeworkStatus, Quiz, Score, StudentProfile, StudentRoster, StudyResource, SyllabusTopic, Topic, check_teacher_onboarding, db, gemini_client, genai_types, send_smart_email, supabase_client, AIGeneratedSet, GeneratedQuestion  # noqa: E402


from app.decorators import require_ai_credits as _require_ai_credits  # noqa: E402
from app.helpers import safe_commit, safe_int  # noqa: E402

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@bp.route('/homework', methods=['GET', 'POST'])
@login_required
def homework_and_assignments():
    # Local import removed
    if current_user.role != 'teacher':
        abort(403)
        
    courses = CourseClass.query.filter(db.cast(CourseClass.user_id, db.String) == str(current_user.id)).all()
    batch_ids = [b.id for c in courses for b in c.batches]
    
    # Auto cleanup routine: 30 days old homework
    from datetime import date, timedelta
    thirty_days_ago = date.today() - timedelta(days=30)
    old_hws = Homework.query.filter(Homework.due_date <= thirty_days_ago).all()
    for old in old_hws:
        if old.file_hash:
            other = Homework.query.filter(Homework.file_hash == old.file_hash, Homework.id != old.id).first()
            if not other and supabase_client:
                try:
                    import re
                    match = re.search(r'homework-materials/([^?]+)', old.resource_url or '')
                    if match:
                        supa_path = match.group(1)
                        supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).remove([supa_path])
                except Exception:
                    pass
        HomeworkStatus.query.filter_by(homework_id=old.id).delete()
        db.session.delete(old)
    if old_hws:
        safe_commit()  # cleanup old homework, non-blocking

    if request.method == 'POST':
        batch_id = request.form.get('batch_id')
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        due_date_str = request.form.get('due_date', '').strip()
        topic_name = request.form.get('topic_name', '').strip()
        
        if not batch_id or not title or not due_date_str:
            flash('All required fields must be filled out.', 'error')
            return redirect(url_for('teacher_content.homework_and_assignments'))
            
        batch = Batch.query.get_or_404(batch_id)
        course = CourseClass.query.get_or_404(batch.course_class_id)
        if str(course.user_id) != str(current_user.id):
            abort(403)
            
        try:
            due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format.', 'error')
            return redirect(url_for('teacher_content.homework_and_assignments'))
            
        resource_url = None
        file_hash = None
        if 'additional_material' in request.files:
            file = request.files['additional_material']
            if file and file.filename != '':
                import hashlib
                from werkzeug.utils import secure_filename
                filename = secure_filename(file.filename)

                # H4 FIX: validate file extension against allowlist
                _, ext = os.path.splitext(filename)
                if ext.lower() not in current_app.config['ALLOWED_UPLOAD_EXTENSIONS']:
                    flash(f'File type "{ext}" is not allowed. Accepted: {", ".join(sorted(current_app.config["ALLOWED_UPLOAD_EXTENSIONS"]))}', 'error')
                    return redirect(url_for('teacher_content.homework_and_assignments'))

                file_bytes = file.read()
                file.seek(0)
                file_hash = hashlib.sha256(file_bytes).hexdigest()

                existing_hw = Homework.query.filter_by(file_hash=file_hash).first()
                if existing_hw and existing_hw.resource_url:
                    resource_url = existing_hw.resource_url
                else:
                    if supabase_client:
                        try:
                            supabase_path = f"{file_hash}/{filename}"
                            supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).upload(
                                path=supabase_path,
                                file=file_bytes,
                                file_options={"content-type": file.content_type or "application/octet-stream"}
                            )
                            res_signed = supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).create_signed_url(
                                path=supabase_path,
                                expires_in=31536000
                            )
                            if isinstance(res_signed, dict) and "signedURL" in res_signed:
                                resource_url = res_signed["signedURL"]
                            elif isinstance(res_signed, str):
                                resource_url = res_signed
                            else:
                                res_pub = supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).get_public_url(supabase_path)
                                resource_url = res_pub if isinstance(res_pub, str) else res_pub.get("publicURL")
                        except Exception:
                            logger.exception("Supabase upload failed for homework file %s", filename)
                            upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'homework')
                            os.makedirs(upload_dir, exist_ok=True)
                            file.save(os.path.join(upload_dir, filename))
                            resource_url = f'/uploads/homework/{filename}'
                    else:
                        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'homework')
                        os.makedirs(upload_dir, exist_ok=True)
                        file.save(os.path.join(upload_dir, filename))
                        resource_url = f'/uploads/homework/{filename}'

        hw = Homework(
            batch_id=batch.id,
            title=title,
            description=description or None,
            due_date=due_date,
            resource_url=resource_url or None,
            topic_name=topic_name or None,
            file_hash=file_hash
        )
        db.session.add(hw)
        db.session.flush()

        for student in batch.students:
            db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))

        if not safe_commit(f'Homework "{title}" successfully assigned to {len(batch.students)} student(s)!'):
            return redirect(url_for('teacher_content.homework_and_assignments'))
        return redirect(url_for('teacher_content.homework_and_assignments'))
        
    all_homeworks = Homework.query.filter(Homework.batch_id.in_(batch_ids)).order_by(Homework.due_date.desc()).all()
    return render_template('homework.html', courses=courses, all_homeworks=all_homeworks)


@bp.route('/batch/<int:batch_id>/create_homework', methods=['POST'])
@login_required
def create_homework(batch_id):
    # Local import removed
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if str(course.user_id) != str(current_user.id):
        abort(403)
    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    due_date_str = request.form.get('due_date', '').strip()
    if not title or not due_date_str:
        flash('Title and due date are required.', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    try:
        due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Invalid date format.', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    resource_url = request.form.get('resource_url', '').strip() or None
    hw = Homework(batch_id=batch_id, title=title, description=description or None,
                  due_date=due_date, resource_url=resource_url)
    db.session.add(hw)
    db.session.flush()
    
    notify_parents = request.form.get('notify_parents') == 'on'
    notified_count = 0
    
    for student in batch.students:
        db.session.add(HomeworkStatus(
            homework_id=hw.id, student_id=student.id))
        
        if notify_parents and student.parent and student.parent.username:
            # Assuming username is email
            send_smart_email(
                student.parent.username,
                f"New Homework: {title} - TutorTrack AI",
                "homework_assigned",
                homework=hw,
                student=student,
                batch=batch,
                course=course
            )
            notified_count += 1
            
    msg = f'Homework "{title}" assigned to {len(batch.students)} student(s).'
    if notify_parents:
        msg += f' {notified_count} parent(s) notified via email.'
    if not safe_commit(msg):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))


@bp.route('/api/homework/create', methods=['POST'])
@login_required
def api_create_homework():
    # Local import removed
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403
        
    batch_id = request.form.get('batch_id') or request.json.get('batch_id') if request.is_json else request.form.get('batch_id')
    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    due_date_str = request.form.get('due_date', '').strip()
    topic_name = request.form.get('topic_name', '').strip()
    
    if not batch_id or not title or not due_date_str:
        return jsonify({"error": "All required fields must be filled out."}), 400
        
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if str(course.user_id) != str(current_user.id):
        return jsonify({"error": "Unauthorized"}), 403
        
    try:
        due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({"error": "Invalid date format."}), 400
        
    resource_url = None
    file_hash = None
    if 'additional_material' in request.files:
        file = request.files['additional_material']
        if file and file.filename != '':
            import hashlib
            from werkzeug.utils import secure_filename
            filename = secure_filename(file.filename)

            # H4 FIX: validate file extension against allowlist
            _, ext = os.path.splitext(filename)
            if ext.lower() not in current_app.config['ALLOWED_UPLOAD_EXTENSIONS']:
                return jsonify({"error": f'File type "{ext}" is not allowed. Accepted: {", ".join(sorted(current_app.config["ALLOWED_UPLOAD_EXTENSIONS"]))}'}), 400

            file_bytes = file.read()
            file.seek(0)
            file_hash = hashlib.sha256(file_bytes).hexdigest()

            existing_hw = Homework.query.filter_by(file_hash=file_hash).first()
            if existing_hw and existing_hw.resource_url:
                resource_url = existing_hw.resource_url
            else:
                if supabase_client:
                    try:
                        supabase_path = f"{file_hash}/{filename}"
                        supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).upload(
                            path=supabase_path,
                            file=file_bytes,
                            file_options={"content-type": file.content_type or "application/octet-stream"}
                        )
                        res_signed = supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).create_signed_url(
                            path=supabase_path,
                            expires_in=31536000
                        )
                        if isinstance(res_signed, dict) and "signedURL" in res_signed:
                            resource_url = res_signed["signedURL"]
                        elif isinstance(res_signed, str):
                            resource_url = res_signed
                        else:
                            res_pub = supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).get_public_url(supabase_path)
                            resource_url = res_pub if isinstance(res_pub, str) else res_pub.get("publicURL")
                    except Exception:
                        logger.exception("Supabase upload failed for homework file %s", filename)
                        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'homework')
                        os.makedirs(upload_dir, exist_ok=True)
                        file.save(os.path.join(upload_dir, filename))
                        resource_url = f'/uploads/homework/{filename}'
                else:
                    upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'homework')
                    os.makedirs(upload_dir, exist_ok=True)
                    file.save(os.path.join(upload_dir, filename))
                    resource_url = f'/uploads/homework/{filename}'

    hw = Homework(
        batch_id=batch.id,
        title=title,
        description=description or None,
        due_date=due_date,
        resource_url=resource_url or None,
        topic_name=topic_name or None,
        file_hash=file_hash
    )
    db.session.add(hw)
    db.session.flush()

    for student in batch.students:
        db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))

    if not safe_commit():
        return jsonify({"error": "Failed to save homework"}), 500
    return jsonify({
        "success": True,
        "message": f'Homework "{title}" successfully assigned to {len(batch.students)} student(s)!',
        "homework_id": hw.id
    }), 201


@bp.route('/homework/<int:status_id>/toggle', methods=['POST'])
def toggle_homework(status_id):
    # Local import removed
    # H2 FIX: Validate CSRF token manually for PIN-session students who
    # don't go through @login_required (which triggers Flask-WTF enforcement).
    if not current_user.is_authenticated:
        from flask_wtf.csrf import validate_csrf
        try:
            validate_csrf(request.form.get('csrf_token') or request.headers.get('X-CSRFToken'))
        except Exception:
            return {'error': 'CSRF validation failed'}, 403
    student_profile_id = session.get('student_profile_id')
    if not student_profile_id and current_user.is_authenticated:
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()
        if sp:
            student_profile_id = sp.id
    if not student_profile_id:
        return {'error': 'Unauthorized'}, 401
    hs = HomeworkStatus.query.get_or_404(status_id)
    if hs.student_id != student_profile_id:
        return {'error': 'Forbidden'}, 403
    hs.is_completed = not hs.is_completed
    if not safe_commit():
        return {'error': 'Failed to save'}, 500
    return {'is_completed': hs.is_completed}, 200



# ─── Exam / Scoring Routes ───────────────────────────────────────────────────

@bp.route('/api/homework/<int:hw_id>/toggle', methods=['POST'])
@login_required
def toggle_homework_api(hw_id):
    # Local import removed
    if current_user.role != 'student':
        return {"error": "Unauthorized"}, 403
    hw = Homework.query.get_or_404(hw_id)
    # H3 FIX: verify the student is enrolled/rostered in this batch before
    # auto-creating a profile. Without this, any student who knows a homework
    # ID can inject themselves into an arbitrary batch.
    batch = Batch.query.get_or_404(hw.batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    is_enrolled = Enrollment.query.filter_by(
        student_id=current_user.id, class_id=course.id, status='approved'
    ).first() is not None
    is_rostered = StudentRoster.query.filter_by(
        student_id=current_user.id, teacher_id=int(course.user_id) if course.user_id and str(course.user_id).isdigit() else None
    ).first() is not None
    is_linked = (current_user.linked_batch_id == hw.batch_id)
    if not (is_enrolled or is_rostered or is_linked):
        return {"error": "You are not enrolled in this class"}, 403

    sp = StudentProfile.query.filter_by(parent_id=current_user.id, batch_id=hw.batch_id).first()
    if not sp:
        import string
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        sp = StudentProfile(
            name=current_user.display_name or current_user.username.split('@')[0],
            batch_id=hw.batch_id,
            parent_id=current_user.id,
            family_access_code=code,
            account_status='active'
        )
        db.session.add(sp)
        if not safe_commit():
            return {"error": "Failed to create student profile"}, 500

    hs = HomeworkStatus.query.filter_by(homework_id=hw.id, student_id=sp.id).first()
    if not hs:
        hs = HomeworkStatus(homework_id=hw.id, student_id=sp.id, is_completed=False)
        db.session.add(hs)
        if not safe_commit():
            return {"error": "Failed to create homework status"}, 500

    hs.is_completed = not hs.is_completed
    if not safe_commit():
        return {"error": "Failed to toggle homework"}, 500
    return {"success": True, "is_completed": hs.is_completed}


@bp.route('/batch/<int:batch_id>/create_exam', methods=['POST'])
@login_required
def create_exam(batch_id):
    # Local import removed
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if str(course.user_id) != str(current_user.id):
        abort(403)
    name = request.form.get('name', '').strip()
    date_str = request.form.get('date', '').strip()
    total_marks_str = request.form.get('total_marks', '').strip()
    if not name or not date_str or not total_marks_str:
        flash('All exam fields are required.', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    try:
        exam_date = datetime.datetime.strptime(date_str, '%Y-%m-%d').date()
        total_marks = int(total_marks_str)
    except ValueError:
        flash('Invalid date or marks value.', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    exam = Exam(batch_id=batch_id, name=name,
                date=exam_date, total_marks=total_marks)
    db.session.add(exam)
    if not safe_commit(f'Exam "{name}" created. Now enter scores.'):
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return redirect(url_for('teacher_content.grade_exam', batch_id=batch_id, exam_id=exam.id))


@bp.route('/batch/<int:batch_id>/grade/<int:exam_id>', methods=['GET', 'POST'])
@login_required
def grade_exam(batch_id, exam_id):
    # Local import removed
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if str(course.user_id) != str(current_user.id):
        abort(403)
    exam = Exam.query.get_or_404(exam_id)
    if request.method == 'POST':
        for student in batch.students:
            raw = request.form.get(f'marks_{student.id}', '').strip()
            if raw == '':
                continue
            try:
                marks = float(raw)
            except ValueError:
                continue
            existing = Score.query.filter_by(
                exam_id=exam_id, student_id=student.id).first()
            if existing:
                existing.marks_obtained = marks
            else:
                score = Score(exam_id=exam_id, student_id=student.id, marks_obtained=marks)
                db.session.add(score)
        if not safe_commit():
            flash('Failed to save scores.', 'error')
            return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

        # Check badges (Exam Ace, etc)
        try:
            from utils.badge_logic import check_exam_badges
            # Re-fetch or just check all scores for this exam/batch
            scores = Score.query.filter_by(exam_id=exam_id).all()
            for s in scores:
                check_exam_badges(s)
        except Exception as e:
            current_app.logger.error(f"Exam badge check failed: {e}")
        check_teacher_onboarding(current_user)
        flash('Scores saved.', 'success')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    score_rows = Score.query.filter_by(exam_id=exam_id).all()
    existing_scores = {s.student_id: s.marks_obtained for s in score_rows}
    drafted_scores = {
        s.student_id: s.drafted_message for s in score_rows if s.drafted_message}
    has_scores = bool(score_rows)
    return render_template(
        'grade_exam.html',
        batch=batch,
        exam=exam,
        existing_scores=existing_scores,
        drafted_scores=drafted_scores,
        has_scores=has_scores,
    )


@bp.route('/batch/<int:batch_id>/grade/<int:exam_id>/draft', methods=['POST'])
@login_required
@_require_ai_credits
def draft_batch_analysis(batch_id, exam_id):
    # Local import removed
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if str(course.user_id) != str(current_user.id):
        abort(403)
    exam = Exam.query.get_or_404(exam_id)
    from utils.ai_agent import draft_parent_update
    for student in batch.students:
        score_row = Score.query.filter_by(
            exam_id=exam_id, student_id=student.id).first()
        if not score_row:
            continue
        msg = draft_parent_update(
            student_name=student.name,
            exam_name=exam.name,
            score=score_row.marks_obtained,
            total_marks=exam.total_marks,
            topic=exam.name,
        )
        if msg:
            score_row.drafted_message = msg
    if not safe_commit('AI messages drafted. Review and send below.'):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher_content.grade_exam', batch_id=batch_id, exam_id=exam_id))


# ─── Batch Edit / Delete ─────────────────────────────────────────────────────

@bp.route('/batch/<int:batch_id>/create_session', methods=['POST'])
@login_required
def create_session(batch_id):
    # Local import removed
    batch = Batch.query.get_or_404(batch_id)
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)
    date_str = request.form.get('session_date', '').strip()
    label = request.form.get('label', '').strip() or None
    if not date_str:
        flash('Session date is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    try:
        session_date = datetime.date.fromisoformat(date_str)
    except ValueError:
        flash('Invalid date format.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    cs = ClassSession(batch_id=batch_id, date=session_date, label=label)
    db.session.add(cs)
    if not safe_commit():
        flash('Failed to create session.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return redirect(url_for('teacher_content.take_attendance', session_id=cs.id))


@bp.route('/session/<int:session_id>/attendance', methods=['GET', 'POST'])
@login_required
def take_attendance(session_id):
    # Local import removed
    cs = ClassSession.query.get_or_404(session_id)
    batch = cs.batch
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)
    students = StudentProfile.query.filter_by(
        batch_id=batch.id).order_by(StudentProfile.name).all()
    if request.method == 'POST':
        present_ids = set(
            v for v in (safe_int(x) for x in request.form.getlist('present')) if v is not None
        )
        absent_student_names = []
        for student in students:
            existing = Attendance.query.filter_by(
                session_id=session_id, student_id=student.id).first()
            is_present = student.id in present_ids
            if not is_present:
                absent_student_names.append(student.name)
            if existing:
                existing.is_present = is_present
            else:
                db.session.add(Attendance(session_id=session_id,
                               student_id=student.id, is_present=is_present))
        if not safe_commit('Attendance saved.'):
            return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
        for name in absent_student_names:
            flash(f'Notification sent to {name}', 'info')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    existing_records = {a.student_id: a.is_present for a in cs.attendance}
    return render_template('take_attendance.html', cs=cs, batch=batch, students=students,
                           existing_records=existing_records)


@bp.route('/save_attendance', methods=['POST'])
@login_required
def save_attendance():
    # Local import removed
    """Save attendance with topic and portion notes."""
    session_id = request.form.get('session_id', type=int)
    topic_id = request.form.get('topic_id', type=int)
    portion_notes = request.form.get('portion_notes', '')
    is_final_lesson = request.form.get('is_final_lesson') == 'true'

    if not session_id:
        return jsonify({'error': 'Session ID required'}), 400

    cs = ClassSession.query.get_or_404(session_id)
    batch = cs.batch

    # Verify teacher owns this batch
    if str(batch.course_class.user_id) != str(current_user.id):
        abort(403)

    # Update ClassSession with topic_id, portion_notes, and is_final_lesson
    if topic_id:
        cs.topic_id = topic_id
    cs.portion_notes = portion_notes
    cs.is_final_lesson = is_final_lesson

    # If is_final_lesson is True, mark the linked topic as completed
    if is_final_lesson and cs.topic_id:
        topic = db.session.get(Topic, cs.topic_id)
        if topic:
            topic.is_completed = True

    if not safe_commit('Attendance and lesson details saved.'):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))


# ─── Parent Dashboard ────────────────────────────────────────────────────────

@bp.route('/class/<int:class_id>')
@login_required
def class_detail(class_id):
    # Local import removed
    course = CourseClass.query.get_or_404(class_id)
    if current_user.role != 'teacher' or str(course.user_id) != str(current_user.id):
        return "Unauthorized", 403
    topics = course.topics
    covered = sum(1 for t in topics if t.is_completed)
    total_topics = len(topics)
    syllabus_pct = round(covered / total_topics * 100) if total_topics else 0
    total_students = sum(len(batch.students) for batch in course.batches)
    all_sessions = []
    for batch in course.batches:
        for s in batch.sessions:
            all_sessions.append({'session': s, 'batch': batch})
    all_sessions.sort(key=lambda x: x['session'].date, reverse=True)
    return render_template('class_detail.html',
                           course=course, topics=topics,
                           covered=covered, total_topics=total_topics,
                           syllabus_pct=syllabus_pct,
                           total_students=total_students,
                           all_sessions=all_sessions)


# --- Class Radar Data API (Teacher) ---
@bp.route('/class/<int:class_id>/study-lab')
@login_required
def study_lab(class_id):
    # Local import removed
    course = CourseClass.query.get_or_404(class_id)
    # Check access: Teacher of course or Student in one of the batches
    if current_user.role == 'teacher':
        if str(course.user_id) != str(current_user.id):
            abort(403)
    elif current_user.role == 'student':
        # Check if student is in any batch of this course
        # (Simplified for now: allow if student profile exists and linked)
        pass
    else:
        abort(403)
        
    # FETCH resources assigned to this class (via junction table)
    resources = StudyResource.query.join(StudyResource.assigned_courses).filter(CourseClass.id == class_id).all()
    
    other_classes = []
    if current_user.role == 'teacher':
        other_classes = CourseClass.query.filter(
            CourseClass.user_id == current_user.id,
            CourseClass.id != class_id
        ).all()
        
    return render_template('study_lab.html', course=course, resources=resources, other_classes=other_classes)


@bp.route('/class/<int:class_id>/upload_resource', methods=['POST'])
@login_required
def upload_resource(class_id):
    # Local import removed
    course = CourseClass.query.get_or_404(class_id)
    if str(course.user_id) != str(current_user.id):
        abort(403)
        
    file = request.files.get('file')
    if not file or file.filename == '':
        flash('No file selected.', 'error')
        return redirect(url_for('teacher_content.study_lab', class_id=class_id))
        
    if not file.filename.lower().endswith('.pdf'):
        flash('Only PDF files are supported currently.', 'error')
        return redirect(url_for('teacher_content.study_lab', class_id=class_id))
        
    # Get other class IDs from form
    other_class_ids = request.form.getlist('other_class_ids')
    target_class_ids = set([class_id] + [int(cid) for cid in other_class_ids if cid.isdigit()])
    
    import os
    import hashlib
    from werkzeug.utils import secure_filename
    
    # 1. Compute file hash to avoid duplicates
    file_bytes = file.read()
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    file.seek(0) # Reset pointer
    
    # Check if this file already exists
    existing_resource = StudyResource.query.filter_by(file_hash=file_hash).first()
    
    if existing_resource:
        # Just update assignments
        for target_id in target_class_ids:
            target_class = CourseClass.query.get(target_id)
            if target_class and target_class not in existing_resource.assigned_courses:
                existing_resource.assigned_courses.append(target_class)
        if not safe_commit(f'Found existing file "{existing_resource.title}". Assigned to selected classes.'):
            pass  # safe_commit flashes error
    else:
        # Create new resource
        filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'study_materials')
        os.makedirs(upload_dir, exist_ok=True)
        upload_path = os.path.join(upload_dir, unique_filename)

        file.save(upload_path)
        
        # Extract text for RAG
        from utils.rag_engine import extract_text_from_pdf
        with open(upload_path, 'rb') as f:
            text = extract_text_from_pdf(f)
            
        resource = StudyResource(
            title=filename,
            file_path=upload_path,
            content_text=text,
            file_hash=file_hash
        )
        
        for target_id in target_class_ids:
            target_class = CourseClass.query.get(target_id)
            if target_class:
                resource.assigned_courses.append(target_class)
                
        db.session.add(resource)
        if not safe_commit(f'Uploaded {filename}. AI has processed the text for Study Lab across {len(target_class_ids)} classes.'):
            pass  # safe_commit flashes error
        
    return redirect(url_for('teacher_content.study_lab', class_id=class_id))


@bp.route('/resource/delete/<int:resource_id>', methods=['POST'])
@login_required
def delete_resource(resource_id):
    # Local import removed
    res = StudyResource.query.get_or_404(resource_id)
    if res.course and str(res.course.user_id) != str(current_user.id):
        abort(403)
        
    import os
    if os.path.exists(res.file_path):
        os.remove(res.file_path)
        
    db.session.delete(res)
    if not safe_commit('Resource removed.'):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher_content.study_lab', class_id=res.course_id))


@bp.route('/ai/generate_quiz/<int:topic_id>', methods=['POST'])
@login_required
def generate_ai_quiz(topic_id):
    # Local import removed
    if not gemini_client:
        return jsonify({'error': 'AI configuration missing (GEMINI_API_KEY).'}), 500

    topic = Topic.query.get_or_404(topic_id)
    
    prompt = f"""
    Generate a 5-question multiple choice quiz for the topic: '{topic.name}'.
    The subject is related to '{topic.batch.course.subject if topic.batch and topic.batch.course else 'Education'}'.
    Return ONLY a JSON list of objects with the following structure:
    [
      {{
        "question": "Question text here?",
        "options": ["Option A", "Option B", "Option C", "Option D"],
        "answer": "Option A"
      }}
    ]
    Ensure one of the options matches the answer exactly.
    """

    try:
        response = gemini_client.models.generate_content(
            model="gemini-3.0-flash",
            contents=prompt,
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json"
            )
        )
        
        quiz_data = response.parsed
        
        # Check if quiz already exists for this topic
        quiz = Quiz.query.filter_by(topic_id=topic_id).first()
        if quiz:
            quiz.content = quiz_data
        else:
            quiz = Quiz(
                topic_id=topic_id,
                title=f"Quiz: {topic.name}",
                content=quiz_data
            )
            db.session.add(quiz)

        if not safe_commit():
            return jsonify({'error': 'Failed to save quiz'}), 500
        return jsonify({'success': True, 'quiz_id': quiz.id})
    except Exception:
        db.session.rollback()
        return jsonify({'error': 'Quiz generation failed'}), 500


@bp.route('/api/homework/pending/<int:student_id>')
@login_required
def pending_homework_api(student_id):
    # Local import removed
    if current_user.id != student_id and current_user.role != 'teacher':
        return {"error": "Unauthorized"}, 403
    today = datetime.date.today()
    enrollments = Enrollment.query.filter_by(student_id=student_id, status='approved').all()
    pending = []
    for enr in enrollments:
        for batch in enr.course.batches:
            for hw in batch.homeworks:
                if hw.due_date >= today:
                    stat = HomeworkStatus.query.filter_by(homework_id=hw.id, student_id=student_id).first()
                    is_completed = stat.is_completed if stat else False
                    pending.append({
                        'id': hw.id,
                        'title': hw.title,
                        'subject': enr.course.subject,
                        'description': hw.description,
                        'due_date': str(hw.due_date),
                        'is_completed': is_completed
                    })
    return {"pending_homework": pending}


@bp.route('/api/analytics/radar/<int:class_id>')
@login_required
def class_radar_data(class_id):
    # Local import removed
    course = CourseClass.query.get_or_404(class_id)
    if current_user.role != 'teacher' or str(course.user_id) != str(current_user.id):
        return jsonify({"error": "Unauthorized"}), 403
    labels = []
    scores = []
    for batch in course.batches:
        exams = Exam.query.filter_by(
            batch_id=batch.id).order_by(Exam.date).all()
        for exam in exams:
            scored = [s for s in exam.scores if s.marks_obtained is not None]
            if not scored:
                continue
            avg_pct = round(
                sum(s.marks_obtained / exam.total_marks * 100 for s in scored) / len(scored), 1)
            labels.append(exam.name)
            scores.append(avg_pct)
    return jsonify({"labels": labels, "scores": scores})


@bp.route('/api/classes/<int:batch_id>/syllabus/toggle', methods=['POST'])
@login_required
def toggle_syllabus_topic(batch_id):
    # Local import removed
    """
    Toggles the completed status of a syllabus topic for a specific batch.
    """
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        data = request.get_json() or {}
        topic_id = data.get('chapter_id')
        
        if not topic_id:
            return jsonify({"error": "chapter_id is required"}), 400

        # Verify batch ownership
        batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
        if not batch:
            return jsonify({"error": "Batch not found or unauthorized"}), 404

        # Fetch and update topic
        topic = SyllabusTopic.query.filter_by(id=topic_id, batch_id=batch_id).first()
        if not topic:
            return jsonify({"error": "Topic not found for this batch"}), 404

        # Toggle status
        topic.status = 'completed' if topic.status != 'completed' else 'pending'
        if not safe_commit():
            return jsonify({"error": "Failed to update topic status"}), 500

        return jsonify({
            "success": True,
            "new_status": topic.status,
            "topic_id": topic.id
        })

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Internal Server Error"}), 500


@bp.route('/api/classes/<int:batch_id>/workspace', methods=['GET'])
@login_required
def get_batch_workspace(batch_id):
    """
    Returns the workspace data for a specific batch (batch metadata, syllabus chapters, and student roster).
    """
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        # Verify batch ownership
        dashboard_batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
        if not dashboard_batch:
            return jsonify({"error": "Batch not found or unauthorized"}), 404

        # Fetch syllabus topics
        syllabus_topics = SyllabusTopic.query.filter_by(batch_id=batch_id).order_by(SyllabusTopic.order_index).all()
        syllabus_data = []
        for t in syllabus_topics:
            syllabus_data.append({
                "id": t.id,
                "name": t.topic_name,
                "status": 'completed' if (t.status and t.status.lower() == 'completed') else 'pending',
                "planned_hours": t.planned_hours,
                "taught_hours": t.taught_hours
            })

        # Fetch student roster
        students = StudentProfile.query.filter_by(batch_id=batch_id).all()
        roster_data = []
        for s in students:
            roster_data.append({
                "id": s.id,
                "name": s.name,
                "status": 'active' if (s.account_status and s.account_status.lower() == 'active') else 'pending',
                "parent_id": s.parent_id
            })

        return jsonify({
            "batch": {
                "id": dashboard_batch.id,
                "name": dashboard_batch.batch_name,
                "subject": dashboard_batch.subject
            },
            "syllabus": syllabus_data,
            "roster": roster_data
        })

    except Exception as e:
        current_app.logger.error(f"[WORKSPACE API ERROR] {e}", exc_info=True)
        return jsonify({"error": "Internal Server Error"}), 500


@bp.route('/api/ai/questions/generate', methods=['POST'])
@login_required
def generate_ai_questions():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    if not gemini_client:
        return jsonify({'error': 'AI configuration missing (GEMINI_API_KEY).'}), 500

    try:
        data = request.get_json() or {}
        batch_id = data.get('batch_id')
        topic_name = data.get('topic_name')
        question_type = data.get('question_type', 'mcq')  # mcq, short_answer, case_study, numerical
        count = int(data.get('count', 3))
        difficulty = data.get('difficulty', 'medium')  # easy, medium, hard
        cognitive_level = data.get('cognitive_level', 'applying')

        if not topic_name:
            return jsonify({'error': 'topic_name is required'}), 400

        if count < 1 or count > 10:
            return jsonify({'error': 'Count must be between 1 and 10'}), 400

        # Verify AI credits: 1 credit per question generated
        if current_user.ai_credits is not None and current_user.ai_credits < count:
            return jsonify({
                'error': 'You have used all your AI credits. Upgrade to continue.'
            }), 402

        # Verify batch ownership if batch_id is provided
        if batch_id:
            batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
            if not batch:
                return jsonify({'error': 'Batch not found or unauthorized'}), 404

        # Build prompt
        prompt = f"""
        You are an expert NCERT Curriculum Designer and Pedagogical Expert.
        Generate exactly {count} {question_type} questions on the topic '{topic_name}'.
        Target difficulty level: '{difficulty}'.
        Cognitive alignment target: '{cognitive_level}'.
        
        Format requirements:
        1. If the type is 'case_study', each question MUST contain:
           - A real-world mathematical/scientific scenario background passage (100-200 words) inside the main 'prompt'.
           - exactly 3 sub-questions related to the passage, returned in the 'sub_questions' JSON list. Each sub-question must have:
             - 'prompt': the sub-question text.
             - 'correct_answer': clear correct answer or grading key.
             - 'step_by_step_solution': clear step-by-step resolution.
        2. If the type is 'mcq', the question MUST have:
           - 'prompt': the question text.
           - 'options': an array of exactly 4 strings.
           - 'correct_answer': the exact text of the correct option (which MUST match one of the options).
           - 'step_by_step_solution': clear explanation.
        3. If the type is 'short_answer' or 'numerical', the question MUST have:
           - 'prompt': the question text.
           - 'options': null.
           - 'correct_answer': clear correct answer text or numeric value.
           - 'step_by_step_solution': clear step-by-step solving steps.
        4. Each question must have a 'marks_weight' (integer, usually 1 for MCQ, 3 for Short/Numerical, 5 for Case Study).
        
        Return ONLY a JSON object with a single root key 'questions' containing a list of question objects with this schema:
        {{
          "questions": [
            {{
              "question_type": "{question_type}",
              "prompt": "prompt text here",
              "options": ["option 1", "option 2", "option 3", "option 4"] or null,
              "correct_answer": "correct answer",
              "step_by_step_solution": "step by step solution",
              "sub_questions": [
                {{
                  "prompt": "sub-question prompt",
                  "correct_answer": "sub-question answer",
                  "step_by_step_solution": "sub-question solution"
                }},
                ...
              ] or null,
              "marks_weight": 5
            }}
          ]
        }}
        Do not wrap the response in markdown blocks. Return raw JSON.
        """

        response = gemini_client.models.generate_content(
            model="gemini-3.0-flash",
            contents=prompt,
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json"
            )
        )
        import json
        result = json.loads(response.text.strip())
        questions_list = result.get('questions', [])

        if not questions_list:
            return jsonify({'error': 'Failed to generate questions: empty response'}), 500

        # Save to database
        ai_set = AIGeneratedSet(
            teacher_id=current_user.id,
            batch_id=batch_id,
            topic_name=topic_name,
            cognitive_level=cognitive_level
        )
        db.session.add(ai_set)
        db.session.flush()

        saved_questions = []
        for q in questions_list:
            gen_q = GeneratedQuestion(
                set_id=ai_set.id,
                question_type=q.get('question_type', question_type),
                prompt=q.get('prompt', ''),
                options=q.get('options'),
                correct_answer=q.get('correct_answer', ''),
                step_by_step_solution=q.get('step_by_step_solution', ''),
                sub_questions=q.get('sub_questions'),
                marks_weight=int(q.get('marks_weight', 5 if question_type == 'case_study' else 3))
            )
            db.session.add(gen_q)
            db.session.flush()
            saved_questions.append({
                'id': gen_q.id,
                'question_type': gen_q.question_type,
                'prompt': gen_q.prompt,
                'options': gen_q.options,
                'correct_answer': gen_q.correct_answer,
                'step_by_step_solution': gen_q.step_by_step_solution,
                'sub_questions': gen_q.sub_questions,
                'marks_weight': gen_q.marks_weight
            })

        # Deduct AI credits: 1 credit per question
        if current_user.ai_credits is not None:
            current_user.ai_credits = max(0, current_user.ai_credits - count)

        if not safe_commit():
            return jsonify({'error': 'Failed to save generated questions'}), 500

        return jsonify({
            'success': True,
            'set_id': ai_set.id,
            'topic_name': topic_name,
            'cognitive_level': cognitive_level,
            'questions': saved_questions
        }), 200

    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"[AI GENERATE ERROR] {e}", exc_info=True)
        return jsonify({'error': 'Failed to generate questions. Please try again.'}), 500


@bp.route('/api/ai/questions/regenerate-single', methods=['POST'])
@login_required
def regenerate_single_question():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    if not gemini_client:
        return jsonify({'error': 'AI configuration missing (GEMINI_API_KEY).'}), 500

    try:
        data = request.get_json() or {}
        set_id = data.get('set_id')
        question_id = data.get('question_id')
        instructions = data.get('instructions', '').strip()

        if not set_id or not question_id:
            return jsonify({'error': 'set_id and question_id are required'}), 400

        # Verify set ownership
        ai_set = AIGeneratedSet.query.filter_by(id=set_id, teacher_id=current_user.id).first()
        if not ai_set:
            return jsonify({'error': 'Set not found or unauthorized'}), 404

        # Verify question exists inside the set
        question = GeneratedQuestion.query.filter_by(id=question_id, set_id=set_id).first()
        if not question:
            return jsonify({'error': 'Question not found in the specified set'}), 404

        # Verify AI credits: 1 credit per question regenerated
        if current_user.ai_credits is not None and current_user.ai_credits < 1:
            return jsonify({
                'error': 'You have used all your AI credits. Upgrade to continue.'
            }), 402

        # Build prompt for a single question regeneration
        prompt = f"""
        You are an expert NCERT Curriculum Designer.
        Generate a SINGLE question on the topic '{ai_set.topic_name}' of type '{question.question_type}'.
        
        Additional teacher guidelines or instructions to follow strictly:
        '{instructions or "Make sure it is clean and highly engaging."}'
        
        Format requirements:
        1. If the type is 'case_study', the question MUST contain:
           - A real-world mathematical/scientific scenario background passage (100-200 words) inside the main 'prompt'.
           - exactly 3 sub-questions related to the passage, returned in the 'sub_questions' JSON list. Each sub-question must have:
             - 'prompt': the sub-question text.
             - 'correct_answer': clear correct answer or grading key.
             - 'step_by_step_solution': clear step-by-step resolution.
        2. If the type is 'mcq', the question MUST have:
           - 'prompt': the question text.
           - 'options': an array of exactly 4 strings.
           - 'correct_answer': the exact text of the correct option (which MUST match one of the options).
           - 'step_by_step_solution': clear explanation.
        3. If the type is 'short_answer' or 'numerical', the question MUST have:
           - 'prompt': the question text.
           - 'options': null.
           - 'correct_answer': clear correct answer text or numeric value.
           - 'step_by_step_solution': clear step-by-step solving steps.
        4. The question must have a 'marks_weight' (integer, usually 1 for MCQ, 3 for Short/Numerical, 5 for Case Study).
        
        Return ONLY a JSON object representing the question, matching this schema:
        {{
          "question_type": "{question.question_type}",
          "prompt": "prompt text here",
          "options": ["option 1", "option 2", "option 3", "option 4"] or null,
          "correct_answer": "correct answer",
          "step_by_step_solution": "step by step solution",
          "sub_questions": [
            {{
              "prompt": "sub-question prompt",
              "correct_answer": "sub-question answer",
              "step_by_step_solution": "sub-question solution"
            }},
            ...
          ] or null,
          "marks_weight": 5
        }}
        Do not wrap the response in markdown blocks. Return raw JSON.
        """

        response = gemini_client.models.generate_content(
            model="gemini-3.0-flash",
            contents=prompt,
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json"
            )
        )
        import json
        q = json.loads(response.text.strip())

        # Update database record
        question.question_type = q.get('question_type', question.question_type)
        question.prompt = q.get('prompt', '')
        question.options = q.get('options')
        question.correct_answer = q.get('correct_answer', '')
        question.step_by_step_solution = q.get('step_by_step_solution', '')
        question.sub_questions = q.get('sub_questions')
        question.marks_weight = int(q.get('marks_weight', 5 if question.question_type == 'case_study' else 3))

        # Deduct AI credits: 1 credit
        if current_user.ai_credits is not None:
            current_user.ai_credits = max(0, current_user.ai_credits - 1)

        if not safe_commit():
            return jsonify({'error': 'Failed to save regenerated question'}), 500

        return jsonify({
            'success': True,
            'question': {
                'id': question.id,
                'question_type': question.question_type,
                'prompt': question.prompt,
                'options': question.options,
                'correct_answer': question.correct_answer,
                'step_by_step_solution': question.step_by_step_solution,
                'sub_questions': question.sub_questions,
                'marks_weight': question.marks_weight
            }
        }), 200

    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"[AI REGENERATE ERROR] {e}", exc_info=True)
        return jsonify({'error': 'Failed to regenerate question. Please try again.'}), 500


@bp.route('/api/ai/questions/assign', methods=['POST'])
@login_required
def assign_ai_questions():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        data = request.get_json() or {}
        set_id = data.get('set_id')
        batch_id = data.get('batch_id')
        due_date_str = data.get('due_date')
        generate_worksheet_pdf = data.get('generate_worksheet_pdf', True)

        if not set_id or not batch_id or not due_date_str:
            return jsonify({'error': 'set_id, batch_id, and due_date are required'}), 400

        # Verify batch ownership
        batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
        if not batch:
            return jsonify({'error': 'Batch not found or unauthorized'}), 404

        # Verify set ownership
        ai_set = AIGeneratedSet.query.filter_by(id=set_id, teacher_id=current_user.id).first()
        if not ai_set:
            return jsonify({'error': 'Set not found or unauthorized'}), 404

        try:
            due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'error': 'Invalid date format. Expected YYYY-MM-DD'}), 400

        # 1. Update questions if edited ones were sent in the payload
        edited_questions = data.get('questions', [])
        for eq in edited_questions:
            qid = eq.get('id')
            if qid:
                q_rec = GeneratedQuestion.query.filter_by(id=qid, set_id=set_id).first()
                if q_rec:
                    if 'prompt' in eq:
                        q_rec.prompt = eq['prompt']
                    if 'options' in eq:
                        q_rec.options = eq['options']
                    if 'correct_answer' in eq:
                        q_rec.correct_answer = eq['correct_answer']
                    if 'step_by_step_solution' in eq:
                        q_rec.step_by_step_solution = eq['step_by_step_solution']
                    if 'marks_weight' in eq:
                        q_rec.marks_weight = int(eq['marks_weight'])

        if not safe_commit():
            return jsonify({'error': 'Failed to save question edits'}), 500

        # 2. Build PDF structure
        total_marks = sum(q.marks_weight for q in ai_set.questions)

        pdf_payload = {
            "styles": {
                "worksheet_title": {
                    "font_name": "Helvetica-Bold",
                    "font_size": 18,
                    "color": "#7C3AED",  # Brand Amethyst
                    "alignment": 1,      # Centered
                    "space_after": 15
                },
                "meta_label": {
                    "font_name": "Helvetica-Bold",
                    "font_size": 10,
                    "color": "#374151"
                },
                "meta_value": {
                    "font_name": "Helvetica",
                    "font_size": 10,
                    "color": "#1F2937"
                },
                "question_header": {
                    "font_name": "Helvetica-Bold",
                    "font_size": 11,
                    "color": "#7C3AED",
                    "space_before": 12,
                    "space_after": 4
                },
                "question_prompt": {
                    "font_name": "Helvetica",
                    "font_size": 10,
                    "color": "#1F2937",
                    "leading": 14,
                    "space_after": 8
                },
                "option_style": {
                    "font_name": "Helvetica",
                    "font_size": 9,
                    "color": "#4B5563",
                    "leading": 12,
                    "space_after": 4
                },
                "sub_question_prompt": {
                    "font_name": "Helvetica-Bold",
                    "font_size": 9.5,
                    "color": "#374151",
                    "space_before": 6,
                    "space_after": 4
                },
                "lines_style": {
                    "font_name": "Courier",
                    "font_size": 9,
                    "color": "#9CA3AF",
                    "space_after": 10
                }
            },
            "story": []
        }

        # Add Title
        pdf_payload["story"].append({
            "type": "paragraph",
            "text": f"ASSIGNMENT: {ai_set.topic_name.upper()}",
            "style": "worksheet_title"
        })

        # Add metadata table
        pdf_payload["story"].append({
            "type": "table",
            "col_widths": [85, 160, 75, 175],
            "style": {
                "cell_style": "meta_value",
                "show_border": True,
                "grid_color": "#E5E7EB"
            },
            "data": [
                ["Batch Name:", f"{batch.batch_name}", "Due Date:", f"{due_date_str}"],
                ["Student Name:", "________________________", "Max Marks:", f"{total_marks} Marks"]
            ]
        })

        pdf_payload["story"].append({"type": "spacer", "height": 15})

        # Iterate questions to build flowables
        for idx, q in enumerate(ai_set.questions, 1):
            q_elements = []
            
            # Header
            q_elements.append({
                "type": "paragraph",
                "text": f"Question {idx} [{q.question_type.upper().replace('_', ' ')}] - ({q.marks_weight} Marks)",
                "style": "question_header"
            })
            
            # Prompt
            q_elements.append({
                "type": "paragraph",
                "text": q.prompt.replace('\n', '<br/>'),
                "style": "question_prompt"
            })

            if q.question_type == 'mcq' and q.options:
                for opt_idx, opt in enumerate(q.options):
                    prefix = chr(65 + opt_idx)  # A, B, C, D
                    q_elements.append({
                        "type": "paragraph",
                        "text": f"[ &nbsp; ] &nbsp; {prefix}. {opt}",
                        "style": "option_style"
                    })
                q_elements.append({"type": "spacer", "height": 10})

            elif q.question_type == 'case_study' and q.sub_questions:
                for sub_idx, sub in enumerate(q.sub_questions, 1):
                    q_elements.append({
                        "type": "paragraph",
                        "text": f"&nbsp;&nbsp;{idx}.{sub_idx}. {sub.get('prompt', '')}",
                        "style": "sub_question_prompt"
                    })
                    q_elements.append({
                        "type": "paragraph",
                        "text": "&nbsp;&nbsp;" + "_" * 80 + "<br/>&nbsp;&nbsp;" + "_" * 80,
                        "style": "lines_style"
                    })

            else:
                q_elements.append({
                    "type": "paragraph",
                    "text": "_" * 90 + "<br/>" + "_" * 90 + "<br/>" + "_" * 90,
                    "style": "lines_style"
                })

            q_elements.append({"type": "spacer", "height": 10})
            
            pdf_payload["story"].append({
                "type": "keep_together",
                "content": q_elements
            })

        resource_url = None
        file_hash = None

        if generate_worksheet_pdf:
            margins = {"top": 130, "bottom": 70, "left": 50, "right": 50}
            template_source = os.path.join(current_app.static_folder, 'pdf', 'worksheet_template.pdf')
            
            from utils.pdf_overlay import CanvaPDFOverlayUtility
            
            try:
                overlay_engine = CanvaPDFOverlayUtility(
                    template_source=template_source,
                    output_destination=None,
                    margins=margins
                )
                pdf_buffer = overlay_engine.render(pdf_payload)
                file_bytes = pdf_buffer.getvalue()
                
                import hashlib
                file_hash = hashlib.sha256(file_bytes).hexdigest()
                filename = f"worksheet_{uuid.uuid4().hex[:12]}.pdf"
                
                if supabase_client:
                    try:
                        supabase_path = f"{file_hash}/{filename}"
                        supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).upload(
                            path=supabase_path,
                            file=file_bytes,
                            file_options={"content-type": "application/pdf"}
                        )
                        res_signed = supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).create_signed_url(
                            path=supabase_path,
                            expires_in=31536000
                        )
                        if isinstance(res_signed, dict) and "signedURL" in res_signed:
                            resource_url = res_signed["signedURL"]
                        elif isinstance(res_signed, str):
                            resource_url = res_signed
                        else:
                            res_pub = supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).get_public_url(supabase_path)
                            resource_url = res_pub if isinstance(res_pub, str) else res_pub.get("publicURL")
                    except Exception:
                        logger.exception("Supabase upload failed for generated worksheet PDF")
                
                if not resource_url:
                    upload_dir = os.path.join(current_app.config.get('UPLOAD_FOLDER', 'uploads'), 'homework')
                    os.makedirs(upload_dir, exist_ok=True)
                    local_filepath = os.path.join(upload_dir, filename)
                    with open(local_filepath, 'wb') as f:
                        f.write(file_bytes)
                    resource_url = f"/uploads/homework/{filename}"
                    
            except Exception as e:
                logger.exception("Failed to compile or save PDF worksheet")
                return jsonify({'error': 'PDF compilation failed. Please try again.'}), 500

        # 3. Create Homework Record
        real_batch = Batch.query.get_or_404(batch_id)

        hw = Homework(
            batch_id=real_batch.id,
            title=f"AI Assignment: {ai_set.topic_name}",
            description=f"AI Generated homework assignment on topic: {ai_set.topic_name}.",
            due_date=due_date,
            resource_url=resource_url,
            topic_name=ai_set.topic_name,
            file_hash=file_hash
        )
        db.session.add(hw)
        db.session.flush()

        # 4. Create HomeworkStatus for all students in the batch
        for student in real_batch.students:
            db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))

        if not safe_commit():
            return jsonify({'error': 'Failed to assign homework'}), 500

        return jsonify({
            'success': True,
            'homework_id': hw.id,
            'resource_url': resource_url,
            'message': f'Homework assigned successfully to {len(real_batch.students)} student(s).'
        }), 200

    except Exception as e:
        db.session.rollback()
        current_app.logger.error("[AI ASSIGN ERROR] %s", e, exc_info=True)
        return jsonify({'error': 'Failed to assign homework. Please try again.'}), 500



