"""Run every PDF in a folder and write a summary:  python tools/batch_report.py samples out.txt"""
import collections
import glob
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.pipeline import Pipeline  # noqa: E402

cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
pl = Pipeline(ROOT, cfg)
out = open(sys.argv[2], "w", encoding="utf-8")
total = collections.Counter()
for pdf in sorted(glob.glob(sys.argv[1] + "/**/*.pdf", recursive=True)):
    t = time.time()
    c, how, probs = collections.Counter(), collections.Counter(), []
    rows = 0
    for ev in pl.process(pdf, cfg["images_per_row"]):
        if ev["type"] != "row":
            continue
        rows += 1
        c["+".join(ev["final"]) or "UNCERTAIN"] += 1
        for im in ev["images"]:
            how[im["how"]] += 1
        if ev["warnings"] or not ev["final"]:
            probs.append(f"   row {ev['row']} p{ev['page']}: {ev['final']} {ev['warnings']} text={ev['text_matches']}")
    dt = time.time() - t
    out.write(f"{Path(pdf).name}: rows={rows} time={dt:.0f}s ({dt / max(rows, 1):.1f}s/row)\n   labels={dict(c)}\n   image-decided-by={dict(how)}\n")
    out.write("\n".join(probs) + ("\n" if probs else ""))
    out.flush()
    total.update(c)
out.write(f"\nTOTAL rows by label: {dict(total)}\n")
