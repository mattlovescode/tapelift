"""Checks the parts that come with the app, and what gets said about a problem: python parts.py <app folder>"""
import faulthandler
import http.server
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

faulthandler.dump_traceback_later(150, exit=True)  # if it gets stuck, say where
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))

import deno
import imageio_ffmpeg
import yt_dlp
from mutagen.mp3 import MP3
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
                  "ERROR: [youtube] aaaaaaaaaaa: Something new. More": "odd", "ERROR: [youtube] a: Failed to extract any player response; please report this issue on https://github.com": "changed",
                  "ERROR: unable to download video data: <urlopen error [SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1028)>": "offline",
                  "ERROR: [youtube] a: Unable to download API page: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate": "blocked",
                  "ERROR: [youtube] a: Unable to download API page: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate is not yet valid (_ssl.c:1028)": "clock",
                  "ERROR: [youtube] a: Unable to download API page: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1028)": "clock",
                  "ERROR: Postprocessing: ffprobe and ffmpeg not found. Please install or provide the path using --ffmpeg-location": "part",
                  "ERROR: HTTPSConnection(host='www.youtube.com', port=443): Failed to establish a new connection: [WinError 10051] Ein Socketvorgang bezog sich auf ein nicht verfuegbares Netzwerk": "offline",
                  "ERROR: Failed to establish a new connection: [WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions": "blocked",
                  "ERROR: ('Unable to connect to proxy', OSError('Tunnel connection failed: 403 Forbidden'))": "blocked", "ERROR: ('Unable to connect to proxy', NewConnectionError('refused'))": "offline",
                  "ERROR: [youtube] a: Video unavailable. This video is restricted. Please check the Google Workspace administrator and/or the network administrator restrictions.": "network",
                  "ERROR: [youtube] a: The following content is not available on this app.. Watch on the latest version of YouTube.": "changed", "ERROR: [youtube] a: The page needs to be reloaded.": "changed",
                  "ERROR: [youtube] a: This video is only available to Music Premium members": "premium", "ERROR: [youtube] a: Join this channel to get access to members-only content, Premium Members": "members",
                  "ERROR: [youtube] a: This live event has ended.": "soon", "ERROR: [youtube] a: Premiere will begin shortly": "soon", "ERROR: [youtube] a: Premieres in 2 hours": "soon", "ERROR: [youtube] a: We're processing this video. Check back later.": "soon", "ERROR: [youtube] a: Video unavailable. This video has been removed by the uploader": "gone"}.items():
    problem = d.what_happened(said)
    assert problem.key == key and str(problem) == d.TEXTS[key] and isinstance(problem, d.Later) == (key in d.WAITS), (said, problem.key)
# yt-dlp goes on without an answer it needed, and the real reason is only in a warning
log = d.Log()
log.warnings = ["[youtube] a: some token is missing", "[youtube] a: Unable to download webpage: HTTP Error 429: Too Many Requests (caused by <HTTPError 429: Too Many Requests>)"]
assert d.the_cause("ERROR: [youtube] a: Failed to extract any player response", log).key == "break" and d.the_cause("ERROR: [youtube] a: Private video", log).key == "private"
log.warnings = ["[youtube] a: Unable to download webpage: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1032) (caused by CertificateVerifyError('certificate has expired'))"]
assert d.the_cause("ERROR: [youtube] a: Failed to extract any player response", log).key == "clock"
log.warnings = ["[youtube] a: No supported JavaScript runtime could be found"]
assert d.the_cause("ERROR: [youtube] a: Requested format is not available", log).key == "part" and d.the_cause("ERROR: [youtube] a: Requested format is not available", d.Log()).key == "changed"

# a school's filter: yt-dlp takes this computer's own certificates too
from yt_dlp.networking import _helper
loaded = []
d.trust_this_computer(), d.trust_this_computer()
_helper.ssl_load_certs(types.SimpleNamespace(load_default_certs=lambda *a: loaded.append("ours"), load_verify_locations=lambda *a, **k: loaded.append("theirs")))
assert loaded.count("ours") == 1 and "theirs" in loaded, loaded
assert _helper.make_ssl_context().verify_mode == ssl.CERT_REQUIRED

# an antivirus took a part away
real = imageio_ffmpeg.get_ffmpeg_exe, deno.find_deno_bin
def gone(): raise RuntimeError("No ffmpeg exe could be found.")
def away(): raise FileNotFoundError("deno")
imageio_ffmpeg.get_ffmpeg_exe, deno.find_deno_bin = gone, real[1]
try:
    d.base_options(d.Log())
    raise AssertionError("it should say that a part is missing")
except d.DownloadError as problem:
    assert problem.key == "part"
imageio_ffmpeg.get_ffmpeg_exe, deno.find_deno_bin = real[0], away
assert d.base_options(d.Log())["js_runtimes"] == {}, "most songs still work without Deno"
imageio_ffmpeg.get_ffmpeg_exe, deno.find_deno_bin = real
print("music folder:", d.MUSIC)

print(subprocess.run([deno.find_deno_bin(), "--version"], check=True, capture_output=True, text=True).stdout.split("\n")[0])

with tempfile.TemporaryDirectory() as tmp:
    tone = Path(tmp) / "tone.wav"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", str(tone)], check=True)
    with yt_dlp.YoutubeDL({"ffmpeg_location": ffmpeg, "quiet": True}) as ydl:
        FFmpegExtractAudioPP(ydl, preferredcodec="mp3", preferredquality="0").run({"filepath": str(tone), "ext": "wav"})
    mp3 = tone.with_suffix(".mp3")
    assert mp3.stat().st_size > 1000

    # download() with a pretend yt-dlp
    class Pretend:
        says, goes = [], 0
        def __init__(self, options): self.options = Pretend.asked = options
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def extract_info(self, link, download): return {"title": "A song", "channel": "Somebody - Topic", "duration": 2}
        def prepare_filename(self, info): return "A song.webm"

        def process_ie_result(self, info, download):
            Pretend.goes += 1
            home = Path(self.options["paths"]["home"])
            assert not any(home.iterdir()), "half a file from the go before: this one can be another format, and yt-dlp would put the two together"
            if Pretend.says:
                (home / "A song.webm.part").write_bytes(b"half")
                raise yt_dlp.utils.DownloadError(Pretend.says.pop(0))
            shutil.copy(mp3, home / "A song.mp3")

    def get(says, folder):
        Pretend.says, Pretend.goes = list(says), 0
        try:
            return d.download("aaaaaaaaaaa", folder)
        except d.DownloadError as problem:
            return problem.key

    theirs, yt_dlp.YoutubeDL, real_time = yt_dlp.YoutubeDL, Pretend, d.time
    d.time = types.SimpleNamespace(sleep=lambda s: None, time=time.time)
    folder, refused = Path(tmp) / "Songs", "ERROR: unable to download video data: HTTP Error 403: Forbidden"
    folder.mkdir()
    if os.name == "nt":
        subprocess.run(["icacls", str(folder), "/grant", "*S-1-1-0:(OI)(CI)RX"], check=True, capture_output=True)  # a folder the whole family may use
    path, had = get([refused] * 2, folder)
    assert path == folder / "A song.mp3" and not had and Pretend.goes == 3, "YouTube refuses the music now and then, and it's tried again"
    if os.name == "nt":
        (folder / "by hand.txt").write_text("x")
        rights = [subprocess.run(["icacls", str(f)], capture_output=True, text=True).stdout.replace(str(f), "").split("\n\n")[0].split() for f in (path, folder / "by hand.txt")]
        assert rights[0] == rights[1], "others on this PC can open it too"
    assert get([refused] * 3, folder) == "refused" and get(["ERROR: Something new"], folder) == "odd" and Pretend.goes == 1
    usage, shutil.disk_usage = shutil.disk_usage, lambda p: types.SimpleNamespace(free=0)
    assert get(["ERROR: Postprocessing: Conversion failed!"], folder) == "full"
    shutil.disk_usage = usage
    assert get(["ERROR: Postprocessing: Conversion failed!"] * 2, folder) == "unmade"
    for other in folder.glob("*.mp3"): other.unlink()
    assert get(["ERROR: Postprocessing: Conversion failed!"], folder)[0] == folder / "A song.mp3" and not Pretend.asked["writethumbnail"], "where the picture should be there's some filter's own page: the song goes without"
    (Path(tmp) / "a file").write_text("x")
    assert get([], Path(tmp) / "a file" / "x") in d.FOLDER and Pretend.goes == 0, "looks at the folder before it downloads anything"

    # a song that comes in pieces, with the real yt-dlp and a small server in here
    pieces, place = Path(tmp) / "pieces", Path(tmp) / "temp"
    pieces.mkdir(), place.mkdir()
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=duration=12", "-c:a", "aac", "-f", "hls", "-hls_time", "2", "-hls_list_size", "0", str(pieces / "a.m3u8")], check=True)

    class Site(http.server.SimpleHTTPRequestHandler):
        says = []  # what it says when it's asked for the fourth piece, again and again. 0: it hangs up
        def __init__(self, *a): super().__init__(*a, directory=pieces)
        def log_message(self, *a): pass

        def do_GET(self):
            if self.path != "/a3.ts" or not Site.says:
                super().do_GET()
            elif (answer := Site.says.pop(0)):
                self.send_error(answer)
            else:
                self.close_connection = True

    site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()

    class InPieces(theirs):
        called, asked = "In pieces", 0

        def extract_info(self, link, download):
            InPieces.asked += 1
            return self.process_ie_result({"id": "a", "title": InPieces.called, "extractor": "youtube", "extractor_key": "Youtube", "webpage_url": link, "formats": [
                {"format_id": "1", "url": f"http://127.0.0.1:{site.server_port}/a.m3u8", "ext": "mp4", "acodec": "aac", "vcodec": "none", "protocol": "m3u8_native"}]}, download=False)

    yt_dlp.YoutubeDL, tempfile.tempdir = InPieces, str(place)
    assert MP3(d.download("aaaaaaaaaab", folder)[0]).info.length > 11.5
    Site.says = [0] * 9
    try:
        d.download("aaaaaaaaaac", folder)
        raise AssertionError("it was saved with a hole in it")
    except d.Later as problem:
        assert problem.key == "offline", problem.raw
    Site.says = [403] * 8  # twice four times, and then it has it
    assert MP3(d.download("aaaaaaaaaae", folder)[0]).info.length > 11.5 and not Site.says
    Site.says = [404] * 99  # YouTube itself doesn't have this piece any more: better without it than never
    assert 8 < MP3(d.download("aaaaaaaaaaf", folder)[0]).info.length < 11.5 and len(Site.says) == 99 - 12
    Site.says, half = [], threading.Event()
    try:
        d.download("aaaaaaaaaad", folder, lambda kind, value: kind == "downloading" and value > 0.4 and half.set(), half.is_set)
        raise AssertionError("it should have stopped")
    except d.Cancelled:
        pass
    assert not list(place.iterdir()) and len(list(folder.glob("In pieces*"))) == 3, f"nothing is left behind: {[*place.rglob('*')]}"

    # a song that's there already is found by its title, and YouTube isn't asked: it only answers about 300 times an hour
    for InPieces.called in "In pieces", 'What? "AC/DC" *live* <1/2> | 100% : Nr. 1...', ".hidden", "\u591c\u660e\u3051\u306e\u30d0\u30b9\u505c " * 30, "%(id)s":
        first, had = d.download("aaaaaaaaaag", folder, title="Another name")
        asked = InPieces.asked
        assert not had and d.download("aaaaaaaaaag", folder, title=InPieces.called) == (first, True) and InPieces.asked == asked, first
        assert d.download("aaaaaaaaaah", folder, title=InPieces.called)[0] != first and InPieces.asked == asked + 1, "another song with the same title"
    yt_dlp.YoutubeDL, tempfile.tempdir, d.time = theirs, None, real_time

    if os.name == "nt":  # an antivirus looks into the new file for a moment
        held = open(mp3, "rb")
        threading.Timer(0.5, held.close).start()
        worked = []
        job = threading.Thread(target=lambda: (os.replace(mp3, mp3.with_name("other.mp3")), worked.append(1)))
        job.start(), job.join()
        assert worked
print("the parts: all good")
