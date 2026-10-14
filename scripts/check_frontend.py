"""Static sanity check for the static frontend.

Verifies that every local asset referenced by a page exists, that shared
libraries are loaded, and that each page boots from the same shell markup.

Run with:  python scripts/check_frontend.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"

REF_PATTERN = re.compile(r'(?:src|href)="([^"]+)"')
PAGES = sorted(FRONTEND.glob("*.html"))

problems = []
rows = []

for page in PAGES:
    html = page.read_text(encoding="utf-8")
    refs = [ref for ref in REF_PATTERN.findall(html) if not ref.startswith(("http", "#", "data:"))]
    for ref in refs:
        target = (page.parent / ref).resolve()
        if not target.exists():
            problems.append(page.name + " -> missing asset " + ref)
    scripts = [ref for ref in refs if ref.endswith(".js")]
    for required in ("assets/js/api.js",):
        if required not in scripts:
            problems.append(page.name + " -> missing shared script " + required)
    if page.name != "login.html":
        for required in ("assets/js/ui.js", "assets/css/styles.css"):
            if required not in refs:
                problems.append(page.name + " -> missing shared dependency " + required)
        if 'id="sidebar"' not in html or 'id="topbar"' not in html:
            problems.append(page.name + " -> missing shell containers (#sidebar/#topbar)")
    rows.append((page.name, len(refs), ", ".join(scripts)))

print("frontend root: " + str(FRONTEND))
print("")
print("%-22s %6s  %s" % ("page", "refs", "scripts"))
for name, count, scripts in rows:
    print("%-22s %6d  %s" % (name, count, scripts))

js_files = sorted((FRONTEND / "assets" / "js").glob("*.js"))
print("")
print("scripts: " + str(len(js_files)) + " | pages: " + str(len(PAGES)))
total_lines = 0
for path in list(PAGES) + js_files + [FRONTEND / "assets" / "css" / "styles.css"]:
    total_lines += len(path.read_text(encoding="utf-8").splitlines())
print("total frontend lines: " + str(total_lines))

if problems:
    print("")
    print("PROBLEMS:")
    for item in problems:
        print("  - " + item)
    sys.exit(1)
print("")
print("all frontend references resolve")
