"""Build assets/app.ico (emblem, square, multi-size) and assets/logo.png from the logo PNG.
Usage: python tools/make_icon.py "path/to/umoor sehat logo.png" """
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
assets = ROOT / "assets"
assets.mkdir(exist_ok=True)

logo = Image.open(sys.argv[1]).convert("RGBA")
logo.crop(logo.getbbox()).save(assets / "logo.png")          # full logo, trimmed

# emblem = upper part (heart + leaf), without the text underneath
w, h = logo.size
emblem = logo.crop((0, 0, w, int(h * 0.68)))
emblem = emblem.crop(emblem.getbbox())
side = int(max(emblem.size) * 1.06)
square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
square.paste(emblem, ((side - emblem.width) // 2, (side - emblem.height) // 2), emblem)
square = square.resize((256, 256), Image.LANCZOS)
square.save(assets / "icon_preview.png")
square.save(assets / "app.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("created", assets / "app.ico", "and", assets / "logo.png")
