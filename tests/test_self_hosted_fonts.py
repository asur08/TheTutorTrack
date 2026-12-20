"""Fonts are served from /static/fonts, never from Google's font servers."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOOGLE = re.compile(r"fonts\.(googleapis|gstatic)\.com")


def test_no_google_font_links_in_site_files():
    files = list((ROOT / "templates").rglob("*.html")) + list((ROOT / "static").rglob("*.js"))
    files += list((ROOT / "static").rglob("*.css"))
    hits = [str(f.relative_to(ROOT)) for f in files if GOOGLE.search(f.read_text(errors="ignore"))]
    assert hits == []


def test_font_css_files_point_at_files_that_exist():
    fonts = ROOT / "static" / "fonts"
    for css in fonts.glob("*.css"):
        for ref in re.findall(r"url\(([^)]+)\)", css.read_text()):
            assert (fonts / ref).is_file(), f"{css.name} -> {ref}"


def test_csp_does_not_allow_google_fonts(client):
    csp = client.get("/").headers.get("Content-Security-Policy", "")
    assert csp and not GOOGLE.search(csp)
