#!/usr/bin/env python3
"""Compare independent proofreaders' readings of the spec-sheet images with the database records.

    python3 -I scripts/recheck_compare.py            # reads work/recheck/batch*.md

The proofreaders saw only the images (no transcripts, no database).  For every image block:
  DB->PROOF  every verbatim string the database holds for the record's main sheet must appear in the proofreader's
             reading; every step-by-step caption must appear in the reading of the record's companion sheet(s);
  PROOF->DB  every ingredient line the proofreader read must appear in the database record.
Differences are printed for a human decision against the image; nothing is changed automatically.
"""
import glob
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import validate as V  # noqa: E402

norm, found = V.norm, V.found
BLOCK = re.compile(r"^## FILE: (\S+)\n(.*?)(?=^## FILE: |\Z)", re.M | re.S)
SKIP_KINDS = ("garnish guide",)                      # the Garnish Guide is a PDF list, not on the sheet image
COMPANION = re.compile(r"_0[2-9]_")                   # "..._02_...": a step-by-step / how-to companion sheet


def section(body, name):
    """The '- ' lines under a heading such as INGREDIENTS:."""
    m = re.search(r"^" + name + r":[^\n]*\n((?:- .*\n?)*)", body, re.M)
    return [l[2:].strip() for l in (m.group(1).splitlines() if m else []) if l.startswith("- ")]


def db_strings(r):
    if "kind" in r:
        return V.component_strings(r)
    if r.get("why_not_a_dessert"):
        return V.appendix_strings(r)
    return V.dessert_strings(r)


def main():
    db = json.loads((PROJECT_ROOT / "deliverables" / "bills_desserts_database.json").read_bytes().decode("utf-8"))
    base = lambda p: (p or "").split("/")[-1]
    by_file = {}
    for r in db["desserts"] + db["components"] + db["excluded_sweet_items"]:
        src = r.get("source") or r
        for i in list(src.get("spec_images") or []) + [i for x in src.get("also_listed_on") or [] for i in x.get("spec_images") or []]:
            by_file.setdefault(base(i.get("local_file")), []).append(r)
    blocks = []
    for f in sorted(glob.glob(str(PROJECT_ROOT / "work" / "recheck" / "batch*.md"))):
        for m in BLOCK.finditer(Path(f).read_text(encoding="utf-8")):
            blocks.append((m.group(1), m.group(2), Path(f).name))
    n_db = n_ok = 0

    def count(probe, hay, label):
        """Count one database string; a sentence the proofreader split over a continuation line counts as found."""
        nonlocal n_db, n_ok
        n_db += 1
        if found(probe, hay) is None and not all(found(p, hay) is not None for p in re.split(r"(?<=[.!?])\s+", probe) if p.strip()):
            return [label]
        n_ok += 1
        return []

    body_of = {n: b for n, b, _ in blocks}

    def images_of(r):
        src = r.get("source") or r
        return [base(i.get("local_file")) for i in list(src.get("spec_images") or [])
                + [i for x in src.get("also_listed_on") or [] for i in x.get("spec_images") or []]]

    def table_row_ok(s, hay):
        """Database row 'q1 / q2 / q4 / q6 item' against a proofreading written 'item : q1 / q2 / q4 / q6'."""
        parts = [p.strip() for p in s.split(" / ")]
        quants, item = parts[:-1], parts[-1].split(" ", 1)[1]
        return found(item, hay) is not None and found(item + " " + " / ".join(quants), hay) is not None

    # ---- main sheets: everything printed on the sheet except the step-by-step captions; a record that has several
    # proofread images (a spec sheet + its companion) is checked against all of them together
    seen, skipped = set(), 0
    for name, body, fname in blocks:
        if COMPANION.search(name):
            continue
        recs = [r for r in by_file.get(name, []) if r.get("record_type") != "name_only"
                and r.get("spec_status") != "spec_sheet_in_source_not_transcribed"]
        if not recs:
            skipped += 1                                     # a sheet of an appendix item that was not transcribed
            continue
        db_hay, issues = norm(json.dumps(recs, ensure_ascii=False)), []
        for r in recs:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            hay = norm(" ".join(body_of[n] for n in images_of(r) if n in body_of and not COMPANION.search(n)))
            with_companion = any(n in body_of and COMPANION.search(n) for n in images_of(r))
            for kind, s in db_strings(r):
                if kind in SKIP_KINDS or kind == "caption" or (kind == "steps" and with_companion):
                    continue                                        # captions / steps live on the companion sheet (checked below)
                probe = s[len("PACKAGING: "):] if kind == "crockery" and s.startswith("PACKAGING: ") else s
                if kind == "table row":
                    n_db += 1
                    if table_row_ok(s, hay):
                        n_ok += 1
                    else:
                        issues.append("DB->PROOF  %s [table row] not in the proofreading: %r" % (r["id"], s[:130]))
                    continue
                issues += count(probe, hay, "DB->PROOF  %s [%s] not in the proofreading: %r" % (r["id"], kind, s[:130]))
        for line in section(body, "INGREDIENTS"):
            line = re.sub(r"\s*\[red\]\s*$", "", line).strip()
            if line.lower().startswith("none") or line.startswith("COLUMNS:"):
                continue
            if " : " in line:                                              # proofreader's quantity-table row
                item, quants = (x.strip() for x in line.split(" : ", 1))
                ok = found(item.replace(" - ", " "), db_hay) is not None and all(
                    re.search(r"(?<![\d.])%s(?![\d.])" % re.escape(q), db_hay) for q in quants.split(" / ") if q != "-")
            else:
                bare = re.sub(r"^(?:\([^()]*\)|Panel \d+ \([^()]*\))\s*:?\s*", "", line)      # a panel label the proofreader added
                ok = found(line, db_hay) is not None or found(bare, db_hay) is not None
            if not ok:
                issues.append("PROOF->DB  ingredient line not in the database: %r" % line[:140])
        title = re.search(r"^SHEET TITLE: (.*)$", body, re.M)
        if title and norm(title.group(1)) not in ("none visible", "none"):
            for r in recs:
                want = (r.get("official_information") or {}).get("sheet_title") or r.get("spec_title") or r.get("spec_sheet_title")
                if want and images_of(r)[:1] == [name] and norm(want) not in norm(title.group(1)) and norm(title.group(1)) not in norm(want):
                    issues.append("TITLE      %s database %r vs proofreading %r" % (r["id"], want, title.group(1)[:70]))
        if issues:
            print("\n== %s  [%s]  (%s)" % (name, ", ".join(r["id"] for r in recs), fname))
            for i in issues:
                print("   ", i)

    # ---- companion sheets: the step-by-step captions, against all of the record's proofread companion sheets together
    for r in db["desserts"] + [a for a in db["excluded_sweet_items"] if a.get("spec_status") == "transcribed"]:
        own = images_of(r)
        read = [b for n, b, _ in blocks if n in own and COMPANION.search(n)]
        if not read:
            continue
        hay, issues = norm(" ".join(read)), []
        for kind, s in db_strings(r):
            if kind in ("caption", "steps"):
                issues += count(s, hay, "DB->PROOF  %s [%s] not in the proofreading of its companion sheet: %r" % (r["id"], kind, s[:130]))
        for i in issues:
            print("   ", i)
    print("\nproofreading blocks: %d | records compared: %d | images only of untranscribed non-dessert appendix items: %d" % (len(blocks), len(seen), skipped))
    print("database verbatim strings checked: %d, found in the proofreading: %d, not found: %d" % (n_db, n_ok, n_db - n_ok))
    summary = {"images_read": len(blocks), "records_compared": len(seen), "strings_checked": n_db, "strings_found": n_ok,
               "images_only_of_untranscribed_items": skipped, "all_found": n_db == n_ok}
    (PROJECT_ROOT / "work" / "recheck" / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    return 1 if n_db != n_ok else 0


if __name__ == "__main__":
    sys.exit(main())
