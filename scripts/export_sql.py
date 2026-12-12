#!/usr/bin/env python3
"""Export the master JSON to SQL:  deliverables/bills_desserts_schema.sql + bills_desserts_data.sql

How it works (no SQL statement is ever assembled from data in this script):
  1. An empty in-memory SQLite database is created with fixed CREATE TABLE / CREATE INDEX statements.
  2. Every row from the JSON is inserted with parameter binding (executemany + fixed statements).
  3. bills_desserts_schema.sql is written from the database's own catalogue (sqlite_master) and
     bills_desserts_data.sql from the database's own dump (Connection.iterdump), so SQLite itself
     quotes every value.  The data file keeps only the INSERT statements, parents before children.
  4. Self-check: the written text is parsed back into rows, compared with the rows that were inserted,
     and replayed in file order into a fresh database with foreign keys enforced.

The SQL uses portable types only (TEXT / INTEGER / REAL, ISO-8601 dates, 0/1 booleans, JSON stored
as TEXT) so it loads in SQLite and PostgreSQL alike (differences are listed in the schema header
and in the data dictionary).

Usage: python3 -I export_sql.py
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
OUT_DIR = PROJECT_ROOT / "deliverables"
DB_FILE = OUT_DIR / "bills_desserts_database.json"
SCHEMA_FILE = OUT_DIR / "bills_desserts_schema.sql"
DATA_FILE = OUT_DIR / "bills_desserts_data.sql"

sys.path.insert(0, str(SCRIPTS_DIR))

from build_database import parse_ingredient  # noqa: E402

# (table, number of columns) in insertion order — children after their parents.
TABLES = (
    ("desserts", 10), ("dessert_service_details", 7), ("dessert_presentation", 6), ("dessert_training", 2), ("dessert_sheet_info", 10),
    ("components", 9), ("component_recipes", 10), ("component_sources", 10),
    ("allergen_matches", 10), ("allergens", 5), ("dietary_information", 9), ("ingredients", 11), ("dessert_components", 8),
    ("preparation_steps", 7), ("plating_instructions", 6), ("quality_checklists", 6), ("source_references", 10),
    ("menus", 6), ("dessert_menus", 2), ("data_quality_flags", 4), ("excluded_sweet_items", 13), ("database_metadata", 2),
)
TABLE_NAMES = tuple(t for t, _ in TABLES)
AUTO_ID_FIRST = {"allergen_matches", "allergens", "dietary_information", "ingredients", "dessert_components", "preparation_steps",
                 "plating_instructions", "quality_checklists", "source_references", "data_quality_flags"}

SCHEMA_HEADER = """-- Bill's Restaurants - Dessert Kitchen Training Database (schema)
-- Generated from bills_desserts_database.json (the master source of truth) on {date}.
-- Compatible with SQLite 3 and PostgreSQL 10+.
--
-- CONVENTIONS
--   * NULL everywhere means 'Not specified in source'. Nothing is guessed or defaulted.
--   * Columns listed as (JSON) hold a JSON document stored as TEXT.
--     PostgreSQL: cast with ::jsonb to query inside them.
--   * Booleans are INTEGER 0/1. Dates are ISO-8601 TEXT.
--   * "*_id INTEGER PRIMARY KEY" columns are filled explicitly in the data file (no sequence is needed in PostgreSQL).
--   * Table and column names are lower-case; the data file quotes them (identical names in both engines).
--   * Column notes for every table are given in the comment block above each CREATE TABLE below.
--   * Rules that are checked by the validation script rather than by constraints:
--       - ingredients, preparation_steps and source_references: exactly one of dessert_id / component_id is set.
--       - allergens holds confirmed ('high' confidence) labels only; see allergen_matches for every candidate match.
--
-- LOAD ORDER
--   1) bills_desserts_schema.sql   2) bills_desserts_data.sql
--   Enable foreign key enforcement when loading (SQLite: PRAGMA foreign_keys=ON; PostgreSQL: on by default).
--   The data file holds INSERT statements only, in one transaction, parents before children, so it loads
--   with foreign keys enforced once the schema is in place.
--
-- DIFFERENCES BETWEEN SQLITE AND POSTGRESQL
--   * SQLite: "x INTEGER PRIMARY KEY" is the row id. PostgreSQL: a plain integer primary key. The data file supplies every id.
--   * SQLite stores the schema exactly as written here; PostgreSQL folds unquoted names to lower-case (the same names).
--   * No SQLite-only types are used (no BLOB); all text is UTF-8.
--   * The data file is a plain transaction: BEGIN TRANSACTION; ... COMMIT;  (valid in both engines).
"""

TABLE_NOTES = {
    "desserts": "one row per dessert record",
    "dessert_service_details": "one row per dessert: service facts (always NULL where the source is silent)",
    "dessert_presentation": "one row per dessert: printed presentation facts and the photo description (JSON)",
    "dessert_training": "one row per dessert: AI-generated training advice (JSON) - NOT official instruction",
    "dessert_sheet_info": "one row per dessert: sheet details, provenance, missing fields and the complete record (raw_json)",
    "components": "one row per batch / how-to recipe (COMP-nnn)",
    "component_recipes": "one row per component: the recipe as printed (JSON columns)",
    "component_sources": "one row per component: provenance, usage, flags, AI notes and the complete record",
    "allergen_matches": "every official Allergen Checker menu item matched to a dessert, with match_confidence high / medium / low",
    "allergens": "confirmed allergen labels only (high-confidence matches): one row per label",
    "dietary_information": "one row per dessert with dietary data (official 'Suitable for' labels, kcal, sheet markings)",
    "ingredients": "one row per ingredient line of a dessert or a component (verbatim text + parsed quantity)",
    "dessert_components": "links a dessert's ingredient lines to the component sheets they refer to",
    "preparation_steps": "preparation steps of desserts and component recipes",
    "plating_instructions": "verbatim method steps and step-by-step captions",
    "quality_checklists": "QC checklist items with their basis (spec = official; general_kitchen_practice = AI suggestion)",
    "source_references": "every image, PDF page, allergen menu and document a record was built from",
    "menus": "official menus (Allergen Checker) and spec pages of the document",
    "dessert_menus": "which desserts appear on which menu / spec page",
    "data_quality_flags": "contradictions and notes found in the source, plus the questions for the head chef",
    "excluded_sweet_items": "sweet items reviewed and judged NOT to be desserts (breakfast pancakes, porridge, granola, French toast, milkshakes)",
    "database_metadata": "document-level information: source, dates, conventions, pages reviewed, missing information, glossary ...",
}

COLUMN_NOTES = {
    "dessert_id": "DESSERT-nnn", "component_id": "COMP-nnn", "parent_dessert_id": "core dessert a variant is a version of",
    "record_type": "core_dessert | additional_dessert | section_variant | delivery_variant | legacy_pdf | name_only",
    "description": "official customer-menu description; NULL if not published",
    "allergen_status": "official_allergen_checker | no_confirmed_published_entry | no_published_entry",
    "sheet_date": "date of the spec: from the sheet's title in the document's menu (dessert sheets print no date themselves), else from the sheet image",
    "portion_size_text": "portion statement as printed; NULL if not stated", "price": "always NULL: no per-dessert price is published",
    "serving_temperature": "always NULL: never stated in the source", "temperature_related_instructions": "(JSON) heating/torching as printed",
    "storage_requirements": "(JSON) storage lines as printed; NULL for dishes", "price_context": "(JSON) menu/section-level prices that do exist",
    "special_service_instructions": "(JSON) printed lines about sparklers, allergy skewers, torching, dips",
    "garnishes": "(JSON) official garnish-guide list + quoted garnish sentences", "crockery": "(JSON)", "mep": "(JSON) small equipment as printed",
    "packaging": "(JSON) delivery packaging", "photo_observations": "(JSON) visual description of the sheet photo",
    "training_notes": "(JSON) AI-generated advice - not official instruction", "verification_status": "(JSON) how the record was verified",
    "missing_fields": "(JSON) fields that are NULL because the source does not specify them", "conflicts_and_flags": "(JSON)",
    "raw_json": "the complete record as JSON text", "ingredients": "(JSON) ingredient lines as printed", "notes": "(JSON)",
    "must_do": "(JSON)", "preparation_steps": "(JSON) steps as printed", "cooking_instructions": "(JSON) printed temperatures",
    "used_by_desserts": "(JSON) desserts using the component, directly or via another component", "allergen_note": "why allergens are NULL",
    "match_confidence": "high = name and description match; medium = same dish, details differ; low = nearest entry only (labels NOT copied)",
    "label_type": "contains | may_contain", "label": "official allergen label", "suitable_for": "(JSON) official 'Suitable for' labels",
    "suitable_for_varies": "1 when the labels differ between matched menu items (then suitable_for is NULL)",
    "energy_kcal": "official kcal per portion; NULL if it varies or is not published", "status": "official_allergen_checker or Not specified in source",
    "sheet_markings": "(JSON) GF / VG / Vegan markings printed on the spec sheet", "alcohol_related_lines": "(JSON) lines naming an alcohol (text evidence)",
    "ingredient_text": "verbatim ingredient line", "quantity_text": "parsed quantity (heuristic; the verbatim line is authoritative)",
    "quantity_numeric": "number part of the quantity", "measure_unit": "g | ml | kg | l", "item_name": "ingredient without its quantity",
    "variant_name": "set when the line belongs to an option of the dish: the option's name as printed, or - where the sheet prints the option without a name (Kids Sundae, GF Kids Sundae) - a label written for this database (name_basis in the record's raw_json > variants)", "linked_component_id": "component sheet this line refers to",
    "related_dessert_id": "set when a line is built to another dessert's spec (e.g. the trio of mini desserts)",
    "step_kind": "component_reference | make_ahead_or_prep_instruction (verbatim) | component_recipe_step | photo_caption (a component sheet's caption printed apart from its numbered steps)",
    "instruction": "text of the step", "is_verbatim": "1 = quoted from the sheet; 0 = generated reference line",
    "step_no": "number printed on the sheet (NULL if unnumbered)", "instruction_source": "method | step_by_step",
    "unnumbered_on_sheet": "1 if the sheet prints no step number", "check_text": "the check", "basis": "spec | general_kitchen_practice",
    "is_official": "1 = taken from the spec sheet; 0 = suggested good practice only (AI)",
    "reference_type": "spec_image | pdf | allergen_checker | document", "is_primary": "1 = main source of the record",
    "menu_type": "customer_menu_allergen_checker | spec_page", "page_no": "document page for spec pages",
    "record_type_flag": "dessert | component | head_chef_question", "flag_text": "contradiction, note or question",
    "why_not_a_dessert": "reason the sweet item is not counted as a dessert", "key": "metadata key", "value": "metadata value (JSON or text)",
}


def js(value):
    return None if value is None else json.dumps(value, ensure_ascii=False, sort_keys=True)


def create_schema(conn):
    """Fixed DDL. Every statement is a short single-line literal."""
    conn.execute("CREATE TABLE desserts (dessert_id TEXT PRIMARY KEY, name TEXT NOT NULL, record_type TEXT NOT NULL, parent_dessert_id TEXT REFERENCES desserts (dessert_id), menu_section TEXT, description TEXT, allergen_status TEXT NOT NULL, portion_size_text TEXT, price REAL, serving_temperature TEXT)")
    conn.execute("CREATE TABLE dessert_service_details (dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id), temperature_related_instructions TEXT, storage_requirements TEXT, portion_size_basis TEXT, price_context TEXT, special_service_instructions TEXT, must_do TEXT)")
    conn.execute("CREATE TABLE dessert_presentation (dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id), garnishes TEXT, crockery TEXT, mep TEXT, packaging TEXT, photo_observations TEXT)")
    conn.execute("CREATE TABLE dessert_training (dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id), training_notes TEXT NOT NULL)")
    conn.execute("CREATE TABLE dessert_sheet_info (dessert_id TEXT PRIMARY KEY REFERENCES desserts (dessert_id), sheet_title TEXT, sheet_date TEXT, menu_label TEXT, source_url TEXT NOT NULL, page_reference TEXT NOT NULL, verification_status TEXT, missing_fields TEXT, conflicts_and_flags TEXT, raw_json TEXT NOT NULL)")
    conn.execute("CREATE TABLE components (component_id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, spec_title TEXT, menu_label TEXT, sheet_date TEXT, description TEXT, yield_text TEXT, allergen_note TEXT)")
    conn.execute("CREATE TABLE component_recipes (component_id TEXT PRIMARY KEY REFERENCES components (component_id), ingredients TEXT, ingredient_table TEXT, ingredient_groups TEXT, notes TEXT, must_do TEXT, preparation_steps TEXT, cooking_instructions TEXT, storage_requirements TEXT, crockery TEXT)")
    conn.execute("CREATE TABLE component_sources (component_id TEXT PRIMARY KEY REFERENCES components (component_id), source_url TEXT, page_reference TEXT, verification_status TEXT, spec_images TEXT, pdf_sources TEXT, conflicts_and_flags TEXT, training_notes TEXT, used_by_desserts TEXT, raw_json TEXT NOT NULL)")
    conn.execute("CREATE TABLE allergen_matches (allergen_match_id INTEGER PRIMARY KEY, dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id), menu_code TEXT NOT NULL, menu_name TEXT NOT NULL, menu_url TEXT, menu_section TEXT, recipe_id TEXT NOT NULL, menu_item_name TEXT, match_confidence TEXT, match_note TEXT)")
    conn.execute("CREATE TABLE allergens (allergen_id INTEGER PRIMARY KEY, dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id), allergen_match_id INTEGER NOT NULL REFERENCES allergen_matches (allergen_match_id), label_type TEXT NOT NULL CHECK (label_type IN ('contains','may_contain')), label TEXT NOT NULL)")
    conn.execute("CREATE TABLE dietary_information (dietary_id INTEGER PRIMARY KEY, dessert_id TEXT NOT NULL UNIQUE REFERENCES desserts (dessert_id), suitable_for TEXT, suitable_for_varies INTEGER NOT NULL DEFAULT 0, energy_kcal INTEGER, dietary_source TEXT, sheet_markings TEXT, alcohol_related_lines TEXT, status TEXT)")
    conn.execute("CREATE TABLE ingredients (ingredient_id INTEGER PRIMARY KEY, dessert_id TEXT REFERENCES desserts (dessert_id), component_id TEXT REFERENCES components (component_id), line_no INTEGER NOT NULL, ingredient_text TEXT NOT NULL, quantity_text TEXT, quantity_numeric REAL, measure_unit TEXT, item_name TEXT, variant_name TEXT, linked_component_id TEXT)")
    conn.execute("CREATE TABLE dessert_components (dessert_component_id INTEGER PRIMARY KEY, dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id), line_no INTEGER NOT NULL, ingredient_line TEXT NOT NULL, component_id TEXT REFERENCES components (component_id), related_dessert_id TEXT REFERENCES desserts (dessert_id), component_name TEXT, status TEXT NOT NULL)")
    conn.execute("CREATE TABLE preparation_steps (step_id INTEGER PRIMARY KEY, dessert_id TEXT REFERENCES desserts (dessert_id), component_id TEXT REFERENCES components (component_id), step_no INTEGER NOT NULL, step_kind TEXT NOT NULL, instruction TEXT NOT NULL, is_verbatim INTEGER NOT NULL)")
    conn.execute("CREATE TABLE plating_instructions (plating_id INTEGER PRIMARY KEY, dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id), step_no INTEGER, instruction TEXT NOT NULL, instruction_source TEXT NOT NULL, unnumbered_on_sheet INTEGER NOT NULL)")
    conn.execute("CREATE TABLE quality_checklists (qc_id INTEGER PRIMARY KEY, dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id), item_no INTEGER NOT NULL, check_text TEXT NOT NULL, basis TEXT NOT NULL CHECK (basis IN ('spec','general_kitchen_practice')), is_official INTEGER NOT NULL)")
    conn.execute("CREATE TABLE source_references (reference_id INTEGER PRIMARY KEY, dessert_id TEXT REFERENCES desserts (dessert_id), component_id TEXT REFERENCES components (component_id), reference_type TEXT NOT NULL, title TEXT, url TEXT, local_file TEXT, page_reference TEXT, note TEXT, is_primary INTEGER NOT NULL)")
    conn.execute("CREATE TABLE menus (menu_id TEXT PRIMARY KEY, name TEXT NOT NULL, menu_type TEXT NOT NULL, url TEXT, page_no INTEGER, description TEXT)")
    conn.execute("CREATE TABLE dessert_menus (menu_id TEXT NOT NULL REFERENCES menus (menu_id), dessert_id TEXT NOT NULL REFERENCES desserts (dessert_id), PRIMARY KEY (menu_id, dessert_id))")
    conn.execute("CREATE TABLE data_quality_flags (flag_id INTEGER PRIMARY KEY, record_type TEXT NOT NULL, record_id TEXT, flag_text TEXT NOT NULL)")
    conn.execute("CREATE TABLE excluded_sweet_items (item_id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT, why_not_a_dessert TEXT, spec_status TEXT, spec_sheet_title TEXT, page_no INTEGER, gallery_id TEXT, url TEXT, ingredients TEXT, method TEXT, notes TEXT, raw_json TEXT NOT NULL)")
    conn.execute("CREATE TABLE database_metadata (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE INDEX idx_ingredients_item ON ingredients (item_name)")
    conn.execute("CREATE INDEX idx_ingredients_dessert ON ingredients (dessert_id)")
    conn.execute("CREATE INDEX idx_allergens_label ON allergens (label)")
    conn.execute("CREATE INDEX idx_allergens_dessert ON allergens (dessert_id)")
    conn.execute("CREATE INDEX idx_matches_dessert ON allergen_matches (dessert_id)")
    conn.execute("CREATE INDEX idx_source_refs_dessert ON source_references (dessert_id)")
    conn.execute("CREATE INDEX idx_dessert_components_dessert ON dessert_components (dessert_id)")
    conn.execute("CREATE INDEX idx_dessert_menus_dessert ON dessert_menus (dessert_id)")
    conn.execute("CREATE INDEX idx_flags_record ON data_quality_flags (record_id)")


def build_rows(db):
    """Flat row tuples per table, in table column order, from the master JSON."""
    rows = {t: [] for t in TABLE_NAMES}
    for d in db["desserts"]:
        o, s, portion = d["official_information"], d["source"], d["portion_size"] or {}
        did = d["id"]
        raw = json.dumps(d, ensure_ascii=False, sort_keys=True)
        rows["desserts"].append((did, d["name"], d["record_type"], d["parent_dessert_id"], d["menu_section"], d["description"],
                                 d["allergen_status"], portion.get("text"), d["price"], d["serving_temperature"]))
        rows["dessert_service_details"].append((did, js(d["temperature_related_instructions"]), js(d["storage_requirements"]), portion.get("basis"),
                                                js(d["price_context"]), js(d["special_service_instructions"]), o["must_do"]))
        rows["dessert_presentation"].append((did, js(d["garnishes"]), js(o["crockery"]), js(o["mep"]), js(o["packaging"]), js(o["photo_observations"])))
        rows["dessert_training"].append((did, js(d["training_notes"])))
        rows["dessert_sheet_info"].append((did, o["sheet_title"], o["sheet_date"], o["menu_label"], s["url"], s["page_reference"],
                                           js(d["verification_status"]), js(d["missing_fields"]), js(d["conflicts_and_flags"]), raw))
        for e in (d["allergens"] or {}).get("menu_items", []):
            rows["allergen_matches"].append((None, did, e["menu_code"], e["menu"], e["menu_url"], e["section"], e["recipe_id"],
                                             e["menu_item_name"], e["match_confidence"], e["match_note"]))
            if e["match_confidence"] != "high":
                continue
            match_no = len(rows["allergen_matches"])
            for kind, labels in (("contains", e["contains"]), ("may_contain", e["may_contain"])):
                for label in labels:
                    rows["allergens"].append((None, did, match_no, kind, label))
            rows["source_references"].append((None, did, None, "allergen_checker", f"{e['menu']} / {e['menu_item_name']}", e["menu_url"],
                                              None, f"recipe id {e['recipe_id']}", e["match_note"], 0))
        diet = d["dietary_information"]
        if diet:
            rows["dietary_information"].append((None, did, js(diet["suitable_for"]), 1 if diet["varies_by_menu_item"] else 0,
                                                diet["energy_kcal_per_portion"], diet.get("source"), js(diet.get("sheet_markings")),
                                                js(diet.get("alcohol_related_ingredient_lines")), diet.get("status")))
        link = {}
        for c in d["components"] or []:
            link.setdefault(c["ingredient_line"], c)
        n = 0
        for ing in d["ingredients_structured"] or []:
            n += 1
            c = link.get(ing["line"]) or {}
            rows["ingredients"].append((None, did, None, n, ing["line"], ing["quantity"], ing["quantity_numeric"], ing["measure_unit"],
                                        ing["item"], None, c.get("component_id")))
        for var in d["variants"] or []:
            for ing in var["ingredients_structured"]:
                n += 1
                rows["ingredients"].append((None, did, None, n, ing["line"], ing["quantity"], ing["quantity_numeric"], ing["measure_unit"],
                                            ing["item"], var["name"], None))
        for n, c in enumerate(d["components"] or [], start=1):
            rows["dessert_components"].append((None, did, n, c["ingredient_line"], c.get("component_id"), c.get("related_dessert_id"),
                                               c.get("component_name"), c["status"]))
        for n, step in enumerate(d["preparation"] or [], start=1):
            rows["preparation_steps"].append((None, did, None, n, step["type"], step["text"], 0 if step["type"] == "component_reference" else 1))
        plating = d["plating_instructions"] or {}
        for m in plating.get("method") or []:
            rows["plating_instructions"].append((None, did, m["step"], m["text"], "method", 1 if m["unnumbered_on_sheet"] else 0))
        for n, cap in enumerate(plating.get("step_by_step_captions") or [], start=1):
            rows["plating_instructions"].append((None, did, n, cap, "step_by_step", 0))
        for q in d["quality_checklist"] or []:
            rows["quality_checklists"].append((None, did, q["n"], q["check"], q["basis"], 1 if q["basis"] == "spec" else 0))
        for n, img in enumerate(s["spec_images"]):
            rows["source_references"].append((None, did, None, "spec_image", img.get("title"), img.get("url"), img.get("local_file"),
                                              s["page_reference"], None, 1 if n == 0 else 0))
        for extra in s.get("also_listed_on") or []:
            for img in extra["spec_images"]:
                rows["source_references"].append((None, did, None, "spec_image", img.get("title"), img.get("url"), img.get("local_file"),
                                                  f"Page {extra['page']} of 26 - {extra.get('section')}", extra.get("note"), 0))
        for ref in s["pdf_sources"] or []:
            rows["source_references"].append((None, did, None, "pdf", ref.get("title"), ref.get("url"), ref.get("local_file"),
                                              ref.get("note"), None, 1 if ref.get("role") == "primary" else 0))
        rows["source_references"].append((None, did, None, "document", db["document_title"], s["document_url"], None, s["page_reference"], None, 0))
        for flag in d["conflicts_and_flags"] or []:
            rows["data_quality_flags"].append((None, "dessert", did, flag))
    for c in db["components"]:
        s, cid = c["source"], c["id"]
        raw = json.dumps(c, ensure_ascii=False, sort_keys=True)
        rows["components"].append((cid, c["name"], c["kind"], c["spec_title"], c["menu_label"], c["sheet_date"], c["description"],
                                   c["yield"], c["allergen_note"]))
        rows["component_recipes"].append((cid, js(c["ingredients"]), js(c["ingredient_table"]), js(c["ingredient_groups"]), js(c["notes"]),
                                          js(c["must_do"]), js(c["preparation_steps"]), js(c["cooking_instructions"]),
                                          js(c["storage_requirements"]), js(c["crockery"])))
        rows["component_sources"].append((cid, s["url"], s["page_reference"], js(c["verification_status"]), js(s["spec_images"]),
                                          js(s["pdf_sources"]), js(c["conflicts_and_flags"]), js(c["training_notes"]),
                                          js(c["used_by_desserts"]), raw))
        link = {}
        for sub_id, line in c.get("components") or []:
            link.setdefault(line, sub_id)
        lines = c["ingredients"] or [r["item"] for r in (c["ingredient_table"] or {}).get("rows", [])] + [
            x for g in c["ingredient_groups"] or [] for x in g["ingredients"]]
        for n, line in enumerate(lines, start=1):
            p = parse_ingredient(line)
            rows["ingredients"].append((None, None, cid, n, line, p["quantity"], p["quantity_numeric"], p["measure_unit"], p["item"], None,
                                        link.get(line)))
        for n, step in enumerate(c["preparation_steps"] or [], start=1):
            rows["preparation_steps"].append((None, None, cid, n, "component_recipe_step", step, 1))
        for n, cap in enumerate(c.get("step_by_step_captions") or [], start=len(c["preparation_steps"] or []) + 1):
            rows["preparation_steps"].append((None, None, cid, n, "photo_caption", cap, 1))
        for n, img in enumerate(s["spec_images"]):
            rows["source_references"].append((None, None, cid, "spec_image", img.get("title"), img.get("url"), img.get("local_file"),
                                              s["page_reference"], None, 1 if n == 0 else 0))
        for extra in s.get("also_listed_on") or []:
            for img in extra["spec_images"]:
                rows["source_references"].append((None, None, cid, "spec_image", img.get("title"), img.get("url"), img.get("local_file"),
                                                  f"Page {extra['page']} of 26 - {extra.get('section')}", extra.get("note"), 0))
        for ref in s["pdf_sources"] or []:
            rows["source_references"].append((None, None, cid, "pdf", ref.get("title"), ref.get("url"), ref.get("local_file"),
                                              ref.get("note"), None, 1 if ref.get("role") == "primary" else 0))
        for flag in c["conflicts_and_flags"] or []:
            rows["data_quality_flags"].append((None, "component", cid, flag))
    for m in db["menus"]:
        rows["menus"].append((m["menu_id"], m["name"], m["type"], m.get("url"), m.get("page"), m.get("description")))
        for did in m["dessert_records"]:
            rows["dessert_menus"].append((m["menu_id"], did))
    for hc in db["needs_head_chef_confirmation"]:
        for rid in hc["records"]:
            rows["data_quality_flags"].append((None, "head_chef_question", rid, f"{hc['topic']} ({hc['id']}): {hc['question']}"))
    for a in db["excluded_sweet_items"]:
        rows["excluded_sweet_items"].append((a["id"], a["name"], a["category"], a["why_not_a_dessert"], a["spec_status"], a["spec_sheet_title"],
                                             a["page"], a["gallery_id"], a["url"], js(a["ingredients"]), js(a["method"]), js(a["notes"]),
                                             json.dumps(a, ensure_ascii=False, sort_keys=True)))
    for key in ("restaurant", "document_title", "category", "source_url", "last_extracted", "schema_version", "total_desserts", "total_components"):
        rows["database_metadata"].append((key, str(db[key])))
    for key in ("conventions", "counts_by_record_type", "pages_reviewed", "linked_sources_reviewed", "allergen_menus", "needs_head_chef_confirmation",
                "missing_information", "unresolved_references", "items_identified_without_spec", "menu_level_pricing_found", "scope_decisions", "glossary",
                "extraction_method", "build_warnings"):
        rows["database_metadata"].append((key, js(db[key])))
    return rows


def fill(conn, rows):
    """Insert every row with parameter binding. Fixed statements; column order = table column order."""
    for table, width in TABLES:
        data = rows.get(table) or []
        if any(len(r) != width for r in data):
            raise SystemExit(f"row width mismatch for {table}: expected {width} values")
    conn.executemany("INSERT INTO desserts VALUES (?,?,?,?,?,?,?,?,?,?)", rows["desserts"])
    conn.executemany("INSERT INTO dessert_service_details VALUES (?,?,?,?,?,?,?)", rows["dessert_service_details"])
    conn.executemany("INSERT INTO dessert_training VALUES (?,?)", rows["dessert_training"])
    conn.executemany("INSERT INTO dessert_presentation VALUES (?,?,?,?,?,?)", rows["dessert_presentation"])
    conn.executemany("INSERT INTO dessert_sheet_info VALUES (?,?,?,?,?,?,?,?,?,?)", rows["dessert_sheet_info"])
    conn.executemany("INSERT INTO components VALUES (?,?,?,?,?,?,?,?,?)", rows["components"])
    conn.executemany("INSERT INTO component_recipes VALUES (?,?,?,?,?,?,?,?,?,?)", rows["component_recipes"])
    conn.executemany("INSERT INTO component_sources VALUES (?,?,?,?,?,?,?,?,?,?)", rows["component_sources"])
    conn.executemany("INSERT INTO allergen_matches VALUES (?,?,?,?,?,?,?,?,?,?)", rows["allergen_matches"])
    conn.executemany("INSERT INTO allergens VALUES (?,?,?,?,?)", rows["allergens"])
    conn.executemany("INSERT INTO dietary_information VALUES (?,?,?,?,?,?,?,?,?)", rows["dietary_information"])
    conn.executemany("INSERT INTO ingredients VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows["ingredients"])
    conn.executemany("INSERT INTO dessert_components VALUES (?,?,?,?,?,?,?,?)", rows["dessert_components"])
    conn.executemany("INSERT INTO preparation_steps VALUES (?,?,?,?,?,?,?)", rows["preparation_steps"])
    conn.executemany("INSERT INTO plating_instructions VALUES (?,?,?,?,?,?)", rows["plating_instructions"])
    conn.executemany("INSERT INTO quality_checklists VALUES (?,?,?,?,?,?)", rows["quality_checklists"])
    conn.executemany("INSERT INTO source_references VALUES (?,?,?,?,?,?,?,?,?,?)", rows["source_references"])
    conn.executemany("INSERT INTO menus VALUES (?,?,?,?,?,?)", rows["menus"])
    conn.executemany("INSERT INTO dessert_menus VALUES (?,?)", rows["dessert_menus"])
    conn.executemany("INSERT INTO data_quality_flags VALUES (?,?,?,?)", rows["data_quality_flags"])
    conn.executemany("INSERT INTO excluded_sweet_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows["excluded_sweet_items"])
    conn.executemany("INSERT INTO database_metadata VALUES (?,?)", rows["database_metadata"])
    conn.commit()


def insert_block(conn, table, data):
    """Insert the rows of one table with parameter binding and a fixed statement (one branch per table)."""
    if any(len(r) != dict(TABLES)[table] for r in data):
        raise SystemExit(f"row width mismatch for {table}")
    if table == "desserts":
        conn.executemany("INSERT INTO desserts VALUES (?,?,?,?,?,?,?,?,?,?)", data)
    elif table == "dessert_service_details":
        conn.executemany("INSERT INTO dessert_service_details VALUES (?,?,?,?,?,?,?)", data)
    elif table == "dessert_training":
        conn.executemany("INSERT INTO dessert_training VALUES (?,?)", data)
    elif table == "dessert_presentation":
        conn.executemany("INSERT INTO dessert_presentation VALUES (?,?,?,?,?,?)", data)
    elif table == "dessert_sheet_info":
        conn.executemany("INSERT INTO dessert_sheet_info VALUES (?,?,?,?,?,?,?,?,?,?)", data)
    elif table == "components":
        conn.executemany("INSERT INTO components VALUES (?,?,?,?,?,?,?,?,?)", data)
    elif table == "component_recipes":
        conn.executemany("INSERT INTO component_recipes VALUES (?,?,?,?,?,?,?,?,?,?)", data)
    elif table == "component_sources":
        conn.executemany("INSERT INTO component_sources VALUES (?,?,?,?,?,?,?,?,?,?)", data)
    elif table == "allergen_matches":
        conn.executemany("INSERT INTO allergen_matches VALUES (?,?,?,?,?,?,?,?,?,?)", data)
    elif table == "allergens":
        conn.executemany("INSERT INTO allergens VALUES (?,?,?,?,?)", data)
    elif table == "dietary_information":
        conn.executemany("INSERT INTO dietary_information VALUES (?,?,?,?,?,?,?,?,?)", data)
    elif table == "ingredients":
        conn.executemany("INSERT INTO ingredients VALUES (?,?,?,?,?,?,?,?,?,?,?)", data)
    elif table == "dessert_components":
        conn.executemany("INSERT INTO dessert_components VALUES (?,?,?,?,?,?,?,?)", data)
    elif table == "preparation_steps":
        conn.executemany("INSERT INTO preparation_steps VALUES (?,?,?,?,?,?,?)", data)
    elif table == "plating_instructions":
        conn.executemany("INSERT INTO plating_instructions VALUES (?,?,?,?,?,?)", data)
    elif table == "quality_checklists":
        conn.executemany("INSERT INTO quality_checklists VALUES (?,?,?,?,?,?)", data)
    elif table == "source_references":
        conn.executemany("INSERT INTO source_references VALUES (?,?,?,?,?,?,?,?,?,?)", data)
    elif table == "menus":
        conn.executemany("INSERT INTO menus VALUES (?,?,?,?,?,?)", data)
    elif table == "dessert_menus":
        conn.executemany("INSERT INTO dessert_menus VALUES (?,?)", data)
    elif table == "data_quality_flags":
        conn.executemany("INSERT INTO data_quality_flags VALUES (?,?,?,?)", data)
    elif table == "excluded_sweet_items":
        conn.executemany("INSERT INTO excluded_sweet_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", data)
    elif table == "database_metadata":
        conn.executemany("INSERT INTO database_metadata VALUES (?,?)", data)
    else:
        raise SystemExit(f"unknown table {table}")


def fill_blocks(conn, blocks):
    """Insert [(table, rows), ...] in the order given; foreign keys are checked on every row."""
    for table, data in blocks:
        insert_block(conn, table, data)
    conn.commit()


def data_statements(dump):
    """The INSERT lines of a dump, table by table in TABLES order (parents first), each ending with ';'.  Only these
    go into the data file: the schema file already creates the tables, and a child row must not come before its parent."""
    lines = {}
    for line in dump:
        m = DUMP_START_RE.match(line)
        if m:
            lines.setdefault(m.group(1), []).append(line if line.endswith(";") else line + ";")
    return [line for table in TABLE_NAMES for line in lines.get(table, [])]


def dump_blocks(text):
    """The INSERT statements of a data file as [(table, [row, ...]), ...] in file order."""
    found, order = parse_dump(text), []
    for m in DUMP_START_RE.finditer(text):
        if m.group(1) not in order:
            order.append(m.group(1))
    return [(table, found.get(table, [])) for table in order]


DUMP_START_RE = re.compile(r'INSERT INTO "([a-z_]+)" VALUES\(')


def parse_dump(text):
    """Parse SQLite dump text (INSERT INTO "t" VALUES(...);) back into row tuples — used to verify the written file."""
    rows = {}
    for m in DUMP_START_RE.finditer(text):
        table, i, values = m.group(1), m.end(), []
        while True:
            ch = text[i]
            if ch == "'":
                j, buf = i + 1, []
                while True:
                    k = text.index("'", j)
                    if text[k + 1:k + 2] == "'":
                        buf.append(text[j:k + 1])
                        j = k + 2
                    else:
                        buf.append(text[j:k])
                        i = k + 1
                        break
                values.append("".join(buf))
            elif ch in ", ":
                i += 1
            elif ch == ")":
                break
            else:
                j = i
                while text[j] not in ",)":
                    j += 1
                token = text[i:j].strip()
                values.append(None if token == "NULL" else (float(token) if ("." in token or "e" in token.lower()) else int(token)))
                i = j
        rows.setdefault(table, []).append(tuple(values))
    return rows


def format_ddl(sql):
    """Lay a stored CREATE TABLE / CREATE INDEX statement out one definition per line (presentation only)."""
    if not sql.startswith("CREATE TABLE"):
        return [sql + ";"]
    head, _, rest = sql.partition("(")
    body, _, tail = rest.rpartition(")")
    parts, depth, cur = [], 0, []
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return [head + "("] + ["    " + p + "," for p in parts[:-1]] + ["    " + parts[-1]] + [")" + tail.strip() + ";"]


def column_notes(sql):
    """Comment lines describing each column of a stored CREATE TABLE statement."""
    out, body = [], sql.partition("(")[2].rpartition(")")[0]
    depth, cur, parts = 0, [], []
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    for part in parts:
        name = part.strip().split(" ")[0]
        if name.upper() in ("PRIMARY", "UNIQUE", "CHECK", "FOREIGN", "CONSTRAINT"):
            out.append(f"--     {part.strip()}")
        else:
            note = COLUMN_NOTES.get(name)
            out.append(f"--     {part.strip()}" + (f"    -- {note}" if note else ""))
    return out


def project_file(path):
    resolved = path.resolve()
    if OUT_DIR not in resolved.parents:
        raise SystemExit(f"refusing to write outside {OUT_DIR}: {resolved}")
    return resolved


def main():
    db_path = DB_FILE.resolve()
    if OUT_DIR not in db_path.parents:
        raise SystemExit(f"refusing to read outside {OUT_DIR}")
    db = json.loads(db_path.read_bytes().decode("utf-8"))
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys=ON")
    create_schema(conn)
    rows = build_rows(db)
    fill(conn, rows)
    violations = conn.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise SystemExit(f"foreign key violations after fill: {violations[:5]}")
    stored = conn.execute("SELECT name, type, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type DESC, name").fetchall()
    out = [SCHEMA_HEADER.replace("{date}", db["last_extracted"]).rstrip()]
    for name, kind, sql in stored:
        out.append("")
        out.append(f"-- {kind.upper()} {name}" + (f"  --  {TABLE_NOTES[name]}" if name in TABLE_NOTES else ""))
        if kind == "table":
            out.extend(column_notes(sql))
        out.extend(format_ddl(sql))
    schema_sql = "\n".join(out) + "\n"
    # One plain transaction so the file loads atomically in SQLite and PostgreSQL alike; only the INSERT
    # statements are kept (the schema file creates the tables), parents before children.
    dump = data_statements(line for line in conn.iterdump() if not line.startswith("--"))
    data_sql = "\n".join(["BEGIN TRANSACTION;"] + dump + ["COMMIT;"]) + "\n"
    parsed = parse_dump(data_sql)
    for table, width in TABLES:
        got, want = parsed.get(table, []), rows.get(table, [])
        skip = 1 if table in AUTO_ID_FIRST else 0
        if len(got) != len(want) or [tuple(r[skip:]) for r in got] != [tuple(r[skip:]) for r in want]:
            raise SystemExit(f"dump self-check failed for {table}: {len(got)} parsed vs {len(want)} rows")
    replay = sqlite3.connect(":memory:")              # the file as a user loads it: schema, then the data in file order
    replay.execute("PRAGMA foreign_keys=ON")
    create_schema(replay)
    fill_blocks(replay, dump_blocks(data_sql))
    if replay.execute("PRAGMA foreign_key_check").fetchall() or replay.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise SystemExit("the data file does not replay cleanly with foreign keys enforced")
    project_file(SCHEMA_FILE).write_text(schema_sql, encoding="utf-8")
    project_file(DATA_FILE).write_text(data_sql, encoding="utf-8")
    print("wrote", SCHEMA_FILE.name, SCHEMA_FILE.stat().st_size, "bytes |", DATA_FILE.name, DATA_FILE.stat().st_size, "bytes")
    print("rows:", {t: len(rows.get(t, [])) for t, _ in TABLES})
    conn.close()


if __name__ == "__main__":
    sys.exit(main())
