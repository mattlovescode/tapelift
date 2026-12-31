"""Checks an installed copy without touching YouTube: python check.py <app folder>"""
import subprocess
import sys
import tempfile
from importlib.machinery import SourceFileLoader
from pathlib import Path

APP = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(APP))

import deno
import imageio_ffmpeg
import yt_dlp
from yt_dlp.postprocessor import FFmpegExtractAudioPP

app = SourceFileLoader("ytapp", str(APP / "app.pyw")).load_module()
window = app.App()
window.update()
assert window.winfo_width() > 100
window.jobs = app.queue.Queue()  # nobody takes songs from this one, so nothing is downloaded
for link in "https://youtu.be/aaaaaaaaaaa?si=x", "https://www.youtube.com/watch?v=bbbbbbbbbbb&list=RDx", "https://youtu.be/aaaaaaaaaaa", "hello":
    window.link.delete(0, "end")
    window.link.insert(0, link)
    window.start()
    window.update()
assert [s.vid for s in window.songs] == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
window.songs[0].press()
assert window.songs[0].state == "cancelled"
window.songs[0].press()
first, second, again = (window.jobs.get() for _ in range(3))
assert first[1].is_set() and not again[1].is_set(), "a cancelled go must stay cancelled"
window.songs[1].stop()
window.clear()
assert len(window.songs) == 1
assert app.downloader.playlist_id("https://www.youtube.com/playlist?list=PLabc") == "PLabc"
window.destroy()
print("window ok, music folder:", app.downloader.MUSIC)

print(subprocess.run([deno.find_deno_bin(), "--version"], check=True, capture_output=True, text=True).stdout.split("\n")[0])

with tempfile.TemporaryDirectory() as tmp:
    tone = Path(tmp) / "tone.wav"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", str(tone)], check=True)
    with yt_dlp.YoutubeDL({"ffmpeg_location": ffmpeg, "quiet": True}) as ydl:
        FFmpegExtractAudioPP(ydl, preferredcodec="mp3", preferredquality="0").run({"filepath": str(tone), "ext": "wav"})
    assert tone.with_suffix(".mp3").stat().st_size > 1000
print("mp3 ok")
