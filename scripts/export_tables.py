#!/usr/bin/env python3
"""Flat table exports (CSV + XLSX) generated from the master JSON.

    .venv/bin/python -I scripts/export_tables.py                 # both files
    XLSX_SKILL_DIR=<spreadsheet-skill dir> .venv/bin/python -I scripts/export_tables.py   # styled workbook

deliverables/bills_desserts_database.json is the source of truth: every cell below is read from it, nothing is typed
in by hand.  Column headings are the JSON keys, so each column maps straight back to the master record.
Nulls print as 'Not specified in source'; an official list that is empty prints as 'None listed'.
The workbook layout and styling come from the spreadsheet skill's templates/base.py when XLSX_SKILL_DIR is set;
without it the same layout is written unstyled.
"""
import csv
import json
import math
import os
import re
import sys
from pathlib import Path

try:
    from openpyxl.styles import Alignment
    from openpyxl.worksheet.properties import PageSetupProperties
except ImportError:                          # stdlib-only interpreter: the CSV can still be written
    Alignment = PageSetupProperties = None

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_database.json"
CSV_FILE = DB_FILE.with_name("bills_desserts_database.csv")
XLSX_FILE = DB_FILE.with_name("bills_desserts_database.xlsx")

MISSING = "Not specified in source"
NONE_LISTED = "None listed"
SEP = " | "                                   # between the items of one list cell
PARA = " ¶ "                                  # a paragraph break inside one cell
VARIES = "Varies by menu item - see the sheet 'Allergen menu items'"
AI_NOTE = "AI-generated training advice - not official instruction"
HEADER_ROW, FIRST_DATA_ROW = 4, 5             # skill layout: title B2, headers row 4, data from row 5
MAX_ROW_HEIGHT = 409                          # Excel's row-height limit
MAX_COL_WIDTH, CHARS_PER_LINE = 150, 9        # a long-text column is widened to about 9 characters per line


# ------------------------------------------------------------------------------------------------ cells
def flat(s):
    """One cell holds no line break: paragraph breaks stay visible (¶), other whitespace is collapsed."""
    s = re.sub(r"[ \t]*\n[ \t\r\n]*", PARA.strip(), s)
    return re.sub(r"[ \t]+", " ", s).strip()


def cell(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return MISSING
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, list):
        return SEP.join(cell(x) for x in v) if v else NONE_LISTED
    if isinstance(v, dict):
        return "; ".join("%s: %s" % (k, cell(x)) for k, x in v.items())
    return flat(v) if isinstance(v, str) else str(v)


def numbered(steps):
    out = []
    for m in steps or []:
        out.append(("%s. %s" % (m["step"], m["text"])) if m.get("step") else "(unnumbered on the sheet) %s" % m["text"])
    return out or None


def allergen_cell(d):
    a = d["allergens"]
    if a is None:
        return None
    if a["varies_by_menu_item"]:
        return VARIES
    return "Contains: %s; May contain: %s; Suitable for: %s" % (
        ", ".join(a["contains"] or []) or NONE_LISTED, ", ".join(a["may_contain"] or []) or NONE_LISTED,
        ", ".join(a["suitable_for"] or []) or NONE_LISTED)


def energy_cell(d):
    info = d["dietary_information"] or {}
    if info.get("energy_varies_by_menu_item"):
        return VARIES
    return info.get("energy_kcal_per_portion")


def garnish_cell(d):
    g = d.get("garnishes")
    if not g:
        return None
    out = []
    guide = g.get("official_garnish_guide")
    if guide:
        out.append("Garnish Guide entry '%s': %s%s" % (guide["entry"], ", ".join(guide.get("garnishes") or []) or NONE_LISTED,
                                                       " (note: %s)" % guide["note"] if guide.get("note") else ""))
    if g.get("garnish_sentences_from_spec"):
        out.append("Spec wording: " + " / ".join(g["garnish_sentences_from_spec"]))
    return SEP.join(out) or None


def markings_cell(d):
    m = (d.get("dietary_information") or {}).get("sheet_markings")
    if not m or not (m.get("ingredient_lines") or m.get("title_abbreviations")):
        return None
    out = []
    if m.get("title_abbreviations"):
        out.append("Sheet title carries: " + ", ".join(m["title_abbreviations"]))
    if m.get("ingredient_lines"):
        out.append("Ingredient lines printed with GF / VG / Vegan: " + "; ".join(m["ingredient_lines"]))
    return SEP.join(out)


def packaging_cell(rec_or_info):
    """The sheet's PACKAGING box with its heading — a box that prints just 'None' (no packaging) stays unambiguous."""
    lines = (rec_or_info.get("official_information") or rec_or_info).get("packaging")
    if not lines:
        return None
    return SEP.join(lines) if lines[0].startswith("PACKAGING") else "PACKAGING: " + SEP.join(lines)


def checklist_cell(d):
    return ["%d. [%s] %s" % (q["n"], q["basis_label"], q["check"]) for q in d["quality_checklist"] or []] or None


def listing_cell(rec):
    out = []
    for x in (rec.get("source") or rec).get("also_listed_on") or []:
        label = " (menu label: %s)" % x["menu_label"] if x.get("menu_label") else ""
        out.append("Page %s '%s'%s: %s%s" % (x["page"], x.get("section"), label, "; ".join(i["url"] for i in x["spec_images"] if i.get("url")),
                                             " - %s" % x["note"] if x.get("note") else ""))
    return out or None


def pdf_cell(src):
    return ["'%s' %s (PDF page %s) - %s" % (p["title"], p["url"], ", ".join(str(n) for n in p["pdf_pages"]), p.get("note") or p.get("role"))
            for p in src.get("pdf_sources") or []] or None


def offers_by_dessert(db):
    """dessert id -> menu-level offers that name it (no per-dessert price is published anywhere)."""
    found = {}
    for offer in db.get("menu_level_pricing_found") or []:
        text = "%s (menu-level offer: %s)" % ("/".join(offer.get("prices_found") or []) or "price not stated", offer["offer"])
        for rid in offer.get("applies_to") or []:
            found.setdefault(rid, []).append(text)
    return found


# ----------------------------------------------------------------------------- desserts (CSV + sheet)
# (json key, meaning for the glossary, value) - the key doubles as the column heading
DESSERT_COLUMNS = [
    ("id", "Record id: DESSERT-nnn", lambda d: d["id"]),
    ("name", "Dessert name", lambda d: d["name"]),
    ("record_type", "core_dessert | additional_dessert | section_variant | delivery_variant | legacy_pdf | name_only", lambda d: d["record_type"]),
    ("parent_dessert_id", "For a variant: the dessert record it is a version of", lambda d: d["parent_dessert_id"]),
    ("menu_section", "Menu / page of the document the spec sheet comes from", lambda d: d["menu_section"]),
    ("description", "Official customer-menu description (Allergen Checker)", lambda d: d["description"]),
    ("ingredients", "Ingredient lines as printed on the spec sheet", lambda d: d["ingredients"]),
    ("variants", "Options of one dish: option label and its ingredient lines (a label followed by ' *' is written for this database - the sheet prints that option without a name)",
     lambda d: ["%s%s: %s" % (v["name"], " *" if v.get("name_basis") else "", "; ".join(v["ingredients"])) for v in d["variants"] or []] or None),
    ("components", "Batch / how-to sheets (COMP-nnn) that ingredient lines refer to", lambda d: ["%s %s - for '%s'" % (
        c["component_id"], c["component_name"], c["ingredient_line"]) for c in d["components"] or []] or None),
    ("ingredients_without_component_sheet", "Ingredient lines for which the document has no batch / how-to sheet", lambda d: d["ingredients_without_component_sheet"]),
    ("allergens", "Official Allergen Checker labels (Contains / May contain / Suitable for); 'Not specified in source' when there is no confirmed entry",
     allergen_cell),
    ("allergen_status", "official_allergen_checker | no_confirmed_published_entry | no_published_entry", lambda d: d["allergen_status"]),
    ("allergen_match_confidence", "high | mixed | medium | low: how well the dish matches the published entry", lambda d: d["allergen_match_confidence"]),
    ("allergen_note", "Why the allergens are (or are not) given", lambda d: d["allergen_note"]),
    ("energy_kcal", "Official kcal per portion (Allergen Checker)", energy_cell),
    ("sheet_markings", "GF / VG / Vegan markings printed on the spec sheet", markings_cell),
    ("alcohol_lines", "Ingredient lines that name an alcohol", lambda d: (d["dietary_information"] or {}).get("alcohol_related_ingredient_lines")),
    ("preparation", "Make-ahead lines and cross-references to the component sheets", lambda d: [p["text"] for p in d["preparation"] or []] or None),
    ("cooking_instructions", "Printed heating / torching instructions", lambda d: d["cooking_instructions"]),
    ("method", "Method as printed on the sheet (step numbers as printed)", lambda d: numbered(d["official_information"]["method"])),
    ("step_by_step_captions", "Captions of the step-by-step photos, as printed", lambda d: d["official_information"]["step_by_step_captions"]),
    ("must_do", "MUST DO lines as printed", lambda d: d["official_information"]["must_do"]),
    ("red_instructions", "Instructions printed in red on the sheet", lambda d: d["official_information"]["red_instructions"]),
    ("garnishes", "Official Garnish Guide list and the garnish wording of the spec sheet", garnish_cell),
    ("crockery", "Crockery as printed", lambda d: d["official_information"]["crockery"]),
    ("mep", "Small equipment as printed", lambda d: d["official_information"]["mep"]),
    ("packaging", "PACKAGING box as printed (delivery and kids items)", packaging_cell),
    ("photo_observations", "What the photo on the spec sheet shows (visual observation, not an ingredient list)", lambda d: d["official_information"]["photo_observations"]),
    ("serving_temperature", "Never stated in the source", lambda d: d["serving_temperature"]),
    ("storage_requirements", "Never stated in the source for a served dessert (storage lines of batches are on the Components sheet)",
     lambda d: d["storage_requirements"]),
    ("portion_size", "Portion statement where the source gives one (e.g. 'Sharer', 'Kids portion')", lambda d: d["portion_size"]),
    ("price", "No per-dessert price is published in the source", lambda d: d["price"]),
    ("price_context", "Menu-level offer that includes this dessert, with its published price",
     lambda d, ctx: ctx["offers"].get(d["id"])),
    ("special_service_instructions", "Printed lines about sparklers, allergy skewers, torching, dips", lambda d: d["special_service_instructions"]),
    ("training_summary", AI_NOTE + ": what the dish is", lambda d: d["training_notes"]["summary"]),
    ("training_component_preparation", AI_NOTE + ": how to prepare each component", lambda d: d["training_notes"]["component_preparation"]),
    ("training_common_mistakes", AI_NOTE + ": common mistakes", lambda d: d["training_notes"]["common_mistakes"]),
    ("training_tips", AI_NOTE + ": tips", lambda d: d["training_notes"]["tips"]),
    ("quality_checklist", "Final check list: [From the spec sheet] = official, [General kitchen practice] = AI-generated advice", checklist_cell),
    ("conflicts_and_flags", "Conflicting, missing or unclear information found in the source", lambda d: d["conflicts_and_flags"]),
    ("menu_label", "Label of the sheet's button in the document's menu", lambda d: d["official_information"]["menu_label"]),
    ("sheet_title", "Title printed on the spec sheet", lambda d: d["official_information"]["sheet_title"]),
    ("sheet_date", "Date printed in the sheet's title", lambda d: d["official_information"]["sheet_date"]),
    ("extra_sheets", "Other sheets of the same dish in the document", lambda d: d["extra_sheets"]),
    ("source_page", "Page of the 26-page document that holds the sheet", lambda d: d["source"]["page_number"]),
    ("source_page_reference", "Page reference with the page url", lambda d: d["source"]["page_reference"]),
    ("source_url", "Url of the spec sheet image", lambda d: d["source"]["url"]),
    ("also_listed_on", "The same sheet filed on other pages (page, section, image urls)", listing_cell),
    ("pdf_sources", "Linked PDFs that also hold this dessert", lambda d: pdf_cell(d["source"])),
    ("verification", "How the record was verified, and when", lambda d: ["%s: %s" % (k, v) for k, v in d["verification_status"].items()] or None),
    ("missing_fields", "Fields that read 'Not specified in source'", lambda d: d["missing_fields"]),
]


def dessert_rows(db):
    ctx = {"offers": offers_by_dessert(db)}
    return [[cell(fn(d, ctx) if fn.__code__.co_argcount == 2 else fn(d)) for _, _, fn in DESSERT_COLUMNS] for d in db["desserts"]]


# ---------------------------------------------------------------------------------------- other sheets
def table_cell(c):
    t = c.get("ingredient_table")
    if not t:
        return None
    return ["Quantity table (columns %s): %s" % (" / ".join(t["columns"]), "; ".join(
        "%s%s: %s" % ("%s - " % r["group"] if r.get("group") else "", r["item"], " / ".join(r["quantities"])) for r in t["rows"]))]


COMPONENT_COLUMNS = [
    ("id", "Record id: COMP-nnn", lambda c: c["id"]),
    ("name", "Name of the batch / how-to sheet", lambda c: c["name"]),
    ("kind", "batch | how_to", lambda c: c["kind"]),
    ("spec_title", "Title printed on the sheet", lambda c: c["spec_title"]),
    ("menu_label", "Label of the sheet's button in the document's menu", lambda c: c["menu_label"]),
    ("sheet_date", "Date in the sheet's title", lambda c: c["sheet_date"]),
    ("used_by_desserts", "Dessert records that use it, directly or through another component", lambda c: c["used_by_desserts"]),
    ("used_by_sweet_items_not_desserts", "Sweet items that are not desserts and use it (see the excluded sheet)", lambda c: c["used_by_sweet_items_not_desserts"]),
    ("ingredients", "Ingredient lines as printed (for a quantity table: its 1x column)", lambda c: c["ingredients"]),
    ("ingredient_table", "Quantity table for several batch sizes, as printed", table_cell),
    ("ingredient_groups", "Ingredient groups as printed (e.g. Dry Mix / Wet Mix)", lambda c: ["%s: %s" % (g["name"], "; ".join(g["ingredients"])) if g.get("name")
                                                                                              else "; ".join(g["ingredients"]) for g in c["ingredient_groups"] or []] or None),
    ("notes", "NOTES lines as printed", lambda c: c["notes"]),
    ("must_do", "MUST DO lines as printed", lambda c: c["must_do"]),
    ("yield", "Yield as printed", lambda c: c["yield"]),
    ("preparation_steps", "Preparation steps as printed", lambda c: c["preparation_steps"]),
    ("step_by_step_captions", "Photo captions printed apart from the numbered steps", lambda c: c["step_by_step_captions"]),
    ("cooking_instructions", "Printed temperatures / cooking lines", lambda c: c["cooking_instructions"]),
    ("storage_requirements", "Storage lines as printed", lambda c: c["storage_requirements"]),
    ("serving_temperature", "Never stated in the source", lambda c: c["serving_temperature"]),
    ("photo_observations", "What the photo on the sheet shows (visual observation)", lambda c: c["photo_observations"]),
    ("allergens", "Not published per component in the source", lambda c: c["allergens"]),
    ("allergen_note", "Why allergens are not given", lambda c: c["allergen_note"]),
    ("components", "Other component sheets this sheet refers to", lambda c: ["%s for '%s'" % (x["component_id"], x["ingredient_line"]) for x in c["components"] or []] or None),
    ("training_summary", AI_NOTE + ": what the component is", lambda c: c["training_notes"]["summary"]),
    ("training_tips", AI_NOTE + ": tips", lambda c: c["training_notes"]["tips"]),
    ("conflicts_and_flags", "Conflicting, missing or unclear information found in the source", lambda c: c["conflicts_and_flags"]),
    ("source_page_reference", "Page reference with the page url", lambda c: c["source"]["page_reference"]),
    ("source_url", "Url of the sheet image", lambda c: c["source"]["url"]),
    ("also_listed_on", "The same sheet filed on other pages (page, section, image urls)", listing_cell),
    ("pdf_sources", "Linked PDFs that also hold this sheet", lambda c: pdf_cell(c["source"])),
    ("verification", "How the record was verified, and when", lambda c: ["%s: %s" % (k, v) for k, v in c["verification_status"].items()]),
    ("missing_fields", "Fields that read 'Not specified in source'", lambda c: c["missing_fields"]),
]

MENU_ITEM_COLUMNS = [
    ("record_id", "Record this official menu entry was matched to", lambda r: r["record_id"]),
    ("record_name", "Name of that record", lambda r: r["record_name"]),
    ("record_kind", "dessert | sweet item that is not a dessert", lambda r: r["record_kind"]),
    ("menu", "Official menu the entry is listed on", lambda r: r["e"]["menu"]),
    ("section", "Section of that menu", lambda r: r["e"]["section"]),
    ("menu_item_name", "Menu item name as published", lambda r: r["e"]["menu_item_name"]),
    ("recipe_id", "Recipe id on the Allergen Checker", lambda r: r["e"]["recipe_id"]),
    ("match_confidence", "high = dish name and description match; medium / low = a different version (labels NOT copied to the dessert)",
     lambda r: r["e"]["match_confidence"]),
    ("variant", "Option of the dish this entry describes, if any (a label written for this database where the sheet prints the option without a name)",
     lambda r: r["e"]["variant"]),
    ("suitable_for", "Official 'Suitable for' labels", lambda r: r["e"]["suitable_for"]),
    ("contains", "Official 'Contains' labels", lambda r: r["e"]["contains"]),
    ("may_contain", "Official 'May contain' labels", lambda r: r["e"]["may_contain"]),
    ("energy_kcal", "Official kcal per portion", lambda r: r["e"]["energy_kcal"]),
    ("description", "Official menu description", lambda r: r["e"]["description"]),
    ("match_note", "How the entry was matched", lambda r: r["e"]["match_note"]),
    ("menu_url", "Url of the menu on the Allergen Checker", lambda r: r["e"]["menu_url"]),
]


def menu_item_rows(db):
    rows = []
    for kind, recs in (("dessert", db["desserts"]), ("sweet item that is not a dessert", db["excluded_sweet_items"])):
        for r in recs:
            for e in (r.get("allergens") or {}).get("menu_items") or []:
                rows.append({"record_id": r["id"], "record_name": r["name"], "record_kind": kind, "e": e})
    return rows


EXCLUDED_COLUMNS = [
    ("id", "Record id: SWEET-nnn", lambda a: a["id"]),
    ("name", "Name of the sweet item", lambda a: a["name"]),
    ("category", "Category of the item", lambda a: a["category"]),
    ("why_not_a_dessert", "Why it is not counted as a dessert", lambda a: a["why_not_a_dessert"]),
    ("spec_status", "How far its spec sheet could be checked", lambda a: a["spec_status"]),
    ("spec_sheet_title", "Title printed on the sheet", lambda a: a["spec_sheet_title"]),
    ("spec_date", "Date in the sheet's title", lambda a: a["spec_date"]),
    ("page", "Page of the 26-page document that holds the sheet", lambda a: a["page"]),
    ("page_reference", "Page reference", lambda a: a["page_reference"]),
    ("url", "Url of the sheet image", lambda a: a["url"]),
    ("ingredients", "Ingredient lines as printed", lambda a: a["ingredients"]),
    ("crockery", "Crockery / packaging as printed", lambda a: a["crockery"]),
    ("mep", "Small equipment as printed", lambda a: a["mep"]),
    ("method", "Method as printed", lambda a: a["method"]),
    ("heat_lines", "Lines about heating", lambda a: a["heat_lines"]),
    ("steps", "Step-by-step captions", lambda a: a["steps"]),
    ("components", "Component sheets its ingredient lines refer to", lambda a: ["%s for '%s'" % (x["component_id"], x["ingredient_line"]) for x in a["components"] or []] or None),
    ("allergens", "Official Allergen Checker labels, as for desserts", lambda a: allergen_cell(a) if a.get("allergens") else None),
    ("allergen_note", "Why the allergens are (or are not) given", lambda a: a["allergens"]["note"] if a.get("allergens") else None),
    ("notes", "Notes", lambda a: a["notes"]),
]

PAGE_COLUMNS = [
    ("page", "Page number of 26", lambda p: p["page"]),
    ("section", "Section title of the page", lambda p: p["section"]),
    ("url", "Url of the page", lambda p: p["url"]),
    ("records", "Dessert / component records whose sheet is filed on this page", lambda p: p["records"]),
    ("dessert_content", "What the page holds", lambda p: p["dessert_content"]),
]

HC_COLUMNS = [
    ("id", "HC-nn", lambda h: h["id"]),
    ("topic", "Topic", lambda h: h["topic"]),
    ("question", "Question for the head chef", lambda h: h["question"]),
    ("records", "Records it concerns", lambda h: h["records"]),
    ("evidence", "Where the gap was found", lambda h: h["evidence"]),
]

GLOSSARY_COLUMNS = [
    ("sheet", "Workbook sheet", lambda g: g[0]),
    ("column", "Column heading (= CSV heading for the Desserts sheet)", lambda g: g[1]),
    ("meaning", "What the column holds", lambda g: g[2]),
]

SHEETS = [                                    # (sheet name, what it holds, columns, row builder, frozen panes)
    ("Desserts", "dessert records", DESSERT_COLUMNS, lambda db: dessert_rows(db), "D5"),
    ("Components", "batch and how-to sheets", COMPONENT_COLUMNS, lambda db: rows_for(COMPONENT_COLUMNS, db["components"]), "D5"),
    ("Allergen menu items", "official Allergen Checker entries matched to a record", MENU_ITEM_COLUMNS,
     lambda db: rows_for(MENU_ITEM_COLUMNS, menu_item_rows(db)), "D5"),
    ("Excluded sweet items", "sweet items reviewed and not counted as desserts", EXCLUDED_COLUMNS,
     lambda db: rows_for(EXCLUDED_COLUMNS, db["excluded_sweet_items"]), "D5"),
    ("Pages reviewed", "pages of the source document reviewed", PAGE_COLUMNS, lambda db: rows_for(PAGE_COLUMNS, db["pages_reviewed"]), "C5"),
    ("Head-chef confirmations", "open questions for the head chef", HC_COLUMNS, lambda db: rows_for(HC_COLUMNS, db["needs_head_chef_confirmation"]), "C5"),
    ("Column glossary", "meaning of every column of every sheet", GLOSSARY_COLUMNS, lambda db: glossary_rows(), "C5"),
]


def rows_for(columns, items):
    return [[cell(fn(item)) for _, _, fn in columns] for item in items]


def glossary_rows():
    return [(name, key, meaning) for name, _, columns, _, _ in SHEETS[:-1] for key, meaning, _ in columns]


# ------------------------------------------------------------------------------------------------- CSV
def write_csv(db):
    header = [key for key, _, _ in DESSERT_COLUMNS]
    rows = dessert_rows(db)
    with CSV_FILE.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\r\n")
        writer.writerow(header)
        writer.writerows(rows)
    return header, rows


# ------------------------------------------------------------------------------------------------ XLSX
def load_style():
    """The spreadsheet skill's style helpers (templates/base.py), or a plain fallback with the same layout."""
    skill_dir = os.environ.get("XLSX_SKILL_DIR")
    if skill_dir and (Path(skill_dir) / "templates" / "base.py").exists():
        sys.path.insert(0, str(Path(skill_dir) / "templates"))
        import base                                                    # noqa: E402  (Apache-2.0, Z.ai spreadsheet skill)
        return base, "spreadsheet skill styles (%s)" % base.get_active_style()
    from openpyxl.styles import Alignment as A, Font as F              # noqa: E402
    import unicodedata                                                 # noqa: E402

    def width_of(text):
        return sum(1.7 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text)) if text is not None else 0

    class Plain:
        @staticmethod
        def setup_sheet(ws, title=None, last_col=None):
            ws.column_dimensions["A"].width = 3
            ws.row_dimensions[1].height, ws.row_dimensions[2].height, ws.row_dimensions[3].height = 15, 32, 8
            if title and last_col:
                ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=last_col)
                c = ws.cell(row=2, column=2, value=title)
                c.font, c.alignment = F(size=16, bold=True), A(horizontal="left", vertical="center")

        @staticmethod
        def style_header_row(ws, row_num, col_start, col_end):
            for col in range(col_start, col_end + 1):
                ws.cell(row=row_num, column=col).font = F(bold=True)
                ws.cell(row=row_num, column=col).alignment = A(horizontal="center", vertical="center", wrap_text=True)
            ws.row_dimensions[row_num].height = 28

        @staticmethod
        def style_data_row(ws, row_num, col_start, col_end, row_index):
            for col in range(col_start, col_end + 1):
                ws.cell(row=row_num, column=col).alignment = A(horizontal="left", vertical="top", wrap_text=True)
            ws.row_dimensions[row_num].height = 22

        @staticmethod
        def auto_fit_columns(ws, min_width=8, max_width=28, header_row=None, data_start_row=None):
            for col in range(2, ws.max_column + 1):
                widest = max((width_of(ws.cell(row=r, column=col).value) for r in range(data_start_row or HEADER_ROW + 1, ws.max_row + 1)), default=0)
                ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = min(max_width, max(min_width, widest + 2))

        @staticmethod
        def auto_fit_row_heights(ws, header_row=None, data_start_row=None, data_end_row=None, **_):
            for r in range(data_start_row or HEADER_ROW + 1, (data_end_row or ws.max_row) + 1):
                lines = 1
                for col in range(2, ws.max_column + 1):
                    c = ws.cell(row=r, column=col)
                    if c.value is not None:
                        lines = max(lines, math.ceil(width_of(c.value) / max(1.0, 0.9 * (ws.column_dimensions[c.column_letter].width or 11))))
                ws.row_dimensions[r].height = 22 + 16 * (lines - 1)

        @staticmethod
        def font_caption():
            return F(size=9, italic=True)

    return Plain, "plain (set XLSX_SKILL_DIR to the spreadsheet skill directory for styled output)"


def write_sheet(wb, name, title, columns, rows, note, freeze="D5"):
    """One table sheet in the standard layout: title B2, header row 4, data from row 5, source note below."""
    ws = wb.create_sheet(name)
    style = wb._style
    last_col = len(columns) + 1
    style.setup_sheet(ws, title=title, last_col=last_col)
    for ci, (key, _, _) in enumerate(columns, start=2):
        ws.cell(row=HEADER_ROW, column=ci, value=key)
    style.style_header_row(ws, HEADER_ROW, 2, last_col)
    for ri, row in enumerate(rows):
        r = FIRST_DATA_ROW + ri
        for ci, value in enumerate(row, start=2):
            c = ws.cell(row=r, column=ci, value=value)
            c.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)      # tall rows: values start at the top
        style.style_data_row(ws, r, 2, last_col, ri)
    last_row = FIRST_DATA_ROW + len(rows) - 1
    style.auto_fit_columns(ws, min_width=9, max_width=28, header_row=HEADER_ROW, data_start_row=FIRST_DATA_ROW)
    for ci in range(2, last_col + 1):                     # long text gets a wide column, so a row stays a scannable height
        longest = max((len(str(ws.cell(row=r, column=ci).value)) for r in range(FIRST_DATA_ROW, last_row + 1)), default=0)
        letter = ws.cell(row=1, column=ci).column_letter
        ws.column_dimensions[letter].width = min(MAX_COL_WIDTH, max(ws.column_dimensions[letter].width or 9, math.ceil(longest / float(CHARS_PER_LINE)) + 2))
    style.auto_fit_row_heights(ws, header_row=HEADER_ROW, data_start_row=FIRST_DATA_ROW, data_end_row=last_row)
    for r in range(FIRST_DATA_ROW, last_row + 1):
        ws.row_dimensions[r].height = min(ws.row_dimensions[r].height or 22, MAX_ROW_HEIGHT)
    note_row = last_row + 3                               # one empty row, then the source note across the table width
    ws.merge_cells(start_row=note_row, start_column=2, end_row=note_row, end_column=last_col)
    note_cell = ws.cell(row=note_row, column=2, value=note)
    note_cell.font = style.font_caption()
    note_cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
    ws.row_dimensions[note_row].height = 30
    ws.freeze_panes = freeze
    ws.auto_filter.ref = "B%d:%s%d" % (HEADER_ROW, ws.cell(row=1, column=last_col).column_letter, last_row)
    ws.page_setup.orientation = "landscape"
    ws.print_title_rows = "%d:%d" % (HEADER_ROW, HEADER_ROW)      # the heading repeats on every printed page
    if len(columns) <= 8:                                         # narrow sheets also fit on one page wide
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    return ws


def readme_rows(db):
    conv = db["conventions"]
    return [
        ("What this workbook is", "%s - dessert training database extracted from '%s' (%s). Internal training use." % (
            db["restaurant"], db["document_title"], db["source_url"])),
        ("Generated", "%s from bills_desserts_database.json, the master file: JSON, SQL, CSV and this workbook hold the same records." % db["last_extracted"]),
        ("Record counts", "%d dessert records (%s), %d component (batch / how-to) sheets, %d sweet items that are not desserts." % (
            db["total_desserts"], ", ".join("%s %d" % kv for kv in sorted(db["counts_by_record_type"].items())), db["total_components"],
            len(db["excluded_sweet_items"]))),
        ("'Not specified in source'", conv["missing_value"]),
        ("'None listed'", "The official list exists but is empty (for example a dish whose Allergen Checker entry lists nothing under 'May contain')."),
        ("Verbatim text", conv["verbatim"] + " In this workbook a paragraph break inside one cell is shown as '¶' and the items of one list are separated by ' | '."),
        ("Official vs AI-generated", conv["official_vs_ai"] + ". Columns whose key starts with training_ are AI-generated; "
                                    "quality_checklist marks each item [From the spec sheet] or [General kitchen practice]."),
        ("Allergen confidence", "; ".join("%s = %s" % kv for kv in conv["allergen_confidence"].items())),
        ("Allergen sources", "Bill's official Allergen Checker (Ten Kites 'viewthe.menu', linked from the document's contents page): %d menus saved; "
                             "one row per matched menu item on the sheet 'Allergen menu items'." % len(db["allergen_menus"])),
        ("Ids", conv["ids"]),
        ("Sheets", "Desserts = one row per dessert record (identical to the CSV); Components = batch and how-to sheets; "
                   "Allergen menu items = every official menu entry matched to a record; Excluded sweet items = sweet products reviewed and not counted as desserts; "
                   "Pages reviewed = the 26 pages of the document; Head-chef confirmations = open questions; Column glossary = meaning of every column."),
        ("Prices", "No per-dessert price is published anywhere in the source: the column 'price' reads 'Not specified in source' for every dessert. "
                   "Menu-level offers that include a dessert are listed in 'price_context'."),
        ("Serving temperature / storage", "Never stated for a served dessert in the source: both columns read 'Not specified in source'. "
                                          "Printed heating instructions are kept in cooking_instructions; storage lines of batches are on the Components sheet."),
        ("Open questions", "%d topics need the head chef's confirmation - see the sheet 'Head-chef confirmations'. Nothing missing was guessed." % len(
            db["needs_head_chef_confirmation"])),
        ("Rebuild", "scripts/build_database.py -> scripts/export_sql.py -> scripts/export_tables.py -> scripts/validate.py "
                    "(report: bills_desserts_validation_report.json)."),
    ]


def write_xlsx(db):
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    wb._style, style_name = load_style()
    note = "%s - generated %s from bills_desserts_database.json. 'Not specified in source' = the source does not state it; 'None listed' = the official list is empty." % (
        db["document_title"], db["last_extracted"])
    for name, what, columns, build, freeze in SHEETS:
        rows = build(db)
        write_sheet(wb, name, "Bill's Restaurants - %s (%d)" % (what, len(rows)), columns, rows, note, freeze=freeze)
    readme = readme_rows(db)
    ws = wb.create_sheet("Read me")
    wb._style.setup_sheet(ws, title="How to read this workbook", last_col=3)
    for ci, heading in enumerate(("topic", "explanation"), start=2):
        ws.cell(row=HEADER_ROW, column=ci, value=heading)
    wb._style.style_header_row(ws, HEADER_ROW, 2, 3)
    for ri, row in enumerate(readme):
        r = FIRST_DATA_ROW + ri
        for ci, value in enumerate(row, start=2):
            ws.cell(row=r, column=ci, value=value).alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
        wb._style.style_data_row(ws, r, 2, 3, ri)
    ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 30, 110
    wb._style.auto_fit_row_heights(ws, header_row=HEADER_ROW, data_start_row=FIRST_DATA_ROW, data_end_row=FIRST_DATA_ROW + len(readme) - 1)
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.freeze_panes = "B5"
    wb.properties.creator = "Z.ai"
    wb.properties.title = "Bill's Restaurants - dessert training database"
    wb.properties.description = "Generated from bills_desserts_database.json for internal training use."
    wb.save(XLSX_FILE)
    return style_name, [s[0] for s in SHEETS] + ["Read me"]


# ------------------------------------------------------------------------------------------------- main
def main():
    db = json.loads(DB_FILE.read_bytes().decode("utf-8"))
    header, d_rows = write_csv(db)
    print("wrote %s - %d rows x %d columns" % (CSV_FILE.name, len(d_rows), len(header)))
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        print("openpyxl is not installed in this interpreter - use the project venv: .venv/bin/python -I scripts/export_tables.py")
        return 2
    style_name, sheets = write_xlsx(db)
    print("wrote %s - sheets: %s (styles: %s)" % (XLSX_FILE.name, ", ".join(sheets), style_name))

    # read both files back: every dessert once, in master order, no empty cell, CSV and workbook identical
    from openpyxl import load_workbook

    ids = [d["id"] for d in db["desserts"]]
    with CSV_FILE.open(encoding="utf-8-sig", newline="") as fh:
        csv_rows = list(csv.reader(fh))
    problems = ["csv header differs"] if csv_rows[0] != header else []
    problems += ["csv ids differ"] if [r[0] for r in csv_rows[1:]] != ids else []
    problems += ["csv row width"] if any(len(r) != len(header) for r in csv_rows) else []
    wb = load_workbook(XLSX_FILE, read_only=True)
    grid = [list(r) for r in wb["Desserts"].iter_rows(min_row=1, max_row=FIRST_DATA_ROW + len(ids) - 1, max_col=len(header) + 1, values_only=True)]
    wb.close()
    x_head, x_rows = grid[HEADER_ROW - 1][1:], [r[1:] for r in grid[FIRST_DATA_ROW - 1:]]
    problems += ["xlsx header differs"] if x_head != header else []
    problems += ["xlsx ids differ"] if [r[0] for r in x_rows] != ids else []
    blank = sum(1 for rows in (csv_rows[1:], x_rows) for r in rows for v in r if v is None or str(v).strip() == "")
    problems += ["%d empty cells" % blank] if blank else []
    problems += ["xlsx differs from csv"] if x_rows != csv_rows[1:] else []
    print("read-back check: %s" % ("OK - CSV and the XLSX sheet 'Desserts' are identical, %d desserts, no empty cell" % len(ids) if not problems
                                  else "; ".join(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
