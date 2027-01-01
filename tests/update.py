"""Checks that an installed copy can refresh yt-dlp by itself: python update.py <app folder>"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import songs


def version():
    return subprocess.run([sys.executable, "-c", "import yt_dlp.version as v; print(v.__version__)"], capture_output=True, text=True).stdout.strip()


stamp, before, began = Path(sys.prefix) / "last-update", version(), time.time()
songs.update_downloader(stamp)
print("yt-dlp", before, "->", version())
assert version() != before and stamp.stat().st_mtime > began - 2
