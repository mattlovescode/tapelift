"""Colors, fonts, drawing, movement, and the small parts every window needs. Everything here was tried with Qt 6.9.3."""
import ctypes
import functools
import gc
import math
import os
import re
import sys
import threading
import time
from pathlib import Path

import PySide6
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QFontDatabase, QFontMetricsF, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF, QTextLayout, QTextOption
from PySide6.QtWidgets import QAbstractButton, QApplication, QLineEdit, QMenu, QToolTip, QWidget

import system

ASSETS = Path(__file__).resolve().parent / "assets"
STRIPES = [QColor(c) for c in ("#ff5a1f", "#ffc53d", "#2447f5")]  # from top to bottom, as on the banner

# name       light      dark       what it's for
COLORS = """
shell        #e8ebf0    #2a2e3b    what the cassette lies on
paper        #ffffff    #1c1f2b    its label, and the card with the songs
over         #f1f3f7    #252939    a song with the mouse on it
held         #dde4f7    #2b3358    the song that was clicked or has the keyboard. Not like the shell: in a wide window the card would look cut in two
rule         #cfd5df    #323748    lines nobody has to see
edge         #71829f    #7680a3    edges people do have to see, on every ground: an outlined button, the scroll bar (3 to 1)
off          #71829f    #666f91    words in a menu that can't be used now
ink          #14161f    #f2f4f8    text
faded        #565e70    #a0a8ba    less important text (4.5 to 1)
blue         #2447f5    #3f5efb    the one main button, with `on blue` text
blue over    #1636d6    #3150ea    the same with the mouse over it
on blue      #ffffff    #ffffff
link         #2447f5    #8fa2ff    words you can press
ring         #2447f5    #a9b8ff    the ring around what has the keyboard
track        #e8ebf0    #323748    words you can press, with the mouse over them
progress     #f54100    #ff5a1f    the way it has gone
good         #0a7347    #5fd6a0    words for what went well
bad          #c2261b    #ff9b8f    words for what didn't
case         #14161f    #0a0b10    the cassette itself, black like on the banner
case text    #a0a8ba    #a0a8ba    words on it
case link    #a3b3ff    #a3b3ff    words on it you can press
case over    #2a2e3f    #242838    the same with the mouse over them
case ring    #a9b8ff    #a9b8ff
tape         #5c4033    #5c4033    the tape behind the cassette's window
no tape      #33251e    #2b2019    the same window where there's none yet
hub          #ffffff    #f2f4f8    what it's wound on, and the number between them
"""
TABLE = {line[:13].strip(): line[13:].split()[:2] for line in COLORS.strip().splitlines()}
C = {name: QColor(light) for name, (light, _) in TABLE.items()}  # the colors of now. Always read them from here while painting


def follow_colors(app, changed=lambda: None):
    """Keeps C and the palette right: light, dark, the contrast themes of Windows and more contrast on a Mac, also when the person switches while the app is open."""
    last = [False]

    def more_contrast():
        return MORE[0] if sys.platform.startswith("linux") else system.wishes()[2]

    def theirs(number):  # not from QPalette(): that one has our own colors by now, and its Highlight is never the theme's
        c = ctypes.windll.user32.GetSysColor(number)
        return QColor(c & 255, c >> 8 & 255, c >> 16 & 255)

    def swap(*_):
        palette, dark, last[0] = QPalette(), app.styleHints().colorScheme() == Qt.ColorScheme.Dark, more_contrast()
        C.update({name: QColor(both[dark]) for name, both in TABLE.items()})
        if last[0] and system.WINDOWS:
            for names, number in (("shell,paper,over,held,track,case,case over,tape,no tape", 5), ("ink,faded,rule,edge,good,bad,case text,hub", 8), ("link,case link", 26), ("blue,blue over,ring,case ring,progress", 13), ("on blue", 14), ("off", 17)):
                C.update({name: theirs(number) for name in names.split(",")})
        elif last[0]:
            C.update(edge=C["faded"], faded=C["ink"], **{"rule": C["edge"], "case text": C["hub"]})
        for role, name in ((QPalette.ColorRole.Window, "shell"), (QPalette.ColorRole.Base, "paper"), (QPalette.ColorRole.AlternateBase, "shell"), (QPalette.ColorRole.Button, "paper"), (QPalette.ColorRole.ToolTipBase, "paper"),
                           (QPalette.ColorRole.WindowText, "ink"), (QPalette.ColorRole.Text, "ink"), (QPalette.ColorRole.ButtonText, "ink"), (QPalette.ColorRole.ToolTipText, "ink"), (QPalette.ColorRole.PlaceholderText, "faded"),
                           (QPalette.ColorRole.Highlight, "blue"), (QPalette.ColorRole.HighlightedText, "on blue"), (QPalette.ColorRole.Link, "link"), (QPalette.ColorRole.Mid, "edge")):
            palette.setColor(role, C[name])
        app.setPalette(palette)
        QTimer.singleShot(0, lambda: QToolTip.setPalette(palette))  # they have one of their own, yellow on Windows, and Qt sets that again right after this
        changed()

    def look_again(state):  # from one contrast theme to another Qt doesn't tell
        if state == Qt.ApplicationState.ApplicationActive and (last[0] or more_contrast()):
            swap()

    app.styleHints().colorSchemeChanged.connect(swap)
    app.applicationStateChanged.connect(look_again)
    swap()
    return swap


def title_bar(window, ground, words):
    """On Windows 11 and on a Mac the title bar gets a color of ours. Call it once the window is shown, and when the colors change."""
    if system.WINDOWS:
        plain, handle = system.wishes()[2], ctypes.c_void_p(int(window.winId()))
        for what, value in (20, ground.lightness() < 128), (35, ground), (36, words):  # its buttons dark or light, the bar, the words on it
            if isinstance(value, QColor):
                value = 0xFFFFFFFF if plain else value.red() | value.green() << 8 | value.blue() << 16
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, what, ctypes.byref(ctypes.c_uint(value)), 4)  # Windows 10 doesn't know these, and nothing happens
    elif system.MAC and QApplication.platformName() == "cocoa":
        system.mac_bar(window, ground)


# ---------- letters ----------
BIGGER = 1.0  # Windows and GNOME can ask for bigger text. font() already takes care of it: so no heights that can't grow


def load_fonts(bigger):
    global BIGGER
    for file in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(file))
    BIGGER = max(1.0, min(bigger, biggest()))


def biggest():
    """How big the text can get on this screen until something doesn't fit any more: at 100 % everything needs 470 pixels."""
    return (QApplication.primaryScreen().availableSize().width() - 16) / 470


def font(pixels, weight=500, wide=False, digits=False):
    """Tapelift's own letters: 500, 600 or 700. wide=True is the big extra bold one from the banner, for very few words.
    Letters it doesn't have, like Japanese or Arabic, come from the system by themselves. digits=True keeps numbers in place while they change."""
    return make_font(round(pixels * BIGGER), weight, wide, digits)


@functools.lru_cache
def make_font(size, weight, wide, digits):
    f = QFont(["Tapelift Display"] if wide else ["Tapelift Text"])
    f.setPixelSize(size)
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


def tall(pixels):
    """A height with text in it: grows with the text, and stays a multiple of 4."""
    return math.ceil(pixels * BIGGER / 4) * 4


def broad(pixels):
    """A sign, or the room beside a word: grows with the text."""
    return round(pixels * BIGGER)


@functools.lru_cache(5000)  # the same words are measured again for every picture of a movement
def wide_of(text, pixels, weight=500, wide=False):
    """How wide the text is on one line."""
    return math.ceil(QFontMetricsF(font(pixels, weight, wide)).horizontalAdvance(text))


def fitting(text, pixels, room, least=14):
    """The size in which the big letters fit on one line: this, or smaller."""
    return next((px for px in range(pixels, least, -1) if wide_of(text, px, wide=True) <= room), least)


@functools.lru_cache(5000)
def name_lines(text, pixels, weight, room, most=2):
    """A name on one line, or on up to `most` if it's long, and if it had to be cut even so."""
    letters, rest, lines = font(pixels, weight), " ".join(text.split()), []
    measure, wrap = QFontMetricsF(letters), QTextOption()
    wrap.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    while len(lines) < most - 1 and measure.horizontalAdvance(rest) > room:
        layout = QTextLayout(rest, letters)
        layout.setTextOption(wrap)
        layout.beginLayout()
        line = layout.createLine()
        line.setLineWidth(max(1, room))
        layout.endLayout()
        raw, end = rest.encode("utf-16-le"), 2 * line.textLength()  # Qt counts like this: an emoji is two
        lines.append(raw[:end].decode("utf-16-le").rstrip())
        rest = raw[end:].decode("utf-16-le").lstrip()
    last = measure.elidedText(rest, Qt.TextElideMode.ElideRight, max(1, room))
    return (*lines, last), last != rest


@functools.lru_cache(5000)
def sentence_lines(text, pixels, weight, room):
    """What we say ourselves, on as many lines as it needs: it's never cut. Two break where a sentence ends if that fits, or else about in the middle."""
    def wide(words):
        return wide_of(words, pixels, weight)
    if wide(text) <= room:
        return text,
    words = text.split(" ")
    ways = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    if fits := [way for way in ways if max(map(wide, way)) <= room]:
        return min(fits, key=lambda way: (way[0][-1] not in ".,", abs(wide(way[0]) - wide(way[1]))))
    first = max((way for way in ways if wide(way[0]) <= room), key=lambda way: len(way[0]), default=(text, ""))
    return first[0], *(sentence_lines(first[1], pixels, weight, room) if first[1] else ())


def one_line(p, rect, text, letters, color):
    """One line, cut with an ellipsis, always from the left of rect, also Arabic and Hebrew. Returns True if it was cut: then it needs a tooltip."""
    p.setFont(letters)
    p.setPen(color)
    text = " ".join(text.split())
    shown = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width()))
    ours = QFontMetricsF(letters)  # where our own letters would stand: emoji and Russian ones are higher, and would push the line down
    p.drawText(QPointF(rect.x(), rect.center().y() + (ours.ascent() - ours.descent()) / 2), shown)
    return shown != text


# ---------- shapes ----------
def snap(rect, dpr):
    """Moves the edges inward to whole screen pixels, so a line isn't smeared over two at 125 or 150 percent."""
    x, y = (math.ceil(v * dpr - 0.01) / dpr for v in (rect.left(), rect.top()))
    r, b = (math.floor(v * dpr + 0.01) / dpr for v in (rect.right(), rect.bottom()))
    return QRectF(x, y, r - x, max(b - y, 1 / dpr))  # a thin line never vanishes between two pixels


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


@functools.lru_cache(300)
def cover(jpeg, width, height, radius, dpr):
    """A song's picture (the bytes in song.cover) with round corners, cut to fit, as a QPixmap. None if it's broken.
    The ones that were seen last are kept: dpr = widget.devicePixelRatioF()."""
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
    thin = max(1, round(dpr))  # an edge, for the ones that are as white or as dark as the card
    p.setBrush(Qt.BrushStyle.NoBrush), p.setPen(QPen(QColor(128, 128, 128, 90), thin))
    p.drawRoundedRect(QRectF(thin / 2, thin / 2, w - thin, h - thin), radius * dpr - thin / 2, radius * dpr - thin / 2)
    p.end()
    done = QPixmap.fromImage(out)
    done.setDevicePixelRatio(dpr)
    return done


def sign(p, what, x, y, color, ground=None):
    """The small signs, all with the same round pen and 16 wide. x is where they start and y their middle. `ground` is what a warning lies on."""
    p.save(), p.translate(x, y), p.scale(BIGGER, BIGGER)
    if what == "bad":
        return warning(p, 0, 0, color, ground), p.restore()
    p.translate(0, -8)
    p.setPen(QPen(color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if what == "play":
        p.setBrush(color)
        p.drawPolygon(QPolygonF([QPointF(4.5, 2.8), QPointF(13, 8), QPointF(4.5, 13.2)]))
    elif what == "again":
        p.drawArc(QRectF(2, 3, 10, 10), round(-19.5 * 16), round(-295.5 * 16))
        p.drawPolyline(QPolygonF([QPointF(10.6, 4.4), QPointF(13.1, 6.8), QPointF(13.1, 2.9)])), p.drawLine(QPointF(13.1, 6.8), QPointF(9.2, 6.8))
    elif what == "good":
        p.drawPolyline(QPolygonF([QPointF(2.5, 8.5), QPointF(6.5, 12.5), QPointF(13.5, 4)]))
    elif what == "remove":
        p.drawLine(QPointF(4, 8), QPointF(12, 8))
    elif what == "cancel":
        p.drawLine(QPointF(4, 4), QPointF(12, 12)), p.drawLine(QPointF(12, 4), QPointF(4, 12))
    else:  # more
        p.setPen(Qt.PenStyle.NoPen), p.setBrush(color)
        for dot in 2, 8, 14:
            p.drawEllipse(QPointF(dot, 8), 1.75, 1.75)
    p.restore()


def shade(color, strong):
    """The color, see-through."""
    color = QColor(color)
    color.setAlphaF(strong)
    return color


def no_cover(p, r, ink):
    """In the place of a picture that isn't there yet, or never comes: the window of a cassette."""
    size, hole = r.width(), QPainterPath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shade(ink, 0.12))
    p.drawRoundedRect(r, 4, 4)
    hole.addRoundedRect(QRectF(r.center().x() - size * 0.3, r.center().y() - size * 0.13, size * 0.6, size * 0.26), size * 0.13, size * 0.13)
    for side in -1, 1:
        hole.addEllipse(r.center() + QPointF(side * size * 0.17, 0), size * 0.07, size * 0.07)
    p.drawPath(hole)


def no_name(p, r, px, ink):
    """A bar in the place of words in this size that are on their way."""
    high = px * 0.65
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shade(ink, 0.15))
    p.drawRoundedRect(QRectF(r.left(), r.center().y() - high / 2, min(px * 10, r.width()), high), high / 2, high / 2)


def warning(p, x, y, color, ground):
    """The sign in front of bad news: 16 wide, y is its middle."""
    p.setPen(QPen(color, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(x + 8, y - 5), QPointF(x + 14, y + 5), QPointF(x + 2, y + 5)]))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ground)
    p.drawRoundedRect(QRectF(x + 7.1, y - 3.4, 1.8, 5), 0.9, 0.9)
    p.drawEllipse(QPointF(x + 8, y + 3.9), 1.1, 1.1)


# ---------- movement ----------
CALM, MORE = [False], [False]  # the person asked their computer for less motion, and for more contrast


class Slide(QVariantAnimation):
    """A number that glides to where it should be. Calls draw(value) while it moves and never otherwise. Jumps when CALM."""

    def __init__(self, parent, draw, start=0.0, ms=180, curve=QEasingCurve.Type.OutCubic):
        super().__init__(parent)
        self.now = self.aim = start
        self.ms, self.draw = ms, draw
        self.setEasingCurve(curve)
        self.valueChanged.connect(self.step)

    def step(self, value):
        if value is not None:
            self.now = value
            self.draw(value)

    def jump(self, value):
        """There at once, and nothing is drawn yet: to start from there."""
        self.stop()
        self.now = self.aim = value

    def to(self, value, ms=None):
        if value == self.aim and self.state() == self.State.Running:  # it's on its way, and doesn't start over
            return
        self.stop()
        self.aim = value
        if CALM[0] or value == self.now:
            return self.step(value)
        self.setStartValue(float(self.now))
        self.setEndValue(float(value))
        self.setDuration(ms or self.ms)
        self.start()


class Loop(QObject):
    """Something that goes round while songs come in: draw(0..1) again and again, 30 times a second. Stands still when CALM or when nobody can see it."""

    def __init__(self, widget, draw, ms=2400):
        super().__init__(widget)
        self.widget, self.draw, self.wanted, self.handle, self.last, self.least = widget, draw, False, None, 0.0, 30 / ms
        self.turn = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=ms, loopCount=-1)
        self.turn.valueChanged.connect(self.step)

    def step(self, value):
        if CALM[0]:
            return self.look()
        if value is not None and not 0 <= value - self.last < self.least:
            self.last = value
            self.draw(value)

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
KEYS = Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason
BACK = Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason  # from another program, or from a menu: a ring that was there stays
ALONE = Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta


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
        return self.hasFocus() and (self.keys or C["held"] == C["paper"])  # in the contrast themes a clicked song has no ground of its own

    def focusInEvent(self, e):
        self.keys = e.reason() in KEYS or self.keys and e.reason() in BACK
        super().focusInEvent(e)
        self.update()
        if self.keys:
            QTimer.singleShot(700, self, self.tip)

    def tip(self):
        """When the keyboard rests here, it gets to see what the mouse would: a whole name that was cut off, for example."""
        about = self if self.toolTip() else getattr(self, "row", self)
        if self.ring and about.toolTip() and not QApplication.activePopupWidget():
            QToolTip.showText(about.mapToGlobal(about.rect().bottomLeft()), about.toolTip(), about)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()

    def mousePressEvent(self, e):
        self.keys = False
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, _):
        """Nothing: Qt would take the second half of a double click for another press."""

    def keyPressEvent(self, e):
        if not self.keys and e.key() not in ALONE:  # it was clicked before: from now on it has a ring
            self.keys = True
            self.update()
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):  # Qt only knows the space bar here
            if not e.isAutoRepeat():  # once, also when it's held down
                self.click()
        elif e.key() == Qt.Key.Key_Space:
            super().keyPressEvent(e)
        else:
            e.ignore()  # for the window. With the arrows, Qt would go to some other button


class LinkBox(QLineEdit):
    """What gets pasted never sticks to what was there. Paste calls pasted(text) with the keyboard and with the right-click menu."""

    def __init__(self, parent=None, pasted=lambda text: None):
        super().__init__(parent)
        self.pasted = pasted
        self.setAcceptDrops(False)  # the window takes drops: the box would put them in the middle of the text
        self.setAccessibleName("YouTube link")

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.StandardKey.Undo) and not self.isUndoAvailable():
            e.ignore()  # the window may have something to undo
        elif e.isAutoRepeat() and (e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) or e.matches(QKeySequence.StandardKey.Paste)):
            pass  # held down a moment too long
        elif e.matches(QKeySequence.StandardKey.Paste):
            self.pasted(system.clipboard().text())
        elif e.key() == Qt.Key.Key_Down and not e.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            e.ignore()  # the window goes into the songs with it. On a Mac, Qt would go to the end of the line
        else:
            super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        menu = self.createStandardContextMenu()
        for action in menu.actions():
            action.setIcon(QIcon())  # like the menu of a song
            if action.objectName() == "edit-paste":
                action.setText(action.text().split("\t")[0] + "\t" + QKeySequence(QKeySequence.StandardKey.Paste).toString(QKeySequence.SequenceFormat.NativeText))
                action.triggered.disconnect()
                action.setEnabled(True)
                action.triggered.connect(lambda: self.pasted(system.clipboard().text()))
        dress_menu(menu)
        menu.popup(e.globalPos())


def dress_menu(menu):
    """A right-click menu with room around its words, in the colors of now. It goes away by itself."""
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    menu.setStyleSheet("QMenu { background: %s; border: 1px solid %s; padding: 4px } QMenu::item { color: %s; padding: 8px 28px 8px 16px; border-radius: 4px } "
                       "QMenu::item:selected { background: %s; color: %s } QMenu::item:disabled { background: transparent; color: %s } QMenu::separator { height: 1px; margin: 4px 0; background: %s }"
                       % tuple(C[name].name() for name in ("paper", "edge", "ink", "blue", "on blue", "off", "rule")))
    return menu


class Button(Press):
    """Every button here. kind: "blue" is the one next step, "line" the other answer, "pill" belongs to a song, "words" is only its words. Around all
    but the last there are 4 pixels for the ring. on="case ": it stands on the cassette and not on white.
    `does` is called when it's pressed. When it starts to mean something else, it doesn't listen for half a second: who wanted to cancel shouldn't start the music."""

    def __init__(self, parent, text="", does=lambda: None, kind="words", on="", sign=""):
        super().__init__(parent, text)
        self.does, self.kind, self.on, self.sign, self.meaning, self.deaf_until = does, kind, on, sign, None, 0.0
        self.quiet = False  # a pill without its edge and without color, until the mouse or the keyboard is on it
        self.clicked.connect(self.obey)

    @property
    def deaf(self):
        return time.monotonic() < self.deaf_until

    def obey(self):
        if not self.deaf:
            self.does()

    def rest(self, seconds):
        """Doesn't listen for so long, and is pale."""
        self.deaf_until = time.monotonic() + seconds
        QTimer.singleShot(round(seconds * 1060) + 30, self.update)  # these may be 5 % early, and then it would stay pale
        self.update()

    def mean(self, meaning, text, name="", sign=""):
        """What it's about from now on: anything that can be compared, its words, its name for screen readers, and its sign."""
        if meaning != self.meaning:
            if self.meaning and meaning:
                self.rest(0.5)
            self.meaning = meaning
        if text != self.text():
            self.setText(text)
        if (name or text) != self.accessibleName():
            self.setAccessibleName(name or text)
        if sign != self.sign:
            self.sign = sign
            self.update()

    def letters(self):
        """How big and how strong."""
        return {"blue": (16, 700), "line": (15, 600)}.get(self.kind, (13, 600))

    def sizeHint(self):
        wide, sign = wide_of(self.text(), *self.letters()), broad(20) * bool(self.sign and self.text())
        if self.kind == "words":
            return QSize(math.ceil(wide) + 16, tall(32))
        if not self.text():  # only a sign, in a circle
            return QSize(tall(32) + 8, tall(32) + 8)
        return QSize(math.ceil((wide + sign + (broad(24) if self.kind == "pill" else 32)) / 4) * 4 + 8, tall(36 if self.kind == "pill" else 44) + 8)

    def paintEvent(self, _):
        held = QApplication.mouseButtons() & Qt.MouseButton.LeftButton
        p, r, over = QPainter(self), QRectF(self.rect()), self.isDown() or self.underMouse() and not held  # pressed and moved away: letting go does nothing there, and it looks like it
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        inner = r if self.kind == "words" else r.adjusted(4, 4, -4, -4)
        round_ = {"blue": 8, "line": 8, "words": 6}.get(self.kind, inner.height() / 2)
        if self.ring or over and C["track"] == C["paper"]:  # the contrast themes have one color for every ground: there the mouse gets a ring too
            card(p, self, r, round_ + (0 if self.kind == "words" else 4), None, C[self.on + "ring" if self.ring else "ink"], 2)
        color = C["on blue" if self.on and getattr(self.window(), "over", False) else self.on + "link"]
        if self.kind == "blue":
            card(p, self, inner, round_, C["blue over" if over else "blue"])
            color = C["on blue"]
        elif self.kind == "words":
            if over and not self.ring and C["track"] != C["paper"]:
                card(p, self, inner, round_, C[self.on + "over"] if self.on else C["track"])
        else:
            quiet = self.quiet and not over and not self.hasFocus()
            if self.kind == "line" or self.meaning in ("cancel", "remove", "more"):
                color = C["ink" if over or self.kind == "line" else "faded"]
            card(p, self, inner, round_, shade(C["edge"], 0.17) if over else None, None if quiet or self.meaning == "more" else color if over else C["edge"], 1 + over)
        if self.deaf or self.isDown():
            p.setOpacity(0.4 if self.deaf else 0.7)
        text = self.text()
        if self.sign:
            x = inner.center().x() - (wide_of(text, *self.letters()) / 2 + broad(10) if text else broad(8))
            sign(p, self.sign, x, inner.center().y(), color)
            inner.setLeft(x + broad(20))
        p.setFont(font(*self.letters()))
        p.setPen(color)
        if text:
            p.drawText(inner, (Qt.AlignmentFlag.AlignLeft if self.sign else Qt.AlignmentFlag.AlignHCenter) | Qt.AlignmentFlag.AlignVCenter, text)


class Bar(QWidget):
    """The scroll bar of a QScrollArea, drawn over its right margin: so what's in there never changes its width."""

    def __init__(self, area):
        super().__init__(area)
        self.bar, self.held = area.verticalScrollBar(), None
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.bar.valueChanged.connect(self.update)
        self.bar.rangeChanged.connect(self.update)
        self.hide()

    def handle(self):
        """Where it starts and how long it is."""
        room, page, most = self.height() - 8, self.bar.pageStep(), max(1, self.bar.maximum())
        long = max(32, room * page / (page + most))
        return 4 + (room - long) * self.bar.value() / most, long

    def paintEvent(self, _):
        p, (y, long) = QPainter(self), self.handle()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        wide = 8 if self.underMouse() or self.held is not None else 4
        card(p, self, QRectF(self.width() - wide - 4, y, wide, long), wide / 2, C["edge"])

    def mousePressEvent(self, e):
        y, (top, long) = e.position().y(), self.handle()
        if not top <= y <= top + long:  # what's here in the whole list comes into the middle
            page, most = self.bar.pageStep(), self.bar.maximum()
            self.bar.setValue(round((y - 4) / max(1, self.height() - 8) * (page + most) - page / 2))
        self.held = y - self.handle()[0]
        self.update()

    def mouseMoveEvent(self, e):
        if self.held is not None:
            long = self.handle()[1]
            self.bar.setValue(round((e.position().y() - self.held - 4) / max(1, self.height() - 8 - long) * self.bar.maximum()))

    def mouseReleaseEvent(self, _):
        self.held = None
        self.update()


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
class Ear(QObject):
    heard = Signal()  # how another thread reaches the window's thread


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
        if re.search("KDE|COSMIC", os.environ.get("XDG_CURRENT_DESKTOP", ""), re.I):
            os.environ["QT_QPA_PLATFORMTHEME"] = "xdgdesktopportal"  # their own folder window, and COSMIC's dark colors. GNOME gets its own by itself. They may name one here that's not in our Qt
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
    CALM[0], bigger, MORE[0] = system.wishes()
    load_fonts(bigger)
    app.setFont(font(13))

    ear = Ear(app)
    ear.heard.connect(follow_colors(app), Qt.ConnectionType.QueuedConnection)

    def listen():
        CALM[0], _, more = system.wishes()
        if more != MORE[0]:
            MORE[0] = more
            ear.heard.emit()

    def ask(state=Qt.ApplicationState.ApplicationActive):  # again each time the app comes to the front
        if state == Qt.ApplicationState.ApplicationActive:
            threading.Thread(target=listen, daemon=True).start() if sys.platform.startswith("linux") else listen()  # it takes a moment there

    app.applicationStateChanged.connect(ask)
    sys.setswitchinterval(0.0005)  # while yt-dlp thinks, the window gets its turn ten times as often: everything glides then
    gc.collect(), gc.freeze(), gc.disable()  # Python may only clean up in the window's thread: a download thread could take a piece of the window along (PYSIDE-3536)
    timer = QTimer(app, interval=10000, timeout=gc.collect)
    timer.start()
