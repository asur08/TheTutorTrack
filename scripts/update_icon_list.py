"""Rebuild app/material_icons.py, the list of icons the app downloads (plan F1).

Usage:
    python scripts/update_icon_list.py path/to/MaterialSymbolsOutlined.codepoints

The .codepoints file comes from github.com/google/material-design-icons
(variablefont/). Every lower-case word in the app's pages, scripts and Python
that is also an icon name is kept, so icons named in code still show.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIP = {"node_modules", ".git", "DesignArena", "dashboard", "frontend", ".claude", "tests", "docs"}


def main(codepoints_path: str) -> None:
    official = {line.split()[0] for line in open(codepoints_path) if line.strip()}
    token_re = re.compile(r"(?<![A-Za-z0-9_\-])([a-z0-9_]{2,40})(?![A-Za-z0-9_\-])")
    tokens = set()
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP for part in path.parts):
            continue
        if path.suffix not in {".html", ".py", ".js", ".json"} or path.name == "material_icons.py":
            continue
        tokens |= set(token_re.findall(path.read_text(errors="ignore")))
    names = sorted(tokens & official)
    body = (
        '"""Material Symbols icons the app uses (plan F1).\n\nOnly these are downloaded from Google Fonts, which keeps the icon file\n'
        "small. To refresh after adding icons, run:\n\n    python scripts/update_icon_list.py\n\n"
        'tests/test_second_round_fixes.py fails if a page uses an icon missing here.\n"""\n\nICON_NAMES = (\n'
        + "".join(f'    "{n}",\n' for n in names)
        + ")\n"
    )
    (ROOT / "app" / "material_icons.py").write_text(body)
    print(f"{len(names)} icons written to app/material_icons.py")


if __name__ == "__main__":
    main(sys.argv[1])
