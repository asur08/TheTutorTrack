"""Quest Pass pages: the hero, practice quests, boss battles, the parent
unlock, and the teacher's class map with Teacher's pick.

Paid parts are checked on the server with services.quest_pass.has_pass, never
only hidden on screen. A child never reaches a payment screen: they can only
ask their parent.
"""
import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app import CourseClass, StudentProfile, Topic, db
from app.extensions import limiter
from app.helpers import safe_commit
from app.models.quest import TeacherPick
from services import quest_items
from services import quest_pass as qp
from services.avatar_art import avatar_svg
from services.quest_service import student_chapters

bp = Blueprint("quest", __name__)

PICKS_PER_WEEK = 3


def _profile():
    from blueprints.student import _current_profile
    sp = _current_profile()
    if not sp:
        abort(404)
    return sp


def _rank_and_points(sp, chapters):
    from blueprints.student import _rank_from_points, _topic_points
    points = sum(_topic_points(c["taught"], c["quiz_best"]) for c in chapters) + qp.xp_total(sp.id)
    return _rank_from_points(points), points


def hero_state(sp):
    """Everything the hero page and cards need for one student."""
    chapters = student_chapters(sp)
    rank, points = _rank_and_points(sp, chapters)
    stats = qp.student_stats(sp, chapters, rank_level=rank["level"])
    owned = qp.owned_items(sp, stats)
    wearing = qp.outfit(sp, owned)
    look = qp.avatar_profile(sp)
    skin, hair = (look.skin, look.hair) if look else (0, 0)
    return {
        "chapters": chapters, "rank": rank, "points": points, "stats": stats,
        "owned": owned, "wearing": wearing, "skin": skin, "hair": hair,
        "svg": avatar_svg(wearing, skin=skin, hair=hair, size=220, title=f"{sp.name}'s hero"),
        "has_pass": qp.has_pass(sp), "pass_ends": qp.pass_ends(sp),
        "pending_request": qp.pending_request(sp),
        "goals": quest_items.next_goals(stats, owned),
    }


def parent_card(child, viewer):
    """What the parent page shows about one child's Quest Pass. Reads only."""
    chapters = student_chapters(child)
    owned = qp.owned_items(child)  # no stats: nothing new is saved from here
    wearing = qp.outfit(child, owned)
    look = qp.avatar_profile(child)
    skin, hair = (look.skin, look.hair) if look else (0, 0)
    return {
        "svg": avatar_svg(wearing, skin=skin, hair=hair, size=120, title=f"{child.name}'s hero"),
        "stars": sum(c["stars"] for c in chapters), "stars_possible": len(chapters) * 3,
        "gear": len(owned), "has_pass": qp.has_pass(child), "ends": qp.pass_ends(child),
        "requested": qp.pending_request(child) is not None, "price": qp.PRICE_INR,
        "can_buy": qp.can_buy_for(viewer, child), "sales_open": qp.sales_enabled(),
    }


# ── Student: the hero ────────────────────────────────────────────────────
@bp.route("/student/hero")
@login_required
def hero():
    sp = _profile()
    state = hero_state(sp)
    slots = []
    for slot in quest_items.SLOTS:
        pieces = []
        for iid in quest_items.items_for_slot(slot):
            _, rarity, name, rule, _req = quest_items.ITEMS[iid]
            pieces.append({"id": iid, "name": name, "rule": rule, "rarity": rarity,
                           "colour": quest_items.RARITY_COLOURS[rarity],
                           "owned": iid in state["owned"], "worn": state["wearing"].get(slot) == iid})
        slots.append({"slot": slot, "label": quest_items.SLOT_LABELS[slot], "pieces": pieces})
    goals = [{"name": quest_items.ITEMS[i][2], "rule": quest_items.ITEMS[i][3], "pct": round(p * 100)}
             for i, p in state["goals"]]
    return render_template(
        "quest/hero.html", student=sp, state=state, slots=slots, goals=goals,
        skin_tones=quest_items.SKIN_TONES, hair_colours=quest_items.HAIR_COLOURS,
        price=qp.PRICE_INR, adult=qp.is_adult(sp),
        can_buy=qp.can_buy_for(current_user, sp) and qp.sales_enabled(),
    )


@bp.route("/student/hero/equip", methods=["POST"])
@login_required
def hero_equip():
    sp = _profile()
    if not qp.has_pass(sp):
        flash("Gear needs the Quest Pass.", "info")
        return redirect(url_for("quest.hero"))
    owned = qp.owned_items(sp)
    if qp.equip(sp, request.form.get("slot", ""), request.form.get("item_id", ""), owned):
        safe_commit()
    return redirect(url_for("quest.hero"))


@bp.route("/student/hero/look", methods=["POST"])
@login_required
def hero_look():
    sp = _profile()
    try:
        qp.set_look(sp, request.form.get("skin", 0), request.form.get("hair", 0))
        safe_commit()
    except (TypeError, ValueError):
        pass
    return redirect(url_for("quest.hero"))


@bp.route("/student/hero/ask-parent", methods=["POST"])
@login_required
@limiter.limit("5 per hour")
def ask_parent():
    sp = _profile()
    if qp.has_pass(sp):
        return redirect(url_for("quest.hero"))
    if not sp.parent_id and not sp.parent_phone:
        flash("No parent is linked to your class record yet. Ask your teacher to add one.", "info")
        return redirect(url_for("quest.hero"))
    _, new = qp.request_from_parent(sp, current_user)
    safe_commit()
    flash("Sent. Your parent will see it on their page." if new else "You've already asked. Your parent can see it.", "success")
    return redirect(url_for("quest.hero"))


# ── Student: practice quests, revision quests, boss battles ──────────────
def _require_pass(sp):
    if not qp.has_pass(sp):
        flash("Practice quests and boss battles come with the Quest Pass.", "info")
        return False
    return True


def _own_topic(sp, topic_id):
    topic = db.session.get(Topic, topic_id)
    cc = sp.batch.course_class if sp.batch else None
    if not topic or not cc or topic.course_id != cc.id:
        abort(404)
    return topic


@bp.route("/student/quest/<int:topic_id>", methods=["GET", "POST"])
@login_required
@limiter.limit("60 per hour")
def quest(topic_id):
    sp = _profile()
    if not _require_pass(sp):
        return redirect(url_for("quest.hero"))
    topic = _own_topic(sp, topic_id)
    kind = "revision" if qp.is_rusty(sp.id, topic.id) else "practice"
    key = f"quest_{topic.id}"
    if request.method == "POST":
        keys = session.pop(key, None)
        if not keys:
            flash("That quest was already handed in. Here's a fresh one.", "info")
            return redirect(url_for("quest.quest", topic_id=topic.id))
        by_key = {q["key"]: q for q in qp.chapter_questions(topic)}
        questions = [by_key[k] for k in keys if k in by_key]
        answers = {q["key"]: request.form.get(q["key"]) for q in questions}
        score, total, review = qp.mark(questions, answers)
        attempt = qp.record_attempt(sp, kind=kind, score=score, total=total, topic=topic)
        safe_commit()
        return render_template("quest/result.html", student=sp, title=topic.name, kind=kind,
                               score=score, total=total, review=review, passed=attempt.passed,
                               again=url_for("quest.quest", topic_id=topic.id))
    questions = qp.build_quest([topic], qp.QUEST_QUESTIONS)
    if not questions:
        flash("Your teacher hasn't made practice questions for this chapter yet.", "info")
        return redirect(url_for("quest.hero"))
    session[key] = [q["key"] for q in questions]
    return render_template("quest/play.html", student=sp, title=topic.name, kind=kind, questions=questions, pass_pct=qp.BOSS_PASS_PCT,
                           action=url_for("quest.quest", topic_id=topic.id))


@bp.route("/student/boss", methods=["GET", "POST"])
@login_required
@limiter.limit("30 per hour")
def boss():
    sp = _profile()
    if not _require_pass(sp):
        return redirect(url_for("quest.hero"))
    cc = sp.batch.course_class if sp.batch else None
    if not cc:
        abort(404)
    unit = (request.values.get("unit") or "").strip() or None
    topics = [t for t in cc.topics if (t.unit_name or None) == unit and t.is_completed]
    name = unit or f"{cc.subject} boss"
    key = f"boss_{cc.id}_{unit or ''}"
    if request.method == "POST":
        keys = session.pop(key, None)
        if not keys:
            return redirect(url_for("quest.boss", unit=unit or ""))
        by_key = {q["key"]: q for t in topics for q in qp.chapter_questions(t)}
        questions = [by_key[k] for k in keys if k in by_key]
        answers = {q["key"]: request.form.get(q["key"]) for q in questions}
        score, total, review = qp.mark(questions, answers)
        attempt = qp.record_attempt(sp, kind="boss", score=score, total=total, unit=unit or "", course_id=cc.id)
        safe_commit()
        return render_template("quest/result.html", student=sp, title=name, kind="boss", score=score,
                               total=total, review=review, passed=attempt.passed, again=None)
    until = qp.boss_locked_until(sp.id, cc.id, unit or "")
    if until:
        flash(f"You can try this boss battle again after {until.strftime('%d %b, %I:%M %p')} (UTC).", "info")
        return redirect(url_for("quest.hero"))
    questions = qp.build_quest(topics, qp.BOSS_QUESTIONS)
    if len(questions) < 3:
        flash("This boss needs more taught chapters with practice questions first.", "info")
        return redirect(url_for("quest.hero"))
    session[key] = [q["key"] for q in questions]
    return render_template("quest/play.html", student=sp, title=name, kind="boss", questions=questions, pass_pct=qp.BOSS_PASS_PCT,
                           action=url_for("quest.boss", unit=unit or ""))


# ── Parent: unlock ───────────────────────────────────────────────────────
@bp.route("/parent/quest-pass/<int:student_id>", methods=["POST"])
@login_required
def parent_buy(student_id):
    child = db.session.get(StudentProfile, student_id)
    if not child or not qp.can_buy_for(current_user, child):
        abort(404)
    if not qp.sales_enabled():
        flash("The Quest Pass opens for purchase soon.", "info")
        return redirect(request.referrer or url_for("parent.parent_dashboard"))
    return redirect(url_for("payment.checkout", payment_type="quest_pass", item_id=child.id))


@bp.route("/parent/quest-pass/<int:student_id>/dismiss", methods=["POST"])
@login_required
def parent_dismiss(student_id):
    child = db.session.get(StudentProfile, student_id)
    if not child or child.parent_id != current_user.id:
        abort(404)
    req = qp.pending_request(child)
    if req:
        req.status, req.resolved_at = "dismissed", datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        safe_commit()
    return redirect(url_for("parent.parent_dashboard"))


# ── Teacher: class map and Teacher's pick ────────────────────────────────
def _teacher_course(course_id, change=False):
    """A class this teacher may look at or, with ``change``, may change."""
    from app.services import DataScopingService
    allowed = DataScopingService.can_manage if change else DataScopingService.has_resource_access
    course = db.session.get(CourseClass, course_id)
    if not course:
        abort(404)
    if current_user.role != "teacher" or not allowed(current_user, CourseClass, course.id):
        abort(403)
    return course


@bp.route("/course/<int:course_id>/quest-map")
@login_required
def teacher_map(course_id):
    course = _teacher_course(course_id)
    topics = list(course.topics)
    students = StudentProfile.query.filter(
        StudentProfile.batch_id.in_([b.id for b in course.batches] or [0])
    ).order_by(StudentProfile.name).all()
    rows = []
    for s in students:
        chapters = {c["id"]: c for c in student_chapters(s)}
        rows.append({"student": s, "stars": [chapters.get(t.id, {}).get("stars", 0) for t in topics],
                     "has_pass": qp.has_pass(s),
                     "picks": TeacherPick.query.filter_by(student_profile_id=s.id, course_id=course.id).count()})
    no_questions = [t for t in topics if not qp.chapter_questions(t)]
    week_ago = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(days=7)
    used = TeacherPick.query.filter(TeacherPick.course_id == course.id, TeacherPick.created_at >= week_ago).count()
    return render_template("quest/teacher_map.html", course=course, topics=topics, rows=rows,
                           no_questions=no_questions, picks_left=max(0, PICKS_PER_WEEK - used))


@bp.route("/course/<int:course_id>/pick/<int:student_id>", methods=["POST"])
@login_required
@limiter.limit("20 per hour")
def teacher_pick(course_id, student_id):
    course = _teacher_course(course_id, change=True)
    s = db.session.get(StudentProfile, student_id)
    if not s or s.batch_id not in [b.id for b in course.batches]:
        abort(404)
    week_ago = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(days=7)
    used = TeacherPick.query.filter(TeacherPick.course_id == course.id, TeacherPick.created_at >= week_ago).count()
    if used >= PICKS_PER_WEEK:
        flash(f"You've given {PICKS_PER_WEEK} Teacher's picks this week for this class.", "info")
        return redirect(url_for("quest.teacher_map", course_id=course.id))
    note = (request.form.get("note") or "").strip()[:140] or None
    db.session.add(TeacherPick(student_profile_id=s.id, course_id=course.id, teacher_id=current_user.id, note=note))
    safe_commit()
    try:
        from utils.badge_logic import award_badge
        award_badge(s.id, "teacher_pick")
    except Exception:  # noqa: BLE001 - a badge must never break the pick
        db.session.rollback()
    flash(f"Teacher's pick given to {s.name}.", "success")
    return redirect(url_for("quest.teacher_map", course_id=course.id))
