"""Row-by-row PDF processing.

Only one page image and one row's crops are in memory at any time. After each
row's result is yielded, that row's crops are deleted and garbage-collected
before the next row starts. The ML models themselves are loaded once and reused
(re-loading them for every row would be far slower and use more resources).

Evidence used per image, strongest first:
  1. category tag printed under the photo (e.g. 'الطب', 'الرياضة')
  2. the activity recognised from the row's description (its official category)
  3. text written inside the photo (banners, posters)
  4. keywords in the row's text
  5. the image model (CLIP)
"""
import base64
import gc
import io

import numpy as np
import pymupdf
from PIL import Image

from .activities import ActivityMatcher
from .image_classifier import ImageClassifier
from .jamaats import JamaatMatcher
from .ocr import read_text
from .places import place_name
from .rows import detect_rows
from .text_classifier import TextClassifier

UNINFORMATIVE = "uninformative"


def _thumb_b64(img: Image.Image, max_side=260) -> str:
    t = img.copy()
    t.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    t.convert("RGB").save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


class Pipeline:
    def __init__(self, root, config):
        self.cfg = config
        self.text_clf = TextClassifier(root / "keywords.json")
        self.img_clf = ImageClassifier(config["clip_model"])
        self.jamaats = JamaatMatcher(root / "jamaats.json")
        self.activities = ActivityMatcher(root / "activities.json")

    def name(self, cat):
        c = self.text_clf.categories
        return c[cat]["english"] if cat in c else str(cat)

    # ------------------------------------------------------------------ text helpers
    def _region_text(self, page, rect_pt, scanned, ocr_dpi, max_side):
        """Text inside a page region: PDF text layer for digital pages, OCR for scanned ones."""
        if not scanned:
            txt = page.get_text("text", clip=rect_pt).strip()
            if len(txt) >= 2:
                return txt, "pdf"
        if not self.cfg["ocr_text_on_scanned_pages"]:
            return "", "none"
        pix = page.get_pixmap(dpi=ocr_dpi, clip=rect_pt)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        txt = read_text(self.cfg["ocr_languages"], img, max_side=max_side)
        del pix, img
        return txt, "ocr"

    def _photo_tags(self, page, photos, scale, scanned):
        """Find category tags printed on/under the bottom edge of the photos and assign
        each one to the photo it sits under - or to both photos when it is centred on
        the junction between them. Returns a list (one entry per photo) of category|None."""
        ph = max(p[3] - p[1] for p in photos)
        sx0, sx1 = min(p[0] for p in photos), max(p[2] for p in photos)
        sy0 = min(p[3] for p in photos) - 0.16 * ph
        sy1 = max(p[3] for p in photos) + 0.10 * ph
        strip = pymupdf.Rect(sx0 / scale, sy0 / scale, sx1 / scale, sy1 / scale) & page.rect
        found = []                                   # (x in page pixels, category)
        if not scanned:
            # Arabic words often come out as fragments: merge neighbours on the same line
            words = sorted(page.get_text("words", clip=strip), key=lambda w: (round(w[3]), w[0]))
            groups = []
            for w in words:
                g = groups[-1] if groups else None
                if g and abs(g["y"] - w[3]) < 3 and w[0] - g["x1"] < 4:
                    g["parts"].append(w)
                    g["x1"] = max(g["x1"], w[2])
                else:
                    groups.append({"y": w[3], "x1": w[2], "parts": [w]})
            for g in groups:
                rtl = "".join(p[4] for p in sorted(g["parts"], key=lambda p: -p[0]))
                ltr = "".join(p[4] for p in g["parts"])
                cat = self.text_clf.classify_tag(rtl) or self.text_clf.classify_tag(ltr)
                if cat:
                    xs = [p[0] for p in g["parts"]] + [p[2] for p in g["parts"]]
                    found.append(((min(xs) + max(xs)) / 2 * scale, cat))
        elif self.cfg["ocr_text_on_scanned_pages"]:
            from .ocr import read_boxes
            pix = page.get_pixmap(dpi=300, clip=strip)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            for xf, text in read_boxes(self.cfg["ocr_languages"], img):
                cat = self.text_clf.classify_tag(text)
                if cat:
                    found.append((strip.x0 * scale + xf * strip.width * scale, cat))
            del pix, img

        tags = [None] * len(photos)
        for x, cat in found:
            for i, p in enumerate(photos):
                pw = p[2] - p[0]
                near_left = i > 0 and abs(x - p[0]) < 0.2 * pw
                near_right = i < len(photos) - 1 and abs(x - p[2]) < 0.2 * pw
                if p[0] <= x <= p[2] or near_left or near_right:
                    tags[i] = tags[i] or cat
        return tags

    # ------------------------------------------------------------------ decision
    def _decide_image(self, tag, activity, clip_res, photo_txt_res, row_txt_res):
        name = self.name
        clip_label, clip_conf = clip_res["label"], clip_res["confidence"]
        img_ok = clip_label != UNINFORMATIVE and clip_conf >= self.cfg["image_min_confidence"]
        min_s = self.cfg["text_min_score"]
        text_cats = [c for c, s in row_txt_res["scores"].items() if s >= min_s]
        row_label = row_txt_res["label"] if row_txt_res["top_score"] >= min_s else None

        if tag:
            return tag, "tag", f"Tag under the photo says {name(tag)}"
        if activity["sure"]:
            return activity["category"], "activity", \
                f"The activity '{activity['name']}' belongs to {name(activity['category'])}"
        if photo_txt_res["label"]:
            return photo_txt_res["label"], "text_in_photo", \
                f"Text written inside the photo says {name(photo_txt_res['label'])}"
        if len(text_cats) > 1 and img_ok and clip_label in text_cats:
            return clip_label, "agree", \
                f"Text mentions {' and '.join(name(c) for c in text_cats)}; image matches {name(clip_label)}"
        if row_label:
            if img_ok and clip_label == row_label:
                return row_label, "agree", "Image and text agree"
            if not img_ok:
                return row_label, "text", "Image alone is not conclusive - decided by the row text"
            return row_label, "corrected", \
                f"The photo looked like {name(clip_label)}, but the text says {name(row_label)} - corrected to {name(row_label)}"
        if img_ok and clip_conf >= self.cfg["image_only_min_confidence"]:
            return clip_label, "image", \
                f"No keywords in text - decided from the photo only ({clip_conf:.0%} sure, please verify)"
        hint = f" (photo looks most like {name(clip_label)}, {clip_conf:.0%})" if clip_label != UNINFORMATIVE else ""
        default = self.cfg.get("default_category")
        if default:
            return default, "default", \
                f"No clear evidence - general Umoor al-Sehhat activity, counted as {name(default)}" + hint
        return None, "uncertain", "Neither image nor text is conclusive" + hint

    # ------------------------------------------------------------------ main
    def process(self, pdf_path, images_per_row):
        doc = pymupdf.open(pdf_path)          # lazy: pages are read from disk on demand
        dpi = self.cfg["render_dpi"]
        scale = dpi / 72.0
        yield {"type": "start", "pages": doc.page_count, "images_per_row": images_per_row}
        row_no = 0
        try:
            for pno in range(doc.page_count):
                page = doc[pno]
                scanned = len(page.get_text("text").strip()) < 15
                pix = page.get_pixmap(dpi=dpi)
                page_img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                del pix
                rows = detect_rows(np.asarray(page_img), images_per_row)
                yield {"type": "page", "page": pno + 1, "rows": len(rows), "scanned": scanned}

                for row in rows:
                    row_no += 1
                    yield self._process_row(row_no, pno + 1, page, row, scale, page_img, scanned, images_per_row)
                    gc.collect()               # free this row's resources before the next row

                del page_img, rows
                gc.collect()
        finally:
            doc.close()
        yield {"type": "done", "rows": row_no}

    def _process_row(self, row_no, page_no, page, row, scale, page_img, scanned, n):
        x0, y0, x1, y1 = row["bbox"]
        row_rect = pymupdf.Rect(x0 / scale, y0 / scale, x1 / scale, y1 / scale) & page.rect
        text, text_src = self._region_text(page, row_rect, scanned, self.cfg["ocr_dpi"], 2200)
        txt_res = self.text_clf.classify(text)
        activity = self.activities.match(text)
        min_s = self.cfg["text_min_score"]
        text_is_clear = sum(1 for s in txt_res["scores"].values() if s >= min_s) == 1

        images = []
        tags = self._photo_tags(page, row["photos"], scale, scanned) if row["photos"] else []
        for i, box in enumerate(row["photos"]):
            tag = tags[i]
            crop = page_img.crop(box)
            clip_res = self.img_clf.classify(crop)
            photo_text = ""
            # OCR inside the photo only when needed (it is the slowest step)
            if self.cfg["ocr_text_inside_photos"] and not tag \
                    and not activity["sure"] and not text_is_clear:
                photo_text = read_text(self.cfg["ocr_languages"], crop, max_side=900)
            ptxt_res = self.text_clf.classify(photo_text)
            final, how, reason = self._decide_image(tag, activity, clip_res, ptxt_res, txt_res)
            images.append({
                "index": i + 1,
                "thumb": _thumb_b64(crop),
                "tag": tag,
                "image_model": clip_res,
                "photo_text_matches": {c: m for c, m in ptxt_res["matches"].items() if m},
                "final": final, "how": how, "reason": reason,
            })
            del crop

        labels = sorted({im["final"] for im in images if im["final"]})
        if len(labels) == 1:
            row_labels, row_reason = labels, "All images point to the same category"
        elif len(labels) > 1:
            row_labels, row_reason = labels, "Mixed row - the images belong to different categories"
        elif txt_res["label"] and txt_res["top_score"] >= self.cfg["text_min_score"]:
            row_labels, row_reason = [txt_res["label"]], "Decided by keywords in the row text"
        else:
            row_labels, row_reason = [], "Not enough evidence - please check manually"

        try:
            place = place_name(page, row, scale, scanned, self.cfg)
        except Exception:  # never lose a row because the title could not be read
            place = ""
        jamaat = self.jamaats.match(place)   # Arabic title -> official English Jamaat name

        warnings = []
        if len(row["photos"]) != n:
            warnings.append(f"Expected {n} images in this row but found {len(row['photos'])}")
        return {
            "type": "row", "row": row_no, "page": page_no, "place": place, "jamaat": jamaat,
            "activity": activity,
            "text": text, "text_source": text_src,
            "text_matches": {c: m for c, m in txt_res["matches"].items() if m},
            "text_label": txt_res["label"],
            "images": images,
            "final": row_labels, "final_reason": row_reason,
            "warnings": warnings,
        }
