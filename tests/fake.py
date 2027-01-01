"""Made-up songs and a pretend internet, so a design can be looked at and tried without YouTube. Never ships."""
import math
import random
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QEventLoop, QMimeData, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient

import downloader
import songs as engine
import system

FOLDER = Path.home() / "Music"
SONGS = [("Paper Boats", "Lena Fox", 192), ("Night Bus Home", "The Ordinary Days", 245), ("Sugar in the Gas Tank", "Rosie and the Rockets", 168), ("Slow Elevator", "Milo Park", 216),
         ("Kitchen Disco", "DJ Marmalade", 321), ("Cold Pizza, Warm Heart", "Saturday Club", 179), ("Lighthouse", "Ada Winter", 284), ("Two Left Feet", "Brass Street Band", 183),
         ("Satellite", "Nova Kid", 207), ("Rain on the Tent", "Quiet Hours", 370), ("Gravel Roads", "Hank Dalton", 231), ("Bubblegum Static", "Pixel Parade", 151)]
HARD = [("The Unbelievably Long and Winding Song Title That Somebody Thought Was a Good Idea (Official Lyric Video) [Remastered in 4K] feat. Absolutely Everyone", "The Very Long Named Orchestra of the Northern Seaside Towns", 4521),
        ("أغنية المطر الهادئ", "نور الصباح", 233), ("שיר של בוקר", "להקת הים", 201), ("夜明けのバス停", "青い自転車", 254), ("बारिश की पहली बूंद", "सुबह का सफ़र", 219),
        ("🔥🎧 SUMMER MIX 2026 🌴 (no copyright)", "chill beats 24/7", 10937), ("X", "Y", 7), ('a/b\\c:d*e?"f"<g>|h & Co. \'quoted\'', "Käthe Ångström-Łukasiewicz", 199)]


def cover(i):
    """A made-up album picture in the size YouTube sends: 320x180, with the main thing in the middle square."""
    i %= 12
    im = QImage(320, 180, QImage.Format.Format_RGB32)
    p = QPainter(im)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    r = random.Random(i * 7 + 3)

    def fill(*colors, flat=False):
        g = QLinearGradient(0, 0, 320 if flat else 0, 180)
        for n, c in enumerate(colors):
            g.setColorAt(n / max(1, len(colors) - 1), QColor(c))
        p.fillRect(0, 0, 320, 180, QBrush(g))

    def shape(color, *points):
        p.setBrush(QColor(color))
        p.drawPolygon(QPolygonF([QPointF(*q) for q in points]))

    def dot(color, x, y, size):
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(x, y), size, size)

    if i == 0:
        fill("#bfe8e6", "#f7f3e8")
        for y, c in (112, "#2aa198"), (134, "#1b7f8c"), (156, "#125e73"):
            path = QPainterPath(QPointF(0, y))
            for x in range(0, 320, 40):
                path.quadTo(x + 20, y - 14, x + 40, y)
            path.lineTo(320, 180), path.lineTo(0, 180)
            p.setBrush(QColor(c)), p.drawPath(path)
        for x, y, k in (160, 108, 1.2), (96, 122, .7), (232, 126, .6):
            shape("#ffffff", (x - 34 * k, y - 8 * k), (x + 34 * k, y - 8 * k), (x + 18 * k, y + 12 * k), (x - 18 * k, y + 12 * k)), shape("#e9eef0", (x, y - 44 * k), (x + 24 * k, y - 10 * k), (x - 24 * k, y - 10 * k))
    elif i == 1:
        fill("#0b1030", "#1f2a5c")
        for _ in range(40):
            dot("#5566a8", r.uniform(0, 320), r.uniform(0, 90), r.uniform(.5, 1.6))
        p.setBrush(QColor("#d8452e")), p.drawRoundedRect(QRectF(82, 70, 156, 72), 12, 12)
        for x in range(4):
            p.setBrush(QColor("#ffd76a")), p.drawRoundedRect(QRectF(92 + x * 36, 82, 28, 26), 4, 4)
        p.fillRect(QRectF(0, 146, 320, 34), QColor("#070a1c"))
        dot("#111", 116, 144, 13), dot("#777", 116, 144, 5), dot("#111", 206, 144, 13), dot("#777", 206, 144, 5)
    elif i == 2:
        fill("#ff9ac1", "#ff7aa8")
        for _ in range(90):
            dot("#ffffff", r.uniform(0, 320), r.uniform(0, 180), r.uniform(1, 3.4))
        dot("#e5203a", 160, 90, 52), dot("#ff5d6c", 144, 74, 14)
        p.fillRect(QRectF(154, 18, 12, 30), QColor("#3c1a26"))
    elif i == 3:
        fill("#efe6d2", "#e2d3b2")
        for x in range(8):
            p.fillRect(QRectF(88 + x * 19, 24, 9, 132), QColor("#c0a878"))
        p.fillRect(QRectF(156, 24, 8, 132), QColor("#33291b")), shape("#c4502c", (160, 50), (186, 88), (134, 88)), shape("#33291b", (160, 134), (134, 96), (186, 96))
    elif i == 4:
        fill("#100818", "#2a0f3a")
        colors = "#ff3d81", "#ffd23d", "#3de0ff", "#9b5cff", "#ffffff", "#3dff9e"
        for a in range(-6, 7):
            for b in range(-6, 7):
                x, y = a * 11, b * 11
                if x * x + y * y < 66 ** 2:
                    p.setBrush(QColor(r.choice(colors)).darker(100 + int(1.4 * math.hypot(x + 20, y + 20)))), p.drawRect(QRectF(155 + x, 85 + y, 9.6, 9.6))
        p.fillRect(QRectF(159, 0, 2, 22), QColor("#888"))
    elif i == 5:
        fill("#19b5a5", "#0f8f86")
        dot("#c98a3a", 160, 92, 66), dot("#ffd35a", 160, 92, 57)
        for a in range(7):
            dot("#d63b2a", 160 + 36 * math.cos(a), 92 + 36 * math.sin(a * 1.7), 9)
        shape("#12a295", (160, 92), (240, 40), (240, 112))
    elif i == 6:
        fill("#27356b", "#c4617c", "#ffb27a")
        shape("#ffe9a8", (160, 58), (320, 20), (320, 92)), shape("#ffffff", (148, 52), (172, 52), (180, 150), (140, 150))
        p.fillRect(QRectF(144, 82, 32, 14), QColor("#d23c3c")), p.fillRect(QRectF(142, 116, 36, 14), QColor("#d23c3c")), p.fillRect(QRectF(0, 148, 320, 32), QColor("#1b2247"))
    elif i == 7:
        fill("#f2a33a", "#e5782a")
        for x, m in (126, -1), (194, 1):
            p.save(), p.translate(x, 92), p.rotate(12 * m)
            p.setBrush(QColor("#3a1c10")), p.drawEllipse(QRectF(-20, -48, 40, 62)), p.drawEllipse(QRectF(-15, 22, 30, 28))
            p.restore()
    elif i == 8:
        fill("#050608", "#0e1220")
        for _ in range(60):
            dot("#cfd6ea", r.uniform(0, 320), r.uniform(0, 180), r.uniform(.4, 1.3))
        g = QRadialGradient(146, 74, 70)
        g.setColorAt(0, QColor("#ffce8a")), g.setColorAt(1, QColor("#b8432b"))
        p.setBrush(QBrush(g)), p.drawEllipse(QPointF(160, 90), 44, 44)
        p.setBrush(Qt.BrushStyle.NoBrush), p.setPen(QPen(QColor("#f4e6c8"), 4)), p.translate(160, 90), p.rotate(-18), p.drawEllipse(QPointF(0, 0), 78, 18)
    elif i == 9:
        fill("#5b6f80", "#33434f")
        p.setPen(QPen(QColor(200, 220, 235, 120), 1.4))
        for _ in range(110):
            x, y = r.uniform(-10, 330), r.uniform(-10, 180)
            p.drawLine(QPointF(x, y), QPointF(x - 5, y + 15))
        p.setPen(Qt.PenStyle.NoPen), shape("#e8a33d", (160, 44), (238, 150), (82, 150)), shape("#7a4a16", (160, 84), (184, 150), (136, 150))
    elif i == 10:
        fill("#ffe2a6", "#f3b566")
        dot("#e2562f", 190, 66, 30)
        for y, c in (92, "#b98047"), (112, "#8c5a30"), (136, "#5c3a20"):
            path = QPainterPath(QPointF(0, y + 10))
            path.cubicTo(90, y - 26, 180, y + 34, 320, y - 8), path.lineTo(320, 180), path.lineTo(0, 180)
            p.setBrush(QColor(c)), p.drawPath(path)
    else:
        fill("#ff8fd0", "#7be7ff", flat=True)
        for y in range(0, 180, 6):
            for x in range(0, 320, 16):
                if r.random() < .5:
                    p.fillRect(QRectF(x + r.uniform(-6, 6), y, r.uniform(6, 26), 3), QColor(r.choice(("#ffffff", "#ff3fa4", "#24b8e6", "#3b1d5e"))))
    p.end()
    out = QBuffer()
    out.open(QBuffer.OpenModeFlag.WriteOnly)
    im.save(out, "JPG", 88)
    return bytes(out.data())


class Clipboard:
    """Pretends to be the clipboard, so nothing ever touches the real one."""
    def __init__(self, text=""):
        self.data = QMimeData()
        self.setText(text)

    def text(self): return self.data.text()
    def setText(self, text): self.data = QMimeData(); self.data.setText(text) if text else None
    def mimeData(self): return self.data
    def setMimeData(self, data): self.data = data
    def clear(self): self.data = QMimeData()


OPENED = []  # what the window wanted from the computer: ("play", path), ("show", path), ("copy", path), ("browse", link)
board = Clipboard()
system.clipboard = lambda: board
system.play = lambda path: OPENED.append(("play", Path(path)))
system.show = lambda path: OPENED.append(("show", Path(path)))
system.copy_file = lambda path: OPENED.append(("copy", Path(path)))
system.browse = lambda link: OPENED.append(("browse", link))
system.stay_awake = lambda on: None
engine.STAMP = Path(tempfile.gettempdir()) / "tapelift-check-update"  # the real one says when the downloader was last updated
engine.Songs.is_lost = lambda self, song, quiet=False: song.lost  # made-up songs have no file. For one that's gone: song.lost = True


def vid(i): return f"song{i:07d}"


def wait(ms):
    """Lets the window live for a moment. Not QTest.qWait: that one keeps every other thread waiting too."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def make(live=False, speed=1.0):
    """The list, empty. With live=True songs really go through their steps, from a pretend YouTube. Without it they stay as put() puts them."""
    if live:
        pretend(speed)
    s = engine.Songs(settings=None, start=False)
    s.folder = FOLDER
    if not live:
        s.ready, s.push = True, lambda: None  # nothing starts by itself
    if live:
        for job in s.prepare, s.look, s.look:
            threading.Thread(target=job, daemon=True).start()
    return s


def song(s, i, state="waiting", step="", fraction=0.0, problem="", had=False, lost=False, name=None, picture=True, playlist=None):
    """Made-up song number i in some state, not in the list yet."""
    title, artist, seconds = name or SONGS[i % len(SONGS)]
    x = engine.Song(vid(i), s.folder, title, artist, seconds, playlist)
    if picture:
        x.cover = cover(i)
    x.state, x.step, x.fraction, x.had, x.lost = state, step, fraction, had, lost
    if problem:
        s.fail(x, downloader.DownloadError(problem, "what the downloader said"))
    if state == "saved":
        x.path = s.folder / f"{''.join(c for c in x.title if c not in chr(92) + '/:*?<>|' + chr(34))[:120]}.mp3"
    return x


def put(s, *songs):
    """Puts these in the list, below what's there, the way the engine tells about it."""
    songs, at = list(songs), len(s.songs)
    s.songs += songs
    s.batch += songs
    for x in songs:
        x.turn = (1 if x.playlist else 0, next(s.numbers))
        if x.playlist:
            x.playlist.songs.append(x)
    s.going = any(x.busy for x in s.batch) or s.going
    s.added.emit(songs, at)
    s.count()
    return songs


def change(s, x, **values):
    """Changes a song and tells the window."""
    for key, value in values.items():
        setattr(x, key, value)
    s.changed.emit(x)
    s.count()


def make_list(s, reading=False, name="Songs for the drive home"):
    """A playlist in `lists`. Give it to song(playlist=...), or leave it reading."""
    p = engine.Playlist("PLabcdefghijklmnop")
    p.name, p.cover, p.reading = name, cover(6), reading
    s.lists.insert(0, p)
    s.grouped.emit(p)
    s.count()
    return p


def pretend(speed=1.0):
    """A pretend YouTube: song links song0000000 to song0000999, any playlist link, names after a moment, downloads in seconds.
    Numbers that are 7 more than a multiple of 12 are private."""
    def nap(t): time.sleep(t / speed)
    def number(code): return int(code[4:]) if code[4:].isdigit() else sum(code.encode())

    def look_up(kind, code):
        nap(.25)
        title, artist, _ = SONGS[number(code) % len(SONGS)]
        return ("Songs for the drive home", "Mixtape Sam", f"fake:{number(code)}") if kind == "playlist" else (title, artist, f"fake:{number(code)}")

    def get(link):
        nap(.15)
        return cover(number(link.split("/vi/")[1].split("/")[0]) if "/vi/" in link else int(link[5:]))

    def playlist(code):
        nap(1.5)
        return "Songs for the drive home", [(vid(i), *SONGS[i % len(SONGS)]) for i in range(24)], 2, False

    def download(code, folder, tell=lambda kind, value: None, cancelled=lambda: False, title="", log=None):
        n = number(code)
        title, artist, seconds = SONGS[n % len(SONGS)]
        nap(.6)
        tell("found", (title, artist, seconds))
        for step in range(41):
            if cancelled():
                raise downloader.Cancelled
            nap(.05 + (n % 3) * .02)
            tell("downloading", step / 40)
        tell("converting", None)
        nap(.8)
        if cancelled():
            raise downloader.Cancelled
        if n % 12 == 7:
            raise downloader.DownloadError("private", "Private video")
        return Path(folder) / f"{title}.mp3", False

    downloader.look_up, downloader.get, downloader.playlist, downloader.download, downloader.tidy, downloader.online = look_up, get, playlist, download, lambda: None, lambda: True
    engine.update_downloader, downloader.ask = lambda stamp: None, lambda *_: 1 / 0  # nothing asks the real internet
