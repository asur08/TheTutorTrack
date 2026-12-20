#!/usr/bin/env python3
"""Download the Google Fonts TutorTrack uses and store them under static/fonts/.

The site serves these files itself, so no page talks to fonts.googleapis.com
or fonts.gstatic.com. Run it again only to refresh or add a font:

    python scripts/download_google_fonts.py

Each entry in JOBS becomes one CSS file in static/fonts/ whose @font-face
rules point at the downloaded .woff2 files next to it.
"""
import os
import re
import sys
import urllib.request
from collections import defaultdict

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")  # gets woff2 files
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static", "fonts")

JOBS = {
    # App pages (base.html, base_auth.html, base_student.html, student portal)
    "inter.css": "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap",
    "material-symbols.css": "https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200&display=block",
    # Public marketing pages (base_public.html)
    "public-site.css": "https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=Instrument+Sans:wght@400;500;600&family=Instrument+Serif:ital@0;1&display=swap",
    # Monthly report PDF (reports/monthly_report.html, rendered by WeasyPrint)
    "report.css": "https://fonts.googleapis.com/css2?family=Poppins:wght@400;600;700&family=Open+Sans:wght@400;600&display=swap",
}

FACE = re.compile(r"(?:/\* ([\w-]+) \*/\s*)?@font-face\s*\{[^}]*\}")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def field(block, name):
    return re.search(name + r":\s*([^;]+);", block).group(1).strip().strip("'")


def main():
    os.makedirs(OUT, exist_ok=True)
    for css_name, url in JOBS.items():
        css = get(url).decode()
        faces = list(FACE.finditer(css))
        # Variable fonts reuse one file for many weights: name it by its weight range.
        weights = defaultdict(list)
        for m in faces:
            src = re.search(r"url\((https://[^)]+)\)", m.group(0)).group(1)
            weights[src].append(field(m.group(0), "font-weight"))
        names = {}
        for m in faces:
            block, subset = m.group(0), m.group(1) or "all"
            src = re.search(r"url\((https://[^)]+)\)", block).group(1)
            if src in names:
                continue
            fam = field(block, "font-family").lower().replace(" ", "-")
            ws = [w.replace(" ", "-") for w in weights[src]]
            weight = ws[0] if len(ws) == 1 else f"{ws[0].split('-')[0]}-{ws[-1].split('-')[-1]}"
            fname = f"{fam}/{fam}-{subset}-{field(block, 'font-style')}-{weight}.woff2"
            os.makedirs(os.path.join(OUT, fam), exist_ok=True)
            with open(os.path.join(OUT, fname), "wb") as f:
                f.write(get(src))
            names[src] = fname
        for src, fname in names.items():
            css = css.replace(src, fname)
        if "gstatic.com" in css or "googleapis.com" in css:
            sys.exit(f"{css_name}: a Google URL is left in the CSS")
        header = ("/* Self-hosted Google Fonts (SIL Open Font License / Apache 2.0).\n"
                  "   Made by scripts/download_google_fonts.py: edit that, not this file. */\n")
        with open(os.path.join(OUT, css_name), "w") as f:
            f.write(header + css)
        print(f"{css_name}: {len(faces)} rules, {len(names)} files")


if __name__ == "__main__":
    main()
