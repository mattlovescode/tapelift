"""Tapelift's window: the three stripes of the label, at work.

Two songs download at once and there is one list. So orange and yellow each carry a song, and blue speaks for the whole list. A stripe with
something to carry is open, the others are thin lines. A song sits in its stripe while it's being made. When it's done the stripe closes and
leaves it behind in the list: nothing is shown twice, and what's below stays where it is.

A song that's alone gets all three, one for each of its lines: they're as big as in the empty window, so nothing moves when it starts. When
it's saved the tape lifts off, and the song stays. A song that was offered in the link box is lifted from there into its stripe.
"""
import heapq
import math
import time
from collections import namedtuple

from PySide6.QtCore import QByteArray, QEvent, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QCursor, QFontMetricsF, QKeySequence, QLinearGradient, QPainter, QPalette
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QLabel, QMenu, QMenuBar, QScrollArea, QScroller, QScrollerProperties, QToolTip, QWidget

import look
import songs as engine
import system
from look import C, high_of, tall, wide_of

# How high things are: a stripe with nothing to carry, one with a song, blue with its words, a song in the list, its picture, the link box.
# A stripe opens by exactly one row. All of it, and everything in tall(), grows when Windows is set to bigger text.
Sizes = namedtuple("Sizes", "thin song blue row cover box")
ROOMY, LOW = Sizes(8, 72, 40, 64, 48, 52), Sizes(4, 40, 32, 48, 36, 44)
# What glides: where the flag starts, how high its stripes are, how big a song that's alone is, and how far its lines are apart (both 0 to 1).
Places = namedtuple("Places", "top orange yellow blue big spread")
INK, WHITE = QColor("#14161f"), QColor("#ffffff")
WORDS = INK, INK, WHITE  # what's written on the three colors, by day and by night
SOFT = 0.88  # how strong an artist's name is on a stripe (4.5 to 1)
EMPTY = "peach", "butter", "sky"  # the part of a stripe that's still to come
FRONT = QColor("#d23f00"), QColor("#c98d00"), QColor("#1430c4")  # where a color ends: yellow on white needs an edge
LEFT, WRAP = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute, Qt.TextFlag.TextWordWrap
MIDDLE = LEFT | Qt.AlignmentFlag.AlignVCenter
BY_KEY, BY_ITSELF = Qt.FocusReason.TabFocusReason, Qt.FocusReason.OtherFocusReason


def between(a, b, t):
    """From a to b. Works for numbers, rects, and lists of those."""
    if isinstance(a, QRectF):
        return QRectF(*between(a.getRect(), b.getRect(), t))
    if isinstance(a, tuple):
        return tuple(between(x, y, t) for x, y in zip(a, b))
    return a + (b - a) * t


# ---------- a song, drawn the same way in its stripe, in the list and in the link box ----------
def row_places(r, size, song, line, sign=False):
    """Where a song's parts go in a row, and their size: picture, name, artist, and below that what's happening.
    In a stripe of a low window it's all on one line."""
    spot = QRectF(r.left(), r.center().y() - size / 2, size, size)
    x, room, name = spot.right() + 12, r.width() - size - 12, " ".join(song.name.split())
    if r.height() < tall(44):
        below = wide_of(line, 13) + 1
        used = min(room - below - 12, wide_of(name, 14, 600) + 1 if name else 120)
        return (spot, size), (QRectF(x, r.top(), used, r.height()), 14), (QRectF(x + used, r.top(), 0, r.height()), 14), (QRectF(x + used + 12, r.top(), below, r.height()), 13)
    one, two = tall(24) - 2, max(tall(20) - 2, high_of(line, 13, 500, room - (22 if sign else 0)))
    y, used = r.center().y() - (one + two) / 2, min(room, wide_of(name, 15, 600) + 8)
    artist = QRectF(x + used, y, room - used if name and room - used > 60 else 0, one)
    return (spot, size), (QRectF(x, y, room, one), 15), (artist, 15), (QRectF(x, y + one, room, two), 13)


def draw_song(p, places, song, picture, line, ink, soft, color, sign=None, pale=False):
    """`sign` is the ground under the line if that's bad news: then it gets a sign. Returns True if the name was cut."""
    (spot, _), (name, px), (artist, artist_px), (below, line_px) = places
    if not picture:
        look.no_cover(p, spot, INK if ink is WHITE else ink)  # dark on blue too: with one song it goes over all three stripes
    elif seen(p, spot):
        strong = p.opacity()
        p.setOpacity(strong * (0.4 if pale else 1))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(spot, picture, QRectF(picture.rect()))
        p.setOpacity(strong)
    draw_line(p, below, line_px, line, color, sign)
    if not song.name:
        look.no_name(p, artist, artist_px, ink)
        return look.no_name(p, name, px, ink)
    draw_text(p, artist, artist_px, 500, song.artist, soft)
    draw_text(p, name, px, 700 if px > 20 else 600, song.name, ink)
    return wide_of(" ".join(song.name.split()), math.ceil(px), 700 if px > 20 else 600) > name.width()


def crossing(soft, t):
    """The artist's color on the way from beside the name to below it: not through the name."""
    return look.shade(soft, soft.alphaF() * (max(0, 1 - 8 * t) if t < 0.5 else (2 * t - 1) ** 2))


def seen(p, r):
    """If any of it is in the part that's being painted. Words outside would cost the most."""
    return not p.hasClipping() or r.intersects(p.clipBoundingRect())


def draw_text(p, r, px, weight, text, color):
    """One line in any size, also 15.3: so it can grow."""
    if text and r.width() > 0 and seen(p, r):
        k = px / math.ceil(px)
        p.save(), p.translate(r.topLeft()), p.scale(k, k)
        look.one_line(p, QRectF(0, 0, r.width() / k, r.height() / k), text, look.font(math.ceil(px), weight), color)
        p.restore()


def draw_line(p, r, px, text, color, sign=None):
    """Words that say what's happening: they're never cut, they wrap."""
    if not seen(p, r):
        return
    k, whole, weight = px / math.ceil(px), math.ceil(px), 600 if px > 13 else 500
    if sign:  # in front of the first line
        r = r.adjusted(22, 0, 0, 0)
        look.warning(p, r.left() - 22, r.center().y() - (high_of(text, whole, weight, r.width()) - high_of("", whole, weight, 99)) / 2, color, sign)
    p.save(), p.translate(r.topLeft()), p.scale(k, k)
    p.setFont(look.font(whole, weight)), p.setPen(color)
    p.drawText(QRectF(0, 0, r.width() / k, r.height() / k), int(MIDDLE | WRAP), text)
    p.restore()


def briefly(songs, song):
    """What's happening with it, without the percent: a screen reader would say every change."""
    return "Downloading" if song.state == "working" and song.step == "downloading" and not song.slow else songs.says(song)


class SongButton(look.Button):
    """The one thing to do with a song, and the keys that work on it."""

    def __init__(self, parent, window, kind="words"):
        super().__init__(parent, does=self.act, kind=kind)
        self.window_, self.song = window, None

    def about(self, song):
        key, words = self.window_.songs.actions(song)[0]
        self.song, self.icon, self.color = song, "play" if key == "play" else "", "faded" if song.state in ("waiting", "cancelled") else "link"
        self.mean((song, key), words, f"{words}, {song.spoken}")
        says = briefly(self.window_.songs, song)
        if says != self.accessibleDescription():
            self.setAccessibleDescription(says)
        self.update()

    def act(self):
        self.window_.songs.act(self.meaning[1], self.song)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.window_.last = self.song

    def keyPressEvent(self, e):
        self.window_.key_on(self.song, e) or super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        self.window_.menu(self.song, None if e.reason() == e.Reason.Keyboard else e.globalPos())


class Row(QWidget):
    """One song. In the list it's this widget. While it sits in a stripe, the stripe asks it to draw itself there."""

    def __init__(self, window, song):
        super().__init__(window.list.body)
        self.window_, self.song = window, song
        self.at, self.high = None, 0  # its place and height in the list. No place: it's new
        self.glow, self.fade, self.tint, self.pictures, self.made_for, self.pressed = 0.0, None, "", {}, None, None
        self.button = SongButton(self, window)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.hide(), self.news()

    @property
    def big(self):
        """1.0 if it's alone. In between while it grows or shrinks."""
        return self.window_.big if self.window_.alone is self else 0.0

    def line(self):
        """What's happening with it, and if that's bad. A song that's alone also says what the list has to say: it's all about this one."""
        songs, note = self.window_.songs, self.window_.songs.line()
        if self.big == 1 and note.text and (note.about in ("hold", "update") or note.about == "end" and self.song.state == "saved" and not self.song.lost):
            return note.text.rstrip(".") if note.about == "end" else note.text, note.bad
        return songs.says(self.song), self.song.state == "failed"

    def news(self):
        """Something about the song is different."""
        song = self.song
        self.button.about(song)
        name = f"{song.spoken}, {briefly(self.window_.songs, song)}"
        if name != self.accessibleName():
            self.setAccessibleName(name)
        self.place_button()
        self.update()

    def shine(self, tint):
        """For a moment, in the color of the stripe it was in: in a long list that shows where it went."""
        self.tint, self.fade = tint, self.fade or look.Slide(self, self.set_glow, ms=900)
        self.fade.jump(1.0), self.fade.to(0.0)

    def set_glow(self, value):
        self.glow = value
        self.update()

    # ---------- how it looks, in a stripe and in the list ----------
    def places(self, r, middle):
        """Where its parts are: as a row in r, or big around `middle` if it's alone, or on their way from one to the other."""
        big, (line, bad) = self.big, self.line()
        row = row_places(r, self.window_.sizes.cover if r.height() >= tall(44) else tall(28), self.song, line, bad)
        return between(row, self.alone_places(r.right(), middle), big) if big else row

    def draw(self, p, r, middle, ground, ink, soft, color, pale=False):
        """Returns True if its name was cut."""
        if self.window_.lift.row is self:  # it isn't here yet
            return False
        places, (line, bad) = self.places(r, middle), self.line()
        picture = self.picture(self.window_.picture if self.big else round(places[0][1]))
        return draw_song(p, places, self.song, picture, line, ink, crossing(soft, self.big), color, ground if bad else None, pale)

    def alone_places(self, right, middle):
        """Each of its lines has a stripe to itself. When those lift off, the lines come together beside the picture."""
        w, half, one, two, button = self.window_, self.window_.picture / 2, tall(36), tall(24), self.button.sizeHint()
        x, room = w.left + w.picture + 28, w.wide - w.picture - 28

        def place(together, apart, high, px, room):
            return QRectF(x, middle + between(together, apart, w.spread) - high / 2, room, high), px
        px = next((px for px in (28, 24) if wide_of(self.song.name, px, 700) <= room), 20)
        name = place(one / 2 - half, -w.thick, one, px, room)
        artist = place(one + two / 2 + 2 - half, 0, two, 18, right - x)
        line = place(half - button.height() / 2, w.thick, 2 * half, 15, right - x)
        if self.song not in w.seats:  # its button stands in front of it
            line[0].setLeft(x + button.width() + 12)
        return (QRectF(w.left, middle - half, w.picture, w.picture), w.picture), name, artist, line

    def picture(self, size):
        """Its cover. Made once for each size."""
        dpr = self.window_.devicePixelRatioF()
        if self.made_for != (dpr, self.song.cover):  # it just came, or the window is on another screen
            self.made_for, self.pictures = (dpr, self.song.cover), {}
        if size not in self.pictures:
            self.pictures[size] = look.cover(self.song.cover, size, size, look.corner(size), dpr)
            if size * dpr > 180:  # YouTube's small ones are 320 by 180
                self.window_.songs.sharpen(self.song)
        return self.pictures[size]

    # ---------- in the list ----------
    def times(self):
        """Where its length stands, or the button for its menu while the mouse is on it."""
        w, high = self.window_, tall(32)
        if self.big:
            return QRect(self.button.geometry().right() + 24 + wide_of(self.line()[0], 15, 600), self.button.geometry().center().y() + 1 - high // 2, tall(64), high)
        right = min(w.left + w.wide - tall(80), self.button.x() - 4)
        return QRect(right - tall(56), (self.height() - high) // 2, tall(56), high)

    def words(self):
        """Up to where its words go. A problem gets the room of the length too."""
        if self.big:
            return self.window_.left + self.window_.wide
        return (self.times().left() if self.shows_length() else self.button.x()) - 8

    def shows_length(self):
        return self.window_.wide >= tall(480) and self.song.state not in ("failed", "cancelled")

    def needs(self):
        """How high it should be. Only a problem that takes more lines makes it higher."""
        w, size = self.window_, self.window_.sizes
        big = w.alone is self and w.goal.big
        least = 3 * (w.thick - size.thin) if big else size.row
        if self.song.state != "failed" or big:
            return least
        room = w.wide - self.button.sizeHint().width() - size.cover - 12 - 22 + 4
        return max(least, 4 * math.ceil((high_of(self.song.note, 13, 500, room) + tall(24) - 2 + 16) / 4))

    def place_button(self):
        w, big = self.window_, self.big > 0.5
        self.button.big, self.button.kind = big and w.thick >= tall(56), "line" if big else "words"
        size = self.button.sizeHint()
        x, y = w.left + w.wide + 12 - size.width(), (self.height() - size.height()) // 2  # its words end where the column ends
        if big:
            x, y = w.left + w.picture + 28, round(self.alone_places(0, w.middle)[3][0].center().y() - size.height() / 2)
        self.button.setGeometry(x, y, size.width(), size.height())
        self.button.seen = QRect(0, 0, 0, 1) if 0 < self.big < 1 else None  # it's back when it has arrived

    def resizeEvent(self, _):
        self.place_button()

    def paintEvent(self, _):
        p, song, w, over = QPainter(self), self.song, self.window_, self.window_.list.over is self
        ground = self.rect().adjusted(-1, -1, 1, 1)  # at 125 % its edges lie between two pixels: both are its own
        p.fillRect(ground, C["over" if over and not self.big else "paper"])
        if self.glow:
            p.fillRect(ground, look.shade(C[self.tint], self.glow))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        quiet, bad = song.state in ("waiting", "cancelled") or song.lost, song.state == "failed"
        r = QRectF(w.left, 0, self.words() - w.left, self.height())
        color = C["bad" if bad else "good" if song.state == "saved" and not song.lost else "faded"]
        cut = self.draw(p, r, w.middle, C["paper"], C["faded" if quiet else "ink"], C["faded"], color, quiet or bad)
        self.setToolTip(f"{song.name}\n{song.artist}".strip() if cut else "")
        if self.shows_length() and self.big in (0, 1) and not (over and w.list.more.isVisible()):
            p.setFont(look.font(13 if not self.big else 15, digits=True)), p.setPen(C["faded"])
            side = Qt.AlignmentFlag.AlignLeft if self.big else Qt.AlignmentFlag.AlignRight
            p.drawText(self.times().adjusted(0, 0, -8, 0), side | Qt.AlignmentFlag.AlignVCenter, song.length)

    def enterEvent(self, _):
        self.window_.list.point_at(self)

    def leaveEvent(self, _):
        self.window_.list.point_at(None)

    def mousePressEvent(self, e):
        finger = e.source() != Qt.MouseEventSource.MouseEventNotSynthesized  # that one scrolls
        self.pressed = e.position() if e.button() == Qt.MouseButton.LeftButton and not finger else None
        self.button.setFocus(Qt.FocusReason.MouseFocusReason)  # so Ctrl+C copies the song that was clicked

    def mouseMoveEvent(self, e):
        if self.pressed and (e.position() - self.pressed).manhattanLength() >= QApplication.startDragDistance():
            self.pressed = None
            look.drag_song(self, self.window_.songs, self.song, self.picture(self.window_.sizes.cover))

    def mouseDoubleClickEvent(self, _):
        self.button.icon == "play" and self.button.click()

    def contextMenuEvent(self, e):
        self.window_.menu(self.song, e.globalPos())


class List(QScrollArea):
    """The songs that aren't in a stripe. Rows are put in place by hand: with a layout, Qt measures all of them again for every new one."""

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.rows, self.moving, self.over, self.stale = window, [], [], None, True
        self.bottom = self.total = 0  # where the flag ends, and how high all the songs are together
        self.help = 2  # an empty list says how it works: 2. With a link on offer there's less to say: 1. And nothing when something is going on
        self.setFrameShape(QFrame.Shape.NoFrame), self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff), self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body, self.bar = QWidget(), look.Bar(self)
        self.setWidget(self.body), self.body.setAutoFillBackground(False), self.body.setAccessibleName("Songs")
        self.more = look.Button(self.body, does=self.show_more, color="faded", icon="dots")
        self.more.setToolTip("More"), self.more.setFocusPolicy(Qt.FocusPolicy.NoFocus), self.more.hide()  # the keyboard has its own key for this
        self.verticalScrollBar().setSingleStep(24)
        QScroller.grabGesture(self.viewport(), QScroller.ScrollerGestureType.TouchGesture)  # a finger scrolls. Without this it would drag a song out
        self.glide = look.Slide(self, lambda y: self.verticalScrollBar().setValue(round(y)), ms=140)

    def lay(self, glide, bottom, landing=(), to_top=False):
        """Works out where every song belongs. What can be seen glides there, from where it was in the window or from its stripe.
        `bottom` is where the flag is going to end."""
        w, bar, before = self.window_, self.verticalScrollBar(), {}
        if glide:
            before = {row: (self.y() + row.y() - bar.value(), row.height()) for row in self.rows if -self.height() < row.y() - bar.value() < 2 * self.height()}
        self.rows, self.bottom, self.total = [], bottom, 0
        for song in w.songs.songs:
            row = w.rows[song]
            row.at = self.total
            row.setVisible(song not in w.seats)
            if song not in w.seats:
                row.high = row.needs()
                row.setGeometry(0, row.at, w.width(), row.high)
                self.rows.append(row)
                self.total += row.high
        bar.setValue(0 if to_top else min(bar.value(), max(0, self.total - (w.height() - w.foot() - bottom))))
        for row, place in landing:
            if self.rows and row is self.rows[0] and not bar.value():  # right under its stripe: that closes and leaves it there
                before[row] = place, row.high
        self.moving = [(row, *before[row]) for row in self.rows if row in before]
        for row, *_ in self.moving:
            row.raise_()  # what's new is there already, and they slide off it

    def step(self, t):
        value = self.verticalScrollBar().value()
        for row, was, high in self.moving:
            row.setGeometry(0, round(between(was, self.bottom + row.at - value, t)) - self.y() + value, self.width(), round(between(high, row.high, t)))
        self.body.resize(self.width(), self.total if t == 1 else max(self.total, self.body.height()))  # not smaller before everybody has moved
        if t == 1:
            self.moving = []
            self.bar.setVisible(self.verticalScrollBar().maximum() > 0)
        self.over and self.point_at(self.over)

    def tell(self):
        """Something is going on now, or nothing any more."""
        help_ = 0 if any(self.window_.seats) or self.window_.songs.lists else 1 if self.window_.songs.offer else 2
        if help_ != self.help:
            self.help = help_
            self.viewport().update()

    def reveal(self, row):
        self.glide.stop(), QScroller.scroller(self.viewport()).stop()
        self.ensureVisible(0, row.at + row.high // 2, 0, row.high // 2)

    def point_at(self, row):
        """The mouse is on this song, or on none. It gets a button for its menu: not everybody knows the right one."""
        if not row and self.more.isVisible() and self.more.geometry().contains(self.body.mapFromGlobal(QCursor.pos())):
            return
        old, self.over = self.over, row
        self.more.setVisible(bool(row) and row.shows_length())
        if row:
            at = row.times().translated(0, row.y())  # the dots stand where the length stood
            self.more.setGeometry(at.left() - 10 if row.big else at.right() - 39, at.y(), 36, at.height()), self.more.raise_()
            self.more.setAccessibleName(f"More, {row.song.spoken}")
        for r in {old, row} & set(self.rows):
            r.update()

    def show_more(self):
        self.window_.menu(self.over.song, self.more.mapToGlobal(self.more.rect().bottomLeft()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.bar.setGeometry(self.width() - 16, 0, 16, self.height())

    def paintEvent(self, e):
        p, w = QPainter(self.viewport()), self.window_
        p.fillRect(e.rect(), C["paper"])
        if not self.rows and self.help:
            r = QRectF(w.left, tall(24 if w.roomy else 8), w.wide, tall(24))
            look.one_line(p, r, "Your songs show up here", look.font(18, 600), C["ink"])
            if self.help == 2:
                text = "On YouTube, press Share, then Copy. Then press Paste here."
                p.setFont(look.font(14)), p.setPen(C["faded"])
                p.drawText(r.adjusted(0, tall(28), 0, 200), int(LEFT | WRAP), text if wide_of(text, 14) <= w.wide else text.replace(". ", ".\n"))

    def wheelEvent(self, e):
        """One click of a mouse wheel glides one song on. A touchpad stays direct."""
        turned, bar = e.angleDelta().y(), self.verticalScrollBar()
        if e.pixelDelta().y() or abs(turned) < 120 or look.CALM[0]:
            self.glide.stop()
            return super().wheelEvent(e)
        aim = self.glide.aim if self.glide.state() == self.glide.State.Running else bar.value()
        self.glide.jump(bar.value())
        self.glide.to(max(0, min(bar.maximum(), aim - turned / 120 * self.window_.sizes.row)))


class Flag(QWidget):
    """The three stripes. Orange and yellow carry the songs in the window's seats, blue what the list has to say."""

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.note, self.high, self.beat = window, engine.Note(), [0] * 3, 0.0
        self.shown, self.cut = [None, None], [False, False]  # the songs that are drawn: while a stripe closes it still has its last one
        self.heads = [look.Slide(self, lambda _: self.update(), 1.0) for _ in range(3)]  # how far each color is
        self.tails = [look.Slide(self, lambda _: self.update(), 1.0, 320) for _ in range(3)]  # the color of the song before leaves to the right: it never runs backwards
        self.before, self.moves = [1.0] * 3, [""] * 3  # "start": about to go, "end": nearly there, but nobody knows how long that takes
        self.loop = look.Loop(self, self.on_beat, 2000)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.buttons = SongButton(self, window, "label"), SongButton(self, window, "label"), look.Button(self, does=lambda: self.note.do(), kind="label")
        for button in self.buttons:
            button.hide()

    def full(self, i):
        """How high a stripe is when it's open."""
        size = self.window_.sizes
        if i < 2:
            return size.song
        room = self.words(2) - self.window_.left - (22 if self.note.bad else 0)
        return max(size.blue + 8 if self.note.action else size.blue, 4 * math.ceil((high_of(self.note.text, 14, 600, room) + 16) / 4))

    def words(self, *stripes):
        """Up to where the words go in these stripes."""
        return self.window_.left + self.window_.wide - max(0 if self.buttons[i].isHidden() else self.buttons[i].sizeHint().width() + 12 for i in stripes)

    def spot(self, i):
        """Where the song in this stripe goes: as a row, and the middle of its picture if it's big."""
        w, alone = self.window_, self.big_one()
        right = self.words(i, 2) if alone and alone.song is self.shown[i] else self.words(i)
        return QRectF(w.left, self.bands()[i][0], right - w.left, self.full(i)), w.thick * 1.5 + w.sizes.thin * 1.5 * (1 - w.spread)

    def goals(self, one):
        """How high each one should be. In the empty window, and while there's one song in it, they're all as high as they get."""
        w, blue = self.window_, self.full(2) if self.note.text else self.window_.sizes.thin
        if one and one.song in w.seats or not w.songs.songs:
            return [w.thick, w.thick, w.thick if one else max(w.thick, blue)]
        return [self.full(i) if song else w.sizes.thin for i, song in enumerate(w.seats)] + [blue]

    def sync(self):
        """Takes over what's going on in the list."""
        w, songs = self.window_, self.window_.songs
        now, note = songs.totals(songs.batch), songs.line()
        self.note = engine.Note() if now.size < 2 and note.about in ("count", "end") else note  # one song says it all itself
        self.setAccessibleName(self.note.text)
        self.buttons[2].mean(self.note.action, self.note.action)
        self.buttons[2].show() if self.note.action else w.put_away(self.buttons[2])
        done, moves, busy = [1.0] * 3, [""] * 3, [i for i, song in enumerate(w.seats) if song and song.busy]
        for i in busy:
            song = w.seats[i]
            done[i], moves[i] = song.fraction, {"starting": "start", "again": "start", "converting": "end"}.get(song.step, "")
        if busy and w.only_one():  # all three are about this song, and blue says it if there's something to say
            done, moves = [done[busy[0]]] * 3, ["start" if self.note.about == "update" else moves[busy[0]]] * 3
        elif self.note.text:
            quiet = self.note.about in ("reading", "update") and not now.working
            done[2], moves[2] = now.fraction if now.busy else 0.0 if quiet else 1.0, "start" if quiet else ""
        elif len(busy) == 1:  # the thin ones come along
            done, moves = [done[busy[0]]] * 3, [moves[busy[0]]] * 3
        for i in range(3):
            fresh = i < 2 and w.seats[i] and w.seats[i] is not self.shown[i]
            if fresh:
                self.shown[i] = w.seats[i]
            if i < 2 and w.seats[i]:
                self.buttons[i].about(w.seats[i])
            if fresh or done[i] < self.heads[i].now == 1:
                self.before[i] = self.heads[i].now
                self.heads[i].jump(0.0), self.tails[i].jump(0.0), self.tails[i].to(1.0)
            if done[i] != self.heads[i].aim:
                self.heads[i].to(done[i])
        self.moves = moves
        self.loop.run(any(moves))
        self.update()

    def on_beat(self, value):
        if 0 <= value - self.beat < 0.015:  # 30 times a second is enough
            return
        self.beat = value
        for (top, bottom), move in zip(self.bands(), self.moves):
            if move:
                self.update(int(self.zero()) if move == "start" else 0, int(top), 32 if move == "start" else self.width(), math.ceil(bottom - top) + 1)

    def big_one(self):
        """The song that has all three, if there is one."""
        return next((self.window_.rows[song] for song in self.shown if song in self.window_.rows and self.window_.rows[song].big), None)

    def zero(self):
        """Where the colors start. With one song they come out of its picture."""
        w = self.window_
        return w.big * (w.left + w.picture + 8) if self.big_one() else 0

    def bands(self):
        """From where to where each stripe goes, in whole pixels of the screen: so there's never a gap between them."""
        dpr, away, edge, edges = self.devicePixelRatioF(), self.y(), 0.0, [0.0]
        for high in self.high:
            edge += high
            edges.append(round((edge + away) * dpr) / dpr - away)
        edges[-1] = max(edges[-1], self.height())
        return list(zip(edges, edges[1:]))

    def place(self):
        """After a stripe got higher or lower."""
        w, top, right = self.window_, 0, self.window_.left + self.window_.wide
        for i, button in enumerate(self.buttons):
            row = w.rows.get(self.shown[i]) if i < 2 else None
            big = row.big if row else 0
            button.big = (big > 0.5 or i == 2 and w.big > 0.5) and w.thick >= tall(56)
            size, high = button.sizeHint(), w.goal.blue if i == 2 else self.full(i)
            middle = between(top + high / 2, w.thick * (1.5 if self.buttons[2].isVisibleTo(self) else 2.5), big)
            button.setGeometry(right - size.width(), round(middle - size.height() / 2), size.width(), size.height())
            button.seen = None if big or self.high[i] >= high else QRect(0, round(top) - button.y(), size.width(), round(self.high[i]))
            if not big and 0.2 < w.big < 1:  # the one of the first song is still on its way through here
                button.seen = QRect(0, 0, 0, 1)
            top += self.high[i]
        self.update()

    def paintEvent(self, e):
        p, dpr, zero, alone = QPainter(self), self.devicePixelRatioF(), self.zero(), self.big_one()

        def x(fraction, more=0):
            return round((zero + fraction * (self.width() - zero) + more) * dpr) / dpr
        for i, (top, bottom) in enumerate(self.bands()):
            stripe, head = QRectF(0, top, self.width(), bottom - top), x(self.heads[i].now)
            if self.moves[i] == "start":  # it leans out, ready to go
                head = max(head, x(0, (8 if alone else 13) + (8 if alone else 11) * math.sin(self.beat * math.tau)))
            edge = head if head < self.width() else 0
            tail = x(self.tails[i].now), x(self.before[i])
            parts = (head, self.width(), C[EMPTY[i]]), (0, head, look.STRIPES[i]), (edge - 4, edge, FRONT[i]), (*tail, look.STRIPES[i])
            for start, end, color in parts:
                part = QRectF(start, top, end - start, bottom - top).intersected(QRectF(e.rect()))
                if start < end and not part.isEmpty():
                    p.setClipRect(part)
                    self.paint_part(p, i, stripe, color, alone)

    def paint_part(self, p, i, stripe, ground, alone):
        """The stripe as it looks in one color. Only a part of it gets painted: so words change their color exactly where the ground does."""
        w, note, ink = self.window_, self.note, C["ink"] if ground is C[EMPTY[i]] else WORDS[i]
        room = max(0, 1 - 5 * alone.big) if alone else 1  # a second song shows up when the first one has made room
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.fillRect(stripe, ground)
        if self.moves[i] == "end" and ground is look.STRIPES[i]:  # a light goes over it
            x = (self.beat * 1.6 - 0.3) * stripe.width()
            light = QLinearGradient(x - 140, 0, x + 140, 0)
            for at, strong in (0, 0), (0.5, 0.45), (1, 0):
                light.setColorAt(at, look.shade(WHITE, strong))
            p.fillRect(stripe, light)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for j, song in enumerate(self.shown):
            row = w.rows.get(song)
            if row and (row is alone or j == i) and (song in w.seats or row in w.list.rows[:1]):  # who went further down isn't shown twice
                p.setOpacity(1 if row is alone else room)
                self.cut[j] = row.draw(p, *self.spot(j), ground, ink, look.shade(ink, SOFT), ink)
        if i == 2 and note.text and room:
            p.setOpacity(room)
            draw_line(p, QRectF(w.left, stripe.top(), self.words(2) - w.left, w.goal.blue), 14, note.text, ink, ground if note.bad else None)
        p.setOpacity(1)

    def event(self, e):
        if e.type() not in (QEvent.Type.ToolTip, QEvent.Type.ContextMenu):
            return super().event(e)
        alone, bands = self.big_one(), self.bands()
        i = self.shown.index(alone.song) if alone else next((i for i in range(2) if e.pos().y() < bands[i][1]), 2)
        song = self.shown[i] if i < 2 else None
        if e.type() == QEvent.Type.ToolTip:
            QToolTip.showText(e.globalPos(), f"{song.name}\n{song.artist}" if song and self.cut[i] else "", self)  # without words the old one goes
        elif song:
            self.window_.menu(song, e.globalPos())
        return True


class Box(look.LinkBox):
    """Where links go. While it's empty it can hold an offer: the song behind the link that was just copied."""

    def __init__(self, window):
        super().__init__(window, window.paste)
        self.window_, self.offer, self.picture = window, None, None
        self.setFrame(False), self.setFont(look.font(15)), self.setTextMargins(14, 0, 14, 0)
        self.setPlaceholderText("A song or a whole playlist")
        clear = QPalette()
        clear.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
        self.setPalette(clear)
        self.no = look.Button(self, does=window.songs.turn_down, color="faded")
        self.textChanged.connect(self.show_offer)

    def show_offer(self, *_):
        offer, size = self.window_.songs.offer if not self.text() else None, self.height() - 12
        self.offer, self.picture = offer, look.cover(offer.cover, size, size, 4, self.devicePixelRatioF()) if offer and offer.cover else None
        if offer:
            self.no.mean(offer, offer.no)
            size = self.no.sizeHint()
            self.no.setGeometry(self.width() - size.width() - 4, (self.height() - size.height()) // 2, size.width(), size.height())
            self.no.show()
        else:
            self.window_.put_away(self.no)
        self.update()

    def spot(self):
        """Where the song behind a link stands, in the window, and how big its picture is."""
        return QRectF(self.x() + 6, self.y(), self.no.x() - 6, self.height()), self.height() - 12

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.show_offer()

    def paintEvent(self, e):
        p, offer = QPainter(self), self.offer
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        look.card(p, self, self.rect(), 8, C["paper"], C["ring" if self.hasFocus() else "edge"], 2 if self.hasFocus() else 1)
        if self.window_.lift.row:  # the song is just leaving: no other words under it
            return
        if not offer:
            p.end()
            return super().paintEvent(e)
        r, size = self.spot()
        r.translate(-self.x(), -self.y())
        if offer.kind == "left":
            p.setFont(look.font(15, 600)), p.setPen(C["ink"])
            p.drawText(r.adjusted(10, 0, 0, 0), int(MIDDLE | WRAP), offer.says)
        else:
            cut = draw_song(p, row_places(r, size, offer, offer.says), offer, self.picture, offer.says, C["ink"], C["faded"], C["faded"])
            self.setToolTip(f"{offer.name}\n{offer.artist}" if cut else "")


class Lift(QWidget):
    """An offer that was taken: the song is lifted out of the link box and goes to the top stripe. Further down it would cross other songs."""

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.row, self.slide = window, None, look.Slide(self, self.step, 1.0, 240)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def start(self, row):
        self.row = row
        self.setGeometry(self.window_.rect()), self.show(), self.raise_()
        self.slide.jump(0.0), self.slide.to(1.0)

    def step(self, t):
        if t == 1 or not self.goes_on():
            self.row = None
            self.hide()
            self.window_.update()  # now the stripe draws it
        self.update()

    def goes_on(self):
        return self.row and self.row.song is self.window_.seats[0]

    def paintEvent(self, _):
        if self.goes_on():
            p, w, row, t = QPainter(self), self.window_, self.row, self.slide.now
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            (r, middle), y, line = w.flag.spot(0), w.flag.y(), row.line()[0]
            places = between(row_places(*w.box.spot(), row.song, line), row.places(r.translated(0, y), middle + y), t)
            soft = look.shade(C["ink"], SOFT)
            draw_song(p, places, row.song, row.picture(w.picture if row.big else w.sizes.cover), line, C["ink"], crossing(soft, t) if row.big else soft, C["ink"])


class Answer(QWidget):
    """The line under the link box: the answer to what the person just did, and maybe one thing they can do about it."""

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.note = window, engine.Note()
        self.button = look.Button(self, does=self.act)

    def act(self):
        note, songs = self.note, self.window_.songs
        note.do()
        if songs.answer is note:  # it has done its job. After the Undo of "Cancel all" the engine leaves it standing
            songs.say("")

    def tell(self, note):
        self.note = note
        self.setAccessibleName(note.text)
        self.button.mean(note.text + note.action if note.action else "", note.action)
        self.button.show() if note.action else self.window_.put_away(self.button)
        self.update()

    def words(self):
        left = 22 if self.note.bad else 0
        most = self.window_.wide - left - (self.button.sizeHint().width() + 4 if self.note.action else 0)
        return QRectF(left, 0, min(most, wide_of(self.note.text, 13) + 1), self.height())

    def needs(self):
        """How high it is. There's always room for one line, so a word more or less moves nothing. Only a low window can't spare it."""
        if not self.window_.roomy and not self.note.text:
            return 8
        return max(tall(32), 4 * math.ceil((high_of(self.note.text, 13, 500, self.words().width()) + 14) / 4))

    def resizeEvent(self, _):
        size = self.button.sizeHint()
        self.button.setGeometry(math.ceil(self.words().right()) + 4, (self.height() - size.height()) // 2, size.width(), size.height())

    def paintEvent(self, _):
        p, color = QPainter(self), C["bad" if self.note.bad else "faded"]
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.note.bad:
            look.warning(p, 0, self.height() / 2, color, C["shell"])
        p.setFont(look.font(13)), p.setPen(color)
        p.drawText(self.words(), int(MIDDLE | WRAP), self.note.text)


class Question(QWidget):
    """Asked before closing, in the place of the big line. The songs go on below it."""

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.sure, self.before = window, False, None
        self.stay = look.Button(self, "Keep going", self.answer_stay, "blue")
        self.stop = look.Button(self, "Stop and close", self.answer_stop, "line")
        self.stop.big = True
        self.hide()

    def ask(self):
        before = QApplication.focusWidget()
        self.before = self.before or getattr(before, "song", before)  # a song can have another button by then
        self.show(), self.raise_()
        self.stay.setFocus(BY_KEY)

    def answer_stay(self):
        if self.isVisible():
            w, before, self.before = self.window_, self.before, None
            if before in w.rows:
                before = w.button_of(before)
            elif not isinstance(before, QWidget) or not before.isVisible():
                before = w.box
            before.setFocus(BY_ITSELF)
            self.hide()

    def answer_stop(self):
        self.sure = True
        self.window_.close()

    def text(self):
        n = self.window_.songs.totals().busy
        return f"{engine.many(n)} {'is' if n == 1 else 'are'}n't saved yet. Next time you can finish {'it' if n == 1 else 'them'}."

    def places(self):
        """Where its text stands, and how far down it goes: to the flag, or over as many whole stripes as it needs in a low window."""
        w, flag = self.window_, self.window_.flag
        text = QRectF(w.left, w.heading.bottom(), w.wide, max(tall(28), high_of(self.text(), 14, 500, w.wide) + 8))
        least = round(text.bottom()) + tall(44) + 20
        return text, next((y for y in (flag.y(), *(flag.y() + round(bottom) for _, bottom in flag.bands())) if y >= least), least)

    def resizeEvent(self, _):
        w, (_, bottom), high = self.window_, self.places(), tall(44)
        wide = self.stay.sizeHint().width() + 20, self.stop.sizeHint().width()
        self.stay.setGeometry(w.left, bottom - high - 12, wide[0], high)
        self.stop.setGeometry(w.left + wide[0] + 8, bottom - high - 12, wide[1], high)

    def paintEvent(self, _):
        p, (text, bottom) = QPainter(self), self.places()
        p.fillRect(0, 0, self.width(), bottom, C["shell"])
        p.fillRect(0, bottom, self.width(), self.height(), look.shade(C["shell"], 0.6))
        look.one_line(p, self.window_.heading, "Stop and close Tapelift?", self.window_.letters(), C["ink"])
        p.setFont(look.font(14)), p.setPen(C["ink"])
        p.drawText(text, int(MIDDLE | WRAP), self.text())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.answer_stay()
        else:
            super().keyPressEvent(e)

    def focusNextPrevChild(self, _):
        (self.stop if self.stay.hasFocus() else self.stay).setFocus(BY_KEY)
        return True


class Sheet(QWidget):
    """The flag over the whole window, while a link is held over it."""

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.slide = window, look.Slide(self, self.step, ms=200)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def open(self, on):
        if on:
            self.show(), self.raise_()
        self.slide.to(1.0 if on else 0.0)

    def step(self, value):
        self.setVisible(value > 0)
        self.update()

    def paintEvent(self, _):
        p, flag, t = QPainter(self), self.window_.flag, self.slide.now
        y = flag.y() * (1 - t)
        for color, now in zip(look.STRIPES, flag.high):
            end = y + now * (1 - t) + self.height() / 3 * t
            p.fillRect(QRectF(0, round(y), self.width(), round(end) - round(y)), color)
            y = end
        p.setOpacity(t * t)
        p.setFont(look.font(40 if self.width() >= tall(520) else 32, wide=True)), p.setPen(INK)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Drop the link here")


class Window(look.DropIn, QWidget):
    def __init__(self, songs):
        super().__init__()
        self.songs, self.rows, self.wrong = songs, {}, False  # wrong: the last link was no good, and it's still in the box or spoken about
        self.seats, self.landing = [None, None], []  # the songs in orange and yellow, and those that just left them
        self.last, self.pointer = None, (None, 0.0)  # the song that had the keyboard last. Where the mouse is, and since when
        self.alone, self.big, self.spread = None, 0.0, 0.0  # the song that has the flag to itself, and how far it is with that
        self.was = self.now = self.goal = Places(0, 0, 0, 0, 0.0, 0.0)
        self.sizes, self.roomy, self.left, self.wide, self.heading = ROOMY, True, 28, 584, QRectF()  # resizeEvent works these out
        self.thick, self.picture, self.middle = 72, 168, 96
        self.box, self.go = Box(self), look.Button(self, does=self.press, kind="blue")
        self.answer, self.flag, self.list = Answer(self), Flag(self), List(self)
        self.place_name, self.all = QLabel(self), look.Button(self, does=self.all_of_them)
        self.open, self.change_folder = look.Button(self, "Open folder", songs.open_folder), look.Button(self, "Change folder", self.ask_folder)
        self.place_name.setForegroundRole(QPalette.ColorRole.PlaceholderText), self.place_name.setFont(look.font(13))
        self.lift, self.sheet, self.question = Lift(self), Sheet(self), Question(self)
        self.clock = look.Slide(self, self.step, ms=240)  # one clock for everything that moves: what belongs together stays together
        self.later = QTimer(self, singleShot=True, interval=250, timeout=self.refresh)
        self.taskbar = None  # from when the window is shown
        self.box.returnPressed.connect(self.press), self.box.textChanged.connect(self.show_next)
        self.box.textEdited.connect(lambda: setattr(self, "wrong", False))

        songs.added.connect(self.add), songs.removed.connect(self.remove), songs.changed.connect(self.news), songs.pointed.connect(self.point_at)
        songs.counted.connect(self.refresh), songs.grouped.connect(self.refresh), songs.said.connect(self.refresh)
        songs.offered.connect(self.offer), songs.finished.connect(self.finished)
        songs.spoken.connect(lambda text, now: system.speak(self, text, now))
        if system.MAC:
            self.bar = menu_bar(self)  # its Paste has the same keys
        else:
            paste = QAction("Paste", self, triggered=lambda: self.paste(system.clipboard().text()), autoRepeat=False)
            paste.setShortcuts(QKeySequence.StandardKey.Paste), self.addAction(paste)
        self.setMinimumSize(tall(440), tall(300)), self.resize(tall(640), tall(600))
        self.show_next(), self.refresh()
        self.box.setFocus()

    # ---------- opening and closing ----------
    def open_up(self):
        """Shows the window where it was last time, and tells the computer about it."""
        room, kept = self.screen().availableGeometry(), self.songs.kept().get("window")
        most = room.size() - QSize(16, 48)  # a small laptop has less room
        self.setMinimumSize(self.minimumSize().boundedTo(most))
        if not (isinstance(kept, str) and self.restoreGeometry(QByteArray.fromBase64(kept.encode()))):
            self.resize(self.size().boundedTo(most))
            self.move(room.center() - self.rect().center() - QRect(0, 0, 0, 32).center())
        self.show()
        look.title_bar(self)
        self.taskbar = system.Taskbar(self)
        if system.WINDOWS:
            system.own_pin(self, "Tapelift", "tapelift", look.ASSETS / "icon.ico", look.ASSETS.parent / "app.pyw")
        self.refresh()

    def closeEvent(self, e):
        if self.songs.totals().busy and not self.question.sure:
            e.ignore()
            if self.isMinimized():  # closed from the taskbar: nobody would see the question
                self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized), self.activateWindow()
            self.question.ask()
        else:
            self.songs.keep(window=bytes(self.saveGeometry().toBase64()).decode())

    def changeEvent(self, e):
        if e.type() == QEvent.Type.PaletteChange and self.taskbar:  # day and night
            look.title_bar(self)
        super().changeEvent(e)

    # ---------- links ----------
    def paste(self, text):
        """Pasted, typed or dropped. A link that doesn't work stays in the box, selected, until a better one comes."""
        self.question.answer_stay()
        offer, self.wrong = self.box.offer, not self.songs.paste(text)
        if self.wrong:
            self.box.setText(text), self.box.selectAll(), self.box.setFocus()
            return
        self.box.setText("")
        first = self.seats[0]
        if offer and first and first.vid == offer.vid and first.title and first is self.songs.songs[0]:  # it goes from the box to its stripe
            self.lift.start(self.rows[first])

    dropped = paste

    def press(self):
        """The blue button, and Enter in the box."""
        if self.box.text():
            self.paste(self.box.text())
        elif self.songs.offer and self.songs.offer.kind == "left":
            self.songs.take()
        elif self.songs.offer:
            self.paste(self.songs.offer.text)
        else:
            self.wrong = not self.songs.paste_clipboard()

    def offer(self, offer):
        """The person copied a link, or the offer is over."""
        if offer and self.wrong:  # back with a better one: the wrong link can go
            self.wrong = False
            self.box.setText("")
        self.show_next()
        self.list.tell()

    def undo(self):
        """Ctrl+Z, when there's nothing in the link box to take back."""
        if self.answer.note.action == "Undo":
            self.answer.button.click()

    def copy(self):
        """Copy in a Mac's menu bar: the song that has the keyboard, or what's selected in the link box."""
        song = getattr(QApplication.focusWidget(), "song", None)
        self.songs.act("copy", song) if song and song.state == "saved" else self.box.copy()

    def show_next(self, *_):
        """What the blue button does next."""
        self.box.show_offer()
        self.go.setText("Get MP3" if self.box.text() else self.songs.offer.yes if self.songs.offer else "Paste")
        self.go.setAccessibleName(self.go.text())

    def look_at_clipboard(self):
        self.songs.look_at_clipboard(system.clipboard().text())

    def hover(self, on):
        self.sheet.open(on)

    def event(self, e):
        if e.type() == QEvent.Type.WindowActivate:
            self.look_at_clipboard(), self.songs.seen()
            system.Taskbar.number(0)
        return super().event(e)

    def finished(self, now):
        """Everything is done. Who is looking somewhere else sees it in the taskbar or the Dock: no pop-ups."""
        self.songs.seen() if self.isActiveWindow() else system.Taskbar.number(now.saved)

    # ---------- what the list tells ----------
    def add(self, songs, at=0):
        for song in songs:
            self.rows[song] = self.rows.get(song) or Row(self, song)
        self.list.stale = True

    def remove(self, songs):
        order, gone = self.order(), set(songs)
        held = next((i for i, song in enumerate(order) if self.button_of(song).hasFocus()), None)
        if held is not None and order[held] in gone:  # the keyboard goes to the next one that stays
            stay = [song for song in order[held:] + order[held::-1] if song not in gone]
            self.focus(stay[0]) if stay else self.box.setFocus(BY_ITSELF)
        self.seats = [None if song in gone else song for song in self.seats]
        self.list.point_at(None), self.list.more.hide()
        for song in songs:
            row = self.rows.pop(song)
            self.alone = None if row is self.alone else self.alone
            row.hide(), row.deleteLater()
        self.list.rows = [row for row in self.list.rows if row.song not in gone]
        self.list.moving, self.list.over, self.list.stale = [], None, True

    def news(self, song):
        row = self.rows.get(song)
        if not row:  # the engine sometimes tells about a song before it has added it: refresh makes up for that
            return
        row.news()
        if song in self.seats:
            self.flag.buttons[self.seats.index(song)].about(song), self.flag.update()
        elif row.needs() != row.high:
            self.list.stale = True

    def refresh(self, *_):
        """Something is different. Under the box only answers: how the list is doing is in the blue stripe, or in the song if there's only one."""
        early = [song for song in self.songs.songs if song not in self.rows]
        if early:
            self.add(early)
        self.seat()
        self.flag.sync(), self.list.tell()
        note, everything, now, reading = self.songs.shown, self.songs.totals(), self.songs.totals(self.songs.batch), any(p.reading for p in self.songs.lists)
        self.answer.tell(note if note and note.about in ("answer", "link") else engine.Note())
        busy = everything.busy or reading
        self.all.mean("cancel" if busy else "clear", "Cancel all" if busy else "Clear list")
        self.all.setToolTip("" if busy else "Empties the list. Your MP3s stay in the folder.")
        self.all.show() if self.songs.songs and not busy or reading or busy and len(self.songs.songs) > 1 else self.put_away(self.all)  # one song has its own Cancel
        self.setWindowTitle(self.songs.title())
        if self.taskbar:
            self.taskbar.show(now.fraction, bool(self.songs.hold))
        if self.question.isVisible():
            self.question.update() if everything.busy else self.question.answer_stay()
        self.place_foot()
        self.arrange()

    def point_at(self, song):
        """This is the one that was there already: it comes into sight and lights up."""
        if song in self.rows:
            if song not in self.seats:
                self.list.reveal(self.rows[song])
            self.rows[song].shine("butter")

    # ---------- who sits in a stripe ----------
    def seat(self):
        """The two songs that are being made, or are next. Who is done makes room for the next one, or goes when nothing gets in anybody's way."""
        first = heapq.nsmallest(2, (s for s in self.songs.songs if s.busy), key=lambda s: (s.state != "working", s.turn))
        new = [s for s in first if s not in self.seats]
        for i, song in enumerate(self.seats):
            if song and song not in first and (new or song.state == "cancelled" or self.may_move()):
                self.take_seat(i, new.pop(0) if new else None)
        for song in new:
            self.take_seat(self.seats.index(None), song)

    def take_seat(self, i, song):
        """The stripe's next song, or None. The one that was there goes to its place in the list. The keyboard stays with its song."""
        old, self.seats[i], button = self.seats[i], song, self.flag.buttons[i]
        if old:
            row = self.rows[old]
            self.landing.append((row, self.flag.y() + (self.sizes.thin * 3 // 2 if row.big else round(sum(self.flag.high[:i])) + self.sizes.thin // 2)))
            row.big or row.shine(EMPTY[i])
            if button.hasFocus():
                row.button.setFocus(BY_KEY if button.ring else BY_ITSELF)
        if song:
            button.about(song), button.show()
            if self.rows[song].button.hasFocus():
                button.setFocus(BY_KEY if self.rows[song].button.ring else BY_ITSELF)
        else:
            self.put_away(button)
        self.list.stale = True

    def may_move(self):
        """Nothing moves away from under a pointer that's on its way to a button."""
        at, now = QCursor.pos(), time.monotonic()
        if at != self.pointer[0]:
            self.pointer = at, now
        area = QRect(0, self.flag.y(), self.width(), self.list.geometry().bottom() - self.flag.y())
        if now - self.pointer[1] > 0.2 or not self.isActiveWindow() or not area.contains(self.mapFromGlobal(at)):
            return True
        self.later.start()
        return False

    # ---------- where everything is ----------
    def letters(self):
        return look.font(32 if self.roomy else 22, wide=True)

    def resizeEvent(self, _):
        w, h = self.width(), self.height()
        self.roomy, wide = h >= tall(420), w >= tall(520)
        self.sizes = Sizes(*map(tall, ROOMY if self.roomy else LOW))
        self.wide = min(w - (56 if wide else 40), tall(720))
        self.left = (w - self.wide) // 8 * 4
        self.heading = QRectF(self.left, 20 if self.roomy else 8, self.wide, tall(36 if self.roomy else 28))
        y, high = int(self.heading.bottom()) + (8 if self.roomy else 4), self.sizes.box
        go = math.ceil((max(wide_of(text, *self.go.letters()) for text in ("Get MP3", "Finish them")) + (40 if wide else 28)) / 4) * 4
        self.box.setGeometry(self.left, y, self.wide - go - 8, high), self.go.setGeometry(self.left + self.wide - go, y, go, high)
        top = y + high + tall(32) + (12 if self.roomy else 0)  # where the flag starts
        self.thick = max(self.sizes.thin, min(tall(72), (h - top - self.foot() - tall(100)) // 12 * 4))
        self.picture = min(7 * self.thick // 3, self.wide // 3) // 8 * 8
        self.middle = 3 * (self.thick - self.sizes.thin) // 2  # of the picture of a song that's alone, once it's in the list
        self.sheet.setGeometry(self.rect())
        self.place_foot()
        self.flag.sync()  # one song may have got the room to be big, or lost it
        self.list.stale = True
        self.arrange(glide=False)
        self.question.setGeometry(self.rect()), self.question.resizeEvent(None)

    def foot(self):
        """How high the bottom line is."""
        return tall(32) + (16 if self.roomy else 8)

    def place_foot(self):
        y, x, right = self.height() - self.foot() + (8 if self.roomy else 4), self.left, self.left + self.wide + 12
        for button in self.open, self.change_folder, self.all:
            button.resize(button.sizeHint())
        self.all.move(right - self.all.width(), y)
        text = f"Saves to {self.songs.folder_name}"
        room = right - x - sum(button.width() for button in (self.open, self.change_folder, self.all)) - 24
        wide = min(room, wide_of(text, 13) + 1)
        self.place_name.setText(QFontMetricsF(look.font(13)).elidedText(text, Qt.TextElideMode.ElideRight, wide))
        self.place_name.setToolTip(str(self.songs.folder)), self.place_name.setGeometry(x, y, wide, tall(32))
        self.open.move(x + wide + 8, y), self.change_folder.move(self.open.x() + self.open.width() + 8, y)

    def only_one(self):
        """The one song there is, if it can be big: not when a whole playlist is coming, and a narrow window has no room for a long message."""
        songs = self.songs.songs
        if len(songs) == 1 and self.thick >= tall(44) and not any(p.reading for p in self.songs.lists):
            return self.rows[songs[0]] if self.wide >= tall(480) or songs[0].state != "failed" and not self.flag.note.text else None

    def arrange(self, glide=True):
        """Works out where everything belongs, and lets it glide there."""
        songs, list_, glide = self.songs.songs, self.list, glide and self.isVisible()
        above, below = (8, 4) if self.roomy or self.answer.note.action else (0, 0)  # around its button
        self.answer.setGeometry(self.left, self.box.y() + self.box.height() + above, self.wide, self.answer.needs()), self.answer.resizeEvent(None)
        one = self.only_one()
        if one and one is not self.alone:
            self.alone, list_.stale = one, True
            self.big = self.spread = 1.0 if one.at is None else 0.0  # a new one comes big, others grow
        top = self.answer.y() + self.answer.height() + below
        goal = Places(top, *self.flag.goals(one), 1.0 if one else 0.0, 1.0 if one and one.song in self.seats else 0.0)
        if glide and goal == self.goal and not list_.stale:
            return
        new = bool(songs) and songs[0] not in self.seats and self.rows[songs[0]].at is None
        self.was, self.goal, list_.stale = Places(*self.now[:4], self.big, self.spread) if glide else goal, goal, False
        list_.lay(glide, sum(goal[:4]), self.landing, to_top=new)
        self.landing = []
        self.clock.jump(0.0)
        self.step(0.0 if glide else 1.0)
        glide and self.clock.to(1.0)

    def step(self, t):
        self.now = between(self.was, self.goal, t)
        top, *self.flag.high, self.big, self.spread = self.now
        bottom = round(top + sum(self.flag.high))
        self.flag.setGeometry(0, round(top), self.width(), bottom - round(top))
        self.list.setGeometry(0, bottom, self.width(), max(0, self.height() - self.foot() - bottom))
        self.list.step(t), self.flag.place()
        if self.alone:
            self.alone.place_button(), self.alone.update()
        if t == 1:
            self.flag.shown = [song if song in self.seats else None for song in self.flag.shown]
            self.alone = self.alone if self.big else None

    def wheelEvent(self, e):
        """The list also scrolls while the mouse is over the stripes: they can take more room than it has."""
        self.list.wheelEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), C["shell"])
        look.one_line(p, self.heading, "Paste a YouTube link", self.letters(), C["ink"])

    # ---------- the keyboard ----------
    def order(self):
        """The songs from top to bottom, as they're seen."""
        return [song for song in self.seats if song] + [row.song for row in self.list.rows]

    def button_of(self, song):
        return self.flag.buttons[self.seats.index(song)] if song in self.seats else self.rows[song].button

    def focus(self, song):
        self.button_of(song).setFocus(BY_KEY)
        if song not in self.seats:
            self.list.reveal(self.rows[song])

    def put_away(self, button):
        """Hides a button. If it has the keyboard, that goes to the link box first: Qt would give it to the next song's Cancel."""
        if button.hasFocus():
            self.box.setFocus(BY_ITSELF)
        button.hide()

    def key_on(self, song, e):
        """The keys that work on a song. Returns True if it was one of them."""
        order, key, page = self.order(), e.key(), max(1, self.list.height() // self.sizes.row - 1)
        i, last = order.index(song), len(order) - 1
        to = {Qt.Key.Key_Down: i + 1, Qt.Key.Key_Up: i - 1, Qt.Key.Key_PageDown: i + page, Qt.Key.Key_PageUp: max(0, i - page), Qt.Key.Key_Home: 0, Qt.Key.Key_End: last}.get(key)
        if to is not None:
            self.box.setFocus(BY_ITSELF) if to < 0 else self.focus(order[min(to, last)])
        elif key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):  # a Mac calls the second one delete
            self.songs.act("cancel" if song.busy else "remove", song)
        elif e.matches(QKeySequence.StandardKey.Copy) and song.state == "saved":
            self.songs.act("copy", song)
        elif key == Qt.Key.Key_Menu or key == Qt.Key.Key_F10 and e.modifiers() == Qt.KeyboardModifier.ShiftModifier:
            self.menu(song)
        else:
            return False
        return True

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Down and self.order():  # from the link box into the songs
            self.focus(self.order()[0])
        elif e.key() == Qt.Key.Key_Escape and self.wrong:
            self.wrong = False
            self.box.setText(""), self.songs.say("")
        elif e.matches(QKeySequence.StandardKey.Undo):
            self.undo()
        else:
            super().keyPressEvent(e)

    def focusNextPrevChild(self, on):
        """Tab goes from top to bottom, as it looks. All the songs are one stop: the one that had the keyboard last."""
        now, order, blue = QApplication.focusWidget(), self.order(), self.flag.buttons[2]
        song = self.last if self.last in order else order[0] if order else None
        songs = ([self.button_of(song), blue] if song in self.seats else [blue, self.button_of(song)]) if song else [blue]
        stops = [x for x in (self.box, self.box.no, self.go, self.answer.button, *songs, self.open, self.change_folder, self.all) if x.isVisible()]
        at = stops.index(now) if now in stops else -1
        stop = stops[(at + (1 if on else -1)) % len(stops)]
        self.focus(song) if song and stop is self.button_of(song) else stop.setFocus(BY_KEY if on else Qt.FocusReason.BacktabFocusReason)
        return True

    def menu(self, song, at=None):
        """What can be done with a song, where the mouse is. From the keyboard it opens below the song's button."""
        menu, button = look.dress_menu(QMenu(self)), self.button_of(song)
        for key, words in self.songs.actions(song):
            menu.addAction(words, lambda key=key: self.songs.act(key, song))
        menu.popup(at or button.mapToGlobal(button.rect().bottomLeft()))
        if not at:
            menu.setActiveAction(menu.actions()[0])

    # ---------- the folder, the whole list, closing ----------
    def ask_folder(self):
        ask = QFileDialog(self, "Where should songs go?", str(self.songs.folder))
        ask.setFileMode(QFileDialog.FileMode.Directory), ask.setOption(QFileDialog.Option.ShowDirsOnly)
        ask.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        ask.fileSelected.connect(self.songs.choose)
        ask.open()

    def all_of_them(self):
        self.songs.cancel_all() if self.all.meaning == "cancel" else self.songs.clear()


def menu_bar(window):
    """On a Mac people look for things in the bar at the top of the screen. The same words as in the window, and nothing that isn't in there."""
    bar, key, songs, box, actions = QMenuBar(), QKeySequence.StandardKey, window.songs, window.box, {}

    def menu(title, *items):
        m = bar.addMenu(title)
        for item in items:
            if not item:
                m.addSeparator()
                continue
            words, do, keys, *role = item
            action = QAction(words, bar, triggered=lambda _=False, do=do: do())
            action.setMenuRole(role[0] if role else QAction.MenuRole.NoRole)  # Qt would move some of these somewhere else because of their first word
            if keys:
                action.setShortcut(QKeySequence(keys))
            m.addAction(action)
            actions[words] = action
        return m

    def look_at_list():
        now = songs.totals()
        actions["Cancel all"].setEnabled(now.busy > 0), actions["Clear list"].setEnabled(bool(songs.songs) and not now.busy)

    menu("File", ("Open folder", songs.open_folder, "Ctrl+O"), ("Change folder...", window.ask_folder, ""), None, ("Cancel all", songs.cancel_all, "Ctrl+."), ("Clear list", songs.clear, ""), None, ("Close", window.close, key.Close),
         ("About Tapelift", lambda: songs.say(f"Tapelift {engine.VERSION}. Free, made by mattlovescode."), "", QAction.MenuRole.AboutRole)).aboutToShow.connect(look_at_list)
    menu("Edit", ("Undo", lambda: box.undo() if box.isUndoAvailable() else window.undo(), key.Undo), ("Redo", box.redo, key.Redo), None,
         ("Cut", box.cut, key.Cut), ("Copy", window.copy, key.Copy), ("Paste", lambda: window.paste(system.clipboard().text()), key.Paste), ("Select all", box.selectAll, key.SelectAll))
    menu("Window", ("Minimize", window.showMinimized, "Ctrl+M"), ("Zoom", lambda: window.showNormal() if window.isMaximized() else window.showMaximized(), ""))
    menu("Help", ("Tapelift Help", lambda: system.browse("https://github.com/mattlovescode/tapelift#readme"), key.HelpContents))
    return bar
