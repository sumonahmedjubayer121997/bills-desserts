#!/usr/bin/env python3
"""Copy the master database and the spec-sheet images into the website folder, unchanged.

    python3 -I scripts/build_site.py

The website (site/) only ever reads its own files.  This script fills that folder from the single source of truth:
  * deliverables/bills_desserts_database.json  -> site/data/bills_desserts_database.json   (byte for byte)
  * the spec-sheet images the desserts and batch sheets cite -> site/assets/img/spec/       (byte for byte)
  * a small manifest with each image's pixel size, so pages can reserve the right space before loading.
  * two smaller copies of every image (480 px and 1200 px wide) in spec/t/ and spec/m/, so pages load quickly;
    the full-size file is always kept for the enlarged view.  This step needs Pillow and is skipped, with a
    note, when Pillow is not installed:
        /home/sumon-ahmed/Music/agent-academy/server/.venv/bin/python -I scripts/build_site.py
Nothing in deliverables/ or source/ is modified.  The script stops (and copies no data) if an image is missing,
is not a real JPEG / PNG, or lies outside source/.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER = PROJECT_ROOT / "deliverables" / "bills_desserts_database.json"
SOURCE_DIR = (PROJECT_ROOT / "source").resolve()
SITE = PROJECT_ROOT / "site"
DATA_DIR = SITE / "data"
IMG_DIR = SITE / "assets" / "img" / "spec"
SOF_MARKERS = {m for m in range(0xC0, 0xD0)} - {0xC4, 0xC8, 0xCC}
VARIANT_WIDTHS = {"t": 480, "m": 1200}


def image_size(path):
    """Pixel size from the file header only: PNG (IHDR) or JPEG (first SOF segment)."""
    with path.open("rb") as f:
        head = f.read(26)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            if head[12:16] != b"IHDR":
                raise ValueError("PNG without IHDR")
            w, h = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
        elif head[:3] == b"\xff\xd8\xff":
            f.seek(0)
            data = f.read(4 * 1024 * 1024)
            i = 2
            w = h = None
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker == 0xFF:
                    i += 1
                    continue
                if marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seglen = int.from_bytes(data[i + 2:i + 4], "big")
                if marker in SOF_MARKERS:
                    h, w = int.from_bytes(data[i + 5:i + 7], "big"), int.from_bytes(data[i + 7:i + 9], "big")
                    break
                i += 2 + seglen
            if w is None:
                raise ValueError("JPEG without a frame header")
        else:
            raise ValueError("not a JPEG or PNG")
    if not w or not h:
        raise ValueError("image reports a zero size")
    return w, h


def make_variant(src, folder, width):
    """A smaller JPEG copy of one sheet, in site/assets/img/spec/<folder>/.  Returns its details, or None when the
    original is already no wider than `width` (images are never made larger)."""
    from PIL import Image, ImageOps  # imported here so the script still runs without Pillow

    with Image.open(src) as opened:
        opened.draft("RGB", (width, width))
        img = ImageOps.exif_transpose(opened)
        if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
            img = img.convert("RGBA")
            paper = Image.new("RGB", img.size, (255, 255, 255))
            paper.paste(img, mask=img.getchannel("A"))
            img = paper
        elif img.mode != "RGB":
            img = img.convert("RGB")
        if img.width <= width:
            return None
        height = max(1, round(img.height * width / img.width))
        dst = IMG_DIR / folder / (src.name + ".jpg")
        dst.parent.mkdir(parents=True, exist_ok=True)
        img.resize((width, height), Image.LANCZOS).save(dst, "JPEG", quality=82, optimize=True, progressive=True)
    return {"file": str(dst.relative_to(SITE)), "width": width, "height": height, "bytes": dst.stat().st_size}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="report what would be copied, change nothing")
    args = ap.parse_args()

    raw = MASTER.read_bytes()
    db = json.loads(raw.decode("utf-8"))
    records = db["desserts"] + db["components"]

    # ---- every image the site shows, checked before anything is written
    wanted, problems = {}, []
    for rec in records:
        for img in (rec.get("source") or {}).get("spec_images") or []:
            local = img.get("local_file")
            if not local:
                continue
            src = (PROJECT_ROOT / local).resolve()
            try:
                src.relative_to(SOURCE_DIR)
            except ValueError:
                problems.append("%s: %s is outside source/" % (rec["id"], local))
                continue
            name = src.name
            if not name.lower().endswith((".jpg", ".jpeg", ".png")):
                problems.append("%s: not a .jpg / .png file: %s" % (rec["id"], local))
            if name in wanted and wanted[name]["from"] != src:
                problems.append("two different files share the name %s" % name)
            if not src.is_file():
                problems.append("%s: missing image %s" % (rec["id"], local))
                continue
            try:
                w, h = image_size(src)
            except (ValueError, OSError) as exc:
                problems.append("%s: %s cannot be read as an image (%s)" % (rec["id"], local, exc))
                continue
            wanted.setdefault(name, {"from": src, "to": IMG_DIR / name, "width": w, "height": h, "bytes": src.stat().st_size, "used_by": []})
            wanted[name]["used_by"].append(rec["id"])
    if problems:
        print("site data NOT copied - fix these first:")
        for p in problems:
            print("   ", p)
        return 1

    # ---- full-size copies, byte for byte
    n_copy = n_same = 0
    for item in wanted.values():
        dst = item["to"]
        if dst.is_file() and dst.stat().st_size == item["bytes"] and dst.read_bytes() == item["from"].read_bytes():
            n_same += 1
            continue
        n_copy += 1
        if not args.dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item["from"], dst)

    def is_stale(path):
        """A file inside the generated image folder that no record cites any more."""
        if not path.is_file() or path == IMG_DIR / "mark.svg":
            return False
        if path.parent == IMG_DIR:
            return path.name not in wanted
        if path.parent.name in VARIANT_WIDTHS and path.suffix == ".jpg":
            return path.name[:-4] not in wanted
        return True

    stale = sorted(p for p in IMG_DIR.rglob("*") if is_stale(p)) if IMG_DIR.is_dir() else []
    data_same = (DATA_DIR / MASTER.name).is_file() and (DATA_DIR / MASTER.name).read_bytes() == raw
    manifest_path = DATA_DIR / "images.json"

    if args.dry_run:
        print("dry run: %d images (%d to copy, %d already identical), %d stale, database %s" % (
            len(wanted), n_copy, n_same, len(stale), "already identical" if data_same else "to copy"))
        return 0

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not data_same:
        shutil.copyfile(MASTER, DATA_DIR / MASTER.name)

    # ---- smaller copies (optional: skipped, with a note, when Pillow is not installed)
    manifest, failures, small_bytes, n_small = {}, [], 0, 0
    for name, item in sorted(wanted.items()):
        entry = {"width": item["width"], "height": item["height"], "bytes": item["bytes"], "smaller": []}
        try:
            for folder, width in VARIANT_WIDTHS.items():
                made = make_variant(item["from"], folder, width)
                if made:
                    entry["smaller"].append(made)
                    small_bytes += made["bytes"]
                    n_small += 1
        except ImportError:
            manifest = None
            break
        except Exception as exc:  # a smaller copy is only a convenience, but a broken one must never be shipped
            failures.append("%s: %s" % (name, exc))
            continue
        manifest[name] = entry
    if manifest is None:
        print("note: Pillow is not installed - no smaller copies made, pages will load the full-size images")
        manifest = {name: {"width": it["width"], "height": it["height"], "bytes": it["bytes"], "smaller": []} for name, it in sorted(wanted.items())}
    elif failures:
        print("site data NOT complete - these smaller copies failed:")
        for f in failures:
            print("   ", f)
        return 1

    manifest_text = json.dumps(manifest, indent=1, ensure_ascii=False) + "\n"
    if not manifest_path.is_file() or manifest_path.read_text(encoding="utf-8") != manifest_text:
        manifest_path.write_text(manifest_text, encoding="utf-8")
    for p in stale:                       # only inside the generated image folder, and only files no record cites any more
        p.unlink()

    print("site data ready: database %s | %d sheet images (%d copied, %d unchanged, %d stale removed) | %.1f MB full size, %d smaller copies %.1f MB" % (
        "already identical" if data_same else "copied", len(wanted), n_copy, n_same, len(stale),
        sum(it["bytes"] for it in wanted.values()) / 1048576, n_small, small_bytes / 1048576))
    print("   %s" % (DATA_DIR / MASTER.name).relative_to(PROJECT_ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
