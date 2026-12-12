#!/usr/bin/env python3
"""Download spec-sheet images, page renders and linked PDFs listed in work/inventory.json.

Usage:
  python3 -I fetch_assets.py --pages 5,6                 # all galleries on those page positions
  python3 -I fetch_assets.py --pages 5,10 --ids 322985,... # only those gallery ids
  python3 -I fetch_assets.py --pages 1,13 --links        # also the PDFs linked from those pages
Options:
  --size N     image height variant to request (default 2000; falls back to the
               URL embedded in the menu if that size does not exist)
  --no-pages   skip the full-page render images

Only http/https URLs on the two PageTiger hosts named in the source document are
requested; anything else (other hosts, IP literals, localhost, userinfo, odd ports)
is refused. Files are written only inside <project>/source.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORK_DIR = PROJECT_ROOT / "work"
SOURCE_DIR = PROJECT_ROOT / "source"
GALLERY_DIR = SOURCE_DIR / "gallery"
PAGES_DIR = SOURCE_DIR / "pages"
PDF_DIR = SOURCE_DIR / "pdfs"
INVENTORY = WORK_DIR / "inventory.json"
MANIFEST = WORK_DIR / "assets_manifest.json"

ALLOWED_HOSTS = frozenset({"view.pagetiger.com", "bills-restaurants.pagetiger.com"})
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SIZE_RE = re.compile(r"-(\d+)-(\d+)-(\d+)\.(jpe?g|png)$", re.I)


class RefusedUrl(ValueError):
    pass


def validate_url(url):
    """Return the URL only if it is http(s) on an allow-listed public host."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise RefusedUrl("scheme not allowed: %r" % url)
    host = (parts.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise RefusedUrl("host not allowed: %r" % url)
    if parts.username or parts.password:
        raise RefusedUrl("userinfo not allowed: %r" % url)
    if parts.port not in (None, 80, 443):
        raise RefusedUrl("port not allowed: %r" % url)
    return url


class CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(CheckedRedirect())


def fetch(url, timeout=90):
    """Return (bytes, content_type) for a validated URL."""
    validate_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*,application/pdf,*/*;q=0.8"})
    with OPENER.open(req, timeout=timeout) as resp:
        return resp.read(), resp.headers.get("Content-Type", "")


def project_file(base_dir, path):
    """Refuse to write outside the intended directory inside <project>/source."""
    resolved = Path(path).resolve()
    if base_dir not in resolved.parents:
        raise SystemExit("refusing to write outside %s: %s" % (base_dir, path))
    return resolved


def slug(text, maxlen=50):
    return re.sub(r"[^A-Za-z0-9]+", "-", text or "").strip("-").lower()[:maxlen]


def sized_variant(url, size):
    m = SIZE_RE.search(url)
    if not m:
        return None
    return url[:m.start()] + "-%d-%s-%s.%s" % (size, m.group(2), m.group(3), m.group(4)) + url[m.end():]


def download_item(job, size, base_dir):
    page_pos, group_id, idx, title, url, base = job
    m = SIZE_RE.search(url)
    if m:
        ext = "." + m.group(4).lower()
    else:
        ext = Path(urllib.parse.urlsplit(url).path).suffix.lower() or ".bin"
    name = "p%02d_g%s_%02d_%s%s" % (page_pos, group_id, idx, slug(title), ext)
    dest = project_file(SOURCE_DIR, base_dir / ("p%02d" % page_pos) / name)
    if dest.exists() and dest.stat().st_size > 0:
        return {"file": str(dest.relative_to(PROJECT_ROOT)), "url": url, "title": title, "status": "cached",
                "bytes": dest.stat().st_size, **base}
    last_err = None
    for candidate in [sized_variant(url, size), url]:
        if not candidate:
            continue
        for _attempt in range(2):
            try:
                data, ctype = fetch(candidate)
                if len(data) < 1000:
                    raise ValueError("suspiciously small response (%d bytes)" % len(data))
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                return {"file": str(dest.relative_to(PROJECT_ROOT)), "url": url, "download_url": candidate,
                        "title": title, "status": "ok", "bytes": len(data), "content_type": ctype, **base}
            except urllib.error.HTTPError as e:
                last_err = "HTTP %s" % e.code
                if e.code == 404:
                    break
                time.sleep(2)
            except (ValueError, urllib.error.URLError, TimeoutError, OSError) as e:
                last_err = "%s: %s" % (type(e).__name__, e)
                time.sleep(2)
    return {"file": None, "url": url, "title": title, "status": "failed", "error": last_err, **base}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True)
    ap.add_argument("--ids", default="", help="comma-separated gallery ids to restrict to")
    ap.add_argument("--links", action="store_true", help="download PDFs linked from the selected pages")
    ap.add_argument("--size", type=int, default=2000)
    ap.add_argument("--no-pages", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    wanted = None if args.pages == "all" else {int(x) for x in args.pages.split(",") if x.strip()}
    only_ids = {x.strip() for x in args.ids.split(",") if x.strip()}
    inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
    jobs = []
    seen_links = set()
    for p in inv["pages"]:
        pos = p["page_position"]
        if wanted is not None and pos not in wanted:
            continue
        if p.get("jpeg_url") and not args.no_pages:
            jobs.append(((pos, "page", 0, "page-%02d" % pos, p["jpeg_url"],
                          {"page": pos, "gallery_id": "page", "label": "PAGE", "item_index": 0, "kind": "page"}), PAGES_DIR))
        for e in p["entries"]:
            if e["module_type"] == 1 and args.links and (e.get("url") or "").lower().endswith(".pdf"):
                if e["url"] not in seen_links:
                    seen_links.add(e["url"])
                    jobs.append(((pos, "link", 0, e["url"].rsplit("/", 1)[-1], e["url"],
                                  {"page": pos, "gallery_id": "link", "label": "LINKED_PDF", "item_index": 0, "kind": "pdf"}), PDF_DIR))
            if e["module_type"] != 8:
                continue
            if only_ids and e["id"] not in only_ids:
                continue
            for idx, it in enumerate(e.get("items", []), start=1):
                href = it.get("href")
                if not href:
                    continue
                jobs.append(((pos, e["id"], idx, it.get("title") or "untitled", href,
                              {"page": pos, "gallery_id": e["id"], "label": e["label"], "item_index": idx, "kind": "gallery"}), GALLERY_DIR))
    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for (job, base_dir), r in zip(jobs, pool.map(lambda j: download_item(j[0], args.size, j[1]), jobs)):
            results.append(r)
            if r["status"] == "failed":
                print("FAILED", r["page"], r["label"], r["title"], r["error"], file=sys.stderr)
    merged = {}
    if MANIFEST.exists():
        for r in json.loads(MANIFEST.read_text(encoding="utf-8")):
            merged[(r["page"], r["gallery_id"], r["item_index"])] = r
    for r in results:
        merged[(r["page"], r["gallery_id"], r["item_index"])] = r
    MANIFEST.write_text(json.dumps(list(merged.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("requested:", len(results), counts, "| manifest total:", len(merged))


if __name__ == "__main__":
    main()
