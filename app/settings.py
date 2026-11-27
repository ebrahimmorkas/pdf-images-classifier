"""Settings: technical defaults live here (compiled into the package); config.json holds
only the user-facing settings and overrides these defaults key by key."""
import json
from pathlib import Path

DEFAULTS = {
    "images_per_row": 2,
    "render_dpi": 130,
    "ocr_dpi": 220,
    "clip_model": "openai/clip-vit-base-patch16",
    "ocr_languages": ["ar", "en"],
    "ocr_text_on_scanned_pages": True,
    "ocr_text_inside_photos": True,
    "image_min_confidence": 0.45,
    "image_only_min_confidence": 0.8,
    "default_category": "medical",
    "text_min_score": 1.0,
}


def load_config(root: Path) -> dict:
    cfg = dict(DEFAULTS)
    path = Path(root) / "config.json"
    if path.exists():
        cfg.update(json.loads(path.read_text(encoding="utf-8")))
    return cfg
