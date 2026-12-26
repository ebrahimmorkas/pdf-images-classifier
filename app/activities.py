"""Recognise which activity (program) a row describes.

activities.json holds the official programs with their description template (made from the
'Programs' sheet with tools/import_activities.py). The printed description is not identical
to the template: the Jamaat name and the number of participants are filled in, and the text
read from a PDF is noisy (dots lost, letters or word order reversed). So we compare *which
words* occur, ignoring their order, and rare words ('Badminton', 'مسجد') count far more than
words found in nearly every template ('كرواما', 'مؤمنين'). Words that belong to no template
at all - Jamaat names, numbers, OCR rubbish - are ignored.
"""
import collections
import difflib
import json
import math
import re
import unicodedata
from pathlib import Path

from .jamaats import _LEGACY
from .text_classifier import normalize_arabic, skeleton

# Example values inside the templates that the report replaces: Jamaat names and 'many'.
_PLACEHOLDERS = "امريلي طماطاؤ املنیر پارسوله ككهنا گھنا"

SURE_SCORE = 0.8      # accept without asking when the best match is at least this good ...
SURE_MARGIN = 0.05    # ... and clearly better than the second best
MIN_SCORE = 0.55      # below this the row is 'not identified'
WORD_SIMILARITY = 0.78


def _tokens(s: str) -> list:
    s = unicodedata.normalize("NFKC", s or "")
    for a, b in _LEGACY:
        s = s.replace(a, b)
    s = skeleton(normalize_arabic(s)).lower()
    # single letters carry no information; digits are never matched
    return [t for t in re.findall(r"[a-z]+|[ء-يٱ-ە]+", s) if len(t) > 1]


class ActivityMatcher:
    def __init__(self, path: Path):
        path = Path(path)
        self.entries = json.loads(path.read_text(encoding="utf-8"))["activities"] if path.exists() else []
        skip = set(_tokens(_PLACEHOLDERS))
        self._words = [set(_tokens(e["template"])) - skip for e in self.entries]
        df = collections.Counter(w for words in self._words for w in words)
        self._weight = {w: math.log(1 + len(self.entries) / n) for w, n in df.items()}
        self._skip = skip

    def _known_word(self, token: str):
        """The template word this token stands for (also when misread or reversed), or None."""
        if token in self._weight:
            return token
        if token in self._skip:
            return None
        best, best_r = None, WORD_SIMILARITY
        for t in (token, token[::-1]):
            if t in self._weight:
                return t
            if len(t) < 4:                      # short words: exact only, else everything matches
                continue
            sm = difflib.SequenceMatcher(None, "", t, autojunk=False)
            for w in self._weight:
                if abs(len(w) - len(t)) > 2 or len(w) < 4:
                    continue
                sm.set_seq1(w)
                if sm.real_quick_ratio() > best_r and sm.ratio() > best_r:
                    best, best_r = w, sm.ratio()
        return best

    def match(self, text: str) -> dict:
        """{'name': program or '', 'category': ..., 'score': 0..1, 'sure': bool,
            'alternatives': [up to 4 other likely programs]}"""
        found = {self._known_word(t) for t in set(_tokens(text))} - {None}
        total = sum(self._weight[w] for w in found)
        ranked = sorted(((2 * sum(self._weight[w] for w in words & found)
                          / (sum(self._weight[w] for w in words) + total or 1), i)
                         for i, words in enumerate(self._words)), key=lambda x: (-x[0], x[1]))
        likely = [(s, self.entries[i]) for s, i in ranked[:5] if s >= MIN_SCORE - 0.15]
        if not likely or likely[0][0] < MIN_SCORE:
            return {"name": "", "category": None, "score": round(ranked[0][0], 3) if ranked else 0.0,
                    "sure": False, "alternatives": [e["name"] for _, e in likely[:4]]}
        best, e = likely[0]
        second = ranked[1][0] if len(ranked) > 1 else 0.0
        return {"name": e["name"], "category": e["category"], "score": round(best, 3),
                "sure": best >= SURE_SCORE and best - second >= SURE_MARGIN,
                "alternatives": [a["name"] for _, a in likely[1:]]}
