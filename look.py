"""Colors, fonts, drawing, movement, and the small parts every window needs. Everything here was tried with Qt 6.9.3."""
import ctypes
import gc
import math
import os
import re
import sys
import threading
from pathlib import Path

import PySide6
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QDrag, QFont, QFontDatabase, QIcon, QImage, QKeySequence, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QApplication, QLineEdit

import system

ASSETS = Path(__file__).resolve().parent / "assets"
STRIPES = [QColor(c) for c in ("#ff5a1f", "#ffc53d", "#2447f5")]  # from top to bottom, as on the banner

# name       light      dark       what it's for
COLORS = """
shell        #e8ebf0    #12141c    the window itself
paper        #ffffff    #1c1f2b    a surface with things on it
rule         #cfd5df    #323748    lines and edges nobody has to see
edge         #71829f    #666f91    edges people do have to see: the link box, an outlined button, the scroll bar (3 to 1)
ink          #14161f    #f2f4f8    text
faded        #565e70    #a0a8ba    less important text (4.5 to 1)
blue         #2447f5    #3f5efb    the one main button, with `on blue` text
blue over    #1636d6    #5570ff    the same with the mouse over it
on blue      #ffffff    #ffffff
link         #2447f5    #8fa2ff    words you can press
ring         #2447f5    #a9b8ff    the ring around what has the keyboard
orange       #ff5a1f    #ff5a1f    something is moving now. Never as text on light
yellow       #ffc53d    #ffc53d    never alone on light
progress     #f54100    #ff5a1f    a progress bar, on `track`
track        #e8ebf0    #323748
good         #0a7347    #5fd6a0    words for what went well
bad          #c2261b    #ff9b8f    words for what didn't
glass        #14161f    #0a0b10    the window in the cassette
tape         #5c4033    #5c4033
hub          #ffffff    #f2f4f8
"""
TABLE = {line[:13].strip(): line[13:].split()[:2] for line in COLORS.strip().splitlines()}
C = {name: QColor(light) for name, (light, _) in TABLE.items()}  # the colors of now. Always read them from here while painting


def follow_colors(app, changed=lambda: None):
    """Keeps C and the palette right: light, dark, the contrast themes of Windows and more contrast on a Mac, also when the person switches while the app is open."""
    last = [False]

    def more_contrast():
        return not sys.platform.startswith("linux") and system.wishes()[2]

    def theirs(number):  # not from QPalette(): that one has our own colors by now, and its Highlight is never the theme's
        c = ctypes.windll.user32.GetSysColor(number)
        return QColor(c & 255, c >> 8 & 255, c >> 16 & 255)

    def swap(*_):
        palette, dark, last[0] = QPalette(), app.styleHints().colorScheme() == Qt.ColorScheme.Dark, more_contrast()
        C.update({name: QColor(both[dark]) for name, both in TABLE.items()})
        if last[0] and system.WINDOWS:
            for names, number in (("shell,paper,glass,track", 5), ("ink,faded,rule,edge,good,bad", 8), ("link", 26), ("blue,blue over,ring,progress,orange", 13), ("on blue", 14)):
                C.update({name: theirs(number) for name in names.split(",")})
        elif last[0]:
            C.update(rule=C["edge"], edge=C["faded"], faded=C["ink"])
        for role, name in ((QPalette.ColorRole.Window, "shell"), (QPalette.ColorRole.Base, "paper"), (QPalette.ColorRole.AlternateBase, "shell"), (QPalette.ColorRole.Button, "paper"), (QPalette.ColorRole.ToolTipBase, "paper"),
                           (QPalette.ColorRole.WindowText, "ink"), (QPalette.ColorRole.Text, "ink"), (QPalette.ColorRole.ButtonText, "ink"), (QPalette.ColorRole.ToolTipText, "ink"), (QPalette.ColorRole.PlaceholderText, "faded"),
                           (QPalette.ColorRole.Highlight, "blue"), (QPalette.ColorRole.HighlightedText, "on blue"), (QPalette.ColorRole.Link, "link"), (QPalette.ColorRole.Mid, "edge")):
            palette.setColor(role, C[name])
        app.setPalette(palette)
        changed()

    def look_again(state):  # from one contrast theme to another Qt doesn't tell
        if state == Qt.ApplicationState.ApplicationActive and (last[0] or more_contrast()):
            swap()

    app.styleHints().colorSchemeChanged.connect(swap)
    app.applicationStateChanged.connect(look_again)
    swap()


# ---------- letters ----------
BIGGER = 1.0  # Windows can ask for bigger text. font() already takes care of it: so no heights that can't grow


def load_fonts():
    global BIGGER
    for file in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(file))
    BIGGER = system.wishes()[1] if system.WINDOWS else 1.0


def font(pixels, weight=500, wide=False, digits=False):
    """Tapelift's own letters: 500, 600 or 700. wide=True is the big extra bold one from the banner, for very few words.
    Letters it doesn't have, like Japanese or Arabic, come from the system by themselves. digits=True keeps numbers in place while they change."""
    f = QFont(["Tapelift Display"] if wide else ["Tapelift Text"])
    f.setPixelSize(round(pixels * BIGGER))
    f.setWeight(QFont.Weight(800 if wide else weight))
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    if wide:
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 97.5)
    if digits:
        try:
            f.setFeature(QFont.Tag("tnum"), 1)
        except TypeError:  # PySide6 6.8: what an ARM Linux from before 2024 gets
            pass
    return f


def one_line(p, rect, text, letters, color):
    """One line, cut with an ellipsis, always from the left of rect, also Arabic and Hebrew. Returns True if it was cut: then it needs a tooltip."""
    p.setFont(letters)
    p.setPen(color)
    text = " ".join(text.split())
    shown = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width()))
    p.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine, shown)
    return shown != text


# ---------- shapes ----------
def snap(rect, dpr):
    """Moves the edges inward to whole screen pixels, so a line isn't smeared over two at 125 or 150 percent."""
    x, y = (math.ceil(v * dpr - 0.01) / dpr for v in (rect.left(), rect.top()))
    r, b = (math.floor(v * dpr + 0.01) / dpr for v in (rect.right(), rect.bottom()))
    return QRectF(x, y, r - x, b - y)


def card(p, widget, rect, radius, fill=None, line=None, thick=1):
    """A rounded box, sharp on every screen, exactly inside rect. rect is in the widget's own numbers."""
    dpr, window, rect = widget.devicePixelRatioF(), widget.window(), QRectF(rect)
    corner = rect.topLeft().toPoint()
    away = QPointF(widget.mapTo(window, corner)) - QPointF(corner)
    r = snap(rect.translated(away), dpr).translated(-away)
    if line:
        w = max(1, round(thick * dpr)) / dpr
        r = r.adjusted(w / 2, w / 2, -w / 2, -w / 2)
        p.setPen(QPen(line, w))
    else:
        p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fill if fill else Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r, radius, radius)


def cover(jpeg, width, height, radius, dpr):
    """A song's picture (the bytes in song.cover) with round corners, cut to fit, as a QPixmap. None if it's broken.
    Takes a fifth of a millisecond: make it once for each size and screen (dpr = widget.devicePixelRatioF()) and keep it."""
    image = QImage.fromData(jpeg) if jpeg else QImage()
    if image.isNull():
        return None
    w, h = round(width * dpr), round(height * dpr)
    small = image.scaled(QSize(w, h), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
    small = small.copy((small.width() - w) // 2, (small.height() - h) // 2, w, h)
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(0)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(small)
    p.drawRoundedRect(0, 0, w, h, radius * dpr, radius * dpr)
    p.end()
    done = QPixmap.fromImage(out)
    done.setDevicePixelRatio(dpr)
    return done


# ---------- movement ----------
CALM = [False]  # the person asked their computer for less motion


class Slide(QVariantAnimation):
    """A number that glides to where it should be. Calls draw(value) while it moves and never otherwise. Jumps when CALM."""

    def __init__(self, parent, draw, start=0.0, ms=180, curve=QEasingCurve.Type.OutCubic):
        super().__init__(parent)
        self.now, self.ms, self.draw = start, ms, draw
        self.setEasingCurve(curve)
        self.valueChanged.connect(self.step)

    def step(self, value):
        if value is not None:
            self.now = value
            self.draw(value)

    def to(self, value, ms=None):
        self.stop()
        if CALM[0] or value == self.now:
            return self.step(value)
        self.setStartValue(float(self.now))
        self.setEndValue(float(value))
        self.setDuration(ms or self.ms)
        self.start()


class Loop(QObject):
    """Something that goes round while songs come in: draw(0..1) again and again. Stands still when CALM or when nobody can see it."""

    def __init__(self, widget, draw, ms=2400):
        super().__init__(widget)
        self.widget, self.wanted, self.handle = widget, False, None
        self.turn = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=ms, loopCount=-1)
        self.turn.valueChanged.connect(lambda value: self.look() if CALM[0] else draw(value))

    def run(self, on):
        self.wanted = on
        self.look()

    def look(self):
        top = self.widget.window()
        handle = top.windowHandle()
        if handle and handle is not self.handle:
            self.handle = handle
            handle.installEventFilter(self)
            top.installEventFilter(self)
        go = self.wanted and not CALM[0] and self.widget.isVisible() and not top.isMinimized() and bool(handle) and handle.isExposed()
        if go != (self.turn.state() == QVariantAnimation.State.Running):
            self.turn.start() if go else self.turn.stop()

    def eventFilter(self, thing, e):
        if e.type() in (QEvent.Type.Expose, QEvent.Type.WindowStateChange):
            self.look()
        return False


# ---------- parts ----------
KEYS = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)


class Press(QAbstractButton):
    """A button you paint yourself (paintEvent, sizeHint), but a real one for the keyboard and for screen readers. Draw a ring when `ring` is True."""

    def __init__(self, parent=None, text=""):
        super().__init__(parent)
        self.keys = False
        self.setText(text)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    @property
    def ring(self):
        return self.keys and self.hasFocus()

    def focusInEvent(self, e):
        self.keys = e.reason() in KEYS or self.keys and e.reason() == Qt.FocusReason.ActiveWindowFocusReason
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()

    def keyPressEvent(self, e):
        self.keys = True
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):  # Qt only knows the space bar here
            return self.click()
        super().keyPressEvent(e)


class LinkBox(QLineEdit):
    """What gets pasted never sticks to what was there. Paste calls pasted(text) with the keyboard and with the right-click menu."""

    def __init__(self, parent=None, pasted=lambda text: None):
        super().__init__(parent)
        self.pasted = pasted
        self.setAcceptDrops(False)  # the window takes drops: the box would put them in the middle of the text
        self.setAccessibleName("YouTube link")

    def keyPressEvent(self, e):
        self.pasted(system.clipboard().text()) if e.matches(QKeySequence.StandardKey.Paste) else super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        menu = self.createStandardContextMenu()
        for action in menu.actions():
            if action.objectName() == "edit-paste":
                action.triggered.disconnect()
                action.setEnabled(True)
                action.triggered.connect(lambda: self.pasted(system.clipboard().text()))
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(e.globalPos())


def dropped_text(data):
    """The web addresses or the text in something that's dragged in, or ''."""
    return " ".join(u.toString() for u in data.urls() if u.scheme() in ("http", "https")) or (data.text() if not data.hasUrls() else "")


class DropIn:
    """Put it before QWidget: class Window(DropIn, QWidget). Calls self.dropped(text) and self.hover(True or False)."""

    def __init__(self, *args, **more):
        super().__init__(*args, **more)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e):
        if e.source() is None and re.search(r"youtu\.?be", dropped_text(e.mimeData()), re.I):  # source() is one of our own when a song is dragged out
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept() if e.possibleActions() & Qt.DropAction.CopyAction else e.acceptProposedAction()
            self.hover(True)

    def dragLeaveEvent(self, _):
        self.hover(False)

    def dropEvent(self, e):
        self.hover(False)
        e.acceptProposedAction()
        self.dropped(dropped_text(e.mimeData()))


def drag_song(widget, songs, song, picture=None):
    """Drags the MP3 out, into a folder, a chat or a video editor. Always a copy: with a move, Explorer would take it out of the Music folder."""
    if song.state == "saved" and not songs.is_lost(song):
        drag = QDrag(widget)
        drag.setMimeData(system.as_file(song.path))
        if picture:
            drag.setPixmap(picture)
            drag.setHotSpot(picture.deviceIndependentSize().toSize().scaled(12, 12, Qt.AspectRatioMode.IgnoreAspectRatio).width() * QPointF(1, 1).toPoint())
        drag.exec(Qt.DropAction.CopyAction)


# ---------- the app itself ----------
def make_app():
    """Name and icon on every system, the same look everywhere, our letters and colors."""
    if system.WINDOWS:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("tapelift")
    elif not system.MAC:
        for file in Path(PySide6.__file__).parent.glob("Qt/lib/libx*"):  # what the installer put there because the system lacks it
            try:
                ctypes.CDLL(str(file))  # Qt finds these by itself, but not what they need from each other
            except OSError:
                pass
        if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
            os.environ.setdefault("QT_QPA_PLATFORMTHEME", "xdgdesktopportal")  # KDE's own folder window. GNOME gets its own by itself
    QApplication.setDesktopFileName("tapelift")  # Wayland finds the name and the icon in tapelift.desktop with this
    app = QApplication(["Tapelift"])  # not sys.argv: a Mac names its menu after the first word, "Quit app.pyw"
    app.setApplicationName("Tapelift")
    if not system.MAC:
        app.setWindowIcon(QIcon(str(ASSETS / ("icon.ico" if system.WINDOWS else "icon.png"))))
    dress(app)
    return app


def dress(app):
    """Everything about the look. Pictures and tests call this too."""
    app.setStyle("Fusion")  # the same boxes and menus everywhere, and no trouble with new Mac styles
    app.styleHints().setTabFocusBehavior(Qt.TabFocusBehavior.TabFocusAllControls)  # Tab skips buttons on a Mac otherwise
    load_fonts()
    app.setFont(font(13))

    def listen():
        CALM[0] = system.wishes()[0]

    def ask(state=Qt.ApplicationState.ApplicationActive):  # again each time the app comes to the front
        if state == Qt.ApplicationState.ApplicationActive:
            threading.Thread(target=listen, daemon=True).start() if sys.platform.startswith("linux") else listen()  # it takes a moment there

    app.applicationStateChanged.connect(ask)
    ask()
    follow_colors(app)
    gc.collect(), gc.freeze(), gc.disable()  # Python may only clean up in the window's thread: a download thread could take a piece of the window along (PYSIDE-3536)
    timer = QTimer(app, interval=10000, timeout=gc.collect)
    timer.start()
