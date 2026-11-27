"""Save every row/image decision for some PDFs, to compare before/after code changes.
Usage: python tools/snapshot_results.py out.json file1.pdf file2.pdf ..."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.pipeline import Pipeline  # noqa: E402
from app.settings import load_config  # noqa: E402

cfg = load_config(ROOT)
pl = Pipeline(ROOT, cfg)
snap = {}
for pdf in sys.argv[2:]:
    rows = []
    for ev in pl.process(pdf, cfg["images_per_row"]):
        if ev["type"] == "row":
            rows.append({"row": ev["row"], "page": ev["page"], "place": ev["place"], "final": ev["final"],
                         "images": [[im["final"], im["how"], im["tag"]] for im in ev["images"]]})
    snap[Path(pdf).name] = rows
    print(f"{Path(pdf).name}: {len(rows)} rows", flush=True)
Path(sys.argv[1]).write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
