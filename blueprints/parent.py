"""
Parent blueprint: dashboard, student progress monitoring, AI insights.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, abort, current_app
)
from flask_login import login_required, current_user

import logging

from app import Exam, FeeLedger, Homework, HomeworkStatus, Score, ParentInteraction, db
from app.helpers import safe_commit  # noqa: E402
from app.extensions import limiter
from app.utils import to_ist
from app.services.payment_service import payment_service
from services.ai_service import call_gemini, AIUnavailableError, AIResponseError

from services.family_access import attendance_summary, child_of, children_of, family_fees, portal_token

bp = Blueprint('parent', __name__)
logger = logging.getLogger(__name__)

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

def _quest_card(child):
    try:
        from blueprints.quest import parent_card
        return parent_card(child, current_user)
    except Exception as exc:  # noqa: BLE001 - the quest card must never break the page
        db.session.rollback()
        logger.warning("Quest card failed for child %s: %s", child.id, exc)
        return None


@bp.route('/parent/dashboard')
@login_required
def parent_dashboard():

    if not _is_parent_authorized(current_user):
        abort(403)

    # Linked children, plus those whose parent phone is this account's
    # verified phone. An unverified number gives nothing (services/family_access).
    children = children_of(current_user)
    not_linked_yet = [c for c in children if not c.parent_id]
    if not_linked_yet:
        for c in not_linked_yet:
            c.parent_id = current_user.id
        safe_commit()
        children = children_of(current_user)
    children_data = []
    for child in children:
        # DPDP Gating: structurally withhold child metrics if consent is not granted
        if not current_user.consent_granted:
            children_data.append({
                'child': child,
                'exam_labels': [],
                'exam_scores': [],
                'pending_hw': [],
                'attendance': {'present': 0, 'total': 0, 'rate': None},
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
        scores_by_exam = {
            sc.exam_id: sc for sc in Score.query.filter_by(student_id=child.id).all()
        }
        for e in exams:
            sc = scores_by_exam.get(e.id)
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

        # AI summary: shown from a one-day cache if there is one; otherwise the
        # page loads first and the browser fetches the summary afterwards from
        # parent.child_insight (audit point 11). Only for the paid Deep AI insight.
        ai_narrative = _cached_insight(child.id)

        # Fetch fee information
        fee_records = family_fees(FeeLedger.belongs_to_profile(child))
        pending_fees_count = sum(1 for f in fee_records if f.status == 'unpaid')

        # Fetch parent interactions
        interactions = ParentInteraction.query.filter_by(student_id=child.id).order_by(ParentInteraction.created_at.desc()).all()

        children_data.append({
            'child': child,
            'portal_token': portal_token(child),
            'exam_labels': exam_labels,
            'exam_scores': exam_scores,
            'pending_hw': pending_titles,
            'attendance': attendance_summary(child),
            'syllabus_pct': syllabus_pct,
            'covered_topics': covered_topics,
            'total_topics': total_topics,
            'ai_insight': ai_narrative,
            'fee_records': fee_records,
            'pending_fees_count': pending_fees_count,
            'interactions': interactions,
            'quest': _quest_card(child),
        })

    return render_template(
        'parent_dashboard.html',
        children_data=children_data,
        phone_unverified=bool(current_user.phone_number) and not current_user.phone_verified,
        card_payments=payment_service.is_configured,
        to_ist=to_ist,
    )

_INSIGHT_TTL_SECONDS = 24 * 60 * 60


def _insight_cache_key(child_id):
    return f'ai_narrative_{child_id}'


def _cached_insight(child_id):
    """The child's AI summary if this parent's session got one in the last day."""
    import time
    entry = session.get(_insight_cache_key(child_id))
    if isinstance(entry, dict) and time.time() - entry.get('ts', 0) < _INSIGHT_TTL_SECONDS:
        return entry.get('text')
    return None


@bp.route('/parent/insight/<int:student_id>')
@login_required
@limiter.limit("30 per hour")
def child_insight(student_id):
    """Return the paid Deep AI summary for one child as JSON. The dashboard
    calls this after it has drawn, so a slow AI call never holds up the page."""
    import time
    if not _is_parent_authorized(current_user) or not current_user.consent_granted:
        return jsonify({'error': 'Not allowed'}), 403
    child = child_of(current_user, student_id)
    if not child:
        return jsonify({'error': 'Not found'}), 404
    if not getattr(child, 'has_deep_insight', False):
        return jsonify({'error': 'Deep AI insight is not unlocked'}), 402

    cached = _cached_insight(child.id)
    if cached:
        return jsonify({'insight': cached, 'cached': True})

    rate = attendance_summary(child)['rate']
    attendance_text = f"{rate}%" if rate is not None else "not recorded yet"
    cc = child.batch.course_class if child.batch else None
    total_topics = len(cc.topics) if cc else 0
    covered = sum(1 for t in cc.topics if t.is_completed) if cc else 0
    syllabus_pct = round(covered / total_topics * 100) if total_topics else 0

    prompt = (
        f"Write a brief 1-sentence AI performance analysis for student {child.name}. "
        f"Syllabus covered: {syllabus_pct}%. Attendance: {attendance_text}."
    )
    text = f"{child.name} is making steady progress."
    try:
        text = call_gemini(current_user, prompt)
        session[_insight_cache_key(child.id)] = {'text': text, 'ts': time.time()}
    except (AIUnavailableError, AIResponseError):
        pass
    except Exception as e:  # noqa: BLE001
        current_app.logger.warning(f"Gemini insight unavailable in parent dashboard: {e}")
    return jsonify({'insight': text, 'cached': False})


@bp.route('/parent/unlock-insight/<int:student_id>', methods=['POST'])
@login_required
def unlock_insight(student_id):
    # SEC-M4: the Deep AI insight is a paid feature (Rs 99). Unlocking it now
    # goes through checkout; payment.fulfill_order switches it on once paid.
    child = child_of(current_user, student_id)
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

    child = child_of(current_user, student_id)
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
    if not _is_parent_authorized(current_user):
        return jsonify({"error": "Unauthorized"}), 403
    if not getattr(current_user, 'consent_granted', False):
        return jsonify({"error": "DPDP parental consent required"}), 403
    student_id = request.args.get('student_id', type=int)
    if not student_id:
        return jsonify({"error": "student_id required"}), 400
    child = child_of(current_user, student_id)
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

    child = child_of(current_user, student_id)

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

