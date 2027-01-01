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
import urllib.parse
import urllib.request
from pathlib import Path

import deno
import imageio_ffmpeg

VIDEO_ID = re.compile(
    r"(?:youtu\.be/|(?:youtube|youtube-nocookie)\.com/"
    r"(?:watch\?(?:[^\s#]*&)?v=|shorts/|live/|embed/))([\w-]{11})(?![\w-])"
)
PLAYLIST_ID = re.compile(r"(?:youtube|youtube-nocookie)\.com/playlist\?(?:[^\s#]*&)?list=(?!(?:WL|LL)(?![\w-]))([\w-]+)")  # nobody else can see Watch later and Liked videos
IN_PLAYLIST = re.compile(r"[?&]list=(?!RD|WL|LL)([\w-]+)")  # a song opened from a real playlist, not from a mix
LINK = re.compile(f"{VIDEO_ID.pattern}|{PLAYLIST_ID.pattern}")
WHOLE_LINK = re.compile(r"(?:https?://)?[\w.-]*(?:youtu\.be|youtube\.com|youtube-nocookie\.com)/\S*", re.I)
PLAYLIST_MAX = 200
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
    "refused": "YouTube refused this one. Try again in a few minutes.",
    "full": "Your disk is full. Make some room, then try again.",
    "private": "This video is private. Look for another version.",
    "age": "This video is age restricted. Look for another version.",
    "members": "Only for channel members. Look for another version.",
    "country": "This video is blocked in your country. Try another version.",
    "soon": "This video isn't out yet. Try again when it is.",
    "live": "This is a live stream. Try again when it's over.",
    "locked": "This video is copy protected. Look for another version.",
    "paid": "You have to buy this video. Look for another version.",
    "account": "Needs a YouTube account. Look for another version.",
    "changed": "YouTube changed something. Open Tapelift again tomorrow.",
    "unmade": "The MP3 didn't get made. Try again.",
    "gone": "This video isn't available. Look for another version.",
    "no folder": "Can't find the folder. Change folder, then try again.",
    "no access": "Can't save in that folder. Change folder, then try again.",
    "private list": "That playlist is private or gone. If it's yours, make it unlisted on YouTube.",
    "empty list": "There are no songs in that playlist.",
    "no list": "Couldn't read that playlist.",
    "odd": "Something went wrong. Try again.",
}
HOPELESS = {"private", "age", "members", "country", "locked", "paid", "account", "gone"}  # trying again gives the same answer
FOLDER = {"no folder", "no access", "full"}  # another folder can help
WAITS = {"offline": 10, "break": 600}  # these pass by themselves, so it's worth trying again after this many seconds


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
    return list(dict.fromkeys(("song", m[1]) if m[1] else ("playlist", m[2]) for m in LINK.finditer(text)))


def why_not(text):
    """What's wrong with a text that has no link to a song or a playlist in it."""
    if not text.strip():
        return "Paste a YouTube link first."
    link = WHOLE_LINK.search(text)
    if not link:
        if re.search(r"https?://|www\.|\w\.(?:com|net|org|tv|fm|link)/", text, re.I):
            return "That link isn't from YouTube. Find the song there and copy its link."
        return "That's not a link. On YouTube, open the song, press Share and copy it."
    if re.search(r"[?&]list=(?:WL|LL)(?![\w-])", link[0]):
        return "Only you can see that list. Put the songs in an unlisted playlist first."
    if re.search(r"(?:[?&]v=|youtu\.be/|/shorts/|/live/|/embed/)[\w-]{0,10}(?![\w-])", link[0]):
        return "Part of that link is missing. Copy it again."
    return "That's not a song or a playlist. Open the one you want and copy that link."


def cut(text, longest=30):
    """For a name in the middle of a sentence."""
    return text if len(text) <= longest else text[:longest - 1].rstrip() + "\u2026"


def ask(link, method="GET"):
    """Opens a web address. Trusts what this computer trusts, and what yt-dlp trusts."""
    import certifi
    trust = ssl.create_default_context()
    trust.load_verify_locations(certifi.where())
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
    (r"getaddrinfo|failed to resolve|timed out|connection (?:refused|reset|aborted)|forcibly closed|network is unreachable|more expected", "offline"),
    (r"not a bot|http error (?:429|503)|too many requests|rate.limited|captcha", "break"),
    (r"certificate", "blocked"),
    (r"http error 403|forbidden", "refused"),
    (r"no space left|not enough space|errno 28", "full"),
    (r"private video|video is private", "private"),
    (r"confirm your age|age.restricted|inappropriate", "age"),
    (r"members.only|join this channel", "members"),
    (r"in your country|in your location|from your location", "country"),
    (r"premieres in|live event will begin", "soon"),
    (r"drm protected", "locked"),
    (r"requires payment|purchase", "paid"),
    (r"sign in", "account"),
    (r"requested format|no video formats|player response", "changed"),
    (r"conversion failed|file is empty", "unmade"),
    (r"unavailable|removed|not available", "gone"),
)


def what_happened(error):
    """The problem behind something yt-dlp said."""
    text = re.sub(r"\x1b\[[\d;]*m", "", str(error))
    raw = re.sub(r"^ERROR:\s*", "", text).split("\n")[0][:300]
    key = next((key for words, key in MEANINGS if re.search(words, text, re.I)), "odd")
    return Later(key, raw) if key in WAITS else DownloadError(key, raw)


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
    for old in Path(tempfile.gettempdir()).glob("tapelift-*"):
        try:
            if old.is_dir() and time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass


def base_options(log=None):
    return {
        "logger": log or Log(),
        "noprogress": True,
        "socket_timeout": 20,
        "retries": 3,  # not more: Cancel only works while data comes in
        "fragment_retries": 3,
        # Both come with the app, so nothing else has to be installed.
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "js_runtimes": {"deno": {"path": deno.find_deno_bin()}},
    }


def playlist(code):
    """Returns the playlist's name, its songs as (video id, title, channel, seconds), how many are private or deleted, and if there were too many."""
    import yt_dlp
    options = {**base_options(), "extract_flat": True, "playlistend": PLAYLIST_MAX + 1}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/playlist?list={code}", download=False)
    except yt_dlp.utils.YoutubeDLError as error:
        problem = what_happened(error)
        if problem.key not in ("offline", "break", "blocked"):
            private = re.search(r"private|does not exist|does the playlist exist|unviewable|not available", problem.raw, re.I)
            problem = DownloadError("private list" if private else "no list", problem.raw)
        raise problem from error
    entries = [e for e in info.get("entries") or [] if e]
    songs = [(e["id"], e.get("title") or "Untitled", plain(e.get("channel") or e.get("uploader")), e.get("duration")) for e in entries[:PLAYLIST_MAX]
             if e.get("title") not in ("[Private video]", "[Deleted video]")]
    if not songs:
        raise DownloadError("empty list")
    return info.get("title") or "Playlist", songs, len(entries[:PLAYLIST_MAX]) - len(songs), len(entries) > PLAYLIST_MAX


def download(vid, folder, tell=lambda kind, value: None, cancelled=lambda: False, log=None):
    """Downloads one video and returns the MP3's path, and whether it was already there.

    It tells how it's going: "found" (title, channel, seconds), then "downloading" 0..1, then "converting" None.
    """
    import yt_dlp  # slow, and must happen after any update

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

    with tempfile.TemporaryDirectory(prefix="tapelift-", ignore_cleanup_errors=True) as tmp:
        options = {
            **base_options(log),
            "format": "bestaudio/best",
            "paths": {"home": tmp},
            "outtmpl": "%(title).150B.%(ext)s",
            "windowsfilenames": True,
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
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
                check()
                if info.get("live_status") in ("is_live", "is_upcoming"):
                    raise DownloadError("live" if info["live_status"] == "is_live" else "soon")
                tell("found", (info.get("title") or "", plain(info.get("channel") or info.get("uploader")), info.get("duration")))
                name = (Path(ydl.prepare_filename(info)).with_suffix("").name.lstrip(". ") or vid) + ".mp3"  # Macs hide names that start with a dot
                if found := already_saved(folder, name, vid):
                    return found, True
                ydl.process_ie_result(info, download=True)
        except yt_dlp.utils.YoutubeDLError as error:
            check()
            raise what_happened(error) from error

        check()
        made = list(Path(tmp).glob("*.mp3"))
        if not made:
            raise DownloadError("unmade")
        with saving:
            part = None
            try:
                folder.mkdir(parents=True, exist_ok=True)
                target = free_path(folder, name)
                part = target.with_name(target.name + ".part")  # so a full disk never leaves half a song that looks whole
                shutil.move(made[0], part)
                os.replace(part, target)
            except OSError as error:
                try:
                    part and part.unlink(missing_ok=True)
                except OSError:  # the stick was pulled out
                    pass
                raise saving_problem(error) from error
        return target, False
