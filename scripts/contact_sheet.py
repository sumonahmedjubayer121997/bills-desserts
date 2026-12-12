#!/usr/bin/env python3
"""Build labelled thumbnail contact sheets to triage downloaded spec images.

Usage: python -I contact_sheet.py <out_dir_name> <cols> <thumb_h> <file> [<file> ...]
Each input file name is pNN_gID_II_slug.ext; the label shows page, gallery id and index.
Sheets are written to <project>/work/sheets/<out_dir_name>/sheet-XX.jpg only.
"""
import math
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SHEETS_ROOT = PROJECT_ROOT / "work" / "sheets"
NAME_RE = re.compile(r"^p(\d+)_g(\w+)_(\d+)_")
PER_SHEET = 20


def project_file(path):
    resolved = path.resolve()
    if SHEETS_ROOT not in resolved.parents:
        raise SystemExit("refusing to write outside %s: %s" % (SHEETS_ROOT, path))
    return resolved


def main():
    out_name, cols, thumb_h = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    files = sys.argv[4:]
    out_dir = SHEETS_ROOT / re.sub(r"[^A-Za-z0-9_-]", "_", out_name)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    thumb_w = int(thumb_h * 0.72)
    label_h = 34
    rows = math.ceil(PER_SHEET / cols)
    for s in range(math.ceil(len(files) / PER_SHEET)):
        chunk = files[s * PER_SHEET:(s + 1) * PER_SHEET]
        rows = max(1, math.ceil(len(chunk) / cols))
        sheet = Image.new("RGB", (cols * (thumb_w + 8) + 8, rows * (thumb_h + label_h + 8) + 8), "white")
        draw = ImageDraw.Draw(sheet)
        for i, f in enumerate(chunk):
            path = Path(f)
            m = NAME_RE.match(path.name)
            label = "p%s g%s #%s" % (m.group(1), m.group(2), m.group(3)) if m else path.name[:28]
            x = 8 + (i % cols) * (thumb_w + 8)
            y = 8 + (i // cols) * (thumb_h + label_h + 8)
            draw.text((x, y), label, fill="black", font=font)
            try:
                im = Image.open(path).convert("RGB")
                w = int(im.width * thumb_h / im.height)
                im = im.resize((min(w, thumb_w), thumb_h if w <= thumb_w else int(im.height * thumb_w / im.width)))
                sheet.paste(im, (x, y + label_h))
            except Exception as e:  # unreadable image: keep the label so it is not silently skipped
                draw.text((x, y + label_h), "ERR %s" % type(e).__name__, fill="red", font=font)
        out = project_file(out_dir / ("sheet-%02d.jpg" % (s + 1)))
        sheet.save(out, quality=88)
        print(out.relative_to(PROJECT_ROOT), sheet.size)


if __name__ == "__main__":
    main()
