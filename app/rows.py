"""Detect photos on a rendered page and group them into rows.

Works on pixels, so it handles both digital PDFs and flattened/scanned PDFs, and
it uses what is *visible* on the page (PDF images are often cropped/masked).

Idea: photos are large, near-rectangular regions where almost every pixel is
"busy" (local contrast). Card backgrounds are flat; text has flat space between
strokes. Adjacent photos are split along thin light gaps.
"""
import cv2
import numpy as np


def _local_std(gray, k):
    g = gray.astype(np.float32)
    m = cv2.boxFilter(g, -1, (k, k))
    s = cv2.boxFilter(g * g, -1, (k, k))
    return np.sqrt(np.maximum(s - m * m, 0))


def _split_on_gaps(box, flat_light, axis, min_part):
    """Split box where a run of columns (axis=1) / rows (axis=0) is mostly flat & light."""
    x0, y0, x1, y1 = box
    region = flat_light[y0:y1, x0:x1]
    prof = region.mean(axis=0 if axis == 1 else 1)
    gap = prof > 0.85
    parts, start, n = [], 0, len(prof)
    i = 0
    while i < n:
        if gap[i]:
            j = i
            while j < n and gap[j]:
                j += 1
            if i - start >= min_part:
                parts.append((start, i))
            start = j
            i = j
        else:
            i += 1
    if n - start >= min_part:
        parts.append((start, n))
    if axis == 1:
        return [(x0 + a, y0, x0 + b, y1) for a, b in parts]
    return [(x0, y0 + a, x1, y0 + b) for a, b in parts]


def _trim_flat(box, flat_light, thr=0.6):
    """Shave off edge strips that are mostly flat/light (e.g. a category tag under a photo)."""
    x0, y0, x1, y1 = box
    while y1 - y0 > 10 and flat_light[y1 - 1, x0:x1].mean() > thr:
        y1 -= 1
    while y1 - y0 > 10 and flat_light[y0, x0:x1].mean() > thr:
        y0 += 1
    while x1 - x0 > 10 and flat_light[y0:y1, x1 - 1].mean() > thr:
        x1 -= 1
    while x1 - x0 > 10 and flat_light[y0:y1, x0].mean() > thr:
        x0 += 1
    return (x0, y0, x1, y1)


def detect_photos(rgb: np.ndarray):
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    flat_light = ((_local_std(gray, 3) < 6) & (gray > 200)).astype(np.float32)
    min_w, min_h = w * 0.12, h * 0.08

    # 1) edges; a photo = its border + its content = one connected edge blob
    edges = cv2.Canny(cv2.GaussianBlur(gray, (3, 3), 0), 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(edges, connectivity=8)

    boxes = []
    for i in range(1, n):
        x, y, bw, bh, _ = stats[i]
        if bw < min_w or bh < min_h or bw > w * 0.92 or bh > h * 0.6:
            continue
        # 2) fill the blob's outline and require it to be (almost) a full rectangle
        comp = (labels[y:y + bh, x:x + bw] == i).astype(np.uint8)
        cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filled = np.zeros_like(comp)
        cv2.drawContours(filled, cnts, -1, 1, thickness=cv2.FILLED)
        if filled.mean() < 0.8:
            continue
        # 3) side-by-side photos may touch: split along full-height light, flat gaps
        cand = _split_on_gaps((x, y, x + bw, y + bh), flat_light, 1, int(min_w * 0.6))
        for c in cand:
            cw, ch = c[2] - c[0], c[3] - c[1]
            if cw < min_w or ch < min_h:
                continue
            # reject mostly-empty boxes (title capsules, text panels)
            if flat_light[c[1]:c[3], c[0]:c[2]].mean() > 0.85:
                continue
            boxes.append(tuple(int(v) for v in c))

    # drop boxes contained in another box
    boxes.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    keep = []
    for b in boxes:
        if not any(b[0] >= k[0] - 3 and b[1] >= k[1] - 3 and b[2] <= k[2] + 3 and b[3] <= k[3] + 3 for k in keep):
            keep.append(b)
    return keep


def _split_wide(photos, rgb):
    """Touching photos with no gap merge into one wide box. If a box is ~k times the
    typical photo width on this page, cut it at the strongest vertical edges."""
    if len(photos) < 2:
        return photos
    med = float(np.median([p[2] - p[0] for p in photos]))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3))
    out = []
    for p in photos:
        x0, y0, x1, y1 = p
        k = int(round((x1 - x0) / med))
        if k < 2:
            out.append(p)
            continue
        col_strength = gx[y0:y1, x0:x1].mean(axis=0)
        cuts, step = [x0], (x1 - x0) / k
        for j in range(1, k):
            c = int(j * step)
            lo, hi = max(1, c - int(step * 0.15)), min(x1 - x0 - 1, c + int(step * 0.15))
            cuts.append(x0 + lo + int(np.argmax(col_strength[lo:hi])))
        cuts.append(x1)
        out.extend((cuts[j], y0, cuts[j + 1], y1) for j in range(k))
    return out


def detect_rows(rgb: np.ndarray, images_per_row: int):
    """Return rows top-to-bottom: {'photos': [...], 'bbox': ..., 'text_bbox': ...} in pixel coords."""
    h, w = rgb.shape[:2]
    photos = _split_wide(detect_photos(rgb), rgb)
    photos.sort(key=lambda b: (b[1] + b[3]) / 2)

    # group photos whose vertical extents overlap substantially
    bands = []
    for b in photos:
        for band in bands:
            by0, by1 = band["y0"], band["y1"]
            ov = min(by1, b[3]) - max(by0, b[1])
            if ov > 0.5 * min(by1 - by0, b[3] - b[1]):
                band["photos"].append(b)
                band["y0"], band["y1"] = min(by0, b[1]), max(by1, b[3])
                break
        else:
            bands.append({"photos": [b], "y0": b[1], "y1": b[3]})

    # if a band holds more photos than expected (e.g. 2 rows side-by-side), keep them
    # together but in reading order; the caller reports the mismatch.
    rows = []
    for i, band in enumerate(bands):
        ps = sorted(band["photos"], key=lambda b: b[0])       # left-to-right, as seen on the page
        px0 = min(p[0] for p in ps)
        px1 = max(p[2] for p in ps)
        # vertical extent of the row: halfway to neighbouring bands (title sits above/beside text)
        top = band["y0"] if i == 0 else (bands[i - 1]["y1"] + band["y0"]) // 2
        bot = band["y1"] if i == len(bands) - 1 else (band["y1"] + bands[i + 1]["y0"]) // 2
        pad = int(h * 0.02)
        top = max(0, top - (pad if i == 0 else 0))
        bot = min(h, bot + (pad if i == len(bands) - 1 else 0))
        # text lives on the wider side not covered by photos
        left_w, right_w = px0, w - px1
        if right_w >= left_w:
            text_bbox = (px1, top, w, bot)
        else:
            text_bbox = (0, top, px0, bot)
        rows.append({"photos": ps, "bbox": (0, top, w, bot), "text_bbox": tuple(int(v) for v in text_bbox)})
    return rows
