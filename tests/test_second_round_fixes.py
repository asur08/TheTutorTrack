"""Tests for the second round of the improvement plan (Dec 2026): errors left
after the first round (dead buttons, repeats, safety, styles, speed)."""

import datetime

import pytest

from werkzeug.security import generate_password_hash

from app import Batch, ClassSchedule, CourseClass, Exam
from app.models.user import User


def _teacher(db, username="t@test.com", **extra):
    user = User(username=username, password_hash=generate_password_hash("pass1234word"),
                role="teacher", is_verified=True, is_approved=True, **extra)
    db.session.add(user)
    db.session.flush()
    return user


def _class(db, teacher):
    course = CourseClass(grade_level=9, subject="Physics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()
    batch = Batch(name="Evening", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()
    return course, batch


def _login_as(client, user):
    from flask import g

    g.pop("_login_user", None)
    with client.session_transaction() as sess:
        sess.clear()
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True


def test_weekly_class_repeats_and_clashes_are_caught(client, db):
    teacher = _teacher(db)
    _, batch = _class(db, teacher)
    _login_as(client, teacher)
    day = (datetime.date.today() + datetime.timedelta(days=2)).isoformat()
    resp = client.post("/api/schedule/create", json={
        "batch_id": batch.id, "title": "Physics", "is_recurring": True,
        "start_time": f"{day}T17:00", "end_time": f"{day}T18:00",
    })
    assert resp.status_code == 201, resp.get_json()
    rows = ClassSchedule.query.filter_by(batch_id=batch.id).order_by(ClassSchedule.start_time).all()
    assert len(rows) == 12
    assert rows[1].start_time - rows[0].start_time == datetime.timedelta(weeks=1)
    assert len({r.recurrence_pattern["group"] for r in rows}) == 1

    # A one-off class three weeks later at the same time clashes.
    later = (datetime.date.today() + datetime.timedelta(days=23)).isoformat()
    resp = client.post("/api/schedule/create", json={
        "batch_id": batch.id, "title": "Extra",
        "start_time": f"{later}T17:30", "end_time": f"{later}T18:30",
    })
    assert resp.status_code == 409


def test_single_ai_draft_endpoint_exists_and_checks_access(client, db, monkeypatch):
    teacher = _teacher(db, "t2@test.com", ai_credits=5)
    other = _teacher(db, "t3@test.com", ai_credits=5)
    _, batch = _class(db, teacher)
    exam = Exam(batch_id=batch.id, name="Unit 1", date=datetime.date(2026, 12, 1), total_marks=50)
    db.session.add(exam)
    db.session.commit()

    import services.ai_service as ai

    monkeypatch.setattr(ai, "call_gemini", lambda *a, **k: "Well done, Riya!")
    _login_as(client, other)
    resp = client.post("/api/ai/draft-single-comment", json={"exam_id": exam.id, "marks": 40, "student_name": "Riya"})
    assert resp.status_code == 404

    _login_as(client, teacher)
    resp = client.post("/api/ai/draft-single-comment", json={"exam_id": exam.id, "marks": 40, "student_name": "Riya"})
    assert resp.status_code == 200
    assert resp.get_json() == {"success": True, "comment": "Well done, Riya!"}
    resp = client.post("/api/ai/draft-single-comment", json={"exam_id": exam.id, "marks": 99})
    assert resp.status_code == 400


def test_dead_ai_panels_are_hidden(client, db):
    teacher = _teacher(db, "t4@test.com")
    course, batch = _class(db, teacher)
    _login_as(client, teacher)
    page = client.get(f"/class/{course.id}/study-lab").data
    assert b"/api/study-lab/query" in page  # script kept for later
    assert b"Powered by Gemini" not in page


def test_no_template_loads_public_package_sites():
    """B8/F4: every page uses the local copies in static/vendor."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent / 'templates'
    offenders = []
    for path in root.rglob('*.html'):
        text = path.read_text(encoding='utf-8', errors='ignore')
        for host in ('cdn.jsdelivr.net', 'unpkg.com', 'cdn.tailwindcss.com'):
            if host in text:
                offenders.append(f"{path.name}: {host}")
    assert offenders == []


def test_vendor_files_exist():
    import pathlib
    vendor = pathlib.Path(__file__).resolve().parent.parent / 'static' / 'vendor'
    for name in ('motion-11.11.13.esm.js', 'chart-4.4.0.umd.min.js',
                 'toastify-1.12.0.min.js', 'toastify-1.12.0.min.css',
                 'lucide-0.321.0.min.js'):
        assert (vendor / name).stat().st_size > 1000, name


def test_private_link_page_hidden_from_search_and_uses_shared_styles(client, db):
    """B9 + F4 + F6: the family link page is not indexed, sends only the site name as Referer,
    uses the shared style sheet, and still shows scores and attendance."""
    from app import Attendance, ClassSession, Score, StudentProfile

    teacher = _teacher(db)
    _, batch = _class(db, teacher)
    child = StudentProfile(name="Finn", family_access_code="FIN789", batch_id=batch.id,
                           access_token="second-round-token-123", account_status="active")
    db.session.add(child)
    db.session.flush()
    sess = ClassSession(batch_id=batch.id, date=datetime.date.today(), label="Lesson 1")
    exam = Exam(name="Unit test", batch_id=batch.id, total_marks=50, date=datetime.date.today())
    db.session.add_all([sess, exam])
    db.session.flush()
    db.session.add_all([
        Attendance(student_id=child.id, session_id=sess.id, is_present=True),
        Score(exam_id=exam.id, student_id=child.id, marks_obtained=40),
    ])
    db.session.commit()

    resp = client.get("/portal/p/second-round-token-123")
    assert resp.status_code == 200
    assert "noindex" in resp.headers.get("X-Robots-Tag", "")
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    html = resp.get_data(as_text=True)
    assert "css/main.css" in html and "cdn.tailwindcss.com" not in html
    assert "40/50 (80%)" in html

    api = client.get("/api/portal/parent/second-round-token-123").get_json()
    assert api["attendance_logs"][0]["status"] == "Present"
    assert api["test_roadmap"][0]["score_pct"] == 80.0


def test_batch_ai_drafts_stop_at_time_budget_and_continue(client, db, monkeypatch):
    """B5: drafts are saved one by one; a second press drafts only the rest;
    Regenerate starts again for everyone."""
    from app import Score, StudentProfile
    import blueprints.teacher_content.exams as exams_mod
    import services.ai_service as ai

    teacher = _teacher(db, ai_credits=50)
    _, batch = _class(db, teacher)
    exam = Exam(name="Unit 2", batch_id=batch.id, total_marks=50, date=datetime.date.today())
    db.session.add(exam)
    db.session.flush()
    kids = [StudentProfile(name=f"Kid {i}", batch_id=batch.id, account_status="active",
                           family_access_code=f"KID00{i}") for i in range(3)]
    db.session.add_all(kids)
    db.session.flush()
    db.session.add_all([Score(exam_id=exam.id, student_id=k.id, marks_obtained=30 + i)
                        for i, k in enumerate(kids)])
    db.session.commit()
    _login_as(client, teacher)

    import time
    clock = [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    calls = []
    slow_once = [True]

    def fake_gemini(user, prompt, **kw):
        assert kw.get("deadline") == clock[0] + exams_mod.DRAFT_TIME_BUDGET_SECONDS
        calls.append(prompt)
        if len(calls) == 2 and slow_once and slow_once.pop():
            # The second student's message is slow: the time budget runs out.
            clock[0] += 1000
            raise ai.AIResponseError("slow")
        return f"Draft {len(calls)}"

    monkeypatch.setattr(ai, "call_gemini", fake_gemini)
    url = f"/batch/{batch.id}/grade/{exam.id}/draft"
    client.post(url)
    done = [s for s in Score.query.filter_by(exam_id=exam.id) if s.drafted_message]
    assert len(done) == 1  # first saved, second failed, budget then spent

    calls.clear()
    client.post(url)
    assert len(calls) == 2  # only the two without a draft were asked for
    assert all(s.drafted_message for s in Score.query.filter_by(exam_id=exam.id))

    page = client.get(f"/batch/{batch.id}/grade/{exam.id}").get_data(as_text=True)
    assert "Draft the rest (" not in page

    calls.clear()
    client.post(url, data={"redo": "1"})
    assert len(calls) == 3  # all three drafted again


# --- B4: saved background jobs -------------------------------------------

class _FakeWhatsApp:
    def __init__(self, results):
        self.results = list(results)
        self.sent = []

    def is_configured(self):
        return True

    def send_fee_payment_reminder(self, **kw):
        self.sent.append(kw["student_name"])
        return self.results.pop(0) if self.results else True


def _reminder(name):
    return {"to_number": "919800000000", "parent_name": f"Parent of {name}",
            "student_name": name, "amount": "1500", "month_year": "Dec 2026",
            "upi_pay_link": ""}


def test_saved_jobs_one_per_message_and_retried(app, db, monkeypatch):
    import datetime as dt

    import app.services.background as bg
    import services.class_fee_service as fees
    from app.models import BackgroundJob

    fake = _FakeWhatsApp([True, False])  # Asha works, Ben fails once
    monkeypatch.setattr(fees, "whatsapp_service", fake)
    submitted = []

    class _Pool:
        def submit(self, fn, app_obj, f, args, kwargs, job_id):
            submitted.append(job_id)

    app.config["BACKGROUND_JOBS_THREADED"] = True
    monkeypatch.setattr(bg, "_get_executor", lambda: _Pool())
    try:
        with app.test_request_context():
            assert bg.run_each_in_background(
                fees._send_fee_reminders, [_reminder("Asha"), _reminder("Ben")]) is True
    finally:
        app.config.pop("BACKGROUND_JOBS_THREADED", None)

    jobs = BackgroundJob.query.order_by(BackgroundJob.id).all()
    assert [j.func for j in jobs] == ["services.class_fee_service:_send_fee_reminders"] * 2
    assert jobs[0].args["kwargs"] == {"strict": True}
    assert len(submitted) == 2

    # The worker threads run the saved jobs.
    assert bg.run_saved_job(submitted[0]) is True
    assert bg.run_saved_job(submitted[1]) is False
    db.session.expire_all()
    asha, ben = BackgroundJob.query.order_by(BackgroundJob.id).all()
    assert asha.status == "done"
    assert ben.status == "retry" and ben.attempts == 1 and "did not accept" in ben.last_error

    # Not due yet: nothing happens.
    assert bg.process_due_jobs()["ran"] == 0
    # Five minutes later the retry sends only Ben's message.
    ben.run_after = dt.datetime.utcnow() - dt.timedelta(seconds=1)
    db.session.commit()
    counts = bg.process_due_jobs()
    assert counts == {"ran": 1, "succeeded": 1, "failed_for_good": 0}
    assert fake.sent == ["Asha", "Ben", "Ben"]
    db.session.expire_all()
    assert db.session.get(BackgroundJob, ben.id).status == "done"


def test_saved_job_lost_to_restart_is_run_and_gives_up_after_three(app, db, monkeypatch):
    import datetime as dt

    import app.services.background as bg
    import services.class_fee_service as fees
    from app.models import BackgroundJob

    fake = _FakeWhatsApp([False, False, False])
    monkeypatch.setattr(fees, "whatsapp_service", fake)
    job_id = bg.save_job(fees._send_fee_reminders, ([_reminder("Cara")],), {"strict": True})
    job = db.session.get(BackgroundJob, job_id)
    # A restart killed the worker before it started: still pending later.
    job.updated_at = dt.datetime.utcnow() - dt.timedelta(minutes=11)
    db.session.commit()

    for _ in range(3):
        bg.process_due_jobs()
        job = db.session.get(BackgroundJob, job_id)
        db.session.refresh(job)
        if job.status == "retry":
            job.run_after = dt.datetime.utcnow() - dt.timedelta(seconds=1)
            db.session.commit()
    assert job.status == "failed" and job.attempts == 3
    assert fake.sent == ["Cara"] * 3
    assert bg.failed_job_count() == 1
    # Failed for good: never tried again.
    assert bg.process_due_jobs()["ran"] == 0


def test_saved_jobs_refuse_outside_functions(app, db):
    import app.services.background as bg

    assert bg.save_job(print, ("x",)) is None
    with pytest.raises(ValueError):
        bg._resolve("os:system")


def test_whatsapp_off_is_not_a_failure(app, db, monkeypatch):
    import services.class_fee_service as fees

    class _Off(_FakeWhatsApp):
        def is_configured(self):
            return False

    off = _Off([])
    monkeypatch.setattr(fees, "whatsapp_service", off)
    assert fees._send_fee_reminders([_reminder("Dev")], strict=True) == 0
    assert off.sent == []


def test_phone_bar_per_role_with_menu_and_highlight(client, db):
    """E3: teachers reach classes from the phone bar, the current page is
    marked, Menu opens the side menu, and the side menu has a close button."""
    teacher = _teacher(db)
    _login_as(client, teacher)
    resp = client.get("/dashboard", follow_redirects=True)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    nav = html[html.index('aria-label="Main"'):]
    nav = nav[:nav.index("</nav>")]
    for label in ("Home", "Classes", "Fees", "Inbox", "Menu"):
        assert f">{label}</span>" in nav
    assert "Logout" not in nav
    assert 'aria-current="page"' in nav  # Home is marked on the dashboard
    assert 'class="lg:hidden fixed bottom-0' in nav  # tablets get the bar too
    assert 'id="btn-close-sidebar"' in html


def test_home_screen_app_setup(client):
    """E8: the offline helper covers the whole site, the offline page
    exists, and the home-screen settings open each person's own dashboard."""
    import json
    import pathlib

    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "javascript" in sw.headers["Content-Type"]
    assert sw.headers.get("Service-Worker-Allowed") == "/"
    assert "/offline" in sw.get_data(as_text=True)

    off = client.get("/offline")
    assert off.status_code == 200 and "offline" in off.get_data(as_text=True).lower()

    manifest = json.loads((pathlib.Path(__file__).resolve().parent.parent
                           / "static" / "manifest.json").read_text())
    assert manifest["start_url"] == "/dashboard"
    assert manifest["name"] == "The Tutor Track"
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes


def test_friendly_error_pages(client, db, app):
    """E10: a missing page and a timed-out form show the site's own page."""
    resp = client.get("/this-page-does-not-exist")
    assert resp.status_code == 404
    html = resp.get_data(as_text=True)
    assert "find that page" in html and "Back to home" in html

    api = client.get("/api/this-does-not-exist")
    assert api.status_code == 404 and api.is_json

    app.config["WTF_CSRF_ENABLED"] = True
    try:
        resp = client.post("/login", data={"username": "x", "password": "y"})
    finally:
        app.config["WTF_CSRF_ENABLED"] = False
    assert resp.status_code == 400
    html = resp.get_data(as_text=True)
    assert "This page timed out" in html and "CSRF" not in html


def test_phone_last10_kept_in_step_and_used_for_sign_in(client, db):
    """F7: the stored last 10 digits follow the phone number, and signing in
    with a phone number finds the account through them."""
    from app import StudentProfile

    teacher = _teacher(db, username="phone-teacher@test.com", phone_number="+91 98470-12345")
    assert teacher.phone_last10 == "9847012345"
    teacher.phone_number = "919000011111"
    db.session.commit()
    assert teacher.phone_last10 == "9000011111"

    _, batch = _class(db, teacher)
    child = StudentProfile(name="Zoe", batch_id=batch.id, family_access_code="ZOE001",
                           parent_phone="09876543210", account_status="active")
    db.session.add(child)
    db.session.commit()
    assert child.parent_phone_last10 == "9876543210"
    assert StudentProfile.query.filter_by(parent_phone_last10="9876543210").one() is child

    resp = client.post("/login", data={"username": "9000011111", "password": "pass1234word"})
    assert resp.status_code in (302, 303)
    assert "/login" not in resp.headers.get("Location", "")


def test_homework_page_loads_with_batch_names(client, db):
    """F6: the homework list preloads each batch."""
    from app import Homework

    teacher = _teacher(db)
    _, batch = _class(db, teacher)
    db.session.add(Homework(title="Ch 3 sums", batch_id=batch.id,
                            due_date=datetime.date.today()))
    db.session.commit()
    _login_as(client, teacher)
    resp = client.get("/homework")
    assert resp.status_code == 200
    assert "Ch 3 sums" in resp.get_data(as_text=True)


def test_one_ai_credit_price_everywhere(client, db):
    """C6 decision (Dec 24): 100 AI credits for Rs 149 is the only pack; the
    payment code, the pricing page and the Billing page agree, and Billing
    has a real buy button."""
    import blueprints.payment as payment
    from app.plan_limits import ADDON_CONFIG, ai_credit_pack

    assert ai_credit_pack()["price_inr"] == 149 and ai_credit_pack()["credits"] == 100
    assert payment.AI_CREDIT_PACK["price_inr"] == 149
    assert payment.AI_CREDIT_PACK["credits"] == 100
    assert ADDON_CONFIG[0]["price_display"] == "₹149"

    teacher = _teacher(db)
    _login_as(client, teacher)
    with client.application.test_request_context():
        from flask_login import login_user
        login_user(teacher)
        amount, notes = payment._price_order({"notes": {"payment_type": "ai_credits_topup"}})
    assert amount == 14900 and notes["credits"] == "100"

    page = client.get("/billing").get_data(as_text=True)
    assert 'id="btn-buy-ai-credits"' in page and "Buy 100 credits (₹149)" in page
    assert "₹25" not in page


def test_class_drafts_use_one_credit_per_student(client, db, monkeypatch):
    """Dec 24 decision: a whole-class draft takes 1 AI credit per message,
    and stops cleanly when the credits run out."""
    from app import Score, StudentProfile
    from app.models.user import User
    import services.ai_service as ai

    teacher = _teacher(db, ai_credits=2)
    _, batch = _class(db, teacher)
    exam = Exam(name="Unit 3", batch_id=batch.id, total_marks=50, date=datetime.date.today())
    db.session.add(exam)
    db.session.flush()
    kids = [StudentProfile(name=f"Pupil {i}", batch_id=batch.id, account_status="active",
                           family_access_code=f"PUP00{i}") for i in range(3)]
    db.session.add_all(kids)
    db.session.flush()
    db.session.add_all([Score(exam_id=exam.id, student_id=k.id, marks_obtained=40) for k in kids])
    db.session.commit()
    _login_as(client, teacher)

    monkeypatch.setattr(ai, "_get_client", lambda: object())
    monkeypatch.setattr(ai, "_generate_with_resilience", lambda *a, **k: "Well done!")

    client.post(f"/batch/{batch.id}/grade/{exam.id}/draft")
    db.session.expire_all()
    assert db.session.get(User, teacher.id).ai_credits == 0
    drafted = [s for s in Score.query.filter_by(exam_id=exam.id) if s.drafted_message]
    assert len(drafted) == 2  # the third waits for more credits

    resp = client.post(f"/batch/{batch.id}/grade/{exam.id}/draft")
    assert resp.status_code == 302 and "upgrade" in resp.headers["Location"]
