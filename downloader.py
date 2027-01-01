"""Turns YouTube links into tagged MP3s."""
import glob
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import deno
import imageio_ffmpeg

VIDEO_ID = re.compile(
    r"(?:youtu\.be/|youtube(?:kids|-nocookie)?\.com/"
    r"(?:watch/?\?(?:[^\s#]*?&)??v=|(?:watch|shorts|live|embed|v|e)/))(?!videoseries|live_stream)([\w-]{11})(?:(?![\w-])|(?=https?://))", re.I | re.A
)
# Nobody else can see Watch later (WL), Liked videos (LL), Liked Music (LM) and mixes (RD...). YouTube Music's own lists (RDCLAK...) are for everybody.
PLAYLIST_ID = re.compile(r"youtube(?:-nocookie)?\.com/(?:playlist\?(?:[^\s#]*?&)??|watch\?|embed/(?:videoseries)?\?(?:[^\s#]*?&)??)list=(?!(?:WL|LL|LM)(?![\w-])|RD(?!CLAK))([\w-]+)", re.I | re.A)
ALBUM = re.compile(r"music\.youtube\.com/browse/(MPREb_[\w-]+)", re.I | re.A)  # what the address bar says when an album is open
IN_PLAYLIST = re.compile(r"[?&]list=(?!RD(?!CLAK)|(?:WL|LL|LM)(?![\w-]))([\w-]+)")  # a song opened from a real playlist, not from a mix
LINK = re.compile(f"{VIDEO_ID.pattern}|{PLAYLIST_ID.pattern}|{ALBUM.pattern}", re.I | re.A)
WHOLE_LINK = re.compile(r"(?:https?://)?(?<![\w.-])[\w.-]*(?:youtu\.be|youtube\.com|youtube-nocookie\.com|youtubekids\.com)(?![\w.-])\S*", re.I)
PLAYLIST_MAX = 5000  # as many as YouTube lets people put in one. "All videos" of a channel can be more
saving = threading.Lock()  # two songs with the same name can finish at the same time


def music_folder():
    """The real Music folder, which can be moved (OneDrive) or have a translated name."""
    try:
        if sys.platform == "win32":
            import winreg
            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as shell:
                found = os.path.expandvars(winreg.QueryValueEx(shell, "My Music")[0])
        elif sys.platform == "darwin":
            found = ""
        else:
            found = subprocess.run(["xdg-user-dir", "MUSIC"], capture_output=True, text=True).stdout.strip()
        if found and Path(found).is_absolute() and Path(found) != Path.home():
            return Path(found)
    except OSError:
        pass
    return Path.home() / "Music"


MUSIC = music_folder()


# Every problem there can be, and what to say about it.
TEXTS = {
    "offline": "Can't reach YouTube. Check your internet.",
    "break": "YouTube wants a break. Try again in an hour.",
    "blocked": "Something here blocks YouTube. Try another network.",
    "clock": "Check the date on this computer, then try again.",
    "refused": "YouTube refused this one. Try again in a few minutes.",
    "full": "Your disk is full. Make some room, then try again.",
    "private": "This video is private. Look for another version.",
    "age": "This video is age restricted. Look for another version.",
    "members": "Only for channel members. Look for another version.",
    "country": "Blocked in your country. Look for another version.",
    "network": "This network blocks this video. Look for another version.",
    "soon": "This video isn't out yet. Try again when it is.",
    "live": "This is a live stream. Try again when it's over.",
    "locked": "This video is copy protected. Look for another version.",
    "premium": "Only for YouTube Premium members. Look for another version.",
    "paid": "You have to buy this video. Look for another version.",
    "account": "Needs a YouTube account. Look for another version.",
    "changed": "YouTube changed something. Close and reopen Tapelift, or try tomorrow.",
    "stuck": "This video keeps getting stuck. Try again later.",
    "unmade": "The MP3 didn't get made. Try again.",
    "gone": "This video isn't available. Look for another version.",
    "no folder": "Can't find the folder. Press Change folder, then try again.",
    "no access": "Can't save in that folder. Press Change folder, then try again.",
    "private list": "That playlist is private or gone. If it's yours, make it unlisted on YouTube.",
    "empty list": "There are no songs in that playlist.",
    "no list": "Couldn't read that playlist.",
    "part": "A part of Tapelift is missing. Close and reopen it, or install it again.",
    "odd": "Something went wrong. Try again.",
}
HOPELESS = {"private", "age", "members", "country", "network", "locked", "premium", "paid", "account", "gone"}  # trying again gives the same answer
FOLDER = {"no folder", "no access", "full"}  # another folder can help
WAITS = {"offline": 10, "break": 600}  # these pass by themselves, so it's worth trying again after this many seconds
PASSING = FOLDER | {"break", "blocked", "network", "clock", "refused", "changed", "part", "stuck", "soon", "live"}  # another day, another network or another folder can help: these songs are offered again next time


class DownloadError(Exception):
    """A problem: `key` is one of TEXTS, str() is what to say about it, `raw` is what the downloader said."""

    def __init__(self, key, raw=""):
        super().__init__(TEXTS[key])
        self.key, self.raw = key, raw


class Later(DownloadError):
    """Not this song's fault: the same song can work after `wait` seconds."""

    @property
    def wait(self):
        return WAITS[self.key]


class Cancelled(Exception):
    """The user pressed Cancel."""


def video_id(link):
    match = VIDEO_ID.search(link)
    return match.group(1) if match else None


def playlist_id(link):
    match = PLAYLIST_ID.search(link)
    return match.group(1) if match else None


def links(text):
    """Every YouTube link in the text, in order and once each: ("song", its id) or ("playlist", its id)."""
    for _ in range(3):  # Google, Outlook and Facebook pack a link inside one of their own
        found = list(dict.fromkeys(("song", m[1]) if m[1] else ("playlist", m[2] or m[3]) for m in LINK.finditer(text)))
        if found:
            return found
        text = urllib.parse.unquote(text)
    return []


def why_not(text):
    """What's wrong with a text that has no link to a song or a playlist in it."""
    if not text.strip():
        return "No link copied yet. On YouTube, press Share, then Copy."
    link = WHOLE_LINK.search(text) or WHOLE_LINK.search(urllib.parse.unquote(text))
    if not link:
        if re.search(r"https?://|www\.|\w\.(?:com|net|org|tv|fm|link)/", text, re.I):
            return "That link isn't from YouTube. Find the song there and copy its link."
        return "That's not a link. On YouTube, open the song, press Share, then Copy."
    if re.search(r"[?&]list=(?:WL|LL|LM)(?![\w-])|playlist\?(?:\S*&)?list=RD", link[0]):
        return "Only you can see that playlist. Put the songs in an unlisted playlist first."
    if re.search(r"(?:[?&]v=|youtu\.be/|/shorts/|/live/|/embed/)[\w-]{0,10}(?![\w-])", link[0]):
        return "Part of that link is missing. Copy it again."
    return "That's not a song or a playlist. Open the one you want and copy that link."


def cut(text, longest=30):
    """For a name in the middle of a sentence."""
    text = text if len(text) <= longest else text[:longest - 1].rstrip() + "\u2026"
    return f"\u2068{text}\u2069" if any(unicodedata.bidirectional(c) in ("R", "AL") for c in text) else text  # or a number behind an Arabic or Hebrew name jumps in front of it


def ask(link, method="GET"):
    """Opens a web address. Trusts what this computer trusts, and what yt-dlp trusts."""
    import certifi
    trust = ssl.create_default_context()
    trust.load_verify_locations(certifi.where())
    trust.verify_flags &= ~ssl.VERIFY_X509_STRICT  # Python 3.13 turns away the certificates of some school filters that browsers and yt-dlp take
    return urllib.request.urlopen(urllib.request.Request(link, method=method, headers={"User-Agent": "Mozilla/5.0"}), timeout=10, context=trust)


def get(link):
    """A small file from the web."""
    with ask(link) as answer:
        return answer.read(3_000_000)


def online():
    """Is the rest of YouTube there? Then it's one video that has trouble."""
    try:
        get("https://www.youtube.com/generate_204")
        return True
    except Exception:
        return False


def plain(channel):
    """YouTube Music makes a channel called "Name - Topic" for each artist."""
    return re.sub(r" - Topic$", "", channel or "")


def look_up(kind, code):
    """The name, the channel and the picture's address, from YouTube's own preview service.
    It takes a moment instead of seconds, so a song has a name before its download starts."""
    link = f"https://www.youtube.com/{'watch?v' if kind == 'song' else 'playlist?list'}={code}"
    found = json.loads(get("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(link, safe="")))
    picture = f"https://i.ytimg.com/vi/{code}/mqdefault.jpg" if kind == "song" else (found.get("thumbnail_url") or "").replace("hqdefault", "mqdefault")
    return found.get("title") or "", plain(found.get("author_name")), picture


class Log:
    """yt-dlp needs somewhere to print: there is no console under pythonw."""

    def __init__(self):
        self.warnings = []

    def debug(self, msg):
        pass

    info = debug

    def warning(self, msg):
        self.warnings.append(msg)

    def error(self, msg):
        pass


def free_path(folder, name):
    path = folder / name
    n = 2
    while path.exists():
        path = folder / f"{Path(name).stem} ({n}).mp3"
        n += 1
    return path


def already_saved(folder, name, vid):
    """The file from an earlier download of this same video, if it's still there."""
    from mutagen import MutagenError
    from mutagen.id3 import ID3
    stem = Path(name).stem
    for path in [folder / name, *folder.glob(f"{glob.escape(stem)} (*).mp3")]:
        try:
            if path.exists() and any(f"v={vid}" in str(frame) for frame in ID3(path).getall("TXXX:purl")):
                return path
        except (MutagenError, OSError):  # damaged, or in use
            continue
    return None


# What yt-dlp says, and which problem that is. The first one that fits counts.
MEANINGS = (
    (r"certificate (?:is not yet valid|has expired)", "clock"),
    (r"certificate|winerror 10013|wrong.version.number|tunnel connection failed|expecting value in '<", "blocked"),
    (r"getaddrinfo|failed to (?:resolve|establish)|timed out|connection (?:refused|reset|aborted|broken)|connectionreset|forcibly closed|unreachable|unable to connect to proxy|eof occurred|more expected", "offline"),
    (r"not a bot|http error (?:429|503)|too many requests|rate.limited|captcha", "break"),
    (r"\[ssl|proxyerror", "blocked"),
    (r"http error 403|forbidden", "refused"),
    (r"no space left|not enough space|errno 28", "full"),
    (r"private video|video is private", "private"),
    (r"confirm your age|age.restricted|inappropriate", "age"),
    (r"members.only|join this channel", "members"),
    (r"in your country|in your location|from your location", "country"),
    (r"video is restricted|restricted mode|administrator", "network"),  # a school lets YouTube through, but not every video
    (r"premieres in|(?:premiere|live event) will begin|live event has ended|processing this video", "soon"),
    (r"drm protected", "locked"),
    (r"premium", "premium"),
    (r"requires payment|purchase", "paid"),
    (r"sign in", "account"),
    (r"requested format|no video formats|player response|on this app|supported in this application|needs to be reloaded|report this issue", "changed"),
    (r"ffmpeg not found", "part"),
    (r"conversion failed|file is empty", "unmade"),
    (r"unavailable|removed|not available", "gone"),
)


def what_happened(error):
    """The problem behind something yt-dlp said."""
    text = re.sub(r"\x1b\[[\d;]*m", "", str(error))
    raw = re.sub(r"^ERROR:\s*", "", text).split("\n")[0][:300]
    key = next((key for words, key in MEANINGS if re.search(words, text, re.I)), "odd")
    return Later(key, raw) if key in WAITS else DownloadError(key, raw)


def the_cause(error, log):
    """yt-dlp goes on without an answer it needed. Then the error at the end says little, and the reason is in the warnings."""
    problem = what_happened(error)
    if problem.key in ("changed", "odd"):
        for cause in map(what_happened, (w for w in log.warnings if "caused by" in w)):
            if cause.key in ("break", "offline", "blocked", "clock", "refused"):
                return cause
        if any("No supported JavaScript runtime" in w for w in log.warnings):  # Deno is gone, or isn't allowed to run
            return DownloadError("part", problem.raw)
    return problem


def trust_this_computer():
    """yt-dlp only trusts the certificates it brings. A school's filter and some antivirus programs add theirs to this computer, and then no song works."""
    try:
        from yt_dlp.networking import _helper
        theirs = _helper.ssl_load_certs
    except (ImportError, AttributeError):  # a later yt-dlp can look different inside
        return
    if theirs.__module__ != __name__:  # once is enough
        def load(context, *args, **more):
            theirs(context, *args, **more)
            context.load_default_certs()
        _helper.ssl_load_certs = load


def patiently(old, new, *, rename=os.replace, **more):
    """An antivirus or a sync program can be looking at a new file. Then Windows doesn't let anyone rename it for a moment."""
    for go in range(20):
        try:
            return rename(old, new, **more)
        except PermissionError:
            if go == 19 or threading.current_thread() is threading.main_thread():  # the window never waits
                raise
            time.sleep(0.1)


if os.name == "nt":
    os.replace = patiently  # yt-dlp renames new files too


def cant_save(folder):
    """The problem with saving in this folder, or None."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            return None
    except OSError as error:
        return saving_problem(error)


def saving_problem(error):
    full = error.errno == 28 or getattr(error, "winerror", None) in (39, 112)
    return DownloadError("full" if full else "no access" if isinstance(error, PermissionError) else "no folder", f"{type(error).__name__}: {error}")


def tidy():
    """Removes what a download left behind when the app or the PC was shut off in the middle."""
    try:
        left = list(Path(tempfile.gettempdir()).glob("tapelift-*"))
    except OSError:  # the disk is full
        return
    for old in left:
        try:
            if old.is_dir() and time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass


def base_options(log):
    try:
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except RuntimeError as error:  # an antivirus took it away
        raise DownloadError("part", str(error)) from error
    try:
        runtimes = {"deno": {"path": deno.find_deno_bin()}}
    except OSError:  # most songs still work without this one
        runtimes = {}
    return {
        "logger": log,
        "noprogress": True,
        "socket_timeout": 20,
        "retries": 3,  # not more: Cancel only works while data comes in
        "fragment_retries": 3,
        # Both come with the app, so nothing else has to be installed.
        "ffmpeg_location": ffmpeg,
        "js_runtimes": runtimes,
    }


def playlist(code):
    """Returns the playlist's name, its songs as (video id, title, channel, seconds), how many are private or deleted, and if there were too many."""
    import yt_dlp
    trust_this_computer()
    log = Log()
    options = {**base_options(log), "extract_flat": "in_playlist", "playlistend": PLAYLIST_MAX + 1}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(f"https://music.youtube.com/browse/{code}" if code.startswith("MPREb_") else f"https://www.youtube.com/playlist?list={code}", download=False)
    except yt_dlp.utils.YoutubeDLError as error:
        problem = the_cause(error, log)
        if problem.key not in ("offline", "break", "blocked", "clock"):
            private = re.search(r"private|does not exist|does the playlist exist|unviewable|not available", problem.raw, re.I)
            problem = DownloadError("private list" if private else "no list", problem.raw)
        raise problem from error
    entries = [e for e in info.get("entries") or [] if e]
    songs = [(e["id"], e.get("title") or "Untitled", plain(e.get("channel") or e.get("uploader")), e.get("duration")) for e in entries[:PLAYLIST_MAX]
             if e.get("title") not in ("[Private video]", "[Deleted video]")]
    if not songs:
        raise DownloadError("empty list")
    return info.get("title") or "Playlist", songs, len(entries[:PLAYLIST_MAX]) - len(songs), len(entries) > PLAYLIST_MAX


def let_go(error):
    """When a song that comes in pieces stops halfway, yt-dlp leaves its file open, and Windows only removes closed files."""
    while error:
        for frame, _ in traceback.walk_tb(error.__traceback__):
            about = frame.f_locals.get("ctx")
            if isinstance(about, dict) and about.get("dest_stream"):
                about["dest_stream"].close()
        error = error.__context__


def download(vid, folder, tell=lambda kind, value: None, cancelled=lambda: False, title="", log=None):
    """Downloads one video and returns the MP3's path, and whether it was already there. With its title, if that's known, one that's there already is found without YouTube.

    It tells how it's going: "found" (title, channel, seconds), then "downloading" 0..1, then "converting" None.
    """
    import yt_dlp  # slow, and must happen after any update
    trust_this_computer()
    log = log or Log()

    def check():
        if cancelled():
            raise Cancelled

    def hook(d):
        check()
        if d["status"] == "finished":
            tell("converting", None)
        elif d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                tell("downloading", min(d.get("downloaded_bytes", 0) / total, 1))

    def named(ydl, info):
        """What its MP3 is called."""
        return (Path(ydl.prepare_filename(info)).name.rpartition(".")[0].lstrip(". ") or vid) + ".mp3"  # Macs hide names that start with a dot

    try:
        place = tempfile.TemporaryDirectory(prefix="tapelift-", ignore_cleanup_errors=True)
    except OSError as error:
        raise DownloadError("full", f"{type(error).__name__}: {error}") from error
    with place as tmp:
        options = {
            **base_options(log),
            "format": "bestaudio/best",
            "outtmpl": "%(title).150B.%(ext)s",
            "windowsfilenames": True,
            "skip_unavailable_fragments": False,  # or a song that comes in pieces gets saved without the ones that were lost
            "noplaylist": True,
            "writethumbnail": True,
            "progress_hooks": [hook],
            "postprocessor_hooks": [lambda d: check()],
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"},
                {"key": "FFmpegMetadata"},
                {"key": "FFmpegThumbnailsConvertor", "format": "jpg"},
                {"key": "EmbedThumbnail"},
            ],
        }
        for go in range(3):
            home = Path(tmp, str(go))  # an empty one each time: YouTube can send another format of the song by then, and yt-dlp would go on with it where the first one stopped
            home.mkdir()
            options["paths"] = {"home": str(home)}
            try:
                with yt_dlp.YoutubeDL(options) as ydl:
                    if title and (found := already_saved(folder, named(ydl, {"title": title, "ext": "mp3"}), vid)):  # a playlist that's pasted again has hundreds of these, and YouTube only answers about 300 times an hour
                        return found, True
                    info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
                    check()
                    if info.get("live_status") in ("is_live", "is_upcoming"):
                        raise DownloadError("live" if info["live_status"] == "is_live" else "soon")
                    tell("found", (info.get("title") or "", plain(info.get("channel") or info.get("uploader")), info.get("duration")))
                    name = named(ydl, info)
                    if found := already_saved(folder, name, vid):
                        return found, True
                    if problem := cant_save(folder):  # before anything is downloaded
                        raise problem
                    try:
                        ydl.process_ie_result(info, download=True)
                    except Exception as error:
                        let_go(error)
                        raise
                break
            except yt_dlp.utils.YoutubeDLError as error:
                check()
                problem = the_cause(error, log)
                if problem.key == "unmade" and shutil.disk_usage(tmp).free < 50_000_000:
                    problem = DownloadError("full", problem.raw)
                elif problem.key in ("unmade", "odd") and "Postprocessing" in problem.raw and options["writethumbnail"] and go < 2:  # a filter can send a web page where the picture should be: then the song goes without one
                    options["writethumbnail"], options["postprocessors"] = False, options["postprocessors"][:2]
                    continue
                if not re.search(r"(?:video data|got error): http error 40[34]", problem.raw, re.I) or go == 2:
                    raise problem from error
                options["skip_unavailable_fragments"] = go == 1 and "404" in problem.raw  # not even YouTube has that piece any more
                time.sleep(go + 1)  # YouTube refuses the music itself now and then, and a new go mostly works
                check()

        check()
        made = list(home.glob("*.mp3"))
        if not made:
            raise DownloadError("unmade")
        with saving:
            part = None
            try:
                folder.mkdir(parents=True, exist_ok=True)
                if found := already_saved(folder, name, vid):  # the same song from another row, a moment ago
                    return found, True
                target = free_path(folder, name)
                part = target.with_name(target.name + ".part")  # so a full disk never leaves half a song that looks whole
                shutil.copyfile(made[0], part)  # a move keeps the rights of the temporary folder, and then only this user can open it
                os.replace(part, target)
            except OSError as error:
                try:
                    part and part.unlink(missing_ok=True)
                except OSError:  # the stick was pulled out
                    pass
                raise saving_problem(error) from error
        return target, False
