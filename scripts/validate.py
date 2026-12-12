#!/usr/bin/env python3
"""Validate the master JSON database and verify it against the sources it was built from.

Sections
  S  structure      — strict UTF-8 + JSON parse, required keys, unique/sequential ids, references between records,
                      null <-> missing_fields consistency, allergen rules, forced-null fields, AI labelling, totals,
                      the 26 reviewed pages and the head-chef list.
  C  completeness   — every transcribed sheet block and every downloaded spec image is either referenced by a record
                      (dessert / component / appendix item) or explicitly listed below as reviewed-not-a-dessert;
                      every gallery button of the document whose label or title contains a sweet/dessert word is
                      either referenced or explicitly classified.
  T  transcripts    — every verbatim string in the database must appear in the reviewed transcripts (or the PDF text
                      layer for PDF-only records), and every ingredient line in the transcripts must appear in the
                      database (nothing dropped).
  A  allergens      — every allergen entry is re-checked against the saved official Allergen Checker HTML with an
                      independent parser; label ids <-> parsed labels are compared on every item of every saved menu.
  E  exports        — the SQL data file is parsed as data and compared with the JSON, then re-inserted with bound
                      parameters into a fresh database (foreign keys, counts, one-parent rules, schema text);
                      CSV and XLSX must contain every dessert.

No SQL statement is built from data: every statement executed here is a short fixed literal and rows of the data
file are only ever passed as bound parameters.

Reads only inside the project directory. Writes deliverables/bills_desserts_validation_report.json.
Usage: python3 -I validate.py      (exit code 0 = no failed check)
"""
import csv
import html as htmlmod
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
WORK_DIR = PROJECT_ROOT / "work"
OUT_DIR = PROJECT_ROOT / "deliverables"
SOURCE_DIR = PROJECT_ROOT / "source"
DB_FILE = OUT_DIR / "bills_desserts_database.json"
SCHEMA_FILE = OUT_DIR / "bills_desserts_schema.sql"
DATA_FILE = OUT_DIR / "bills_desserts_data.sql"
CSV_FILE = OUT_DIR / "bills_desserts_database.csv"
XLSX_FILE = OUT_DIR / "bills_desserts_database.xlsx"
REPORT_FILE = OUT_DIR / "bills_desserts_validation_report.json"
MANUAL_FILE = OUT_DIR / "bills_desserts_kitchen_training_manual.md"
QUICK_FILE = OUT_DIR / "bills_desserts_quick_reference_sheets.md"
PAPER_FILE = OUT_DIR / "bills_desserts_new_starter_assessment.md"
KEY_FILE = OUT_DIR / "bills_desserts_new_starter_answer_key.md"
JSON_QUESTIONS_FILE = OUT_DIR / "bills_desserts_assessment_questions.json"
JSON_KEY_FILE = OUT_DIR / "bills_desserts_assessment_answer_key.json"
TRANSCRIPT_DIR = WORK_DIR / "transcripts"
PDFTEXT_DIR = WORK_DIR / "pdftext"
ALLERGEN_HTML_DIR = SOURCE_DIR / "linked" / "allergen"
ALLERGEN_JSON_DIR = WORK_DIR / "allergen"

sys.path.insert(0, str(SCRIPTS_DIR))

import build_database as bd  # noqa: E402
from export_sql import AUTO_ID_FIRST, TABLES, build_rows, create_schema, dump_blocks, fill_blocks, parse_dump  # noqa: E402

MISSING = "Not specified in source"
RECORD_TYPES = ("core_dessert", "additional_dessert", "section_variant", "delivery_variant", "legacy_pdf", "name_only")
VARIANT_TYPES = ("section_variant", "delivery_variant")
REQUIRED_DESSERT_KEYS = [
    "id", "name", "record_type", "parent_dessert_id", "menu_section", "description", "ingredients", "components", "garnishes",
    "allergens", "allergen_status", "dietary_information", "preparation", "cooking_instructions", "plating_instructions",
    "presentation_standards", "serving_temperature", "storage_requirements", "portion_size", "price", "special_service_instructions",
    "official_information", "training_notes", "quality_checklist", "conflicts_and_flags", "source", "verification_status", "missing_fields",
]
REQUIRED_SOURCE_KEYS = ("url", "page_reference", "spec_images", "pdf_sources", "document_url")
FORCED_NULL = ("serving_temperature", "price", "storage_requirements")   # never stated anywhere in the source
ALLERGEN_STATUSES = ("official_allergen_checker", "no_confirmed_published_entry", "no_published_entry")
ALLOWED_HOSTS = ("view.pagetiger.com", "bills-restaurants.pagetiger.com", "viewthe.menu")
APPENDIX_STATUSES = ("transcribed", "pdf_text_verified_against_sheet_image", "pdf_text_only", "spec_sheet_in_source_not_transcribed")

RESULTS = []


def check(cid, name, problems, detail="", warn=False):
    """Record one check. `problems` lists what is wrong; an empty list means the check passed."""
    problems = [str(p) for p in problems]
    status = "pass" if not problems else ("warn" if warn else "fail")
    RESULTS.append({"id": cid, "name": name, "status": status, "detail": detail,
                    "problem_count": len(problems), "problems": problems[:300]})


# ------------------------------------------------------------------------------------------------ helpers
_CHAR_MAP = {"’": "'", "‘": "'", "′": "'", "´": "'", "`": "'", "“": '"', "”": '"', "º": "°", "˚": "°",
             "–": "-", "—": "-", "‐": "-", "‑": "-", "×": "x", "ﬁ": "fi"}
_RED_RE = re.compile(r"\[/?red[^\]]*\]")
_GLYPH_RE = re.compile(r"[❶❷❸❹❺❻❼❽❾❿①-⑳]")
_UNIT_RE = re.compile(r"(\d) (g|ml|kg|l)(?= )")


def norm(text):
    """Lower-case, unify quotes / dashes / degree signs, drop [red] markers and punctuation, collapse whitespace."""
    s = str(text).lower()
    for a, b in _CHAR_MAP.items():
        s = s.replace(a, b)
    s = _RED_RE.sub(" ", s)
    s = _GLYPH_RE.sub(" ", s)
    s = re.sub(r"[^a-z0-9%°./¼½¾⅓⅔]+", " ", s)
    s = _UNIT_RE.sub(r"\1\2", s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(text):
    return [t.rstrip("s") if len(t) > 3 else t for t in norm(text).split()]


def found(text, haystack):
    """'exact' when the whole normalised string occurs; 'parts' when every line of it occurs; else None."""
    n = norm(text)
    if not n:
        return "exact"
    if n in haystack:
        return "exact"
    parts = [norm(x) for x in str(text).split("\n")]
    parts = [p for p in parts if p] or [n]
    if all(p in haystack for p in parts):
        return "parts"
    return None


_PDF_INDEX = {}


def found_wrapped(text, haystack, max_gap=12):
    """PDF text layers interleave columns, so one printed line can be split by the words of the line beside it:
    every word must occur in order, with no more than `max_gap` words between consecutive words."""
    if haystack not in _PDF_INDEX:
        pos = {}
        for i, t in enumerate(haystack.split()):
            pos.setdefault(t, []).append(i)
        _PDF_INDEX[haystack] = pos
    pos = _PDF_INDEX[haystack]
    words = norm(text).split()
    reach = set(pos.get(words[0], [])) if words else {-1}      # the first word may occur anywhere
    for w in words[1:]:
        reach = {p for p in pos.get(w, []) if any(0 <= p - q - 1 <= max_gap for q in reach)}
        if not reach:
            return False
    return True


LOCAL_RE = re.compile(r"p(\d{2})_g(\d+)_(\d{2})_")


def image_key(path):
    m = LOCAL_RE.search(Path(path or "").name)
    return (int(m.group(1)), m.group(2), int(m.group(3))) if m else None


def record_images(rec, primary_only=False):
    src = rec.get("source") or rec
    keys = [image_key(i.get("local_file")) for i in src.get("spec_images") or []]
    if not primary_only:
        for extra in src.get("also_listed_on") or []:
            keys += [image_key(i.get("local_file")) for i in extra.get("spec_images") or []]
    return [k for k in keys if k]


def id_series(prefix, n):
    return ["%s-%03d" % (prefix, i) for i in range(1, n + 1)]


def url_host(url):
    m = re.match(r"https?://([^/]+)", url or "")
    return m.group(1).lower() if m else None


def squash(sql):
    return re.sub(r"\s+", "", sql).rstrip(";").lower()


# ----------------------------------------------------------------------------- transcripts
FILE_RE = re.compile(r"^## FILE: p(\d{2})_g(\d+)_(\d{2})_\S+", re.M)
SECTION_RE = re.compile(r"^### (Ingredients|Crockery / MEP|Method|Step captions|Photos|Uncertainties)\b.*$", re.M)
CORE_RE = re.compile(r'^## DESSERT-\d+ label ".*?" — gallery (\d+)\n(.*?)(?=^## DESSERT-|\Z)', re.M | re.S)
CORE_IMG_RE = re.compile(r"^### image (\d+):.*$", re.M)
META_LINE_RE = re.compile(r"^(not present|no ingredients|table with columns|rows verbatim|none\b|see below|ingredients section|empty)", re.I)
TRAIL_NOTE_RE = re.compile(r"\s*\([^()]*\b(?:as printed|see |sic|note)\b[^()]*\)\s*$")


def split_sections(text):
    out, marks = {}, [(m.start(), m.group(1)) for m in SECTION_RE.finditer(text)]
    for i, (pos, name) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        out[name] = text[pos:end]
    return out


def load_blocks():
    """(page, gallery, item index) -> transcript block of one spec-sheet image."""
    blocks = {}
    for f in sorted(TRANSCRIPT_DIR.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        if f.name == "p05_core.md":
            for m in CORE_RE.finditer(text):
                gallery, body = m.group(1), m.group(2)
                starts = [x.start() for x in CORE_IMG_RE.finditer(body)]
                for n, start in enumerate(starts, start=1):
                    end = starts[n] if n < len(starts) else len(body)
                    blocks[(5, gallery, n)] = {"file": f.name, "text": body[start:end], "style": "core"}
            continue
        marks = list(FILE_RE.finditer(text))
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            body = text[m.start():end].split("\n## COVERAGE")[0]
            blocks[(int(m.group(1)), m.group(2), int(m.group(3)))] = {"file": f.name, "text": body, "style": "helper"}
    return blocks


def ingredient_lines(block):
    """(lines printed in the INGREDIENTS box, ingredients_present)."""
    if block["style"] == "core":
        m = re.search(r"^INGREDIENTS\s*$(.*?)(?=^CROCKERY:)", block["text"], re.M | re.S)
        lines = [x[2:].strip() for x in (m.group(1).splitlines() if m else []) if x.startswith("- ")]
        return [_RED_RE.sub("", x).strip() for x in lines], bool(lines)
    sect = split_sections(block["text"]).get("Ingredients", "")
    body = sect.split("\n", 1)[1] if "\n" in sect else ""
    lines = []
    for raw in body.splitlines():
        s = _RED_RE.sub("", raw).strip()
        if not s or META_LINE_RE.match(s) or (s.startswith("(") and s.endswith(")") and not re.match(r"\(\d", s)):
            continue                                       # a line wholly in brackets is a transcriber note unless it starts with a quantity
        s = re.sub(r"\s*\((?:header row|group row|quantity cells)[^)]*\)\s*$", "", s)
        s = s.lstrip("-• ").strip()
        if s:
            lines.append(s)
    return lines, not META_LINE_RE.match(body.strip())


def transcript_line_ok(line, hay):
    """A line printed in an INGREDIENTS box must be represented in the normalised record text `hay`."""
    s = TRAIL_NOTE_RE.sub("", line).strip()
    if " — " in s:                                     # table row "1 / 2 / 4 — item" or a transcriber annotation
        left, _, right = s.partition(" — ")
        if re.fullmatch(r"[\d./ ]+", left.strip()):
            toks = [t for t in norm(left).split() if t != "/"]
            return found(right, hay) is not None and all(t in hay.split() for t in toks)
        return found(left, hay) is not None or found(right, hay) is not None
    if found(s, hay) is not None:
        return True
    return ":" in s and found(s.split(":", 1)[1], hay) is not None     # variant header "NAME: quantity item"


def load_pdftext():
    files = {}
    for f in sorted(PDFTEXT_DIR.glob("*.txt")):
        files[f.name.replace(".txt", "")] = norm(f.read_text(encoding="utf-8", errors="replace"))
    return files


def pdf_haystack(rec, pdf_texts, whole):
    names = [Path(p.get("local_file") or "").name[:-4] for p in (rec.get("source") or rec).get("pdf_sources") or []]
    parts = [pdf_texts[n] for n in names if n in pdf_texts]
    return " ".join(parts) if parts else whole


# ---------------------------------------------------------------------- reviewed, NOT desserts
def seq(a, b, text):
    return {i: text for i in range(a, b + 1)}


# Every downloaded spec image that no record references, with what the sheet actually is (read on contact sheets).
NOT_DESSERT_SHEETS = {
    (1, "322928"): {**seq(1, 2, "Halloumi (starter, + step-by-step)"), **seq(3, 4, "Smoked Salmon Pate (starter)"),
                    **seq(5, 6, "Set Corn Ribs / Chilli Corn Ribs (starter)"), **seq(7, 8, "Chicken & Sesame Dumplings (starter)"),
                    **seq(9, 10, "Bill's Classic Burger (main)"), 11: "Chargrilled Minute Steak (main)", **seq(12, 13, "Macaroni and Cheese (main)"),
                    **seq(14, 15, "Fish Goujons and Fries (main)"), **seq(16, 17, "Santorini Salad (main)"),
                    **seq(18, 19, "Vegan Santorini Salad (main)"), **seq(20, 21, "Milanese Caesar (main)"),
                    30: "Batch - Smoked Salmon Pate (savoury batch)", **seq(31, 32, "GF Smoked Salmon Pate (starter)"),
                    33: "GF Chargrilled Minute Steak (main)", **seq(34, 35, "GF Bill's Classic Burger (main)"),
                    36: "Batch - Chicken Milanese (savoury batch)"},
    (1, "322929"): {**seq(1, 2, "Crispy Calamari (starter)"), **seq(3, 4, "Smoked Salmon Pate (starter)"), **seq(5, 6, "Set Chicken Pate (starter)"),
                    **seq(7, 8, "Set Corn Ribs (starter)"), **seq(9, 10, "Set Onion Tatin (savoury starter)"),
                    11: "Chargrilled Moroccan Chicken (main)", **seq(12, 13, "Bill's Classic Burger (main)"), 14: "Chargrilled Minute Steak (main)",
                    **seq(15, 16, "Macaroni and Cheese (main)"), **seq(17, 18, "Fish Goujons and Fries (main)"),
                    25: "Batch - Smoked Salmon Pate (savoury batch)", **seq(26, 27, "GF Pate (starter)"),
                    28: "Roast Squash Hummus & Flatbread (starter)", **seq(29, 30, "GF Smoked Salmon Pate (starter)"),
                    31: "GF Chargrilled Minute Steak (main)", **seq(32, 33, "GF Bill's Classic Burger (main)")},
    (1, "322930"): {1: "'PDR WORKING BREAKFAST' title card", 2: "Private Dining - Breakfast Buffet Quantities (text slide)",
                    **seq(3, 4, "Private Dining - Breakfast Buffet layout photo (rolls, yoghurt & granola, berries, juices)"),
                    5: "Sausage Roll", 6: "Bacon Roll", **seq(7, 8, "Yoghurt, Berries & Granola (breakfast)"),
                    9: "Apple and Orange Juice (breakfast-buffet drink)", 10: "'PDR WORKING LUNCH' title card",
                    11: "Private Dining - Lunch Buffet Quantities (text slide, savoury list)", 13: "Lunch Buffet layout photo (savoury)",
                    15: "Bill's Spiced Tortillas", **seq(16, 17, "Korean Fried Cauliflower"), 18: "Chicken Sandwich", 19: "Vegan Sandwich",
                    20: "CP Plain Caesar", 21: "Q Classic Caesar - step by step", **seq(22, 23, "Vegan Santorini Salad"),
                    **seq(24, 25, "Macaroni Cheese"), 26: "Fries and Sweet Potato Fries"},
    (8, "323046"): {2: "Berry and Maple Porridge - step by step (breakfast)"},
    (8, "323049"): {2: "Fruit Pancake 3 Stack - step by step (breakfast)", 3: "Fruit Pancakes 5 Stack (breakfast)", 4: "Fruit Pancakes 5 Stack - step by step"},
    (8, "323051"): {2: "Chocolate Orange Pancakes - step by step (breakfast)", 3: "Chocolate Orange Pancakes - 5 Stack", 4: "Chocolate Orange Pancakes 5 Stack - step by step"},
    (8, "323052"): {2: "Biscoff Pancakes - 3 Stack step by step (breakfast)", 3: "Biscoff Pancakes 5 Stack", 4: "Biscoff Pancakes - step by step"},
    (8, "323053"): {2: "Granola Bowl - step by step (breakfast)"},
    (8, "323054"): {2: "Granola Pancake 3 Stack - step by step (breakfast)", 3: "Granola Pancakes 5 Stack", 4: "Granola Pancakes 5 Stack - step by step"},
    (11, "323126"): {1: "B - Pesto Oil (button wrongly titled 'BATCH - COFFEE CREAM (1)'; savoury)"},
    (12, "323171"): {1: "B - Vegan Mint Yoghurt (savoury sauce)"},
    (16, "323270"): seq(1, 2, "Kids Mains (spec + step-by-step)"),
    (16, "323275"): seq(1, 2, "Fries & Extras (spec + step-by-step)"),
    (24, "323385"): {1: "'PDR WORKING BREAKFAST' title card", 2: "Private Dining - Breakfast Buffet Quantities (text slide)",
                     3: "Private Dining - Breakfast Buffet layout photo", 4: "Sausage Focaccia Fingers", 5: "Bacon Focaccia",
                     6: "GF VG Bacon Roll", 9: "Hash Brown Portions with Dip", 10: "Apple and Orange Juice (drink)"},
    (24, "323386"): {1: "'PDR WORKING LUNCH' title card", **seq(3, 5, "Private Dining - Lunch Buffet layout photo (savoury)"),
                     7: "Bill's Spiced Tortillas", **seq(8, 9, "Mac & Cheese"), 10: "Chicken Sandwich",
                     11: "Ham, Cheese and Tomato Chutney Sandwich", 12: "Caprese Sandwich", 13: "Shiitake Shawarma Sandwich",
                     14: "Caesar Salad - Working Lunch", 15: "Classic Caesar - step by step", 16: "House Salad",
                     17: "Chicken & Sesame Dumplings", 18: "Fries"},
    (24, "323387"): {1: "Batch - Chimichurri", 2: "How To - Pork Belly Bites", 4: "Batch - Lime Mayo", 5: "How To - Chorizo Mince"},
}

# Sheets downloaded during the completeness re-check (not in the asset manifest), read at full resolution: none is a dessert.
EXTRA_REVIEWED_SHEETS = {
    (20, "323341", 1): "GF Kids Breakfast (sourdough, sausage, tomato, egg, beans)",
    (20, "323342", 1): "GF Kids Toast / With Beans",
    (20, "323343", 1): "GF Kids Eggs on Toast",
    (20, "323345", 1): "GF Toast, Butter & Jam (breakfast toast)",
}

# Gallery buttons of the document whose label / titles contain a sweet or dessert word but that are not referenced by a
# record: what they actually are (read from the document's menu feed; none is a dessert spec).
KEYWORD_RE = re.compile(
    r"dessert|pancake|doughnut|donut|brownie|tart|tatin|cheesecake|pudding|ice cream|ice-cream|sundae|syrup|jam|chocolate|choc\b|choc |caramel|"
    r"sweet|sugar|crepe|waffle|\bpie\b|\bmess\b|flowerpot|mousse|sorbet|lolly|jelly|cookie|biscuit|cake|tiramisu|meringue|curd|compote|"
    r"custard|cream|berr|strawb|raspb|fruit|wafer|honeycomb|fudge|toffee|profiterole|eclair|ganache|macar|trifle|affogato|gelato|sprinkl|"
    r"marshmallow|s'more|smore|biscoff|lotus|nutella|beet|peppercorn|pear|apple|crumble|souffle|baklava|panna cotta|\bfool\b|brulee|cannoli|"
    r"churro|pavlova|parfait|fritter|strudel|popsicle|glaze|icing|frosting|cupcake|muffin|flapjack|oaty|porridge|granola|yoghurt|yogurt|"
    r"rhubarb|peach|melon|mango|passion|lemon|orange|coconut|vanilla|almond|pistachio|\bdip\b|dough|pastry|\bbun\b|brioche|scone|toast|honey|"
    r"maple|bubble|crispy|banoffee", re.I)
NOT_DESSERT_BUTTONS = {
    (2, "322936"): "Halloumi (starter)", (2, "322935"): "Crispy Calamari (starter)", (2, "322942"): "Chorizo & chili miso honey (starter)",
    (2, "322950"): "Parsnip & apple soup (starter)", (2, "324087"): "Crispy sprouts (starter)",
    (3, "322958"): "Salmon, mash & prosecco hollandaise (main)", (3, "322967"): "Fish Pie (main)",
    (4, "322978"): "Fries and Sweet Potato Fries (side)", (4, "322984"): "Chip dips (side)",
    (6, "323001"): "Toast Butter & Jam (kids breakfast)", (6, "323003"): "Eggs on Toast (kids breakfast)", (6, "323007"): "Toast / With Beans (kids breakfast)",
    (6, "323009"): "Porridge (kids breakfast; appendix SWEET-017)", (6, "323011"): "Breakfast muffin (kids breakfast)",
    (6, "323016"): "Mac & cheese (kids main; button title wrongly says 'KIDS MACARONI')", (6, "323023"): "GF muffin (kids breakfast)",
    (7, "323028"): "Avo on sourdough (breakfast)", (7, "323029"): "Scrambled eggs sourdough (breakfast)", (7, "323030"): "Avo sourdough & eggs (breakfast)",
    (7, "323033"): "Toast & Jam (breakfast)", (7, "324086"): "Beetroot salmon crumpets (breakfast)",
    (8, "323047"): "Pancakes - Bacon 3/5 Stack (breakfast; appendix SWEET-018)", (8, "323048"): "Pancakes - Chicken & Bacon (breakfast; appendix SWEET-019)",
    (8, "323050"): "Toast & Jam (breakfast)",
    (10, "323075"): "B - Aleppo maple (savoury glaze)", (10, "323080"): "B - Creamed spinach", (10, "323086"): "B - Beetroot dressing",
    (10, "323088"): "B - Beetroot roasted", (10, "323087"): "B - Cooked Macaroni", (10, "323101"): "B - Caramelised onion jus",
    (10, "323105"): "B - Crispy feta", (10, "323106"): "B - Creamed spinach", (10, "323107"): "B - Fish pie",
    (11, "323124"): "B - Peppercorn sauce", (11, "323126"): "B - Pesto oil (button wrongly titled 'COFFEE CREAM')",
    (11, "324235"): "B - Harissa miso marinade", (11, "323147"): "B - Miso, harissa & honey",
    (12, "324243"): "B - Sprouts (crispy)", (12, "323171"): "B - Vegan mint yoghurt (savoury sauce)",
    (13, "323189"): "HT - Sourdough", (13, "323209"): "HT - Watermelon cuts (garnish how-to)",
    (14, "323210"): "GF Avocado on sourdough (breakfast)", (14, "323211"): "GF Squash, eggs & feta on sourdough (breakfast)",
    (14, "323212"): "GF Avocado on sourdough with egg (breakfast)", (14, "323213"): "GF Scrambled eggs on sourdough (breakfast)",
    (14, "323218"): "GF Fruit Pancakes 3/5 Stack (breakfast; appendix SWEET-025)", (14, "323220"): "GF VG Bacon Pancakes 3/5 Stack (breakfast; appendix SWEET-026)",
    (14, "323222"): "GF VG Fruit Pancakes 3/5 Stack (breakfast; appendix SWEET-027)", (14, "323223"): "GF VG Granola Pancakes 3/5 Stack (breakfast; appendix SWEET-028)",
    (14, "323225"): "GF Blueberry Pancakes with Bacon 3/5 Stack (breakfast; appendix SWEET-029)", (14, "323228"): "GF Toast & jam (breakfast)",
    (15, "323240"): "GF Chorizo & chilli miso honey (starter)", (15, "323249"): "GF Beetroot cured salmon (starter)",
    (15, "323253"): "GF Xmas sweet potato tart (savoury starter)",
    (16, "323254"): "Crispy Calamari (starter)", (16, "323255"): "Parsnip & apple soup (starter)", (16, "324295"): "Crispy sprouts (starter)",
    (16, "323266"): "Chicken wings buffalo / honey mustard (starter)", (16, "323265"): "Creamy slaw (side)",
    (16, "323269"): "Hot maple, bacon & feta loaded fries (side)", (16, "323271"): "VG hot maple, bacon & feta loaded fries (side)",
    (16, "323277"): "Chip dips (side)",
    (17, "323281"): "Streaky Bacon Pancakes, Deliveroo (breakfast; appendix SWEET-007)", (17, "323292"): "Chicken & bacon pancakes, Deliveroo (breakfast; appendix SWEET-008)",
    (17, "323293"): "Buttermilk Chicken & Bacon Pancakes, Deliveroo (breakfast; appendix SWEET-008)", (17, "323294"): "Avo on toast (breakfast)",
    (17, "324294"): "Beetroot cured salmon crumpets (breakfast)",
    (18, "323315"): "Miso salmon (burger / main)", (18, "323314"): "(Special) Bill's big double burger",
    (19, "323330"): "Macaroni and cheese (set-menu main)",
    (20, "323341"): "GF Kids Breakfast (button title wrongly says 'GF KIDS PANCAKES')", (20, "323342"): "GF Kids Toast (& Beans)",
    (20, "323343"): "GF Kids Eggs on Toast", (20, "323345"): "GF Toast, butter and jam",
    (21, "323347"): "Family shepherd's pie",
    (22, "323358"): "Halloumi fries (starter)", (22, "323359"): "Fries / Sweet Potato Fries (side)", (22, "323363"): "Creamy slaw (side)",
    (22, "323367"): "Creamed spinach & kale (side)",
    (23, "323380"): "Smoked cheese & peppercorn burger (+ garlic & soy mushrooms batch)", (23, "323381"): "Sweet onion and cheese flatbread (+ batch)",
    (25, "323393"): "Maple roasted root veg (side)",
    (26, "324246"): "Beetroot cured salmon starter", (26, "324248"): "Crispy camembert starter", (26, "324249"): "Roasted root veg (side)",
    (26, "324252"): "Parsnip & apple soup (starter)", (26, "324259"): "Miso marinated salmon (main)", (26, "324260"): "Beetroot tart (savoury main)",
}

# Buffet quantity / layout slides are attached to dessert records as extra sources; they carry no per-dish ingredient box.
BUFFET_SLIDES = {(1, "322930", 12), (1, "322930", 14), (24, "323386", 2), (24, "323386", 6)}


# ------------------------------------------------------------------------------------------ S: structure
def check_structure(db):
    desserts, components = db["desserts"], db["components"]
    dids = [d["id"] for d in desserts]
    cids = [c["id"] for c in components]
    known = set(dids) | set(cids)

    top_keys = ("restaurant", "document_title", "category", "source_url", "last_extracted", "schema_version", "total_desserts",
                "total_components", "counts_by_record_type", "conventions", "desserts", "components", "menus", "pages_reviewed",
                "allergen_menus", "conflicts_and_flags", "needs_head_chef_confirmation", "missing_information", "unresolved_references",
                "excluded_sweet_items", "scope_decisions", "glossary", "extraction_method")
    check("S02", "top-level keys present", [k for k in top_keys if k not in db], "%d document-level keys checked" % len(top_keys))
    check("S03", "dessert ids unique and sequential (DESSERT-001 … N)", [] if dids == id_series("DESSERT", len(dids)) else ["ids are not DESSERT-001…%03d" % len(dids)],
          "%d dessert records" % len(dids))
    check("S04", "component ids unique and sequential (COMP-001 … N)", [] if cids == id_series("COMP", len(cids)) else ["ids are not COMP-001…%03d" % len(cids)],
          "%d component records" % len(cids))
    appendix = db["excluded_sweet_items"]
    check("S05", "appendix ids unique and sequential (SWEET-001 … N)",
          [] if [a["id"] for a in appendix] == id_series("SWEET", len(appendix)) else ["appendix ids not sequential"], "%d excluded sweet items" % len(appendix))

    probs = []
    for d in desserts:
        missing = [k for k in REQUIRED_DESSERT_KEYS if k not in d]
        missing += ["source." + k for k in REQUIRED_SOURCE_KEYS if k not in (d.get("source") or {})]
        if missing:
            probs.append("%s lacks %s" % (d["id"], missing))
    for c in components:
        missing = [k for k in ("id", "name", "kind", "ingredients", "preparation_steps", "source", "verification_status", "missing_fields") if k not in c]
        missing += ["source." + k for k in REQUIRED_SOURCE_KEYS if k not in (c.get("source") or {})]
        if missing:
            probs.append("%s lacks %s" % (c["id"], missing))
    check("S06", "every record has the required fields (incl. source.url, page_reference, verification_status)", probs,
          "%d required keys per dessert checked" % len(REQUIRED_DESSERT_KEYS))

    probs = []
    for d in desserts:
        nulls = [f for f in bd.EXTRACTION_FIELDS if d.get(f) is None]
        if sorted(nulls) != sorted(d["missing_fields"]):
            probs.append("%s missing_fields %s != null fields %s" % (d["id"], d["missing_fields"], nulls))
        if d.get("missing_field_count") != len(d["missing_fields"]):
            probs.append("%s missing_field_count mismatch" % d["id"])
    for c in components:
        nulls = [f for f in ("ingredients", "preparation_steps", "storage_requirements", "allergens") if c.get(f) is None]
        if sorted(nulls) != sorted(c["missing_fields"]):
            probs.append("%s missing_fields %s != null fields %s" % (c["id"], c["missing_fields"], nulls))
    check("S07", "every null field is listed in missing_fields and vice versa (consistent 'Not specified in source')", probs,
          "fields tracked: %s" % ", ".join(bd.EXTRACTION_FIELDS))

    probs = []
    for d in desserts:
        rt = d["record_type"]
        if rt not in RECORD_TYPES:
            probs.append("%s bad record_type %s" % (d["id"], rt))
        if d["parent_dessert_id"] and d["parent_dessert_id"] not in dids:
            probs.append("%s unknown parent %s" % (d["id"], d["parent_dessert_id"]))
        if rt in VARIANT_TYPES and not d["parent_dessert_id"]:
            probs.append("%s variant without parent" % d["id"])
        if d["parent_dessert_id"] == d["id"]:
            probs.append("%s is its own parent" % d["id"])
        for c in d["components"] or []:
            if c.get("component_id") and c["component_id"] not in cids:
                probs.append("%s unknown component %s" % (d["id"], c["component_id"]))
            if c.get("related_dessert_id") and c["related_dessert_id"] not in dids:
                probs.append("%s unknown related dessert %s" % (d["id"], c["related_dessert_id"]))
        for p in d["preparation"] or []:
            if p["type"] == "component_reference" and p["component_id"] not in cids:
                probs.append("%s preparation references unknown component %s" % (d["id"], p["component_id"]))
        lines = set(d["ingredients"] or []) | {x for v in d["variants"] or [] for x in v["ingredients"]}
        for v in d["variants"] or []:
            # an option's name is never presented as printed text unless the record says on what it is based
            if not v.get("name_basis"):
                probs.append("%s option %r has no name_basis statement" % (d["id"], v["name"]))
            if (d["official_information"] or {}).get("variants") != d["variants"]:
                probs.append("%s official_information.variants differs from variants" % d["id"])
        for c in d["components"] or []:
            if c["ingredient_line"] not in lines:
                probs.append("%s component link line not in ingredients: %s" % (d["id"], c["ingredient_line"]))
        if [x["line"] for x in d["ingredients_structured"] or []] != (d["ingredients"] or []):
            probs.append("%s ingredients_structured != ingredients" % d["id"])
        evidence = bool(d["source"]["spec_images"]) or bool(d["source"]["pdf_sources"])
        if not evidence and rt != "name_only":
            probs.append("%s has no source image or PDF" % d["id"])
    for c in components:
        for sub in c.get("components") or []:
            if sub.get("component_id") not in cids:
                probs.append("%s references unknown component %s" % (c["id"], sub.get("component_id")))
        if not c["source"]["spec_images"] and not c["source"]["pdf_sources"]:
            probs.append("%s has no source image or PDF" % c["id"])
    check("S08", "record types valid, parents / components / related desserts all resolve, ingredient lines consistent, every record has source evidence", probs,
          "core=%d additional=%d section_variant=%d delivery_variant=%d legacy_pdf=%d name_only=%d" % tuple(
              db["counts_by_record_type"].get(k, 0) for k in RECORD_TYPES))

    core = [d for d in desserts if d["record_type"] == "core_dessert"]
    check("S09", "exactly 17 core desserts, each sourced from the 'DESSERTS SPECS' page (page 5)",
          [] if len(core) == 17 and all(d["source"].get("page_number") == 5 for d in core) else ["core count %d" % len(core)],
          "the page-5 dessert list has 17 galleries")

    counts = Counter(d["record_type"] for d in desserts)
    probs = []
    if db["total_desserts"] != len(desserts):
        probs.append("total_desserts %s != %d" % (db["total_desserts"], len(desserts)))
    if db["total_components"] != len(components):
        probs.append("total_components %s != %d" % (db["total_components"], len(components)))
    if dict(counts) != {k: v for k, v in db["counts_by_record_type"].items() if v}:
        probs.append("counts_by_record_type mismatch %s" % dict(counts))
    check("S10", "totals match the record lists", probs, "total_desserts=%s total_components=%s" % (db["total_desserts"], db["total_components"]))

    plain = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    names = Counter(plain(d["name"]) for d in desserts)
    appendix_names = {plain(a["name"]) for a in appendix}
    check("S11", "no duplicate dessert names and no dessert name reused in the excluded-sweets appendix",
          ["duplicate: %s" % n for n, k in names.items() if k > 1] + ["name in both lists: %s" % n for n in names if n in appendix_names],
          "compared case/punctuation-insensitive")

    probs = []
    for rec in desserts + components:
        src = rec["source"]
        urls = [src.get("url")] + [i.get("url") for i in src["spec_images"]] + [p.get("url") for p in src["pdf_sources"] or []]
        urls += [i.get("url") for x in src.get("also_listed_on") or [] for i in x["spec_images"]]
        for u in urls:
            if u is not None and (not str(u).startswith("https://") or url_host(u) not in ALLOWED_HOSTS):
                probs.append("%s unexpected url %s" % (rec["id"], u))
        if not src.get("url"):
            probs.append("%s has no source url" % rec["id"])
        if not src.get("page_reference"):
            probs.append("%s has no page reference" % rec["id"])
        if not (rec["verification_status"] or {}).get("spec_text"):
            probs.append("%s has no verification status" % rec["id"])
        for img in src["spec_images"] + [i for x in src.get("also_listed_on") or [] for i in x["spec_images"]]:
            if img.get("local_file") and not img.get("url"):
                probs.append("%s image without url: %s" % (rec["id"], img.get("local_file")))
    check("S12", "every record has a source url, page reference and verification status; urls use the source hosts only", probs,
          "allowed hosts: %s" % ", ".join(ALLOWED_HOSTS))

    menus_by_code = {m["menu_code"] for m in db["allergen_menus"]}
    probs, n_entries, n_high = [], 0, 0
    for d in desserts:
        a = d["allergens"]
        st = d["allergen_status"]
        if st not in ALLERGEN_STATUSES:
            probs.append("%s bad allergen_status %s" % (d["id"], st))
        if (a is None) != (st == "no_published_entry"):
            probs.append("%s allergens null but status %s (or vice versa)" % (d["id"], st))
        if a is None:
            if d["allergen_note"] is None:
                probs.append("%s missing allergen_note" % d["id"])
            continue
        entries = a["menu_items"]
        high = [e for e in entries if e["match_confidence"] == "high"]
        n_entries, n_high = n_entries + len(entries), n_high + len(high)
        if len({(e["menu_code"], e["recipe_id"], e["section"]) for e in entries}) != len(entries):
            probs.append("%s duplicate allergen menu entry" % d["id"])
        for e in entries:
            if e["menu_code"] not in menus_by_code:
                probs.append("%s allergen menu %s not in allergen_menus" % (d["id"], e["menu_code"]))
            if e["match_confidence"] not in ("high", "medium", "low") or not str(e["recipe_id"]).isdigit():
                probs.append("%s bad match confidence / recipe id" % d["id"])
        if high:
            if st != "official_allergen_checker" or d["allergen_match_confidence"] not in ("high", "mixed"):
                probs.append("%s has high-confidence entries but status %s" % (d["id"], st))
            if a["varies_by_menu_item"]:
                if a["contains"] is not None or a["suitable_for"] is not None:
                    probs.append("%s labels vary between menu items but a single label list is given" % d["id"])
            else:
                labels = set(a["contains"] or []) | set(a["may_contain"] or [])
                for e in high:
                    if not set(e["contains"]) <= labels or not set(e["may_contain"]) <= labels or not set(e["suitable_for"]) <= set(a["suitable_for"] or []):
                        probs.append("%s labels of %s missing from the dessert-level list" % (d["id"], e["menu_item_name"]))
                if sorted(set(a["contains"] or [])) != sorted({x for e in high for x in e["contains"]}):
                    probs.append("%s contains != union of matched entries" % d["id"])
                if sorted((d["dietary_information"] or {}).get("suitable_for") or []) != sorted(a["suitable_for"] or []):
                    probs.append("%s dietary suitable_for != allergen suitable_for" % d["id"])
        elif st == "official_allergen_checker":
            probs.append("%s status official without a high-confidence entry" % d["id"])
        if a["status"] != st:
            probs.append("%s allergens.status != allergen_status" % d["id"])
    check("S13", "allergen rules: labels only from high-confidence official matches (per menu item when they differ); null otherwise with a status and note", probs,
          "%d official menu entries (%d high-confidence) on %d desserts" % (n_entries, n_high, sum(1 for d in desserts if d["allergens"])))

    probs = []
    for d in desserts:
        for f in FORCED_NULL:
            if d.get(f) is not None:
                probs.append("%s %s is not null" % (d["id"], f))
    for c in components:
        if c.get("serving_temperature") is not None:
            probs.append("%s serving_temperature not null" % c["id"])
    check("S14", "serving temperature, price and dish storage are null everywhere (never stated in the source)", probs,
          "%d desserts, %d components" % (len(desserts), len(components)))

    probs, n_qc, n_spec = [], 0, 0
    for d in desserts:
        t = d["training_notes"]
        if not t.get("ai_generated") or "NOT official" not in t.get("disclaimer", ""):
            probs.append("%s training notes not labelled as AI-generated" % d["id"])
        if not t.get("summary"):
            probs.append("%s training summary empty" % d["id"])
        for i, q in enumerate(d["quality_checklist"] or [], start=1):
            n_qc += 1
            n_spec += q["basis"] == "spec"
            if q["basis"] not in ("spec", "general_kitchen_practice") or q["n"] != i:
                probs.append("%s QC %d bad basis / numbering" % (d["id"], i))
            label = "From the spec sheet" if q["basis"] == "spec" else "Suggested good practice (not in the spec)"
            if q["basis_label"] != label:
                probs.append("%s QC %d basis_label inconsistent" % (d["id"], i))
    for c in components:
        if not c.get("description_is_ai_summary") or not c["training_notes"].get("ai_generated"):
            probs.append("%s AI text not labelled" % c["id"])
    check("S15", "all training advice is labelled AI-generated / not official; QC items carry a valid basis", probs,
          "%d QC items: %d from the spec sheet, %d suggested good practice" % (n_qc, n_spec, n_qc - n_spec))

    pages = db["pages_reviewed"]
    probs = []
    if [p["page"] for p in pages] != list(range(1, 27)):
        probs.append("pages_reviewed is not 1..26")
    listed = {r for p in pages for r in p["records"]}
    page_records = {p["page"]: p["records"] for p in pages}
    for rec in desserts + components:
        src = rec["source"]
        on_pages = {src.get("page_number")} | {x["page"] for x in src.get("also_listed_on") or []}
        on_pages.discard(None)
        if rec["id"] in listed:
            for pg in on_pages:
                if rec["id"] not in page_records.get(pg, []):
                    probs.append("%s filed on page %s but not listed there" % (rec["id"], pg))
        elif on_pages:
            probs.append("%s has sheets on pages %s but is listed on no reviewed page" % (rec["id"], sorted(on_pages)))
    probs += ["pages_reviewed lists unknown record %s" % r for r in listed if r not in known]
    probs += ["page %s bad url/section" % p["page"] for p in pages
              if not str(p["url"]).startswith("https://bills-restaurants.pagetiger.com/ifchau/") or not p.get("section")]
    check("S16", "26 pages reviewed; every record is listed under each page where its sheet is filed", probs,
          "pages with dessert content: %s" % ", ".join(str(p["page"]) for p in pages if p["records"]))

    hc = db["needs_head_chef_confirmation"]
    probs = []
    if [h["id"] for h in hc] != ["HC-%02d" % i for i in range(1, len(hc) + 1)]:
        probs.append("head-chef ids not sequential")
    for h in hc:
        if not h.get("question") or not h.get("records"):
            probs.append("%s incomplete" % h["id"])
        probs += ["%s unknown record %s" % (h["id"], r) for r in h["records"] if r not in known]
    no_allergen = {d["id"] for d in desserts if d["allergen_status"] == "no_published_entry"}
    if set(next((h["records"] for h in hc if h["id"] == "HC-01"), [])) != no_allergen:
        probs.append("HC-01 does not list exactly the desserts without a published allergen entry")
    check("S17", "head-chef confirmation list complete (ids sequential, records resolve, allergen gaps all listed)", probs,
          "%d topics, %d record mentions" % (len(hc), sum(len(h["records"]) for h in hc)))

    probs = []
    for a in appendix:
        if a["spec_status"] not in APPENDIX_STATUSES:
            probs.append("%s bad spec_status %s" % (a["id"], a["spec_status"]))
        if not a.get("why_not_a_dessert"):
            probs.append("%s no reason" % a["id"])
        if a["spec_status"] == "transcribed" and not a.get("ingredients") and not a.get("method"):
            probs.append("%s transcribed but empty" % a["id"])
    for u in db["unresolved_references"]:
        probs += ["unresolved reference lists unknown record %s" % r for r in u["used_on"] if r not in known and r[0:1] in "DCS"]
    probs += ["flag on unknown record %s" % f["record_id"] for f in db["conflicts_and_flags"] if f["record_id"] not in known]
    probs += ["menu %s lists unknown dessert %s" % (m["menu_id"], r) for m in db["menus"] for r in m["dessert_records"] if r not in dids]
    probs += ["item without spec lists unknown record %s" % x["record_id"] for x in db["items_identified_without_spec"]
              if x["record_id"] is not None and x["record_id"] not in dids]
    check("S18", "appendix statuses valid with a reason; flags, unresolved references, menus and no-spec items resolve to records", probs,
          "%d appendix items, %d flags, %d unresolved references, %d menus" % (len(appendix), len(db["conflicts_and_flags"]),
                                                                               len(db["unresolved_references"]), len(db["menus"])))

    sub_of = {c["id"]: [s["component_id"] for s in c.get("components") or []] for c in components}

    def closure(cid, seen=None):
        seen = set() if seen is None else seen
        for sub in sub_of.get(cid, []):
            if sub not in seen:
                seen.add(sub)
                closure(sub, seen)
        return seen

    direct, via = {}, {}
    for d in desserts:
        for c in d["components"] or []:
            if c.get("component_id"):
                direct.setdefault(c["component_id"], []).append(d["id"])
                for sub in closure(c["component_id"]):
                    via.setdefault(sub, []).append(d["id"] + " (via %s)" % c["component_id"])
    for a in appendix:
        for c in a.get("components") or []:
            direct.setdefault(c.get("component_id"), [])
    probs = []
    for c in components:
        want = sorted(set(direct.get(c["id"], []) + via.get(c["id"], [])))
        if want != sorted(c["used_by_desserts"]):
            probs.append("%s used_by_desserts %s != computed %s" % (c["id"], c["used_by_desserts"], want))
    unused = [c["id"] for c in components if not c["used_by_desserts"]]
    check("S19", "component usage lists recomputed from the dessert records (directly or through another component)", probs,
          "%d components used by at least one dessert; not referenced by any dessert spec: %s" % (len(components) - len(unused), ", ".join(unused) or "none"))
    conv = db["conventions"]
    check("S20", "conventions and extraction date recorded",
          [] if db["last_extracted"] == bd.crossrefs.EXTRACTION_DATE and re.fullmatch(r"\d{4}-\d{2}-\d{2}", db["last_extracted"])
          and "Not specified in source" in conv.get("missing_value", "") and "AI-generated" in conv.get("official_vs_ai", "")
          and set(conv.get("record_types", {})) == set(RECORD_TYPES) else ["conventions / date mismatch"],
          "last_extracted %s, schema %s" % (db["last_extracted"], db["schema_version"]))


# -------------------------------------------------------------------------------------- C: completeness
def check_completeness(db, blocks):
    desserts, components, appendix = db["desserts"], db["components"], db["excluded_sweet_items"]
    owners = {}
    for rec in desserts + components + appendix:
        for k in record_images(rec):
            owners.setdefault(k, []).append(rec["id"])

    unref_blocks = sorted(k for k in blocks if k not in owners)
    check("C01", "every transcribed sheet is referenced by at least one record (nothing transcribed was dropped)",
          ["%s (%s)" % ("p%02d g%s #%02d" % k, blocks[k]["file"]) for k in unref_blocks],
          "%d transcript blocks in %d files; %d referenced" % (len(blocks), len({b["file"] for b in blocks.values()}), len(blocks) - len(unref_blocks)))

    probs = []
    for rec in desserts + components:
        for img in rec["source"]["spec_images"]:
            k = image_key(img.get("local_file"))
            if k and k not in blocks and rec["verification_status"]["spec_text"].startswith("verbatim_transcribed"):
                probs.append("%s image p%02d g%s #%02d has no transcript" % (rec["id"], k[0], k[1], k[2]))
    for a in appendix:
        if a["spec_status"] in ("transcribed", "pdf_text_verified_against_sheet_image"):
            for img in a.get("spec_images") or []:
                k = image_key(img.get("local_file"))
                if k and k not in blocks:
                    probs.append("%s image p%02d g%s #%02d has no transcript" % (a["id"], k[0], k[1], k[2]))
    check("C02", "every record marked as transcribed from a sheet image has a transcript block for that image", probs,
          "records read from PDF text only (legacy_pdf, name_only) have no sheet image by definition")

    manifest = json.loads((WORK_DIR / "assets_manifest.json").read_bytes().decode("utf-8"))
    gallery = [it for it in manifest if it.get("kind") == "gallery"]
    probs, classified, used, seen_keys = [], 0, 0, set()
    for it in gallery:
        k = image_key(it.get("file"))
        if k in seen_keys:
            probs.append("manifest lists p%02d g%s #%02d twice" % k)
        seen_keys.add(k)
        if k in owners:
            used += 1
        elif NOT_DESSERT_SHEETS.get((k[0], k[1]), {}).get(k[2]):
            classified += 1
        else:
            probs.append("unclassified downloaded sheet p%02d g%s #%02d (%s)" % (k[0], k[1], k[2], it.get("title")))
    stale = ["%s #%s" % (g, i) for g, items in NOT_DESSERT_SHEETS.items() for i in items if (g[0], g[1], i) in owners]
    stale += ["%s #%s" % (g, i) for g, items in NOT_DESSERT_SHEETS.items() for i in items if (g[0], g[1], i) not in seen_keys]
    check("C03", "every downloaded spec image is either used by a record or explicitly classified as reviewed-not-a-dessert",
          probs + ["classification no longer applies: " + s for s in stale],
          "%d images: %d used by records, %d reviewed and classified as not a dessert" % (len(gallery), used, classified))

    on_disk = set()
    for f in (SOURCE_DIR / "gallery").rglob("*"):
        if f.suffix.lower() in (".jpg", ".jpeg", ".png"):
            on_disk.add(image_key(f.name))
    probs = ["image file on disk neither referenced nor classified: p%02d g%s #%02d" % k for k in sorted(on_disk - seen_keys)
             if k not in owners and k not in EXTRA_REVIEWED_SHEETS]
    probs += ["extra reviewed sheet is now referenced / in the manifest: p%02d g%s #%02d" % k for k in EXTRA_REVIEWED_SHEETS if k in owners or k in seen_keys]
    check("C04", "every spec image file on disk is accounted for (referenced, classified, or listed as an extra reviewed sheet)", probs,
          "%d image files on disk; %d extra sheets read during the re-check (all breakfast items)" % (len(on_disk), len(EXTRA_REVIEWED_SHEETS)))

    inventory = json.loads((WORK_DIR / "inventory.json").read_bytes().decode("utf-8"))
    referenced_galleries = {k[1] for k in owners}
    probs, buttons, hits, hit_used, hit_classified = [], 0, 0, 0, 0
    for p in inventory["pages"]:
        for e in p.get("entries") or []:
            if not e.get("items"):
                continue
            buttons += 1
            gid = str(e.get("id"))
            label = "%s %s" % (e.get("label") or "", e.get("module_title") or "")
            titles = " ".join(it.get("title") or "" for it in e["items"])
            if not (KEYWORD_RE.search(label) or KEYWORD_RE.search(titles)):
                continue
            hits += 1
            if gid in referenced_galleries:
                hit_used += 1
            elif (p["page_position"], gid) in NOT_DESSERT_BUTTONS:
                hit_classified += 1
            else:
                probs.append("page %s gallery %s '%s' matches a sweet/dessert word but is neither referenced nor classified"
                             % (p["page_position"], gid, (e.get("label") or "")[:40]))
    stale = ["%s %s" % pg for pg in NOT_DESSERT_BUTTONS if pg[1] in referenced_galleries]
    check("C05", "every gallery button of the document whose label or title contains a sweet/dessert word is referenced or classified",
          probs + ["button is now referenced, remove from the classification list: " + s for s in stale],
          "%d gallery buttons on 26 pages; %d match a sweet/dessert word: %d referenced by records, %d classified as not a dessert" % (
              buttons, hits, hit_used, hit_classified))
    check("C06", "buffet quantity / layout slides are attached to the dessert records they portion",
          [] if all(k in owners for k in BUFFET_SLIDES) else ["unattached buffet slide"],
          "; ".join("p%02d g%s #%02d -> %s" % (k[0], k[1], k[2], ", ".join(owners.get(k, []))) for k in sorted(BUFFET_SLIDES)))


# ---------------------------------------------------------------------------------------- T: transcripts
def dessert_strings(d):
    o = d["official_information"] or {}
    out = [("ingredient", x) for x in d["ingredients"] or []]
    out += [("variant ingredient", x) for v in d["variants"] or [] for x in v["ingredients"]]
    out += [("option heading as printed", v["printed_as"]) for v in d["variants"] or [] if v.get("printed_as")]
    for k in ("crockery", "mep", "packaging", "must_do", "red_instructions"):
        out += [(k, x) for x in o.get(k) or []]
    out += [("method", m["text"]) for m in o.get("method") or []]
    out += [("caption", x) for x in o.get("step_by_step_captions") or []]
    gg = (d.get("garnishes") or {}).get("official_garnish_guide")
    if gg:
        out += [("garnish guide", x) for x in gg.get("garnishes") or []]
    return out


def component_strings(c):
    table = bool(c.get("ingredient_table"))
    out = [] if table else [("ingredient", x) for x in c.get("ingredients") or []]     # table cards: see T02
    out += [("table row", " / ".join(r["quantities"]) + " " + r["item"]) for r in (c.get("ingredient_table") or {}).get("rows") or []]
    for g in c.get("ingredient_groups") or []:
        if g.get("name"):
            out.append(("group", g["name"]))
        out += [("group ingredient", x) for x in g.get("ingredients") or []]
    for k in ("notes", "must_do", "preparation_steps", "cooking_instructions", "storage_requirements", "crockery"):
        out += [(k, x) for x in c.get(k) or []]
    out += [("caption", x) for x in c.get("step_by_step_captions") or []]
    if c.get("yield"):
        out.append(("yield", c["yield"]))
    return out


def appendix_strings(a):
    out = [("ingredient", x) for x in a.get("ingredients") or []]
    for k in ("crockery", "mep", "method", "steps"):
        out += [(k, x) for x in a.get(k) or []]
    return out


def check_transcripts(db, blocks, pdf_texts):
    whole_pdf = " ".join(pdf_texts.values())
    records = db["desserts"] + db["components"] + db["excluded_sweet_items"]
    owners = {}
    for rec in records:
        for k in record_images(rec):
            owners.setdefault(k, []).append(rec)

    probs, n_strings, part_matches, wrapped, per_kind = [], 0, 0, 0, Counter()
    garnish_hay = " ".join(t for n, t in pdf_texts.items() if "garnish" in n) or whole_pdf
    for rec in records:
        if rec.get("why_not_a_dessert") and rec["spec_status"] in ("spec_sheet_in_source_not_transcribed", "pdf_text_only"):
            continue
        keys = [k for k in record_images(rec) if k in blocks and k not in BUFFET_SLIDES]
        hay = norm(" ".join(blocks[k]["text"] for k in keys)) if keys else ""
        strings = appendix_strings(rec) if rec.get("why_not_a_dessert") else (component_strings(rec) if "kind" in rec else dessert_strings(rec))
        has_pdf = bool((rec.get("source") or rec).get("pdf_sources"))
        for kind, s in strings:
            n_strings += 1
            per_kind[kind] += 1
            probe = s[len("PACKAGING: "):] if kind == "crockery" and s.startswith("PACKAGING: ") else s
            how = found(probe, hay) if hay else None
            if how is None and (kind == "garnish guide" or has_pdf):        # the record's own PDF is its source too
                pdf_hay = garnish_hay if kind == "garnish guide" else pdf_haystack(rec, pdf_texts, whole_pdf)
                how = found(probe, pdf_hay)
                if how is None and found_wrapped(probe, pdf_hay):
                    how, wrapped = "wrapped", wrapped + 1
            part_matches += how == "parts"
            if how is None:
                probs.append("%s [%s] not found in its source%s: %r" % (
                    rec["id"], kind, "s p%02d g%s #%02d" % keys[0] if keys else " PDF", s[:110]))
    check("T01", "every verbatim string in the database (ingredients, crockery, method, captions, batch cards, garnish-guide lists) appears in its transcript or PDF text",
          probs, "%d strings checked (%s); %d matched line-by-line across a line break, %d as a line the PDF text layer splits between columns, "
                 "the rest as whole strings" % (n_strings, ", ".join("%s=%d" % kv for kv in sorted(per_kind.items()))[:260], part_matches, wrapped))

    probs = []
    for c in db["components"]:
        rows = (c.get("ingredient_table") or {}).get("rows") or []
        if not rows:
            continue
        if len(c["ingredients"]) != len(rows):
            probs.append("%s 1x list length != table rows" % c["id"])
            continue
        for line, row in zip(c["ingredients"], rows):
            if tokens(line) != tokens(row["quantities"][0] + " " + row["item"]):
                probs.append("%s 1x line %r != table row %r" % (c["id"], line, row["quantities"][0] + " " + row["item"]))
    check("T02", "for batch cards printed as a quantity table, the 1x ingredient list equals the table's 1x column (the table itself is kept verbatim)", probs,
          "table-based cards: %s" % (", ".join(c["id"] for c in db["components"] if c.get("ingredient_table")) or "none"))

    # Lines of an INGREDIENTS box that are not ingredients: box headings ('Topped with either:', 'or', a component's mix-group
    # names), MUST DO / YIELD headings and the lines the record keeps in another field.
    HEADINGS = {"or", "must do", "yield"}
    # A sheet shared by dessert and non-dessert items: the panels the dessert record does not own (savoury kids sides).
    OTHER_PANELS = {(16, "323278", 1): ("Panel 1 (Peas)", "Panel 2 (Baked Beans)", "Panel 3 (Fries)", "Panel 4 (Salad)")}

    key = lambda x: norm(x).rstrip(".")                   # compare without a trailing full stop
    as_list = lambda v: (v if isinstance(v, list) else ([v] if v else []))
    probs = []
    # A core-style transcript block that prints an INGREDIENTS box must be read by the parser (never skipped silently).
    for k, b in sorted(blocks.items()):
        if b["style"] == "core" and re.search(r"\bINGREDIENTS\b", b["text"]) and not ingredient_lines(b)[1]:
            probs.append("transcript block p%02d g%s #%02d prints an INGREDIENTS box that is not written in the standard form" % k)
    n_lines, n_skipped = 0, 0
    for rec in db["desserts"] + db["components"] + db["excluded_sweet_items"]:
        keys = [k for k in record_images(rec) if k in blocks and k not in BUFFET_SLIDES]
        if not keys or rec.get("record_type") == "name_only" or (rec.get("why_not_a_dessert") and rec["spec_status"] == "spec_sheet_in_source_not_transcribed"):
            continue
        shared = [r for r in records if any(k in record_images(r) for k in keys)]     # one sheet may hold several records
        hay = norm(json.dumps(shared, ensure_ascii=False))
        own_hay = norm(json.dumps([rec], ensure_ascii=False))
        others_hay = norm(json.dumps([r for r in shared if r["id"] != rec["id"]], ensure_ascii=False))
        groups = rec.get("ingredient_groups") or []
        table_rows = (rec.get("ingredient_table") or {}).get("rows") or []
        if "kind" in rec:
            n_json = len(table_rows) + (sum(len(g.get("ingredients") or []) for g in groups) if groups and not table_rows else
                                        0 if table_rows else len(rec.get("ingredients") or []))
        elif rec.get("why_not_a_dessert"):
            n_json = sum(len([x for x in (l.split(":", 1)[1] if ":" in l and not re.search(r"\d", l.split(":", 1)[0]) else l).split(";") if x.strip()])
                         for l in rec.get("ingredients") or [])                    # 'FLAVOUR: a; b; c' keeps the box's heading
        else:
            n_json = len(rec.get("ingredients") or []) + sum(len(v["ingredients"]) for v in rec.get("variants") or [])
        kept = {key(x) for x in as_list(rec.get("must_do") or (rec.get("official_information") or {}).get("must_do"))} | \
               {key(g["name"]) for g in groups if g.get("name")} | {key(r["group"]) for r in table_rows if r.get("group")} | \
               ({key(rec["yield"])} if rec.get("yield") else set())
        primary, n_sheet, counted = record_images(rec, primary_only=True) or keys, 0, False
        for k in [x for x in record_images(rec) if x in keys]:       # the record's own sheets and the same sheet re-shown elsewhere
            lines, present = ingredient_lines(blocks[k])
            if not present and not (table_rows and lines):
                continue
            own = k in primary and not counted                      # count the lines once, on the record's own sheet
            for line in lines:
                n_lines += 1
                s = TRAIL_NOTE_RE.sub("", line).strip()
                left = s.partition(" — ")[0]
                other_panel = s.startswith("Panel ") and (s.startswith(OTHER_PANELS.get(k, ())) or (
                    found(s.partition(":")[2], others_hay) is not None and found(s.partition(":")[2], own_hay) is None))
                if (s.lower() in HEADINGS or key(s) in kept or re.match(r"(?i)^(makes|yields?)\b", s)
                        or (s.endswith(":") and not re.search(r"\d", s)) or other_panel
                        or (" — " in s and not re.search(r"\d", left))):            # table card: mix-group header row
                    n_skipped += 1
                    continue
                if own:
                    n_sheet += 1
                if not transcript_line_ok(line, hay):
                    probs.append("%s transcript line not in record [p%02d g%s #%02d]: %r" % (rec["id"], k[0], k[1], k[2], line[:100]))
            counted = counted or own
        if counted and n_sheet != n_json:
            probs.append("%s: %d ingredient lines on its sheet vs %d in the record" % (rec["id"], n_sheet, n_json))
    check("T03", "every ingredient line printed on a transcribed sheet appears in the record that owns the sheet (nothing dropped)",
          probs, "%d transcript ingredient lines checked; %d heading / MUST DO / yield lines and non-dessert panels of a shared sheet "
                 "excluded; every remaining line is in its record and the line counts agree" % (n_lines, n_skipped))

    # T04 is the opposite direction of T01: every method step and photo caption written in a transcript must be in the record
    # that owns the sheet, so a step can neither be dropped nor be silently corrected.
    SKIP4 = re.compile(r"(?i)^(not present|not a step|no method|none\b|no steps|no step|blank|empty|\(box|not shown|see |same as|no numbered"
                       r"|no yield|no notes|no photo|not )")
    ANNO4 = re.compile(r"(?i)^(notes?\b|photo:|photos?:|header on sheet|caption|numbered|bottom line|single caption|method shown|\()")
    NUM4 = re.compile(r"^(?:[❶-❿①-⑳]|\d{1,2}[.)]?|-|•)\s*")
    TAIL4 = re.compile(r"\s*(\([^()]*\)|\[[^\[\]]*\])\s*$")

    def method_lines(block):
        if block["style"] != "core":
            out = []
            for name in ("Method", "Step captions"):
                sect = split_sections(block["text"]).get(name, "")
                out += (sect.split("\n", 1)[1] if "\n" in sect else "").splitlines()
            return out
        out = []
        m = re.search(r"^METHOD[^\n]*\n(.*?)(?=^PHOTO:|^NOTES?:|\Z)", block["text"], re.M | re.S)
        if m:
            out += m.group(1).splitlines()
        if not re.search(r"^INGREDIENTS\s*$", block["text"], re.M):          # step-by-step sheets: one caption per '- ' line
            out += [l for l in block["text"].splitlines() if l.startswith("- ")]
        return out

    def verbatim_parts(raw):
        """The sheet's own words in a transcript line: quoted segments, or the line without its numbering and transcriber note."""
        s = NUM4.sub("", _RED_RE.sub("", raw).strip()).strip()
        if not s or SKIP4.match(s) or ANNO4.match(s):
            return []
        quotes = [p.strip() for q in re.findall(r'"([^"]+)"', s) for p in q.split(" / ") if p.strip()]
        if quotes:
            return quotes
        while TAIL4.search(s) and not re.fullmatch(r"\([^()]*\)", s) and TAIL4.sub("", s).strip():
            s = TAIL4.sub("", s).strip()
        return [] if ANNO4.match(s) else [s]

    probs, n_lines, n_blocks = [], 0, 0
    for k, b in sorted(blocks.items()):
        shared = [r for r in records if k in record_images(r)]
        if not shared or k in BUFFET_SLIDES:
            continue
        n_blocks += 1
        hay = norm(json.dumps(shared, ensure_ascii=False))
        for raw in method_lines(b):
            for s in verbatim_parts(raw):
                n_lines += 1
                whole = found(s, hay) is not None
                by_sentence = all(found(p, hay) is not None for p in re.split(r"(?<=[.!?])\s+", s) if p.strip())
                if not (whole or by_sentence):
                    probs.append("%s: transcript line not in its record [p%02d g%s #%02d]: %r" % (
                        "/".join(r["id"] for r in shared), k[0], k[1], k[2], s[:100]))
    check("T04", "every method step and photo caption written in a transcript appears verbatim in the record that owns the sheet "
                 "(no step dropped, no wording silently corrected)",
          probs, "%d method / caption lines checked on %d transcript blocks (transcriber notes excluded); all found in the records" % (
              n_lines, n_blocks) if not probs else "%d method / caption lines checked on %d transcript blocks" % (n_lines, n_blocks))


# ------------------------------------------------------------------------------------------ A: allergens
RECIPE_RE = re.compile(r'data-recipe-id="(\d+)"')


def html_recipes(text):
    """recipe id -> its own chunk(s) of the saved menu page (from its tag to the next recipe tag)."""
    marks = [(m.group(1), m.start()) for m in RECIPE_RE.finditer(text)]
    out = {}
    for i, (rid, start) in enumerate(marks):
        out.setdefault(rid, []).append(text[start: marks[i + 1][1] if i + 1 < len(marks) else len(text)])
    return out


def split_labels(text):
    """Split a printed label list on commas that are not inside brackets ('Cereals containing Gluten (Oats, Wheat)')."""
    out, depth, cur = [], 0, []
    for ch in text:
        depth += (ch == "(") - (ch == ")")
        if ch == "," and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return sorted(x.strip() for x in out if x.strip())


def parse_recipe(chunk):
    def labels(kind):
        m = re.search(r"<b>" + kind + r":?\s*</b>(.*?)</div>", chunk, re.S)
        return split_labels(htmlmod.unescape(m.group(1))) if m else []

    name = re.search(r"k10-recipe__name[^>]*>\s*(.*?)\s*</span>", chunk, re.S)
    desc = re.search(r"k10-recipe__desc[^>]*>\s*(.*?)\s*</div>", chunk, re.S)
    energy = re.search(r"Energy \(kCal\)</td>\s*<td[^>]*>\s*([\d,]+)\s*</td>", chunk)
    ids = re.search(r'data-labels="([\d,]*)"', chunk)
    return {"name": htmlmod.unescape(name.group(1)).strip() if name else None,
            # the page breaks the description with <br>; the database keeps the same text with a space
            "description": re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<br\s*/?>", " ", desc.group(1), flags=re.I))).strip() if desc else None,
            "suitable_for": labels("Suitable for"), "contains": labels("Contains"), "may_contain": labels("May contain"),
            "energy_kcal": int(energy.group(1).replace(",", "")) if energy else None,
            "label_ids": [x for x in ids.group(1).split(",") if x] if ids else []}


def check_allergens(db):
    pages, probs, n = {}, [], 0
    for d in db["desserts"] + db["excluded_sweet_items"]:
        a = d.get("allergens")
        if not a:
            continue
        for e in a["menu_items"]:
            n += 1
            code = e["menu_code"]
            if code not in pages:
                path = ALLERGEN_HTML_DIR / (code + ".html")
                pages[code] = html_recipes(path.read_text(encoding="utf-8", errors="replace")) if path.exists() else None
            chunks = (pages[code] or {}).get(str(e["recipe_id"])) if pages[code] is not None else None
            if not chunks:
                probs.append("%s recipe %s not found in saved page %s.html" % (d["id"], e["recipe_id"], code))
                continue
            parsed = [parse_recipe(c) for c in chunks]                 # the same recipe may be printed in two sections
            text_only = lambda p: {k: v for k, v in p.items() if k != "label_ids"}     # the icon badges differ by section
            if any(text_only(p) != text_only(parsed[0]) for p in parsed):
                probs.append("%s recipe %s differs between its occurrences in menu %s" % (d["id"], e["recipe_id"], code))
            got = parsed[0]
            for field in ("name", "suitable_for", "contains", "may_contain", "energy_kcal"):
                want = e["menu_item_name"] if field == "name" else e[field]
                if (sorted(want) if isinstance(want, list) else want) != got[field]:
                    probs.append("%s recipe %s %s: database %r != saved page %r" % (d["id"], e["recipe_id"], field, want, got[field]))
            if e.get("description") and got["description"] and norm(e["description"]) != norm(got["description"]):
                probs.append("%s recipe %s description differs from the saved page" % (d["id"], e["recipe_id"]))
    check("A01", "every allergen entry re-read from the saved official Allergen Checker pages with an independent parser (name, labels, kcal, description)", probs,
          "%d menu entries re-checked against %d saved menu pages" % (n, sum(1 for v in pages.values() if v)))

    probs, items, menus, undefined = [], 0, 0, set()
    base = lambda x: re.sub(r"\s*\(.*\)\s*$", "", x).strip()      # label definition 'Cereals containing Gluten' is printed as '… (Wheat)'
    for f in sorted(ALLERGEN_JSON_DIR.glob("*.json")):
        data = json.loads(f.read_bytes().decode("utf-8"))
        menus += 1
        defs = data.get("label_definitions") or {}
        for course in data.get("courses") or []:
            for it in course.get("items") or []:
                items += 1
                ids = it.get("all_label_ids") or it.get("label_ids") or []
                ids = ids.split(",") if isinstance(ids, str) else [str(x) for x in ids]
                from_ids = {defs[str(x)] for x in ids if x and str(x) in defs}
                undefined.update(x for x in ids if x and str(x) not in defs)   # icon-only badges with no text name: carry no label
                parsed = {base(x) for key in ("suitable_for", "contains", "may_contain") for x in it.get(key) or []}
                if from_ids != parsed:
                    probs.append("%s recipe %s: label ids %s != parsed labels %s" % (f.stem, it.get("recipe_id"), sorted(from_ids), sorted(parsed)))
                for key in ("suitable_for", "contains", "may_contain"):
                    if len(it.get(key) or []) != len(set(it.get(key) or [])):
                        probs.append("%s recipe %s duplicate label in %s" % (f.stem, it.get("recipe_id"), key))
    check("A02", "on every saved menu, the label ids printed in the page equal the labels parsed from its text", probs,
          "%d menu items on %d menus; icon badge ids that have no text definition (so no label to compare): %s" % (items, menus, ", ".join(sorted(undefined, key=int)) or "none"))
    check("A03", "the database lists exactly the allergen menus that were saved",
          [] if {m["menu_code"] for m in db["allergen_menus"]} == {f.stem for f in ALLERGEN_JSON_DIR.glob("*.json")} and menus == 13
          else ["allergen_menus != saved menus"], "%d menus listed in the database" % len(db["allergen_menus"]))


def scan_data_file(text):
    """Walk a data file statement by statement (a value may itself hold line breaks and brackets).
    Returns (tables in file order, number of INSERT statements, clean) - clean when the file is nothing but
    BEGIN TRANSACTION; INSERT ... ; COMMIT;"""
    body, order, n = text.strip(), [], 0
    end = body.upper().rfind("COMMIT;")
    if not body.upper().startswith("BEGIN TRANSACTION;") or end < 0:
        return order, n, False
    i = len("BEGIN TRANSACTION;")
    while True:
        while i < end and body[i] in " \t\r\n;":
            i += 1
        if i >= end:
            return order, n, True
        m = re.match(r'INSERT INTO "([a-z_]+)" VALUES\(', body[i:])
        if not m:
            return order, n, False
        i, n = i + m.end(), n + 1
        if not order or order[-1] != m.group(1):
            order.append(m.group(1))
        depth = 1                                                        # the row's opening bracket was consumed by the match above
        while True:                                                    # one row: quoted strings, numbers, NULL, brackets
            ch = body[i]
            if ch == "'":
                i += 1
                while True:
                    j = body.index("'", i)
                    if body[j + 1:j + 2] == "'":
                        i = j + 2
                    else:
                        i = j + 1
                        break
            elif ch == "(":
                depth, i = depth + 1, i + 1
            elif ch == ")":
                depth, i = depth - 1, i + 1
                if depth == 0:
                    break
            else:
                i += 1


# --------------------------------------------------------------------------------------------- E: exports
def check_exports(db):
    desserts = db["desserts"]
    ids = [d["id"] for d in desserts]
    for f in (SCHEMA_FILE, DATA_FILE):
        if not f.exists():
            check("E01", "SQL export files exist and are valid UTF-8", ["missing " + f.name], "")
            return
    try:
        schema_sql = SCHEMA_FILE.read_bytes().decode("utf-8")
        data_sql = DATA_FILE.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        check("E01", "SQL export files exist and are valid UTF-8", [str(exc)], "")
        return
    n_tables = len(re.findall(r"^CREATE TABLE ", schema_sql, re.M))
    order, n_inserts, clean = scan_data_file(data_sql)
    parents_first = order == [t for t in dict(TABLES) if t in order]       # the exporter's parents-first table order
    check("E01", "SQL export files exist, are valid UTF-8 and have the expected layout (schema statements; data file = INSERT statements only, "
                 "one transaction, parents before children)",
          [] if n_tables == len(TABLES) and clean and parents_first and n_inserts == sum(1 for _ in re.finditer(r'INSERT INTO "[a-z_]+" VALUES\(', data_sql))
          else ["unexpected file layout"],
          "%s: %d CREATE TABLE statements; %s: %d bytes, %d INSERT statements in %d table blocks" % (
              SCHEMA_FILE.name, n_tables, DATA_FILE.name, len(data_sql.encode("utf-8")), n_inserts, len(order)))

    rows = build_rows(db)
    parsed = parse_dump(data_sql)
    probs = []
    for table, width in TABLES:
        got, want = parsed.get(table, []), rows.get(table, [])
        skip = 1 if table in AUTO_ID_FIRST else 0
        if any(len(r) != width for r in got):
            probs.append("%s: row with wrong number of values" % table)
        if len(got) != len(want) or [tuple(r[skip:]) for r in got] != [tuple(r[skip:]) for r in want]:
            probs.append("%s: %d rows in file vs %d expected" % (table, len(got), len(want)))
    check("E02", "the SQL data file equals the master JSON (every value of every row of every table compared)", probs,
          "%d rows in %d tables" % (sum(len(v) for v in parsed.values()), len(parsed)))

    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys=ON")
    create_schema(conn)
    fill_blocks(conn, dump_blocks(data_sql))            # exactly as a user loads it: schema file, then the data file in file order
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    integ = conn.execute("PRAGMA integrity_check").fetchone()[0]
    check("E03", "SQL export loads with foreign keys enforced: no orphan rows, database integrity ok",
          (["foreign key violations: %s" % fk[:10]] if fk else []) + ([] if integ == "ok" else ["integrity: " + integ]),
          "%d rows re-inserted with bound parameters into a fresh database, in data-file order" % sum(len(v) for v in parsed.values()))

    counts = {
        "ingredients": conn.execute("SELECT COUNT(*) FROM ingredients WHERE (dessert_id IS NULL) = (component_id IS NULL)").fetchone()[0],
        "preparation_steps": conn.execute("SELECT COUNT(*) FROM preparation_steps WHERE (dessert_id IS NULL) = (component_id IS NULL)").fetchone()[0],
        "source_references": conn.execute("SELECT COUNT(*) FROM source_references WHERE (dessert_id IS NULL) = (component_id IS NULL)").fetchone()[0],
        "allergens_low": conn.execute("SELECT COUNT(*) FROM allergens a JOIN allergen_matches m ON a.allergen_match_id = m.allergen_match_id WHERE m.match_confidence <> 'high'").fetchone()[0],
        "qc_basis": conn.execute("SELECT COUNT(*) FROM quality_checklists WHERE (basis = 'spec') <> (is_official = 1)").fetchone()[0],
        "orphan_training": conn.execute("SELECT COUNT(*) FROM desserts d LEFT JOIN dessert_training t ON t.dessert_id = d.dessert_id WHERE t.dessert_id IS NULL").fetchone()[0],
        "orphan_details": conn.execute("SELECT COUNT(*) FROM desserts d LEFT JOIN dessert_service_details s ON s.dessert_id = d.dessert_id WHERE s.dessert_id IS NULL").fetchone()[0],
        "orphan_info": conn.execute("SELECT COUNT(*) FROM desserts d LEFT JOIN dessert_sheet_info i ON i.dessert_id = d.dessert_id WHERE i.dessert_id IS NULL").fetchone()[0],
        "orphan_recipe": conn.execute("SELECT COUNT(*) FROM components c LEFT JOIN component_recipes r ON r.component_id = c.component_id WHERE r.component_id IS NULL").fetchone()[0],
        "priced": conn.execute("SELECT COUNT(*) FROM desserts WHERE price IS NOT NULL OR serving_temperature IS NOT NULL").fetchone()[0],
        "unnamed": conn.execute("SELECT COUNT(*) FROM desserts WHERE name IS NULL OR trim(name) = ''").fetchone()[0],
        "bad_label": conn.execute("SELECT COUNT(*) FROM allergens WHERE trim(label) = ''").fetchone()[0],
        "bad_qc_text": conn.execute("SELECT COUNT(*) FROM quality_checklists WHERE trim(check_text) = ''").fetchone()[0],
    }
    probs = ["%s rows break the rule" % k for k, v in counts.items() if v]
    sql_ids = [r[0] for r in conn.execute("SELECT dessert_id FROM desserts ORDER BY dessert_id").fetchall()]
    if sql_ids != ids:
        probs.append("dessert ids in SQL != JSON")
    n_alg = conn.execute("SELECT COUNT(DISTINCT dessert_id) FROM allergens").fetchone()[0]
    with_labels = [d for d in desserts
                   if any(e["match_confidence"] == "high" and (e["contains"] or e["may_contain"]) for e in (d["allergens"] or {}).get("menu_items", []))]
    want_alg = len(with_labels)                       # a confirmed entry that lists no allergen gives no rows (correctly)
    no_rows = [d["id"] for d in desserts if (d["allergens"] or {}).get("status") == "official_allergen_checker" and d not in with_labels]
    if n_alg != want_alg:
        probs.append("desserts with allergen rows: %d != %d" % (n_alg, want_alg))
    check("E04", "SQL relationship rules: one parent per ingredient / step / reference row, allergen labels only for confirmed matches, "
                 "QC basis consistent, every dessert has its detail rows, no invented price / temperature", probs,
          "13 fixed queries; %d desserts carry official allergen rows; confirmed with no allergen listed, so no rows: %s" % (want_alg, ", ".join(no_rows) or "none"))

    stored = {name: squash(sql) for name, sql in conn.execute("SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name").fetchall()}
    statements = [s.strip() for s in re.sub(r"^--.*$", "", schema_sql, flags=re.M).split(";") if s.strip()]
    file_ddl = {s.split()[2].strip('"(').lower(): squash(s) for s in statements if s.upper().startswith("CREATE")}
    probs = [name for name in stored if file_ddl.get(name) != stored[name]] + [name for name in file_ddl if name not in stored]
    check("E05", "the schema file creates exactly the tables and indexes the data was loaded with", probs,
          "%d tables + %d indexes compared statement by statement" % (
              sum(1 for n in stored if not n.startswith("idx_")), sum(1 for n in stored if n.startswith("idx_"))))
    conn.close()

    # Flat exports: the same rules for CSV and XLSX, worked out here from the JSON (not with the exporter's code).
    squeeze = lambda v: re.sub(r"\s+", " ", str(v)).strip()

    def flat_problems(table, label):
        """table = list of dicts (one per dessert row); expectations are computed from the JSON records."""
        fields = list(table[0].keys()) if table else []
        probs = ["%s: column missing: %s" % (label, c) for c in ("serving_temperature", "price", "storage_requirements", "allergens") if c not in fields]
        probs += ["%s: duplicate column name" % label] if len(fields) != len(set(fields)) else []
        if [r.get("id") for r in table] != ids:
            probs.append("%s: dessert ids differ from the JSON (missing, extra or re-ordered)" % label)
        else:
            for r, d in zip(table, desserts):
                if r.get("name") != d["name"]:
                    probs.append("%s: %s name differs" % (label, d["id"]))
                if r.get("record_type") != d["record_type"]:
                    probs.append("%s: %s record_type differs" % (label, d["id"]))
                if squeeze(r.get("ingredients")) != squeeze(" | ".join(d["ingredients"]) if d["ingredients"] else MISSING):
                    probs.append("%s: %s ingredients differ from the JSON" % (label, d["id"]))
                for col in FORCED_NULL:                     # never stated in the source: must read as missing
                    if r.get(col) != MISSING:
                        probs.append("%s: %s %s reads %r" % (label, d["id"], col, r.get(col)))
                if (r.get("allergens") == MISSING) != (d["allergens"] is None):
                    probs.append("%s: %s allergens cell does not match the JSON (null there = 'Not specified in source' here)" % (label, d["id"]))
        blank = sum(1 for r in table for v in r.values() if v is None or str(v).strip() == "")
        if blank:
            probs.append("%s: %d empty cells (should read '%s')" % (label, blank, MISSING))
        literal = sum(1 for r in table for v in r.values() if str(v).strip() in ("None", "null", "nan", "NULL"))
        if literal:
            probs.append("%s: %d cells literally read None / null" % (label, literal))
        return probs, len(table), len(fields)

    if CSV_FILE.exists():
        with CSV_FILE.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            csv_table = list(reader)
        probs, n_rows, n_cols = flat_problems(csv_table, "csv")
        check("E06", "CSV export holds every dessert in the same order as the JSON, with no blank or null-looking cell", probs, "%d rows x %d columns" % (n_rows, n_cols))
    else:
        csv_table, n_rows, n_cols = None, 0, 0
        check("E06", "CSV export holds every dessert in the same order as the JSON, with no blank or null-looking cell", ["missing " + CSV_FILE.name], "")

    if not XLSX_FILE.exists():
        check("E07", "XLSX export holds every dessert (sheet 'Desserts', identical to the CSV) and every other table in full, with no empty cell",
              ["missing " + XLSX_FILE.name], "")
    else:
        try:
            import openpyxl
        except ImportError:
            check("E07", "XLSX export holds every dessert (sheet 'Desserts', identical to the CSV) and every other table in full, with no empty cell",
                  ["openpyxl not installed in this interpreter - run with the project venv"], "", warn=True)
        else:
            def sheet_table(wb, name):
                """(header, data rows) of one sheet: column A is the margin, the header is the first row whose 2nd cell is a string
                heading followed by data, data ends at the first empty row (a source note sits below it)."""
                grid = [list(r) for r in wb[name].iter_rows(values_only=True)]
                for i, row in enumerate(grid):
                    body = [v for v in row[1:] if v is not None]
                    if body and all(isinstance(v, str) for v in body) and i + 1 < len(grid) and any(v is not None for v in grid[i + 1][1:]) \
                            and not any(r[1:2] == row[1:2] for r in grid[:i]):
                        header = [v for v in row[1:] if v is not None]
                        data = []
                        for r in grid[i + 1:]:
                            if all(v is None for v in r[1:]):
                                break
                            data.append([v for v in r[1:len(header) + 1]])
                        return header, data
                return [], []
            wb = openpyxl.load_workbook(XLSX_FILE, read_only=True)
            names = wb.sheetnames
            header, data = sheet_table(wb, "Desserts")
            x_table = [dict(zip(header, r)) for r in data]
            probs, n_xrows, n_xcols = flat_problems(x_table, "xlsx")
            want_menu_items = sum(len((r.get("allergens") or {}).get("menu_items") or []) for r in desserts + db["excluded_sweet_items"])
            want_sheets = {"Components": len(db["components"]), "Allergen menu items": want_menu_items, "Excluded sweet items": len(db["excluded_sweet_items"]),
                           "Pages reviewed": len(db["pages_reviewed"]), "Head-chef confirmations": len(db["needs_head_chef_confirmation"]),
                           "Column glossary": None, "Read me": None}
            probs += ["sheet missing: " + s for s in ("Desserts",) + tuple(want_sheets) if s not in names]
            probs += ["unexpected extra sheet: " + s for s in names if s != "Desserts" and s not in want_sheets]
            other, table_headers = [], {"Desserts": header}
            for name in want_sheets:
                if name not in names:
                    continue
                if name == "Read me":
                    grid = [[v for v in r[1:] if v is not None] for r in wb[name].iter_rows(values_only=True)]
                    rows = [r for r in grid if r][2:]                  # title, then the header row, then one row per topic
                else:
                    h, rows = sheet_table(wb, name)
                    table_headers[name] = h
                if want_sheets[name] is not None and len(rows) != want_sheets[name]:
                    probs.append("sheet %s: %d data rows, expected %d" % (name, len(rows), want_sheets[name]))
                empty = sum(1 for r in rows for v in r if v is None or str(v).strip() == "")
                if empty:
                    probs.append("sheet %s: %d empty cells" % (name, empty))
                other.append("%s=%d" % (name, len(rows)))
            if "Column glossary" in table_headers:                    # every column of every table sheet is explained, in order
                _, g_rows = sheet_table(wb, "Column glossary")
                for name, h in table_headers.items():
                    if name != "Column glossary" and [r[1] for r in g_rows if r[0] == name] != h:
                        probs.append("column glossary does not list the columns of sheet %s" % name)
            wb.close()
            if csv_table is not None and [[r.get(h) for h in header] for r in csv_table] != data:
                probs.append("xlsx sheet 'Desserts' differs from the CSV")
            check("E07", "XLSX export holds every dessert (sheet 'Desserts', identical to the CSV) and every other table in full, with no empty cell",
                  probs, "Desserts %d rows x %d columns; other sheets (data rows): %s" % (n_xrows, n_xcols, ", ".join(other)))


def check_documents(db):
    """The documents generated from the JSON: present, not older than the JSON, and listing every record."""
    docs, probs, text = [MANUAL_FILE, QUICK_FILE, PAPER_FILE, KEY_FILE], [], {}
    for f in docs:
        if not f.exists():
            probs.append("missing " + f.name)
            continue
        try:
            text[f.name] = f.read_bytes().decode("utf-8")
        except UnicodeDecodeError as exc:
            probs.append("%s is not valid UTF-8: %s" % (f.name, exc))
        if f.stat().st_mtime + 1 < DB_FILE.stat().st_mtime:
            probs.append("%s is older than %s - rebuild it from the current JSON" % (f.name, DB_FILE.name))
    if MANUAL_FILE.name in text:
        m = text[MANUAL_FILE.name]
        for d in db["desserts"]:
            n = len(re.findall(r"^#{3,4} %s · %s$" % (d["id"], re.escape(d["name"])), m, re.M))
            if n != 1:
                probs.append("manual: %d sections (expected 1) for %s" % (n, d["id"]))
            if '<a id="%s"></a>' % d["id"].lower() not in m:
                probs.append("manual: no link target for %s" % d["id"])
        for c in db["components"]:
            if "**%s · %s**" % (c["id"], c["name"]) not in m or '<a id="%s"></a>' % c["id"].lower() not in m:
                probs.append("manual: no card / link target for %s" % c["id"])
        for h in db["needs_head_chef_confirmation"]:
            if h["id"] not in m:
                probs.append("manual: %s missing" % h["id"])
    if QUICK_FILE.name in text:
        s = text[QUICK_FILE.name]
        probs += ["quick reference: %s appears only %d time(s)" % (r["id"], s.count(r["id"])) for r in db["desserts"] if s.count(r["id"]) < 2]
        probs += ["quick reference: %s missing" % c["id"] for c in db["components"] if s.count(c["id"]) < 1]
    numbers = lambda name: [int(x) for x in re.findall(r"^### Question (\d+)", text.get(name, ""), re.M)]
    want = list(range(1, 21))
    if numbers(PAPER_FILE.name) != want:
        probs.append("assessment: questions %s (expected 1-20)" % numbers(PAPER_FILE.name))
    if numbers(KEY_FILE.name) != want:
        probs.append("answer key: questions %s (expected 1-20)" % numbers(KEY_FILE.name))
    paper = text.get(PAPER_FILE.name, "")
    probs += ["assessment: the question paper gives an answer away (%r)" % w for w in ("✔", "Correct answer", "Model answer", "**True**", "**False**") if w in paper]
    chunks = re.split(r"^### Question \d+  .*$", text.get(KEY_FILE.name, ""), flags=re.M)[1:]      # the text under each question heading
    probs += ["answer key: no answer for question %d" % (i + 1) for i, ch in enumerate(chunks)
              if not re.search(r"Correct answer|Model answer|\*\*(?:True|False)\*\*", ch)]
    # the same assessment as data for a quiz feature: questions and answers in separate files, in step with the paper
    for f in (JSON_QUESTIONS_FILE, JSON_KEY_FILE):
        if not f.exists():
            probs.append("missing " + f.name)
        elif f.stat().st_mtime + 1 < PAPER_FILE.stat().st_mtime:
            probs.append("%s is older than %s" % (f.name, PAPER_FILE.name))
    try:
        jq = json.loads(JSON_QUESTIONS_FILE.read_bytes().decode("utf-8"))["questions"]
        ja = json.loads(JSON_KEY_FILE.read_bytes().decode("utf-8"))["answers"]
        if [x["n"] for x in jq] != want or [x["n"] for x in ja] != want:
            probs.append("assessment JSON: questions %s / answers %s (expected 1-20)" % ([x["n"] for x in jq], [x["n"] for x in ja]))
        probs += ["assessment JSON: question %d differs from the paper" % x["n"]
                  for x in jq if re.search(r"^### Question %d  [^\n]*\n\n([^\n]*)" % x["n"], paper, re.M).group(1).replace("*", "") != x["question"]]
        probs += ["assessment JSON: question %d has no answer" % x["n"] for x in ja if x["correct_letter"] is None and not x["true_false"] and not x["model_answer"]]
        raw_questions = JSON_QUESTIONS_FILE.read_text(encoding="utf-8")
        probs += ["assessment JSON: the questions file gives an answer away (%s)" % w for w in ('"correct_letter"', '"model_answer"', '"true":', '"source": [')
                  if w in raw_questions]
        probs += ["assessment JSON: question %d and answer %d disagree" % (x["n"], y["n"]) for x, y in zip(jq, ja)
                  if (x["options"] and y["correct_letter"] not in [o["letter"] for o in x["options"]])
                  or (bool(x["statements"]) != bool(y["true_false"]))
                  or (len(x["statements"] or []) != len(y["true_false"] or []))]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        probs.append("assessment JSON unusable: %r" % (exc,))
    check("E08", "the manual, quick reference sheets, assessment and answer key exist, are not older than the JSON, and list every dessert, batch sheet "
                 "and head-chef question; the question paper (and its JSON) give no answer away and every question has an answer",
          probs, "manual: %d dessert sections, %d component cards, %d head-chef questions; quick reference: every dessert at least twice, every batch "
                 "sheet at least once; assessment and key: 20 questions each, all answered" % (
                     len(db["desserts"]), len(db["components"]), len(db["needs_head_chef_confirmation"])))


# ------------------------------------------------------------------------------------------------- main
def write_report(db):
    counts = Counter(r["status"] for r in RESULTS)
    overall = "fail" if counts.get("fail") else ("pass_with_warnings" if counts.get("warn") else "pass")
    report = {
        "database": "bills_desserts_database.json",
        "validated_on": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_status": overall,
        "summary": {"checks": len(RESULTS), "passed": counts.get("pass", 0), "warnings": counts.get("warn", 0), "failed": counts.get("fail", 0)},
        "totals": None if db is None else {
            "desserts": len(db["desserts"]), "by_record_type": {k: v for k, v in db["counts_by_record_type"].items() if v},
            "components": len(db["components"]), "excluded_sweet_items": len(db["excluded_sweet_items"]),
            "desserts_with_official_allergens": sum(1 for d in db["desserts"] if d["allergen_status"] == "official_allergen_checker"),
            "allergens_unconfirmed": sum(1 for d in db["desserts"] if d["allergen_status"] == "no_confirmed_published_entry"),
            "no_published_allergens": sum(1 for d in db["desserts"] if d["allergen_status"] == "no_published_entry"),
            "pages_reviewed": len(db["pages_reviewed"]), "head_chef_topics": len(db["needs_head_chef_confirmation"])},
        "checks": RESULTS,
        "notes": [
            "The SQL data file is verified by parsing it as data and re-inserting every row with bound parameters into a fresh database; "
            "loading the text files in a SQLite shell is a separate step (see the data dictionary).",
            "Verbatim text is verified against the transcripts of the spec-sheet images. The transcripts were typed from the images and "
            "spot-checked against them; photos are described as visual observation only.",
        ],
    }
    out = OUT_DIR / REPORT_FILE.name
    if OUT_DIR not in out.resolve().parents:
        raise SystemExit("refusing to write outside %s" % OUT_DIR)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in RESULTS:
        print("%-5s %-6s %s%s" % ({"pass": "PASS", "warn": "WARN", "fail": "FAIL"}[r["status"]], r["id"], r["name"],
                                  "  — %d problem(s)" % r["problem_count"] if r["problem_count"] else ""))
    print("\noverall: %s  (%d checks: %d passed, %d warnings, %d failed)" % (
        overall, len(RESULTS), counts.get("pass", 0), counts.get("warn", 0), counts.get("fail", 0)))
    print("report:", out.relative_to(PROJECT_ROOT))
    return 1 if overall == "fail" else 0


def main():
    problems = []
    try:
        raw = DB_FILE.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append("file starts with a byte-order mark")
        db = json.loads(raw.decode("utf-8", errors="strict"))
        if json.loads(json.dumps(db, ensure_ascii=False)) != db:
            problems.append("JSON does not round-trip")
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        check("S01", "master JSON parses as strict UTF-8 JSON", [str(exc)], "")
        return write_report(None)
    check("S01", "master JSON parses as strict UTF-8 JSON", problems, "%s — %d bytes" % (DB_FILE.name, len(raw)))
    blocks = load_blocks()
    pdf_texts = load_pdftext()
    check_structure(db)
    check_completeness(db, blocks)
    check_transcripts(db, blocks, pdf_texts)
    check_allergens(db)
    check_exports(db)
    check_documents(db)
    return write_report(db)


if __name__ == "__main__":
    sys.exit(main())
