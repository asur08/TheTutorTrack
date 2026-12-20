"""WhatsApp chat state is shared between workers (audit point 12)."""
from app.services.whatsapp_service import ParentConversationStateManager as M


def test_two_workers_see_the_same_state(app, db):
    worker_a, worker_b = M(), M()  # each gunicorn worker has its own object
    worker_a.clear()
    worker_a.set_state("+91 98765 43210", M.STATE_AWAITING_LEAVE_REASON, active_student_id=7)
    assert worker_b.get_state("919876543210") == M.STATE_AWAITING_LEAVE_REASON
    assert worker_b.get_active_student_id("919876543210") == 7

    from app.models.student import WhatsAppParentChatState
    row = db.session.get(WhatsAppParentChatState, "919876543210")
    assert row is not None and row.state == M.STATE_AWAITING_LEAVE_REASON

    worker_b.reset("919876543210")
    assert worker_a.get_state("919876543210") == M.STATE_IDLE
    assert worker_a.get_active_student_id("919876543210") == 7


def test_expired_state_goes_idle(app, db, monkeypatch):
    import sys
    ws = sys.modules[M.__module__]
    mgr = M(ttl_seconds=60)
    mgr.clear()
    mgr.set_state("919800000000", M.STATE_AWAITING_TEACHER_QUERY)
    real = ws.time.time
    monkeypatch.setattr(ws.time, "time", lambda: real() + 120)
    assert mgr.get_state("919800000000") == M.STATE_IDLE
