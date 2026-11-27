"""Thin wrapper around EasyOCR (free, local). Loaded lazily on first use."""
import numpy as np

_reader = None


def get_reader(languages):
    global _reader
    if _reader is None:
        try:  # use the Windows certificate store for the one-time model download
            import truststore
            truststore.inject_into_ssl()
        except ImportError:
            pass
        import easyocr
        try:
            _reader = easyocr.Reader(list(languages), gpu=False, verbose=False)
        except Exception:
            # no internet: never try to download, use the models already on this PC
            _reader = easyocr.Reader(list(languages), gpu=False, verbose=False, download_enabled=False)
    return _reader


def read_boxes(languages, pil_image):
    """[(x_center_fraction, text), ...] - x position relative to the image width."""
    w = pil_image.width
    res = get_reader(languages).readtext(np.asarray(pil_image.convert("RGB")), detail=1, paragraph=False)
    return [((min(p[0] for p in box) + max(p[0] for p in box)) / 2 / w, text) for box, text, _ in res]


def read_text(languages, pil_image, max_side=1100) -> str:
    img = pil_image
    if max(img.size) > max_side:
        s = max_side / max(img.size)
        img = img.resize((int(img.width * s), int(img.height * s)))
    res = get_reader(languages).readtext(np.asarray(img.convert("RGB")), detail=0, paragraph=False)
    return " ".join(res)
