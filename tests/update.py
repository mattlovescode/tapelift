"""Checks that an installed copy can refresh yt-dlp by itself: python update.py <app folder>"""
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

APP = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(APP))
app = SourceFileLoader("ytapp", str(APP / "app.pyw")).load_module()


def version():
    return subprocess.run([sys.executable, "-c", "import yt_dlp.version as v; print(v.__version__)"], capture_output=True, text=True).stdout.strip()


before = version()
app.STAMP.unlink(missing_ok=True)
app.update_downloader()
print("yt-dlp", before, "->", version())
assert version() != before and app.STAMP.exists()
