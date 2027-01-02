"""Regression tests for the third set of Dec 2026 security audit fixes."""

import datetime
import io
import json
import logging
import os
import pathlib
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.models.course import Batch, CourseClass
from app.models.finance import FeeLedger
from app.models.institute import InstituteJoinRequest, InstituteTeacher
from app.models.misc import ParentInteraction
from app.models.student import StudentProfile, WhatsAppOnboardingState
from app.models.user import AuditLog, User
from app.services import DataScopingService, InstituteService
from tests.test_security_main_problems import _child, _logged_in_id, _login, _user

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture()
def centre(db):
    """An institute with its owner and two instructors, one class for the first."""
    owner = _user(db, "owner@example.com")
    inst = InstituteService.create_institute("Angle", owner.id)
    one, two = _user(db, "one@example.com"), _user(db, "two@example.com")
    for t in (one, two):
        db.session.add(InstituteTeacher(institute_id=inst.id, user_id=t.id, role="instructor", is_active=True))
        t.primary_institute_id = inst.id
    db.session.commit()
    course, batch, child = _child(db, one, institute_id=inst.id, parent_phone="+919876543210")
    return SimpleNamespace(inst=inst, owner=owner, one=one, two=two, course=course, batch=batch, child=child)


def _message(db, centre, text):
    parent = _user(db, "parent@example.com", role="parent")
    msg = ParentInteraction(teacher_id=centre.one.id, student_id=centre.child.id, parent_id=parent.id,
                            category="progress_note", message=text)
    db.session.add(msg)
    db.session.commit()
    return msg


def _fee(db, course, child, **kw):
    fee = FeeLedger(class_id=course.id, student_profile_id=child.id, month_year="December 2026",
                    amount_due=500, status="unpaid", **kw)
    db.session.add(fee)
    db.session.commit()
    return fee


# --- Colleagues in an institute ----------------------------------------------

def test_a_colleague_may_look_but_not_change(centre):
    assert DataScopingService.has_resource_access(centre.two, CourseClass, centre.course.id)
    assert not DataScopingService.can_manage(centre.two, CourseClass, centre.course.id)
    assert not DataScopingService.can_manage(centre.two, StudentProfile, centre.child.id)


def test_the_teacher_and_the_institutes_owner_may_change(centre):
    assert DataScopingService.can_manage(centre.one, CourseClass, centre.course.id)
    assert DataScopingService.can_manage(centre.owner, Batch, centre.batch.id)


def test_a_coordinator_may_change_only_their_own_institute(centre, db):
    InstituteTeacher.query.filter_by(user_id=centre.two.id).update({"role": "coordinator"})
    outsider = _user(db, "outside@example.com")
    InstituteService.create_institute("Other", outsider.id)

    assert DataScopingService.can_manage(centre.two, CourseClass, centre.course.id)
    assert not DataScopingService.can_manage(outsider, CourseClass, centre.course.id)


def test_a_colleague_cannot_delete_a_class(client, centre, db):
    _login(client, centre.two)
    client.post(f"/teacher/class/delete/{centre.course.id}")
    assert db.session.get(CourseClass, centre.course.id) is not None


@pytest.mark.parametrize("url", ["/batch/delete/{batch}", "/batch/reset/{batch}", "/course/{course}/add_student",
                                 "/course/{course}/fees/raise-request", "/course/{course}/create_batch",
                                 "/course/{course}/add_topic", "/batch/{batch}/link_student_by_code"])
def test_a_colleague_is_refused_on_changing_pages(client, centre, db, url):
    centre.inst.subscription_plan = "center"
    db.session.commit()
    _login(client, centre.two)
    resp = client.post(url.format(batch=centre.batch.id, course=centre.course.id),
                data={"student_name": "Extra", "batch_name": "Extra", "topic_name": "Extra", "monthly_fee": "900"})
    assert resp.status_code == 403 or "raise-request" in url  # that page explains and goes back

    db.session.expire_all()
    assert StudentProfile.query.count() == 1
    assert Batch.query.count() == 1
    assert FeeLedger.query.count() == 0
    assert db.session.get(CourseClass, centre.course.id).monthly_fee != 900


def test_a_colleague_cannot_confirm_a_fee(client, centre, db):
    fee = _fee(db, centre.course, centre.child)
    _login(client, centre.two)
    client.post(f"/course/{centre.course.id}/fees/verify/{fee.id}", data={"action": "confirm"})
    db.session.refresh(fee)
    assert fee.status == "unpaid"


def test_a_private_class_stays_private_whatever_its_rows_say(centre, db):
    """The class decides, not an old institute stamp on a row below it."""
    _, batch, child = _child(db, centre.one, batch_institute_id=centre.inst.id, code="PRIV1234")
    assert not DataScopingService.has_resource_access(centre.two, Batch, batch.id)
    assert not DataScopingService.has_resource_access(centre.two, StudentProfile, child.id)
    assert DataScopingService.has_resource_access(centre.one, Batch, batch.id)


def test_new_rows_take_the_institute_of_their_class(client, centre, db):
    course, _, _ = _child(db, centre.one, code="PRIV1234")
    centre.inst.subscription_plan = "center"
    db.session.commit()
    _login(client, centre.one)

    client.post(f"/course/{course.id}/create_batch", data={"batch_name": "Evening"})
    batch = Batch.query.filter_by(name="Evening").one()
    client.post(f"/batch/{batch.id}/add_student", data={"student_name": "Ravi"})

    assert batch.institute_id is None
    assert StudentProfile.query.filter_by(name="Ravi").one().institute_id is None


# --- Joining an institute needs a yes ----------------------------------------

@pytest.mark.usefixtures("institutes_on")
def test_opening_an_invitation_does_not_join(client, centre, db):
    teacher = _user(db, "new@example.com")
    inv = InstituteService.invite_teacher(centre.inst.id, teacher.username, "instructor", centre.owner.id)
    _login(client, teacher)

    page = client.get(f"/institute/join/{inv.token}")
    assert page.status_code == 200 and b"Angle" in page.data
    assert InstituteTeacher.query.filter_by(user_id=teacher.id).count() == 0

    client.post(f"/institute/join/{inv.token}")
    assert InstituteTeacher.query.filter_by(user_id=teacher.id).count() == 1


def test_an_invitation_for_someone_else_shows_nothing(client, centre, db):
    inv = InstituteService.invite_teacher(centre.inst.id, "new@example.com", "instructor", centre.owner.id)
    _login(client, _user(db, "other@example.com"))
    assert b"Angle" not in client.get(f"/institute/join/{inv.token}").data


@pytest.mark.usefixtures("institutes_on")
def test_a_login_link_with_a_code_does_not_send_a_request(client, centre, db):
    _user(db, "new@example.com")
    resp = client.post(f"/login?join_code={centre.inst.join_code}",
                       data={"username": "new@example.com", "password": "Str0ng!Pass"})

    assert InstituteJoinRequest.query.count() == 0
    assert "/institute/join-code" in resp.headers["Location"]
    page = client.get(resp.headers["Location"])
    assert centre.inst.join_code.encode() in page.data and b"Angle" in page.data


def _google(client, app, email, sub="g-1", **claims):
    app.config.update(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="secret")
    with patch("app.google_oauth", new_callable=MagicMock) as oauth:
        oauth.authorize_access_token.return_value = {
            "userinfo": {"email": email, "email_verified": True, "name": "Owner", "sub": sub, **claims}}
        return client.get("/auth/google/callback")


@pytest.mark.usefixtures("institutes_on")
def test_a_google_link_with_a_code_does_not_send_a_request(client, app, centre, db):
    _user(db, "new@gmail.com")
    with client.session_transaction() as sess:
        sess["oauth_join_code"] = centre.inst.join_code
    resp = _google(client, app, "new@gmail.com")

    assert InstituteJoinRequest.query.count() == 0
    assert "/institute/join-code" in resp.headers["Location"]


def test_verifying_an_email_does_not_join(client, centre, db):
    teacher = _user(db, "new@example.com", is_verified=False, otp_code="123456",
                    otp_expiry=datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=5))
    inv = InstituteService.invite_teacher(centre.inst.id, teacher.username, "instructor", centre.owner.id)
    with client.session_transaction() as s:
        s["verify_user_id"] = teacher.id
    client.post(f"/verify/{teacher.id}?invite_token={inv.token}", data={"otp": "123456"})

    assert db.session.get(User, teacher.id).is_verified
    assert InstituteTeacher.query.filter_by(user_id=teacher.id).count() == 0


# --- Google accounts ---------------------------------------------------------

def test_a_different_google_account_with_the_same_email_is_refused(client, app, db):
    user = _user(db, "teacher@gmail.com", google_sub="g-1")
    _google(client, app, "teacher@gmail.com", sub="g-2")
    assert _logged_in_id(client) != str(user.id)


def test_a_known_google_account_works_after_an_email_change(client, app, db):
    user = _user(db, "renamed@example.com", google_sub="g-1")
    _google(client, app, "old@gmail.com", sub="g-1")
    assert _logged_in_id(client) == str(user.id)


def test_gmail_links_on_first_use(client, app, db):
    user = _user(db, "teacher@gmail.com")
    _google(client, app, "teacher@gmail.com", sub="g-7")
    assert _logged_in_id(client) == str(user.id)
    assert db.session.get(User, user.id).google_sub == "g-7"


def test_other_addresses_need_the_password_once(client, app, db):
    """Google does not run example.com, so it cannot say who owns it today."""
    user = _user(db, "teacher@example.com")
    _google(client, app, "teacher@example.com", sub="g-7")
    assert _logged_in_id(client) is None

    client.post("/login", data={"username": "teacher@example.com", "password": "Str0ng!Pass"})
    assert db.session.get(User, user.id).google_sub == "g-7"

    client.get("/logout")
    _google(client, app, "teacher@example.com", sub="g-7")
    assert _logged_in_id(client) == str(user.id)


def test_a_waiting_google_link_is_not_given_to_another_account(client, app, db):
    _user(db, "teacher@example.com")
    other = _user(db, "other@example.com")
    _google(client, app, "teacher@example.com", sub="g-7")
    client.post("/login", data={"username": "other@example.com", "password": "Str0ng!Pass"})
    assert db.session.get(User, other.id).google_sub is None


def test_a_company_google_address_is_trusted(client, app, db):
    user = _user(db, "teacher@school.example")
    _google(client, app, "teacher@school.example", sub="g-7", hd="school.example")
    assert _logged_in_id(client) == str(user.id)


# --- Admin -------------------------------------------------------------------

def test_admin_rights_can_be_removed_but_not_the_last_ones(client, db):
    boss = _user(db, "boss@example.com", is_superadmin=True)
    second = _user(db, "second@example.com", is_superadmin=True, session_token="old")
    _login(client, boss)

    client.post(f"/admin/revoke_superadmin/{second.id}")
    db.session.expire_all()
    assert not db.session.get(User, second.id).is_superadmin
    assert db.session.get(User, second.id).session_token != "old"
    assert AuditLog.query.filter_by(action="superadmin_revoked").count() == 1

    client.post(f"/admin/revoke_superadmin/{boss.id}")
    db.session.expire_all()
    assert db.session.get(User, boss.id).is_superadmin


def test_becoming_a_parent_ends_institute_rights(client, centre, db):
    _login(client, _user(db, "boss@example.com", is_superadmin=True))
    client.post(f"/admin/update_role/{centre.two.id}", data={"role": "parent"})
    db.session.expire_all()
    two = db.session.get(User, centre.two.id)
    assert (two.role, two.primary_institute_id, two.institute_admin_of) == ("parent", None, None)
    assert InstituteTeacher.query.filter_by(user_id=two.id, is_active=True).count() == 0


# --- After a teacher leaves --------------------------------------------------

def test_a_removed_teacher_loses_the_parents_messages(client, centre, db):
    msg = _message(db, centre, "Fever today")
    InstituteService.remove_teacher(centre.inst.id, centre.one.id)
    _login(client, centre.one)

    assert b"Fever today" not in client.get("/teacher/inbox").data
    assert client.post(f"/teacher/interaction/{msg.id}/reply", data={"reply": "ok"}).status_code == 403
    assert db.session.get(ParentInteraction, msg.id).teacher_id == centre.owner.id


def test_a_removed_teacher_cannot_use_the_family_links(centre, db):
    old = (centre.child.access_token, centre.child.family_access_code)
    _, _, private = _child(db, centre.one, code="PRIV1234")
    InstituteService.remove_teacher(centre.inst.id, centre.one.id)

    child = db.session.get(StudentProfile, centre.child.id)
    assert child.access_token != old[0] and child.family_access_code != old[1]
    assert db.session.get(StudentProfile, private.id).family_access_code == "PRIV1234"


def test_a_teacher_can_make_a_new_family_link(client, centre, db):
    old = centre.child.access_token
    _login(client, centre.one)
    client.post(f"/student/{centre.child.id}/new_family_link")
    db.session.expire_all()
    assert db.session.get(StudentProfile, centre.child.id).access_token != old
    assert client.get(f"/portal/p/{old}").status_code == 404


def test_a_colleague_cannot_make_a_new_family_link(client, centre, db):
    old = centre.child.access_token
    _login(client, centre.two)
    assert client.post(f"/student/{centre.child.id}/new_family_link").status_code == 403
    db.session.expire_all()
    assert db.session.get(StudentProfile, centre.child.id).access_token == old


# --- Family page and codes ---------------------------------------------------

def test_the_short_family_code_does_not_open_the_page(client, centre):
    assert client.get("/portal/p/ABCD1234").status_code == 404
    assert client.get(f"/portal/p/{centre.child.access_token}").status_code == 200


def test_a_child_without_a_link_gets_a_long_one(centre, db):
    from services.family_access import portal_token
    centre.child.access_token = None
    db.session.commit()
    assert len(portal_token(centre.child)) >= 32
    db.session.expire_all()
    assert db.session.get(StudentProfile, centre.child.id).access_token


def test_guessing_family_codes_is_limited_across_addresses(client, centre):
    for n in range(100):
        client.post("/api/auth/parent/request-otp", json={"code": f"ZZZZ{n:04d}"},
                    environ_base={"REMOTE_ADDR": f"10.0.0.{n}"})
    resp = client.post("/api/auth/parent/request-otp", json={"code": "ABCD1234"})
    assert resp.status_code == 429


def test_a_claim_keeps_the_students_own_account(client, centre, db):
    student = _user(db, "kid@example.com", role="student")
    centre.child.parent_id = student.id
    db.session.commit()
    parent = _user(db, "mum@example.com", role="parent")
    _login(client, parent)
    client.post("/claim-student", data={"family_access_code": "ABCD1234", "student_pin": "4321", "confirm_pin": "4321"})
    db.session.refresh(centre.child)
    assert (centre.child.parent_id, centre.child.student_user_id) == (parent.id, student.id)


def test_a_claim_does_not_push_out_another_parent(client, centre, db):
    mum = _user(db, "mum@example.com", role="parent")
    centre.child.parent_id = mum.id
    db.session.commit()
    _login(client, _user(db, "stranger@example.com", role="parent"))
    client.post("/claim-student", data={"family_access_code": "ABCD1234", "student_pin": "4321", "confirm_pin": "4321"})
    db.session.refresh(centre.child)
    assert centre.child.parent_id == mum.id


# --- WhatsApp messages cost money --------------------------------------------

@pytest.fixture()
def whatsapp():
    from app.services.whatsapp_service import WhatsAppService
    with patch.object(WhatsAppService, "send_fee_payment_reminder", return_value=True) as fee, \
            patch.object(WhatsAppService, "send_homework_extended_alert", return_value=True) as homework, \
            patch.object(WhatsAppService, "send_teacher_interaction_reply", return_value=True) as reply:
        yield SimpleNamespace(fee=fee, homework=homework, reply=reply)


@pytest.mark.parametrize("left, sent", [(0, 0), (1, 1)])
def test_fee_requests_stop_at_the_message_quota(centre, db, whatsapp, left, sent):
    from services.class_fee_service import raise_classroom_fee_request
    db.session.add(StudentProfile(name="Bina", batch_id=centre.batch.id, family_access_code="BINA1234",
                                  parent_phone="+919876500000"))
    centre.one.whatsapp_extra_credits = left
    centre.course.monthly_fee = 500
    db.session.commit()

    result = raise_classroom_fee_request(centre.course, centre.one, send_whatsapp=True)

    assert whatsapp.fee.call_count == result["notified_count"] == sent
    assert centre.one.whatsapp_extra_credits == 0


def test_a_fee_reminder_is_charged_once(client, centre, db, whatsapp):
    fee = _fee(db, centre.course, centre.child)
    centre.one.whatsapp_extra_credits = 5
    db.session.commit()
    _login(client, centre.one)
    client.post(f"/api/ledger/remind/{fee.id}")
    assert whatsapp.fee.call_count == 1
    assert db.session.get(User, centre.one.id).whatsapp_extra_credits == 4


def test_a_homework_message_needs_quota(client, centre, db, whatsapp):
    from app.models import Homework
    hw = Homework(title="Sums", batch_id=centre.batch.id, due_date=datetime.date(2026, 12, 28))
    db.session.add(hw)
    db.session.commit()
    _login(client, centre.one)
    body = {"due_date": "2099-01-01", "notify_whatsapp": True}
    client.post(f"/homework/{hw.id}/extend", json=body)
    assert whatsapp.homework.call_count == 0

    centre.one.whatsapp_extra_credits = 1
    db.session.commit()
    client.post(f"/homework/{hw.id}/extend", json=body)
    assert whatsapp.homework.call_count == 1


def test_an_inbox_reply_needs_quota(client, centre, db, whatsapp):
    msg = _message(db, centre, "Hello")
    _login(client, centre.one)
    client.post(f"/teacher/interaction/{msg.id}/reply", data={"reply": "ok"})
    assert whatsapp.reply.call_count == 0
    assert db.session.get(ParentInteraction, msg.id).reply == "ok"


def test_an_invite_does_not_take_over_a_known_parents_chat(client, centre, db):
    """A finished chat of a parent who already has a child here."""
    stranger = _user(db, "stranger@example.com", plan_type="center")
    _, batch, _ = _child(db, stranger, code="STRG1234")
    db.session.add(WhatsAppOnboardingState(phone_number="+919876543210", teacher_id=centre.one.id,
                                           batch_id=centre.batch.id, step="COMPLETED"))
    db.session.commit()
    _login(client, stranger)
    with patch("blueprints.whatsapp_api.whatsapp_service.send_parent_class_invite", return_value=True):
        resp = client.post("/api/whatsapp/invite", json={"phone_number": "+919876543210", "batch_id": batch.id})

    assert resp.status_code == 409
    assert WhatsAppOnboardingState.query.one().step == "COMPLETED"


# --- Monthly reports ---------------------------------------------------------

def test_only_one_report_run_at_a_time(centre, db):
    from services import report_dispatch as rd
    assert rd.claim_report_run(centre.one.id)
    assert not rd.claim_report_run(centre.one.id)
    assert rd.claim_report_run(centre.two.id)
    rd.release_report_run(centre.one.id)
    assert rd.claim_report_run(centre.one.id)


def test_a_stuck_report_run_is_forgotten(centre, db):
    from services import report_dispatch as rd
    rd.claim_report_run(centre.one.id)
    User.query.filter_by(id=centre.one.id).update({"reports_running_since": datetime.datetime(2026, 1, 1)})
    db.session.commit()
    assert rd.claim_report_run(centre.one.id)


def test_a_second_press_does_not_queue_another_run(client, centre, db):
    from services import report_dispatch as rd
    rd.claim_report_run(centre.one.id)
    _login(client, centre.one)
    with patch("services.report_dispatch.dispatch_monthly_reports_for") as run:
        resp = client.post("/api/v1/reports/dispatch-monthly", json={})
    assert resp.status_code == 409 and not run.called


def test_report_texts_cost_ai_credits(centre, db):
    from services import report_dispatch as rd
    with patch.object(rd, "call_gemini", return_value="Good") as ai, \
            patch.object(rd, "generate_monthly_report_pdf", return_value=None):
        rd.dispatch_monthly_reports_for(centre.one)
    assert ai.call_args.kwargs["credits"] == 1


# --- Files -------------------------------------------------------------------

EVIL = '<img src="http://169.254.169.254/x" width="1" height="1"/>'


def test_worksheet_text_is_not_read_as_markup():
    from blueprints.teacher_content.ai_tools import _build_worksheet_pdf_payload
    question = SimpleNamespace(question_type="mcq", marks_weight=1, prompt=f"{EVIL}\nPick", options=[EVIL],
                               sub_questions=None)
    case = SimpleNamespace(question_type="case_study", marks_weight=1, prompt="x < y", options=None,
                           sub_questions=[{"prompt": EVIL}])
    ai_set = SimpleNamespace(topic_name=EVIL, questions=[question, case])
    text = json.dumps(_build_worksheet_pdf_payload(ai_set, SimpleNamespace(name=EVIL), "today", 2))
    assert "<img" not in text.lower() and "&lt;img" in text.lower()
    assert "<br/>Pick" in text


def test_pdfs_never_fetch_anything():
    import utils.pdf_overlay  # noqa: F401
    from reportlab import rl_config
    from reportlab.lib.utils import open_for_read
    assert rl_config.trustedSchemes == ["data"]
    with pytest.raises(Exception):
        open_for_read("http://127.0.0.1:9/x.png")


def _pdf(pages):
    from reportlab.pdfgen.canvas import Canvas
    out = io.BytesIO()
    canvas = Canvas(out)
    for n in range(pages):
        canvas.drawString(50, 700, f"Page number {n}")
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def test_pdf_text_has_a_page_and_length_limit(tmp_path, monkeypatch):
    from utils import rag_engine
    path = tmp_path / "a.pdf"
    path.write_bytes(_pdf(6))
    assert "Page number 5" in rag_engine.extract_text_from_pdf(path)
    monkeypatch.setattr(rag_engine, "MAX_PAGES", 3)
    text = rag_engine.extract_text_from_pdf(path)
    assert "Page number 2" in text and "Page number 3" not in text
    monkeypatch.setattr(rag_engine, "MAX_CHARS", 10)
    assert len(rag_engine.extract_text_from_pdf(path)) <= 10


def test_a_slow_pdf_is_stopped(tmp_path, monkeypatch):
    from utils import rag_engine
    path = tmp_path / "a.pdf"
    path.write_bytes(_pdf(1))
    monkeypatch.setattr(rag_engine, "MAX_SECONDS", 0.001)
    assert rag_engine.extract_text_from_pdf(path) is None


@pytest.mark.parametrize("size, kept", [((300, 300), True), ((6000, 6000), False)])
def test_huge_profile_pictures_are_refused(client, db, tmp_path, monkeypatch, size, kept):
    from PIL import Image
    monkeypatch.chdir(tmp_path)
    user = _user(db, "pic@example.com", has_completed_profile_onboarding=False)
    _login(client, user)
    out = io.BytesIO()
    Image.new("1", size).save(out, "PNG")
    out.seek(0)
    client.post("/teacher/onboarding", data={"display_name": "Pic", "avatar": (out, "avatar.png")},
                content_type="multipart/form-data")
    db.session.expire_all()
    assert bool(db.session.get(User, user.id).avatar_url) is kept
    assert bool(list(tmp_path.rglob("avatar_*"))) is kept


# --- Verified phone ----------------------------------------------------------

def test_a_number_saved_during_verification_is_not_marked_verified(client, db):
    """Both requests read the row first; whichever saves last must save both facts."""
    from sqlalchemy import event
    user = _user(db, "race@example.com", phone_number="+919876500001", phone_verified=False)
    _login(client, user)
    seen = []

    @event.listens_for(db.engine, "before_cursor_execute")
    def _watch(conn, cursor, statement, *rest):
        if statement.startswith("UPDATE users") and "phone_number" in statement:
            seen.append(statement)
    try:
        client.post("/settings/update-profile", json={"phone_number": "+919876500002"})
    finally:
        event.remove(db.engine, "before_cursor_execute", _watch)
    assert seen and all("phone_verified" in s for s in seen)


def test_verification_saves_the_number_it_checked(client, db):
    from sqlalchemy import event
    from blueprints.auth import _phone_otp_hash
    user = _user(db, "race@example.com", phone_number="+919876500001", temp_phone="+919876500001",
                 phone_otp_expiry=datetime.datetime(2099, 1, 1))
    user.phone_otp_hash = _phone_otp_hash(user.id, "+919876500001", "123456")
    db.session.commit()
    _login(client, user)
    seen = []

    @event.listens_for(db.engine, "before_cursor_execute")
    def _watch(conn, cursor, statement, *rest):
        if statement.startswith("UPDATE users") and "phone_verified" in statement:
            seen.append(statement)
    try:
        assert client.post("/api/auth/teacher/verify-otp", json={"otp": "123456"}).status_code == 200
    finally:
        event.remove(db.engine, "before_cursor_execute", _watch)
    assert seen and all("phone_number" in s for s in seen)


# --- Server settings ---------------------------------------------------------

def _start(**env):
    base = {k: v for k, v in os.environ.items() if k not in (
        "FLASK_SECRET_KEY", "APP_ENV", "FLASK_ENV", "DATABASE_URL", "BASE_APP_URL", "RENDER", "HETZNER",
        "IS_PRODUCTION", "IS_PULL_REQUEST")}
    code = "import dotenv; dotenv.load_dotenv = lambda *a, **k: None\nimport app\nprint('KEY=' + app.app.config['SECRET_KEY'])"
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60,
                          env={**base, "DATABASE_URL": "sqlite://", **env})


def test_a_missing_secret_key_is_never_the_public_one():
    out = _start(APP_ENV="testing")
    key = out.stdout.split("KEY=")[-1].strip()
    assert out.returncode == 0, out.stderr[-500:]
    assert len(key) >= 32 and "dev-only" not in key


def test_the_old_public_key_is_refused():
    out = _start(APP_ENV="testing", FLASK_SECRET_KEY="dev-only-local-secret-key")
    assert out.returncode != 0 and "FLASK_SECRET_KEY" in out.stderr


def test_production_needs_its_own_address():
    out = _start(FLASK_ENV="production", FLASK_SECRET_KEY="x" * 40)
    assert out.returncode != 0 and "BASE_APP_URL" in out.stderr


def _access_log(path, query="", referer="-"):
    import gunicorn_config
    from gunicorn.config import Config
    cfg = Config()
    cfg.set("accesslog", "-")
    cfg.set("access_log_format", gunicorn_config.access_log_format)
    log = gunicorn_config.logger_class(cfg)
    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage())
    log.access_log.handlers = [handler]
    resp = SimpleNamespace(status="200 OK", sent=5, headers=[])
    environ = {"REQUEST_METHOD": "GET", "RAW_URI": path + "?" + query, "PATH_INFO": path, "QUERY_STRING": query,
               "SERVER_PROTOCOL": "HTTP/1.1", "HTTP_REFERER": referer, "REMOTE_ADDR": "1.2.3.4"}
    log.access(resp, SimpleNamespace(headers=[]), environ, datetime.timedelta(milliseconds=3))
    return lines[0]


@pytest.mark.parametrize("path", ["/portal/p/SECRET123/receipt/4", "/api/portal/parent/SECRET123", "/reset-password/SECRET123",
                                  "/auth/parent-consent/SECRET123", "/institute/join/SECRET123",
                                  "/auth/confirm-child/SECRET123", "/settings/confirm-email/SECRET123"])
def test_access_log_hides_secret_links(path):
    line = _access_log(path, "token=SECRET123", f"https://thetutortrack.com{path}?a=SECRET123")
    assert "SECRET123" not in line
    assert json.loads(line)["status"] == 200


def test_access_log_keeps_normal_paths():
    assert '"path":"/course/12"' in _access_log("/course/12")


def test_nginx_does_not_answer_for_other_names():
    conf = (ROOT / "deploy/nginx-main.conf").read_text()
    main = conf.split("server {")[1]
    assert "server_name thetutortrack.com www.thetutortrack.com;" in main
    assert "listen 443 ssl default_server;" in conf and "return 444;" in conf


# --- Automation --------------------------------------------------------------

def _flow(name):
    return (ROOT / ".github/workflows" / name).read_text()


def test_the_repair_bots_never_run_code_from_the_model():
    for script in ("ci_auto_fixer.py", "sentry_auto_fixer.py"):
        source = (ROOT / "scripts" / script).read_text()
        assert "pytest_bin" not in source and "verify_patch_locally" not in source
    for flow in ("ci-auto-fix.yml", "sentry-auto-fix.yml"):
        assert "requirements.txt" not in _flow(flow)
        assert "persist-credentials: false" in _flow(flow)


def test_previews_never_use_the_live_server():
    assert "HETZNER" not in _flow("preview.yml") and "LIGHTSAIL" not in _flow("preview.yml")


@pytest.mark.parametrize("name", ["journey.yml", "api-fuzz.yml"])
def test_code_from_forks_gets_no_secrets(name):
    assert "head_repository.full_name == github.repository" in _flow(name)


def test_live_logs_are_not_published():
    flow = _flow("post-deploy-health.yml")
    upload = flow.split("Upload log artifacts")[1].split("# ──")[0]
    assert "container_logs_raw" not in upload
    assert "Dump full raw logs" not in flow


def test_deploying_uses_the_production_environment():
    assert "environment: production" in _flow("deploy.yml")


# --- n8n ---------------------------------------------------------------------

@pytest.mark.parametrize("name", ["02_fee_notification.json", "15_plan_odoo_invoice.json"])
def test_n8n_webhooks_check_a_secret(name):
    nodes = json.loads((ROOT / "docs/n8n-workflows" / name).read_text())["nodes"]
    hook = next(n for n in nodes if n["type"].endswith(".webhook"))
    assert hook["parameters"]["authentication"] == "headerAuth"


@pytest.mark.parametrize("method", ["fire_n8n_fee_event", "fire_n8n_plan_event"])
def test_events_to_n8n_carry_the_secret(monkeypatch, method):
    from app.services.payment_service import payment_service
    monkeypatch.setenv("N8N_FEE_WEBHOOK", "https://n8n.example/x")
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", "s3cret")
    with patch("requests.post") as post:
        getattr(payment_service, method)({"event": "x"})
    assert post.call_args.kwargs["headers"] == {"X-TutorTrack-Secret": "s3cret"}


def test_the_repair_bots_write_only_in_the_code_folders(tmp_path, monkeypatch):
    from scripts import autofix_common
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git/hooks").mkdir(parents=True)
    (tmp_path / "app").mkdir()
    (tmp_path / "app/link").symlink_to(tmp_path / ".git/hooks")
    assert autofix_common.safe_path("app/x.py") == "app/x.py"
    assert autofix_common.safe_path("tests/test_x.py", tests_only=True) == "tests/test_x.py"
    for bad in (".git/hooks/pre-commit", "app/link/pre-commit", "../x.py", "/etc/passwd", ".github/workflows/a.yml",
                "wsgi.py", "", None, "tests/conftest.py"):
        assert autofix_common.safe_path(bad) is None


@pytest.mark.parametrize("line", [
    "login failed for asha.k@example.com", "call +91 98765 43210 now", "GET /portal/p/Zx9SECRETvalue HTTP",
    "otp: 482913", "[parameters: ('Asha', 'Fever today')]", "Authorization: Bearer abcd.efgh"])
def test_log_lines_lose_personal_details(line):
    from scripts.redact_logs import redact
    for word in ("asha.k", "98765", "Zx9SECRET", "482913", "Fever", "abcd.efgh"):
        assert word not in redact(line)


def test_log_lines_stay_useful():
    from scripts.redact_logs import redact
    line = 'File "/var/www/html/blueprints/auth.py", line 42, in login ValueError: bad date'
    assert redact(line) == line


def test_a_new_batch_never_lands_in_a_colleagues_class(client, centre, db):
    centre.inst.subscription_plan = "center"
    db.session.commit()
    _login(client, centre.two)
    client.post("/api/batches/create", json={
        "batch_name": "Extra", "grade": str(centre.course.grade_level), "subject": centre.course.subject})
    batch = Batch.query.filter_by(name="Extra").one()
    assert batch.course_class.user_id == centre.two.id


def test_leaving_a_class_ends_the_old_family_link(client, centre, db):
    student = _user(db, "kid@example.com", role="student", age=20, has_completed_profile_onboarding=True)
    centre.child.student_user_id = student.id
    db.session.commit()
    old = centre.child.access_token
    _login(client, student)
    client.post("/student/exit-class")
    db.session.expire_all()
    child = db.session.get(StudentProfile, centre.child.id)
    assert child.student_user_id is None and child.access_token != old


@pytest.mark.parametrize("endpoint", [
    "auth.onboarding", "teacher.raise_classroom_fees", "teacher.nudge_classroom_fee",
    "teacher.reply_to_interaction", "teacher.extend_homework"])
def test_costly_pages_have_a_limit(app, endpoint):
    from app.extensions import limiter
    from flask_limiter.util import get_qualified_name
    view = app.view_functions[endpoint]
    assert limiter.limit_manager.decorated_limits(get_qualified_name(view))


# --- Together with the 1 January updates --------------------------------------

@pytest.mark.parametrize("url", ["/topic/{topic}/move", "/topic/{topic}/unit", "/course/{course}/pick/{child}"])
def test_a_colleague_cannot_change_the_quest_map(client, centre, db, url):
    from app.models.curriculum import Topic
    from app.models.quest import TeacherPick
    topic = Topic(name="Algebra", course_id=centre.course.id)
    db.session.add(topic)
    db.session.commit()
    _login(client, centre.two)
    resp = client.post(url.format(topic=topic.id, course=centre.course.id, child=centre.child.id),
                       data={"unit_name": "Changed"})
    assert resp.status_code == 403
    db.session.expire_all()
    assert db.session.get(Topic, topic.id).unit_name is None
    assert TeacherPick.query.count() == 0


def test_a_fee_message_is_not_retried_when_the_plan_has_none_left(centre, db):
    from services import class_fee_service as fees
    with patch.object(fees, "whatsapp_service", MagicMock()) as wa, \
            patch.object(fees, "get_user_whatsapp_status", return_value={"can_send": False}), \
            patch("services.whatsapp_quota_service.get_user_whatsapp_status", return_value={"can_send": False}):
        wa.is_configured.return_value = True
        assert fees._send_fee_reminders(centre.one.id, [{"student_name": "A"}], strict=True) == 0
        assert not wa.send_fee_payment_reminder.called


def test_a_fee_message_that_fails_is_retried(centre, db):
    from services import class_fee_service as fees
    ok = {"can_send": True, "base_quota": None}
    with patch.object(fees, "whatsapp_service", MagicMock()) as wa, \
            patch.object(fees, "get_user_whatsapp_status", return_value=ok), \
            patch("services.whatsapp_quota_service.get_user_whatsapp_status", return_value=ok):
        wa.is_configured.return_value = True
        wa.send_fee_payment_reminder.return_value = False
        with pytest.raises(RuntimeError):
            fees._send_fee_reminders(centre.one.id, [{"student_name": "A"}], strict=True)


def test_the_report_lock_stays_until_the_last_part_is_sent(centre, db):
    from services import report_dispatch as rd
    rd.claim_report_run(centre.one.id)
    parts = [{"dispatched": 1, "remaining": [{"id": centre.child.id, "name": "A"}]},
             {"dispatched": 1, "remaining": []}]
    with patch.object(rd, "dispatch_monthly_reports_for", side_effect=parts), \
            patch("app.services.background.run_in_background") as queue:
        rd.dispatch_monthly_reports_in_background(centre.one.id)
        assert queue.called
        assert not rd.claim_report_run(centre.one.id)
        rd.dispatch_monthly_reports_in_background(centre.one.id)
    assert rd.claim_report_run(centre.one.id)


def _run_backup(tmp_path, db_name="live.db"):
    """Run the nightly backup with no sqlite3 program around, as on the server."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("bash", "date", "tee", "grep", "tail", "cut", "sed", "mkdir", "chmod", "cp", "gzip", "du", "ls",
                 "xargs", "rm", "hostname", "basename", "cat"):
        found = subprocess.run(["which", tool], capture_output=True, text=True).stdout.strip()
        if found:
            (bin_dir / tool).symlink_to(found)
    (bin_dir / "python3").symlink_to(sys.executable)
    return subprocess.run(
        [str(bin_dir / "bash"), str(ROOT / "deploy/db-backup.sh"), "nightly"], capture_output=True, text=True,
        env={"PATH": str(bin_dir), "APP_DIR": str(tmp_path), "BACKUP_DIR": str(tmp_path / "out"),
             "DATABASE_URL": f"sqlite:///{tmp_path}/{db_name}"})


def test_the_backup_has_data_still_in_the_write_ahead_file(tmp_path):
    import gzip
    import sqlite3
    live = sqlite3.connect(tmp_path / "live.db")
    live.execute("PRAGMA journal_mode=WAL")
    live.execute("PRAGMA wal_autocheckpoint=0")
    live.execute("CREATE TABLE users (id INTEGER)")
    live.execute("INSERT INTO users VALUES (7)")
    live.commit()
    result = _run_backup(tmp_path)
    live.close()
    assert result.returncode == 0, result.stderr
    saved = tmp_path / "saved.db"
    saved.write_bytes(gzip.decompress(next((tmp_path / "out/nightly").glob("db-*.gz")).read_bytes()))
    assert sqlite3.connect(saved).execute("SELECT id FROM users").fetchall() == [(7,)]


def test_an_empty_backup_counts_as_failed(tmp_path):
    import sqlite3
    sqlite3.connect(tmp_path / "live.db").close()
    (tmp_path / "live.db").touch()
    assert _run_backup(tmp_path).returncode != 0
