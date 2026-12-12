#!/usr/bin/env python3
"""Generate site/assets/js/icons.js: the Lucide icons the website uses, as inline SVG.

    npm pack lucide-static@1.90.0            # once, in an empty scratch folder; then untar
    python3 -I scripts/build_site_icons.py <scratch>/package

Only the icons listed in ICONS are taken.  Their inner SVG (paths, circles, lines) is stored as text so the site can
draw them inline without any script library or network request.  Regenerate this file instead of editing it.
Lucide is published under the ISC License; some icons are derived from the Feather project (MIT).
"""
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT = PROJECT_ROOT / "site" / "assets" / "js" / "icons.js"

ICONS = [
    # navigation and brand
    "book-open", "layers", "info", "chef-hat", "cake-slice", "house", "search",
    # interface
    "x", "sliders-horizontal", "chevron-left", "chevron-right", "chevron-down", "arrow-left", "arrow-right", "arrow-up-right",
    "maximize-2", "sun", "moon", "type", "check", "plus", "minus", "circle-help", "external-link",
    # where a piece of information comes from
    "file-text", "shield-check", "scroll-text", "image", "bot", "file-search", "badge-check",
    # sections
    "list-checks", "list-ordered", "utensils-crossed", "eye", "shield-alert", "clipboard-check", "triangle-alert", "flask-conical",
    "scale", "package", "history", "graduation-cap", "lightbulb", "book-open-text",
    # dietary
    "leaf", "sprout", "wheat-off",
    # process steps
    "microwave", "flame", "thermometer", "timer", "clock", "snowflake", "refrigerator", "sparkles", "utensils", "archive",
    "flower-2", "flag-triangle-right", "hand-platter", "droplets", "party-popper",
    # status
    "circle-minus", "unlink", "link-2", "message-circle-question", "circle-alert", "octagon-alert", "file-check", "hash",
    "search-x", "image-off",
]
SAFE_TAGS = {"line", "path", "circle", "rect", "polyline", "polygon", "ellipse"}


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    pkg = Path(sys.argv[1]).resolve()
    version = json.loads((pkg / "package.json").read_text(encoding="utf-8"))["version"]
    icons, problems = {}, []
    for name in ICONS:
        path = pkg / "icons" / (name + ".svg")
        if not path.is_file():
            problems.append("no such Lucide icon: %s" % name)
            continue
        text = path.read_text(encoding="utf-8")
        m = re.search(r"<svg\b[^>]*>(.*?)</svg>", text, re.S)
        inner = re.sub(r">\s+<", "><", m.group(1)).strip()
        tags = set(re.findall(r"<([a-z]+)\b", inner))
        if not inner or not tags <= SAFE_TAGS or re.search(r"\b(on[a-z]+|href|style)\s*=", inner, re.I):
            problems.append("%s contains something other than plain shapes" % name)
            continue
        icons[name] = inner
    if problems:
        print("icons.js NOT written:")
        for p in problems:
            print("   ", p)
        return 1
    body = json.dumps(icons, ensure_ascii=False, indent=1)
    text = (
        "// Generated file - do not edit. Regenerate with scripts/build_site_icons.py.\n"
        "// Lucide %s  https://lucide.dev  ISC License, Copyright (c) Lucide Icons Contributors.\n"
        "// Some Lucide icons are derived from the Feather project (MIT).\n"
        "// Each value is the inner SVG of one icon for a 24 x 24 view box, drawn with the current text colour.\n"
        "export const LUCIDE_VERSION = %s;\n\nexport const ICONS = Object.freeze(%s);\n" % (version, json.dumps(version), body)
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print("wrote %s - %d icons from lucide-static %s, %d bytes" % (OUT.relative_to(PROJECT_ROOT), len(icons), version, len(text.encode("utf-8"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
