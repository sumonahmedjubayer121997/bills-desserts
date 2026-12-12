#!/usr/bin/env python3
"""Join dish-name buttons (label + data-id) with their gallery modules.

Usage: python3 -I join_modules.py <raw_response.html> <pagetiger_modules.json>
Inputs are read-only; outputs are written to fixed files inside this project
directory (two levels above this script), never to a caller-supplied location.
"""
import html
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORK_DIR = PROJECT_ROOT / "work"
OUT_JSON = WORK_DIR / "inventory.json"
OUT_TXT = WORK_DIR / "inventory.txt"


def read_input(arg):
    """Resolve a read-only input path and refuse anything outside the project directory."""
    full = Path(arg).resolve()
    if full != PROJECT_ROOT and PROJECT_ROOT not in full.parents:
        raise SystemExit("refusing path outside project directory: %r" % arg)
    return full


def project_file(path):
    """Check that a fixed output path really is inside the project work directory."""
    resolved = path.resolve()
    if WORK_DIR not in resolved.parents:
        raise SystemExit("refusing to write outside the project work directory: %s" % path)
    return resolved


def main():
    raw_path, mod_path = [read_input(a) for a in sys.argv[1:3]]
    raw = raw_path.read_text(encoding="utf-8", errors="replace")
    mods = json.loads(mod_path.read_text(encoding="utf-8"))

    heads = [m.start() for m in re.finditer(r'<h1[^>]*data-t="page-title"', raw)]
    bounds = heads + [len(raw)]
    labels = {}      # (page_position, data_id) -> label
    titles = {}      # page_position -> story heading text
    for i in range(len(heads)):
        seg = re.sub(r"<style.*?</style>", "", raw[bounds[i]:bounds[i + 1]], flags=re.S)
        for m in re.finditer(r'data-t=interactivity-id-(\d+)[^>]*>(.*?)</button>', seg, re.S):
            txt = html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))
            labels[(i + 1, m.group(1))] = re.sub(r"\s+", " ", txt).strip()
        ts = []
        for m in re.finditer(r'class="story-panel-body[^"]*"[^>]*>(.*?)</div>', seg, re.S):
            txt = html.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))
            txt = re.sub(r"\s+", " ", txt).strip()
            if txt:
                ts.append(txt)
        titles[i + 1] = ts

    pages_out = []
    for p in mods["pages"]:
        pos = p["pageIndex"] + 1
        entries = []
        for m in p["modules"]:
            e = {
                "id": m["id"], "module_type": m["moduleType"], "sub_type": m["subType"],
                "label": labels.get((pos, m["id"])) or m.get("onPageName") or "",
                "module_title": m.get("title"),
            }
            if m["moduleType"] == 8:
                e["items"] = [{"title": it.get("title"), "href": it.get("href")} for it in m.get("ptiboxItems", [])]
            if m["moduleType"] == 1:
                e["url"] = m.get("url")
            if m["moduleType"] == 6:
                e["jump_page_index"] = m.get("jumpPageIndex")
            entries.append(e)
        pages_out.append({
            "page_position": pos, "page_index": p["pageIndex"], "page_url": p["pageUrl"],
            "jpeg_url": p["jpegUrl"], "headings": titles.get(pos, []), "entries": entries,
        })

    lines = []
    for p in pages_out:
        lines.append("\n" + "=" * 90)
        lines.append("PAGE %d  (%s)  headings=%s" % (
            p["page_position"], (p["page_url"] or "").split("/")[-1], p["headings"]))
        lines.append("  page image: %s" % p["jpeg_url"])
        for e in p["entries"]:
            if e["module_type"] == 6:
                lines.append("  [JUMP] %s -> page index %s" % (e["label"], e["jump_page_index"]))
            elif e["module_type"] == 1:
                lines.append("  [LINK] %s -> %s" % (e["module_title"], e["url"]))
            elif e["module_type"] == 8:
                lines.append("  [GALLERY id=%s] %s" % (e["id"], e["label"]))
                for it in e["items"]:
                    lines.append("       - %s  ::  %s" % (it["title"], it["href"]))
            else:
                lines.append("  [TYPE %s id=%s] %s" % (e["module_type"], e["id"], e["label"]))
    WORK_DIR.mkdir(exist_ok=True)
    project_file(OUT_JSON).write_text(
        json.dumps({"documentName": mods["documentName"], "pages": pages_out}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    project_file(OUT_TXT).write_text("\n".join(lines) + "\n", encoding="utf-8")
    n = sum(len(p["entries"]) for p in pages_out)
    print("pages", len(pages_out), "entries", n, "->", OUT_TXT)


if __name__ == "__main__":
    main()
