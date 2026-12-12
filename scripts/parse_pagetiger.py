#!/usr/bin/env python3
"""Parse the PageTiger `view/version` HTML fragment into a structured page dump.

Usage: python3 -I parse_pagetiger.py <raw_response.html> <out.json> <out.txt>
Reads only; no network. Output is an intermediate working file for extraction.
"""
import html
import json
import re
import sys


def strip_styles(seg):
    return re.sub(r"<style.*?</style>", "", seg, flags=re.S)


def to_text(inner):
    """Convert story-panel inner HTML to readable text, keeping bold/underline markers."""
    s = inner
    s = re.sub(r"<style.*?</style>", "", s, flags=re.S)
    s = re.sub(r"<script.*?</script>", "", s, flags=re.S)
    s = re.sub(r"<strong\b[^>]*>", "**", s)
    s = re.sub(r"</strong>", "**", s)
    s = re.sub(r"<b\b[^>]*>", "**", s)
    s = re.sub(r"</b>", "**", s)
    s = re.sub(r"<u\b[^>]*>", "__", s)
    s = re.sub(r"</u>", "__", s)
    s = re.sub(r"<em\b[^>]*>", "//", s)
    s = re.sub(r"</em>", "//", s)
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"</(p|li|h[1-6]|div|tr|table|ul|ol)>", "\n", s)
    s = re.sub(r"<li\b[^>]*>", "\u2022 ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = s.replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    out = []
    blank = 0
    for ln in lines:
        if ln == "":
            blank += 1
            if blank > 1:
                continue
        else:
            blank = 0
        out.append(ln)
    return "\n".join(out).strip()


def geometry(tag):
    st = re.search(r'style="([^"]*)"', tag)
    st = st.group(1) if st else ""
    top = re.search(r"top:\s*(-?[\d.]+)px", st)
    left = re.search(r"left:\s*(-?[\d.]+)px", st)
    h = re.search(r"height:\s*(-?[\d.]+)px", st)
    w = re.search(r"width:\s*(-?[\d.]+)px", st)
    return {
        "top": float(top.group(1)) if top else None,
        "left": float(left.group(1)) if left else None,
        "height": float(h.group(1)) if h else None,
        "width": float(w.group(1)) if w else None,
    }


def main():
    src, out_json, out_txt = sys.argv[1:4]
    raw = open(src, encoding="utf-8", errors="replace").read()
    heads = [m.start() for m in re.finditer(r'<h1[^>]*data-t="page-title"', raw)]
    bounds = heads + [len(raw)]
    pages = []
    for i in range(len(heads)):
        seg = raw[bounds[i]:bounds[i + 1]]
        clean = strip_styles(seg)
        items = []
        # image panels with an <img>
        for m in re.finditer(r'<div class="panel"[^>]*data-t="image-panel-(\d+)"[^>]*>(.*?)</div>', clean, re.S):
            imgs = re.findall(r'<img[^>]*src="([^"]+)"', m.group(2))
            items.append({
                "kind": "image" if imgs else "shape",
                "panel_id": m.group(1),
                "geometry": geometry(m.group(0)),
                "images": [html.unescape(u) for u in imgs],
            })
        # story panels: capture from opening tag to the next data-t element / end
        for m in re.finditer(r'<div class="panel story-panel[^"]*"[^>]*data-t="story-panel-(\d+)"[^>]*>', clean):
            start = m.end()
            nxt = re.search(r'data-t="(?:image|story|list|interactivity)-', clean[start:])
            end = start + (nxt.start() if nxt else len(clean) - start)
            items.append({
                "kind": "story",
                "panel_id": m.group(1),
                "geometry": geometry(m.group(0)),
                "text": to_text(clean[start:end]),
            })
        # list panels
        for m in re.finditer(r'<ul class="panel list-panel"[^>]*data-t="list-panel-(\d+)"[^>]*>(.*?)</ul>', clean, re.S):
            lis = re.findall(r"<li\b[^>]*>(.*?)</li>", m.group(2), re.S)
            items.append({
                "kind": "list",
                "panel_id": m.group(1),
                "geometry": geometry(m.group(0)),
                "items": [to_text(x) for x in lis],
            })
        # interactivity (links, popups, hotspots)
        for m in re.finditer(r'<(a|div|button|span)\b[^>]*class="[^"]*interactivity-item[^"]*"[^>]*data-t="interactivity-id-(\d+)"[^>]*>(.*?)</\1>', clean, re.S):
            tag = m.group(0)
            href = re.search(r'href="([^"]*)"', tag)
            mt = re.search(r'data-module-type="([^"]*)"', tag)
            items.append({
                "kind": "interactivity",
                "interactivity_id": m.group(2),
                "module_type": mt.group(1) if mt else None,
                "href": html.unescape(href.group(1)) if href else None,
                "geometry": geometry(tag),
                "text": to_text(m.group(3)),
            })
        items.sort(key=lambda it: (
            0 if it["kind"] == "image" else 1,
            it["geometry"]["top"] if it["geometry"]["top"] is not None else 0,
            it["geometry"]["left"] if it["geometry"]["left"] is not None else 0,
        ))
        pages.append({"page": i + 1, "items": items})

    json.dump({"document_title": "Digital Food Specs - 2026 - XMAS 26", "pages": pages},
              open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    with open(out_txt, "w", encoding="utf-8") as f:
        for p in pages:
            f.write("\n" + "=" * 100 + "\nPAGE %d\n" % p["page"] + "=" * 100 + "\n")
            for it in p["items"]:
                g = it["geometry"]
                if it["kind"] == "image":
                    f.write("[IMAGE panel=%s top=%s left=%s h=%s w=%s]\n" % (it["panel_id"], g["top"], g["left"], g["height"], g["width"]))
                    for u in it["images"]:
                        f.write("   " + u + "\n")
                elif it["kind"] == "story":
                    f.write("[STORY panel=%s top=%s left=%s h=%s w=%s]\n" % (it["panel_id"], g["top"], g["left"], g["height"], g["width"]))
                    for ln in it["text"].split("\n"):
                        f.write("   " + ln + "\n")
                elif it["kind"] == "list":
                    f.write("[LIST panel=%s top=%s left=%s h=%s w=%s]\n" % (it["panel_id"], g["top"], g["left"], g["height"], g["width"]))
                    for x in it["items"]:
                        f.write("   - " + x.replace("\n", " / ") + "\n")
                elif it["kind"] == "shape":
                    continue
                else:
                    f.write("[INTERACTIVITY id=%s module_type=%s top=%s left=%s h=%s w=%s href=%s text=%s]\n" % (
                        it["interactivity_id"], it["module_type"], g["top"], g["left"], g["height"], g["width"], it["href"], it["text"].replace("\n", " ")))
    total = {k: sum(1 for p in pages for it in p["items"] if it["kind"] == k) for k in ("image", "story", "list", "interactivity", "shape")}
    print("pages:", len(pages), "items:", total)


if __name__ == "__main__":
    main()
