"""Show the OCR text of one row:  python tools/debug_ocr.py file.pdf page rowindex(1-based)"""
import json
import sys
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.ocr import get_reader  # noqa: E402
from app.rows import detect_rows  # noqa: E402

cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
doc = pymupdf.open(sys.argv[1])
pix = doc[int(sys.argv[2]) - 1].get_pixmap(dpi=cfg["render_dpi"])
img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
row = detect_rows(np.asarray(img), cfg["images_per_row"])[int(sys.argv[3]) - 1]
x0, y0, x1, y1 = row["bbox"]
s = cfg["render_dpi"] / 72
odpi = int(sys.argv[5]) if len(sys.argv) > 5 else 220
p2 = doc[int(sys.argv[2]) - 1].get_pixmap(dpi=odpi, clip=pymupdf.Rect(x0 / s, y0 / s, x1 / s, y1 / s))
crop = Image.frombytes("RGB", (p2.width, p2.height), p2.samples)
print("ocr crop size", crop.size)
if len(sys.argv) > 4:
    crop.save(sys.argv[4])
for box, text, conf in get_reader(cfg["ocr_languages"]).readtext(np.asarray(crop)):
    print(f"{conf:.2f}  {text}")
