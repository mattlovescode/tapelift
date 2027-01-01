"""The things that are different on Windows, Mac and Linux. Nothing in here may ever stop the app: if a system says no, it just doesn't happen."""
import ctypes
import getpass
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent, QDesktopServices, QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
SHOW = "Show in Finder" if MAC else "Show in folder"


# ---------- one Tapelift at a time ----------
class OnlyOne:
    """Two windows would write over each other's list. Started again, the first window comes to the front: ask `first` once, before making a window."""

    def __init__(self, name="tapelift"):
        self.name, self.window, self.server, self.mutex = f"{name}-{getpass.getuser()}", None, QLocalServer(), None
        end = time.monotonic() + 5  # the first one may still be starting, or is just closing
        while not (there := self.wave()) and not self.alone(name, time.monotonic() > end):
            time.sleep(0.1)
        self.first = not there
        if self.first:
            QLocalServer.removeServer(self.name)  # what a crash left behind
            self.server.newConnection.connect(self.visit)
            self.server.listen(self.name)

    def alone(self, name, anyway):
        """Nobody else has this name on Windows, or not any more, and now this one has it. The setup looks for it too. anyway: no more waiting."""
        if not WINDOWS:
            return True
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        mine = kernel.CreateMutexW(None, False, name)
        if ctypes.get_last_error() != 183 or anyway:
            self.mutex = mine
            return True
        kernel.CloseHandle(mine)  # at once: two that wait would take each other for the first one
        return False

    def wave(self):
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(300):
            return False
        if WINDOWS:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # the person started this one, so only this one may bring a window forward
        socket.write(os.environ.get("XDG_ACTIVATION_TOKEN", "").encode() + b"\n")  # the same thing on Wayland
        socket.waitForBytesWritten(3000)  # the first window can be busy, and on Windows it only hears this while this one is still here
        socket.disconnectFromServer()
        return True

    def visit(self):
        visitor = self.server.nextPendingConnection()
        visitor.disconnected.connect(visitor.deleteLater)
        visitor.readyRead.connect(lambda: self.come(bytes(visitor.readAll()).decode().strip()))

    def come(self, token=""):
        if token:
            os.environ["XDG_ACTIVATION_TOKEN"] = token
        if self.window:
            self.window.setWindowState(self.window.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
            self.window.show(), self.window.raise_(), self.window.activateWindow()


# ---------- songs are files ----------
no_player = lambda: None  # called, maybe from another thread, when nothing here plays an MP3. songs.py says so in the window


def play(path):
    """Opens a song in the person's own music player."""
    if WINDOWS:
        try:
            return os.startfile(path)
        except OSError:
            return no_player()

    def go():
        began = time.monotonic()
        try:
            code = subprocess.run(["open" if MAC else "xdg-open", str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        except OSError:  # no xdg-open
            code = 3
        if code in (1, 3, 4) and time.monotonic() - began < 5:  # small desktops wait for the player to end: a later code is the player's own
            no_player()
    threading.Thread(target=go, daemon=True).start()


def show(path):
    """Opens a folder, or the folder a song is in with the song selected."""
    if WINDOWS:
        subprocess.Popen(f'explorer /select,"{path}"') if path.is_file() else os.startfile(path)
    elif MAC:
        subprocess.Popen(["/usr/bin/open", *["-R"] * path.is_file(), str(path)])
    else:
        threading.Thread(target=show_on_linux, args=(path,), daemon=True).start()  # a file manager can take its time


def show_on_linux(path):
    """Asks the file manager to select the song. If that doesn't work, its folder just opens."""
    folder = path
    if path.is_file():
        folder, address = path.parent, encoded(path).replace(",", "%2C")  # dbus-send makes two files of one with a comma
        try:
            if subprocess.run(["dbus-send", "--session", "--dest=org.freedesktop.FileManager1", "--type=method_call", "--print-reply", "/org/freedesktop/FileManager1",
                               "org.freedesktop.FileManager1.ShowItems", f"array:string:{address}", "string:"], capture_output=True).returncode == 0:
                return
        except OSError:  # no dbus-send here
            pass
    try:
        subprocess.run(["xdg-open", str(folder)], capture_output=True)
    except OSError:
        pass


def encoded(path):
    return QUrl.fromLocalFile(str(path)).toString(QUrl.ComponentFormattingOption.FullyEncoded)


def browse(link):
    QDesktopServices.openUrl(QUrl(link))


def clipboard():
    """Always use this one: pictures and tests put a pretend clipboard here."""
    return QGuiApplication.clipboard()


def may_look():
    """Newer Macs can ask the person when an app looks at what's copied, and the app stands still until they answer. Then Tapelift doesn't look by itself."""
    if not MAC:
        return True
    board, word = mac(b"NSPasteboard", b"generalPasteboard"), b"accessBehavior"
    knows = mac(board, b"respondsToSelector:", ctypes.c_bool, ctypes.c_void_p, selector(word))
    return not knows or mac(board, word, ctypes.c_long) == 2  # always allowed. That's how it is so far


def as_file(*paths):
    """For a drag or the clipboard: real files, for folders, chats and video editors."""
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    return data


def copy_file(path):
    data = as_file(path)
    if not (WINDOWS or MAC):  # the file managers of Mint, Xfce, MATE and Ubuntu 22.04 only paste this
        for kind in "gnome", "mate":
            data.setData(f"x-special/{kind}-copied-files", f"copy\n{encoded(path)}".encode())
    clipboard().setMimeData(data)


# ---------- what the person asked their computer for ----------
def wishes():
    """(less motion, how much bigger text should be, more contrast). Ask at the start and each time the app becomes active. On Linux it takes a moment."""
    try:
        return windows_wishes() if WINDOWS else mac_wishes() if MAC else linux_wishes()
    except Exception:
        return False, 1.0, False


def windows_wishes():
    import winreg
    from ctypes import wintypes

    class Contrast(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("flags", wintypes.DWORD), ("name", wintypes.LPWSTR)]

    ask, moves, contrast = ctypes.windll.user32.SystemParametersInfoW, wintypes.BOOL(1), Contrast(ctypes.sizeof(Contrast))
    ask(0x1042, 0, ctypes.byref(moves), 0)  # Settings, Accessibility, Visual effects, Animation effects
    ask(0x42, contrast.size, ctypes.byref(contrast), 0)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility") as key:
            bigger = winreg.QueryValueEx(key, "TextScaleFactor")[0] / 100
    except OSError:  # never changed
        bigger = 1.0
    return not moves.value, min(max(bigger, 1.0), 2.25), bool(contrast.flags & 1)


def selector(name):
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    objc.sel_registerName.restype = ctypes.c_void_p
    return objc.sel_registerName(name)


def mac(target, name, gives=ctypes.c_void_p, *values):
    """Asks something of a thing in macOS itself, or of a class by its name. Each value comes with its kind."""
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    objc.objc_getClass.restype = ctypes.c_void_p
    ask = ctypes.CFUNCTYPE(gives, ctypes.c_void_p, ctypes.c_void_p, *values[::2])(("objc_msgSend", objc))
    return ask(objc.objc_getClass(target) if isinstance(target, bytes) else target, selector(name), *values[1::2])


def mac_wishes():
    space = mac(b"NSWorkspace", b"sharedWorkspace")
    return mac(space, b"accessibilityDisplayShouldReduceMotion", ctypes.c_bool), 1.0, mac(space, b"accessibilityDisplayShouldIncreaseContrast", ctypes.c_bool)


def mac_bar(window, ground):
    """The title bar gets this color, and its words and buttons the ones that go with it."""
    it, number = mac(ctypes.c_void_p(int(window.winId())), b"window"), ctypes.c_double
    color = mac(b"NSColor", b"colorWithSRGBRed:green:blue:alpha:", ctypes.c_void_p, number, ground.redF(), number, ground.greenF(), number, ground.blueF(), number, 1.0)
    name = ctypes.c_void_p.in_dll(ctypes.CDLL("/System/Library/Frameworks/AppKit.framework/AppKit"), "NSAppearanceNameDarkAqua" if ground.lightness() < 128 else "NSAppearanceNameAqua")
    mac(it, b"setAppearance:", None, ctypes.c_void_p, mac(b"NSAppearance", b"appearanceNamed:", ctypes.c_void_p, ctypes.c_void_p, name))
    mac(it, b"setBackgroundColor:", None, ctypes.c_void_p, color)
    mac(it, b"setTitlebarAppearsTransparent:", None, ctypes.c_bool, True)


def linux_wishes():
    asked = [subprocess.Popen(["gsettings", "get", f"org.gnome.desktop.{what}", key], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
             for what, key in (("interface", "enable-animations"), ("interface", "text-scaling-factor"), ("a11y.interface", "high-contrast"))]
    try:
        moves, bigger, contrast = (one.communicate(timeout=2)[0].strip() for one in asked)
    finally:
        for one in asked:
            one.kill()
    here = QGuiApplication.platformName() == "wayland" and re.fullmatch(r"\d+(\.\d+)?", bigger)  # with X11 Qt makes everything bigger by itself
    return moves == "false", min(max(float(bigger), 1.0), 2.25) if here else 1.0, contrast == "true"


def blind():
    """With Wayland a window never learns where it is. When it grows out of the screen, GNOME pushes it back by itself, but others don't."""
    return QGuiApplication.platformName() == "wayland" and "GNOME" not in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def pulling():
    """A mouse button is down, maybe on the window's edge or its title bar: Qt doesn't know about those."""
    if MAC:
        return bool(mac(b"NSEvent", b"pressedMouseButtons", ctypes.c_ulong))
    return WINDOWS and bool((ctypes.windll.user32.GetAsyncKeyState(1) | ctypes.windll.user32.GetAsyncKeyState(2)) & 0x8000)


def speak(widget, text, now=False):
    """Says something to people with a screen reader. Nobody else notices."""
    if text and QAccessible.isActive():
        event = QAccessibleAnnouncementEvent(widget, text)
        event.setPoliteness(QAccessible.AnnouncementPoliteness.Assertive if now else QAccessible.AnnouncementPoliteness.Polite)
        QAccessible.updateAccessibility(event)


# ---------- while songs are downloading ----------
awake = None  # on Linux the program that does it, or True if there's none. On a Mac the thing that has to be handed back


def mac_work(on):
    """The Mac stays awake, and it doesn't put Tapelift itself to sleep either when other windows cover it ("App Nap"). caffeinate would only do the first."""
    info = mac(b"NSProcessInfo", b"processInfo")
    if on:
        why = mac(b"NSString", b"stringWithUTF8String:", ctypes.c_void_p, ctypes.c_char_p, b"Songs are downloading")
        return mac(mac(info, b"beginActivityWithOptions:reason:", ctypes.c_void_p, ctypes.c_uint64, 0xFFFFFF, ctypes.c_void_p, why), b"retain")  # NSActivityUserInitiated
    mac(info, b"endActivity:", None, ctypes.c_void_p, awake), mac(awake, b"release", None)


def stay_awake(on):
    """A long list goes on while nobody is there. Only the screen may turn off."""
    global awake
    if on == bool(awake):
        return
    if WINDOWS:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
        awake = on
    elif MAC:
        awake = mac_work(on)
    elif on:
        lock = ["systemd-inhibit", "--what=idle:sleep", "--who=Tapelift", "--why=Songs are downloading"]
        if "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper() and shutil.which("gnome-session-inhibit"):  # GNOME doesn't look at systemd's locks
            lock = ["gnome-session-inhibit", "--app-id", "tapelift", "--reason", "Songs are downloading", "--inhibit", "suspend"]
        try:
            awake = subprocess.Popen([*lock, "tail", "-f", f"--pid={os.getpid()}", "/dev/null"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:  # a Linux without systemd
            awake = True
    else:
        if awake is not True:
            awake.terminate()
        awake = None


def guid(text):
    return (ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le)


def method(thing, number, *kinds):
    """Method number so many of a Windows COM object."""
    table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return lambda *values: ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[number])(thing, *values)


class Taskbar:
    """The bar on the button in the Windows taskbar, and a number on the icon everywhere. Make it once the window is shown."""

    def __init__(self, window):
        self.window, self.it, self.last = window, None, None
        if WINDOWS:
            it, make = ctypes.c_void_p(), ctypes.windll.ole32.CoCreateInstance
            make.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
            if make(guid("56fdf344-fd6d-11d0-958a-006097c9a090"), None, 1, guid("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf"), ctypes.byref(it)) == 0:
                method(it, 3)()
                self.it = it

    def show(self, fraction=None, held=False):
        """How far along the list is, 0 to 1, or None for no bar. Yellow while nothing can be downloaded. Cheap to call often."""
        now = (0, 0) if fraction is None else (8 if held else 2, max(1, round(fraction * 100)))
        if self.it and now != self.last:
            self.last, window = now, ctypes.c_void_p(int(self.window.winId()))
            if fraction is not None:
                method(self.it, 9, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64)(window, now[1], 100)
            method(self.it, 10, ctypes.c_void_p, ctypes.c_int)(window, now[0])

    shown = 0

    @classmethod
    def number(cls, n):
        if n != cls.shown:
            cls.shown = n
            QGuiApplication.instance().setBadgeNumber(n)


def own_pin(window, name, number, icon, script):
    """Pinned to the Windows taskbar, this window would open plain Python. This says what to open instead. Call it once the window is shown."""
    class Key(ctypes.Structure):
        _fields_ = [("group", ctypes.c_ubyte * 16), ("number", ctypes.c_uint32)]

    class Text(ctypes.Structure):
        _fields_ = [("kind", ctypes.c_uint64), ("text", ctypes.c_wchar_p), ("rest", ctypes.c_void_p)]

    store = ctypes.c_void_p()
    if ctypes.windll.shell32.SHGetPropertyStoreForWindow(ctypes.c_void_p(int(window.winId())), guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), ctypes.byref(store)):
        return False
    put = method(store, 6, ctypes.c_void_p, ctypes.c_void_p)
    parts = (2, f'"{sys.executable}" "{script}"'), (4, name), (3, f"{icon},0"), (5, number)  # the last one makes Windows look at the others
    good = [put(ctypes.byref(Key(guid("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), n)), ctypes.byref(Text(31, text))) == 0 for n, text in parts]
    method(store, 2)()
    return all(good)
