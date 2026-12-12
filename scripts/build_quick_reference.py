#!/usr/bin/env python3
"""Generate the Quick Reference Sheets (Markdown) from the validated master JSON.

    python3 -I scripts/build_quick_reference.py     ->  deliverables/bills_desserts_quick_reference_sheets.md

One sheet per topic for the pass.  Every cell comes from bills_desserts_database.json: crockery, heating lines,
garnish lists and batch data are printed as the spec prints them; allergens are the official Allergen Checker labels;
"Not specified in source" marks what the source does not say.  Nothing is added here.
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import build_manual as M  # noqa: E402

DB_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_database.json"
OUT_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_quick_reference_sheets.md"

NS = "⚠ Not specified in source"
DASH = "—"


def cell(s, empty=DASH):
    return M.t(s).replace("|", "\\|") if s is not None and str(s).strip() else empty


def table(headers, rows, empty=DASH):
    out = ["| " + " | ".join(cell(h) for h in headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(cell(c, empty) for c in r) + " |" for r in rows]
    return out


# ---------------------------------------------------------------------------------------- cell values
def serve_on(d):
    """Crockery / MEP / packaging, as printed."""
    o = d["official_information"] or {}
    parts = []
    if o.get("packaging"):
        parts.append("PACKAGING: " + "; ".join("'None' (as printed)" if p == "None" else p for p in o["packaging"]))
    if o.get("crockery"):
        parts.append("; ".join(o["crockery"]))
    if o.get("mep"):
        parts.append("MEP: " + "; ".join(o["mep"]))
    return " · ".join(parts) or None


def garnish(d):
    gg = (d.get("garnishes") or {}).get("official_garnish_guide")
    if not gg:
        return None
    return M.listjoin(gg.get("garnishes"), none="Garnish Guide lists no garnish")


def allergens(d):
    a = d["allergens"]
    if a and a["status"] == "official_allergen_checker":
        return "Differs by option — Sheet 5" if a["varies_by_menu_item"] else M.listjoin(a["contains"])
    return NS


def energy(d, where="Sheet 5"):
    info = d.get("dietary_information") or {}
    if info.get("energy_varies_by_menu_item"):
        return "Differs by option — see %s" % where
    return M.kcal(info.get("energy_kcal_per_portion")) or NS


def printed_equipment(d, word):
    """The sheet's own lines about `word`: the crockery / MEP entry and every printed instruction that names it."""
    o = d["official_information"] or {}
    lines = [x for x in (o.get("crockery") or []) + (o.get("mep") or []) if word in x.lower()]
    lines += [x for x in d.get("special_service_instructions") or [] if word in x.lower() and x not in lines]
    return list(dict.fromkeys(lines))


def glance_rows(desserts, with_menu=False):
    rows = []
    for d in desserts:
        row = [d["id"], d["name"]] + ([d["menu_section"]] if with_menu else [])
        row += [serve_on(d), "Yes — Sheet 4" if d.get("cooking_instructions") else None, garnish(d), allergens(d), energy(d)]
        rows.append(row)
    return rows


GLANCE = ["Id", "Dessert", "Serve on (as printed)", "Heated / torched", "Garnish (Garnish Guide)", "Contains", "Energy"]
GLANCE_MENU = ["Id", "Dessert", "Menu / page", "Serve on (as printed)", "Heated / torched", "Garnish (Garnish Guide)", "Contains", "Energy"]


# ------------------------------------------------------------------------------------------- sheets
def sheet_head(db):
    n = db["counts_by_record_type"]
    return [
        "# Bill's Restaurants — Dessert Quick Reference Sheets", "",
        "*For the pass · internal training use only · generated %s from the validated dessert database · source: %s*" % (
            db["last_extracted"], db["document_title"]), "",
        "%d dessert records: %d on the DESSERTS SPECS page, %d on other menus and pages, %d older / alternative specs, %d delivery versions, "
        "%d known only from a linked PDF, %d known by name only." % (
            db["total_desserts"], n["core_dessert"], n["additional_dessert"], n["section_variant"], n["delivery_variant"], n["legacy_pdf"], n["name_only"]), "",
        "**How to read the sheets**", "",
        "| Cell | Meaning |", "|---|---|",
        "| *Serve on (as printed)* | The CROCKERY and MEP boxes of the spec sheet, word for word (PACKAGING on delivery sheets). |",
        "| *Heated / torched* | The sheet prints a heating / torching line — the exact words are on Sheet 4. |",
        "| *Garnish (Garnish Guide)* | Bill's official Garnish Guide list for the dish. \"—\" = the dish is not in the guide. |",
        "| *Contains* | Official Allergen Checker label, copied only where the dish matches the published menu item. |",
        "| ⚠ *Not specified in source* | The source does not say. **Never guess — ask the head chef.** |",
        "| — | Not applicable to this dessert (no line printed, no packaging box, …). |", "",
        "**Five rules for the pass**", "",
        "1. **Allergens:** if the sheet says *Not specified in source*, the answer comes from the site's allergen matrix via a manager — never from a similar dessert.",
        "2. **Heating times are the only ones printed.** No microwave power or oven temperature is given unless Sheet 4 prints one.",
        "3. **Allergy skewer:** where the sheet lists one (Sheet 8), it is part of the spec.",
        "4. **Sparklers:** only where the sheet lists one (Sheet 8) — follow the site's sparkler procedure.",
        "5. **Two specs for one dessert:** where the manual lists an older or delivery version, ask which one your site uses.", "",
        "Full instructions, the batch sheets and the reasons behind every flag are in `bills_desserts_kitchen_training_manual.md`.", "",
        "**Sheets:** 1 Main desserts · 2 Kids and gluten-free desserts · 3 Other menus, delivery and set menus · 4 Heating and torching times · "
        "5 Allergen table · 6 Batch and how-to sheets · 7 \"(see batch)\" decoder · 8 Portion, sparklers and allergy skewers · 9 Questions for the head chef", "",
    ]


def sheet_1(db):
    core = [d for d in db["desserts"] if d["record_type"] == "core_dessert"]
    out = ["---", "", "## Sheet 1 — Main desserts at a glance (the %d desserts of the DESSERTS SPECS page)" % len(core), "",
           "🟦 Serve on / garnish: as printed on the spec sheet and in the Garnish Guide · 🟦 Contains / Energy: official Allergen Checker · "
           "⚠ Not specified in source = ask the head chef", ""]
    out += table(GLANCE, glance_rows(core))
    out += ["", "The dessert names are the record names used in this database; the title printed on each spec sheet is in the manual.", ""]
    return out


def sheet_2(db):
    kids = [d for d in db["desserts"] if d["record_type"] in ("additional_dessert", "section_variant", "delivery_variant")
            and ("kids" in d["menu_section"].lower() or "gf" in d["menu_section"].lower())]
    out = ["---", "", "## Sheet 2 — Kids and gluten-free desserts at a glance (%d)" % len(kids), "",
           "Kids portions. An **Allergy Skewer** printed in the crockery list is part of the spec.", ""]
    out += table(GLANCE_MENU, glance_rows(kids, with_menu=True))
    out += [""]
    return out


def sheet_3(db):
    other = [d for d in db["desserts"] if d["record_type"] in ("additional_dessert", "section_variant", "delivery_variant")
             and not ("kids" in d["menu_section"].lower() or "gf" in d["menu_section"].lower())]
    out = ["---", "", "## Sheet 3 — Other menus, set menus, delivery and special events at a glance (%d)" % len(other), "",
           "Set menus, specials, Deliveroo (packaging instead of crockery), private dining and the older sheets of the home-page gallery.", ""]
    out += table(GLANCE_MENU, glance_rows(other, with_menu=True))
    known = [d for d in db["desserts"] if d["record_type"] in ("legacy_pdf", "name_only")]
    out += ["", "### Sheet 3b — Desserts known only from a linked PDF or by name (%d) — no spec sheet, do not prepare without instruction" % len(known), "",
            "| Id | Dessert | Known from | What the source gives | Allergens |", "|---|---|---|---|---|"]
    for d in known:
        if d.get("ingredients"):
            what = "Ingredient list only: " + "; ".join(d["ingredients"])
        else:
            gg = (d.get("garnishes") or {}).get("official_garnish_guide") or {}
            what = "Garnish Guide list only: " + M.listjoin(gg.get("garnishes"))
        out.append("| %s | %s | %s | %s | %s |" % (d["id"], cell(d["name"]), cell(d["menu_section"]), cell(what), NS))
    out += [""]
    return out


def sheet_4(db):
    out = ["---", "", "## Sheet 4 — Heating, torching and cooking lines, as printed", "",
           "🟦 Word for word from the spec sheets. **No microwave power is stated anywhere**; an oven temperature is printed only where it appears here.", "",
           "### Desserts", ""]
    rows = [[d["id"], d["name"], " / ".join(M.t(x) for x in d["cooking_instructions"])] for d in db["desserts"] if d.get("cooking_instructions")]
    out += table(["Id", "Dessert", "Printed on the spec sheet"], rows)
    out += ["", "### Batch and how-to sheets", ""]
    rows = [[c["id"], c["spec_title"], " / ".join(M.t(x) for x in c["cooking_instructions"])] for c in db["components"] if c.get("cooking_instructions")]
    out += table(["Id", "Sheet", "Printed on the sheet"], rows)
    out += [""]
    return out


def sheet_5(db):
    official = [d for d in db["desserts"] if d["allergens"] and d["allergens"]["status"] == "official_allergen_checker"]
    fixed = [d for d in official if not d["allergens"]["varies_by_menu_item"]]
    varying = [d for d in official if d["allergens"]["varies_by_menu_item"]]
    unconfirmed = [d for d in db["desserts"] if d["allergens"] and d["allergens"]["status"] != "official_allergen_checker"]
    none = [d for d in db["desserts"] if d["allergens"] is None]
    out = ["---", "", "## Sheet 5 — Allergen table", "",
           "🟦 Bill's official Allergen Checker labels, copied only where the dish matches the published menu item. "
           "**Anything marked ⚠ Not specified in source must come from the site's allergen matrix — never from a similar dessert.**", "",
           "### 5a — Official labels (%d desserts)" % len(fixed), "",
           "| Id | Dessert | Contains | May contain | Suitable for | Energy |", "|---|---|---|---|---|---|"]
    for d in fixed:
        a = d["allergens"]
        out.append("| %s | %s | %s | %s | %s | %s |" % (
            d["id"], cell(d["name"]), cell(M.listjoin(a["contains"])), cell(M.listjoin(a["may_contain"])), cell(M.listjoin(a["suitable_for"])),
            cell(energy(d, "5c"), NS)))
    out += ["", "### 5b — Labels differ by option (%d desserts): use the row for the option you are sending" % len(varying), ""]
    for d in varying:
        out += ["**%s %s**" % (d["id"], d["name"]), ""] + M.allergen_table(d["allergens"]["menu_items"]) + [""]
    energy_only = [d for d in fixed if (d.get("dietary_information") or {}).get("energy_varies_by_menu_item")]
    if energy_only:
        out += ["### 5c — Same allergens, energy differs by option (%d desserts)" % len(energy_only), "",
                "| Id | Dessert | Menu item (official) | Energy |", "|---|---|---|---|"]
        for d in energy_only:
            for e in d["allergens"]["menu_items"]:
                out.append("| %s | %s | %s | %s |" % (d["id"], cell(d["name"]), cell(e["menu_item_name"]), cell(M.kcal(e["energy_kcal"]), NS)))
        out += [""]
    out += ["### 5d — ⚠ No confirmed entry (%d): the nearest published item is a different version — its allergens are NOT this dish's" % len(unconfirmed), "",
            "Match: *medium* = same dish, the published entry differs in detail · *low* = same or similar name only.", "",
            "| Id | Dessert | Nearest published item | Menu | Match | That item contains |", "|---|---|---|---|---|---|"]
    for d in unconfirmed:
        for e in d["allergens"]["menu_items"]:
            out.append("| %s | %s | %s | %s | %s | %s |" % (
                d["id"], cell(d["name"]), cell(e["menu_item_name"]), cell(e["menu"]), cell(e["match_confidence"]), cell(M.listjoin(e["contains"]))))
    out += ["", "### 5e — ⚠ No published entry (%d): allergens %s" % (len(none), NS), ""]
    out += ["- **%s %s** — %s" % (d["id"], d["name"], d["menu_section"]) for d in none]
    out += ["", "Counts: %d desserts with official labels, %d without a confirmed entry, %d with no published entry — %d in total." % (
        len(official), len(unconfirmed), len(none), len(db["desserts"])), ""]
    return out


def sheet_6(db):
    rows = []
    for c in db["components"]:
        used = c.get("used_by_desserts") or []
        rows.append([c["id"], c["spec_title"], c["kind"].replace("_", "-"), c.get("yield"), " / ".join(c.get("storage_requirements") or []),
                     len(used), ", ".join(used)])
    out = ["---", "", "## Sheet 6 — Batch and how-to sheets at a glance (%d)" % len(rows), "",
           "🟦 Yield and storage as printed on the sheet · \"—\" = the sheet prints nothing in that box (most batch cards have no yield or storage line).", "",
           "| Id | Sheet title | Type | Yield (as printed) | Storage (as printed) | Used by (no. of desserts) | Used by (record ids) |", "|---|---|---|---|---|---|---|"]
    out += ["| %s | %s | %s | %s | %s | %s | %s |" % (cell(r[0]), cell(r[1]), cell(r[2]), cell(r[3]), cell(r[4]), r[5] or "0", cell(r[6], "none")) for r in rows]
    out += ["", "Where a dessert ingredient line says \"(see batch)\" or \"(see how to)\", Sheet 7 gives the sheet it means.", ""]
    return out


def sheet_7(db):
    rows, seen = [], set()
    for d in db["desserts"]:
        for c in d.get("components") or []:
            key = (c["component_id"], c["ingredient_line"])
            if key in seen:
                continue
            seen.add(key)
            if c.get("status") == "component_sheet_in_document" and c.get("component_id"):
                sheet = "%s — %s" % (c["component_id"], c["component_name"])
            elif c.get("related_dessert_id"):
                sheet = "made to the spec of %s" % c["related_dessert_id"]
            else:
                sheet = "⚠ no sheet in the document for this line"
            users = [x["id"] for x in db["desserts"] if any(k.get("component_id") == c.get("component_id") and k["ingredient_line"] == c["ingredient_line"]
                                                            for k in x.get("components") or [])]
            rows.append([c.get("component_id") or "", c["ingredient_line"], sheet, ", ".join(users)])
    rows.sort(key=lambda r: (r[0] == "", r[0], r[1].lower()))
    out = ["---", "", "## Sheet 7 — \"(see batch)\" / \"(see how to)\" decoder", "",
           "Finding of this database: the batch or how-to sheet that each cross-referenced ingredient line leads to. The ingredient lines are as printed.", "",
           "| Sheet | Ingredient line (as printed) | Leads to | Used on |", "|---|---|---|---|"]
    out += ["| %s | %s | %s | %s |" % (cell(r[0]), cell(r[1]), cell(r[2]), cell(r[3])) for r in rows]
    out += ["", "### Cross-references for which the document has no sheet", "",
            "| Printed on the sheet | Used on | What was found | Action |", "|---|---|---|---|"]
    out += ["| %s | %s | %s | %s |" % (cell(u["reference"]), cell(", ".join(u["used_on"]), "appendix items"), cell(u["finding"]), cell(u["action"]))
            for u in db["unresolved_references"]]
    out += [""]
    return out


def sheet_8(db):
    out = ["---", "", "## Sheet 8 — Portion, sparklers and allergy skewers", "",
           "🟦 Items taken from the CROCKERY / MEP boxes and the portion statement, as printed.", ""]
    spark = [(d["id"], d["name"], printed_equipment(d, "sparkler")) for d in db["desserts"] if printed_equipment(d, "sparkler")]
    skew = [(d["id"], d["name"], printed_equipment(d, "skewer")) for d in db["desserts"] if printed_equipment(d, "skewer")]
    out += ["### Sent with a sparkler (%d desserts)" % len(spark), "", "| Id | Dessert | As printed on the sheet |", "|---|---|---|"]
    out += ["| %s | %s | %s |" % (i, cell(n), cell(" · ".join(x))) for i, n, x in spark]
    out += ["", "%s: follow the site's sparkler and fire-safety procedure; light only at the last moment before the dish leaves the pass." % M.AI, "",
            "### Allergy skewer printed on the sheet (%d desserts)" % len(skew), "", "| Id | Dessert | As printed on the sheet |", "|---|---|---|"]
    out += ["| %s | %s | %s |" % (i, cell(n), cell(" · ".join(x))) for i, n, x in skew]
    out += ["", "### Portion statements the source gives", "", "| Id | Dessert | Portion | How it is known |", "|---|---|---|---|"]
    out += ["| %s | %s | %s | %s |" % (d["id"], cell(d["name"]), cell(d["portion_size"]["text"]), cell(d["portion_size"]["basis"]))
            for d in db["desserts"] if d.get("portion_size")]
    out += ["", "No other portion size is stated in the source; scoop weights are printed only where the ingredient line itself gives one "
            "(for example \"vanilla ice cream (50g)\").", ""]
    return out


def sheet_9(db):
    hc = db["needs_head_chef_confirmation"]
    out = ["---", "", "## Sheet 9 — Questions for the head chef (%d topics)" % len(hc), "",
           "Nothing missing was guessed. These are the points on which the source is silent, unclear or contradictory.", "",
           "| Id | Topic | Question | Records |", "|---|---|---|---|"]
    out += ["| %s | %s | %s | %s |" % (h["id"], cell(h["topic"]), cell(h["question"]), cell(", ".join(h.get("records") or []))) for h in hc]
    out += ["", "### Never guess these", "", "| Field | Scope | What the source gives |", "|---|---|---|"]
    out += ["| %s | %s | %s |" % (cell(m["field"]), cell(m["scope"]), cell(m["detail"])) for m in db["missing_information"]]
    out += [""]
    return out


def main():
    db = json.loads(DB_FILE.read_bytes().decode("utf-8"))
    out = sheet_head(db) + sheet_1(db) + sheet_2(db) + sheet_3(db) + sheet_4(db) + sheet_5(db) + sheet_6(db) + sheet_7(db) + sheet_8(db) + sheet_9(db)
    out += ["---", "", "*Generated from `bills_desserts_database.json` by `scripts/build_quick_reference.py`. Rebuild: `python3 -I scripts/build_quick_reference.py`*", ""]
    OUT_FILE.write_text("\n".join(out).replace("\n\n\n", "\n\n") + "\n", encoding="utf-8")
    print("wrote %s - %d lines, %d bytes" % (OUT_FILE.name, OUT_FILE.read_text(encoding="utf-8").count("\n"), OUT_FILE.stat().st_size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
