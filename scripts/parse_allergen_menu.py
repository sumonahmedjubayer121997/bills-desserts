#!/usr/bin/env python3
"""Parse saved Ten Kites (viewthe.menu) menu pages into structured JSON.

Usage: python -I parse_allergen_menu.py <saved_menu.html> [<saved_menu.html> ...]
Reads each saved page and writes one JSON file per page (same stem, .json) into
<project>/work/allergen/, plus a readable .txt summary next to it.
Nothing is fetched from the network; pages must already be saved under <project>/source/.
"""
import html
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOT = PROJECT_ROOT / "source"
OUT_DIR = PROJECT_ROOT / "work" / "allergen"


def clean(s):
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def attrs(tag):
    return dict(re.findall(r'(data-[a-z0-9-]+)="([^"]*)"', tag))


def split_popover(chunk):
    """Return (suitable_for, contains, may_contain, nutrition) from a recipe/byo chunk."""
    def block(cls):
        m = re.search(r'<div class="[^"]*%s[^"]*"[^>]*>(.*?)</div>\s*(?=<div|</div>)' % re.escape(cls), chunk, re.S)
        if not m:
            return []
        txt = clean(m.group(1))
        txt = re.sub(r"^(Suitable for|Contains|May Contain|May contain)\s*:?\s*", "", txt)
        # split on commas that are not inside brackets, e.g. "Gluten (Oats, Wheat)" stays one label
        return [x.strip() for x in re.split(r",\s*(?![^()]*\))", txt) if x.strip()]

    nutrition = {}
    for m in re.finditer(r'k10-popover__nutrient-name[^>]*>(.*?)</td>\s*<td[^>]*k10-popover__nutrient-val[^>]*>(.*?)</td>', chunk, re.S):
        nutrition[clean(m.group(1))] = clean(m.group(2))
    return block("k10-popover__labels_suitable"), block("k10-popover__labels_contain"), block("k10-popover__labels_may"), nutrition


def parse_item(chunk, kind):
    opening = re.match(r'<div\b[^>]*>', chunk)
    a = attrs(opening.group(0)) if opening else {}
    name = re.search(r'k10-(?:recipe|byo-item)__name[^>]*>(.*?)</(?:span|div)>', chunk, re.S)
    desc = re.search(r'k10-(?:recipe|byo-item)__description[^>]*>(.*?)</div>', chunk, re.S)
    if not desc:
        desc = re.search(r'k10-(?:recipe|byo-item)__desc[^>]*>(.*?)</div>', chunk, re.S)
    price = re.search(r'k10-(?:recipe|byo-item)__col_price[^>]*>(.*?)</div>', chunk, re.S)
    suitable, contains, may, nutrition = split_popover(chunk)
    icons = [clean(x) for x in re.findall(r'(?:data-label-desc|title)="([^"]*)"', chunk)]
    icons = [x for x in dict.fromkeys(icons) if x and x not in ("Allergen information",)]
    return {
        "kind": kind,
        "recipe_id": a.get("data-recipe-id"),
        "order": a.get("data-recipe-order"),
        "name": clean(name.group(1)) if name else None,
        "description": clean(desc.group(1)) if desc else None,
        "price_text": clean(price.group(1)) if price else None,
        "suitable_for": suitable,
        "contains": contains,
        "may_contain": may,
        "label_ids": a.get("data-labels", ""),
        "all_label_ids": a.get("data-all-labels", ""),
        "no_may_label_ids": a.get("data-no-may-labels", ""),
        "icon_labels": icons,
        "nutrition_per_portion": nutrition,
    }


def parse_page(path):
    h = path.read_text(encoding="utf-8", errors="replace")
    title = re.search(r"<title>(.*?)</title>", h, re.S)
    desc = re.search(r'<meta name="description" content="([^"]*)"', h)
    labels = {}
    for m in re.finditer(r'<[^>]*data-label-id="([^"]*)"[^>]*data-label-name="([^"]*)"', h):
        labels[m.group(1)] = clean(m.group(2))
    for m in re.finditer(r'<[^>]*data-label-name="([^"]*)"[^>]*data-label-id="([^"]*)"', h):
        labels[m.group(2)] = clean(m.group(1))
    body = h[h.find("k10-all-courses"):] if "k10-all-courses" in h else h
    heads = [m.start() for m in re.finditer(r'<div class="\s*k10-course\s+k10-course_level_(\d)\s*"', body)]
    courses = []
    parent = None
    for i, start in enumerate(heads):
        end = heads[i + 1] if i + 1 < len(heads) else len(body)
        block = body[start:end]
        level = re.match(r'<div class="\s*k10-course\s+k10-course_level_(\d)\s*"', block).group(1)
        nm = re.search(r'k10-course__name-text[^>]*>(.*?)</div>', block, re.S)
        sp = re.search(r'k10-course__sell-price[^>]*>(.*?)</div>', block, re.S)
        sec = attrs(re.match(r'<div\b[^>]*>', block).group(0))
        items = []
        parts = re.split(r'(?=<div class="k10-(?:recipe|byo__item)\s)', block)
        for part in parts:
            if re.match(r'<div class="k10-recipe\s+k10-byo\s', part):
                items.append(parse_item(part, "byo_group"))
            elif part.startswith('<div class="k10-recipe'):
                items.append(parse_item(part, "recipe"))
            elif part.startswith('<div class="k10-byo__item'):
                items.append(parse_item(part, "byo_item"))
        if int(level) == 1:
            parent = clean(nm.group(1)) if nm else None
        courses.append({
            "level": int(level), "parent_section": parent if int(level) > 1 else None,
            "name": clean(nm.group(1)) if nm else None,
            "sell_price_text": clean(sp.group(1)) if sp else None,
            "section_identifier": sec.get("data-menu-section-identifier"),
            "section_name_attr": sec.get("data-menu-section-name"),
            "items": items,
        })
    return {
        "file": path.name,
        "menu_title": html.unescape(clean(title.group(1))) if title else None,
        "menu_description": html.unescape(desc.group(1)) if desc else None,
        "menu_identifier": (re.search(r"mguid=([0-9a-f-]{36})", h) or [None, None])[1],
        "label_definitions": labels,
        "courses": courses,
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for arg in sys.argv[1:]:
        src = Path(arg).resolve()
        if SOURCE_ROOT not in src.parents:
            raise SystemExit("refusing to read outside %s: %s" % (SOURCE_ROOT, src))
        data = parse_page(src)
        out_json = OUT_DIR / (src.stem + ".json")
        out_txt = OUT_DIR / (src.stem + ".txt")
        if OUT_DIR not in out_json.resolve().parents or OUT_DIR not in out_txt.resolve().parents:
            raise SystemExit("refusing to write outside %s" % OUT_DIR)
        out_json.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        lines = ["# %s  (%s)" % (data["menu_title"], data["menu_identifier"]),
                 "description: %s" % data["menu_description"]]
        for c in data["courses"]:
            lines.append("\n## [%s] %s%s%s" % (c["level"], c["name"], ("  (in: %s)" % c["parent_section"]) if c.get("parent_section") else "",
                                                ("  | %s" % c["sell_price_text"]) if c["sell_price_text"] else ""))
            for it in c["items"]:
                lines.append("- %s %s | price=%s" % ({"recipe": "*", "byo_item": "~", "byo_group": "+"}[it["kind"]], it["name"], it["price_text"]))
                lines.append("    desc: %s" % it["description"])
                lines.append("    suitable_for=%s | contains=%s | may_contain=%s | nutrition=%s" % (
                    it["suitable_for"], it["contains"], it["may_contain"], it["nutrition_per_portion"]))
        out_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("%-34s courses=%d items=%d" % (data["menu_title"], len(data["courses"]),
                                             sum(len(c["items"]) for c in data["courses"])))


if __name__ == "__main__":
    main()
