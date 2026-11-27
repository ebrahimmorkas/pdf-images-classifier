"""Read the place name (the title in the rounded box at the top of each row's text)."""
import re
import unicodedata

import pymupdf
from PIL import Image

from .ocr import get_reader
import numpy as np


def _clean(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"[‌-‏‪-‮]", "", s)
    return re.sub(r"\s+", " ", s).strip(" -،,")


def _title_rect(row, scale, page_rect):
    """Top part of the row's text area, where the title box sits."""
    x0, y0, x1, y1 = row["text_bbox"]
    ph = max((p[3] - p[1]) for p in row["photos"]) if row["photos"] else (y1 - y0)
    top = min(p[1] for p in row["photos"]) if row["photos"] else y0
    r = pymupdf.Rect(x0 / scale, (top - 0.08 * ph) / scale, x1 / scale, (top + 0.32 * ph) / scale)
    return r & page_rect


def title_from_pdf(page, rect):
    spans = []
    for b in page.get_text("dict", clip=rect)["blocks"]:
        for line in b.get("lines", []):
            for sp in line["spans"]:
                if sp["text"].strip():
                    spans.append(sp)
    if not spans:
        return ""
    big = max(sp["size"] for sp in spans)
    return _clean(" ".join(sp["text"] for sp in spans if sp["size"] >= big * 0.85))


def title_from_ocr(page, rect, cfg):
    pix = page.get_pixmap(dpi=200, clip=rect)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    res = get_reader(cfg["ocr_languages"]).readtext(np.asarray(img), detail=1, paragraph=False)
    if not res:
        return ""
    heights = [max(p[1] for p in b) - min(p[1] for p in b) for b, _, _ in res]
    big = max(heights)
    # keep the large text (the title), right-to-left order
    parts = [(min(p[0] for p in b), t) for (b, t, _), h in zip(res, heights) if h >= big * 0.7]
    return _clean(" ".join(t for _, t in sorted(parts, key=lambda x: -x[0])))


def _fix_brackets(s: str) -> str:
    """OCR of right-to-left text mirrors brackets: swap them, tidy spaces, close if open."""
    s = s.translate(str.maketrans("()", ")("))
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    if s.count("(") > s.count(")"):
        s = s.rstrip() + ")"
    s = s.replace(")", ") ").replace("(", " (")
    s = re.sub(r"\s+", " ", s).replace("( ", "(").replace(" )", ")")
    return s.strip(" -")


def _merge(ocr: str, pdf: str) -> str:
    """Use OCR word order, but take the PDF's exact spelling for words whose dot-less
    shape matches (PDF keeps پ/چ/ٹ dots that OCR loses)."""
    from .text_classifier import normalize_arabic, skeleton
    key = lambda w: skeleton(normalize_arabic(w))
    pdf_words = {key(w): w for w in re.findall(r"[؀-ۿ]+", pdf)}
    return re.sub(r"[؀-ۿ]+", lambda m: pdf_words.get(key(m.group(0)), m.group(0)), ocr)


def place_name(page, row, scale, scanned, cfg, mode="final"):
    rect = _title_rect(row, scale, page.rect)
    pdf = "" if scanned else title_from_pdf(page, rect)
    if mode == "pdf":
        return pdf
    ocr = title_from_ocr(page, rect, cfg)
    final = _fix_brackets(_merge(ocr, pdf)) if ocr else _fix_brackets(pdf)
    return f"PDF[{pdf}]  OCR[{ocr}]  =>  {final}" if mode == "both" else final
