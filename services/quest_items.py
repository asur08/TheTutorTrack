"""The Quest Pass gear catalogue: 24 items in 6 slots, each with a rule a
child can read. Items are only ever earned by learning, never bought.

The catalogue lives in code (not the database) so it is versioned and tested.
A student's earned items are stored in student_items once earned with an
active Quest Pass, so nothing earned is ever taken away.
"""

SLOTS = ("helmet", "armour", "shield", "tool", "cape", "companion")
SLOT_LABELS = {
    "helmet": "Helmet", "armour": "Armour", "shield": "Shield",
    "tool": "Tool", "cape": "Cape", "companion": "Companion",
}
RARITY_ORDER = ("common", "rare", "epic", "legendary")
RARITY_COLOURS = {
    "common": "#8A9BB4",
    "rare": "#2F80ED",
    "epic": "#9B51E0",
    "legendary": "#E8A317",
}

# id: (slot, rarity, name, rule text, (stat, threshold))
# Stats come from services.quest_pass.student_stats().
ITEMS = {
    # Helmet: boss battles and units
    "helm_study_cap": ("helmet", "common", "Focus Headband", "Earn your first star", ("stars", 1)),
    "helm_leaf_crest": ("helmet", "rare", "Leaf Visor", "Win your first boss battle", ("boss_wins", 1)),
    "helm_comet": ("helmet", "epic", "Horned Comet Helm", "Win 3 boss battles", ("boss_wins", 3)),
    "helm_sun_crown": ("helmet", "legendary", "Sun Flame Crown", "Get 3 stars on every chapter in a unit", ("units_all_three", 1)),
    # Armour: ranks
    "arm_canvas_vest": ("armour", "common", "Canvas Vest", "Reach the Apprentice rank", ("rank_level", 1)),
    "arm_steel_plate": ("armour", "rare", "Steel Study Plate", "Reach the Adept rank", ("rank_level", 2)),
    "arm_prism_plate": ("armour", "epic", "Prism Plate", "Reach the Scholar rank", ("rank_level", 3)),
    "arm_golden_plate": ("armour", "legendary", "Golden Scholar Plate", "Reach the Master rank", ("rank_level", 4)),
    # Shield: practice quests
    "shd_slate": ("shield", "common", "Slate Shield", "Finish your first practice quest", ("quests_done", 1)),
    "shd_pythagoras": ("shield", "rare", "Pythagoras Shield", "Score 100% in a practice quest", ("perfect_quests", 1)),
    "shd_atom": ("shield", "epic", "Atom Shield", "Finish 10 practice quests", ("quests_done", 10)),
    "shd_infinity": ("shield", "legendary", "Infinity Shield", "Finish 50 practice quests", ("quests_done", 50)),
    # Tool: coming to class
    "tool_pencil_staff": ("tool", "common", "Pencil Staff", "Come to 3 classes in a row", ("streak", 3)),
    "tool_quill_staff": ("tool", "rare", "Quill Staff", "Come to 7 classes in a row", ("streak", 7)),
    "tool_compass_staff": ("tool", "epic", "Compass Staff", "Come to 20 classes in a row", ("streak", 20)),
    "tool_star_pen": ("tool", "legendary", "Star Pen", "Reach the Grandmaster rank", ("rank_level", 5)),
    # Cape: three-star chapters
    "cape_cotton": ("cape", "common", "Cotton Cape", "Get 3 stars on a chapter", ("three_star", 1)),
    "cape_ocean": ("cape", "rare", "Ocean Cape", "Get 3 stars on 5 chapters", ("three_star", 5)),
    "cape_nebula": ("cape", "epic", "Nebula Cape", "Finish a unit with 2 stars or more on every chapter", ("units_done", 1)),
    "cape_periodic": ("cape", "legendary", "Periodic Cape", "Get 3 stars on every chapter of your class", ("all_three", 1)),
    # Companion: revising and badges
    "pet_paper_crane": ("companion", "common", "Paper Crane", "Finish a revision quest", ("revisions", 1)),
    "pet_little_owl": ("companion", "rare", "Little Owl", "Finish 5 revision quests", ("revisions", 5)),
    "pet_baby_elephant": ("companion", "epic", "Baby Elephant", "Earn 5 badges", ("badges", 5)),
    "pet_golden_elephant": ("companion", "legendary", "Golden Elephant", "Earn 3 Teacher's pick badges", ("teacher_picks", 3)),
}

SKIN_TONES = ("#F6D3B3", "#E2B08A", "#C68642", "#8D5524")
HAIR_COLOURS = ("#2B1B17", "#5A3825", "#A0522D", "#1C1C1C")


def item(item_id):
    """(slot, rarity, name, rule, requirement) or None."""
    return ITEMS.get(item_id)


def items_for_slot(slot):
    return [iid for iid, spec in ITEMS.items() if spec[0] == slot]


def earned_from_stats(stats):
    """Item ids whose rule the stats meet."""
    return [iid for iid, (_, _, _, _, (stat, need)) in ITEMS.items() if stats.get(stat, 0) >= need]


def best_per_slot(item_ids):
    """The rarest earned item in each slot, used as the default outfit."""
    best = {}
    for iid in item_ids:
        spec = ITEMS.get(iid)
        if not spec:
            continue
        slot, rarity = spec[0], spec[1]
        cur = best.get(slot)
        if cur is None or RARITY_ORDER.index(rarity) > RARITY_ORDER.index(ITEMS[cur][1]):
            best[slot] = iid
    return best


def next_goals(stats, earned, limit=3):
    """The closest items not yet earned, as (item_id, progress 0-1)."""
    out = []
    for iid, (_, _, _, _, (stat, need)) in ITEMS.items():
        if iid in earned:
            continue
        out.append((iid, min(1.0, stats.get(stat, 0) / need)))
    out.sort(key=lambda x: (-x[1], RARITY_ORDER.index(ITEMS[x[0]][1])))
    return out[:limit]
