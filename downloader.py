"""Turns YouTube links into tagged MP3s."""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import deno
import imageio_ffmpeg

VIDEO_ID = re.compile(
    r"(?:youtu\.be/|(?:youtube|youtube-nocookie)\.com/"
    r"(?:watch\?(?:[^\s#]*&)?v=|shorts/|live/|embed/))([\w-]{11})(?![\w-])"
)
PLAYLIST_ID = re.compile(r"(?:youtube|youtube-nocookie)\.com/playlist\?(?:[^\s#]*&)?list=([\w-]+)")
IN_PLAYLIST = re.compile(r"[?&]list=(?!RD|WL|LL)")  # a song opened from a real playlist, not from a mix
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


class DownloadError(Exception):
    """A problem worth showing to the user as is."""


class Later(DownloadError):
    """Not this song's fault: the same song can work after `wait` seconds."""

    def __init__(self, text, wait):
        super().__init__(text)
        self.wait = wait


class Cancelled(Exception):
    """The user pressed Cancel."""


def video_id(link):
    match = VIDEO_ID.search(link)
    return match.group(1) if match else None


def playlist_id(link):
    match = PLAYLIST_ID.search(link)
    return match.group(1) if match else None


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


OFFLINE = "Can't reach YouTube. Check your internet."
BREAK = "YouTube wants a break. Wait an hour, or turn off your VPN."
WAITS = {OFFLINE: 10, BREAK: 600}  # these pass by themselves, so it's worth trying again after this many seconds

# What yt-dlp says, and what that means. The first one that fits counts.
MEANINGS = (
    (r"getaddrinfo|failed to resolve|timed out|connection (?:refused|reset|aborted)|network is unreachable|more expected", OFFLINE),
    (r"not a bot|http error (?:429|503)|too many requests|rate.limited|captcha", BREAK),
    (r"http error 403|forbidden", "YouTube refused this one. Wait a few minutes and try again."),
    (r"no space left|not enough space|errno 28", "Your disk is full."),
    (r"private video", "That video is private."),
    (r"confirm your age|age.restricted", "That video is age restricted, so it can't be downloaded."),
    (r"members.only|join this channel", "That video is only for members of the channel."),
    (r"in your country|in your location", "That video is blocked in your country."),
    (r"premieres in|live event will begin", "That video isn't out yet."),
    (r"unavailable|removed|not available", "That video isn't available."),
)


def friendly(error):
    text = re.sub(r"\x1b\[[\d;]*m", "", str(error))
    for words, meaning in MEANINGS:
        if re.search(words, text, re.I):
            return meaning
    text = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?([\w-]{11}:\s*)?", "", text)
    return text.split(". ")[0].split("\n")[0][:160]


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


def playlist(link):
    """Returns the playlist's name, its songs as (video id, title), and if there were too many."""
    import yt_dlp
    options = {**base_options(), "extract_flat": True, "playlistend": PLAYLIST_MAX + 1}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/playlist?list={playlist_id(link)}", download=False)
    except yt_dlp.utils.YoutubeDLError as error:
        text = friendly(error)
        raise DownloadError(text if "internet" in text else "That playlist is private or doesn't exist.") from error
    entries = list(info.get("entries") or [])
    songs = [(e["id"], e.get("title") or "Untitled") for e in entries[:PLAYLIST_MAX]
             if e and e.get("title") not in ("[Private video]", "[Deleted video]")]
    if not songs:
        raise DownloadError("There are no songs in that playlist.")
    return info.get("title") or "Playlist", songs, len(entries) > PLAYLIST_MAX


def download(vid, folder, on_progress=lambda title, fraction: None, cancelled=lambda: False, log=None):
    """Downloads one video and returns the MP3's path, and whether it was already there.

    on_progress gets the title and 0..1, or None while converting.
    """
    import yt_dlp  # slow, and must happen after any update

    def check():
        if cancelled():
            raise Cancelled

    def hook(d):
        check()
        title = d["info_dict"].get("title", "")
        if d["status"] == "finished":
            on_progress(title, None)
        elif d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                on_progress(title, min(d.get("downloaded_bytes", 0) / total, 1))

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
                    raise DownloadError("That's a live stream. Try again when it's over.")
                on_progress(info.get("title", ""), 0)
                name = (Path(ydl.prepare_filename(info)).with_suffix("").name.lstrip(". ") or vid) + ".mp3"  # Macs hide names that start with a dot
                if found := already_saved(folder, name, vid):
                    return found, True
                ydl.process_ie_result(info, download=True)
        except yt_dlp.utils.YoutubeDLError as error:
            check()
            text = friendly(error)
            raise (Later(text, WAITS[text]) if text in WAITS else DownloadError(text)) from error

        check()
        made = list(Path(tmp).glob("*.mp3"))
        if not made:
            raise DownloadError("The MP3 didn't get made. Try again.")
        with saving:
            folder.mkdir(parents=True, exist_ok=True)
            target = free_path(folder, name)
            part = target.with_name(target.name + ".part")  # so a full disk never leaves half a song that looks whole
            try:
                shutil.move(made[0], part)
                os.replace(part, target)
            except OSError:
                part.unlink(missing_ok=True)
                raise
        return target, False
