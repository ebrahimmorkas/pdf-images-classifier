"""Build the Excel report. Everything is on one sheet, in three blocks side by side:

  A-E  jamiat_name | jamaat_name | TIBB | RIYADAH | NAZAFAT   (as in 'for easy - Copy.xlsx':
       one line per Jamaat, 'done' under each category held there)
  F-J  the counts of that Jamaat: total, per category, and each activity with its count
  L-P  totals per Jamiat: total and per category
  R-W  activities per Jamiat: how many times, in how many Jamaats, and where

Every row of the PDF is one activity.
"""
import collections
import io
import json
import re
from functools import lru_cache
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

HEADERS = ["jamiat_name", "jamaat_name", "TIBB", "RIYADAH ", "NAZAFAT"]   # exactly as in the sample
CATS = ["medical", "sports", "cleaning"]
CAT_COL = {"medical": 3, "sports": 4, "cleaning": 5}
CAT_NAME = {"medical": "TIBB", "sports": "RIYADAH", "cleaning": "NAZAFAT", None: ""}

COUNT_HEADERS = ["Total activities", "TIBB count", "RIYADAH count", "NAZAFAT count", "Activities performed (times)"]
JAMIAT_HEADERS = ["Jamiat", "Total activities", "TIBB count", "RIYADAH count", "NAZAFAT count"]
ACTIVITY_HEADERS = ["Jamiat", "Activity", "Category", "Times performed", "No. of Jamaats", "Jamaats (times)"]
COUNT_COL, JAMIAT_COL, ACTIVITY_COL = 6, 12, 18       # F, L, R (K and Q stay empty)
WIDTHS = {"A": 27.29, "B": 36.29, "F": 15, "G": 11, "H": 15, "I": 15, "J": 60, "K": 4,
          "L": 27.29, "M": 15, "N": 11, "O": 15, "P": 15, "Q": 4,
          "R": 27.29, "S": 45, "T": 11, "U": 16, "V": 15, "W": 60}

OTHER = "Other / not identified"
NO_JAMIAT = "(Jamiat not known)"


def _load(name, key):
    path = Path(__file__).resolve().parent.parent / name
    return json.loads(path.read_text(encoding="utf-8"))[key] if path.exists() else []


@lru_cache(maxsize=1)
def _jamiat_of() -> dict:
    """English Jamaat name (upper case) -> English Jamiat name, from jamaats.json."""
    return {e["jamaat"].upper(): e["jamiat"] for e in _load("jamaats.json", "jamaats")}


@lru_cache(maxsize=1)
def _category_of() -> dict:
    """Activity name -> its official category, from activities.json."""
    return {e["name"]: e["category"] for e in _load("activities.json", "activities")}


def _count_category(activity, cats):
    """The one category an activity is counted under, so that the three counts add up to the
    total: what the photos say; for a mixed (or undecided) row, the activity's official one."""
    if len(cats) == 1:
        return cats[0]
    return _category_of().get(activity) or (cats[0] if cats else None)


def _listing(counter) -> str:
    return ", ".join(f"{name} - {n}" for name, n in sorted(counter.items(), key=lambda x: (-x[1], x[0])))


def build_excel(rows) -> bytes:
    """rows: [{'jamaat': English name, 'categories': [cat, ...], 'activity': name or ''}, ...]
    (already edited by the user). The Jamiat column is filled from the official list when the
    Jamaat name is found in it."""
    jamiat_of = _jamiat_of()
    done = {}                                           # place -> categories, first-seen order
    place_cats = collections.defaultdict(collections.Counter)
    place_acts = collections.defaultdict(collections.Counter)
    jamiat_cats = collections.defaultdict(collections.Counter)
    jamiat_acts = collections.defaultdict(collections.Counter)      # (jamiat, activity, category) -> places
    spelling = {}                                       # 'marol' and 'MAROL' are the same place
    for r in rows:
        name = re.sub(r"\s+", " ", (r.get("jamaat") or r.get("place") or "").strip()) or "(no name)"
        name = spelling.setdefault(name.upper(), name)
        cats = [c for c in CATS if c in r.get("categories", [])]
        activity = r.get("activity") or OTHER
        cat = _count_category(activity, cats)
        jamiat = jamiat_of.get(name.upper()) or NO_JAMIAT
        done.setdefault(name, set()).update(cats)
        place_cats[name][cat] += 1
        place_acts[name][activity] += 1
        jamiat_cats[jamiat][cat] += 1
        jamiat_acts[(jamiat, activity, _category_of().get(activity, cat))][name] += 1

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    thin = Side(style="thin")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    bold, left = Font(bold=True), Alignment(horizontal="left")

    def write(row, col, values, font=None):
        for c, v in enumerate(values, start=col):
            cell = ws.cell(row=row, column=c, value=v)
            cell.border = border
            if isinstance(v, str) and v != "done":
                cell.alignment = left
            if font:
                cell.font = font

    def counts(counter):
        return [sum(counter.values())] + [counter[c] for c in CATS]

    for col, h in enumerate(HEADERS, start=1):
        c = ws.cell(row=1, column=col, value=h)
        c.border = border
        if col <= 2:
            c.font = bold
            c.alignment = Alignment(horizontal="center")
    for start, headers in ((COUNT_COL, COUNT_HEADERS), (JAMIAT_COL, JAMIAT_HEADERS), (ACTIVITY_COL, ACTIVITY_HEADERS)):
        for col, h in enumerate(headers, start=start):
            c = ws.cell(row=1, column=col, value=h)
            c.border, c.font, c.alignment = border, bold, Alignment(horizontal="center")
            c.fill = PatternFill("solid", fgColor="E2EFDA")

    for i, (place, cats) in enumerate(done.items(), start=2):
        write(i, 1, [jamiat_of.get(place.upper()), place] + ["done" if c in cats else None for c in CATS])
        write(i, COUNT_COL, counts(place_cats[place]) + [_listing(place_acts[place])])

    row = 2
    for jamiat in sorted(jamiat_cats, key=lambda j: (j == NO_JAMIAT, j)):
        write(row, JAMIAT_COL, [jamiat] + counts(jamiat_cats[jamiat]))
        row += 1
    if jamiat_cats:
        write(row, JAMIAT_COL, ["TOTAL"] + counts(sum(jamiat_cats.values(), collections.Counter())), font=bold)

    by_jamiat = sorted(jamiat_acts.items(), key=lambda x: (x[0][0] == NO_JAMIAT, x[0][0], -sum(x[1].values()), x[0][1], x[0][2] or ""))
    for row, ((jamiat, activity, cat), places) in enumerate(by_jamiat, start=2):
        write(row, ACTIVITY_COL, [jamiat, activity, CAT_NAME[cat], sum(places.values()), len(places), _listing(places)])

    for col, width in WIDTHS.items():
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
