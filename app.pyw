"""Tapelift: paste YouTube links, get MP3s."""
import ctypes
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter
import uuid
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

import downloader

HERE = Path(__file__).resolve().parent
STAMP = Path(sys.prefix) / "last-update"
SETTINGS = Path(sys.prefix) / "tapelift.json"
WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
FONT = "Segoe UI" if WINDOWS else "Helvetica Neue" if MAC else "DejaVu Sans"
WORKERS = 2
WAITING, ROWS = 25, 50  # rows in the list: more would make the window slow, most of all on a Mac
TRIES = 30  # when the internet is away or YouTube wants a break

# (light, dark), taken from an old cassette: gray shell, blue label, orange and yellow stripes
SHELL, LABEL, EDGE = ("#e8ebf0", "#12141c"), ("#ffffff", "#1c1f2b"), ("#cfd5df", "#323748")
INK, FADED = ("#14161f", "#f2f4f8"), ("#565e70", "#a0a8ba")
BLUE, BLUE_DARK = ("#2447f5", "#3f5efb"), ("#1a35c4", "#2447f5")
GOOD, BAD = ("#0b7a4b", "#5fd6a0"), ("#c2261b", "#ff9b8f")
STRIPES = ("#2447f5", "#ff5a1f", "#ffc53d")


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


def saved_folder():
    try:
        folder = Path(json.loads(SETTINGS.read_text("utf-8"))["folder"])
        return folder if folder.is_dir() else downloader.MUSIC
    except (OSError, ValueError, KeyError, TypeError):
        return downloader.MUSIC


def show(path):
    """Opens a folder, or the folder a song is in with the song selected."""
    if WINDOWS:
        subprocess.Popen(f'explorer /select,"{path}"') if path.is_file() else os.startfile(path)
    elif MAC:
        subprocess.Popen(["open", "-R", str(path)] if path.is_file() else ["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent if path.is_file() else path)])


def own_pin(window, name, number, icon):
    """Pinned to the taskbar, this window would open plain Python. This tells Windows what to open instead."""
    class Key(ctypes.Structure):
        _fields_ = [("group", ctypes.c_ubyte * 16), ("number", ctypes.c_uint32)]

    class Text(ctypes.Structure):
        _fields_ = [("kind", ctypes.c_uint64), ("text", ctypes.c_wchar_p), ("rest", ctypes.c_void_p)]

    def guid(x):
        return (ctypes.c_ubyte * 16)(*uuid.UUID(x).bytes_le)

    store, pointers = ctypes.c_void_p(), ctypes.POINTER(ctypes.c_void_p)
    if ctypes.windll.shell32.SHGetPropertyStoreForWindow(ctypes.c_void_p(int(window.wm_frame(), 16)), guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), ctypes.byref(store)):
        return
    methods = ctypes.cast(ctypes.cast(store, pointers)[0], pointers)
    put, let_go = ctypes.WINFUNCTYPE(ctypes.c_long, *[ctypes.c_void_p] * 3)(methods[6]), ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(methods[2])
    for n, text in (2, f'"{sys.executable}" "{Path(__file__).resolve()}"'), (4, name), (3, f"{icon},0"), (5, number):  # the last one makes Windows look at the others
        put(store, ctypes.byref(Key(guid("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), n)), ctypes.byref(Text(31, text)))
    let_go(store)


class Song(ctk.CTkFrame):
    """One line in the list. Only the window's own thread touches it."""

    def __init__(self, app, vid, title, folder):
        super().__init__(app.list, fg_color=LABEL, corner_radius=10, border_width=1, border_color=EDGE)
        self.app, self.vid, self.folder, self.path = app, vid, folder, None
        self.grid_columnconfigure(0, weight=1)
        self.title = ctk.CTkLabel(self, text=title, text_color=INK, font=bold(13), anchor="w", height=20, width=100)
        self.title.grid(row=0, column=0, sticky="ew", padx=(14, 8), pady=(10, 0))
        self.note = ctk.CTkLabel(self, text="", text_color=FADED, font=(FONT, 12), anchor="w", height=18)
        self.note.grid(row=1, column=0, sticky="ew", padx=(14, 8), pady=(0, 10))
        self.bar = ctk.CTkProgressBar(self, height=4, corner_radius=2, fg_color=EDGE, progress_color=STRIPES[1])
        self.button = ctk.CTkButton(self, text="", width=112, height=30, corner_radius=8, fg_color="transparent",
                                    hover_color=SHELL, border_width=1, border_color=EDGE, text_color=INK,
                                    font=(FONT, 12), command=self.press)
        self.button.grid(row=0, column=1, rowspan=2, padx=(0, 12))
        self.wait()

    def set(self, state, note, color=FADED, button=None):
        self.state = state
        self.note.configure(text=note, text_color=color)
        if button:
            self.button.configure(text=button, state="normal")
        if state != "working":
            self.bar.grid_forget()

    def wait(self):
        self.cancel = threading.Event()  # a new one each time, so a cancelled go in the queue stays cancelled
        self.set("waiting", "Waiting", button="Cancel")
        self.app.jobs.put((self, self.cancel))

    def progress(self, title, fraction):
        if title:
            self.title.configure(text=title)
        if self.state != "working":
            self.bar.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 10))
        self.bar.set(1 if fraction is None else fraction)
        self.set("working", "Making the MP3" if fraction is None else f"Downloading, {fraction:.0%}")

    def press(self):
        if self.state in ("waiting", "working"):
            self.stop()
        elif self.state == "done" and self.path.exists():
            show(self.path)
        else:
            self.wait()
        self.app.refresh()

    def stop(self):
        """A working song reports back once it has really stopped."""
        self.cancel.set()
        if self.state == "waiting":
            self.set("cancelled", "Cancelled", button="Try again")
        else:
            self.note.configure(text="Stopping")
            self.button.configure(state="disabled")


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=SHELL)
        self.title("Tapelift")
        scale, across, down = ctk.ScalingTracker.get_window_scaling(self), self.winfo_screenwidth(), self.winfo_screenheight()
        height = min(600, int(down / scale) - 100)
        self.geometry(f"640x{height}+{int(across - 640 * scale) // 2}+{max(0, int(down - (height + 80) * scale) // 2)}")
        self.minsize(520, 420)
        self.protocol("WM_DELETE_WINDOW", self.close)
        if WINDOWS:
            self.iconbitmap(str(HERE / "assets" / "icon.ico"))
            self.after(100, lambda: own_pin(self, "Tapelift", "tapelift", HERE / "assets" / "icon.ico"))
        else:
            self.icon = tkinter.PhotoImage(file=str(HERE / "assets" / "icon.png"))
            self.iconphoto(True, self.icon)
        self.jobs, self.events = queue.Queue(), queue.Queue()
        self.ready = threading.Event()
        self.folder = saved_folder()
        self.songs = []  # the rows in the list
        self.later = []  # (video id, title, folder) of songs that don't have a row yet
        self.reading = False
        self.last_link = None

        for color in STRIPES:
            ctk.CTkFrame(self, height=5, corner_radius=0, fg_color=color).pack(fill="x")
        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=26, pady=(20, 18))

        ctk.CTkLabel(box, text="Paste a YouTube link", text_color=INK, font=bold(24)).pack(anchor="w")
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", pady=(12, 4))
        self.link = ctk.CTkEntry(row, height=46, corner_radius=10, fg_color=LABEL, border_color=EDGE, text_color=INK,
                                 placeholder_text="A song or a whole playlist", placeholder_text_color=FADED,
                                 font=(FONT, 14))
        self.link.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.button = ctk.CTkButton(row, text="Get MP3", width=116, height=46, corner_radius=10, fg_color=BLUE,
                                    hover_color=BLUE_DARK, text_color="#ffffff", text_color_disabled="#dfe5ff",
                                    font=bold(14), command=self.start)
        self.button.pack(side="left")
        self.status = ctk.CTkLabel(box, text="", text_color=FADED, font=(FONT, 13), anchor="w", height=24)
        self.status.pack(fill="x", pady=(0, 4))

        foot = ctk.CTkFrame(box, fg_color="transparent")
        foot.pack(side="bottom", fill="x", pady=(12, 0))
        self.where = ctk.CTkLabel(foot, text="", text_color=FADED, font=(FONT, 12), anchor="w", width=60)
        self.where.pack(side="left", fill="x", expand=True)
        buttons = []
        for text, command in ("Clear list", self.clear), ("Change folder", self.pick_folder), ("Open folder", self.open_folder):
            buttons.append(ctk.CTkButton(foot, text=text, width=100, height=32, corner_radius=8, fg_color="transparent",
                                         hover_color=LABEL, border_width=1, border_color=EDGE, text_color=INK,
                                         font=(FONT, 12), command=command))
            buttons[-1].pack(side="right", padx=(8, 0))
        self.clear_button = buttons[0]

        self.list = ctk.CTkScrollableFrame(box, fg_color="transparent", corner_radius=0, scrollbar_button_color=SHELL,
                                           scrollbar_button_hover_color=FADED)
        self.list.pack(fill="both", expand=True)
        if tkinter.TkVersion >= 9:  # on Mac and Linux: customtkinter 6.0.0 only knows how Tk 8 scrolls
            self.list._parent_canvas.configure(yscrollincrement=1)
            self.bind_all("<MouseWheel>", lambda e: self.scroll(e.delta // 2))
            self.bind_all("<TouchpadScroll>", lambda e: self.scroll(((e.delta & 0xFFFF) ^ 0x8000) - 0x8000))  # the last 16 bits are up and down
        self.empty = ctk.CTkLabel(self.list, text="Your songs show up here.\nYou can keep adding links while others download.",
                                  text_color=FADED, font=(FONT, 13), justify="center")
        self.empty.pack(pady=70)
        self.more = ctk.CTkLabel(self.list, text="", text_color=FADED, font=(FONT, 13))
        self.show_folder()

        self.link.bind("<Return>", lambda _: self.start())
        # A pasted link replaces the old one instead of joining onto it.
        self.link.bind("<<Paste>>", lambda _: self.link.delete(0, "end"))
        self.bind("<FocusIn>", self.fill_from_clipboard)
        threading.Thread(target=self.prepare, daemon=True).start()
        for _ in range(WORKERS):
            threading.Thread(target=self.work, daemon=True).start()
        self.after(50, self.poll)

    # ---------- the window ----------
    def fill_from_clipboard(self, event):
        """Coming back with a copied YouTube link fills the empty box."""
        if event.widget is not self or self.link.get():
            return
        try:
            text = self.clipboard_get().strip()
        except Exception:  # empty, or an image
            return
        if len(text) < 300 and text != self.last_link and (downloader.video_id(text) or downloader.playlist_id(text)):
            self.link.insert(0, text)

    def scroll(self, pixels):
        canvas = self.list._parent_canvas
        if canvas.yview() != (0.0, 1.0):
            canvas.yview_scroll(-pixels, "units")

    def say(self, text, color=FADED):
        self.status.configure(text=text, text_color=color)

    def show_folder(self):
        name = str(self.folder)
        home = str(Path.home())
        name = "~" + name[len(home):] if name.startswith(home) and not WINDOWS else name
        self.where.configure(text="Saves to " + (name if len(name) < 34 else "..." + name[-31:]))

    def pick_folder(self):
        chosen = filedialog.askdirectory(parent=self, initialdir=self.folder, title="Where should songs go?")
        if chosen:
            self.folder = Path(chosen)
            SETTINGS.write_text(json.dumps({"folder": str(self.folder)}), "utf-8")
            self.show_folder()
            if self.busy():
                self.say("Songs you add from now on go there.")

    def open_folder(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        show(self.folder)

    def busy(self):
        return [s for s in self.songs if s.state in ("waiting", "working")]

    def clear(self):
        """Cancels everything while songs are waiting or downloading. After that it empties the list."""
        if self.busy():
            self.later.clear()
            for song in self.busy():
                song.stop()
        else:
            for song in self.songs:
                song.destroy()
            self.songs.clear()
            self.empty.pack(pady=70)
            self.list.configure(scrollbar_button_color=SHELL)
            self.say("")
        self.refresh()

    def refresh(self):
        """Gives the next songs a row, drops the oldest saved ones from a very long list, and names the button."""
        while self.later and sum(s.state == "waiting" for s in self.songs) < WAITING:
            self.show_song(*self.later.pop(0))
        for song in [s for s in self.songs if s.state == "done"][:max(0, len(self.songs) - ROWS)]:
            self.songs.remove(song)
            song.destroy()
        self.more.pack_forget()
        if self.later:
            self.more.configure(text=f"and {len(self.later)} more")
            self.more.pack(pady=(2, 10))
        self.clear_button.configure(text="Cancel all" if self.busy() else "Clear list")

    def add(self, vid, title):
        """Returns False if the song is already in the list and doesn't need another go."""
        for song in self.songs:
            if (song.vid, song.folder) == (vid, self.folder):
                if song.state in ("failed", "cancelled"):
                    song.wait()
                    return True
                return False
        if any((vid, self.folder) == (v, f) for v, _, f in self.later):
            return False
        self.later.append((vid, title, self.folder))
        return True

    def show_song(self, vid, title, folder):
        if not self.songs:
            self.empty.pack_forget()
            self.list.configure(scrollbar_button_color=EDGE)  # slow on a Mac, so not for every row
        song = Song(self, vid, title, folder)
        song.pack(fill="x", pady=(0, 8), padx=(0, 6))
        self.songs.append(song)

    def start(self):
        link = self.link.get().strip()
        if not link or self.reading:
            return
        vid = downloader.video_id(link)
        if vid:
            if not self.add(vid, f"youtu.be/{vid}"):
                self.say("That one is already in the list.")
            else:
                self.say("Just this song. For the whole playlist, paste the playlist's own link." if downloader.IN_PLAYLIST.search(link) else "")
        elif downloader.playlist_id(link):
            self.reading = True
            self.button.configure(state="disabled")
            self.say("Reading the playlist...")
            threading.Thread(target=self.read_playlist, args=(link,), daemon=True).start()
        else:
            self.say("That's not a YouTube link to a song or playlist.", BAD)
            return
        self.last_link = link
        self.link.delete(0, "end")
        self.refresh()

    def close(self):
        if self.busy():
            if not messagebox.askyesno("Tapelift", "Songs are still downloading. Stop them and close?", parent=self):
                return
            self.clear()
        self.destroy()

    # ---------- other threads, which only talk to the window through events ----------
    def prepare(self):
        downloader.tidy()
        update_downloader()
        self.ready.set()

    def read_playlist(self, link):
        self.ready.wait()
        try:
            self.events.put(("playlist", None, downloader.playlist(link)))
        except downloader.DownloadError as error:
            self.events.put(("no playlist", None, str(error)))
        except Exception as error:
            self.events.put(("no playlist", None, f"Something went wrong: {downloader.friendly(error)}"))

    def work(self):
        self.ready.wait()
        while True:
            self.fetch(*self.jobs.get())

    def fetch(self, song, cancel):
        """Downloads one song. While the internet is away it holds on to the song, so a long list doesn't fail in seconds."""
        def tell(kind, value=None):
            self.events.put((kind, song, value, cancel))

        tell("progress", ("", 0))
        left = TRIES
        while True:
            began = time.time()
            try:
                if cancel.is_set():
                    raise downloader.Cancelled
                return tell("done", downloader.download(song.vid, song.folder, lambda *p: tell("progress", p), cancel.is_set))
            except downloader.Cancelled:
                return tell("cancelled")
            except downloader.Later as error:
                left -= 1 if time.time() - began < 30 else 5  # one video that hangs every time shouldn't hold up the rest for long
                if left <= 0:
                    return tell("failed", str(error))
                tell("later", f"{error} Trying again...")
                cancel.wait(error.wait)
            except downloader.DownloadError as error:
                return tell("failed", str(error))
            except Exception as error:
                return tell("failed", f"Something went wrong: {downloader.friendly(error)}")

    def poll(self):
        try:
            while not self.events.empty():
                self.hear(*self.events.get())
        finally:  # one bad event must not stop the list
            self.after(50, self.poll)

    def hear(self, kind, song, value, cancel=None):
        if song and (song not in self.songs or cancel is not song.cancel):  # from before it was cleared or started again
            return
        if kind in ("progress", "later"):
            if not song.cancel.is_set():
                song.progress(*value) if kind == "progress" else song.set("working", value)
            return
        if kind == "done":
            song.path, had = value
            song.set("done", "Already in your folder" if had else "Saved", GOOD, "Show in folder")
        elif kind == "cancelled":
            song.set("cancelled", "Cancelled", button="Try again")
        elif kind == "failed":
            song.set("failed", value, BAD, "Try again")
        else:
            self.reading = False
            self.button.configure(state="normal")
            if kind == "no playlist":
                self.say(value, BAD)
            else:
                name, songs, more = value
                new = sum(self.add(*s) for s in songs)
                self.say(f"Added {new} {'song' if new == 1 else 'songs'} from {name[:40]}" + (f". Only the first {downloader.PLAYLIST_MAX} fit." if more else ""))
        self.refresh()


if __name__ == "__main__":
    if WINDOWS:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("tapelift")
    App().mainloop()
