"""Checks an installed copy without touching YouTube: python check.py <app folder>"""
import faulthandler
import subprocess
import sys
import tempfile
import threading
from importlib.machinery import SourceFileLoader
from pathlib import Path

faulthandler.dump_traceback_later(150, exit=True)  # if it gets stuck, say where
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


def hear():
    """What poll() does, without starting another timer each time."""
    while not window.events.empty():
        window.hear(*window.events.get())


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
window.events.put(("cancelled", gone, None, gone.cancel))  # comes in late, after its row was cleared
hear()

# each song goes in the folder that was chosen when it was added
here, there = window.folder, Path(tempfile.gettempdir())
window.add("ccccccccccc", "One")
window.folder = there
window.add("ddddddddddd", "Two")
assert window.add("ccccccccccc", "One") and not window.add("ddddddddddd", "Two")
window.refresh()
assert [s.folder for s in window.songs] == [here, there, there]

# without internet a song waits and tries again, and Cancel still works at once
d, song, real = app.downloader, window.songs[0], app.downloader.download
answers = [d.Later(d.OFFLINE, 0), d.Later(d.BREAK, 0), (Path("one.mp3"), False)]


def download(vid, folder, on_progress, cancelled):
    answer = answers.pop(0)
    if isinstance(answer, Exception):
        raise answer
    return answer


d.download = download
window.fetch(song, song.cancel)
kinds = [e[0] for e in list(window.events.queue)]
hear()
assert kinds == ["progress", "later", "later", "done"] and song.state == "done", kinds
answers[:] = [d.Later(d.OFFLINE, 0)] * 99
window.fetch(window.songs[1], window.songs[1].cancel)
assert len(answers) == 99 - app.TRIES and list(window.events.queue)[-1][0] == "failed", "it must give up some time"
hear()
window.songs[1].wait()
song = window.songs[1]
answers[:] = [d.Later(d.OFFLINE, 60)]
thread = threading.Thread(target=window.fetch, args=(song, song.cancel))
thread.start()
while song.note.cget("text") != d.OFFLINE + " Trying again...":
    hear()
song.press()
thread.join(5)
assert not thread.is_alive()
hear()
assert song.state == "cancelled"
old = song.cancel
song.press()  # try again: what the first go still reports doesn't count any more
window.events.put(("progress", song, ("", 0.5), old))
window.events.put(("failed", song, "late", old))
hear()
assert song.state == "waiting"
d.download = real
window.clear()
window.clear()
window.folder = here

# a long playlist: only some songs have a row, and every song gets its turn
for i in range(120):
    assert window.add(f"{i:011d}", f"Song {i}")
window.refresh()
assert len(window.songs) == app.WAITING and window.more.cget("text") == "and 95 more" and not window.add(f"{119:011d}", "again")
done = 0
while waiting := [s for s in window.songs if s.state == "waiting"]:
    window.events.put(("done", waiting[0], (Path(f"{waiting[0].vid}.mp3"), False), waiting[0].cancel))
    hear()
    window.update()
    done += 1
    assert len(window.songs) <= app.ROWS
assert done == 120 and not window.later and len(window.songs) == app.ROWS and window.clear_button.cget("text") == "Clear list"
window.update()
window.songs[0].event_generate("<MouseWheel>", delta=-120)
window.update()
assert window.list._parent_canvas.yview()[0] > 0, "the list must scroll"
window.destroy()

assert d.playlist_id("https://www.youtube.com/playlist?list=PLabc") == "PLabc"
assert d.IN_PLAYLIST.search("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=PLx") and not d.IN_PLAYLIST.search("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=RDx")
for said, word in {"ERROR: [youtube] aaaaaaaaaaa: Sign in to confirm you\u2019re not a bot. Use --cookies": "break", "ERROR: unable to download video data: HTTP Error 403: Forbidden": "refused",
                   "ERROR: [youtube] aaaaaaaaaaa: Private video. Sign in": "private", "ERROR: [youtube] aaaaaaaaaaa: Video unavailable. This video is not available in your country": "blocked",
                   "ERROR: [youtube] aaaaaaaaaaa: Sign in to confirm your age.": "age", "ERROR: [youtube] aaaaaaaaaaa: Video unavailable. This content isn't available, try again later. The current session has been rate-limited by YouTube for up to an hour.": "break",
                   "ERROR: Unable to download API page: HTTP Error 503: Service Unavailable": "break", "ERROR: \r[download] Got error: 446948 bytes read, 446948 more expected": "internet", "ERROR: [youtube] aaaaaaaaaaa: Something new. More": "Something new"}.items():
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
