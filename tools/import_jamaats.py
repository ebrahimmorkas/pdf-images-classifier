"""Make jamaats.json from the official Jamaat list.
Usage: python tools/import_jamaats.py "D:\\Important files\\Existing Biweekly Report Excel.xlsx"

Reads the sheet 'Jamaats' of the biweekly report workbook (Jamiat | Jamaat | Jamaat (Lisan ud-Dawat) | ...)
or the older 'Arabic Names.xlsx' (sheet 'Jamaat Arabic Names', name column 'Jamaat (Arabic)').
Run again whenever the list changes, then restart the app."""
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
wb = load_workbook(sys.argv[1], read_only=True, data_only=True)
ws = next((wb[n] for n in ("Jamaats", "Jamaat Arabic Names") if n in wb.sheetnames), wb.worksheets[0])
rows = ws.iter_rows(values_only=True)
head = [str(h or "").strip().lower() for h in next(rows)]
arabic = "jamaat (lisan ud-dawat)" if "jamaat (lisan ud-dawat)" in head else "jamaat (arabic)"
col = {name: head.index(name) for name in ("jamiat", "jamaat", arabic)}
out, seen = [], set()
for r in rows:
    get = lambda k: " ".join(str(r[col[k]] or "").split())
    entry = {"jamiat": get("jamiat"), "jamaat": get("jamaat"), "arabic": get(arabic)}
    if entry["jamaat"] and entry["arabic"] and tuple(entry.values()) not in seen:   # skip repeated lines
        seen.add(tuple(entry.values()))
        out.append(entry)
(ROOT / "jamaats.json").write_text(
    json.dumps({"source": Path(sys.argv[1]).name, "jamaats": out}, ensure_ascii=False, indent=0),
    encoding="utf-8")
print(f"jamaats.json: {len(out)} jamaats")
