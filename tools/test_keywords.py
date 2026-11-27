"""Quick keyword check:  python tools/test_keywords.py "some text" "more text" ..."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from app.text_classifier import TextClassifier  # noqa: E402

tc = TextClassifier(ROOT / "keywords.json")
samples = sys.argv[1:] or [
    '"واذا مرضت فهو يشفين" نا جه كارڈ',
    "كلكته ما محل الشفاء قائم كرواما ايو",
    "Mahal Us Shifa camp",
    "mahal-us-shifa",
    "ﳏﻞ اﻟﺸﻔﺎء",
]
for s in samples:
    r = tc.classify(s)
    print(f"{s!r} -> {r['label']}  {[m for c, ms in r['matches'].items() for m in ms]}")
