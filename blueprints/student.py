"""
Student blueprint: dashboard, portal, homework submission, fee payment.

All routes require @login_required or student-profile session.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, abort, current_app, make_response
)
import datetime
from flask_login import login_required, current_user

from werkzeug.security import generate_password_hash

from app import ClassSession, Exam, FeeLedger, Homework, HomeworkStatus, Score, StudentProfile, db, generate_qr_url, generate_upi_link
from app.helpers import safe_commit
from app.services.fee_lookup import (
    fee_filter_for_profile, fees_for_profile, month_sort_key, profile_for_fee,
    upi_for_course, user_can_see_fee,
)
from sqlalchemy import and_, or_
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
        'student.pay_fee',
        # Teachers and parents use this; the route checks who may purge. It
        # was blocked for everyone but students, who can't use it at all.
        'student.purge_student_compliance',
    ]
    if request.endpoint in exempt_endpoints:
        return

    if current_user.is_authenticated and current_user.role != 'student':
        abort(403)

    if current_user.is_authenticated and current_user.role == 'student':
        needs_age_gate = not getattr(current_user, 'has_completed_profile_onboarding', True)
        needs_minor_consent = (
            getattr(current_user, 'age', None) is not None
            and current_user.age < 18
            and not getattr(current_user, 'consent_granted', False)
        )
        if needs_age_gate or needs_minor_consent:
            if request.path.startswith('/api/') or request.is_json:
                return jsonify({'error': 'Age verification and parental consent required.'}), 403
            return redirect(url_for('auth.student_onboarding'))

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

def _get_student_consolidated_updates(sp_id: int, user):
    """
    Build a consolidated update board for the student across all subjects and teachers.
    Includes:
    - Homework assignments (with due dates, completion status, extension badge)
    - Upcoming test announcements
    - Released test scores and teacher feedback
    Strictly excludes attendance records.
    Completed homework whose deadline has passed is excluded from the active feed.
    """
    import datetime
    today = datetime.date.today()

    active_sp = db.session.get(StudentProfile, sp_id) if sp_id else None
    
    # Discover all student profiles associated with this student
    profiles = []
    if active_sp:
        profiles.append(active_sp)
    
    seen_profile_ids = {p.id for p in profiles}

    if user and user.is_authenticated:
        linked_profiles = StudentProfile.query.filter(
            (StudentProfile.student_user_id == user.id) |
            (StudentProfile.parent_id == user.id)
        ).all()
        for p in linked_profiles:
            if p.id not in seen_profile_ids:
                profiles.append(p)
                seen_profile_ids.add(p.id)

    if active_sp and active_sp.family_access_code:
        fac_profiles = StudentProfile.query.filter_by(family_access_code=active_sp.family_access_code).all()
        for p in fac_profiles:
            if p.id not in seen_profile_ids:
                profiles.append(p)
                seen_profile_ids.add(p.id)

    updates = []
    subjects_dict = {}
    teachers_dict = {}

    for profile in profiles:
        batch = profile.batch
        if not batch:
            continue
        course = batch.course_class
        teacher = course.tutor if course else None
        
        subject_name = course.subject if course else (batch.name or "Course")
        subject_key = f"subj-{course.id if course else batch.id}"
        teacher_name = (
            teacher.display_name or (teacher.username.split('@')[0].capitalize() if teacher.username else "Teacher")
        ) if teacher else "Teacher"
        teacher_key = f"teacher-{teacher.id}" if teacher else "teacher-0"

        subjects_dict[subject_key] = {
            'key': subject_key,
            'name': subject_name,
            'teacher': teacher_name
        }
        teachers_dict[teacher_key] = {
            'key': teacher_key,
            'name': teacher_name,
            'subject': subject_name
        }

        # --- A. Homework ---
        hw_statuses = (HomeworkStatus.query
                       .join(Homework)
                       .filter(HomeworkStatus.student_id == profile.id)
                       .all())
        
        for hs in hw_statuses:
            hw = hs.homework
            if not hw or not hw.due_date:
                continue

            days_left = (hw.due_date - today).days

            # Filter: completed homework whose deadline has passed rolls off active board
            if hs.is_completed and days_left < 0:
                continue

            if hs.is_completed:
                badge_type = "completed"
                badge_label = "Completed"
            elif days_left < 0:
                badge_type = "overdue"
                badge_label = f"Overdue by {abs(days_left)}d"
            elif days_left == 0:
                badge_type = "due_today"
                badge_label = "Due Today"
            elif days_left == 1:
                badge_type = "due_tomorrow"
                badge_label = "Due Tomorrow"
            else:
                badge_type = "due_soon"
                badge_label = f"Due in {days_left}d"

            updates.append({
                'type': 'homework',
                'id': hw.id,
                'status_id': hs.id,
                'title': hw.title,
                'description': hw.description or '',
                'topic': hw.topic_name,
                'due_date': hw.due_date,
                'due_date_formatted': hw.due_date.strftime('%d %b %Y'),
                'is_completed': hs.is_completed,
                'is_extended': getattr(hw, 'is_extended', False),
                'original_due_date': getattr(hw, 'original_due_date', None),
                'resource_url': hw.resource_url,
                'subject': subject_name,
                'subject_key': subject_key,
                'teacher': teacher_name,
                'teacher_key': teacher_key,
                'badge_type': badge_type,
                'badge_label': badge_label,
                'event_date': hw.due_date,
                'is_action_needed': not hs.is_completed,
                'sort_key': (0 if not hs.is_completed else 1, hw.due_date),
            })

        # --- B. Exams / Test Announcements & Score Updates ---
        exams = Exam.query.filter_by(batch_id=batch.id).all()
        for exam in exams:
            if not exam.date:
                continue
            
            sc = Score.query.filter_by(exam_id=exam.id, student_id=profile.id).first()

            if sc is not None:
                # Test Score Released
                pct = round((sc.marks_obtained / exam.total_marks) * 100, 1) if exam.total_marks else 0
                marks_val = int(sc.marks_obtained) if sc.marks_obtained == int(sc.marks_obtained) else sc.marks_obtained
                updates.append({
                    'type': 'score',
                    'id': exam.id,
                    'title': f"{exam.name} — Test Score",
                    'description': sc.drafted_message or f"Marks: {marks_val}/{exam.total_marks} ({pct}%)",
                    'marks_obtained': marks_val,
                    'total_marks': exam.total_marks,
                    'percentage': pct,
                    'event_date': exam.date,
                    'event_date_formatted': exam.date.strftime('%d %b %Y'),
                    'subject': subject_name,
                    'subject_key': subject_key,
                    'teacher': teacher_name,
                    'teacher_key': teacher_key,
                    'badge_type': 'score_released',
                    'badge_label': f"Scored {pct}%",
                    'is_action_needed': False,
                    'sort_key': (2, exam.date),
                })
            elif exam.date >= today:
                # Upcoming Test Announcement
                test_days_left = (exam.date - today).days
                if test_days_left == 0:
                    test_badge = "Test Today"
                elif test_days_left == 1:
                    test_badge = "Test Tomorrow"
                else:
                    test_badge = f"Test in {test_days_left}d"

                updates.append({
                    'type': 'test_announcement',
                    'id': exam.id,
                    'title': f"{exam.name} (Upcoming Test)",
                    'description': f"Total Marks: {exam.total_marks} • Scheduled by {teacher_name}",
                    'total_marks': exam.total_marks,
                    'event_date': exam.date,
                    'event_date_formatted': exam.date.strftime('%d %b %Y'),
                    'subject': subject_name,
                    'subject_key': subject_key,
                    'teacher': teacher_name,
                    'teacher_key': teacher_key,
                    'badge_type': 'upcoming_test',
                    'badge_label': test_badge,
                    'is_action_needed': True,
                    'sort_key': (0, exam.date),
                })

    # Sort updates: Action items first, then scored exams
    updates.sort(key=lambda u: (u['sort_key'][0], u['sort_key'][1]))

    return updates, list(subjects_dict.values()), list(teachers_dict.values())


@bp.route('/student-home')
@login_required
def student_home():
# Local import removed
    sp_id = session.get('student_profile_id')
    if not sp_id:
        flash('Please log in as a student.', 'error')
        return redirect(url_for('auth.login'))
    sp = StudentProfile.query.get_or_404(sp_id)
    today = datetime.date.today()
    homework_statuses = (HomeworkStatus.query
                         .join(Homework)
                         .filter(HomeworkStatus.student_id == sp_id)
                         .order_by(Homework.due_date)
                         .all())
    # Keep active until deadline has passed: completed homework whose deadline has passed rolls off
    active_homework_statuses = [
        hs for hs in homework_statuses
        if not (hs.is_completed and hs.homework and hs.homework.due_date and hs.homework.due_date < today)
    ]
    updates, filter_subjects, filter_teachers = _get_student_consolidated_updates(sp_id, current_user)
    return render_template(
        'student_home.html',
        student=sp,
        homework_statuses=active_homework_statuses,
        updates=updates,
        filter_subjects=filter_subjects,
        filter_teachers=filter_teachers,
    )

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

    sp = db.session.get(StudentProfile, sp_id) if sp_id else None
    own_rows = and_(
        FeeLedger.student_profile_id.is_(None),
        FeeLedger.student_id == current_user.id,
    )
    if sp is not None:
        # Fee rows are tied to the child (profile); see app/services/fee_lookup.py.
        fees = FeeLedger.query.filter(or_(fee_filter_for_profile(sp), own_rows)).all()
    else:
        fees = FeeLedger.query.filter(own_rows).all()
    # Newest month first, by real date (plan A8: text sorting put September
    # before December).
    fees.sort(key=lambda f: (month_sort_key(f.month_year), f.created_at or datetime.datetime.min), reverse=True)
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

    if not user_can_see_fee(current_user, record):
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
            student = profile_for_fee(record)
            payment_service.fire_n8n_fee_event({
                "event": "fee_claimed",
                "payment_id": None,
                "ledger_id": record.id,
                "student_name": student.name if student else "Student",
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
    # SEC-L6: only lessons from the student's own batch.
    sp = db.session.get(StudentProfile, sp_id)
    if not sp or lesson.batch_id != sp.batch_id:
        abort(404)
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
    lesson = ClassSession.query.get_or_404(lesson_id)
    sp = db.session.get(StudentProfile, sp_id)
    if not sp or lesson.batch_id != sp.batch_id:
        abort(404)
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
    # Fee links in emails reach parents who may not be signed in: send them to
    # sign in and bring them back here, instead of a raw error (plan A8).
    if ledger_id < 1:
        abort(404)
    if not current_user.is_authenticated:
        # Browsers (email links) ask for HTML: send them to sign in and back.
        if 'text/html' in (request.headers.get('Accept') or ''):
            return redirect(url_for('auth.login', next=request.path))
        return jsonify({"error": "Unauthenticated"}), 401

    record = FeeLedger.query.get_or_404(ledger_id)

    # One shared rule for who may see a fee row (app/services/fee_lookup.py).
    # The old check looked only at the class's first batch.
    if not user_can_see_fee(current_user, record):
        abort(403)

    tutor = record.course.tutor
    # The institute's UPI ID wins when it has one (plan A8).
    upi_id, payee_name = upi_for_course(record.course)
    if not upi_id:
        return "Payments not configured by the tutor.", 400

    child = profile_for_fee(record)
    child_name = child.name if child else (
        record.student_user.display_name or record.student_user.username
        if record.student_user else "Student"
    )
    upi_link = generate_upi_link(
        upi_id,
        payee_name,
        record.amount_due,
        f"Fees {record.month_year} {child_name}"
    )
    qr_url = generate_qr_url(upi_link)

    return render_template('payment_page.html',
                           record=record,
                           tutor=tutor,
                           upi_id=upi_id,
                           payee_name=payee_name,
                           upi_link=upi_link,
                           qr_url=qr_url)


# SEC-C1: portal pages accept ONLY the long random access token or the
# 8-character Family Access Code. Teacher-typed roll numbers ("1", "12") are
# guessable and must never unlock a child's records.
_MIN_PORTAL_SECRET_LEN = 8


def _resolve_portal_student(access_token):
    """Return the StudentProfile for a portal secret, or None."""
    token = (access_token or '').strip()
    if len(token) < _MIN_PORTAL_SECRET_LEN:
        return None
    student = StudentProfile.query.filter_by(access_token=token).first()
    if not student:
        student = StudentProfile.query.filter(
            db.func.upper(StudentProfile.family_access_code) == token.upper()
        ).first()
    return student



@bp.route('/portal/p/<access_token>')
@limiter.limit("30 per minute")
def public_student_portal(access_token):
    from app import ClassSession, Attendance, Exam, Score

    if not access_token:
        abort(404)

    student = _resolve_portal_student(access_token)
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
    fee_records = fees_for_profile(student).all()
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
    from app import ClassSession, Attendance, Exam, Score

    if not access_token:
        abort(404)

    student = _resolve_portal_student(access_token)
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
    fee_records = fees_for_profile(student).all()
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


