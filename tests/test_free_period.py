"""The free period (Anand, Jan 2 2027): free until 31 March 2027 for everyone who
joins before 1 March, one month from the joining day after that, never both."""
import datetime

import pytest

from app import free_period
from app.models import User
from app.plan_limits import get_plan_config
from blueprints import payment
from services.plan_expiry import run_plan_expiry


def _ist(*parts):
    """An Indian clock time as stored in the database (UTC, no timezone)."""
    return datetime.datetime(*parts, tzinfo=free_period.IST).astimezone(datetime.UTC).replace(tzinfo=None)


@pytest.mark.parametrize("joined, last_day", [
    ((2026, 12, 1, 9, 0), (2027, 3, 31)),
    ((2027, 1, 2, 9, 0), (2027, 3, 31)),
    ((2027, 2, 28, 23, 59), (2027, 3, 31)),
    ((2027, 3, 1, 0, 0), (2027, 4, 1)),
    ((2027, 3, 15, 10, 0), (2027, 4, 15)),
    ((2027, 3, 31, 12, 0), (2027, 4, 30)),
    ((2027, 12, 20, 12, 0), (2028, 1, 20)),
    ((2028, 1, 31, 12, 0), (2028, 2, 29)),
])
def test_last_free_day(joined, last_day):
    assert free_period.free_until(_ist(*joined)) == _ist(*last_day, 23, 59, 59)


def _teacher(db, name="free", plan="starter", **extra):
    values = {"is_trial": True, "trial_started_at": datetime.datetime.utcnow(),
              "trial_ends_at": datetime.datetime.utcnow() + datetime.timedelta(days=20), "ai_credits": 10, **extra}
    user = User(username=f"{name}@example.com", password_hash="x", role="teacher", is_verified=True,
                is_approved=True, has_completed_profile_onboarding=True, plan_type=plan, **values)
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


def test_sign_up_gets_the_right_end_date(client, db, monkeypatch):
    for day, last in (((2027, 1, 5, 9, 0), (2027, 3, 31)), ((2027, 3, 15, 9, 0), (2027, 4, 15))):
        monkeypatch.setattr(free_period, "_now", lambda day=day: _ist(*day))
        ends = free_period.free_until()
        assert ends == _ist(*last, 23, 59, 59)
    monkeypatch.undo()
    resp = client.post("/signup?plan=pro_lite", json={
        "username": "fresh@example.com", "password": "Str0ng!Passw0rd#9", "role": "teacher", "display_name": "Fresh"})
    user = User.query.filter_by(username="fresh@example.com").first()
    assert user, resp.get_data(as_text=True)[:300]
    assert user.plan_type == "pro_lite"
    assert user.trial_ends_at == free_period.free_until(user.trial_started_at)


def test_free_button_changes_the_plan_without_payment_or_more_time(client, db):
    teacher = _teacher(db)
    ends = teacher.trial_ends_at
    _login(client, teacher)
    page = client.get("/app/pricing?plan=pro_lite").get_data(as_text=True)
    assert "Use Pro Lite free" in page and "Use Pro WhatsApp free" in page
    assert "subscribe('pro_lite');\n    }, 500" not in page and 'id="btn-subscribe-pro-lite"' not in page
    for plan, credits in (("pro_lite", 150), ("pro_whatsapp", 300), ("pro_lite", 300), ("pro_whatsapp", 300)):
        assert client.post("/app/plan/start-free", data={"plan": plan}).location.endswith("/billing")
        db.session.refresh(teacher)
        assert teacher.plan_type == plan and teacher.trial_ends_at == ends and teacher.is_trial
        assert teacher.ai_credits == credits  # switching back and forth earns nothing


def test_no_second_free_period(client, db, app, monkeypatch):
    teacher = _teacher(db, "over", trial_ends_at=datetime.datetime.utcnow() - datetime.timedelta(hours=1))
    _login(client, teacher)
    page = client.get("/app/pricing").get_data(as_text=True)
    assert "Use Pro Lite free" not in page and "Subscribe to Pro Lite" in page
    client.post("/app/plan/start-free", data={"plan": "pro_lite"})
    db.session.refresh(teacher)
    assert teacher.plan_type == "starter"
    monkeypatch.setattr(payment, "_authed_user", lambda: teacher)
    with app.test_request_context():
        assert payment._price_order({"notes": {"payment_type": "plan_upgrade", "plan_type": "pro_lite"}})[0] == 59900


@pytest.mark.parametrize("plan", ["center", "institute", "enterprise", "nonsense", ""])
def test_only_the_solo_plans_are_free(client, db, plan):
    teacher = _teacher(db)
    _login(client, teacher)
    client.post("/app/plan/start-free", data={"plan": plan})
    db.session.refresh(teacher)
    assert teacher.plan_type == "starter"


def test_nobody_is_charged_while_it_is_free(client, db, app, monkeypatch):
    teacher = _teacher(db)
    monkeypatch.setattr(payment, "_authed_user", lambda: teacher)
    with app.test_request_context(), pytest.raises(payment.OrderRejected):
        payment._price_order({"notes": {"payment_type": "plan_upgrade", "plan_type": "pro_lite"}})
    _login(client, teacher)
    assert client.post("/payment/api/create-subscription", json={"plan_type": "pro_lite"}).status_code == 400


def test_plan_drops_to_starter_when_free_time_ends(db):
    teacher = _teacher(db, plan="pro_whatsapp")
    assert get_plan_config(teacher)["id"] == "pro_whatsapp"
    teacher.trial_ends_at = datetime.datetime.utcnow() - datetime.timedelta(minutes=1)
    assert get_plan_config(teacher)["id"] == "starter"


def test_expiry_job_leaves_free_teachers_alone(db):
    teacher = _teacher(db, plan="pro_lite", paid_until=datetime.datetime.utcnow() - datetime.timedelta(days=5))
    run_plan_expiry()
    db.session.refresh(teacher)
    assert teacher.plan_type == "pro_lite"


def test_pages_say_what_the_rule_is(client, monkeypatch):
    monkeypatch.setattr(free_period, "_now", lambda: _ist(2027, 1, 5, 9, 0))
    for path in ("/", "/pricing", "/signup?role=teacher&plan=pro_lite", "/refund"):
        assert "ree until 31 March 2027" in client.get(path).get_data(as_text=True), path
    monkeypatch.setattr(free_period, "_now", lambda: _ist(2027, 3, 15, 9, 0))
    pricing = client.get("/pricing").get_data(as_text=True)
    assert "First month free" in pricing and "31 March" not in pricing
    for path in ("/", "/pricing", "/refund", "/terms", "/signup?role=teacher&plan=pro_lite"):
        assert "30-day free trial" not in client.get(path).get_data(as_text=True).lower(), path
    assert "/signup?role=teacher&amp;plan=pro_lite" in pricing


def test_migration_moves_existing_teachers_only(tmp_path):
    import importlib.util
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    spec = importlib.util.spec_from_file_location("m0036", "migrations/versions/0036_free_until_31_march.py")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    jan, apr, end = datetime.datetime(2027, 1, 20), datetime.datetime(2027, 4, 15), migration.FREE_UNTIL
    assert end == free_period.LAUNCH_FREE_UNTIL
    rows = [("teacher", True, jan, jan, end), ("teacher", None, None, None, end), ("teacher", False, jan, jan, jan),
            ("student", True, None, jan, None), ("teacher", True, apr, jan, apr),
            ("teacher", True, jan, datetime.datetime(2027, 3, 2), jan)]
    with sa.create_engine("sqlite://").connect() as conn:
        users = sa.Table("users", sa.MetaData(), sa.Column("id", sa.Integer, primary_key=True),
                         sa.Column("role", sa.String), sa.Column("is_trial", sa.Boolean),
                         sa.Column("trial_ends_at", sa.DateTime), sa.Column("created_at", sa.DateTime))
        users.create(conn)
        for role, trial, ends, created, _ in rows:
            conn.execute(users.insert().values(role=role, is_trial=trial, trial_ends_at=ends, created_at=created))
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        got = [r.trial_ends_at for r in conn.execute(sa.select(users).order_by(users.c.id))]
    assert got == [r[-1] for r in rows]
