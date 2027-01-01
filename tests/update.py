"""Checks that an installed copy can refresh yt-dlp by itself, and repair it: python update.py <app folder>"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import songs


def ask(code):
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip()


def version():
    return ask("import yt_dlp.version as v; print(v.__version__)")


stamp, before, began = Path(sys.prefix) / "last-update", version(), time.time()
songs.update_downloader(stamp)
print("yt-dlp", before, "->", version())
assert version() != before and stamp.stat().st_mtime > began - 2

# the power went off during an update: one of its files is as long as it should be, and there's nothing in it
find = "import yt_dlp.extractor.youtube._video as v; print(v.__file__)"
file = Path(ask(find))
file.write_bytes(b"\0" * file.stat().st_size)
assert not ask(find)
began = time.time()
songs.update_downloader(stamp)
assert not ask(find), "an update alone doesn't help: this version is there already"
stamp.unlink()  # a song that didn't work because of it does this
songs.update_downloader(stamp)
assert ask(find) and stamp.exists()
print(f"repaired in {time.time() - began:.1f} s")
