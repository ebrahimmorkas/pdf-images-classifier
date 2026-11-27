"""Build the Excel report in the same layout as the sample 'for easy - Copy.xlsx':

    jamiat_name | jamaat_name | TIBB | RIYADAH | NAZAFAT
    one line per place, 'done' under each category held there.
"""
import io
import json
import re
from functools import lru_cache
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side

HEADERS = ["jamiat_name", "jamaat_name", "TIBB", "RIYADAH ", "NAZAFAT"]   # exactly as in the sample
CAT_COL = {"medical": 3, "sports": 4, "cleaning": 5}


@lru_cache(maxsize=1)
def _jamiat_of() -> dict:
    """English Jamaat name (upper case) -> English Jamiat name, from jamaats.json."""
    path = Path(__file__).resolve().parent.parent / "jamaats.json"
    if not path.exists():
        return {}
    return {e["jamaat"].upper(): e["jamiat"] for e in json.loads(path.read_text(encoding="utf-8"))["jamaats"]}


def build_excel(rows) -> bytes:
    """rows: [{'jamaat': English name, 'categories': [cat, ...]}, ...] (already edited by the user).
    The Jamiat column is filled from the official list when the Jamaat name is found in it."""
    # merge rows of the same Jamaat, keeping first-seen order
    places = {}
    for r in rows:
        name = re.sub(r"\s+", " ", (r.get("jamaat") or r.get("place") or "").strip()) or "(no name)"
        places.setdefault(name, set()).update(c for c in r.get("categories", []) if c in CAT_COL)
    jamiat_of = _jamiat_of()

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    thin = Side(style="thin")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col, h in enumerate(HEADERS, start=1):
        c = ws.cell(row=1, column=col, value=h)
        c.border = border
        if col <= 2:
            c.font = Font(bold=True)
            c.alignment = Alignment(horizontal="center")

    for i, (place, cats) in enumerate(places.items(), start=2):
        ws.cell(row=i, column=1, value=jamiat_of.get(place.upper()))   # empty if not in the list
        ws.cell(row=i, column=2, value=place)
        for cat in cats:
            ws.cell(row=i, column=CAT_COL[cat], value="done")
        for col in range(1, 6):
            ws.cell(row=i, column=col).border = border
        for col in (1, 2):
            ws.cell(row=i, column=col).alignment = Alignment(horizontal="left")

    ws.column_dimensions["A"].width = 27.29
    ws.column_dimensions["B"].width = 36.29
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
