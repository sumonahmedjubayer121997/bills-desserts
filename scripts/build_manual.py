#!/usr/bin/env python3
"""Generate the Kitchen Training Manual (Markdown) from the validated master JSON.

    python3 -I scripts/build_manual.py     ->  deliverables/bills_desserts_kitchen_training_manual.md

Every dessert section is rendered from the record in bills_desserts_database.json, so the manual cannot drift from
the database.  Each block is labelled by what it really is:
  * copied      - word for word from the spec sheet / linked PDF / Garnish Guide  ("Official - copied")
  * from spec   - the sheet's requirements in shortened wording, with the place they are printed in brackets
  * finding     - worked out from the whole document (resolved cross-references, missing recipe sheets); not printed
  * AI          - training notes, common mistakes, tips, kitchen-practice checks
  * photo       - visual description of the picture on the sheet
"""
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_database.json"
OUT_FILE = PROJECT_ROOT / "deliverables" / "bills_desserts_kitchen_training_manual.md"

MISSING = "Not specified in source"
OFFICIAL = "🟦 **Official — copied from the spec sheet**"
OFFICIAL_PDF = "🟦 **Official — copied from the linked PDF**"
OFFICIAL_GUIDE = "🟦 **Official — copied from the Garnish Guide (linked PDF)**"
OFFICIAL_BOTH = "🟦 **Official — copied from the Garnish Guide and the spec sheet**"
FROM_SPEC = "🟦 **From the spec sheet** — official requirements in shortened wording (the bracket says where each is printed)"
AI = "🟨 **Training note — AI-generated, NOT official instruction**"
PHOTO = "👁 **What the photo on the spec sheet shows** (visual description — not an ingredient list)"
PHOTO_S = "👁 **What the photos on the sheet show** (visual description — not an ingredient list)"
NO_SHEET = "no batch / how-to sheet in the document"
NO_CHECK = re.compile(r"(No QC possible|Only the garnish is documented)")    # check-list lines that state a gap, not a check
TYPE_LABEL = {
    "core_dessert": "Core dessert (DESSERTS SPECS page)",
    "additional_dessert": "Dessert from another menu of the document",
    "section_variant": "Older / alternative spec of another dessert record",
    "delivery_variant": "Delivery (Deliveroo) version of another dessert record",
    "legacy_pdf": "Known only from a PDF linked from the document (ingredient list only)",
    "name_only": "Name found, no spec sheet",
}
FIELD_LABEL = {
    "description": "an official menu description", "ingredients": "an ingredient list", "components": "batch / how-to sheets",
    "garnishes": "garnish information", "allergens": "allergens", "dietary_information": "dietary information",
    "preparation": "make-ahead preparation notes", "cooking_instructions": "cooking / heating instructions",
    "plating_instructions": "plating instructions", "presentation_standards": "presentation standards",
    "serving_temperature": "the serving temperature", "storage_requirements": "storage of the served dish",
    "portion_size": "the portion size", "price": "the price", "special_service_instructions": "special service instructions",
}


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def t(s):
    """Text for Markdown: a line break inside one printed step becomes a space."""
    return re.sub(r"\s*\n\s*", " ", str(s)).strip()


def cell(s):
    return t(s).replace("|", "\\|") if s is not None and str(s).strip() else MISSING


def bullets(items):
    return ["- " + t(x) for x in items or [] if x]


def numbered(items):
    return ["%d. %s" % (i, t(x)) for i, x in enumerate(items or [], start=1) if x]


def table(headers, rows):
    out = ["| " + " | ".join(cell(h) for h in headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
    return out


def kcal(v):
    return "{:,} kcal".format(v) if isinstance(v, int) else None


def listjoin(items, none="None listed"):
    return ", ".join(items) if items else none


def link(rid):
    return "[%s](#%s)" % (rid, rid.lower())


def used_link(x):
    """'DESSERT-016 (via COMP-017)' -> a link to the record, with the note kept as text."""
    rid, _, note = x.partition(" ")
    return "%s%s" % (link(rid), " " + note if note else "")


def gap_text(s):
    """A check-list line that states a gap, re-worded for the 'Final check' heading."""
    s = re.sub(r"^No QC possible from the source:\s*", "", t(s))
    return "- No check can be taken from the source — " + (s[0].lower() + s[1:] if s[:1].isupper() else s)


# --------------------------------------------------------------------------------------------- pieces
def blk(label, lines):
    """A labelled block: blank line, label, blank line, content (lists and tables only start after a blank line)."""
    return ["", label, ""] + list(lines)


def official_block(label, title, lines):
    """A block of official text under its label; nothing when there is no line to print."""
    lines = [x for x in lines if x]
    return blk("%s — %s" % (label, title), lines) if lines else []


def component_card(c, db, compact=False, intro=None):
    """One batch / how-to sheet as printed."""
    out = [intro, ""] if intro else []
    kind = "how-to sheet" if c["kind"] == "how_to" else "batch sheet"
    date = " · dated %s" % c["sheet_date"] if c.get("sheet_date") else ""
    out.append("**%s · %s** — %s \"%s\"%s" % (c["id"], c["name"], kind, t(c["spec_title"]), date))
    tab = c.get("ingredient_table")
    if tab:
        out += official_block(OFFICIAL, "ingredients as printed (quantity table)",
                              table(["Group"] + tab["columns"] + ["Ingredient"],
                                    [[r.get("group") or "", *r["quantities"], r["item"]] for r in tab["rows"]]))
    elif c.get("ingredient_groups"):
        lines = []
        for g in c["ingredient_groups"]:
            lines += (["- **%s**" % t(g["name"])] if g.get("name") else []) + ["  - " + t(x) for x in g["ingredients"]]
        out += official_block(OFFICIAL, "ingredients as printed", lines)
    elif c.get("ingredients"):
        out += official_block(OFFICIAL, "ingredients as printed", bullets(c["ingredients"]))
    else:
        out += ["", "⚠ Ingredients: %s (the sheet's INGREDIENTS box is empty or absent)" % MISSING]
    out += official_block(OFFICIAL, "MUST DO", bullets(c.get("must_do")))
    out += official_block(OFFICIAL, "notes", bullets(c.get("notes")))
    out += official_block(OFFICIAL, "yield", ["- " + t(c["yield"])] if c.get("yield") else [])
    out += official_block(OFFICIAL, "method / preparation, in order", numbered(c.get("preparation_steps")))
    out += official_block(OFFICIAL, "photo captions printed apart from the steps", numbered(c.get("step_by_step_captions")))
    out += official_block(OFFICIAL, "temperatures / cooking lines", bullets(c.get("cooking_instructions")))
    out += official_block(OFFICIAL, "storage", bullets(c.get("storage_requirements")))
    out += official_block(OFFICIAL, "crockery / equipment", bullets(c.get("crockery")))
    if not compact:
        if c.get("photo_observations"):
            out += ["", PHOTO_S + ":", ""] + bullets(c["photo_observations"])
        tn = c.get("training_notes") or {}
        if tn.get("summary") or tn.get("tips"):
            out += blk("%s — what the sheet is for" % AI, ([t(tn["summary"])] if tn.get("summary") else []) + bullets(tn.get("tips")))
    if c.get("conflicts_and_flags"):
        out += ["", "**Be aware**", ""] + ["- ⚠ " + t(f) for f in c["conflicts_and_flags"]]
    used = c.get("used_by_desserts") or []
    out += ["", "- Used by (worked out in this database): %s" % (
                ", ".join(used_link(x) for x in used) if used else "no dessert spec in the document refers to this sheet"),
            "- Source: %s" % t(c["source"]["page_reference"])]
    return out


def allergen_table(entries):
    """The official entry per menu item; identical labels (also when listed on several menus) share one row."""
    rows, index = [], {}
    for e in entries:
        key = (e.get("variant"), e["menu_item_name"], tuple(e["contains"]), tuple(e["may_contain"]), tuple(e["suitable_for"]), e["energy_kcal"])
        if key in index:
            r = rows[index[key]]
            r[0] = " / ".join(dict.fromkeys(r[0].split(" / ") + [e["menu"]]))
            continue
        index[key] = len(rows)
        rows.append([e["menu"], e["menu_item_name"], listjoin(e["contains"]), listjoin(e["may_contain"]), listjoin(e["suitable_for"]),
                     kcal(e["energy_kcal"]) or MISSING, e.get("variant") or "", bool(e.get("variant_basis"))])
    headers = ["Menu", "Menu item", "Contains", "May contain", "Suitable for", "Energy"]
    if any(r[6] for r in rows):
        return table(["Option"] + headers, [[r[6] + (" *" if r[7] else "")] + r[:6] for r in rows])
    return table(headers, [r[:6] for r in rows])


def allergen_block(d):
    a = d["allergens"]
    out = ["**Allergens and dietary information**", ""]
    if a is None:
        out.append("- ⚠ **Allergens: %s.** %s" % (MISSING, a_note(d)))
        return out
    high = [e for e in a["menu_items"] if e["match_confidence"] == "high"]
    others = [e for e in a["menu_items"] if e["match_confidence"] != "high"]
    src_url = (a.get("source") or {}).get("url", "")
    items = sorted({(e["menu"], e["menu_item_name"]) for e in high})
    if a["varies_by_menu_item"]:
        out += ["- The official labels **differ between the menu items** of this dish — use the row for the item you are sending:", ""]
        out += allergen_table(high)
        out.append("")
        out.append("- Source: Bill's official Allergen Checker — the menu items in the table, each matched with high confidence · %s" % src_url)
    elif high:
        out += ["- **Contains:** %s" % listjoin(a["contains"]),
                "- **May contain:** %s" % listjoin(a["may_contain"]),
                "- **Suitable for:** %s" % listjoin(a["suitable_for"])]
        info = d.get("dietary_information") or {}
        if info.get("energy_varies_by_menu_item"):
            out.append("- **Energy:** varies by menu item (see the table)")
        elif isinstance(info.get("energy_kcal_per_portion"), int):
            out.append("- **Energy:** %s per portion" % kcal(info["energy_kcal_per_portion"]))
        marks = info.get("sheet_markings") or {}
        if marks.get("ingredient_lines") or marks.get("title_abbreviations"):
            out.append("- Printed on the sheet: %s" % "; ".join(
                (["title carries " + ", ".join(marks["title_abbreviations"])] if marks.get("title_abbreviations") else []) +
                (["lines marked GF / VG / Vegan: " + "; ".join(marks["ingredient_lines"])] if marks.get("ingredient_lines") else [])))
        if info.get("alcohol_related_ingredient_lines"):
            out.append("- Ingredient lines that name an alcohol: %s" % "; ".join(info["alcohol_related_ingredient_lines"]))
        if len(items) > 1:
            out += ["", "- The official entry for each menu item:", ""] + allergen_table(high)
            out.append("")
            out.append("- Source: Bill's official Allergen Checker — the menu items in the table (matched with high confidence) · %s" % src_url)
        else:
            e = high[0]
            out.append("- Source: Bill's official Allergen Checker — %s › %s (matched with high confidence) · %s" % (e["menu"], e["menu_item_name"], src_url))
    else:
        out += ["- ⚠ **Allergens: %s.** %s" % (MISSING, a_note(d)), "",
                "- Nearest published entry (NOT this dish's allergens — the published item is a different version):", ""]
        out += table(["Menu", "Menu item", "Match", "That entry contains"],
                     [[e["menu"], e["menu_item_name"], e["match_confidence"], listjoin(e["contains"])] for e in a["menu_items"]])
    if others and high:
        out.append("- Also on the Allergen Checker but NOT confirmed for this dish (a different version): %s" % "; ".join(
            "%s › %s (%s match)" % (e["menu"], e["menu_item_name"], e["match_confidence"]) for e in others))
    if any(e.get("variant_basis") for e in high):
        out.append("- \\* Option name: a label written for this database — the sheet prints the options without names.")
    return out


def a_note(d):
    return t(d["allergen_note"]) + " Confirm with the head chef before telling a guest anything."


def hc_for(db, rid):
    return [h for h in db["needs_head_chef_confirmation"] if rid in (h.get("records") or [])]


def unresolved_for(db, rid):
    return [u for u in db["unresolved_references"] if rid in (u.get("used_on") or [])]


def dessert_section(d, db, comps, level="###"):
    o, ps, tn = d["official_information"], d.get("plating_instructions") or {}, d["training_notes"]
    src, rid, rtype = d["source"], d["id"], d["record_type"]
    off = {"legacy_pdf": OFFICIAL_PDF, "name_only": OFFICIAL_GUIDE}.get(rtype, OFFICIAL)
    where = "in the PDF" if rtype in ("legacy_pdf", "name_only") else "on the sheet"
    out = ["", '<a id="%s"></a>' % rid.lower(), "", "%s %s · %s" % (level, rid, d["name"]), ""]
    head = [TYPE_LABEL[rtype], d["menu_section"]]
    if d.get("parent_dessert_id"):
        head.append("a version of %s" % link(d["parent_dessert_id"]))
    meta = ["*%s*" % " · ".join(head)]
    images = src.get("spec_images") or []
    title = o.get("sheet_title")
    if title:
        meta.append('*%s: "%s"*' % ("Heading in the linked PDF" if where == "in the PDF" else "Spec sheet title", title))
    gallery = images[0].get("title") if images else None
    if gallery and not re.fullmatch(r"\d+", gallery) and norm(gallery) != norm(title):
        meta.append('*Title in the document\'s menu: "%s"*' % gallery)
    if d.get("description"):
        meta.append("*Official menu description:* %s" % t(d["description"]))
    out += [m + "  " for m in meta]              # two trailing spaces = line break, so the lines stay apart
    out.append("")

    # ---- what it is (AI)
    if tn.get("summary"):
        out += ["**What it is**", "", "%s: %s" % (AI, t(tn["summary"])), ""]

    # ---- ingredients (verbatim); the batch sheet a cross-reference leads to is a finding of this database
    if d.get("ingredients"):
        red = set(o.get("red_text_ingredient_indices") or [])
        links = {}
        for c in d.get("components") or []:
            links.setdefault(c["ingredient_line"], c)
        rows = []
        for i, line in enumerate(d["ingredients"]):
            c = links.get(line)
            if c and c.get("status") == "component_sheet_in_document" and c.get("component_id"):
                ref = "[%s %s](#%s)" % (c["component_id"], c["component_name"], c["component_id"].lower())
            elif c and c.get("related_dessert_id"):
                ref = "made to the spec of %s" % link(c["related_dessert_id"])
            else:
                ref = NO_SHEET
            rows.append([i + 1, t(line) + (" 🔴" if i in red else ""), ref])
        out += official_block(off, "ingredients, as printed %s" % where,
                              table(["#", "Ingredient line", "Batch / how-to sheet (worked out in this database)"], rows))
        if red:
            out += ["", "🔴 = the line is printed in red on the sheet (usually the \"(see batch)\" cross-reference)."]
        if d.get("variants"):
            out += official_block(
                off, "options of this dish: the words printed %s that introduce each option, then its ingredient lines" % where,
                table(["Printed on the sheet", "Option", "Ingredients"],
                      [[v.get("printed_as") or MISSING,
                        v["name"] + (" *(label written for this database — the sheet prints this option without a name)*" if v.get("name_basis") else ""),
                        " ; ".join(t(x) for x in v["ingredients"])] for v in d["variants"]]))
    elif rtype != "name_only":
        out += official_block(off, "ingredients", ["- " + MISSING])

    # ---- components: the batch / how-to sheet, as printed
    seen = set()
    for c in d.get("components") or []:
        cid = c.get("component_id")
        if cid and cid in comps and cid not in seen:
            seen.add(cid)
            out += [""] + component_card(comps[cid], db, compact=True,
                                          intro="**Component: %s** — for the ingredient line \"%s\"" % (c["component_name"], t(c["ingredient_line"])))
    if tn.get("component_preparation"):
        out += blk("%s — preparing the components" % AI, bullets(tn["component_preparation"]))
    if d.get("ingredients_without_component_sheet"):
        out += ["", "**Ingredients with no recipe sheet in the document** (a finding of this database — not printed on the sheet): %s" % "; ".join(
            t(x) for x in d["ingredients_without_component_sheet"])]

    # ---- assembly / plating (verbatim)
    pl = []
    if ps.get("method"):
        pl.append("- Method:")
        pl += ["  %d. %s" % (m["step"], t(m["text"])) if m.get("step") else "  - (unnumbered) %s" % t(m["text"]) for m in ps["method"]]
    if ps.get("step_by_step_captions"):
        pl.append("- Step-by-step captions:")
        pl += ["  %d. %s" % (i, t(x)) for i, x in enumerate(ps["step_by_step_captions"], start=1)]
    out += official_block(off, "assembly and plating, as printed %s" % where, pl)
    for name, lines in (("crockery", bullets(o.get("crockery"))), ("MEP (small equipment)", bullets(o.get("mep"))),
                        ("packaging", bullets(o.get("packaging"))), ("MUST DO", bullets(o.get("must_do"))),
                        ("instructions printed in red", bullets(o.get("red_instructions"))),
                        ("heating / cooking instructions", bullets(d.get("cooking_instructions"))),
                        ("special service instructions", bullets(d.get("special_service_instructions")))):
        out += official_block(off, name, lines)
    g = d.get("garnishes") or {}
    gg, sentences = g.get("official_garnish_guide"), g.get("garnish_sentences_from_spec")
    gl = []
    if gg:
        gl.append("- Garnish Guide entry \"%s\": %s%s" % (
            gg["entry"], listjoin(gg.get("garnishes")), " — note: %s" % t(gg["note"]) if gg.get("note") else ""))
    if sentences:
        gl.append("- Garnish wording on the spec sheet:")
        gl += ["  - " + t(x) for x in sentences]
    out += official_block(OFFICIAL_BOTH if gg and sentences else OFFICIAL_GUIDE if gg else off, "garnish", gl)
    if d.get("portion_size"):
        out += ["", "**Portion:** %s — *how it is known: %s*" % (t(d["portion_size"]["text"]), t(d["portion_size"]["basis"]))]

    # ---- what it should look like (visual observation)
    photos = o.get("photo_observations") or []
    if photos:
        out += ["", "**What it should look like**", "", PHOTO + ":", ""] + bullets(photos)

    # ---- allergens (official), price
    out += [""] + allergen_block(d)
    offers = [x for x in db["menu_level_pricing_found"] if rid in (x.get("applies_to") or [])]
    if offers:
        out += ["", "**Price:** no price per dessert is published (%s). Menu-level price information only: %s" % (
            MISSING, "; ".join("%s — published price %s · published wording: \"%s\"" % (
                x["offer"], " / ".join(x["prices_found"]), " / ".join(x["price_text_as_published"])) for x in offers))]

    # ---- common mistakes / final check
    if tn.get("common_mistakes") or tn.get("tips"):
        out += ["", "**Common mistakes and tips**", ""]
        if tn.get("common_mistakes"):
            out += blk("%s — common mistakes" % AI, bullets(tn["common_mistakes"]))
        if tn.get("tips"):
            out += blk("%s — tips" % AI, bullets(tn["tips"]))
    checks = [q["check"] for q in d["quality_checklist"] if q["basis"] == "spec" and not NO_CHECK.match(q["check"])]
    gaps = [q["check"] for q in d["quality_checklist"] if q["basis"] == "spec" and NO_CHECK.match(q["check"])]
    prac = [q["check"] for q in d["quality_checklist"] if q["basis"] != "spec"]
    out += ["", "**Final check before sending**", ""]
    if checks:
        out += blk(FROM_SPEC, ["- [ ] " + t(x) for x in checks])
    if prac:
        out += blk("%s — general kitchen practice" % AI, ["- [ ] " + t(x) for x in prac])
    if gaps:
        out += [""] + [gap_text(x) for x in gaps]

    # ---- be aware
    flags = list(d.get("conflicts_and_flags") or [])
    for u in unresolved_for(db, rid):
        flags.append("Cross-reference with no sheet in the document: \"%s\" — %s Action: %s" % (u["reference"], u["finding"], u["action"]))
    for h in hc_for(db, rid):
        flags.append("Head-chef question %s (%s): %s" % (h["id"], h["topic"], h["question"]))
    if flags:
        out += ["", "**Be aware**", ""] + ["- ⚠ " + t(f) for f in flags]
    if d.get("extra_sheets"):
        out += ["", "**Other sheets of this dish in the document:**", ""]
        out += ["- %s (%s)%s: %s" % (x.get("sheet_title"), x.get("kind"), " — %s" % link(x["component_id"]) if x.get("component_id") else "",
                                     t(x.get("note") or "")) for x in d["extra_sheets"]]

    # ---- not specified / source
    missing = [FIELD_LABEL.get(f, f) for f in d["missing_fields"]]
    out += ["", "**%s for this dessert:** %s" % (MISSING, "; ".join(missing) if missing else "nothing — every field is filled"), ""]
    pdf_url = (src.get("pdf_sources") or [{}])[0].get("url", "")
    urls = [i.get("url") for i in images if i.get("url")]
    # the page reference of a spec sheet already carries its page URL; the images and PDFs are listed line by line below
    out.append("**Source:** %s%s" % (src["page_reference"], "" if urls or src.get("pdf_sources") else " (%s)" % pdf_url))
    for n, u in enumerate(urls):
        out.append("- %s image: %s" % ("Spec sheet" if n == 0 else "Further sheet (step-by-step etc.)", u))
    for p in src.get("pdf_sources") or []:
        out.append("- Linked PDF: \"%s\" (PDF page %s) — %s · %s" % (
            p["title"], ", ".join(str(x) for x in p["pdf_pages"]), p.get("note") or "", p["url"]))
    for x in src.get("also_listed_on") or []:
        out.append("- The same sheet is also filed on page %s \"%s\" (%s)" % (
            x["page"], x.get("section"), "; ".join(i["url"] for i in x["spec_images"] if i.get("url"))))
    out.append("- Verified: %s" % t(d["verification_status"]["spec_text"]))
    return out


# ---------------------------------------------------------------------------------------------- parts
def side_figures():
    """Figures from the other checks, read from their result files so that the manual quotes no stale number."""
    out = {}
    try:
        rep = json.loads((PROJECT_ROOT / "deliverables" / "bills_desserts_validation_report.json").read_bytes().decode("utf-8"))
        if rep.get("overall_status") == "pass":
            out["checks"] = "%d of %d automated integrity checks pass" % (rep["summary"]["passed"], rep["summary"]["checks"])
    except (OSError, KeyError, ValueError):
        pass
    try:
        s = json.loads((PROJECT_ROOT / "work" / "recheck" / "summary.json").read_bytes().decode("utf-8"))
        out["proof"] = ("independent proofreaders who saw only the sheet images re-read all %d dessert, batch and how-to sheets: "
                        "%d of %d printed lines confirmed" % (s["images_read"], s["strings_found"], s["strings_checked"]))
    except (OSError, KeyError, ValueError):
        pass
    return out


def front(db):
    n = db["counts_by_record_type"]
    return [
        "# Bill's Restaurants — Dessert Kitchen Training Manual", "",
        "*For new kitchen staff · internal training use only · generated %s from the validated dessert database "
        "(%d dessert records, %d batch and how-to sheets)*" % (db["last_extracted"], db["total_desserts"], db["total_components"]), "",
        "Source: *%s* (%d pages, all reviewed) and Bill's official Allergen Checker (%d menus), which the document links to on its contents page." % (
            db["document_title"], len(db["pages_reviewed"]), len(db["allergen_menus"])), "",
        "This manual covers **%d dessert records**: the %d desserts of the DESSERTS SPECS page, %d desserts from other menus and pages of the document, "
        "%d older / alternative specs, %d delivery versions, %d desserts known only from a linked PDF and %d known by name only." % (
            db["total_desserts"], n["core_dessert"], n["additional_dessert"], n["section_variant"], n["delivery_variant"], n["legacy_pdf"], n["name_only"]), "",
        "## How to use this manual", "",
        "1. Read **Part 0** once before your first dessert shift.",
        "2. Then read the sections for the desserts on your station (**Part 1** is the main desserts menu, **Part 2** kids, delivery, set-menu and other desserts).",
        "3. Keep the **Quick Reference Sheets** next to the pass, and tick each dessert against its **final check** list.",
        "4. **Part 4** holds every batch and how-to sheet. When an ingredient line says \"(see batch)\" or \"(see how to)\", the table sends you to that sheet.",
        "5. Anything marked *Not specified in source* is a question for your head chef — never guess it.",
        "6. When you have read your sections, do the **New Starter Assessment** (20 questions) with your trainer; the answer key is kept by the trainer.", "",
        "### Five kinds of text — do not mix them up", "",
        "| Mark | Meaning |", "|---|---|",
        "| 🟦 **Official — copied** | Bill's own instruction, word for word from the spec sheet, the linked PDF, the Garnish Guide or the official Allergen Checker "
        "(spelling mistakes included). |",
        "| 🟦 **From the spec sheet** | The spec sheet's requirements in shortened wording so that they can be ticked. The bracket at the end of each line says "
        "where it is printed. |",
        "| 🟨 **Training note** | AI-generated explanation written for this manual to help you learn. It only re-states what the spec says or gives general kitchen "
        "advice. **It is not official Bill's instruction** — your head chef's word overrides it. |",
        "| 👁 **What the photo shows** | A description of the picture printed on the spec sheet. It shows what the finished dish looks like; it does not tell you "
        "ingredients or allergens. |",
        "| *Finding of this database* | Worked out by comparing all pages of the document — for example which batch sheet a \"(see batch)\" refers to, or which "
        "ingredients have no recipe sheet. It is not printed on any sheet; every such line says so. |",
        "| ⚠ | A conflict, a gap or something unclear in the source. Read it, and ask if it affects what you are sending. |",
        "| *Not specified in source* | The source does not state it. It has **not** been guessed. |", "",
        "## Part 0 — Before you start", "",
        "### 0.1 Where these instructions come from", "",
        "Everything official in this manual comes from one company document — *%s* — from the PDFs it links to, and from Bill's official Allergen Checker. "
        "Every page of the document was reviewed and every dessert sheet was read; nothing was added from outside." % db["document_title"], "",
        "The date next to a sheet (for example \"JUNE 26\") is the date in the sheet's title in the document's menu — the sheets themselves print no date. "
        "Where two specs of the same dessert exist, both are in this manual and the difference is flagged: **ask your head chef which one is current.**", "",
        "### 0.2 How to read a spec sheet", "",
        "Each dessert has one or two sheets: a **spec sheet** and often a **step-by-step sheet** with numbered photos.", ""]


def front_end(db):
    return [
        "", "### 0.3 The allergen rule", "",
        "- Allergen information in this manual is copied from Bill's official Allergen Checker. It is given only where the dish on the spec sheet matches the "
        "published menu item (a *high-confidence match*).",
        "- Where you see **⚠ Allergens: Not specified in source**, the Allergen Checker has no confirmed entry for that exact dish. **Do not copy allergens "
        "from a similar dessert and do not guess.** Ask the head chef, who keeps the allergen matrix for the site.",
        "- Kids and gluten-free desserts are served with an **allergy skewer** where the sheet says so — it is part of the spec.",
        "- A guest's allergy question is always answered from the site's allergen matrix by a manager, never from memory.", "",
        "### 0.4 What the source never says", "",
        "No spec sheet in the document states a **serving temperature**, a **per-dessert price**, or how to **store the plated dessert**. These are marked "
        "*Not specified in source* throughout — follow your site's rules and ask your head chef.", "",
        "Heating instructions that *are* printed (microwave times, oven temperatures, torching) are kept word for word under *heating / cooking instructions*.", "",
        "### 0.5 Sparklers", "",
        "%s: several desserts are sent with a lit sparkler. Follow your site's sparkler and fire-safety procedure, insert the sparkler only where the spec "
        "shows it, and light it only at the last moment before it leaves the pass." % AI, "",
        "### 0.6 Two specs for one dessert", "",
        "The document holds more than one sheet for some desserts (an older sheet, a Deliveroo version with packaging, a different tart). Each section says "
        "which menu or page its spec comes from, and **Be aware** lists where it differs from the other record. If two sections seem to contradict each "
        "other, stop and ask your head chef which one your site uses.", ""]


def contents(db):
    out = ["", "## Contents", ""]
    text = lambda s: s.replace("[", "(").replace("]", ")")
    groups = [("Part 1 — the desserts of the DESSERTS SPECS page", [d for d in db["desserts"] if d["record_type"] == "core_dessert"]),
              ("Part 2 — desserts from other menus and pages", [d for d in db["desserts"] if d["record_type"] in ("additional_dessert", "section_variant", "delivery_variant")]),
              ("Part 3 — known only from a PDF or by name", [d for d in db["desserts"] if d["record_type"] in ("legacy_pdf", "name_only")])]
    for title, recs in groups:
        out += ["**%s**" % title, ""]
        out += ["- [%s %s](#%s)" % (d["id"], text(d["name"]), d["id"].lower()) for d in recs]
        out.append("")
    out += ["**Part 4 — batch and how-to sheets (component library)**", "",
            "- " + " · ".join("[%s %s](#%s)" % (c["id"], text(c["name"]), c["id"].lower()) for c in db["components"]), "",
            "**Part 5 — sweet items that are not desserts** · **Part 6 — questions for the head chef, missing information, open cross-references** · "
            "**Appendix — pages reviewed and sources**", ""]
    return out


def appendix_part(db):
    out = ["", "## Part 5 — Sweet items that are not desserts", "",
           "These sweet products appear in the same document. They were reviewed and are **not** counted as desserts (breakfast and brunch items, drinks, "
           "sides). They are listed here so that nothing is silently left out.", ""]
    out += table(["Id", "Item", "Why it is not a dessert", "Spec status", "Page"],
                 [[a["id"], a["name"], a["why_not_a_dessert"], a["spec_status"].replace("_", " "), "page %s" % a["page"]] for a in db["excluded_sweet_items"]])
    out += ["", "*spec status:* **transcribed** = sheet read in full · **pdf text verified against sheet image** / **pdf text only** = ingredient text taken from a "
            "linked PDF · **spec sheet in source not transcribed** = the sheet exists but only its title and type were recorded (breakfast items).", "",
            "## Part 6 — Questions for the head chef, missing information, open cross-references", "",
            "Nothing missing was guessed. These are the points on which the source is silent, unclear or contradictory.", "",
            "### 6.1 Questions for the head chef (%d)" % len(db["needs_head_chef_confirmation"]), ""]
    out += table(["Id", "Topic", "Question", "Records"], [[h["id"], h["topic"], h["question"], ", ".join(h.get("records") or [])] for h in db["needs_head_chef_confirmation"]])
    out += ["", "### 6.2 Information the source does not give", ""]
    out += table(["Field", "Scope", "Detail"], [[m["field"], m["scope"], m["detail"]] for m in db["missing_information"]])
    out += ["", "### 6.3 Cross-references printed on sheets for which no sheet exists", ""]
    out += table(["Cross-reference as printed", "Used on", "What was found", "Action"],
                 [[u["reference"], ", ".join(u["used_on"]), u["finding"], u["action"]] for u in db["unresolved_references"]])
    out += ["", "### 6.4 Scope decisions", ""] + bullets(db["scope_decisions"]) + [""]
    return out


def source_appendix(db):
    out = ["", "## Appendix — Pages reviewed and sources", "", "### A.1 The %d pages of the document" % len(db["pages_reviewed"]), ""]
    out += table(["Page", "Section", "Dessert / component records filed here", "What the page holds"],
                 [["[Page %s](%s)" % (p["page"], p.get("url") or db["source_url"]), p["section"], ", ".join(p["records"]) or "none", p["dessert_content"]] for p in db["pages_reviewed"]])
    out += ["", "### A.2 Linked sources", ""]
    out += table(["Source", "Linked from", "Used for"],
                 [[s["title"] + (" — %s" % s["url"] if s.get("url") else ""), s["linked_from"], s["used_for"]] for s in db["linked_sources_reviewed"]])
    return out


def how_built(figures):
    checks = figures.get("checks", "The automated integrity checks")
    proof = figures.get("proof", "independent proofreaders re-read every dessert, batch and how-to sheet")
    return ["", "## How this manual was built and checked", "",
            "- The master file is `bills_desserts_database.json`. This manual, the SQL, CSV and Excel exports are all generated from it.",
            "- Official text was typed from the spec-sheet images and checked in both directions against the transcripts; allergens were re-read from the saved "
            "Allergen Checker pages with a separate parser.",
            "- %s%s." % (proof[0].upper(), proof[1:]),
            "- %s (`bills_desserts_validation_report.json`). See `bills_desserts_data_dictionary.md` for details." % checks, "",
            "Rebuild: `python3 -I scripts/build_database.py && python3 -I scripts/build_manual.py`", ""]


def main():
    db = json.loads(DB_FILE.read_bytes().decode("utf-8"))
    comps = {c["id"]: c for c in db["components"]}
    desserts = db["desserts"]
    figures = side_figures()
    out = front(db) + bullets("%s — %s" % (g["term"], g["meaning"]) for g in db["glossary"]) + front_end(db) + contents(db)

    core = [d for d in desserts if d["record_type"] == "core_dessert"]
    out += ["", "## Part 1 — The %d desserts of the DESSERTS SPECS page" % len(core), "",
            "These are the desserts of the main desserts menu. Each section gives the official spec, the batch sheets it is built from, the allergen "
            "information, common mistakes and a final check.", ""]
    for d in core:
        out += dessert_section(d, db, comps)

    rest = [d for d in desserts if d["record_type"] in ("additional_dessert", "section_variant", "delivery_variant")]
    out += ["", "## Part 2 — Desserts from other menus and pages", "",
            "Kids, gluten-free kids, delivery, set-menu and special-event desserts, grouped by the menu or page their spec comes from.", ""]
    order = []
    for d in rest:
        if d["menu_section"] not in order:
            order.append(d["menu_section"])
    for section in order:
        out += ["", "### %s" % section, ""]
        for d in [x for x in rest if x["menu_section"] == section]:
            out += dessert_section(d, db, comps, level="####")

    rest2 = [d for d in desserts if d["record_type"] in ("legacy_pdf", "name_only")]
    out += ["", "## Part 3 — Desserts known only from a PDF or by name", "",
            "These desserts have no spec sheet in the document. What is known is given; everything else is *Not specified in source*. "
            "Do not prepare them without an instruction from your head chef.", ""]
    known = {x["record_id"]: x for x in db["items_identified_without_spec"]}
    for d in rest2:
        out += dessert_section(d, db, comps, level="####")
        if d["id"] in known:
            k = known[d["id"]]
            out += ["", "**Where the name was found:** %s. **What is known:** %s" % (t(k["where_found"]), t(k["what_is_known"]))]

    unused = [c for c in db["components"] if not c.get("used_by_desserts")]
    out += ["", "## Part 4 — Batch and how-to sheets (component library)", "",
            "The batch (recipe) and how-to sheets the desserts are built from, as printed. Where a dessert ingredient line says \"(see batch)\" or "
            "\"(see how to)\", this is the sheet it means. The %d sheets that no dessert spec refers to are included too, so that none is left out." % len(unused), ""]
    for c in db["components"]:
        out += ["", '<a id="%s"></a>' % c["id"].lower(), ""] + component_card(c, db)

    out += appendix_part(db) + source_appendix(db) + how_built(figures)
    OUT_FILE.write_text("\n".join(out).replace("\n\n\n", "\n\n") + "\n", encoding="utf-8")
    n_lines = OUT_FILE.read_text(encoding="utf-8").count("\n")
    print("wrote %s - %d lines, %d bytes | sections: %d desserts, %d component sheets" % (
        OUT_FILE.name, n_lines, OUT_FILE.stat().st_size, len(desserts), len(db["components"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
