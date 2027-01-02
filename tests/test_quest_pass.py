"""Quest Pass: yearly unlock, hero gear, practice quests, boss battles,
parent purchase, Teacher's pick and reminders. Demo data only."""
import datetime
import uuid

from werkzeug.security import generate_password_hash

from app.models.assessment import Quiz
from app.models.course import Batch, CourseClass
from app.models.curriculum import Topic
from app.models.quest import Entitlement, PassRequest, PracticeAttempt, StudentItem, TeacherPick, XpLedger
from app.models.student import StudentBadge, StudentProfile
from app.models.user import User
from services import quest_items
from services import quest_pass as qp
from services.avatar_art import avatar_svg, top_rarity

QUESTIONS = {"questions": [
    {"question": f"{n} + {n} = ?", "options": [str(n * 2), str(n * 2 + 1), str(n), "0"], "answer": str(n * 2)}
    for n in range(1, 13)
]}


def _user(db, role, name=None):
    u = User(username=name or f"{role}{uuid.uuid4().hex[:6]}@test.com", password_hash=generate_password_hash("pass1234"),
             role=role, plan_type="enterprise" if role == "teacher" else None, is_verified=True, is_approved=True,
             consent_granted=True if role == "parent" else None)
    db.session.add(u)
    db.session.flush()
    return u


def _setup(db, with_quiz=True):
    teacher = _user(db, "teacher")
    parent = _user(db, "parent")
    student_user = _user(db, "student")
    course = CourseClass(grade_level=7, subject="Maths", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()
    batch = Batch(name="Evening", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    child = StudentProfile(name="Demo Kid", batch_id=batch.id, access_token=str(uuid.uuid4()),
                           family_access_code="QP-1", parent_id=parent.id, student_user_id=student_user.id,
                           date_of_birth=datetime.date(2014, 5, 1))
    db.session.add(child)
    db.session.flush()
    topic = Topic(name="Integers", course_id=course.id, is_completed=True, unit_name="Unit 1")
    db.session.add(topic)
    db.session.flush()
    if with_quiz:
        db.session.add(Quiz(topic_id=topic.id, title="Integers quiz", content=QUESTIONS))
    db.session.commit()
    return teacher, parent, student_user, course, child, topic


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True
        if getattr(user, "session_token", None):
            sess["session_token"] = user.session_token


# ── Catalogue and art ────────────────────────────────────────────────────
def test_catalogue_is_complete():
    assert len(quest_items.ITEMS) == 24
    for slot in quest_items.SLOTS:
        assert len(quest_items.items_for_slot(slot)) == 4
    earned = quest_items.earned_from_stats({"stars": 1, "quests_done": 1, "rank_level": 2})
    assert {"helm_study_cap", "shd_slate", "arm_canvas_vest", "arm_steel_plate"} <= set(earned)
    best = quest_items.best_per_slot(earned)
    assert best["armour"] == "arm_steel_plate"


def test_avatar_svg_is_safe_and_layers_gear():
    bare = avatar_svg({}, title="Hero")
    assert bare.startswith("<svg") and 'role="img"' in bare
    full = avatar_svg({s: quest_items.items_for_slot(s)[-1] for s in quest_items.SLOTS}, skin=2, hair=3)
    assert len(full) > len(bare)
    assert top_rarity({"helmet": "helm_sun_crown", "shield": "shd_slate"}) == "legendary"
    # unknown ids and wrong slots are ignored, never drawn
    assert avatar_svg({"helmet": "<script>", "cape": "helm_comet"}) == avatar_svg({})


# ── Entitlement ──────────────────────────────────────────────────────────
def test_grant_is_idempotent_and_stacks(db):
    *_, child, _ = _setup(db)
    assert not qp.has_pass(child)
    first = qp.grant(child, order_id="order_A", amount_inr=599)
    db.session.commit()
    again = qp.grant(child, order_id="order_A", amount_inr=599)
    assert again.id == first.id and Entitlement.query.count() == 1
    qp.grant(child, order_id="order_B", amount_inr=599)
    db.session.commit()
    ends = qp.pass_ends(child)
    assert (ends - datetime.datetime.now()).days >= 729


def test_grant_resolves_parent_request(db):
    _, _, student_user, _, child, _ = _setup(db)
    qp.request_from_parent(child, student_user)
    db.session.commit()
    qp.grant(child, order_id="o1")
    db.session.commit()
    assert PassRequest.query.one().status == "bought"


def test_only_parent_or_adult_student_can_buy(db):
    _, parent, student_user, _, child, _ = _setup(db)
    stranger = _user(db, "parent")
    assert qp.can_buy_for(parent, child)
    assert not qp.can_buy_for(stranger, child)
    assert not qp.can_buy_for(student_user, child)  # under 18
    child.date_of_birth = datetime.date(2000, 1, 1)
    assert qp.can_buy_for(student_user, child)


def test_streak_shield_forgives_one_absence():
    presence = [True, True, False, True, True, True]
    assert qp.streak(presence) == 2
    assert qp.streak(presence, shield=True) == 5  # the missed class is forgiven, not counted


# ── Pages: locked without a Pass ─────────────────────────────────────────
def test_hero_page_without_pass_offers_ask_parent(client, db):
    _, _, student_user, _, child, topic = _setup(db)
    _login(client, student_user)
    page = client.get("/student/hero")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert "Ask my parent" in body and "<svg" in body
    assert "checkout" not in body  # a child never sees a payment link
    # paid parts are closed on the server, not only hidden
    assert client.get(f"/student/quest/{topic.id}").status_code == 302
    assert PracticeAttempt.query.count() == 0


def test_ask_parent_once(client, db):
    _, _, student_user, _, child, _ = _setup(db)
    _login(client, student_user)
    client.post("/student/hero/ask-parent")
    client.post("/student/hero/ask-parent")
    assert PassRequest.query.filter_by(student_profile_id=child.id, status="pending").count() == 1


def test_gear_cannot_be_worn_without_pass(client, db):
    _, _, student_user, _, child, _ = _setup(db)
    db.session.add(StudentItem(student_profile_id=child.id, item_id="helm_study_cap"))
    db.session.commit()
    _login(client, student_user)
    client.post("/student/hero/equip", data={"slot": "helmet", "item_id": "helm_study_cap"})
    assert qp.avatar_profile(child) is None or not (qp.avatar_profile(child).equipped or {})


# ── Pages: with a Pass ───────────────────────────────────────────────────
def test_practice_quest_marks_and_records(client, db):
    _, _, student_user, _, child, topic = _setup(db)
    qp.grant(child, order_id="o1")
    db.session.commit()
    _login(client, student_user)
    page = client.get(f"/student/quest/{topic.id}")
    assert page.status_code == 200
    with client.session_transaction() as sess:
        keys = sess[f"quest_{topic.id}"]
    assert len(keys) == qp.QUEST_QUESTIONS
    by_key = {q["key"]: q for q in qp.chapter_questions(topic)}
    answers = {k: by_key[k]["answer"] for k in keys}
    done = client.post(f"/student/quest/{topic.id}", data=answers)
    assert done.status_code == 200 and "5 of 5" in done.get_data(as_text=True)
    attempt = PracticeAttempt.query.one()
    assert attempt.score == 5 and attempt.passed and attempt.kind == "practice"
    assert XpLedger.query.filter_by(student_profile_id=child.id).count() == 1
    # points stop after a few quests on one chapter in a day
    for _ in range(4):
        qp.record_attempt(child, kind="practice", score=5, total=5, topic=topic)
    db.session.commit()
    assert XpLedger.query.filter_by(student_profile_id=child.id).count() == 3
    # handing in twice does not count twice
    before = PracticeAttempt.query.count()
    client.post(f"/student/quest/{topic.id}", data=answers)
    assert PracticeAttempt.query.count() == before


def test_practice_counts_toward_stars(client, db):
    _, _, student_user, _, child, topic = _setup(db)
    from services.quest_service import student_chapters
    qp.grant(child, order_id="o1")
    db.session.commit()
    qp.record_attempt(child, kind="practice", score=5, total=5, topic=topic)
    db.session.commit()
    assert student_chapters(child)[0]["stars"] == 3


def test_quest_needs_own_class_chapter(client, db):
    _, _, student_user, _, child, _ = _setup(db)
    other_teacher = _user(db, "teacher")
    other = CourseClass(grade_level=7, subject="Science", user_id=other_teacher.id)
    db.session.add(other)
    db.session.flush()
    foreign = Topic(name="Cells", course_id=other.id, is_completed=True)
    db.session.add(foreign)
    qp.grant(child, order_id="o1")
    db.session.commit()
    _login(client, student_user)
    assert client.get(f"/student/quest/{foreign.id}").status_code == 404


def test_boss_battle_win_then_locked_for_a_day(client, db):
    _, _, student_user, _, child, topic = _setup(db)
    qp.grant(child, order_id="o1")
    db.session.commit()
    _login(client, student_user)
    assert client.get("/student/boss?unit=Unit 1").status_code == 200
    with client.session_transaction() as sess:
        key = next(k for k in sess.keys() if k.startswith("boss_"))
        keys = sess[key]
    by_key = {q["key"]: q for q in qp.chapter_questions(topic)}
    client.post("/student/boss?unit=Unit 1", data={k: by_key[k]["answer"] for k in keys})
    win = PracticeAttempt.query.filter_by(kind="boss").one()
    assert win.passed and win.total == qp.BOSS_QUESTIONS
    assert client.get("/student/boss?unit=Unit 1").status_code == 302  # locked until tomorrow
    stats = qp.student_stats(child)
    assert stats["boss_wins"] == 1
    assert "helm_leaf_crest" in qp.owned_items(child, stats)


def test_gear_stays_after_pass_ends(client, db):
    _, _, student_user, _, child, topic = _setup(db)
    ent = qp.grant(child, order_id="o1")
    db.session.commit()
    qp.owned_items(child, {"stars": 3})
    ent.ends_at = datetime.datetime.now() - datetime.timedelta(days=1)
    db.session.commit()
    assert not qp.has_pass(child)
    assert "helm_study_cap" in qp.owned_items(child, {"stars": 3})
    # but nothing new is saved without a Pass
    assert "shd_slate" not in qp.owned_items(child, {"stars": 3, "quests_done": 1})


def test_equip_and_look(client, db):
    _, _, student_user, _, child, topic = _setup(db)
    qp.grant(child, order_id="o1")
    db.session.add(StudentItem(student_profile_id=child.id, item_id="helm_study_cap"))
    db.session.commit()
    _login(client, student_user)
    client.post("/student/hero/equip", data={"slot": "helmet", "item_id": "helm_study_cap"})
    client.post("/student/hero/equip", data={"slot": "helmet", "item_id": "helm_sun_crown"})  # not owned
    client.post("/student/hero/look", data={"skin": "2", "hair": "3"})
    profile = qp.avatar_profile(child)
    assert profile.equipped == {"helmet": "helm_study_cap"}
    assert (profile.skin, profile.hair) == (2, 3)


# ── Parent ───────────────────────────────────────────────────────────────
def test_sales_are_on_unless_paused(monkeypatch):
    monkeypatch.delenv("QUEST_PASS_SALES_ENABLED", raising=False)
    assert qp.sales_enabled()
    monkeypatch.setenv("QUEST_PASS_SALES_ENABLED", "false")
    assert not qp.sales_enabled()


def test_parent_sees_card_and_paused_sales(client, db, monkeypatch):
    _, parent, student_user, _, child, _ = _setup(db)
    monkeypatch.setenv("QUEST_PASS_SALES_ENABLED", "false")
    _login(client, parent)
    page = client.get("/parent/dashboard").get_data(as_text=True)
    assert "Quest Map hero" in page and "Opens soon" in page
    resp = client.post(f"/parent/quest-pass/{child.id}")
    assert resp.status_code == 302 and "checkout" not in resp.headers["Location"]


def test_parent_buy_goes_to_checkout_when_open(client, db, monkeypatch):
    _, parent, _, _, child, _ = _setup(db)
    monkeypatch.delenv("QUEST_PASS_SALES_ENABLED", raising=False)
    _login(client, parent)
    assert "Full money back within 7 days" in client.get("/parent/dashboard").get_data(as_text=True)
    resp = client.post(f"/parent/quest-pass/{child.id}")
    assert resp.status_code == 302 and f"/checkout/quest_pass/{child.id}" in resp.headers["Location"]


def test_other_parent_cannot_buy(client, db, monkeypatch):
    *_, child, _ = _setup(db)
    monkeypatch.setenv("QUEST_PASS_SALES_ENABLED", "true")
    stranger = _user(db, "parent")
    db.session.commit()
    _login(client, stranger)
    assert client.post(f"/parent/quest-pass/{child.id}").status_code == 404


def test_server_price_and_fulfilment(db, app, monkeypatch):
    from blueprints.payment import OrderRejected, _price_order, fulfill_order
    _, parent, student_user, _, child, _ = _setup(db)
    with app.test_request_context():
        from flask_login import login_user
        login_user(parent)
        monkeypatch.setenv("QUEST_PASS_SALES_ENABLED", "false")
        try:
            _price_order({"notes": {"payment_type": "quest_pass", "item_id": child.id}})
            raise AssertionError("sales should be closed")
        except OrderRejected:
            pass
        monkeypatch.setenv("QUEST_PASS_SALES_ENABLED", "true")
        amount, notes = _price_order({"notes": {"payment_type": "quest_pass", "item_id": child.id}, "amount": 1})
        assert amount == 599 * 100 and notes["user_id"] == str(parent.id)

        order = {"id": "order_QP1", "amount": amount, "notes": notes, "status": "paid"}
        from types import SimpleNamespace
        from app.services.payment_service import payment_service
        fake = SimpleNamespace(order=SimpleNamespace(fetch=lambda oid: order))
        # never reach Razorpay, whatever keys the machine has
        monkeypatch.setattr(type(payment_service), "client", property(lambda self: fake))
        monkeypatch.setattr("blueprints.payment._payment_matches_order", lambda o, p: True)
        fulfill_order("order_QP1", "pay_QP1")
        fulfill_order("order_QP1", "pay_QP1")
    assert Entitlement.query.filter_by(student_profile_id=child.id).count() == 1
    assert qp.has_pass(child)


# ── Teacher ──────────────────────────────────────────────────────────────
def test_teacher_map_and_picks_limit(client, db):
    teacher, _, _, course, child, topic = _setup(db, with_quiz=False)
    _login(client, teacher)
    assert f"/course/{course.id}/quest-map" in client.get(f"/course/{course.id}").get_data(as_text=True)
    page = client.get(f"/course/{course.id}/quest-map")
    assert page.status_code == 200 and "have no quiz yet" in page.get_data(as_text=True)
    for _ in range(4):
        client.post(f"/course/{course.id}/pick/{child.id}")
    assert TeacherPick.query.filter_by(course_id=course.id).count() == 3
    assert StudentBadge.query.filter_by(student_profile_id=child.id).count() == 1


def test_other_teacher_cannot_see_map(client, db):
    _, _, _, course, child, _ = _setup(db)
    stranger = _user(db, "teacher")
    db.session.commit()
    _login(client, stranger)
    assert client.get(f"/course/{course.id}/quest-map").status_code == 403
    assert client.post(f"/course/{course.id}/pick/{child.id}").status_code == 403


# ── Reminders ────────────────────────────────────────────────────────────
def test_reminders_once_each(db):
    _, parent, _, _, child, _ = _setup(db)
    ent = qp.grant(child, order_id="o1", paid_by=parent.id)
    ent.ends_at = datetime.datetime.now() + datetime.timedelta(days=10)
    db.session.commit()
    assert qp.run_reminders(dry_run=True) == [ent.id]
    qp.run_reminders()
    db.session.commit()
    assert ent.reminded_14 and qp.run_reminders() == []


def test_refund_is_seven_days_only(db):
    *_, child, topic = _setup(db)
    ent = qp.grant(child, order_id="o1")
    db.session.commit()
    for _ in range(5):  # playing quests doesn't take the money-back away
        qp.record_attempt(child, kind="practice", score=5, total=5, topic=topic)
    assert qp.refund_allowed(ent)
    ent.created_at = datetime.datetime.now() - datetime.timedelta(days=8)
    assert not qp.refund_allowed(ent)


def test_checkout_page_shows_seven_day_rule(client, db, monkeypatch):
    from app.services.payment_service import payment_service
    _, parent, _, _, child, _ = _setup(db)
    monkeypatch.setattr(payment_service, "create_order", lambda amount, receipt=None, notes=None: {"id": "order_demo", "amount": amount})
    _login(client, parent)
    page = client.get(f"/payment/checkout/quest_pass/{child.id}").get_data(as_text=True)
    assert "Quest Pass, one year" in page and "within 7 days" in page and "599" in page
