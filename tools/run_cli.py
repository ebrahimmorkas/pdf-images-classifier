"""Classify a PDF from the command line:  python tools/run_cli.py file.pdf [max_rows]"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.pipeline import Pipeline  # noqa: E402
from app.settings import load_config  # noqa: E402

cfg = load_config(ROOT)
t = time.time()
pl = Pipeline(ROOT, cfg)
print(f"models loaded in {time.time() - t:.1f}s")
max_rows = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
t = time.time()
for ev in pl.process(sys.argv[1], cfg["images_per_row"]):
    if ev["type"] != "row":
        continue
    imgs = " | ".join(
        f"img{im['index']}: {im['final']} [{im['how']}] tag={im['tag']} clip={im['image_model']['label']}:{im['image_model']['confidence']}"
        + (f" photoTxt={im['photo_text_matches']}" if im["photo_text_matches"] else "")
        for im in ev["images"])
    print(f"ROW {ev['row']} p{ev['page']} ({time.time() - t:.1f}s) => {ev['final']} | activity={ev['activity']['name'] or '?'}:{ev['activity']['score']}{'' if ev['activity']['sure'] else ' (check)'} | text[{ev['text_source']}]={ev['text_matches']} | {imgs}")
    t = time.time()
    if ev["row"] >= max_rows:
        break
