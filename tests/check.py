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
app.App.work = lambda self: None  # nobody takes songs from the queue, so nothing is downloaded
window = app.App()
window.update()
assert window.winfo_width() > 100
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
assert window.clear_button.cget("text") == "Cancel all"
window.clear()
assert [s.state for s in window.songs] == ["cancelled"] * 2 and window.clear_button.cget("text") == "Clear list"
gone = window.songs[0]
window.clear()
assert not window.songs
window.events.put(("cancelled", gone, None))  # comes in late, after its row was cleared
window.poll()

# a long playlist: only some songs have a row, and every song gets its turn
for i in range(200):
    assert window.add(f"{i:011d}", f"Song {i}")
window.refresh()
assert len(window.songs) == 25 and window.more.cget("text") == "and 175 more" and not window.add(f"{199:011d}", "again")
done = 0
while waiting := [s for s in window.songs if s.state == "waiting"]:
    window.events.put(("done", waiting[0], (Path(f"{waiting[0].vid}.mp3"), False)))
    window.poll()
    done += 1
    assert len(window.songs) <= 125
assert done == 200 and not window.later and len(window.songs) == 100 and window.clear_button.cget("text") == "Clear list"
window.destroy()

d = app.downloader
assert d.playlist_id("https://www.youtube.com/playlist?list=PLabc") == "PLabc"
assert d.IN_PLAYLIST.search("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=PLx") and not d.IN_PLAYLIST.search("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=RDx")
for said, word in {"ERROR: [youtube] aaaaaaaaaaa: Sign in to confirm you\u2019re not a bot. Use --cookies": "break", "ERROR: unable to download video data: HTTP Error 403: Forbidden": "refused",
                   "ERROR: [youtube] aaaaaaaaaaa: Private video. Sign in": "private", "ERROR: [youtube] aaaaaaaaaaa: Video unavailable. This video is not available in your country": "blocked",
                   "ERROR: [youtube] aaaaaaaaaaa: Sign in to confirm your age.": "age", "ERROR: [youtube] aaaaaaaaaaa: Something new. More": "Something new"}.items():
    assert word in d.friendly(said), (said, d.friendly(said))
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
