"""Checks the parts that come with the app, and what gets said about a problem: python parts.py <app folder>"""
import faulthandler
import subprocess
import sys
import tempfile
from pathlib import Path

faulthandler.dump_traceback_later(100, exit=True)  # if it gets stuck, say where
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))

import deno
import imageio_ffmpeg
import yt_dlp
from yt_dlp.postprocessor import FFmpegExtractAudioPP

import downloader as d

ids = {"https://youtu.be/aaaaaaaaaaa?si=x": "aaaaaaaaaaa", "https://www.youtube.com/watch?v=bbbbbbbbbbb&list=RDx": "bbbbbbbbbbb", "youtube.com/shorts/ccccccccccc": "ccccccccccc",
       "https://music.youtube.com/watch?si=1&v=ddddddddddd": "ddddddddddd", "https://m.youtube.com/live/eeeeeeeeeee?feature=share": "eeeeeeeeeee", "hello": None, "https://youtu.be/short": None}
for link, vid in ids.items():
    assert d.video_id(link) == vid, link
assert d.playlist_id("https://www.youtube.com/playlist?list=PLabc") == "PLabc" and not d.playlist_id("https://www.youtube.com/playlist?list=WL")
assert d.IN_PLAYLIST.search("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=PLx") and not d.IN_PLAYLIST.search("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=RDx")
for said, key in {"ERROR: [youtube] aaaaaaaaaaa: Sign in to confirm you\u2019re not a bot. Use --cookies": "break", "ERROR: unable to download video data: HTTP Error 403: Forbidden": "refused",
                  "ERROR: [youtube] aaaaaaaaaaa: Private video. Sign in": "private", "ERROR: [youtube] aaaaaaaaaaa: Video unavailable. This video is not available in your country": "country",
                  "ERROR: [youtube] aaaaaaaaaaa: Sign in to confirm your age.": "age", "ERROR: [youtube] aaaaaaaaaaa: Video unavailable. This content isn't available, try again later. The current session has been rate-limited by YouTube for up to an hour.": "break",
                  "ERROR: Unable to download API page: HTTP Error 503: Service Unavailable": "break", "ERROR: \r[download] Got error: 446948 bytes read, 446948 more expected": "offline",
                  "ERROR: [youtube] aaaaaaaaaaa: Something new. More": "odd"}.items():
    problem = d.what_happened(said)
    assert problem.key == key and str(problem) == d.TEXTS[key] and isinstance(problem, d.Later) == (key in d.WAITS), (said, problem.key)
print("music folder:", d.MUSIC)

print(subprocess.run([deno.find_deno_bin(), "--version"], check=True, capture_output=True, text=True).stdout.split("\n")[0])

with tempfile.TemporaryDirectory() as tmp:
    tone = Path(tmp) / "tone.wav"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", str(tone)], check=True)
    with yt_dlp.YoutubeDL({"ffmpeg_location": ffmpeg, "quiet": True}) as ydl:
        FFmpegExtractAudioPP(ydl, preferredcodec="mp3", preferredquality="0").run({"filepath": str(tone), "ext": "wav"})
    assert tone.with_suffix(".mp3").stat().st_size > 1000
print("the parts: all good")
