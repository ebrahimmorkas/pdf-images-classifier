"""Map the Arabic place title read from a row to the official English Jamaat / Jamiat name.

The list lives in jamaats.json (made from 'Arabic Names.xlsx' with tools/import_jamaats.py).
Titles come from PDF text or OCR, so they are noisy: missing dots, ي/پ/ب mixed up,
brackets misread as 'ا', extra/missing 'محلة'. We compare at two levels:
  soft     - Urdu letters folded to their Arabic base (پ->ب, گ->ك, چ->ج, ٹ->ت ...)
  skeleton - all dots removed (ب/ت/ث/ن/ي the same, ج/ح/خ the same ...)
"""
import difflib
import json
import re
import unicodedata
from pathlib import Path

from .text_classifier import normalize_arabic, skeleton

# The names list was typed with an old font where some letters are written as two letters.
_LEGACY = [("ثث", "پ"), ("كك", "گ"), ("ضض", "ٹ"), ("حح", "چ"), ("ظظ", "ه"), ("سس", "")]
_SOFT = str.maketrans({"پ": "ب", "گ": "ك", "چ": "ج", "ٹ": "ت", "ڈ": "د", "ڑ": "ر", "ژ": "ز"})
_STOP = {"محله", "المحله"}        # 'Mohalla' is written inconsistently: ignore it when matching

AUTO_SCORE = 0.86    # accept without asking when the best match is at least this good ...
AUTO_MARGIN = 0.04   # ... and clearly better than the second best
MIN_SCORE = 0.6      # below this, suggest nothing


def _tokens(s: str) -> list:
    s = unicodedata.normalize("NFKC", s or "")
    for a, b in _LEGACY:
        s = s.replace(a, b)
    s = re.sub(r"ا\s*\)", ")", s)                # OCR'd titles: closing bracket read as 'ا'
    s = normalize_arabic(s).translate(_SOFT)
    s = re.sub(r"[^ء-ي٠-ۿ]+", " ", s)   # Arabic letters only
    return [t for t in s.split() if t not in _STOP]


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


class JamaatMatcher:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.entries = []
        if self.path.exists():
            self.entries = json.loads(self.path.read_text(encoding="utf-8"))["jamaats"]
        self._index = []
        for e in self.entries:
            t = _tokens(e["arabic"]) or ["-"]
            soft = "".join(t)
            self._index.append((soft, skeleton(soft), t, "محل" in e["arabic"]))
        self.jamiat_of = {e["jamaat"]: e["jamiat"] for e in self.entries}

    def _score(self, toks, soft, skel, has_mohalla, i):
        """Returns (score, letter_level_score). The second one ignores the dot-less
        comparison: an automatic match needs the real letters to agree as well."""
        lsoft, lskel, ltoks, l_mohalla = self._index[i]
        direct = _ratio(soft, lsoft)
        s = max(direct, 0.96 * _ratio(skel, lskel))
        # word by word: every word of the title found in the entry (entry may have extra words,
        # e.g. 'سيفي فاطمي محلة (ممبئي) - غرة المساجد')
        cover = sum(len(t) * max(_ratio(t, lt) for lt in ltoks) for t in toks) / len(soft)
        lens = sorted((len(soft), len(lsoft)))
        cover *= 0.8 + 0.2 * lens[0] / lens[1]
        s = max(s, cover)
        letters = max(direct, cover)
        if has_mohalla and not l_mohalla:     # title says 'X Mohalla (city)', entry is the city itself
            s, letters = s * 0.92, letters * 0.92
        return s, letters

    def match(self, title: str) -> dict:
        """{'jamaat': English name or '', 'jamiat': ..., 'score': 0..1, 'sure': bool,
            'alternatives': [up to 4 other likely English names]}"""
        toks = _tokens(title)
        soft = "".join(toks)
        none = {"jamaat": "", "jamiat": "", "score": 0.0, "sure": False, "alternatives": []}
        if not soft or not self.entries:
            return none
        skel = skeleton(soft)
        has_mohalla = "محل" in (title or "")
        scored = [(*self._score(toks, soft, skel, has_mohalla, i), i) for i in range(len(self.entries))]
        ranked = sorted(scored, reverse=True)
        best, letters, bi = ranked[0]
        second = ranked[1][0] if len(ranked) > 1 else 0.0
        alts = [self.entries[i]["jamaat"] for s, _, i in ranked[1:5] if s >= MIN_SCORE - 0.1]
        if best < MIN_SCORE:
            return {**none, "score": round(best, 3),
                    "alternatives": [self.entries[i]["jamaat"] for s, _, i in ranked[:4] if s >= MIN_SCORE - 0.1]}
        e = self.entries[bi]
        sure = best >= AUTO_SCORE and best - second >= AUTO_MARGIN and letters >= 0.8
        return {"jamaat": e["jamaat"], "jamiat": e["jamiat"], "score": round(best, 3),
                "sure": sure, "alternatives": alts}
