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

from app import ClassSession, Exam, FeeLedger, Homework, HomeworkStatus, Score, StudentProfile, db
from app.helpers import safe_commit
from app.extensions import limiter
from app.models.user import User
from app.utils import ist_today, to_ist
from services.class_fee_service import CLAIM_REJECTED
from services.family_access import (
    attendance_summary, claim_paid as claim_fee_paid, family_fees, fees_condition, may_pay, own_profiles,
    portal_token,
)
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
        'student.portal_claim_paid',
        'student.fee_receipt',
        # Teachers and parents use this; the route checks who may purge. It
        # was blocked for everyone but students, who can't use it at all.
        'student.purge_student_compliance',
    ]
    if request.endpoint in exempt_endpoints:
        return

    if current_user.is_authenticated and current_user.role != 'student':
        abort(403)

    if current_user.is_authenticated and consent_needed(current_user):
        return ask_for_consent()


def consent_needed(user) -> bool:
    """A student whose age or parental consent we do not have yet."""
    if user.role != 'student':
        return False
    minor = user.age is not None and user.age < 18
    return not user.has_completed_profile_onboarding or (minor and not user.consent_granted)


def ask_for_consent():
    if request.path.startswith('/api/') or request.is_json:
        return jsonify({'error': 'Age verification and parental consent required.'}), 403
    return redirect(url_for('auth.student_onboarding'))


@bp.before_app_request
def consent_before_class_pages():
    """The pages outside this blueprint that show class material."""
    if request.blueprint in ('teacher', 'teacher_content', 'teacher_api', 'api', 'quest', 'parent', 'uploads') \
            and current_user.is_authenticated and consent_needed(current_user):
        return ask_for_consent()


@bp.route('/claim-student', methods=['GET', 'POST'])
@limiter.limit("5 per minute; 20 per hour")
def claim_student():
    if request.method == 'POST':
        from blueprints.auth import _recent_failures, _record_failure
        fac = (request.form.get('family_access_code') or '').strip().upper()
        pin = request.form.get('student_pin') or ''
        c_pin = request.form.get('confirm_pin')

        if pin != c_pin:
            flash('PINs do not match.', 'error')
            return render_template('claim_student.html')

        # The same count as on the login page.
        if _recent_failures('student_pin_failed', fac[:50], 60) >= 5:
            flash('Too many wrong tries. Please wait one hour, or ask your teacher for help.', 'error')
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
                _record_failure('student_pin_failed', fac[:50])
                flash('Incorrect Student PIN.', 'error')
                return render_template('claim_student.html')
        else:
            profile.student_pin = generate_password_hash(pin)

        profile.account_status = 'active'
        if current_user.is_authenticated and current_user.role == 'parent':
            linked = db.session.get(User, profile.parent_id) if profile.parent_id else None
            if linked and linked.id != current_user.id:
                if linked.role != 'student':
                    db.session.rollback()
                    flash('This child is already connected to another parent account. '
                          'Please ask the teacher for help.', 'error')
                    return render_template('claim_student.html')
                # Older self-registered students were saved in the parent's place.
                profile.student_user_id = profile.student_user_id or linked.id
            profile.parent_id = current_user.id
            if not safe_commit('Child linked successfully!'):
                return redirect(url_for('student.claim_student'))
            return redirect(url_for('parent.parent_dashboard'))

        if not safe_commit('Account activated! You can now log in using your Family Code and PIN.'):
            return redirect(url_for('student.claim_student'))
        return redirect(url_for('auth.login'))

    return render_template('claim_student.html')

def _current_profile():
    """The class record this student is looking at, or None.

    The one picked at login wins while it still names this account; after the
    student leaves the class it must stop working on every device.
    """
    profiles = own_profiles(current_user)
    picked = session.get('student_profile_id')
    sp = next((p for p in profiles if p.id == picked), profiles[0] if profiles else None)
    if sp:
        session['student_profile_id'] = sp.id
        session['student_profile_name'] = sp.name
    else:
        session.pop('student_profile_id', None)
        session.pop('student_profile_name', None)
    return sp


@bp.route('/student-dashboard')
@login_required
def student_dashboard():
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))

    if _current_profile():
        return redirect(url_for('student.student_home'))

    # Not in a class yet: this page says how to join one.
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
    today = ist_today()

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
    sp = _current_profile()
    if not sp:
        return redirect(url_for('student.student_dashboard'))
    sp_id = sp.id
    today = ist_today()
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
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    fees = family_fees(fees_condition(current_user, own_profiles(current_user)))
    receipt_urls = {}
    for fee in fees:
        if fee.status == 'confirmed' and fee.child:
            receipt_urls[fee.id] = url_for('student.fee_receipt', access_token=portal_token(fee.child), ledger_id=fee.id)
    return render_template('student_fees.html', fees=fees, receipt_urls=receipt_urls)


@bp.route('/student/claim_paid/<int:ledger_id>', methods=['POST'])
@login_required
def claim_paid(ledger_id):
    if current_user.role != 'student':
        return "Unauthorized", 403
    FeeLedger.query.get_or_404(ledger_id)
    result, message = claim_fee_paid(
        fees_condition(current_user, own_profiles(current_user)), ledger_id, request.form.get('reference'),
    )
    if result == 'not_found':
        return "Unauthorized", 403
    if result == 'already':
        message = 'Only unpaid fees can be claimed as paid. ' + message
    flash(message, _CLAIM_TONE.get(result, 'error'))
    return redirect(url_for('student.student_fees'))


_CLAIM_TONE = {'claimed': 'success', 'already': 'info'}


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
    sp = _current_profile()
    if not sp:
        return redirect(url_for('student.student_dashboard'))
    # Get lessons (sessions) for the student's batch
    lessons = ClassSession.query.filter_by(batch_id=sp.batch_id).all()
    return render_template('student_lessons.html', lessons=lessons)

@bp.route('/student/lesson/<int:lesson_id>')
@login_required
def view_lesson(lesson_id):
    sp = _current_profile()
    if not sp:
        return redirect(url_for('student.student_dashboard'))
    lesson = ClassSession.query.get_or_404(lesson_id)
    # SEC-L6: only lessons from the student's own batch.
    if lesson.batch_id != sp.batch_id:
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
    sp = _current_profile()
    if not sp:
        return redirect(url_for('student.student_dashboard'))
    lesson = ClassSession.query.get_or_404(lesson_id)
    if lesson.batch_id != sp.batch_id:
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
    """Quest Map data for the signed-in student: chapters in the teacher's
    order with this student's own stars, plus rank, points, streak and badges.

    Shape supports both the inline Learning Quest trail (data.courses[].topics)
    and the sidebar Quest Map box (data.quest summary block).
    """
    from app import Score, Exam
    from services.quest_service import student_chapters
    from utils.badge_logic import check_quest_badges

    sp = _current_profile()

    if not sp or not sp.batch or not sp.batch.course_class:
        return jsonify({"courses": [], "quest": _empty_quest_payload()})

    cc = sp.batch.course_class
    chapters = student_chapters(sp)

    badges = []
    legendary = rare = common = 0
    for ch in chapters:
        ch["is_mastered"] = ch["taught"]
        ch["points"] = _topic_points(ch["taught"], ch["quiz_best"])
        ch["branch"] = ch["unit"] or cc.subject
        if ch["taught"]:
            if ch["points"] == 100:
                legendary += 1
                rarity = "legendary"
            elif ch["points"] == 60:
                rare += 1
                rarity = "rare"
            else:
                common += 1
                rarity = "common"
            badges.append({"id": ch["id"], "name": ch["name"], "rarity": rarity})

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

    from services import quest_pass
    streak = _attendance_streak(sp.id)
    xp = quest_pass.xp_total(sp.id)
    total_points = sum(c["points"] for c in chapters) + xp
    rank = _rank_from_points(total_points)
    has_pass = quest_pass.has_pass(sp)

    mastered_count = sum(1 for c in chapters if c["is_mastered"])
    total_count = len(chapters)

    try:
        check_quest_badges(sp.id, chapters, streak)
    except Exception as exc:  # a badge must never break the map
        db.session.rollback()
        current_app.logger.warning("Quest badge check failed: %s", exc)

    trail_topics = []
    for idx, ch in enumerate(chapters):
        if ch["is_mastered"]:
            status = "completed"
        elif idx == 0 or chapters[idx - 1]["is_mastered"]:
            status = "unlocked"
        else:
            status = "locked"
        trail_topics.append({
            "id": ch["id"], "name": ch["name"], "status": status,
            "stars": ch["stars"], "unit": ch["unit"],
            "rusty": bool(has_pass and ch["taught"] and quest_pass.is_rusty(sp.id, ch["id"])),
        })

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
            "stars_earned": sum(c["stars"] for c in chapters),
            "stars_possible": total_count * 3,
            "avg_score": avg_score,
            "streak_days": streak,
            "branches": branches_list,
            "badges_recent": badges[-4:][::-1],
            "rarity_counts": {"legendary": legendary, "rare": rare, "common": common},
            "xp": xp,
            "has_pass": has_pass,
            "hero_url": url_for("quest.hero"),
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
        "stars_earned": 0,
        "stars_possible": 0,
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
    from app.services import DataScopingService
    is_teacher = DataScopingService.teaches(current_user, record.course)
    if not (is_teacher or current_user.is_superadmin or may_pay(current_user, record)):
        abort(403)

    # Where "I've paid" goes: students have their own route, parents use the
    # child's family link. A teacher only looks.
    claim_url = None
    if current_user.role == 'student':
        claim_url = url_for('student.claim_paid', ledger_id=record.id)
    elif not is_teacher and record.child:
        claim_url = url_for('student.portal_claim_paid', access_token=portal_token(record.child), ledger_id=record.id)
    return render_template(
        'payment_page.html', record=record, claim_url=claim_url,
        receipt_token=portal_token(record.child) if record.child else None,
    )


# SEC-C1: portal pages accept ONLY the long random access token. The Family
# Access Code is short enough to guess, so it works only on the login page,
# where wrong codes are counted.
def _resolve_portal_student(access_token):
    """Return the StudentProfile for a portal secret, or None."""
    token = (access_token or '').strip()
    if not token:
        return None
    return StudentProfile.query.filter_by(access_token=token).first()


@bp.route('/portal/p/<access_token>')
@limiter.limit("30 per minute")
def public_student_portal(access_token):
    from app import Attendance

    if not access_token:
        abort(404)

    student = _resolve_portal_student(access_token)
    if not student:
        abort(404)

    attendance = attendance_summary(student)

    attendance_logs = []
    # The last 10 classes where attendance was taken for this child.
    marked = (
        db.session.query(ClassSession, Attendance)
        .join(Attendance, Attendance.session_id == ClassSession.id)
        .filter(Attendance.student_id == student.id)
        .order_by(ClassSession.date.desc(), ClassSession.id.desc()).limit(10).all()
    )
    for s, att in marked:
        attendance_logs.append({
            "title": s.label or "Class",
            "date": s.date.strftime('%d %b %Y') if s.date else "—",
            "status": "Present" if att.is_present else "Absent"
        })

    # Fee records
    fee_records = family_fees(FeeLedger.belongs_to_profile(student))

    # Syllabus progression (active Quest Maps)
    from services.quest_service import student_chapters
    chapters = student_chapters(student)
    covered_topics = sum(1 for c in chapters if c["taught"])
    syllabus_pct = round(covered_topics / len(chapters) * 100) if chapters else 0
    quest_map = [
        {"name": c["name"], "is_completed": c["taught"], "stars": c["stars"], "unit": c["unit"]}
        for c in chapters
    ]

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
        attendance=attendance,
        attendance_logs=attendance_logs,
        fee_records=fee_records,
        portal_token=access_token,
        claim_rejected=CLAIM_REJECTED,
        syllabus_pct=syllabus_pct,
        quest_map=quest_map,
        exam_data=exam_data
    ))
    return _private_page(resp)


def _private_page(resp):
    """A child's page behind a secret link: never cached, never in Google."""
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp


@bp.route('/portal/p/<access_token>/fees/<int:ledger_id>/paid', methods=['POST'])
@limiter.limit("10 per minute; 60 per hour")
def portal_claim_paid(access_token, ledger_id):
    """"I've paid" on the family link. The teacher still has to confirm it."""
    student = _resolve_portal_student(access_token)
    if not student:
        abort(404)
    result, message = claim_fee_paid(
        FeeLedger.belongs_to_profile(student), ledger_id, request.form.get('reference'),
    )
    if result == 'not_found':
        abort(404)
    flash(message, _CLAIM_TONE.get(result, 'error'))
    if request.form.get('back') == 'parent' and current_user.is_authenticated:
        return redirect(url_for('parent.parent_dashboard', _anchor='fees'))
    return redirect(url_for('student.public_student_portal', access_token=access_token, _anchor='fees'))


@bp.route('/portal/p/<access_token>/receipt/<int:ledger_id>')
@limiter.limit("30 per minute")
def fee_receipt(access_token, ledger_id):
    """A receipt to print or save. Only for this child's confirmed fees."""
    student = _resolve_portal_student(access_token)
    if not student:
        abort(404)
    fee = FeeLedger.query.filter(
        FeeLedger.id == ledger_id, FeeLedger.status == 'confirmed', FeeLedger.belongs_to_profile(student),
    ).first()
    if not fee:
        abort(404)
    from app.services import DataScopingService
    from app import CourseClass
    from services.class_fee_service import receipt_chat_link
    is_teacher = (
        current_user.is_authenticated and current_user.role == 'teacher'
        and DataScopingService.has_resource_access(current_user, CourseClass, fee.class_id)
    )
    return _private_page(make_response(render_template(
        'fee_receipt.html', fee=fee, student=student, portal_token=access_token,
        share_url=receipt_chat_link(student, fee) if is_teacher else None,
        for_teacher=is_teacher, to_ist=to_ist,
    )))


@bp.route('/api/portal/parent/<access_token>')
@limiter.limit("30 per minute")
def api_portal_parent(access_token):
    from app import Attendance

    if not access_token:
        abort(404)

    student = _resolve_portal_student(access_token)
    if not student:
        abort(404)

    attendance = attendance_summary(student)

    attendance_logs = []
    # The last 10 classes where attendance was taken for this child.
    marked = (
        db.session.query(ClassSession, Attendance)
        .join(Attendance, Attendance.session_id == ClassSession.id)
        .filter(Attendance.student_id == student.id)
        .order_by(ClassSession.date.desc(), ClassSession.id.desc()).limit(10).all()
    )
    for s, att in marked:
        attendance_logs.append({
            "title": s.label or "Class",
            "date": s.date.strftime('%Y-%m-%d') if s.date else "—",
            "status": "Present" if att.is_present else "Absent"
        })

    # Read-only lookup of pending balance ledger states
    fee_records = FeeLedger.query.filter(FeeLedger.belongs_to_profile(student)).order_by(FeeLedger.created_at.desc()).all()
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
    from services.quest_service import student_chapters
    chapters = student_chapters(student)
    covered_topics = sum(1 for c in chapters if c["taught"])
    syllabus_pct = round(covered_topics / len(chapters) * 100) if chapters else 0
    quest_map = [
        {"name": c["name"], "is_completed": c["taught"], "stars": c["stars"], "unit": c["unit"]}
        for c in chapters
    ]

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
        "attendance_rate": attendance["rate"],
        "total_sessions": attendance["total"],
        "present_count": attendance["present"],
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
        from app.services import DataScopingService
        if student.batch and DataScopingService.teaches(current_user, student.batch.course_class):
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
        if is_parent:
            # Fees are the teacher's accounts. They stay, without the child.
            FeeLedger.query.filter_by(student_profile_id=student.id).update(
                {'student_profile_id': None}, synchronize_session=False)

        from services.enrollment_service import _delete_profiles
        _delete_profiles([student.id])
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
    """The student leaves the class. Only their login is taken off the record:
    fees, marks and attendance are the teacher's history and stay."""
    if current_user.role != 'student':
        abort(403)

    sp = _current_profile()
    if not sp:
        flash('You are not in a class.', 'error')
        return redirect(url_for('student.student_dashboard'))

    from flask_login import logout_user
    is_pin_login = current_user.username in (
        f"student_{sp.id}@thetutortrack.com",
        f"student_{sp.id}@tutortrack.ai",
    )

    # Old fees name only the account. Tie them to the record first, or the
    # teacher would lose sight of them once the account is gone from it.
    if sp.batch:
        FeeLedger.query.filter(
            FeeLedger.student_profile_id.is_(None),
            FeeLedger.class_id == sp.batch.course_class_id,
            FeeLedger.student_id == current_user.id,
        ).update({'student_profile_id': sp.id}, synchronize_session=False)

    # Every student login goes, also the one that the PIN page made.
    if sp.student_user_id and sp.student_user_id != current_user.id:
        User.query.filter_by(id=sp.student_user_id, linked_batch_id=sp.batch_id).update(
            {'linked_batch_id': None, 'linked_teacher_id': None, 'linked_at': None}, synchronize_session=False)
    sp.student_user_id = None
    # Older self-registered students were saved in the parent's place. A
    # second student login there must go too; a real parent stays.
    in_parents_place = db.session.get(User, sp.parent_id) if sp.parent_id else None
    if in_parents_place and in_parents_place.role == 'student':
        sp.parent_id = None
    # "pending" is the state before a student has a login: the code and PIN
    # stop working until the family code is used again.
    sp.account_status = 'pending'
    sp.student_pin = None  # a new PIN is set when the code is used again
    sp.renew_family_access()  # links and codes seen so far stop working

    remaining = [p for p in own_profiles(current_user) if p.id != sp.id]
    if not remaining:
        current_user.linked_batch_id = None
        current_user.linked_teacher_id = None
        current_user.linked_at = None

    if not safe_commit():
        return redirect(url_for('student.student_home'))

    session.pop('student_profile_id', None)
    session.pop('student_profile_name', None)
    if is_pin_login:
        logout_user()
        session.clear()
        flash('You have left the class.', 'success')
        return redirect(url_for('auth.login'))
    flash('You have left the class.', 'success')
    return redirect(url_for('student.student_dashboard'))
