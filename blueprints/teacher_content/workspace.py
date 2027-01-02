"""
Workspace routes: syllabus topic toggle, batch workspace data.

Routes
------
POST /api/classes/<batch_id>/syllabus/toggle   toggle_syllabus_topic
GET  /api/classes/<batch_id>/workspace         get_batch_workspace
"""

from flask import current_app, jsonify, request
from flask_login import current_user, login_required

from app import Batch, DashboardBatch, StudentProfile, SyllabusTopic, db
from app.helpers import safe_commit
from app.services import DataScopingService

from . import bp


@bp.route('/api/classes/<int:batch_id>/syllabus/toggle', methods=['POST'])
@login_required
def toggle_syllabus_topic(batch_id):
    """Toggle the completed status of a syllabus topic for a specific batch."""
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        data = request.get_json() or {}
        topic_id = data.get('chapter_id')

        if not topic_id:
            return jsonify({"error": "chapter_id is required"}), 400

        batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
        # Topics belong to real batches, which are numbered separately.
        if not batch or not DataScopingService.can_manage(current_user, Batch, batch_id):
            return jsonify({"error": "Batch not found or unauthorized"}), 404

        topic = SyllabusTopic.query.filter_by(id=topic_id, batch_id=batch_id).first()
        if not topic:
            return jsonify({"error": "Topic not found for this batch"}), 404

        topic.status = 'completed' if topic.status != 'completed' else 'pending'
        if not safe_commit():
            return jsonify({"error": "Failed to update topic status"}), 500

        return jsonify({
            "success": True,
            "new_status": topic.status,
            "topic_id": topic.id,
        })

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Internal Server Error"}), 500


@bp.route('/api/classes/<int:batch_id>/workspace', methods=['GET'])
@login_required
def get_batch_workspace(batch_id):
    """Return workspace data for a batch: metadata, syllabus chapters, and student roster."""
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        dashboard_batch = DashboardBatch.query.filter_by(
            id=batch_id, teacher_id=current_user.id
        ).first()
        if not dashboard_batch:
            return jsonify({"error": "Batch not found or unauthorized"}), 404

        syllabus_topics = (
            SyllabusTopic.query
            .filter_by(batch_id=batch_id)
            .order_by(SyllabusTopic.order_index)
            .all()
        ) if DataScopingService.has_resource_access(current_user, Batch, batch_id) else []
        syllabus_data = [
            {
                "id": t.id,
                "name": t.topic_name,
                "status": 'completed' if (t.status and t.status.lower() == 'completed') else 'pending',
                "planned_hours": t.planned_hours,
                "taught_hours": t.taught_hours,
            }
            for t in syllabus_topics
        ]

        # Dashboard batches and real batches are numbered separately, so this
        # number can be another teacher's batch. Show names only if it's ours.
        students = (
            StudentProfile.query.filter_by(batch_id=batch_id).all()
            if DataScopingService.has_resource_access(current_user, Batch, batch_id) else []
        )
        roster_data = [
            {
                "id": s.id,
                "name": s.name,
                "status": 'active' if (s.account_status and s.account_status.lower() == 'active') else 'pending',
                "parent_id": s.parent_id,
            }
            for s in students
        ]

        return jsonify({
            "batch": {
                "id": dashboard_batch.id,
                "name": dashboard_batch.batch_name,
                "subject": dashboard_batch.subject,
            },
            "syllabus": syllabus_data,
            "roster": roster_data,
        })

    except Exception as e:
        current_app.logger.error(f"[WORKSPACE API ERROR] {e}", exc_info=True)
        return jsonify({"error": "Internal Server Error"}), 500
