"""Draw static/images/og-share.png, the picture WhatsApp, Facebook and X show
when someone shares a link to The Tutor Track.

    python3 scripts/make_share_image.py      # needs Pillow

Colours are the landing page's Sanzo Wada no. 326 set; fonts are the
self-hosted Gabarito and Instrument Sans files.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static/images/og-share.png"
W, H = 1200, 630
SULPHUR, PEACH, LEAF, NIGHT, INK = "#F5ECC2", "#F15A30", "#AFD472", "#87C540", "#16221E"


def font(rel, size, weight=None):
    f = ImageFont.truetype(str(ROOT / rel), size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except (OSError, ValueError):
            pass
    return f


def main():
    img = Image.new("RGB", (W, H), SULPHUR)
    d = ImageDraw.Draw(img)

    # Soft organic shapes in the corners, like the landing page.
    d.ellipse((860, -160, 1380, 330), fill=PEACH)
    d.ellipse((980, 420, 1320, 760), fill=LEAF)
    d.ellipse((-140, 470, 200, 800), fill="#EFE2A6")

    mark = Image.open(ROOT / "static/images/logo_mark.png").convert("RGBA")
    mark.thumbnail((96, 110))
    img.paste(mark, (80, 70), mark)

    brand = font("static/fonts/landing/gabarito-latin.woff2", 112, 800)
    x, y = 80, 210
    d.text((x, y), "The Tutor ", font=brand, fill=INK)
    x2 = x + d.textlength("The Tutor ", font=brand)
    d.text((x2, y), "Track", font=brand, fill=PEACH)
    tw = d.textlength("Track", font=brand)
    d.line((x2 + 4, y + 132, x2 + tw - 4, y + 124), fill=LEAF, width=16, joint="curve")

    sans = "static/fonts/instrument-sans/instrument-sans-latin-normal-400-600.woff2"
    d.text((80, 385), "Tuition management app for tutors in India", font=font(sans, 44, 600), fill=INK)
    d.text((80, 455), "Attendance  ·  Marks  ·  Fees  ·  WhatsApp parent updates",
           font=font(sans, 32, 500), fill="#3D6B14")
    d.text((80, 540), "thetutortrack.com", font=font(sans, 28, 600), fill=INK)

    img.save(OUT, optimize=True)
    print(f"Wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
