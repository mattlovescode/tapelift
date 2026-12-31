"""Turns one YouTube link into a tagged MP3."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import deno
import imageio_ffmpeg

VIDEO_ID = re.compile(
    r"(?:youtu\.be/|(?:youtube|youtube-nocookie)\.com/"
    r"(?:watch\?(?:[^\s#]*&)?v=|shorts/|live/|embed/))([\w-]{11})(?![\w-])"
)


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


def video_id(link):
    match = VIDEO_ID.search(link)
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


def friendly(error):
    text = re.sub(r"\x1b\[[\d;]*m", "", str(error))
    low = text.lower()
    if "getaddrinfo" in low or "failed to resolve" in low or "timed out" in low:
        return "Can't reach YouTube. Check your internet."
    if "private video" in low:
        return "That video is private."
    if "confirm your age" in low:
        return "That video is age restricted, so it can't be downloaded."
    if "unavailable" in low or "removed" in low:
        return "That video isn't available."
    text = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?([\w-]{11}:\s*)?", "", text)
    return text.split(". ")[0].split("\n")[0][:160]


def download(link, on_progress=lambda title, fraction: None, folder=MUSIC, log=None):
    """Download the link and return the finished MP3's path.

    on_progress gets the title and 0..1, or None while converting.
    """
    vid = video_id(link)
    if not vid:
        if "list=" in link:
            raise DownloadError("That's a playlist. Paste the link to one song.")
        raise DownloadError("That's not a YouTube video link.")

    import yt_dlp  # slow, and must happen after any update

    def hook(d):
        title = d["info_dict"].get("title", "")
        if d["status"] == "finished":
            on_progress(title, None)
        elif d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                on_progress(title, min(d.get("downloaded_bytes", 0) / total, 1))

    with tempfile.TemporaryDirectory(prefix="ytmp3-", ignore_cleanup_errors=True) as tmp:
        options = {
            "format": "bestaudio/best",
            "outtmpl": str(Path(tmp) / "%(title).150B.%(ext)s"),
            "windowsfilenames": True,
            "noplaylist": True,
            # Both come with the app, so nothing else has to be installed.
            "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
            "js_runtimes": {"deno": {"path": deno.find_deno_bin()}},
            "writethumbnail": True,
            "progress_hooks": [hook],
            "logger": log or Log(),
            "noprogress": True,
            "socket_timeout": 20,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"},
                {"key": "FFmpegMetadata"},
                {"key": "FFmpegThumbnailsConvertor", "format": "jpg"},
                {"key": "EmbedThumbnail"},
            ],
        }
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                url = f"https://www.youtube.com/watch?v={vid}"
                info = ydl.extract_info(url, download=False)
                if info.get("live_status") in ("is_live", "is_upcoming"):
                    raise DownloadError("That's a live stream. Try again when it's over.")
                ydl.process_ie_result(info, download=True)
        except yt_dlp.utils.YoutubeDLError as error:
            raise DownloadError(friendly(error)) from error

        made = list(Path(tmp).glob("*.mp3"))
        if not made:
            raise DownloadError("The MP3 didn't get made. Try again.")
        folder.mkdir(parents=True, exist_ok=True)
        target = free_path(folder, made[0].name)
        shutil.move(made[0], target)
        return target
