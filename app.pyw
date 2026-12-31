"""yt mp3 heaven: paste a YouTube link, get an MP3 in your Music folder."""
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter
from pathlib import Path

import customtkinter as ctk

import downloader

HERE = Path(__file__).resolve().parent
STAMP = Path(sys.prefix) / "last-update"
WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
FONT = "Segoe UI" if WINDOWS else "Helvetica Neue" if MAC else "DejaVu Sans"
RED, RED_DARK = "#e11d48", "#be123c"
BG, CARD, LINE = "#141416", "#1e1e22", "#33333a"
TEXT, DIM, BAD, GOOD = "#f4f4f5", "#a1a1aa", "#fda4af", "#86efac"


def bold(size):
    return ("Segoe UI Semibold", size) if WINDOWS else (FONT, size, "bold")


def find_uv():
    """The installer puts uv next to the app. A copy run from source uses the system's."""
    name = "uv.exe" if WINDOWS else "uv"
    ours = HERE.parent / "uv" / name
    return str(ours) if ours.exists() else shutil.which("uv") or str(Path.home() / ".local/bin" / name)


def update_downloader():
    """YouTube breaks old versions, so refresh yt-dlp once a day. Failing is fine."""
    if STAMP.exists() and time.time() - STAMP.stat().st_mtime < 86400:
        return
    try:
        done = subprocess.run(
            [find_uv(), "pip", "install", "-q", "-U", "--no-cache", "--python", sys.executable, "yt-dlp[default]"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0,
        )
        if done.returncode == 0:
            STAMP.touch()
    except (OSError, subprocess.TimeoutExpired):
        pass


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        self.title("yt mp3 heaven")
        self.geometry("560x270")
        self.resizable(False, False)
        if WINDOWS:
            self.iconbitmap(str(HERE / "assets" / "icon.ico"))
        else:
            self.icon = tkinter.PhotoImage(file=str(HERE / "assets" / "icon.png"))
            self.iconphoto(True, self.icon)
        self.jobs, self.events = queue.Queue(), queue.Queue()
        self.busy = False
        self.last_link = None
        self.saved = None

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=28, pady=24)
        ctk.CTkLabel(box, text="Paste a YouTube link", text_color=TEXT,
                     font=bold(22)).pack(anchor="w")

        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", pady=(14, 18))
        self.link = ctk.CTkEntry(row, height=44, corner_radius=10, fg_color=CARD, border_color=LINE,
                                 text_color=TEXT, placeholder_text="https://youtube.com/watch?v=...",
                                 placeholder_text_color=DIM, font=(FONT, 14))
        self.link.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.button = ctk.CTkButton(row, text="Get MP3", width=110, height=44, corner_radius=10,
                                    fg_color=RED, hover_color=RED_DARK, text_color="#ffffff",
                                    text_color_disabled="#fecdd3",
                                    font=bold(14), command=self.start)
        self.button.pack(side="left")

        self.status = ctk.CTkLabel(box, text="", text_color=DIM, font=(FONT, 13),
                                   anchor="w", justify="left", wraplength=500, height=40)
        self.status.pack(fill="x")
        self.bar = ctk.CTkProgressBar(box, height=6, fg_color=LINE, progress_color=RED)
        self.bar.set(0)

        self.folder = ctk.CTkButton(box, text="Open Music folder", width=140, height=32, corner_radius=8,
                                    fg_color="transparent", hover_color=CARD, border_width=1,
                                    border_color=LINE, text_color=TEXT, font=(FONT, 13),
                                    command=self.open_folder)
        self.folder.pack(side="bottom", anchor="w")

        self.link.bind("<Return>", lambda _: self.start())
        # A pasted link replaces the old one instead of joining onto it.
        self.link.bind("<<Paste>>", lambda _: self.link.delete(0, "end"))
        self.bind("<FocusIn>", self.fill_from_clipboard)
        threading.Thread(target=self.work, daemon=True).start()
        self.after(50, self.poll)

    def fill_from_clipboard(self, event):
        """Coming back with a copied YouTube link fills the empty box."""
        if event.widget is not self or self.busy or self.link.get():
            return
        try:
            text = self.clipboard_get().strip()
        except Exception:  # empty, or an image
            return
        if len(text) < 300 and downloader.video_id(text) and text != self.last_link:
            self.link.insert(0, text)

    def say(self, text, color=DIM):
        self.status.configure(text=text, text_color=color)

    def start(self):
        link = self.link.get().strip()
        if self.busy or not link:
            return
        self.busy, self.last_link = True, link
        self.button.configure(state="disabled", text="Working")
        self.say("Finding the song...")
        self.bar.set(0)
        self.bar.pack(fill="x", pady=(4, 0))
        self.jobs.put(link)

    def work(self):
        """The only thread that downloads. It talks to the window through events."""
        update_downloader()
        while True:
            link = self.jobs.get()
            try:
                path = downloader.download(link, lambda *p: self.events.put(("progress", p)))
                self.events.put(("done", path))
            except downloader.DownloadError as error:
                self.events.put(("failed", str(error)))
            except Exception as error:
                self.events.put(("failed", f"Something went wrong: {downloader.friendly(error)}"))

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "progress":
                title, fraction = value
                self.bar.set(1 if fraction is None else fraction)
                self.say(f"{'Converting' if fraction is None else 'Downloading'}: {title}")
                continue
            self.busy = False
            self.button.configure(state="normal", text="Get MP3")
            self.bar.pack_forget()
            if kind == "done":
                self.saved = value
                self.link.delete(0, "end")
                self.say(f"Saved: {value.stem}", GOOD)
            else:
                self.say(value, BAD)
        self.after(50, self.poll)

    def open_folder(self):
        song = self.saved if self.saved and self.saved.exists() else None
        downloader.MUSIC.mkdir(parents=True, exist_ok=True)
        if WINDOWS and song:
            subprocess.Popen(f'explorer /select,"{song}"')
        elif WINDOWS:
            os.startfile(downloader.MUSIC)
        elif MAC:
            subprocess.Popen(["open", "-R", str(song)] if song else ["open", str(downloader.MUSIC)])
        else:
            subprocess.Popen(["xdg-open", str(downloader.MUSIC)])


if __name__ == "__main__":
    if WINDOWS:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ytmp3heaven")
    ctk.set_appearance_mode("dark")
    App().mainloop()
