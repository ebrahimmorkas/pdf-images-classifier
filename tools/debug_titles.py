"""Print the place-name title of every row:  python tools/debug_titles.py file.pdf [pages...]"""
import json
import sys
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.places import place_name  # noqa: E402
from app.rows import detect_rows  # noqa: E402

cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
doc = pymupdf.open(sys.argv[1])
pages = [int(p) for p in sys.argv[2:]] or range(1, doc.page_count + 1)
scale = cfg["render_dpi"] / 72
for p in pages:
    page = doc[p - 1]
    scanned = len(page.get_text("text").strip()) < 15
    pix = page.get_pixmap(dpi=cfg["render_dpi"])
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    for i, row in enumerate(detect_rows(np.asarray(img), cfg["images_per_row"])):
        print(f"p{p} row{i + 1} ({'ocr' if scanned else 'pdf'}): {place_name(page, row, scale, scanned, cfg)}")
