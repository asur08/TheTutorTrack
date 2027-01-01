"""Quest Pass: the yearly paid unlock for a student's Quest Map.

What the Pass adds (the basic map, stars, points and badges stay free):
* the hero avatar with 6 gear slots and 24 items earned by learning,
* practice quests per chapter, boss battles per unit, revision quests,
* a streak shield (one missed class in any 7 doesn't break the streak).

Money rules:
* Only a linked parent buys for a child. An adult student (18+, from the
  date of birth) may buy for themselves. A child never sees a payment screen.
* One payment gives 365 days. Renewing early adds 365 days to the current end.
* Real orders are off until QUEST_PASS_SALES_ENABLED=true is set on the server.
"""
import datetime
import json
import logging
import os
import random

from app import db
from app.models.quest import (
    AvatarProfile, Entitlement, PassRequest, PracticeAttempt, StudentItem, TeacherPick, XpLedger,
)
from services import quest_items

logger = logging.getLogger(__name__)

PRODUCT = "quest_pass"
PRICE_INR = 599          # his decision, 1 Jan 2027
PASS_DAYS = 365
REFUND_DAYS = 7          # full refund within 7 days if fewer than 3 quests done
REFUND_MAX_QUESTS = 3
BOSS_PASS_PCT = 70
BOSS_RETRY_HOURS = 24
BOSS_QUESTIONS = 10
QUEST_QUESTIONS = 5
RUSTY_DAYS = 30
XP_PER_CORRECT = 5
XP_QUESTS_PER_CHAPTER_DAY = 3
XP_BOSS_WIN = 50
XP_REVISION = 20


def _now():
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)


def sales_enabled():
    return os.environ.get("QUEST_PASS_SALES_ENABLED", "").strip().lower() in ("1", "true", "yes")


# ── Entitlement ──────────────────────────────────────────────────────────
def active_entitlement(profile):
    if not profile:
        return None
    return (
        Entitlement.query.filter(
            Entitlement.student_profile_id == profile.id,
            Entitlement.product == PRODUCT,
            Entitlement.status == "active",
            Entitlement.ends_at > _now(),
        ).order_by(Entitlement.ends_at.desc()).first()
    )


def has_pass(profile):
    return active_entitlement(profile) is not None


def pass_ends(profile):
    ent = active_entitlement(profile)
    return ent.ends_at if ent else None


def is_adult(profile):
    dob = getattr(profile, "date_of_birth", None)
    if not dob:
        return False
    today = datetime.date.today()
    years = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return years >= 18


def can_buy_for(user, profile):
    """A linked parent, or the adult student themself."""
    if not user or not profile:
        return False
    if profile.parent_id and profile.parent_id == user.id:
        return True
    return profile.student_user_id == user.id and is_adult(profile)


def grant(profile, *, order_id=None, payment_id=None, amount_inr=None, paid_by=None, days=PASS_DAYS):
    """Add a year of Quest Pass. Idempotent per order id. Returns the row."""
    if order_id:
        existing = Entitlement.query.filter_by(order_id=order_id).first()
        if existing:
            return existing
    current = active_entitlement(profile)
    start = max(_now(), current.ends_at) if current else _now()
    ent = Entitlement(
        student_profile_id=profile.id, product=PRODUCT, starts_at=_now(),
        ends_at=start + datetime.timedelta(days=days), order_id=order_id, payment_id=payment_id,
        amount_inr=amount_inr, paid_by_user_id=paid_by, status="active",
    )
    db.session.add(ent)
    for req in PassRequest.query.filter_by(student_profile_id=profile.id, status="pending"):
        req.status, req.resolved_at = "bought", _now()
    return ent


def refund_allowed(ent):
    """Full refund within REFUND_DAYS if fewer than REFUND_MAX_QUESTS quests done."""
    if not ent or ent.status != "active":
        return False
    if _now() - ent.created_at > datetime.timedelta(days=REFUND_DAYS):
        return False
    done = PracticeAttempt.query.filter(
        PracticeAttempt.student_profile_id == ent.student_profile_id,
        PracticeAttempt.created_at >= ent.created_at,
    ).count()
    return done < REFUND_MAX_QUESTS


def mark_refunded(ent):
    ent.status, ent.refunded_at = "refunded", _now()


def request_from_parent(profile, user):
    """The student's "Ask my parent". One pending request at a time."""
    pending = PassRequest.query.filter_by(student_profile_id=profile.id, status="pending").first()
    if pending:
        return pending, False
    req = PassRequest(student_profile_id=profile.id, requested_by_user_id=user.id if user else None)
    db.session.add(req)
    return req, True


def pending_request(profile):
    return PassRequest.query.filter_by(student_profile_id=profile.id, status="pending").first()


# ── Streak with shield ───────────────────────────────────────────────────
def attendance_rows(profile_id, limit=60):
    from app import Attendance, ClassSession
    return [
        bool(p) for p, _ in (
            db.session.query(Attendance.is_present, ClassSession.date)
            .join(ClassSession, Attendance.session_id == ClassSession.id)
            .filter(Attendance.student_id == profile_id)
            .order_by(ClassSession.date.desc(), ClassSession.id.desc())
            .limit(limit).all()
        )
    ]


def streak(presence, shield=False):
    """Classes in a row, newest first. With the shield, one absence in any
    7 classes is forgiven (it doesn't count, but doesn't break the run)."""
    count = 0
    since_forgiven = None
    for present in presence:
        if present:
            count += 1
            if since_forgiven is not None:
                since_forgiven += 1
            continue
        if shield and (since_forgiven is None or since_forgiven >= 6):
            since_forgiven = 0
            continue
        break
    return count


# ── Stats and gear ───────────────────────────────────────────────────────
def student_stats(profile, chapters=None, rank_level=None):
    """Numbers the gear rules read (see services.quest_items.ITEMS)."""
    from services.quest_service import student_chapters
    from app.models.student import StudentBadge
    chapters = chapters if chapters is not None else student_chapters(profile)
    pro = has_pass(profile)
    attempts = PracticeAttempt.query.filter_by(student_profile_id=profile.id).all()
    units = {}
    for c in chapters:
        units.setdefault(c["unit"] or "_all", []).append(c)
    stats = {
        "stars": sum(c["stars"] for c in chapters),
        "three_star": sum(1 for c in chapters if c["stars"] == 3),
        "all_three": int(bool(chapters) and all(c["stars"] == 3 for c in chapters)),
        "units_done": sum(1 for u in units.values() if u and all(c["taught"] and c["stars"] >= 2 for c in u)),
        "units_all_three": sum(1 for u in units.values() if u and all(c["stars"] == 3 for c in u)),
        "boss_wins": sum(1 for a in attempts if a.kind == "boss" and a.passed),
        "quests_done": sum(1 for a in attempts if a.kind in ("practice", "revision")),
        "perfect_quests": sum(1 for a in attempts if a.kind in ("practice", "revision") and a.total and a.score == a.total),
        "revisions": sum(1 for a in attempts if a.kind == "revision" and a.passed),
        "streak": streak(attendance_rows(profile.id), shield=pro),
        "badges": StudentBadge.query.filter_by(student_profile_id=profile.id).count(),
        "teacher_picks": TeacherPick.query.filter_by(student_profile_id=profile.id).count(),
        "rank_level": rank_level or 0,
    }
    return stats


def owned_items(profile, stats=None):
    """Gear the student owns. With an active Pass, newly met rules are saved,
    so pieces stay after the Pass ends."""
    saved = {r.item_id for r in StudentItem.query.filter_by(student_profile_id=profile.id)}
    if has_pass(profile) and stats is not None:
        new = [i for i in quest_items.earned_from_stats(stats) if i not in saved]
        for iid in new:
            db.session.add(StudentItem(student_profile_id=profile.id, item_id=iid))
        if new:
            try:
                db.session.commit()
            except Exception:  # noqa: BLE001 - two tabs saving the same piece
                db.session.rollback()
        saved.update(new)
    return saved


def avatar_profile(profile, create=False):
    row = db.session.get(AvatarProfile, profile.id)
    if row is None and create:
        row = AvatarProfile(student_profile_id=profile.id, skin=0, hair=0, equipped={})
        db.session.add(row)
    return row


def outfit(profile, owned):
    """What the hero wears: the student's picks, else the rarest owned piece
    per slot. Only owned pieces, and none without a Pass ever earned."""
    row = avatar_profile(profile)
    picks = dict((row.equipped or {}) if row else {})
    best = quest_items.best_per_slot(owned)
    out = {}
    for slot in quest_items.SLOTS:
        chosen = picks.get(slot)
        if chosen == "none":
            continue
        if chosen in owned and quest_items.ITEMS[chosen][0] == slot:
            out[slot] = chosen
        elif slot in best:
            out[slot] = best[slot]
    return out


def equip(profile, slot, item_id, owned):
    if slot not in quest_items.SLOTS:
        return False
    if item_id != "none" and (item_id not in owned or quest_items.ITEMS[item_id][0] != slot):
        return False
    row = avatar_profile(profile, create=True)
    picks = dict(row.equipped or {})
    picks[slot] = item_id
    row.equipped = picks
    return True


def set_look(profile, skin, hair):
    row = avatar_profile(profile, create=True)
    row.skin = max(0, min(len(quest_items.SKIN_TONES) - 1, int(skin)))
    row.hair = max(0, min(len(quest_items.HAIR_COLOURS) - 1, int(hair)))


# ── Questions: from the teacher's chapter quiz ───────────────────────────
def chapter_questions(topic):
    """Clean multiple-choice questions from the teacher's quiz on this chapter."""
    out = []
    for quiz in getattr(topic, "quizzes", []) or []:
        content = quiz.content
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except ValueError:
                continue
        if isinstance(content, dict):
            content = content.get("questions") or []
        for i, q in enumerate(content or []):
            if not isinstance(q, dict):
                continue
            opts = [str(o) for o in (q.get("options") or [])][:6]
            ans = q.get("answer")
            if isinstance(ans, int) and 0 <= ans < len(opts):
                ans = opts[ans]
            if not q.get("question") or len(opts) < 2 or str(ans) not in opts:
                continue
            out.append({"key": f"{quiz.id}:{i}", "topic_id": topic.id, "question": str(q["question"]),
                        "options": opts, "answer": str(ans)})
    return out


def build_quest(topics, n, seed=None):
    """Pick up to n questions across these chapters, options shuffled."""
    pool = [q for t in topics for q in chapter_questions(t)]
    rng = random.Random(seed)
    rng.shuffle(pool)
    picked = pool[:n]
    for q in picked:
        opts = list(q["options"])
        rng.shuffle(opts)
        q["options"] = opts
    return picked


def mark(questions, answers):
    """Score answers ({key: chosen option}). Returns (score, total, review)."""
    score, review = 0, []
    for q in questions:
        chosen = answers.get(q["key"])
        right = chosen == q["answer"]
        score += 1 if right else 0
        review.append({"question": q["question"], "chosen": chosen, "answer": q["answer"], "right": right})
    return score, len(questions), review


def last_attempt_on(profile_id, topic_id):
    return (
        PracticeAttempt.query.filter_by(student_profile_id=profile_id, topic_id=topic_id)
        .order_by(PracticeAttempt.created_at.desc()).first()
    )


def is_rusty(profile_id, topic_id):
    last = last_attempt_on(profile_id, topic_id)
    return bool(last and last.passed and _now() - last.created_at > datetime.timedelta(days=RUSTY_DAYS))


def boss_locked_until(profile_id, course_id, unit):
    last = (
        PracticeAttempt.query.filter_by(student_profile_id=profile_id, course_id=course_id,
                                        unit_name=unit, kind="boss")
        .order_by(PracticeAttempt.created_at.desc()).first()
    )
    if last:  # one boss try a day, win or lose, so wins can't be farmed for points
        until = last.created_at + datetime.timedelta(hours=BOSS_RETRY_HOURS)
        if until > _now():
            return until
    return None


def record_attempt(profile, *, kind, score, total, topic=None, unit=None, course_id=None):
    pct = score / total * 100 if total else 0
    attempt = PracticeAttempt(
        student_profile_id=profile.id, kind=kind, topic_id=topic.id if topic else None,
        unit_name=unit, course_id=course_id or (topic.course_id if topic else None),
        score=score, total=total, passed=pct >= BOSS_PASS_PCT,
    )
    db.session.add(attempt)
    db.session.flush()
    xp = score * XP_PER_CORRECT
    if topic is not None:
        day_start = _now().replace(hour=0, minute=0, second=0, microsecond=0)
        earlier_today = PracticeAttempt.query.filter(
            PracticeAttempt.student_profile_id == profile.id, PracticeAttempt.topic_id == topic.id,
            PracticeAttempt.created_at >= day_start, PracticeAttempt.id != attempt.id).count()
        if earlier_today >= XP_QUESTS_PER_CHAPTER_DAY:
            xp = 0  # practise as much as you like; points stop after a few a day
    if kind == "boss" and attempt.passed:
        xp += XP_BOSS_WIN
    if kind == "revision" and attempt.passed:
        xp += XP_REVISION
    if xp:
        db.session.add(XpLedger(student_profile_id=profile.id, amount=xp,
                                reason=f"{kind} {score}/{total}", ref_type="attempt", ref_id=attempt.id))
    return attempt


def xp_total(profile_id):
    return int(db.session.query(db.func.coalesce(db.func.sum(XpLedger.amount), 0))
               .filter(XpLedger.student_profile_id == profile_id).scalar() or 0)


def practice_best(profile_id, topic_ids):
    """Best practice-quest % per chapter, for mastery stars."""
    if not topic_ids:
        return {}
    best = {}
    for a in PracticeAttempt.query.filter(
            PracticeAttempt.student_profile_id == profile_id,
            PracticeAttempt.topic_id.in_(topic_ids)):
        if a.total and a.pct > best.get(a.topic_id, -1):
            best[a.topic_id] = a.pct
    return best


# ── Reminders before the Pass ends (nightly job) ─────────────────────────
def run_reminders(dry_run=False):
    """Email the buyer 14 and 3 days before a Pass ends. Returns ids reminded."""
    from app.models.user import User
    now = _now()
    sent = []
    rows = Entitlement.query.filter(
        Entitlement.product == PRODUCT, Entitlement.status == "active",
        Entitlement.ends_at > now, Entitlement.ends_at <= now + datetime.timedelta(days=14),
    ).all()
    for ent in rows:
        days_left = (ent.ends_at - now).days
        flag = "reminded_3" if days_left < 3 else "reminded_14"
        if getattr(ent, flag):
            continue
        # a newer year bought already: no reminder
        later = Entitlement.query.filter(
            Entitlement.student_profile_id == ent.student_profile_id, Entitlement.product == PRODUCT,
            Entitlement.status == "active", Entitlement.ends_at > ent.ends_at).first()
        if later:
            continue
        sent.append(ent.id)
        if dry_run:
            continue
        buyer = db.session.get(User, ent.paid_by_user_id) if ent.paid_by_user_id else None
        email = buyer.username if buyer and buyer.username and "@" in buyer.username else None
        if email:
            try:
                from flask_mail import Message
                from app.helpers import send_email_async
                name = ent.student_profile.name if ent.student_profile else "your child"
                msg = Message("Quest Pass ends soon", recipients=[email])
                msg.body = (
                    f"Hi,\n\n{name}'s Quest Pass on The Tutor Track ends on {ent.ends_at.strftime('%d %b %Y')}. "
                    f"All gear earned so far stays. You can renew for another year (₹{PRICE_INR}) from the "
                    f"parent page in the app; renewing early adds a full year to the current end date.\n\n"
                    f"— The Tutor Track"
                )
                send_email_async(msg)
            except Exception as e:  # noqa: BLE001
                logger.warning("Quest Pass reminder failed for entitlement %s: %s", ent.id, e)
        setattr(ent, flag, True)
        if flag == "reminded_3":
            ent.reminded_14 = True
    if not dry_run and sent:
        db.session.commit()
    return sent
