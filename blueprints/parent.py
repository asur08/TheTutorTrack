"""
Parent blueprint: dashboard, student progress monitoring, AI insights.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, abort, current_app
)
from flask_login import login_required, current_user

from app import Attendance, ClassSession, Exam, FeeLedger, Homework, HomeworkStatus, Score, StudentProfile, ParentInteraction, db
from app.helpers import safe_commit  # noqa: E402
from app.extensions import limiter
from services.ai_service import call_gemini, AIUnavailableError, AIResponseError

import re

bp = Blueprint('parent', __name__)

def _is_parent_authorized(user) -> bool:
    """True if user has permission to view parent dashboard/actions."""
    return (
        user.is_authenticated
        and (
            user.role in ('parent', 'admin')
            or getattr(user, 'is_parent_account', False)
            or getattr(user, 'is_superadmin', False)
        )
    )

@bp.route('/parent/dashboard')
@login_required
def parent_dashboard():
# Local import removed

    if not _is_parent_authorized(current_user):
        abort(403)

    children = StudentProfile.query.filter(
        db.cast(StudentProfile.parent_id, db.String) == str(current_user.id)
    ).all()
    if not children and current_user.phone_number:
        clean = re.sub(r'[^0-9]', '', current_user.phone_number)
        ten_digit = clean[-10:] if len(clean) >= 10 else clean
        if ten_digit:
            phone_children = StudentProfile.query.filter(
                StudentProfile.parent_phone.ilike(f"%{ten_digit}%")
            ).all()
            if phone_children:
                children = phone_children
                for pc in phone_children:
                    if not pc.parent_id:
                        pc.parent_id = current_user.id
                db.session.commit()
    children_data = []
    for child in children:
        # DPDP Gating: structurally withhold child metrics if consent is not granted
        if not current_user.consent_granted:
            children_data.append({
                'child': child,
                'exam_labels': [],
                'exam_scores': [],
                'pending_hw': [],
                'attendance_rate': 0,
                'total_sessions': 0,
                'syllabus_pct': 0,
                'covered_topics': 0,
                'total_topics': 0,
                'ai_insight': "Please grant DPDP parental consent to view child performance metrics.",
                'fee_records': [],
                'pending_fees_count': 0,
                'interactions': [],
            })
            continue
        exams = Exam.query.filter_by(
            batch_id=child.batch_id).order_by(Exam.date).all()
        exam_labels = [e.name for e in exams]
        exam_scores = []
        for e in exams:
            sc = Score.query.filter_by(
                exam_id=e.id, student_id=child.id).first()
            exam_scores.append(
                round(sc.marks_obtained / e.total_marks * 100, 1) if sc else None)

        pending_hw = HomeworkStatus.query.filter_by(
            student_id=child.id, is_completed=False).all()
        pending_titles = []
        for hs in pending_hw:
            hw = db.session.get(Homework, hs.homework_id)
            if hw:
                pending_titles.append(
                    {'title': hw.title, 'due': hw.due_date.strftime('%d %b')})

        total_sessions = ClassSession.query.filter_by(
            batch_id=child.batch_id).count()
        present_count = Attendance.query.filter_by(
            student_id=child.id, is_present=True).count()
        attendance_rate = round(
            present_count / total_sessions * 100) if total_sessions else None

        cc = child.batch.course_class if child.batch else None
        if cc:
            total_topics = len(cc.topics)
            covered_topics = sum(1 for t in cc.topics if t.is_completed)
            syllabus_pct = round(
                covered_topics / total_topics * 100) if total_topics else 0
        else:
            total_topics = 0
            covered_topics = 0
            syllabus_pct = 0

        # AI narrative for the parent
        _cache_key = f'ai_narrative_{child.id}'
        cached = session.get(_cache_key)
        prompt = f"Write a brief 1-sentence AI performance analysis for student {child.name}. Syllabus covered: {syllabus_pct}%. Attendance: {attendance_rate if attendance_rate else 0}%."
        ai_narrative = f"{child.name} is making steady progress."

        if cached:
            ai_narrative = cached
        elif getattr(child, 'has_deep_insight', False):
            # SEC-M5: the AI narrative is the paid "Deep AI insight"; free
            # dashboards no longer make an AI call on every visit.
            try:
                ai_narrative = call_gemini(current_user, prompt)
                session[_cache_key] = ai_narrative
            except (AIUnavailableError, AIResponseError):
                pass
            except Exception as e:
                current_app.logger.warning(f"Gemini insight unavailable in parent dashboard: {e}")

        # Fetch fee information
        fee_records = FeeLedger.query.filter_by(student_id=child.id).order_by(FeeLedger.created_at.desc()).all()
        pending_fees_count = sum(1 for f in fee_records if f.status != 'confirmed')

        # Fetch parent interactions
        interactions = ParentInteraction.query.filter_by(student_id=child.id).order_by(ParentInteraction.created_at.desc()).all()

        children_data.append({
            'child': child,
            'exam_labels': exam_labels,
            'exam_scores': exam_scores,
            'pending_hw': pending_titles,
            'attendance_rate': attendance_rate,
            'total_sessions': total_sessions,
            'syllabus_pct': syllabus_pct,
            'covered_topics': covered_topics,
            'total_topics': total_topics,
            'ai_insight': ai_narrative,
            'fee_records': fee_records,
            'pending_fees_count': pending_fees_count,
            'interactions': interactions,
        })

    return render_template('parent_dashboard.html', children_data=children_data)

@bp.route('/parent/unlock-insight/<int:student_id>', methods=['POST'])
@login_required
def unlock_insight(student_id):
    # SEC-M4: the Deep AI insight is a paid feature (Rs 99). Unlocking it now
    # goes through checkout; payment.fulfill_order switches it on once paid.
    child = StudentProfile.query.filter(
        db.cast(StudentProfile.id, db.String) == str(student_id),
        db.cast(StudentProfile.parent_id, db.String) == str(current_user.id)
    ).first()
    if not child:
        abort(404)
    if child.has_deep_insight:
        return redirect(url_for('parent.parent_dashboard'))
    return redirect(url_for('payment.checkout', payment_type='premium_insight', item_id=child.id))


@bp.route('/parent/student/<int:student_id>/interact', methods=['POST'])
@login_required
@limiter.limit("10 per minute; 50 per hour")
def parent_interact(student_id):
    if not _is_parent_authorized(current_user):
        abort(403)

    child = StudentProfile.query.filter(
        db.cast(StudentProfile.id, db.String) == str(student_id),
        db.cast(StudentProfile.parent_id, db.String) == str(current_user.id)
    ).first()
    if not child:
        abort(404)

    category = request.form.get('category', 'general').strip()
    message = request.form.get('message', '').strip()

    if not message:
        flash('Message cannot be empty.', 'error')
        return redirect(url_for('parent.parent_dashboard'))

    teacher = child.batch.course_class.tutor if (child.batch and child.batch.course_class) else None
    if not teacher:
        flash('No class instructor linked to this student.', 'error')
        return redirect(url_for('parent.parent_dashboard'))

    interaction = ParentInteraction(
        student_id=child.id,
        parent_id=current_user.id,
        teacher_id=teacher.id,
        category=category,
        message=message,
        is_resolved=False
    )
    db.session.add(interaction)
    safe_commit('Your message has been sent to the instructor successfully!')
    return redirect(url_for('parent.parent_dashboard'))

@bp.route('/api/parent/radar-data')
@login_required
def parent_radar_data():
# Local import removed
    if not _is_parent_authorized(current_user):
        return jsonify({"error": "Unauthorized"}), 403
    if not getattr(current_user, 'consent_granted', False):
        return jsonify({"error": "DPDP parental consent required"}), 403
    student_id = request.args.get('student_id', type=int)
    if not student_id:
        return jsonify({"error": "student_id required"}), 400
    child = StudentProfile.query.filter(
        db.cast(StudentProfile.id, db.String) == str(student_id),
        (
            (db.cast(StudentProfile.parent_id, db.String) == str(current_user.id)) |
            (StudentProfile.parent_phone.ilike(f"%{current_user.phone_number[-10:]}%") if current_user.phone_number else False)
        )
    ).first()
    if not child:
        return jsonify({"error": "Not found"}), 404
    exams = Exam.query.filter_by(
        batch_id=child.batch_id).order_by(Exam.date).all()
    labels = []
    scores = []
    for e in exams:
        sc = Score.query.filter_by(exam_id=e.id, student_id=child.id).first()
        labels.append(e.name)
        scores.append(round(sc.marks_obtained /
                      e.total_marks * 100, 1) if sc else None)
    return jsonify({"labels": labels, "scores": scores})


@bp.route('/api/parent/student/<int:student_id>/avatar', methods=['POST'])
@login_required
def parent_update_child_avatar(student_id):
    if not _is_parent_authorized(current_user):
        return jsonify({"error": "Unauthorized"}), 403

    child = StudentProfile.query.filter(
        db.cast(StudentProfile.id, db.String) == str(student_id),
        (
            (db.cast(StudentProfile.parent_id, db.String) == str(current_user.id)) |
            (StudentProfile.parent_phone.ilike(f"%{current_user.phone_number[-10:]}%") if current_user.phone_number else False)
        )
    ).first()

    if not child:
        return jsonify({"error": "Student profile not found or not linked to parent"}), 404

    data = request.get_json() or {}
    avatar = data.get('avatar_emoji', '').strip()
    if not avatar:
        return jsonify({"error": "avatar_emoji is required"}), 400

    child.avatar_emoji = avatar
    if not safe_commit():
        return jsonify({"error": "Failed to update avatar."}), 500
    return jsonify({"success": True, "avatar_emoji": child.avatar_emoji}), 200

