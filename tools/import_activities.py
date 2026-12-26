"""Make activities.json from the 'Programs' sheet of the biweekly report workbook.
Usage: python tools/import_activities.py "D:\\Important files\\Existing Biweekly Report Excel.xlsx"

Expected columns: Program (English) | Description template (Lisan ud-Dawat) | Caption under photos
Run again whenever a program is added or its wording changes, then restart the app."""
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.text_classifier import TextClassifier  # noqa: E402

clf = TextClassifier(ROOT / "keywords.json")
ws = load_workbook(sys.argv[1], read_only=True, data_only=True)["Programs"]
out, seen = [], set()
for n, r in enumerate(ws.iter_rows(min_row=2, max_col=3, values_only=True), start=2):
    name, template, caption = (" ".join(str(v or "").split()) for v in r)
    if not name and not template:
        continue
    category = clf.classify_tag(caption)
    if not (name and template and category):
        sys.exit(f"Programs row {n}: name, description or caption is missing/unknown: {name!r}, {caption!r}")
    if name.lower() in seen:
        sys.exit(f"Programs row {n}: {name!r} is listed twice")
    seen.add(name.lower())
    out.append({"name": name, "category": category, "template": template})
(ROOT / "activities.json").write_text(
    json.dumps({"source": Path(sys.argv[1]).name, "activities": out}, ensure_ascii=False, indent=0),
    encoding="utf-8")
print(f"activities.json: {len(out)} activities")
