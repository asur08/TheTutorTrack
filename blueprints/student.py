"""
Student blueprint: dashboard, portal, homework submission, fee payment.

All routes require @login_required or student-profile session.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, abort, current_app, make_response
)
from flask_login import login_required, current_user

from werkzeug.security import generate_password_hash

from app import ClassSession, FeeLedger, Homework, HomeworkStatus, StudentProfile, db, generate_qr_url, generate_upi_link
from app.helpers import safe_commit
from app.extensions import limiter
bp = Blueprint('student', __name__)

@bp.before_request
def enforce_student_role():
    if not request.endpoint:
        return
    # Exempt public, parental, payment, and registration endpoints from student-only checks
    exempt_endpoints = [
        'student.public_student_portal',
        'student.api_portal_parent',
        'student.claim_student',
        'student.pay_fee'
    ]
    if request.endpoint in exempt_endpoints:
        return
        
    if current_user.is_authenticated and current_user.role != 'student':
        abort(403)

@bp.route('/claim-student', methods=['GET', 'POST'])
@limiter.limit("5 per minute; 20 per hour")
def claim_student():
# Local import removed
    if request.method == 'POST':
        fac = request.form.get('family_access_code')
        pin = request.form.get('student_pin')
        c_pin = request.form.get('confirm_pin')
        
        if pin != c_pin:
            flash('PINs do not match.', 'error')
            return render_template('claim_student.html')
            
        profile = StudentProfile.query.filter_by(family_access_code=fac).first()
        current_app.logger.debug("Claim attempt for family code: %s", (fac[:3] + '***') if fac else 'none')
        if not profile:
            current_app.logger.debug("Profile not found for claim attempt")
            flash('Invalid Family Access Code.', 'error')
            return render_template('claim_student.html')
            
        from werkzeug.security import check_password_hash
        if profile.student_pin:
            is_match = check_password_hash(profile.student_pin, pin)
            current_app.logger.debug("Profile PIN check evaluated for profile ID %s", profile.id)
            if not is_match:
                flash('Incorrect Student PIN.', 'error')
                return render_template('claim_student.html')
        else:
            profile.student_pin = generate_password_hash(pin)
            
        profile.account_status = 'active'
        if current_user.is_authenticated and current_user.role == 'parent':
            profile.parent_id = current_user.id
            if not safe_commit('Child linked successfully!'):
                return redirect(url_for('student.claim_student'))
            return redirect(url_for('parent.parent_dashboard'))
            
        if not safe_commit('Account activated! You can now log in using your Family Code and PIN.'):
            return redirect(url_for('student.claim_student'))
        return redirect(url_for('auth.login'))
        
    return render_template('claim_student.html')

@bp.route('/student-dashboard')
@login_required
def student_dashboard():
# Local import removed
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    
    if current_user.is_student_linked:
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()
        if sp:
            session['student_profile_id'] = sp.id
            session['student_profile_name'] = sp.name
        return redirect(url_for('student.student_home'))
        
    return render_template('student_dashboard.html')

@bp.route('/student-home')
@login_required
def student_home():
# Local import removed
    sp_id = session.get('student_profile_id')
    if not sp_id:
        flash('Please log in as a student.', 'error')
        return redirect(url_for('auth.login'))
    sp = StudentProfile.query.get_or_404(sp_id)
    homework_statuses = (HomeworkStatus.query
                         .join(Homework)
                         .filter(HomeworkStatus.student_id == sp_id)
                         .order_by(Homework.due_date)
                         .all())
    return render_template('student_home.html', student=sp, homework_statuses=homework_statuses)

@bp.route('/student/fees')
@login_required
def student_fees():
# Local import removed
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    
    sp_id = session.get('student_profile_id')
    if not sp_id and current_user.is_authenticated and current_user.role == 'student':
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()
        if sp:
            sp_id = sp.id
            session['student_profile_id'] = sp.id
            session['student_profile_name'] = sp.name
            
    if sp_id:
        sp = db.session.get(StudentProfile, sp_id)
        target_student_id = sp.parent_id if (sp and sp.parent_id) else current_user.id
    else:
        target_student_id = current_user.id

    fees = FeeLedger.query.filter_by(
        student_id=target_student_id
    ).order_by(FeeLedger.month_year.desc()).all()
    return render_template('student_fees.html', fees=fees)

@bp.route('/student/claim_paid/<int:ledger_id>', methods=['POST'])
@login_required
def claim_paid(ledger_id):
# Local import removed
    if current_user.role != 'student':
        return "Unauthorized", 403
    record = FeeLedger.query.get_or_404(ledger_id)
    
    sp_id = session.get('student_profile_id')
    if not sp_id and current_user.is_authenticated and current_user.role == 'student':
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()
        if sp:
            sp_id = sp.id
            session['student_profile_id'] = sp.id
            session['student_profile_name'] = sp.name
            
    if sp_id:
        sp = db.session.get(StudentProfile, sp_id)
        target_student_id = sp.parent_id if (sp and sp.parent_id) else current_user.id
    else:
        target_student_id = current_user.id

    if record.student_id != target_student_id:
        return "Unauthorized", 403

    
    # VULN-04 FIX: enforce state machine. A student can only claim payment 
    # if the status is 'unpaid'. This prevents double-claiming or 
    # overwriting a 'confirmed' status.
    if record.status != 'unpaid':
        flash('Only unpaid fees can be claimed as paid.', 'error')
        return redirect(url_for('student.student_fees'))

    record.status = 'claimed_paid'
    if not safe_commit('Payment claim submitted. Your teacher will verify it shortly.'):
        pass  # safe_commit flashes error
    else:
        # Notify teacher via n8n that student has claimed offline payment
        try:
            from app.services.payment_service import payment_service
            from app import CourseClass, User
            course = db.session.get(CourseClass, record.class_id)
            teacher = db.session.get(User, course.user_id) if course else None
            student = db.session.get(StudentProfile, record.student_id)
            payment_service.fire_n8n_fee_event({
                "event": "fee_claimed",
                "payment_id": None,
                "ledger_id": record.id,
                "student_name": student.name if student else f"Student #{record.student_id}",
                "amount_inr": record.amount_due,
                "month_year": record.month_year,
                "class_name": (
                    f"Grade {course.grade_level} — {course.subject}" if course else "Unknown"
                ),
                "teacher_email": teacher.username if teacher else None,
                "teacher_name": (
                    (teacher.display_name or teacher.username) if teacher else None
                ),
            })
        except Exception as _exc:
            import logging
            logging.getLogger(__name__).warning("fee_claimed n8n trigger failed: %s", _exc)
    return redirect(url_for('student.student_fees'))

@bp.route('/student/sample-quiz')
@login_required
def sample_quiz():
    return render_template('student_sample_quiz.html')

@bp.route('/student-logout')
@login_required
def student_logout():
    session.clear()
    flash('Student portal session ended.', 'info')
    return redirect(url_for('auth.login'))

@bp.route('/student/lessons')
@login_required
def student_lessons():
    sp_id = session.get('student_profile_id')
    if not sp_id:
        return redirect(url_for('student.student_dashboard'))
    sp = StudentProfile.query.get_or_404(sp_id)
    # Get lessons (sessions) for the student's batch
    lessons = ClassSession.query.filter_by(batch_id=sp.batch_id).all()
    return render_template('student_lessons.html', lessons=lessons)

@bp.route('/student/lesson/<int:lesson_id>')
@login_required
def view_lesson(lesson_id):
    sp_id = session.get('student_profile_id')
    if not sp_id:
        return redirect(url_for('student.student_dashboard'))
    lesson = ClassSession.query.get_or_404(lesson_id)
    # Mock steps for the lesson
    steps = [
        {"id": 1, "title": "Introduction", "content": "Welcome to the lesson."},
        {"id": 2, "title": "Core Content", "content": "Here is the main part of the lesson."},
        {"id": 3, "title": "Summary", "content": "In summary, you learned a lot today."}
    ]
    return render_template('student_lesson_view.html', lesson=lesson, steps=steps)

@bp.route('/student/lesson/complete/<int:lesson_id>', methods=['POST'])
@login_required
def complete_lesson(lesson_id):
    sp_id = session.get('student_profile_id')
    if not sp_id:
        return redirect(url_for('student.student_dashboard'))
    _ = ClassSession.query.get_or_404(lesson_id)
    # Logic to record completion could go here (e.g. updating an Enrollment or a new LessonCompletion model)
    return redirect(url_for('student.lesson_success'))

@bp.route('/student/lesson/success')
@login_required
def lesson_success():
    return render_template('student_lesson_success.html')

@bp.route('/api/student/quest_data')
@login_required
def student_quest_data():
    """Return real Quest Map data: chapters with mastery, rank, XP, branches, streak, badges.

    Shape supports both the inline Learning Quest trail (data.courses[].topics) and
    the sidebar Quest Map widget (data.quest summary block).
    """
    from app import StudentProfile, Score, Exam
    from app.models.assessment import QuizAttempt

    sp_id = session.get('student_profile_id')
    sp = None
    if sp_id:
        sp = db.session.get(StudentProfile, sp_id)
    elif current_user.is_authenticated and current_user.role == 'student':
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()

    if not sp or not sp.batch or not sp.batch.course_class:
        return jsonify({"courses": [], "quest": _empty_quest_payload()})

    cc = sp.batch.course_class
    topics = sorted(cc.topics, key=lambda t: t.id)

    topic_quiz_pct = {}
    if topics:
        attempts = QuizAttempt.query.filter(QuizAttempt.student_id == sp.id).all()
        for a in attempts:
            if not a.quiz or not a.quiz.topic_id or not a.total_marks:
                continue
            pct = round((a.score / a.total_marks) * 100, 1)
            prev = topic_quiz_pct.get(a.quiz.topic_id)
            if prev is None or pct > prev:
                topic_quiz_pct[a.quiz.topic_id] = pct

    chapters = []
    badges = []
    legendary = rare = common = 0
    for t in topics:
        quiz_pct = topic_quiz_pct.get(t.id)
        mastered = bool(t.is_completed)
        points = _topic_points(mastered, quiz_pct)
        if mastered:
            if points == 100:
                legendary += 1
                rarity = "legendary"
            elif points == 60:
                rare += 1
                rarity = "rare"
            else:
                common += 1
                rarity = "common"
            badges.append({"id": t.id, "name": t.name, "rarity": rarity})
        chapters.append({
            "id": t.id,
            "name": t.name,
            "branch": cc.subject,
            "is_mastered": mastered,
            "quiz_score": quiz_pct,
            "points": points,
        })

    branches = {}
    for ch in chapters:
        b = branches.setdefault(ch["branch"], {"name": ch["branch"], "mastered": 0, "total": 0})
        b["total"] += 1
        if ch["is_mastered"]:
            b["mastered"] += 1
    branches_list = sorted(branches.values(), key=lambda b: -b["mastered"])

    exam_scores = (
        db.session.query(Score.marks_obtained, Exam.total_marks)
        .join(Exam, Score.exam_id == Exam.id)
        .filter(Score.student_id == sp.id, Exam.total_marks > 0)
        .all()
    )
    avg_score = (
        round(sum(s / t * 100 for s, t in exam_scores) / len(exam_scores))
        if exam_scores else 0
    )

    streak = _attendance_streak(sp.id)
    total_points = sum(c["points"] for c in chapters)
    rank = _rank_from_points(total_points)

    mastered_count = sum(1 for c in chapters if c["is_mastered"])
    total_count = len(chapters)

    trail_topics = []
    for idx, ch in enumerate(chapters):
        if ch["is_mastered"]:
            status = "completed"
        elif idx == 0 or chapters[idx - 1]["is_mastered"]:
            status = "unlocked"
        else:
            status = "locked"
        trail_topics.append({"id": ch["id"], "name": ch["name"], "status": status})

    return jsonify({
        "courses": [{
            "subject": cc.subject,
            "grade_level": cc.grade_level,
            "topics": trail_topics,
        }],
        "quest": {
            "rank": rank,
            "total_points": total_points,
            "mastered_count": mastered_count,
            "total_count": total_count,
            "mastery_pct": round(mastered_count / total_count * 100) if total_count else 0,
            "avg_score": avg_score,
            "streak_days": streak,
            "branches": branches_list,
            "badges_recent": badges[-4:][::-1],
            "rarity_counts": {"legendary": legendary, "rare": rare, "common": common},
        },
    })


_RANK_TIERS = [
    {"min": 0, "name": "Novice"},
    {"min": 90, "name": "Apprentice"},
    {"min": 200, "name": "Adept"},
    {"min": 360, "name": "Scholar"},
    {"min": 560, "name": "Master"},
    {"min": 800, "name": "Grandmaster"},
]


def _topic_points(is_mastered: bool, quiz_pct):
    if not is_mastered:
        return 0
    s = quiz_pct if quiz_pct is not None else 70
    if s >= 90:
        return 100
    if s >= 70:
        return 60
    return 30


def _rank_from_points(p: int) -> dict:
    cur, lvl = _RANK_TIERS[0], 0
    for i, t in enumerate(_RANK_TIERS):
        if p >= t["min"]:
            cur, lvl = t, i
    nxt = _RANK_TIERS[lvl + 1] if lvl + 1 < len(_RANK_TIERS) else None
    progress_pct = (
        round((p - cur["min"]) / (nxt["min"] - cur["min"]) * 100) if nxt else 100
    )
    return {
        "name": cur["name"],
        "level": lvl,
        "next_name": nxt["name"] if nxt else None,
        "to_next": (nxt["min"] - p) if nxt else 0,
        "progress_pct": progress_pct,
    }


def _attendance_streak(student_profile_id: int) -> int:
    from app import Attendance, ClassSession
    rows = (
        db.session.query(Attendance.is_present, ClassSession.date)
        .join(ClassSession, Attendance.session_id == ClassSession.id)
        .filter(Attendance.student_id == student_profile_id)
        .order_by(ClassSession.date.desc())
        .limit(30)
        .all()
    )
    streak = 0
    for is_present, _ in rows:
        if is_present:
            streak += 1
        else:
            break
    return streak


def _empty_quest_payload() -> dict:
    return {
        "rank": {"name": "Novice", "level": 0, "next_name": "Apprentice", "to_next": 90, "progress_pct": 0},
        "total_points": 0,
        "mastered_count": 0,
        "total_count": 0,
        "mastery_pct": 0,
        "avg_score": 0,
        "streak_days": 0,
        "branches": [],
        "badges_recent": [],
        "rarity_counts": {"legendary": 0, "rare": 0, "common": 0},
    }

@bp.route('/payment/<int:ledger_id>')
def pay_fee(ledger_id):
    if not current_user.is_authenticated:
        return jsonify({"error": "Unauthenticated"}), 401
        
    record = FeeLedger.query.get_or_404(ledger_id)
    
    is_student_owner = str(record.student_id) == str(current_user.id)
    is_teacher_owner = str(record.course.user_id) == str(current_user.id)
    is_parent_of_student = StudentProfile.query.filter_by(
        parent_id=current_user.id, batch_id=record.course.batches[0].id if record.course.batches else -1
    ).first() is not None if current_user.role == 'parent' else False
    
    if not (is_student_owner or is_teacher_owner or is_parent_of_student or current_user.is_superadmin):
        abort(403)
        
    tutor = record.course.tutor
    if not tutor.upi_id:
        return "Payments not configured by the tutor.", 400
        
    upi_link = generate_upi_link(
        tutor.upi_id,
        tutor.display_name or tutor.username,
        record.amount_due,
        f"Fees {record.month_year} {record.student_user.username}"
    )
    qr_url = generate_qr_url(upi_link)
    
    return render_template('payment_page.html', 
                           record=record, 
                           tutor=tutor, 
                           upi_link=upi_link, 
                           qr_url=qr_url)


@bp.route('/portal/p/<access_token>')
@limiter.limit("30 per minute")
def public_student_portal(access_token):
    from app import StudentProfile, ClassSession, Attendance, FeeLedger, Exam, Score
    
    if not access_token:
        abort(404)
        
    student = StudentProfile.query.filter_by(access_token=access_token).first()
    if not student:
        student = StudentProfile.query.filter(
            db.func.upper(StudentProfile.family_access_code) == access_token.strip().upper()
        ).first()
    if not student:
        from app import Student
        legacy = Student.query.filter(db.func.upper(Student.roll_number) == access_token.strip().upper()).first()
        if legacy and legacy.profile:
            student = legacy.profile
    if not student:
        abort(404)
        
    # Attendance metrics
    total_sessions = ClassSession.query.filter_by(batch_id=student.batch_id).count()
    present_count = Attendance.query.filter_by(student_id=student.id, is_present=True).count()
    attendance_rate = round(present_count / total_sessions * 100) if total_sessions else 0
    
    attendance_logs = []
    # Get last 10 sessions
    sessions = ClassSession.query.filter_by(batch_id=student.batch_id).order_by(ClassSession.date.desc()).limit(10).all()
    for s in sessions:
        att = Attendance.query.filter_by(student_id=student.id, session_id=s.id).first()
        status = "Present" if (att and att.is_present) else ("Absent" if att else "N/A")
        attendance_logs.append({
            "title": s.label or "Session",
            "date": s.date.strftime('%Y-%m-%d') if s.date else "—",
            "status": status
        })
        
    # Fee records
    fee_records = FeeLedger.query.filter_by(student_id=student.id).order_by(FeeLedger.created_at.desc()).all()
    pending_fees_count = sum(1 for f in fee_records if f.status != 'confirmed')
    
    # Syllabus progression (active Quest Maps)
    cc = student.batch.course_class if student.batch else None
    quest_map = []
    syllabus_pct = 0
    if cc:
        total_topics = len(cc.topics)
        covered_topics = sum(1 for t in cc.topics if t.is_completed)
        syllabus_pct = round(covered_topics / total_topics * 100) if total_topics else 0
        for t in cc.topics:
            quest_map.append({
                "name": t.name,
                "is_completed": t.is_completed
            })
        
    # Exams progress (visual learning roadmap)
    exams = Exam.query.filter_by(batch_id=student.batch_id).order_by(Exam.date).all()
    exam_data = []
    for e in exams:
        sc = Score.query.filter_by(exam_id=e.id, student_id=student.id).first()
        score_pct = round(sc.marks_obtained / e.total_marks * 100, 1) if sc else None
        exam_data.append({
            'name': e.name,
            'date': e.date.strftime('%d %b, %Y') if e.date else '—',
            'score_pct': score_pct,
            'marks_obtained': sc.marks_obtained if sc else 0,
            'total_marks': e.total_marks
        })
        
    resp = make_response(render_template(
        'student_portal_public.html',
        student=student,
        attendance_rate=attendance_rate,
        total_sessions=total_sessions,
        present_count=present_count,
        attendance_logs=attendance_logs,
        fee_records=fee_records,
        pending_fees_count=pending_fees_count,
        syllabus_pct=syllabus_pct,
        quest_map=quest_map,
        exam_data=exam_data
    ))
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    return resp


@bp.route('/api/portal/parent/<access_token>')
@limiter.limit("30 per minute")
def api_portal_parent(access_token):
    from app import StudentProfile, ClassSession, Attendance, FeeLedger, Exam, Score
    
    if not access_token:
        abort(404)
        
    student = StudentProfile.query.filter_by(access_token=access_token).first()
    if not student:
        student = StudentProfile.query.filter(
            db.func.upper(StudentProfile.family_access_code) == access_token.strip().upper()
        ).first()
    if not student:
        from app import Student
        legacy = Student.query.filter(db.func.upper(Student.roll_number) == access_token.strip().upper()).first()
        if legacy and legacy.profile:
            student = legacy.profile
    if not student:
        abort(404)
        
    # Read-only lookup of attendance logs
    total_sessions = ClassSession.query.filter_by(batch_id=student.batch_id).count()
    present_count = Attendance.query.filter_by(student_id=student.id, is_present=True).count()
    attendance_rate = round(present_count / total_sessions * 100) if total_sessions else 0
    
    attendance_logs = []
    sessions = ClassSession.query.filter_by(batch_id=student.batch_id).order_by(ClassSession.date.desc()).limit(10).all()
    for s in sessions:
        att = Attendance.query.filter_by(student_id=student.id, session_id=s.id).first()
        status = "Present" if (att and att.is_present) else ("Absent" if att else "N/A")
        attendance_logs.append({
            "title": s.label or "Session",
            "date": s.date.strftime('%Y-%m-%d') if s.date else "—",
            "status": status
        })
        
    # Read-only lookup of pending balance ledger states
    fee_records = FeeLedger.query.filter_by(student_id=student.id).order_by(FeeLedger.created_at.desc()).all()
    pending_balance_ledger = []
    for f in fee_records:
        pending_balance_ledger.append({
            "id": f.id,
            "month_year": f.month_year,
            "amount_due": float(f.amount_due) if f.amount_due else 0.0,
            "status": f.status,
            "due_date": f.due_date.strftime('%Y-%m-%d') if f.due_date else "—"
        })
        
    # Read-only lookup of active Quest Maps
    cc = student.batch.course_class if student.batch else None
    quest_map = []
    syllabus_pct = 0
    if cc:
        total_topics = len(cc.topics)
        covered_topics = sum(1 for t in cc.topics if t.is_completed)
        syllabus_pct = round(covered_topics / total_topics * 100) if total_topics else 0
        for t in cc.topics:
            quest_map.append({
                "name": t.name,
                "is_completed": t.is_completed
            })
            
    # Visual learning roadmap (Exams)
    exams = Exam.query.filter_by(batch_id=student.batch_id).order_by(Exam.date).all()
    test_roadmap = []
    for e in exams:
        sc = Score.query.filter_by(exam_id=e.id, student_id=student.id).first()
        score_pct = round(sc.marks_obtained / e.total_marks * 100, 1) if sc else None
        test_roadmap.append({
            "exam_name": e.name,
            "date": e.date.strftime('%Y-%m-%d') if e.date else "—",
            "score_pct": score_pct,
            "marks_obtained": float(sc.marks_obtained) if sc else 0.0,
            "total_marks": float(e.total_marks)
        })

    resp = jsonify({
        "success": True,
        "student_name": student.name,
        "batch_name": student.batch.name if student.batch else "—",
        "attendance_rate": attendance_rate,
        "total_sessions": total_sessions,
        "present_count": present_count,
        "attendance_logs": attendance_logs,
        "pending_balance_ledger": pending_balance_ledger,
        "syllabus_pct": syllabus_pct,
        "quest_map": quest_map,
        "test_roadmap": test_roadmap
    })
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    return resp


@bp.route('/api/compliance/purge-student', methods=['POST'])
@login_required
def purge_student_compliance():
    from app import StudentProfile, Score, Attendance, HomeworkStatus, StudentBadge, ParentInteraction
    
    data = request.get_json() or {}
    student_id = data.get('student_id')
    
    if not student_id:
        return jsonify({"success": False, "message": "student_id is required."}), 400
        
    student = StudentProfile.query.get_or_404(student_id)
    
    # Verify authorization (Must be either the student's parent or the course's teacher)
    is_teacher = False
    is_parent = False
    
    if current_user.role == 'teacher':
        # Check if the student belongs to a batch/course owned by this teacher
        if student.batch and student.batch.course_class and str(student.batch.course_class.user_id) == str(current_user.id):
            is_teacher = True
    elif current_user.role == 'parent':
        # Check if the student is linked to this parent
        if str(student.parent_id) == str(current_user.id):
            is_parent = True
    elif current_user.is_superadmin:
        # Admins always have access
        is_teacher = True
        
    if not (is_teacher or is_parent):
        return jsonify({"success": False, "message": "Unauthorized compliance request."}), 403
        
    try:
        # Cascade Delete: permanently purge all related active DB arrays
        Score.query.filter_by(student_id=student.id).delete()
        Attendance.query.filter_by(student_id=student.id).delete()
        HomeworkStatus.query.filter_by(student_id=student.id).delete()
        StudentBadge.query.filter_by(student_profile_id=student.id).delete()
        ParentInteraction.query.filter_by(student_id=student.id).delete()
        
        # Delete the profile itself
        db.session.delete(student)
        if not safe_commit():
            return jsonify({"success": False, "message": "Failed to execute compliance purge. Please try again."}), 500

        return jsonify({
            "success": True,
            "message": f"Student profile {student_id} and all related data purged under DPDP Compliance."
        }), 200
    except Exception as e:
        db.session.rollback()
        current_app.logger.error("DPDP compliance purge failed: %s", e, exc_info=True)
        return jsonify({"success": False, "message": "Failed to execute compliance purge. Please try again."}), 500


@bp.route('/student/exit-class', methods=['POST'])
@login_required
def exit_class():
    from app import StudentProfile, Score, Attendance, HomeworkStatus, StudentBadge, ParentInteraction
    from flask_login import logout_user

    if current_user.role != 'student':
        abort(403)

    sp_id = session.get('student_profile_id')
    if not sp_id:
        sp = StudentProfile.query.filter(
            (StudentProfile.student_user_id == current_user.id) | (StudentProfile.parent_id == current_user.id)
        ).first()
    else:
        sp = db.session.get(StudentProfile, sp_id)

    if not sp:
        flash('No class enrollment or student profile found to exit.', 'error')
        return redirect(url_for('student.student_dashboard'))

    if sp.student_user_id != current_user.id and sp.parent_id != current_user.id:
        abort(403)

    try:
        # Cascade delete child records
        Score.query.filter_by(student_id=sp.id).delete()
        Attendance.query.filter_by(student_id=sp.id).delete()
        HomeworkStatus.query.filter_by(student_id=sp.id).delete()
        StudentBadge.query.filter_by(student_profile_id=sp.id).delete()
        ParentInteraction.query.filter_by(student_id=sp.id).delete()

        is_pin_login = current_user.username in (
            f"student_{sp.id}@thetutortrack.com",
            f"student_{sp.id}@tutortrack.ai"
        )

        # Delete the StudentProfile
        db.session.delete(sp)

        if is_pin_login:
            # Delete the dynamic User
            db.session.delete(current_user)
            db.session.commit()
            
            logout_user()
            session.clear()
            flash('Successfully exited class. Your profile and records have been deleted.', 'success')
            return redirect(url_for('auth.login'))
        else:
            # Self-registered student user
            current_user.linked_batch_id = None
            current_user.linked_teacher_id = None
            current_user.linked_at = None
            db.session.commit()

            session.pop('student_profile_id', None)
            session.pop('student_profile_name', None)
            flash('Successfully exited class.', 'success')
            return redirect(url_for('student.student_dashboard'))

    except Exception as e:
        db.session.rollback()
        current_app.logger.error("Failed to exit class: %s", e, exc_info=True)
        flash('An error occurred while exiting the class. Please try again.', 'error')
        if sp_id:
            return redirect(url_for('student.student_home'))
        else:
            return redirect(url_for('student.student_dashboard'))


