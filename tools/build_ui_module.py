"""Packaging helper: embed static/index.html (compressed) into a Python module.
Usage: python tools/build_ui_module.py static/index.html out/_ui.py"""
import base64
import sys
import zlib
from pathlib import Path

html = Path(sys.argv[1]).read_bytes()
data = base64.b64encode(zlib.compress(html, 9)).decode()
Path(sys.argv[2]).write_text(
    "import base64 as _b, zlib as _z\n"
    f"_D = {data!r}\n"
    "def page():\n"
    "    return _z.decompress(_b.b64decode(_D)).decode('utf-8')\n",
    encoding="utf-8",
)
