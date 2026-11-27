"""Draw detected rows/photos for a few pages:  python tools/debug_rows.py file.pdf outdir [pages...]"""
import sys
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.rows import detect_rows  # noqa: E402

pdf, outdir = sys.argv[1], Path(sys.argv[2])
pages = [int(p) for p in sys.argv[3:]] or [1]
doc = pymupdf.open(pdf)
for p in pages:
    if p > doc.page_count:
        continue
    pix = doc[p - 1].get_pixmap(dpi=130)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    rows = detect_rows(np.asarray(img), 2)
    d = ImageDraw.Draw(img)
    for i, r in enumerate(rows):
        d.rectangle(r["text_bbox"], outline=(0, 0, 255), width=3)
        for j, b in enumerate(r["photos"]):
            d.rectangle(b, outline=(0, 200, 0), width=4)
            d.text((b[0] + 6, b[1] + 6), f"R{i+1}.{j+1}", fill=(255, 0, 0))
    print(f"{Path(pdf).name} p{p}: rows={len(rows)} photos/row={[len(r['photos']) for r in rows]}")
    img.save(outdir / f"dbg_{Path(pdf).stem.replace(' ', '_')}_p{p}.png")
