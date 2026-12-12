#!/usr/bin/env python3
"""Build the master dessert database: deliverables/bills_desserts_database.json.

The JSON is the single source of truth; every other export (SQL, CSV, XLSX, documents) is generated
from it.  This script only joins and structures data that was already extracted:
  * scripts/data/*.py        curated records (verbatim spec text + labelled training notes)
  * work/assets_manifest.json URLs / local files of every spec image and PDF that was read
  * work/allergen/*.json     official Allergen Checker menus, parsed from the saved HTML

Nothing is fetched from the network. Output is written only inside <project>/deliverables.

Usage: python3 -I build_database.py
"""
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
WORK_DIR = PROJECT_ROOT / "work"
OUT_DIR = PROJECT_ROOT / "deliverables"
OUT_FILE = OUT_DIR / "bills_desserts_database.json"

sys.path.insert(0, str(SCRIPTS_DIR))

from data import core, crossrefs, delivery_legacy  # noqa: E402
from data.components import COMPONENTS, UNRESOLVED_REFERENCES  # noqa: E402
from data.delivery_legacy import LEGACY_PDF_SOURCES, SWEET_ITEMS_NOT_DESSERTS  # noqa: E402
from data.other import OTHER  # noqa: E402

PAGE_URL = "https://bills-restaurants.pagetiger.com/ifchau/xmas-26/page%d.htm"
FILE_KEY_SUBSTR = {
    "desserts_april": "dessertsapril", "setmenu_april": "setmenuapril", "dish_guides": "dishguidescompiledjuly26",
    "garnish_guides": "julygarnishguides", "xmas_batches": "batches-christmasspecials", "pdr_lunch": "pdrworkinglunch",
    "pdr_breakfast": "pdrworkingbreakfast",
}
MISSING = "Not specified in source"
AI_DISCLAIMER = ("AI-generated training advice — NOT official Bill's instruction. It only re-states or organises what the "
                 "spec sheet says; confirm every point with your head chef before teaching it.")

QTY_RE = re.compile(r"^(?P<q>\d+\s*[a-z]*\s*\+\s*\d+\s*[a-z]*|\d+(?:\.\d+)?(?:/\d+)?|[½⅓¼⅔])\s*(?P<u>scoops?|small pinch|pinch|bags?|tins?|packets?|tubs?|bottles?|portions?|slices?|bunch|head)?\s+(?P<rest>.+)$", re.I)
MEASURE_RE = re.compile(r"^(?P<n>\d+(?:\.\d+)?(?:/\d+)?)\s*(?P<m>g|ml|kg|l)?$", re.I)
FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1.0 / 3.0, "⅔": 2.0 / 3.0}
DATE_RE = re.compile(r"(\d{2}\.\d{2}\.\d{2}|(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]* \d{2})", re.I)
PREP_RE = re.compile(r"(ahead|pre-service|fresh for every|fresh for each|beforehand|prepare fresh)", re.I)
GARNISH_RE = re.compile(r"(garnish|sprinkl|dust)", re.I)
SPECIAL_RE = re.compile(r"(sparkler|allerg|lit just|to be lit|torch|securely|hitting each other|on the side|dip pot|allergen skewer)", re.I)
ALCOHOL_RE = re.compile(r"\b(whisky|whiskey|bourbon|kirsch|brandy|rum|wine|beer|liqueur|amaretto)\b", re.I)
DIET_MARK_RE = re.compile(r"\b(gf|vg|vegan|gluten free)\b", re.I)
EXTRACTION_FIELDS = ["description", "ingredients", "components", "garnishes", "allergens", "dietary_information", "preparation",
                     "cooking_instructions", "plating_instructions", "presentation_standards", "serving_temperature",
                     "storage_requirements", "portion_size", "price", "special_service_instructions"]

warnings = []


def warn(msg):
    warnings.append(msg)


def project_file(path, root):
    resolved = path.resolve()
    if root not in resolved.parents:
        raise SystemExit("refusing to write outside %s: %s" % (root, path))
    return resolved


def read_json(path, root):
    resolved = Path(path).resolve()
    if root not in resolved.parents:
        raise SystemExit("refusing to read outside %s: %s" % (root, path))
    return json.loads(resolved.read_text(encoding="utf-8"))


def sentences(text):
    out = []
    for line in (text or "").split("\n"):
        out.extend(s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip())
    return out


def parse_ingredient(line):
    """Split a verbatim ingredient line into quantity / unit / item (the line itself is always kept)."""
    m = QTY_RE.match(line)
    if not m:
        return {"line": line, "quantity": None, "measure_unit": None, "quantity_numeric": None, "unit": None, "item": line}
    q = m.group("q")
    if "+" in q:
        return {"line": line, "quantity": q, "measure_unit": None, "quantity_numeric": None, "unit": None, "item": m.group("rest")}
    mm = MEASURE_RE.match(q)
    unit = m.group("u").lower() if m.group("u") else None
    if mm:
        n_txt = mm.group("n")
        numeric = float(n_txt.split("/")[0]) / float(n_txt.split("/")[1]) if "/" in n_txt else float(n_txt)
        return {"line": line, "quantity": q, "measure_unit": (mm.group("m") or "").lower() or None, "quantity_numeric": numeric, "unit": unit,
                "item": m.group("rest")}
    return {"line": line, "quantity": q, "measure_unit": None, "quantity_numeric": FRACTIONS.get(q), "unit": unit, "item": m.group("rest")}


class Manifest:
    def __init__(self, items, inventory):
        self.gallery, self.pdf, self.links = {}, {}, {}
        for it in items:
            if it.get("kind") == "gallery":
                self.gallery[(str(it["gallery_id"]), int(it["page"]), int(it["item_index"]))] = it
            elif it.get("kind") == "pdf":
                self.pdf[Path(it["file"]).name.lower()] = it
        for pg in inventory["pages"]:
            for e in pg["entries"]:
                url = e.get("url") or ""
                if e.get("module_type") == 1 and url.lower().endswith(".pdf"):
                    self.links[url.rsplit("/", 1)[-1].lower()] = (url, pg["page_position"])
        self.pdf_files = sorted(p for p in (PROJECT_ROOT / "source" / "pdfs").rglob("*.pdf"))

    def image(self, page, gallery, index, strict=True):
        it = self.gallery.get((str(gallery), int(page), int(index)))
        if it is None:
            if strict:
                warn("spec image not in manifest: page %s gallery %s item %s" % (page, gallery, index))
            return {"title": None, "url": None, "local_file": None, "status": "image_not_downloaded"}
        return {"title": it.get("title"), "url": it.get("url"), "download_url": it.get("download_url"),
                "local_file": it.get("file"), "status": "downloaded"}

    def pdf_entry(self, file_key):
        """Resolve a linked PDF by key: manifest entry first, then the saved file + the link URL from the inventory."""
        needle = FILE_KEY_SUBSTR[file_key]
        for name, it in self.pdf.items():
            if needle in name:
                return {"url": it.get("url"), "file": it.get("file"), "page": it.get("page")}
        local = next((p for p in self.pdf_files if needle in p.name.lower()), None)
        link = next((v for k, v in self.links.items() if needle in k), None)
        if local is None or link is None:
            warn("pdf not found for key %s (file=%s, link=%s)" % (file_key, local, link))
            return {"url": None, "file": None, "page": None}
        return {"url": link[0], "file": local.relative_to(PROJECT_ROOT).as_posix(), "page": link[1]}


class AllergenIndex:
    def __init__(self, folder):
        self.menus, self.by_recipe = {}, {}
        for path in sorted(folder.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            code = path.stem
            self.menus[code] = data
            parent = None
            for course in data["courses"]:
                if course["level"] == 1:
                    parent = course["name"]
                section = course["name"] if course["level"] == 1 else "%s > %s" % (parent, course["name"])
                for item in course["items"]:
                    if item.get("recipe_id"):
                        self.by_recipe.setdefault(item["recipe_id"], []).append({
                            "menu_code": code, "menu_title": data["menu_title"], "section": section,
                            "section_price_text": course.get("sell_price_text"), "menu_description": data["menu_description"], "item": item})

    def menu_url(self, code):
        return "%s?mguid=%s" % (crossrefs.ALLERGEN_INDEX_URL, self.menus[code]["menu_identifier"])

    def entry(self, occ, variant, confidence, note, variant_basis=None):
        it = occ["item"]
        return {
            "menu_code": occ["menu_code"], "menu": occ["menu_title"], "menu_url": self.menu_url(occ["menu_code"]), "section": occ["section"],
            "section_price_text": occ["section_price_text"], "menu_description": occ["menu_description"], "recipe_id": it["recipe_id"],
            "menu_item_name": it["name"],
            "description": it["description"], "suitable_for": it["suitable_for"], "contains": it["contains"], "may_contain": it["may_contain"],
            "energy_kcal": _kcal(it), "variant": variant, "variant_basis": variant_basis,
            "match_confidence": confidence, "match_note": note,
        }


def _kcal(item):
    v = (item.get("nutrition_per_portion") or {}).get("Energy (kCal)")
    try:
        return int(str(v).replace(",", "")) if v not in (None, "") else None   # menus print thousands as "1,129"
    except (TypeError, ValueError):
        return None


def same_or_none(field, entries):
    if not entries:
        return None, False
    vals = [list(e[field]) for e in entries]
    if all(v == vals[0] for v in vals):
        return vals[0], False
    return None, True


def resolve_allergen(record, index):
    entries = []
    for code, rid, conf, note in record.get("allergen", []):
        occ = [o for o in index.by_recipe.get(rid, []) if o["menu_code"] == code]
        if not occ:
            raise SystemExit("%s: allergen recipe %s not found in menu %s" % (record["id"], rid, code))
        entries.extend(index.entry(o, None, conf, note) for o in occ)
    for var in record.get("variants", []):
        for code, rid, conf, note in var.get("allergen", []):
            occ = [o for o in index.by_recipe.get(rid, []) if o["menu_code"] == code]
            if not occ:
                raise SystemExit("%s: allergen recipe %s not found in menu %s" % (record["id"], rid, code))
            entries.extend(index.entry(o, var["name"], conf, note, var.get("name_basis")) for o in occ)
    high = [e for e in entries if e["match_confidence"] == "high"]
    recipes = sorted({e["recipe_id"] for e in entries})
    also = sorted({(o["menu_code"], o["menu_title"]) for r in recipes for o in index.by_recipe.get(r, [])})
    result = {"contains": None, "may_contain": None, "suitable_for": None, "varies_by_menu_item": False, "status": None, "match_confidence": None,
              "recipe_ids": recipes, "menu_items": entries, "also_listed_on_menus": [{"menu_code": c, "menu": t} for c, t in also],
              "source": {"name": "Bill's Allergen Checker (Ten Kites viewthe.menu)", "url": crossrefs.ALLERGEN_INDEX_URL,
                         "linked_from": "Document contents menu > 'Allergen Checker'"}}
    if high:
        result["contains"], v1 = same_or_none("contains", high)
        result["suitable_for"], v2 = same_or_none("suitable_for", high)
        may = sorted({m for e in high for m in e["may_contain"]})
        result["may_contain"] = may
        result["varies_by_menu_item"] = v1 or v2
        result["status"] = "official_allergen_checker"
        result["match_confidence"] = "high" if len(high) == len(entries) else "mixed"
        result["note"] = ("Allergens differ between the matched menu items — see menu_items." if result["varies_by_menu_item"]
                          else "Matched by dish name and description to the official Allergen Checker.")
    elif entries:
        best = "medium" if any(e["match_confidence"] == "medium" for e in entries) else "low"
        result["status"] = "no_confirmed_published_entry"
        result["match_confidence"] = best
        result["note"] = ("The nearest published entry describes a different version of this dish, so its allergens are NOT copied here. "
                          "Treat allergens as not specified; confirm with the head chef. See menu_items for the nearest entry.")
    else:
        result["status"] = "no_published_entry"
        result["match_confidence"] = None
        result["note"] = "No matching dessert found on any of the 13 Allergen Checker menus saved — allergens are not specified in source."
    return result


def price_context(allergen):
    seen, out = set(), []
    for e in allergen["menu_items"]:
        if e["match_confidence"] != "high":
            continue
        key = (e["menu_code"], e["section"])
        if key in seen:
            continue
        seen.add(key)
        out.append({"menu": e["menu"], "menu_url": e["menu_url"], "section": e["section"], "section_price_text": e["section_price_text"],
                    "per_dessert_price": None})
    return out


def source_for(record, manifest, index, is_core):
    rid = record["id"]
    page = record.get("page")
    images = []
    page_section = None
    if page is not None:
        page_section = next((p["section"] for p in crossrefs.PAGES_REVIEWED if p["page"] == page), None)
        for i in record.get("image_indices", [1]):
            images.append(manifest.image(page, record["gallery"], i))
    if images and images[0].get("url"):
        url, pref = images[0]["url"], "Page %s of 26 — '%s' (%s)" % (page, page_section, PAGE_URL % page)
    else:
        url, pref = None, None
    pdf_sources = [pdf_ref(ref, manifest) for ref in record.get("also_sources", []) if ref["kind"] == "pdf"]
    pdf_sources += [pdf_ref(ref, manifest) for ref in crossrefs.CORE_EXTRA_SOURCES.get(rid, []) if ref["kind"] == "pdf"]
    legacy = LEGACY_PDF_SOURCES.get(rid)
    if legacy is not None:
        entry = manifest.pdf_entry(legacy["file_key"])
        pdf_sources.insert(0, {"title": legacy["title"], "url": entry.get("url"), "local_file": entry.get("file"), "pdf_pages": legacy["pdf_pages"],
                               "linked_from_page": entry.get("page"), "note": legacy["note"], "role": "primary" if url is None else "additional"})
        if url is None:
            url = entry.get("url")
            pref = "Linked PDF '%s' (linked from page %s of the document), PDF page(s) %s" % (
                legacy["title"], entry.get("page"), ", ".join(str(p) for p in legacy["pdf_pages"]))
    if record.get("record_type") == "name_only" and url is None:
        gg = record.get("garnish_guide")
        entry = manifest.pdf_entry("garnish_guides")
        url = entry.get("url")
        pref = "Linked PDF 'July Garnish Guides' (linked from page 1), page 4 — garnish list only"
        pdf_sources.append({"title": "July Garnish Guides", "url": entry.get("url"), "local_file": entry.get("file"), "pdf_pages": [4],
                            "linked_from_page": entry.get("page"), "note": "Garnish list entry: %s — %s" % (gg[0], ", ".join(gg[1])), "role": "primary"})
    return {"document_title": crossrefs.DOCUMENT_TITLE, "url": url, "page_reference": pref, "page_section": page_section, "page_number": page,
            "spec_images": images, "pdf_sources": pdf_sources, "document_url": crossrefs.SOURCE_URL}


def pdf_ref(ref, manifest):
    entry = manifest.pdf_entry(ref["file_key"])
    return {"title": ref["title"], "url": entry.get("url"), "local_file": entry.get("file"), "pdf_pages": ref["pdf_pages"],
            "linked_from_page": entry.get("page"), "note": ref["note"], "role": "additional"}


def extra_listings(record, manifest):
    out = []
    for ref in record.get("also_sources", []):
        if ref["kind"] != "gallery":
            continue
        first = manifest.gallery.get((ref["gallery"], int(ref["page"]), int(ref["item_indices"][0])), {})
        out.append({"page": ref["page"], "page_url": PAGE_URL % ref["page"],
                    "section": next((p["section"] for p in crossrefs.PAGES_REVIEWED if p["page"] == ref["page"]), None),
                    "menu_label": first.get("label"), "gallery_id": ref["gallery"],
                    "spec_images": [manifest.image(ref["page"], ref["gallery"], i) for i in ref["item_indices"]], "note": ref["note"]})
    return out


def verification(record, allergen):
    rt = record.get("record_type", "core_dessert")
    if rt == "name_only":
        spec = "name_only — no spec sheet found anywhere in the document (name from the Garnish Guide only)"
    elif record.get("page") is None:
        spec = ("pdf_text_extracted — text layer read and checked against the rendered PDF page"
                if record["id"] in ("DESSERT-043", "DESSERT-044", "DESSERT-045", "DESSERT-046", "DESSERT-047", "DESSERT-048", "DESSERT-049")
                else "pdf_text_extracted — text layer read (not checked against the rendered page)")
    elif rt == "core_dessert":
        spec = "verbatim_transcribed — read directly from the hi-res spec image by the lead reviewer"
    else:
        spec = "verbatim_transcribed — read from the spec image, then reviewed and spot-checked against the image by the lead reviewer"
    if allergen["status"] == "official_allergen_checker":
        alg = "official — Allergen Checker entry matched (%s confidence)" % allergen["match_confidence"]
    elif allergen["status"] == "no_confirmed_published_entry":
        alg = "unconfirmed — nearest published entry describes a different version; allergens left unspecified"
    else:
        alg = "none — no published allergen entry found"
    return {"spec_text": spec, "allergens": alg, "checked_on": crossrefs.EXTRACTION_DATE,
            "visual_check": "photos on the spec sheet described as visual observation only" if record.get("photos") else None}


def build_dessert(record, manifest, index, comp_names, is_core):
    rid = record["id"]
    allergen = resolve_allergen(record, index)
    ingredients = list(record.get("ingredients", []))
    variants = [{"name": v["name"], "name_basis": v.get("name_basis"), "printed_as": v.get("printed_as"), "ingredients": list(v["ingredients"]),
                 "ingredients_structured": [parse_ingredient(x) for x in v["ingredients"]]} for v in record.get("variants", [])]
    components = []
    alcohol = [l for l in ingredients if ALCOHOL_RE.search(l)]
    for cid, line in record.get("components", []):
        if cid.startswith("UNRESOLVED:"):
            components.append({"ingredient_line": line, "component_id": None, "component_name": None,
                               "status": "no_component_sheet_found", "printed_reference": "(%s)" % cid.split(":", 1)[1]})
        elif cid.startswith("DESSERT-"):
            components.append({"ingredient_line": line, "component_id": None, "related_dessert_id": cid, "component_name": cid,
                               "status": "built_to_another_dessert_spec"})
        else:
            comp = comp_names.get(cid)
            if comp is None:
                raise SystemExit("%s: unknown component id %s" % (rid, cid))
            components.append({"ingredient_line": line, "component_id": cid, "component_name": comp["name"], "status": "component_sheet_in_document"})
            alcohol.extend("%s: %s" % (comp["name"], l) for l in (comp.get("ingredients") or []) if ALCOHOL_RE.search(l))
    method = [{"step": n, "text": t, "unnumbered_on_sheet": n is None} for n, t in record.get("method", [])]
    all_text = [t for _, t in record.get("method", [])] + list(record.get("steps", []))
    sents = [s for t in all_text for s in sentences(t)]
    garnish_sentences = [s for s in sents if GARNISH_RE.search(s)]
    gg = record.get("garnish_guide")
    garnishes = {
        "official_garnish_guide": {"entry": gg[0], "garnishes": gg[1], "note": gg[2]} if gg else None,
        "garnish_sentences_from_spec": garnish_sentences,
        "note": "The spec sheets do not label garnishes separately. The Garnish Guide list (where present) is official; "
                "the sentences are quoted verbatim from the spec method / step-by-step.",
    }
    if not gg and not garnish_sentences:
        garnishes = None
    prep_components = [{"type": "component_reference", "component_id": c["component_id"], "component_name": c["component_name"],
                        "text": "'%s' is cross-referenced to its own batch / how-to card — see components[%s]." % (c["ingredient_line"], c["component_id"])}
                       for c in components if c.get("component_id")]
    prep_sentences = [s for _, t in record.get("method", []) for s in sentences(t) if PREP_RE.search(s)]
    preparation = ([{"type": "make_ahead_or_prep_instruction (verbatim)", "text": s} for s in prep_sentences] + prep_components) or None
    cooking = list(dict.fromkeys(record.get("heat_lines", []))) or None
    plating = {"method": method, "step_by_step_captions": list(record.get("steps", [])) or None,
               "note": "Verbatim from the spec sheet. Method step numbers are those printed on the sheet."} if method else None
    crockery, mep, packaging = list(record.get("crockery", [])), list(record.get("mep", [])), record.get("packaging")
    presentation = {"crockery": crockery or None, "mep": mep or None, "packaging": packaging, "photo_observations": list(record.get("photos", [])) or None,
                    "must_do": record.get("must_do"), "photo_observation_note":
                    "Visual observation of the photograph on the spec sheet — not an ingredient list."}
    if not any([crockery, mep, packaging, record.get("photos"), record.get("must_do")]):
        presentation = None
    special_pool = sents + [x for x in crockery + mep + (packaging or [])] + list(record.get("red_lines", []))
    special = list(dict.fromkeys([s for s in special_pool if SPECIAL_RE.search(s)] + list(record.get("red_lines", [])))) or None
    high = [e for e in allergen["menu_items"] if e["match_confidence"] == "high"]
    description = next((e["description"] for e in high if e["description"]), None)
    kcal, kcal_varies = None, False
    if high:
        vals = [e["energy_kcal"] for e in high]
        if all(v == vals[0] for v in vals):
            kcal = vals[0]
        else:
            kcal_varies = True
    sheet_marks = [l for l in ingredients + [x for v in record.get("variants", []) for x in v["ingredients"]] if DIET_MARK_RE.search(l)]
    title_marks = [w for w in re.findall(r"\b(GF|VG)\b", " ".join([record.get("spec_title") or "", record.get("name") or ""]))]
    dietary = {"suitable_for": allergen["suitable_for"], "varies_by_menu_item": allergen["varies_by_menu_item"],
               "energy_kcal_per_portion": kcal, "energy_varies_by_menu_item": kcal_varies,
               "source": "Bill's Allergen Checker" if high else None,
               "sheet_markings": {"ingredient_lines": sheet_marks or None, "title_abbreviations": sorted(set(title_marks)) or None,
                                  "note": "Ingredient lines printed with GF / VG / Vegan on the spec sheet (verbatim)."},
               "alcohol_related_ingredient_lines": alcohol or None}
    if not high and not sheet_marks and not alcohol:
        dietary = None
    else:
        dietary["status"] = "official_allergen_checker" if high else MISSING
    dessert = {
        "id": rid,
        "name": record["name"],
        "record_type": record.get("record_type", "core_dessert"),
        "parent_dessert_id": record.get("parent_dessert_id"),
        "menu_section": record.get("menu_section") or ("Desserts menu — DESSERTS SPECS (page 5)" if is_core else None),
        "description": description,
        "description_source": ({"menu": high[0]["menu"], "menu_item_name": high[0]["menu_item_name"], "recipe_id": high[0]["recipe_id"]}
                               if description else None),
        "ingredients": ingredients or None,
        "ingredients_structured": [parse_ingredient(x) for x in ingredients] or None,
        "variants": variants or None,
        "components": components or None,
        "ingredients_without_component_sheet": list(record.get("unresolved", [])) or None,
        "garnishes": garnishes,
        "allergens": allergen if (allergen["menu_items"]) else None,
        "allergen_status": allergen["status"],
        "allergen_match_confidence": allergen["match_confidence"],
        "allergen_note": allergen["note"],
        "dietary_information": dietary,
        "preparation": preparation,
        "cooking_instructions": cooking,
        "plating_instructions": plating,
        "presentation_standards": presentation,
        "serving_temperature": None,
        "temperature_related_instructions": cooking,
        "storage_requirements": None,
        "portion_size": crossrefs.PORTION_NOTES.get(rid),
        "price": None,
        "price_context": price_context(allergen) or None,
        "special_service_instructions": special,
        "official_information": {
            "menu_label": (source_for_label(record, manifest)),
            "sheet_title": record.get("spec_title"),
            "sheet_date": record.get("spec_date"),
            # independent proofreading of every dessert sheet image found no date printed on a sheet: the dates come from
            # the sheet's title in the document's menu
            "sheet_date_source": ("Date printed in the sheet's title in the document's menu (the image title); the sheet image itself prints no date"
                                  if record.get("spec_date") else None),
            "ingredients": ingredients or None,
            "variants": variants or None,
            "crockery": crockery or None,
            "mep": mep or None,
            "packaging": packaging,
            "method": [{"step": n, "text": t} for n, t in record.get("method", [])] or None,
            "step_by_step_captions": record.get("steps") or None,
            "must_do": record.get("must_do"),
            "red_text_ingredient_indices": record.get("red_text", []) or None,
            "red_instructions": list(record.get("red_lines", [])) or None,
            "photo_observations": list(record.get("photos", [])) or None,
            "garnish_guide": ({"entry": gg[0], "garnishes": gg[1], "note": gg[2]} if gg else None),
            "customer_menu_entries": [
                {"menu": e["menu"], "section": e["section"], "menu_item_name": e["menu_item_name"], "recipe_id": e["recipe_id"],
                 "description": e["description"], "suitable_for": e["suitable_for"], "contains": e["contains"], "may_contain": e["may_contain"],
                 "energy_kcal": e["energy_kcal"], "match_confidence": e["match_confidence"]}
                for e in allergen["menu_items"]],
            "note": "Everything in 'official_information' is copied verbatim from the spec sheet or the official Allergen Checker.",
        },
        "training_notes": {
            "ai_generated": True,
            "disclaimer": AI_DISCLAIMER,
            "summary": record["training"]["summary"],
            "component_preparation": list(record["training"].get("component_prep", [])) or None,
            "common_mistakes": list(record["training"].get("mistakes", [])) or None,
            "tips": list(record["training"].get("tips", [])) or None,
        },
        "quality_checklist": [
            {"n": i + 1, "check": text, "basis": "spec" if basis == "spec" else "general_kitchen_practice",
             "basis_label": "From the spec sheet" if basis == "spec" else "Suggested good practice (not in the spec)"}
            for i, (basis, text) in enumerate(record.get("qc", []))] or None,
        "conflicts_and_flags": list(record.get("flags", [])) or None,
        "extra_sheets": record.get("extra_sheets") or None,
        "source": source_for(record, manifest, index, is_core),
        "verification_status": verification(record, allergen),
    }
    dessert["source"]["also_listed_on"] = extra_listings(record, manifest)
    for ref in crossrefs.CORE_EXTRA_SOURCES.get(rid, []):
        if ref["kind"] == "gallery":
            dessert["source"]["also_listed_on"].append(extra_listings({"also_sources": [ref]}, manifest)[0])
    missing = [f for f in EXTRACTION_FIELDS if dessert.get(f) is None]
    dessert["missing_fields"] = missing
    dessert["missing_field_count"] = len(missing)
    return dessert


def source_for_label(record, manifest):
    page = record.get("page")
    if page is None:
        return None
    it = manifest.gallery.get((str(record.get("gallery")), int(page), int(record.get("image_indices", [1])[0])), {})
    return it.get("label")


def build_component(comp, manifest, index, used_by, used_by_sweet):
    page = comp.get("page")
    images = [manifest.image(page, comp["gallery"], i) for i in comp.get("image_indices", [1])] if page is not None else []
    pdf_sources = [pdf_ref(ref, manifest) for ref in comp.get("also_sources", []) if ref["kind"] == "pdf"]
    extra = [extra_listings({"also_sources": [ref]}, manifest)[0] for ref in comp.get("also_sources", []) if ref["kind"] == "gallery"]
    if images and images[0].get("url"):
        url, pref = images[0]["url"], "Page %s of 26 — '%s' (%s)" % (
            page, next((p["section"] for p in crossrefs.PAGES_REVIEWED if p["page"] == page), None), PAGE_URL % page)
    elif pdf_sources:
        url, pref = pdf_sources[0]["url"], "Linked PDF '%s', PDF page(s) %s" % (pdf_sources[0]["title"], ", ".join(str(x) for x in pdf_sources[0]["pdf_pages"]))
    else:
        url, pref = None, None
    steps, captions = list(comp.get("steps", [])), list(comp.get("captions", []))
    title = images[0].get("title") if images else None
    return {
        "id": comp["id"], "name": comp["name"], "kind": comp["kind"], "spec_title": comp.get("spec_title"), "menu_label": comp.get("menu_label"),
        "sheet_date": next(iter(DATE_RE.findall(title or "")), "").upper() or comp.get("spec_date"),
        "sheet_date_source": ("Date in the sheet's title in the document's menu (the image title)" if DATE_RE.search(title or "")
                              else "From the sheet image, recorded by the transcriber; no date in the document's menu title" if comp.get("spec_date") else None),
        "description": comp.get("training_summary"),
        "description_is_ai_summary": True,
        "ingredients": comp.get("ingredients"), "ingredient_table": comp.get("ingredient_table"), "ingredient_groups": comp.get("groups"),
        "ingredients_basis": ("1x column derived from the printed quantity table — ingredient_table holds the verbatim rows"
                              if comp.get("ingredient_table") else "verbatim list as printed"),
        "notes": list(comp.get("notes", [])) or None, "must_do": list(comp.get("must_do", [])) or None, "yield": comp.get("yield_text"),
        "preparation_steps": steps or captions or None,
        # photo captions printed on a sheet that also has numbered steps (a sheet with captions only keeps them as preparation_steps)
        "step_by_step_captions": captions if steps and captions and captions != steps else None,
        "crockery": list(comp.get("crockery", [])) or None,
        "cooking_instructions": list(dict.fromkeys(comp.get("temperature_lines", []))) or None,
        "storage_requirements": list(dict.fromkeys(comp.get("storage_lines", []))) or None,
        "serving_temperature": None,
        "photo_observations": list(comp.get("photos", [])) or None,
        "allergens": None, "allergen_note": comp.get("allergen_note"),
        "used_by_desserts": used_by, "used_by_sweet_items_not_desserts": used_by_sweet or None,
        "components": [{"component_id": cid, "ingredient_line": line} for cid, line in comp.get("components", [])] or None,
        "conflicts_and_flags": list(comp.get("flags", [])) or None,
        "training_notes": {"ai_generated": True, "disclaimer": AI_DISCLAIMER, "summary": comp.get("training_summary"),
                           "tips": list(comp.get("training_tips", [])) or None},
        "source": {"document_title": crossrefs.DOCUMENT_TITLE, "url": url, "page_reference": pref, "page_number": page, "spec_images": images,
                   "pdf_sources": pdf_sources, "also_listed_on": extra or None, "document_url": crossrefs.SOURCE_URL},
        "verification_status": {"spec_text": ("pdf_text_extracted — text layer read" if not images else
                                              "verbatim_transcribed — read from the spec image, reviewed and spot-checked by the lead reviewer"),
                                "checked_on": crossrefs.EXTRACTION_DATE},
        "missing_fields": (["ingredients"] if not (comp.get("ingredients") or comp.get("ingredient_table") or comp.get("groups")) else [])
                          + (["preparation_steps"] if not (steps or captions) else []) + (["storage_requirements"] if not comp.get("storage_lines") else []) + ["allergens"],
    }


def build_appendix_item(item, manifest, index):
    page, gal = item.get("page"), item.get("gallery")
    images = [manifest.image(page, gal, i, strict=False) for i in item.get("image_indices", [1])] if page is not None else []
    rec = {"allergen": item.get("allergen", []), "variants": []}
    allergen = resolve_allergen(rec, index)
    url = images[0]["url"] if images and images[0].get("url") else None
    return {
        "id": item["id"], "name": item["name"], "category": item["category"], "why_not_a_dessert": item["reason"],
        "spec_status": item["spec_status"], "spec_sheet_title": item.get("spec_sheet_title"), "spec_date": item.get("spec_date"),
        "page": page, "gallery_id": str(gal) if gal else None, "spec_images": images or None,
        "also_listed_on": [{"page": p, "gallery_id": str(g), "note": note, "spec_images": [manifest.image(p, g, i, strict=False) for i in idx]}
                           for p, g, idx, note in item.get("also_images", [])] or None,
        "url": url, "page_reference": ("Page %s of 26" % page) if page else None,
        "ingredients": item.get("ingredients"), "crockery": item.get("crockery"), "mep": item.get("mep"),
        "method": item.get("method"), "heat_lines": item.get("heat_lines") or None, "steps": item.get("steps") or None,
        "components": [{"component_id": c, "ingredient_line": l} for c, l in item.get("components", [])] or None,
        "allergens": allergen if allergen["menu_items"] else None,
        "notes": item.get("notes") or None,
    }


def main():
    manifest = Manifest(read_json(WORK_DIR / "assets_manifest.json", PROJECT_ROOT), read_json(WORK_DIR / "inventory.json", PROJECT_ROOT))
    index = AllergenIndex(WORK_DIR / "allergen")
    comp_names = {c["id"]: c for c in COMPONENTS}
    if len(comp_names) != len(COMPONENTS):
        raise SystemExit("duplicate component ids")
    raw = list(core.CORE) + list(OTHER) + list(delivery_legacy.DELIVERY_LEGACY)
    ids = [r["id"] for r in raw]
    if len(set(ids)) != len(ids):
        raise SystemExit("duplicate dessert ids")
    if ids != sorted(ids):
        warn("dessert ids are not in sorted order")
    desserts = [build_dessert(r, manifest, index, comp_names, r in core.CORE) for r in raw]
    by_id = {d["id"]: d for d in desserts}
    for d in desserts:
        if d["parent_dessert_id"] and d["parent_dessert_id"] not in by_id:
            raise SystemExit("%s: unknown parent %s" % (d["id"], d["parent_dessert_id"]))
        for c in d["components"] or []:
            if c.get("related_dessert_id") and c["related_dessert_id"] not in by_id:
                raise SystemExit("%s: unknown related dessert %s" % (d["id"], c["related_dessert_id"]))
    # Which desserts use each component — directly, or through another component (e.g. Coffee Cream -> Tiramisu Pot build).
    comp_refs = {c["id"]: [cid for cid, _ in c.get("components", [])] for c in COMPONENTS}

    def closure(cid, seen=None):
        seen = set() if seen is None else seen
        for sub in comp_refs.get(cid, []):
            if sub not in seen:
                seen.add(sub)
                closure(sub, seen)
        return seen

    used_by, used_by_sweet = {}, {}
    for d in desserts:
        for c in d["components"] or []:
            if c.get("component_id"):
                used_by.setdefault(c["component_id"], []).append(d["id"])
                for sub in closure(c["component_id"]):
                    used_by.setdefault(sub, []).append(d["id"] + " (via %s)" % c["component_id"])
    appendix = [build_appendix_item(s, manifest, index) for s in SWEET_ITEMS_NOT_DESSERTS]
    for a in appendix:
        for c in a["components"] or []:
            used_by_sweet.setdefault(c["component_id"], []).append(a["id"])
            for sub in closure(c["component_id"]):
                used_by_sweet.setdefault(sub, []).append(a["id"])
    components = [build_component(c, manifest, index, used_by.get(c["id"], []), used_by_sweet.get(c["id"], []))
                  for c in sorted(COMPONENTS, key=lambda c: c["id"])]
    for c in components:
        if not c["used_by_desserts"]:
            warn("component %s (%s) is not referenced by any dessert spec" % (c["id"], c["name"]))
    for c in COMPONENTS:
        for cid, _ in c.get("components", []):
            if cid not in comp_names:
                raise SystemExit("%s: unknown component reference %s" % (c["id"], cid))
    a_ids = [a["id"] for a in appendix]
    if len(set(a_ids)) != len(a_ids):
        raise SystemExit("duplicate appendix ids")
    flat_flags = [{"record_id": d["id"], "flag": f} for d in desserts for f in (d["conflicts_and_flags"] or [])]
    flat_flags += [{"record_id": c["id"], "flag": f} for c in components for f in (c["conflicts_and_flags"] or [])]
    no_allergen = [d["id"] for d in desserts if d["allergen_status"] == "no_published_entry"]
    unconfirmed = [d["id"] for d in desserts if d["allergen_status"] == "no_confirmed_published_entry"]
    missing_info = []
    for m in crossrefs.MISSING_INFORMATION:
        m = dict(m)
        if m["field"] == "Allergens" and m["scope"].startswith("15"):
            m["scope"] = "%d dessert records" % len(no_allergen)
            m["records"] = no_allergen
        if m["field"] == "Allergens" and m["scope"].startswith("4"):
            m["scope"] = "%d dessert records" % len(unconfirmed)
            m["records"] = unconfirmed
        missing_info.append(m)
    for hc in crossrefs.HEAD_CHEF_CONFIRMATION:
        if hc["id"] == "HC-01":
            hc["records"] = no_allergen
    # Page coverage: every record is listed under each page where its sheet (or a duplicate of it) is filed.
    for p in crossrefs.PAGES_REVIEWED:
        listed = set(p["records"])
        for rec in desserts + components:
            pages = {rec["source"].get("page_number")} | {x["page"] for x in rec["source"].get("also_listed_on") or []}
            if p["page"] in pages:
                listed.add(rec["id"])
        p["records"] = sorted(listed)
    menus = []
    for code, data in index.menus.items():
        recs = [d["id"] for d in desserts if any(e["menu_code"] == code for e in (d["allergens"] or {}).get("menu_items", []))]
        menus.append({"menu_id": code, "name": data["menu_title"], "type": "customer_menu_allergen_checker", "url": index.menu_url(code),
                      "description": data["menu_description"], "dessert_records": recs})
    for p in crossrefs.PAGES_REVIEWED:
        recs = [x for x in p["records"] if x.startswith("DESSERT-")]
        if recs:
            menus.append({"menu_id": "SPEC-P%02d" % p["page"], "name": p["section"], "type": "spec_page", "page": p["page"], "url": p["url"],
                          "dessert_records": recs})
    fresh_fruit = index.by_recipe.get("52425", [])
    no_spec = [{"name": d["name"], "record_id": d["id"], "where_found": d["source"]["page_reference"], "what_is_known":
                "Garnish Guide list only: %s" % ", ".join(d["official_information"]["garnish_guide"]["garnishes"])}
               for d in desserts if d["record_type"] == "name_only"]
    no_spec.append({"name": "FRESH FRUIT", "record_id": None, "where_found": "Kids Menu / Gluten-Free Kids Menu > Desserts (Allergen Checker)",
                    "what_is_known": "Customer-menu entry only: %s" % "; ".join(
                        "%s — suitable for: %s; contains: %s" % (o["item"]["name"] or "", ", ".join(o["item"]["suitable_for"]) or "none listed",
                                                                ", ".join(o["item"]["contains"]) or "none listed") for o in fresh_fruit[:1])
                    + ". No spec sheet found in the document."})
    counts = {}
    for d in desserts:
        counts[d["record_type"]] = counts.get(d["record_type"], 0) + 1
    db = {
        "restaurant": "Bill's Restaurants",
        "document_title": crossrefs.DOCUMENT_TITLE,
        "category": "Desserts — Kitchen Staff Training Database",
        "source_url": crossrefs.SOURCE_URL,
        "last_extracted": crossrefs.EXTRACTION_DATE,
        "schema_version": "1.0",
        "total_desserts": len(desserts),
        "total_components": len(components),
        "counts_by_record_type": counts,
        "conventions": {
            "missing_value": "null in JSON = 'Not specified in source' (never guessed)",
            "verbatim": "Official text is copied as printed (spelling and punctuation kept); a line break or double space inside one printed "
                        "sentence is collapsed to a single space. Text taken only from a PDF is the PDF text layer.",
            "official_vs_ai": "official_information / ingredients / method / allergens are verbatim source data; training_notes, quality_checklist "
                              "items and component descriptions are AI-generated and labelled as such",
            "record_types": {k: v for k, v in (
                ("core_dessert", "One of the 17 desserts on the 'DESSERTS SPECS' page"), ("additional_dessert", "Dessert from another menu/page in the document"),
                ("section_variant", "Older/alternative spec of another dessert record (see parent_dessert_id)"),
                ("delivery_variant", "Deliveroo version of another dessert record (see parent_dessert_id)"),
                ("legacy_pdf", "Dessert found only in a PDF linked from the document (ingredient list only)"), ("name_only", "Name found, no spec sheet"))},
            "ids": "DESSERT-nnn = dessert, COMP-nnn = component/batch recipe, SWEET-nnn = sweet item that is not a dessert (appendix), HC-nn = head-chef question",
            "allergen_confidence": {"high": "Dish name and description match the official Allergen Checker item", "medium": "Same dish, published entry differs in detail",
                                    "low": "Same or similar name only; published entry describes a different version — allergens NOT copied"},
        },
        "desserts": desserts,
        "components": components,
        "menus": menus,
        "pages_reviewed": crossrefs.PAGES_REVIEWED,
        "linked_sources_reviewed": crossrefs.LINKED_SOURCES,
        "allergen_menus": [{"menu_code": c, "menu": m["menu_title"], "url": index.menu_url(c), "description": m["menu_description"]}
                           for c, m in index.menus.items()],
        "conflicts_and_flags": flat_flags,
        "needs_head_chef_confirmation": crossrefs.HEAD_CHEF_CONFIRMATION,
        "missing_information": missing_info,
        "unresolved_references": UNRESOLVED_REFERENCES,
        "items_identified_without_spec": no_spec,
        "excluded_sweet_items": appendix,
        "menu_level_pricing_found": _pricing(desserts),
        "scope_decisions": crossrefs.SCOPE_DECISIONS,
        "glossary": crossrefs.GLOSSARY,
        "extraction_method": {
            "document": "PageTiger flipbook (JavaScript-rendered). Page content was read from the document's own public data feeds "
                        "(api/v1/menu and api/v1/view/version), every one of the 26 pages was reviewed, and every dessert-related gallery "
                        "image was downloaded at 2000px height and read directly.",
            "spec_text": "Typed verbatim from the spec-sheet images (spelling errors kept); photos on the sheets described as visual observation only.",
            "allergens": "Official Allergen Checker (viewthe.menu) linked from the document's contents menu: 13 menus saved and parsed; "
                         "each dessert joined to its menu item by recipe id.",
            "pdfs": "Linked PDFs downloaded; text extracted with pdftotext / PyMuPDF and dessert pages checked against the rendered page images.",
            "not_available": "Per-dessert prices, serving temperatures, storage instructions for dishes, recipes for bought-in items, and allergen "
                             "matrices for dishes absent from the Allergen Checker.",
        },
        "build_warnings": warnings,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = project_file(OUT_FILE, OUT_DIR)
    out.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    json.loads(out.read_text(encoding="utf-8"))
    print("wrote", out.relative_to(PROJECT_ROOT), out.stat().st_size, "bytes")
    print("desserts:", len(desserts), counts, "| components:", len(components), "| appendix:", len(appendix))
    print("allergen status:", {s: sum(1 for d in desserts if d["allergen_status"] == s) for s in (
        "official_allergen_checker", "no_confirmed_published_entry", "no_published_entry")})
    for w in warnings:
        print("WARNING:", w)


PRICE_RE = re.compile(r"£\d+(?:\.\d+)?")
PRICING_RULES = (
    {"offer": "Mini Dessert & a Hot Drink (Desserts menu section)", "matches": lambda e: "Mini Dessert" in (e["section"] or ""),
     "price_text": lambda e: e["section"]},
    {"offer": "Kids Menu / Gluten-Free Kids Menu (whole-menu offer)", "matches": lambda e: "Kids Menu" in (e["menu"] or ""),
     "price_text": lambda e: e["menu_description"]},
    {"offer": "Seasonal Set Menu (whole-menu price)", "matches": lambda e: e["menu"] == "Seasonal Set Menu",
     "price_text": lambda e: e["menu_description"]},
)


def _pricing(desserts):
    out = []
    for rule in PRICING_RULES:
        applies, texts = [], []
        for d in desserts:
            hits = [e for e in (d["allergens"] or {}).get("menu_items", []) if e["match_confidence"] == "high" and rule["matches"](e)]
            if hits:
                applies.append(d["id"])
                texts.extend(rule["price_text"](e) for e in hits)
        texts = list(dict.fromkeys(t for t in texts if t))
        if applies:
            out.append({"offer": rule["offer"], "price_text_as_published": texts, "prices_found": sorted(set(PRICE_RE.findall(" ".join(texts)))),
                        "applies_to": applies, "note": "Menu/section-level price only — no per-dessert price is published in the source."})
    return out


if __name__ == "__main__":
    main()
