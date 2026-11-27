"""Keyword-based text classifier (English + Arabic-script / Lisan-ud-Dawat).

Text extracted from these PDFs is often messy: Arabic presentation-form glyphs,
characters in reversed order, missing/odd diacritics. We normalise aggressively
and also search the per-word reversed text so keywords are still found.
"""
import json
import re
import unicodedata
from pathlib import Path

_AR_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ‌‍‎‏]")
_AR_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ی": "ي", "ې": "ي", "ے": "ي",
    "ة": "ه", "ۃ": "ه", "ہ": "ه", "ھ": "ه", "ۀ": "ه",
    "ک": "ك", "ڪ": "ك",
    "ؤ": "و", "ئ": "ي",
})
_ARABIC_CHAR = re.compile(r"[؀-ۿ]")


def normalize_arabic(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = _AR_DIACRITICS.sub("", s)
    return s.translate(_AR_MAP)


# Dot-less letter skeleton: OCR often gets the dots wrong (ب/ت/ث/ن/ي, ج/ح/خ, ...).
_SKELETON = {}
for group, rep in [("بتثنيپٹ", "ب"), ("جحخچ", "ح"), ("دذڈ", "د"), ("رزڑژ", "ر"),
                   ("سش", "س"), ("صض", "ص"), ("طظ", "ط"), ("عغ", "ع"), ("فقڤ", "ف"), ("كگ", "ك")]:
    for ch in group:
        _SKELETON[ch] = rep
_SKELETON_MAP = str.maketrans(_SKELETON)


def skeleton(s: str) -> str:
    return s.translate(_SKELETON_MAP)


class TextClassifier:
    def __init__(self, keywords_path: Path):
        data = json.loads(Path(keywords_path).read_text(encoding="utf-8"))
        self.categories = data["categories"]
        self._en = {}   # cat -> list[(regex, keyword, weight)]
        self._ar = {}   # cat -> list[(normalized, keyword, weight)]
        for cat, info in self.categories.items():
            self._en[cat], self._ar[cat] = [], []
            for weight, words in info["keywords"].items():
                for w in words:
                    if _ARABIC_CHAR.search(w):
                        self._ar[cat].append((normalize_arabic(w), w, float(weight)))
                    else:
                        pat = r"(?<![a-z])" + re.escape(w.lower()).replace(r"\ ", r"[\s\-]*") + r"(?![a-z])"
                        self._en[cat].append((re.compile(pat), w, float(weight)))

    def classify_tag(self, text: str):
        """A photo tag is one short word (e.g. 'الطب', 'الرياضة', 'النظافة'). Match it against
        each category's own name with dot-tolerant comparison. Returns category or None."""
        t = skeleton(normalize_arabic(text or "")).replace(" ", "").lower()
        if not t:
            return None
        hits = []
        for cat, info in self.categories.items():
            for name in info.get("tag_words", []):
                n = skeleton(normalize_arabic(name)).replace(" ", "").lower()
                if n and (n in t or n in t[::-1]):
                    hits.append((len(n), cat))
        return max(hits)[1] if hits else None

    def classify(self, text: str) -> dict:
        """Return {'scores': {cat: float}, 'matches': {cat: [kw,...]}, 'label', 'confidence'}."""
        text = text or ""
        low = unicodedata.normalize("NFKC", text).lower()
        ar = normalize_arabic(text)
        # also search each Arabic word reversed (PDF extraction sometimes reverses glyph order)
        ar_rev = " ".join(w[::-1] for w in ar.split())
        ar_all = ar + " \n " + ar_rev
        ar_skel = skeleton(ar_all)

        scores, matches = {}, {}
        for cat in self.categories:
            score, found = 0.0, []
            for rx, kw, wt in self._en[cat]:
                if rx.search(low):
                    score += wt
                    found.append(kw)
            for norm, kw, wt in self._ar[cat]:
                if not norm:
                    continue
                if norm in ar_all:
                    score += wt
                    found.append(kw)
                elif len(norm) >= 4 and skeleton(norm) in ar_skel:   # tolerant to OCR dot errors
                    score += wt * 0.8
                    found.append(kw + "~")
            scores[cat], matches[cat] = score, found

        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        top_cat, top = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        total = sum(scores.values())
        label = top_cat if top > 0 and top > second else None
        conf = (top / total) if (label and total) else 0.0
        return {"scores": scores, "matches": matches, "label": label,
                "confidence": round(conf, 3), "top_score": top}
