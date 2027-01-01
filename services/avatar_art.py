"""Draws the Quest Pass hero avatar as one inline SVG.

An original action hero in a bold anime and comic-book style: a fighting
stance, heavy ink outlines, two-tone cel shading and a power aura whose colour
follows the rarest piece of gear. Layers, back to front: aura, cape, tool
(slung across the back), body, armour, shield (arm guard), helmet, companion.

It is our own design. It copies no existing character's face, hair, outfit,
logo or name. Only colours from our own catalogue go into the SVG, never
user text.
"""
import math

from services.quest_items import HAIR_COLOURS, ITEMS, RARITY_COLOURS, RARITY_ORDER, SKIN_TONES

INK = "#0E0E14"
_DARK = {"#8A9BB4": "#55657E", "#2F80ED": "#17489A", "#9B51E0": "#5E2596", "#E8A317": "#A26D05"}
_LIGHT = {"#8A9BB4": "#C9D3E2", "#2F80ED": "#8CC0FF", "#9B51E0": "#D6B0FF", "#E8A317": "#FFE38A"}


def _c(item_id):
    base = RARITY_COLOURS[ITEMS[item_id][1]]
    return base, _DARK[base], _LIGHT[base]


def _shade(hex_colour, f):
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(v * f))) for v in (r, g, b))


def _flame(cx, cy, r_out, r_in, sx, sy, lift_out, lift_in, turn=0.0, n=26):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n + turn
        r = r_out if i % 2 == 0 else r_in
        x = cx + r * sx * math.cos(a)
        y = cy + r * sy * math.sin(a)
        if math.sin(a) < 0:  # flames lick upward
            y -= (-math.sin(a)) * (lift_out if i % 2 == 0 else lift_in)
        pts.append(f"{x:.1f},{y:.1f}")
    return " ".join(pts)


def _aura(colour, light):
    return (
        f'<polygon points="{_flame(122, 168, 118, 92, 0.78, 1.08, 26, 8)}" fill="{colour}" opacity=".42"/>'
        f'<polygon points="{_flame(122, 172, 92, 74, 0.74, 1.04, 18, 4, 0.12)}" fill="{light}" opacity=".45"/>'
        f'<path d="M60 250 L52 228 M186 244 L196 220 M44 170 L30 160 M200 160 L214 148" '
        f'stroke="{light}" stroke-width="3" stroke-linecap="round" opacity=".8"/>'
    )


def _cape(item_id):
    fill, dark, light = _c(item_id)
    extra = ""
    if item_id == "cape_periodic":
        extra = "".join(
            f'<rect x="{62 + (i % 4) * 12}" y="{170 + (i // 4) * 12}" width="9" height="9" fill="{light}" '
            f'opacity=".8" transform="skewX(-12)"/>' for i in range(12))
    elif item_id == "cape_nebula":
        extra = ('<circle cx="70" cy="200" r="2.5" fill="#fff"/><circle cx="96" cy="176" r="2" fill="#fff"/>'
                 '<circle cx="58" cy="232" r="1.8" fill="#fff"/><circle cx="110" cy="206" r="1.5" fill="#fff"/>')
    elif item_id == "cape_ocean":
        extra = f'<path d="M44 236 Q64 222 84 232 T124 218" stroke="{light}" stroke-width="4" fill="none"/>'
    return (
        f'<path d="M94 108 L150 108 L142 184 Q112 236 22 262 L40 240 L20 236 Q70 196 86 146 Z" fill="{fill}" '
        f'stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<path d="M118 112 L142 112 L136 182 Q110 226 50 250 Q104 208 118 112 Z" fill="{dark}" opacity=".55"/>'
        f'{extra}'
    )


def _tool(item_id):
    fill, dark, light = _c(item_id)
    tops = {
        "tool_pencil_staff": (f'<path d="M176 34 L190 44 L198 18 Z" fill="#F6D3B3" stroke="{INK}" stroke-width="2.5" '
                              f'stroke-linejoin="round"/><path d="M194 26 L198 18 L190 22 Z" fill="{INK}"/>'),
        "tool_quill_staff": (f'<path d="M182 42 Q170 14 200 0 Q202 30 182 42 Z" fill="#fff" stroke="{INK}" '
                             f'stroke-width="2.5"/><path d="M184 38 L196 8" stroke="{dark}" stroke-width="2"/>'),
        "tool_compass_staff": (f'<circle cx="186" cy="30" r="15" fill="{light}" stroke="{INK}" stroke-width="3"/>'
                               f'<path d="M186 18 L191 30 L186 42 L181 30 Z" fill="#E63946" stroke="{INK}" stroke-width="1.5"/>'),
        "tool_star_pen": (f'<circle cx="188" cy="29" r="26" fill="{fill}" opacity=".25"/>'
                          f'<path d="M188 4 L194 22 L213 22 L198 33 L204 51 L188 40 L172 51 L178 33 L163 22 L182 22 Z" '
                          f'fill="{light}" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'),
    }
    return (
        f'<path d="M62 236 L178 40 L186 46 L70 242 Z" fill="{fill}" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<path d="M66 238 L180 44" stroke="{light}" stroke-width="2" opacity=".8"/>'
        f'{tops[item_id]}'
    )


def _body(skin, hair):
    skin_d = _shade(skin, 0.78)
    hair_d = _shade(hair, 0.6) if hair != "#1C1C1C" else "#000000"
    gi, gi_d = "#22283A", "#151A28"
    pants, pants_d = "#2E3346", "#1D2131"
    sash = "#C8283C"
    o = f'stroke="{INK}" stroke-width="3" stroke-linejoin="round"'
    return (
        # back leg and boot
        f'<path d="M102 176 L124 176 L110 232 L92 272 L70 272 L88 228 Z" fill="{pants}" {o}/>'
        f'<path d="M112 178 L124 176 L110 232 L98 256 Z" fill="{pants_d}"/>'
        f'<path d="M66 270 L96 266 L100 284 L58 286 Z" fill="#15151C" {o}/>'
        # front leg and boot
        f'<path d="M124 176 L150 176 L170 226 L182 270 L160 272 L146 232 L128 198 Z" fill="{pants}" {o}/>'
        f'<path d="M140 178 L150 176 L170 226 L182 270 L172 270 L158 226 Z" fill="{pants_d}"/>'
        f'<path d="M156 268 L186 266 L196 284 L152 286 Z" fill="#15151C" {o}/>'
        # back arm, guard up
        f'<path d="M94 110 L80 114 L64 144 L78 152 Z" fill="{gi}" {o}/>'
        f'<path d="M68 142 L80 152 L102 128 L92 118 Z" fill="{skin}" {o}/>'
        f'<rect x="88" y="106" width="20" height="20" rx="5" fill="{skin}" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M92 112 L104 112 M92 118 L104 118" stroke="{skin_d}" stroke-width="2"/>'
        # torso, V shape, cel shaded
        f'<path d="M88 108 L152 108 L160 120 L146 172 L100 172 L82 120 Z" fill="{gi}" {o}/>'
        f'<path d="M124 108 L152 108 L160 120 L146 172 L124 172 Z" fill="{gi_d}"/>'
        f'<path d="M112 110 L124 136 L134 110" stroke="{skin}" stroke-width="7" fill="none" stroke-linejoin="round"/>'
        f'<path d="M100 132 Q110 138 118 134 M128 134 Q138 138 146 132" stroke="#3A4260" stroke-width="2.5" fill="none"/>'
        # sash with knot tails
        f'<path d="M98 164 L150 164 L148 180 L98 180 Z" fill="{sash}" {o}/>'
        f'<path d="M102 178 L92 204 L102 202 L108 180 Z M108 178 L110 208 L118 200 L114 180 Z" fill="{sash}" '
        f'stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>'
        # front arm, punch forward
        f'<path d="M146 110 L162 106 L186 124 L176 138 Z" fill="{gi}" {o}/>'
        f'<path d="M176 122 L206 110 L212 126 L182 138 Z" fill="{skin}" {o}/>'
        f'<path d="M184 134 L210 124" stroke="{skin_d}" stroke-width="3"/>'
        f'<rect x="204" y="104" width="22" height="22" rx="6" fill="{skin}" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M210 110 L220 110 M210 116 L220 116 M210 122 L220 122" stroke="{skin_d}" stroke-width="2"/>'
        # neck
        f'<path d="M114 92 L132 92 L134 110 L112 110 Z" fill="{skin}" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M124 94 L132 92 L134 110 L124 108 Z" fill="{skin_d}"/>'
        # head, angular jaw
        f'<path d="M100 58 Q100 36 122 34 Q146 36 146 60 L144 78 Q138 96 122 100 Q106 96 101 82 Z" fill="{skin}" {o}/>'
        f'<path d="M134 38 Q146 44 146 60 L144 78 Q138 96 124 100 Q138 80 134 38 Z" fill="{skin_d}"/>'
        f'<path d="M100 66 Q92 66 94 74 Q96 80 102 80" fill="{skin}" stroke="{INK}" stroke-width="2.5"/>'
        # eyes: sharp, determined
        f'<path d="M108 66 L121 63 L120 71 L110 71 Z" fill="#fff" stroke="{INK}" stroke-width="2"/>'
        f'<path d="M128 63 L141 66 L139 71 L129 71 Z" fill="#fff" stroke="{INK}" stroke-width="2"/>'
        f'<circle cx="117" cy="67.5" r="2.6" fill="{INK}"/><circle cx="133" cy="67.5" r="2.6" fill="{INK}"/>'
        f'<path d="M104 58 L122 62 M127 62 L144 56" stroke="{INK}" stroke-width="4.5" stroke-linecap="round"/>'
        f'<path d="M124 72 L126 80 L122 81" stroke="{skin_d}" stroke-width="2" fill="none"/>'
        f'<path d="M115 88 L131 86" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
        # hair: swept-back jagged spikes
        f'<path d="M98 66 L80 60 L94 52 L74 40 L98 40 L88 20 L110 30 L112 8 L126 28 L142 12 L142 32 L160 28 '
        f'L148 44 L154 58 L146 54 L138 44 L124 48 L110 46 L102 58 Z" fill="{hair}" {o}/>'
        f'<path d="M112 8 L126 28 L124 48 L116 34 Z M142 12 L142 32 L134 40 Z M88 20 L110 30 L102 38 Z" fill="{hair_d}"/>'
    )


def _armour(item_id):
    fill, dark, light = _c(item_id)
    emblem = {
        "arm_canvas_vest": "",
        "arm_steel_plate": f'<circle cx="122" cy="136" r="7" fill="{light}" stroke="{INK}" stroke-width="2"/>',
        "arm_prism_plate": f'<path d="M122 124 L133 144 L111 144 Z" fill="{light}" stroke="{INK}" stroke-width="2"/>',
        "arm_golden_plate": (f'<path d="M122 122 L126 133 L138 133 L128 140 L132 151 L122 144 L112 151 L116 140 '
                             f'L106 133 L118 133 Z" fill="{light}" stroke="{INK}" stroke-width="2"/>'),
    }[item_id]
    o = f'stroke="{INK}" stroke-width="3" stroke-linejoin="round"'
    return (
        f'<path d="M90 114 L154 114 L150 156 Q122 166 96 156 Z" fill="{fill}" {o}/>'
        f'<path d="M124 114 L154 114 L150 156 Q136 162 124 162 Z" fill="{dark}"/>'
        f'<path d="M96 120 L118 120" stroke="{light}" stroke-width="3" stroke-linecap="round"/>'
        f'<path d="M78 104 Q92 92 104 108 L96 124 Q82 122 78 104 Z" fill="{fill}" {o}/>'
        f'<path d="M140 108 Q154 90 170 104 Q166 122 150 124 Z" fill="{dark}" {o}/>'
        f'<path d="M146 108 Q156 98 166 104" stroke="{light}" stroke-width="2.5" fill="none"/>'
        f'{emblem}'
    )


def _shield(item_id):
    fill, dark, light = _c(item_id)
    emblem = {
        "shd_slate": f'<path d="M72 138 L86 130 M74 146 L88 138" stroke="{light}" stroke-width="3" stroke-linecap="round"/>',
        "shd_pythagoras": f'<path d="M70 150 L90 138 L74 130 Z" fill="none" stroke="{light}" stroke-width="3" stroke-linejoin="round"/>',
        "shd_atom": "".join(
            f'<ellipse cx="80" cy="140" rx="12" ry="5" fill="none" stroke="{light}" stroke-width="2" '
            f'transform="rotate({r} 80 140)"/>' for r in (0, 60, -60)),
        "shd_infinity": (f'<path d="M80 140 C74 132 66 132 66 140 C66 148 74 148 80 140 C86 132 94 132 94 140 '
                         f'C94 148 86 148 80 140 Z" fill="none" stroke="{light}" stroke-width="3"/>'),
    }[item_id]
    return (f'<path d="M58 124 L96 116 L104 146 Q84 168 62 160 Z" fill="{fill}" stroke="{INK}" stroke-width="3.5" '
            f'stroke-linejoin="round"/>'
            f'<path d="M80 120 L96 116 L104 146 Q94 158 84 162 Z" fill="{dark}" opacity=".7"/>{emblem}')


def _helmet(item_id):
    fill, dark, light = _c(item_id)
    o = f'stroke="{INK}" stroke-width="3" stroke-linejoin="round"'
    if item_id == "helm_study_cap":  # battle headband with flying tails
        return (f'<path d="M100 52 L146 46 L147 56 L101 62 Z" fill="{fill}" {o}/>'
                f'<path d="M101 56 L74 66 L84 58 L70 52 L100 52 Z" fill="{fill}" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>'
                f'<rect x="118" y="49" width="12" height="8" fill="{light}" stroke="{INK}" stroke-width="2" transform="rotate(-7 124 53)"/>')
    if item_id == "helm_leaf_crest":  # angled war visor
        return (f'<path d="M98 50 L148 42 L150 58 L100 64 Z" fill="{fill}" {o}/>'
                f'<path d="M104 62 L148 56 L146 66 L106 70 Z" fill="{light}" opacity=".55" stroke="{INK}" stroke-width="2"/>'
                f'<path d="M122 46 L132 22 L136 44 Z" fill="#6BCB77" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>')
    if item_id == "helm_comet":  # horned helm
        return (f'<path d="M98 60 Q98 30 122 28 Q148 30 148 58 L140 54 Q136 40 122 40 Q108 40 106 56 Z" fill="{fill}" {o}/>'
                f'<path d="M102 44 Q84 30 86 10 Q96 30 110 36 Z M142 40 Q160 26 158 6 Q150 26 136 34 Z" fill="{light}" '
                f'stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>'
                f'<path d="M124 30 Q146 32 146 56 L140 54 Q138 40 124 40 Z" fill="{dark}"/>')
    # helm_sun_crown: flame circlet with a gem
    return (f'<path d="M98 54 L104 34 L112 46 L122 20 L132 46 L140 32 L148 52 Z" fill="{fill}" {o}/>'
            f'<path d="M122 20 L132 46 L122 44 Z M140 32 L148 52 L142 50 Z" fill="{dark}"/>'
            f'<path d="M122 36 L127 44 L122 52 L117 44 Z" fill="#E63946" stroke="{INK}" stroke-width="2"/>')


def _companion(item_id):
    fill, dark, light = _c(item_id)
    glow = f'<circle cx="206" cy="58" r="26" fill="{light}" opacity=".35"/>'
    if item_id == "pet_paper_crane":
        return glow + (f'<path d="M186 64 L210 46 L232 54 L212 60 L224 76 Z" fill="#fff" stroke="{INK}" '
                       f'stroke-width="2.5" stroke-linejoin="round"/>'
                       f'<path d="M210 46 L204 32 L214 40 Z" fill="#fff" stroke="{INK}" stroke-width="2.5"/>')
    if item_id == "pet_little_owl":
        return glow + (f'<path d="M192 50 L196 38 L204 46 L212 46 L220 38 L222 50 Q224 76 206 78 Q190 76 192 50 Z" '
                       f'fill="{fill}" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>'
                       f'<path d="M198 54 L206 56 L200 60 Z M214 54 L206 56 L212 60 Z" fill="#FFD95A" stroke="{INK}" stroke-width="1.5"/>'
                       f'<path d="M204 62 L208 62 L206 66 Z" fill="#F4A261"/>')
    return glow + (f'<path d="M190 60 Q190 44 206 44 Q224 44 226 58 Q228 74 212 76 L196 76 Q184 74 184 66 '
                   f'Q176 74 180 84 Q170 72 178 62 Z" fill="{fill}" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>'
                   f'<path d="M202 50 Q196 60 206 66 Q214 58 208 50 Z" fill="{dark}" stroke="{INK}" stroke-width="1.5"/>'
                   f'<circle cx="194" cy="56" r="2" fill="{INK}"/>'
                   f'<path d="M188 64 L184 70" stroke="#FFF8E7" stroke-width="3" stroke-linecap="round"/>')


_FRONT = (("armour", _armour), ("shield", _shield), ("helmet", _helmet), ("companion", _companion))


def top_rarity(equipped):
    rarities = [ITEMS[i][1] for i in equipped.values() if i in ITEMS]
    return max(rarities, key=RARITY_ORDER.index) if rarities else None


def avatar_svg(equipped=None, skin=0, hair=0, size=200, title="Hero avatar"):
    """The hero wearing ``equipped`` ({slot: item_id}) as an SVG string."""
    equipped = {s: i for s, i in (equipped or {}).items() if i in ITEMS and ITEMS[i][0] == s}
    skin_c = SKIN_TONES[skin % len(SKIN_TONES)]
    hair_c = HAIR_COLOURS[hair % len(HAIR_COLOURS)]
    parts = []
    top = top_rarity(equipped)
    if top:
        base = RARITY_COLOURS[top]
        parts.append(_aura(base, _LIGHT[base]))
    if "cape" in equipped:
        parts.append(_cape(equipped["cape"]))
    if "tool" in equipped:
        parts.append(_tool(equipped["tool"]))
    parts.append(_body(skin_c, hair_c))
    for slot, draw in _FRONT:
        if slot in equipped:
            art = draw(equipped[slot])
            if slot == "companion":  # sits by the front foot, clear of the staff
                art = f'<g transform="translate(-2 160)">{art}</g>'
            parts.append(art)
    height = round(size * 300 / 240)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 300" width="{size}" height="{height}" '
            f'role="img" aria-label="{title}"><title>{title}</title>{"".join(parts)}</svg>')
