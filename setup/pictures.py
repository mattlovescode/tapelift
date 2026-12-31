"""Makes the setup window's pictures in every size Inno Setup likes: python pictures.py <folder>"""
import sys
from pathlib import Path

from PIL import Image

here, out = Path(__file__).resolve().parent, Path(sys.argv[1])
side, icon = Image.open(here / "side.png").convert("RGB"), Image.open(here.parent / "assets" / "icon.ico")
icon.size = max(icon.info["sizes"])
for percent in 100, 125, 150, 200, 250:
    side.resize((164 * percent // 100, 314 * percent // 100), Image.Resampling.LANCZOS).save(out / f"side-{percent}.bmp")
    small = Image.new("RGB", (55 * percent // 100, 58 * percent // 100), "white")
    mark = icon.convert("RGBA").resize((44 * percent // 100,) * 2, Image.Resampling.LANCZOS)
    small.paste(mark, ((small.width - mark.width) // 2, (small.height - mark.height) // 2), mark)
    small.save(out / f"small-{percent}.bmp")
