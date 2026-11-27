"""Make jamaats.json from the 'Arabic Names' Excel list.
Usage: python tools/import_jamaats.py "C:\\Users\\...\\Arabic Names.xlsx"

Expected sheet 'Jamaat Arabic Names' with columns: Sr | Jamiat | Jamiat (Arabic) | Jamaat | Jamaat (Arabic) | Type
Run again whenever the list changes, then restart the app."""
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
wb = load_workbook(sys.argv[1], read_only=True, data_only=True)
ws = wb["Jamaat Arabic Names"] if "Jamaat Arabic Names" in wb.sheetnames else wb.worksheets[0]
rows = ws.iter_rows(values_only=True)
head = [str(h or "").strip().lower() for h in next(rows)]
col = {name: head.index(name) for name in ("jamiat", "jamaat", "jamaat (arabic)")}
out = []
for r in rows:
    get = lambda k: str(r[col[k]] or "").strip()
    if get("jamaat") and get("jamaat (arabic)"):
        out.append({"jamiat": get("jamiat"), "jamaat": get("jamaat"), "arabic": get("jamaat (arabic)")})
(ROOT / "jamaats.json").write_text(
    json.dumps({"source": Path(sys.argv[1]).name, "jamaats": out}, ensure_ascii=False, indent=0),
    encoding="utf-8")
print(f"jamaats.json: {len(out)} jamaats")
