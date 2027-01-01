"""Tapelift's window: a cassette.

What's printed on its label stays where it is: the line for a link, the blue button, and the tape, which shows how far all the songs are. The songs
come out from under it like the card in its case, a row each, always equally high. The window is as high as they need, up to most of the screen, for
as long as nobody sizes it by hand. In a bigger window the cassette keeps its shape.
"""
import math
import time

from PySide6.QtCore import QByteArray, QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QCursor, QKeySequence, QMouseEvent, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QApplication, QFileDialog, QFrame, QLabel, QMenu, QMenuBar, QProgressBar, QScrollArea, QScroller, QWidget

import look
import songs as engine
import system
from look import C, name_lines, sentence_lines, tall, wide_of

WIDE, NARROW, MOST = 600, 520, 752  # how wide the window opens, how narrow it can get, and how wide the cassette gets in a bigger one
ROW, END = 64, 8  # how high a song is, and the end of the card under the last one
COVER = 48
BY_KEY, BY_ITSELF = Qt.FocusReason.TabFocusReason, Qt.FocusReason.OtherFocusReason
# All of these, and everything in tall(), grow when Windows is set to bigger text.


def cassette(folded=False):
    """How high the cassette is, and how flat it folds in a low window. Only what has words in it grows with the text, and the gaps don't: so the songs keep their room."""
    return 32 + sum(map(tall, (44, 40, 40, 32))) if folded else 88 + sum(map(tall, (52, 40, 80, 32)))


def brush(widget):
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    return p


def stack(p, r, lines, digits=False):
    """Lines under each other, in the middle of r. Each is (text, pixels, weight, color, how high)."""
    y = r.center().y() - sum(line[4] for line in lines) / 2
    for text, pixels, weight, color, high in lines:
        look.one_line(p, QRectF(r.x(), y, r.width(), high), text, look.font(pixels, weight, digits=digits), color)
        y += high


def draw_cover(p, widget, thing, spot, strong=1.0):
    """The picture of a song or an offer, or a small cassette until it's here."""
    picture = look.cover(thing.cover, spot.width(), spot.height(), 4, widget.devicePixelRatioF())
    if picture:
        p.setOpacity(strong)
        p.drawPixmap(spot.topLeft(), picture)
        p.setOpacity(1)
    else:
        look.no_cover(p, spot, C["ink"])


def briefly(songs, song):
    """What's happening with it, without the percent: a screen reader would say every change."""
    return "Downloading" if song.state == "working" and song.step == "downloading" and not song.slow else songs.says(song)


# ---------- the label ----------
class Line(look.LinkBox):
    """The line on the label. While it's empty it says what to do, or shows the song whose link was just copied."""
    FRONT = 6  # the cursor of an empty line blinks here, in front of the big words

    def __init__(self, window):
        super().__init__(window, window.paste)
        self.window_, self.offer = window, None
        self.composing = ""  # what an input method is still putting together, or an accent that waits for its letter: that isn't in text() yet
        self.setFrame(False), self.setFont(look.font(16))
        self.textChanged.connect(self.place_text), self.place_text()
        clear = QPalette()
        clear.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
        self.setPalette(clear)

    def place_text(self, text=""):
        """What's typed starts where the line under it starts. Qt has 2 pixels of its own on the left."""
        self.setTextMargins((self.FRONT - 2) * bool(text), 0, 0, 4)

    def tell(self, offer):
        """What's offered on it, or nothing."""
        self.offer = offer
        self.setAccessibleDescription(f"{offer.says}{': ' + offer.spoken if offer.spoken else ''}. Press Enter: {offer.yes}." if offer else "A song or a whole playlist. On YouTube, press Share, then Copy.")
        if not offer:
            self.setToolTip("")
        self.update()

    def inputMethodEvent(self, e):
        super().inputMethodEvent(e)
        self.composing = e.preeditString()
        self.place_text(self.text() or self.composing), self.update()

    def keyPressEvent(self, e):
        if e.key() != Qt.Key.Key_Space or self.text():  # no link starts with a space, and the line would look empty: whatever was offered on it would be gone
            super().keyPressEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        p, r, over = brush(self), QRectF(self.rect()).adjusted(self.FRONT, 0, 0, -4), self.window_.over
        here = self.hasFocus() or over  # thicker too, and not only another color: with an offer on it there's no cursor
        look.card(p, self, QRectF(self.FRONT, self.height() - 1 - 2 * here, r.width(), 1 + 2 * here), 0, C["ring" if here else "edge"])
        offered, empty = self.offer and not self.composing, not self.text() and not self.composing
        if over or offered:
            p.fillRect(QRectF(0, 0, self.width(), r.height()), C["paper"])  # no cursor now
        if offered and not over:
            self.paint_offer(p, r)
        elif over or empty:
            words = "Drop the link here" if over else "Paste a YouTube link"
            p.setFont(look.font(look.fitting(words, 30, r.width()), wide=True)), p.setPen(C["ink"])
            p.drawText(r.adjusted(-1, 0, 4, 0), Qt.AlignmentFlag.AlignVCenter, words)

    def paint_offer(self, p, r):
        offer, size, cut = self.offer, tall(40), False
        if offer.vid:
            spot = QRectF(r.x(), r.center().y() - size / 2, size, size)
            draw_cover(p, self, offer, spot)
            r.setLeft(spot.right() + 12)
        name = offer.name if offer.vid else offer.says
        big = 20 if wide_of(name, 20, 700) <= r.width() else 16
        if name:
            lines, cut = name_lines(name, big, 700, int(r.width()))
            lines = [(line, big, 700, C["ink"], tall(24 if big == 20 else 20)) for line in lines]
            if len(lines) == 1 and offer.artist:
                lines.append((offer.artist, 13, 500, C["faded"], tall(20)))
            else:
                cut |= bool(offer.artist)
            stack(p, r, lines)
        else:
            look.no_name(p, r.adjusted(0, 0, 0, -tall(20)), 15, C["ink"]), look.no_name(p, QRectF(r.x(), r.center().y(), tall(80), tall(20)), 12, C["ink"])
        self.setToolTip(f"{offer.name}\n{offer.artist}".strip() if cut else "")


class Says(QLabel):  # a label for screen readers: of a plain widget a Mac tells them nothing. It paints itself
    """What there is to say, right under the line. There's always room for two lines, so nothing moves when it changes."""

    def __init__(self, window):
        super().__init__(window)
        self.what = self.text, self.sign, self.strong, self.more, self.tint = "", "", False, "", "faded"

    def tell(self, *what):
        """The words, the sign before them ("good", "bad" or none), if they're what it's all about, and maybe a second line with its color."""
        if what != self.what:
            self.what = self.text, self.sign, self.strong, self.more, self.tint = what
            self.setAccessibleName(" ".join(filter(None, (self.text, self.more))))
            self.update()

    def paintEvent(self, _):
        p, r, color = brush(self), QRectF(self.rect()), C[self.sign or ("ink" if self.strong else "faded")]
        if self.sign:
            r.setLeft(look.broad(22))
        pixels, weight = (15, 600) if self.strong else (14, 500)
        words = sentence_lines(self.text, pixels, weight, int(r.width()))
        high = min(tall(20 if len(words) == 1 else 18), r.height() / len(words))
        lines = [(line, pixels, weight, color, high) for line in words]
        if self.more and len(lines) == 1:
            lines.append((self.more, 13, 500, C[self.tint], tall(18)))
        stack(p, r, lines)
        if self.sign:
            look.sign(p, self.sign, 0, r.center().y() - sum(line[4] for line in lines) / 2 + high / 2, color, C["paper"])


class Tape(QProgressBar):
    """The stripes, and in the middle of them the cassette's own window: how far all the songs are. The tape gets longer, the number stands beside
    its end, and the reels turn while something comes in."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setValue(0), self.setAccessibleName("All songs")
        self.number, self.turned, self.seen, self.phase = "", [0.0, 24.0], 0.0, 0.0
        self.at = look.Slide(self, self.wind, ms=450)
        self.side = look.Slide(self, lambda _: self.update(), ms=300)  # the number is on the right of the tape's end, and from half way on the left
        self.loop = look.Loop(self, self.turn, ms=4000)

    def tell(self, part, number, moving):
        if number != self.number:
            self.number = number
            self.setAccessibleName(f"{number} done" if number else "All songs")
            self.update()
        if part != self.at.aim:
            self.at.to(part), self.setValue(round(part * 100))
        if moving != self.loop.wanted:
            self.loop.run(moving)
            self.update()

    def spin(self, mm):
        """So many millimeters of tape go from the right reel to the left one. The fuller a reel is, the slower it turns."""
        for i, full in enumerate((self.seen, 1 - self.seen)):
            self.turned[i] += math.degrees(mm / math.sqrt(64 + full * 377))

    def wind(self, at):
        if not look.CALM[0]:
            self.spin(150 * (at - self.seen))
        if (at > 0.5) != (self.seen > 0.5):
            self.side.to(float(at > 0.5))
        self.seen = at
        self.update()

    def turn(self, phase):
        self.spin(47.6 * 4 * ((phase - self.phase) % 1))
        self.phase = phase
        for reel in self.reels():
            r = 24 * self.height() / 80
            self.update(QRectF(reel.x() - r, reel.y() - r, 2 * r, 2 * r).toAlignedRect())

    def glass(self):
        h = self.height()
        return QRectF((self.width() - 3.8 * h) / 2, 0, 3.8 * h, h)

    def reels(self):
        g, r = self.glass(), self.height() / 2
        return QPointF(g.left() + r, g.center().y()), QPointF(g.right() - r, g.center().y())

    def spot(self, view, end, k):
        """Where the middle of the number is, how big it is, and the room it needs: the line at the tape's end leaves that free."""
        side, pixels, room = self.side.now, 15 if k > 0.7 * look.BIGGER else 13, QPainterPath()
        while pixels > 11 and wide_of(self.number, pixels, 700) + 6 > view.width():  # a thousand songs in a low window: it would run into the wheel
            pixels -= 1
        half = min(wide_of(self.number, pixels, 700) + 6, view.width()) / 2
        x = ((end + view.right()) * (1 - side) + (view.left() + end) * side) / 2  # in the middle of the longer part
        if 2 * half > max(end - view.left(), view.right() - end):  # or of both
            x = view.center().x()
        x = max(view.left() + half, min(view.right() - half, x))  # also while it changes sides
        if self.number:
            high = pixels * look.BIGGER
            room.addRect(QRectF(x - half + 2, view.center().y() - high / 2, 2 * half - 4, high))
        return x, pixels, room

    def paintEvent(self, _):
        p, w, h = brush(self), self.width(), self.height()
        k, stripe = h / 80, round(h / 20) * 4
        y = (h - 3 * stripe) // 2
        for i, color in enumerate(look.STRIPES):  # each one down to the end, so there's never a gap between them
            look.card(p, self, QRectF(0, y + i * stripe, w, (3 - i) * stripe), 0, color)
        look.card(p, self, self.glass(), h / 2, C["case"])
        left, right = self.reels()
        view = QRectF(left.x() + 34 * k, left.y() - 20 * k, right.x() - left.x() - 68 * k, 40 * k)
        shape = QPainterPath()
        shape.addRoundedRect(view, 4 * k, 4 * k)
        p.fillPath(shape, C["no tape"])
        far = 34 * k + view.width() * (0.07 + 0.95 * self.seen)  # a bit of it is there from the start, and in the end it's all there
        x, pixels, room = self.spot(view, left.x() + far, k)
        p.save(), p.setClipPath(shape), p.setPen(Qt.PenStyle.NoPen), p.setBrush(C["tape"]), p.drawEllipse(left, far, far)
        if self.loop.wanted or 0 < self.seen < 1:  # where it ends, also while it stands still
            p.setClipPath(shape - room), p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(C["progress" if self.loop.wanted else "case text"], 3 * k)), p.drawEllipse(left, far, far)
        p.restore()
        if C["tape"] == C["no tape"]:  # the contrast themes have one color for both: so the window gets an edge
            p.strokePath(shape, QPen(C["hub"], 2 * k))
        for at, turned in (left, self.turned[0]), (right, self.turned[1]):
            p.save(), p.translate(at), p.rotate(turned), p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(C["hub"]), p.drawEllipse(QPointF(), 23 * k, 23 * k)
            p.setBrush(C["case"]), p.drawEllipse(QPointF(), 14 * k, 14 * k)
            p.setBrush(C["hub"])
            for _ in range(6):
                p.drawRect(QRectF(-2.2 * k, -15 * k, 4.4 * k, 6 * k)), p.rotate(60)
            p.restore()
        if self.number:
            p.setFont(look.font(pixels, 700, digits=True)), p.setPen(C["hub"])
            p.drawText(QRectF(round(x) - w, view.y(), 2 * w, view.height()), Qt.AlignmentFlag.AlignCenter, self.number)


class Folder(QLabel):
    """Where songs go. The whole path is in the tooltip."""
    text, later = "", False

    def tell(self, name, path, later):
        self.later = later  # some songs still go to another one
        self.text = f"{'New songs go' if later else 'Saves'} to {name}"
        self.setAccessibleName(self.text), self.setToolTip(path)  # a screen reader says both
        self.update()

    def paintEvent(self, _):
        look.one_line(brush(self), QRectF(self.rect()), self.text, look.font(13), C["on blue" if self.window().over else "case text"])


# ---------- the songs ----------
class SongButton(look.Button):
    """A button in a song's row, and the keys that work on that song."""

    def __init__(self, row, does):
        super().__init__(row, does=does, kind="pill")
        self.row, self.song = row, row.song

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.row.window_.last = self.song
        self.row.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.row.update()

    def keyPressEvent(self, e):
        self.row.window_.key_on(self, e) or super().keyPressEvent(e)

    def hitButton(self, at):
        """Not while a finger moves the list, or stops it: the button goes along under the finger, so Qt would take that for a press."""
        return QScroller.scroller(self.row.window_.list.viewport()).state() != QScroller.State.Dragging and super().hitButton(at)

    def mousePressEvent(self, e):
        list_ = self.row.window_.list
        list_.hit = None
        if not list_.moving and time.monotonic() - list_.came > 0.5:  # or else it was meant for the song that was here before
            super().mousePressEvent(e)


class Row(QWidget):
    """One song. However long its name is and whatever happens to it, it's as high as the others: three lines are the most it has."""

    def __init__(self, window, song):
        super().__init__(window.list.body)
        self.window_, self.song, self.state, self.glow, self.pressed = window, song, "", 0.0, None
        self.slide = self.fade = None  # how far it is, and how it lights up: made when they're needed
        self.button, self.more = SongButton(self, self.act), SongButton(self, lambda: window.menu(song, self.more))
        self.more.setToolTip("More"), self.more.setAccessibleDescription(" "), self.setAccessibleDescription(" ")  # blank: a screen reader gets everything from the button, and once
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)  # and not that it's opaque: then Qt paints a row that just moved over the scroll bar
        self.resize(window.list.width(), tall(ROW))
        self.news()

    def act(self):
        key = self.button.meaning
        self.window_.songs.act(key, self.song)
        if key == "play" == self.button.meaning:  # a music player takes a moment to open, and with a second press the song would start again
            self.button.rest(2)

    @property
    def narrow(self):
        return self.width() < tall(560)

    def news(self):
        """Something about the song is different."""
        song, songs = self.song, self.window_.songs
        key, words = songs.actions(song)[0]
        says = briefly(songs, song)
        self.button.quiet = song.state == "waiting"
        self.button.mean(key, words, f"{words}, {song.spoken}" + f", {says}" * (not song.busy), "" if self.narrow else key)  # while it's on its way the name stays: each new one is said
        self.button.setAccessibleDescription(", ".join(filter(None, (says * song.busy, song.length))))
        self.more.mean("more", "", f"More, {song.spoken}", "more")
        if song.state == "working":
            self.slide = self.slide or look.Slide(self, lambda _: self.update(self.rule()), song.fraction)
            if self.state != "working":  # one more try starts at the left again
                self.slide.jump(song.fraction)
            self.slide.to(song.fraction)
        if song.state != self.state:
            if (self.state, song.state) == ("working", "saved"):
                self.shine()
            if self.state or song.state == "working":  # a new one that waits doesn't change where the work is
                self.window_.list.changed = True
            self.state = song.state
            self.window_.list.state_changed()
        self.setCursor(Qt.CursorShape.OpenHandCursor if key == "play" else Qt.CursorShape.ArrowCursor)  # also when its file is gone, or back
        self.place_buttons()
        self.update()

    def shine(self):
        """Lights up for a moment: it's done, or it's the one that was there already."""
        self.fade = self.fade or look.Slide(self, self.set_glow, ms=900)
        self.fade.jump(1.0)
        if look.CALM[0]:  # without the motion, but not without the light
            self.set_glow(0.5), QTimer.singleShot(1500, self, lambda: self.fade.to(0.0))
        else:
            self.fade.to(0.0)

    def set_glow(self, value):
        self.glow = value
        self.update()

    def place_buttons(self):
        x, high = self.width() - 8, self.height()
        for button in self.more, self.button:
            size = button.sizeHint()
            x -= size.width()
            button.setGeometry(x, (high - size.height()) // 2, size.width(), size.height())

    def resizeEvent(self, _):
        self.button.sign = "" if self.narrow else self.button.meaning
        self.place_buttons()

    def rule(self):
        """The line under the song. While it's coming in, the line shows how far it is."""
        return QRect(16, self.height() - 4, self.width() - 32, 4)

    def paintEvent(self, _):
        p, song, over = brush(self), self.song, self.underMouse()
        all_, ground = self.rect().adjusted(-1, -1, 1, 1), C["held" if self.button.hasFocus() or self.more.hasFocus() else "over" if over else "paper"]
        p.fillRect(all_, ground)  # at 125 % its edges lie between two pixels: both are its own
        if self.glow:
            p.fillRect(all_, look.shade(look.STRIPES[1], self.glow * (0.5 if C["paper"].lightness() > 128 else 0.3)))
        quiet, bad = song.state in ("waiting", "cancelled") or song.lost, song.state == "failed"
        size = tall(COVER)
        draw_cover(p, self, song, QRectF(16, (self.height() - size) / 2, size, size), 0.4 if quiet or bad else 1)
        r = QRectF(16 + size + 12, 0, self.button.x() + 4 - 12 - 16 - size - 12, self.height())
        ink, color = C["faded" if quiet else "ink"], C["bad" if bad else "good" if song.state == "saved" and not song.lost else "faded"]
        below = sentence_lines(self.window_.songs.says(song), 13, 500, int(r.width()) - look.broad(22) * bad)
        names, cut = name_lines(song.name, 15, 600, int(r.width()), max(1, 3 - len(below)))
        one, two = (tall(20), tall(18)) if len(names) + len(below) == 2 else (look.broad(18), look.broad(16))  # three lines need all the room there is
        y = r.center().y() - (one * len(names) + two * len(below)) / 2
        name = QRectF(r.x(), y, r.width(), one * len(names))
        if song.name:
            stack(p, name, [(line, 15, 600, ink, one) for line in names])
            used = wide_of(names[-1], 15, 600) + look.broad(8)  # who made it stands behind it, if there's room
            if song.artist:
                cut |= r.width() - used <= tall(56) or look.one_line(p, QRectF(r.x() + used, name.bottom() - one, r.width() - used, one), song.artist, look.font(15), C["faded"])
        else:
            look.no_name(p, name, 15, C["ink"])
        line = QRectF(r.x(), name.bottom(), r.width(), two * len(below))
        if bad:
            look.sign(p, "bad", r.x(), line.y() + two / 2, color, ground)
            line.setLeft(r.x() + look.broad(22))
        stack(p, line, [(text, 13, 500, color, two) for text in below], digits=True)
        if song.length and not self.narrow and not bad and not song.lost and song.state != "cancelled":  # all in one column, whatever the buttons say
            p.setFont(look.font(13, digits=True)), p.setPen(C["faded"])
            p.drawText(QRectF(self.width() - tall(228), line.y(), tall(64), two), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, song.length)
        tip = f"{song.name}\n{song.artist}".strip() if cut else ""
        if tip != self.toolTip():
            self.setToolTip(tip)
        self.paint_rule(p, QRectF(self.rule()))

    def paint_rule(self, p, r):
        song, list_ = self.song, self.window_.list
        if song.state != "working":
            if list_.rows[-1:] != [self]:
                look.card(p, self, r.adjusted(tall(COVER) + 12, 3, 0, 0), 0, C["rule"])
            return
        look.card(p, self, r, 2, look.shade(C["edge"], 0.35))  # see-through, so it's there on every ground
        look.card(p, self, QRectF(r.x(), r.y(), r.width() * (self.slide.now if self.slide else song.fraction), r.height()), 2, C["progress"])
        if song.step != "downloading" and not look.CALM[0]:  # nothing to measure right now: a light goes over the line
            long = r.width() / 5
            p.setClipRect(r)
            look.card(p, self, QRectF(r.x() - long + (r.width() + long) * list_.phase, r.y(), long, r.height()), 2, look.STRIPES[1] if song.step == "converting" else C["progress"])

    # with the mouse
    def mousePressEvent(self, e):
        self.window_.list.hit = self
        finger = e.source() != Qt.MouseEventSource.MouseEventNotSynthesized  # that one scrolls
        self.pressed = e.position() if e.button() == Qt.MouseButton.LeftButton and not finger else None
        finger or self.button.setFocus(Qt.FocusReason.MouseFocusReason)  # so Ctrl+C copies the song that was clicked

    def mouseMoveEvent(self, e):
        if self.pressed and (e.position() - self.pressed).manhattanLength() >= QApplication.startDragDistance():
            self.pressed = None
            size = tall(COVER)
            look.drag_song(self, self.window_.songs, self.song, look.cover(self.song.cover, size, size, 4, self.devicePixelRatioF()))

    def mouseDoubleClickEvent(self, e):
        """Only if the first click was on this song too. On the Remove of the one above, that one goes, and this one comes up under the mouse."""
        if e.button() == Qt.MouseButton.LeftButton and self.window_.list.hit is self and self.button.meaning == "play":
            self.button.click()

    def contextMenuEvent(self, e):
        self.window_.menu(self.song, None if e.reason() == e.Reason.Keyboard else e.globalPos())


class Bar(look.Bar):
    """The scroll bar. Songs out of sight that are being made or didn't work have a mark on it: that's how they're found among 150."""

    def paintEvent(self, e):
        super().paintEvent(e)
        p, rows, high = brush(self), self.parent().rows, tall(ROW)
        top, page = self.bar.value(), self.bar.pageStep()
        for i, row in enumerate(rows):
            if row.song.state in ("working", "failed") and not top < (i + 0.5) * high < top + page:
                y, bad = 4 + (self.height() - 8) * (i + 0.5) * high / max(1, page + self.bar.maximum()), row.song.state == "failed"
                look.card(p, self, QRectF(self.width() - 12, y - 2 - 2 * bad, 8, 4 + 4 * bad), 4 * bad, C["bad" if bad else "progress"])  # a dot or a dash: not everybody can tell red from orange

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.parent().roll.stop()
            super().mousePressEvent(e)
            self.parent().touched()

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self.parent().touched()


class List(QScrollArea):
    """The card with the songs, under the cassette. When songs come or go, what's in sight glides from where it was to where it belongs."""

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.rows = window, []  # in the order of songs.songs
        self.moves, self.gone = {}, []  # from where to where rows are gliding, and those that go away with them
        self.follow = self.late = False  # keeps the song that's being made in sight. The window gets lower once the mouse has left the songs
        self.missed = False  # something didn't work, but the mouse was on the songs when everything was done, or a menu was open
        self.hit = None  # the row that was pressed last, if it wasn't one of its buttons
        self.changed = False  # the work is somewhere else now
        self.hands_off = self.came = 0.0  # when the person last moved through the list, and when songs came
        self.setFrameShape(QFrame.Shape.NoFrame), self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff), self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body, self.bar = QWidget(), Bar(self)
        self.setWidget(self.body), self.body.setAutoFillBackground(False), self.body.setAccessibleName("Songs"), self.body.resize(0, 0)
        QScroller.grabGesture(self.viewport(), QScroller.ScrollerGestureType.TouchGesture)  # a finger scrolls. Without this it would drag a song out
        QScroller.scroller(self.viewport()).stateChanged.connect(lambda _: self.touched())
        self.slide = look.Slide(self, self.step, 1.0, ms=240)
        self.roll = look.Slide(self, lambda y: self.verticalScrollBar().setValue(round(y)), ms=160)
        self.phase, self.light = 0.0, look.Loop(self, self.shine, ms=1400)
        self.soon = QTimer(self, singleShot=True, interval=0, timeout=self.keep_up)  # once, however many songs changed
        self.rest = QTimer(self, singleShot=True, interval=50, timeout=self.look_under)  # the songs have come to rest
        self.verticalScrollBar().valueChanged.connect(lambda _: self.rest.start())

    @property
    def moving(self):
        return self.slide.state() == look.Slide.State.Running

    @property
    def aim(self):
        """Where it's scrolled to, or will be in a moment."""
        return self.roll.aim if self.roll.state() == look.Slide.State.Running else self.verticalScrollBar().value()

    # ---------- songs come and go ----------
    def held(self):
        """The row that has the keyboard. Not one that was only clicked."""
        now = self.window_.focusWidget()
        return now.row if isinstance(now, SongButton) and now.keys and now.row in self.rows else None

    def places(self):
        """Where every row is that can be seen now, in the window. Also in the middle of a motion."""
        top = self.verticalScrollBar().value()
        return {row: self.y() + row.y() - top for row in self.rows + self.gone if top - row.height() < row.y() < top + self.height()}

    def add(self, new, at):
        self.came = time.monotonic()
        seen, y, more, late = self.places(), self.aim, len(new) * tall(ROW), new[0].song.playlist  # late: a playlist has been read, and that's no answer to what the person does right now
        held = self.held()
        self.take_rows()
        for row in new:
            row.lower(), row.show()
        if at or not any(row.song.busy for row in new):  # an Undo: what comes back comes into sight, and if the keyboard was on a song, it's on that one now
            if held:
                new[0].button.setFocus(BY_KEY)
            if at and self.rows[at - 1] in seen:  # and comes out from under the one above
                seen.update(dict.fromkeys(new, seen[self.rows[at - 1]]))
            return self.arrange(seen, len(new), lambda view: self.sight(at, view))
        if late and (held or y and (self.in_use() or self.hands_off > late.asked)):  # they went somewhere else in the list since they pasted it: it stays there
            return self.arrange(seen, len(new), lambda _: y + more)
        long = more > self.window_.view(len(self.rows))
        self.follow = self.follow or long
        self.arrange(seen, len(new), lambda view: (self.at_work(view) or 0) if long or late and self.follow else 0)

    def remove(self, gone):
        seen = self.places()
        self.take_rows()
        self.gone += [row for row in gone if row in seen]
        for row in gone:
            row.lower() if row in seen else (row.hide(), row.deleteLater())
        self.late = bool(self.rows) and self.rect().contains(self.mapFromGlobal(QCursor.pos()))
        self.arrange(seen, -len(gone))

    def take_rows(self):
        self.rows = [self.window_.rows[song] for song in self.window_.songs.songs if song in self.window_.rows]

    def arrange(self, seen, more=0, aim=None):
        """The rows are others now, `more` of them than before. `seen` says where they were, and `aim(height)` where to scroll to."""
        window, high, bar, count = self.window_, tall(ROW), self.verticalScrollBar(), len(self.rows)
        window.grow()  # at once, and not bit by bit: that flickers on some computers
        view, top = window.view(count), self.y()
        value = max(0, min(aim(view) if aim else self.aim, self.length(view) - view))
        most = -(-max(view, self.height()) // high) * high  # nothing glides further than one view of whole songs: a long playlist doesn't rush by
        self.roll.stop(), QScroller.scroller(self.viewport()).stop()
        self.body.resize(self.width(), max(self.length(view), self.body.height(), value + self.height()))
        bar.setValue(value)
        if self.length(view) <= view:  # then the card ends right under the last song, also while it goes in
            self.bar.hide()

        lead = max(0, min((y - top for y in seen.values()), default=0))  # the cassette just folded: what was right under it lies lower now, and there have to be songs above it
        near = [(i, row) for i, row in enumerate(self.rows) if row in seen or -high < i * high - value < most + lead]
        off = [seen[row] - top + value - i * high if row in seen else None for i, row in near]  # how far each one is from its place
        for j in reversed(range(len(near) - 1)):  # a row nobody saw yet comes along with the one under it, or else with the one above
            off[j] = off[j + 1] if off[j] is None else off[j]
        for j in range(len(near)):
            off[j] = (off[j - 1] if j else -more * high) if off[j] is None else off[j]
        self.moves = {}
        for (i, row), far in zip(near, off):
            far = max(-most, min(most, far))
            start = seen[row] - top + value if row in seen else i * high + far
            self.moves[row] = start, start - far
        stay = list(self.moves.values())
        for row in self.gone:  # under the song above it, wherever that one goes, or else under the cassette, as fast as the one below it
            start = seen[row] - top + value if row in seen else row.y()
            above, below = [end for begin, end in stay if begin < start], [begin - end for begin, end in stay if begin > start]
            self.moves[row] = start, max(above) if above else start - (below or [min(most, max(1, -more) * high)])[0]
        for i, row in enumerate(self.rows):
            row.setGeometry(0, round(self.moves[row][0]) if row in self.moves else i * high, self.width(), high)
        self.slide.jump(0.0)
        self.slide.to(1.0) if window.isVisible() else self.step(1.0)

    def step(self, t):
        for row, (start, end) in self.moves.items():
            row.move(0, round(start + (end - start) * t))
        self.viewport().update()
        if t == 1:
            self.settle()

    def settle(self):
        """Everything is where it belongs."""
        for row in self.gone:
            row.hide(), row.deleteLater()
        self.moves, self.gone = {}, []
        for i, row in enumerate(self.rows):
            row.move(0, i * tall(ROW))
        if self.body.children() != self.rows:  # a screen reader reads them in this order
            for row in self.rows:
                row.raise_()
        self.window_.shrink()
        self.fit()
        self.rest.start(), self.soon.start()

    def length(self, view):
        """How long the card is, seen through a window this high. If it scrolls, it ends so that a whole song is on top there too."""
        high = len(self.rows) * tall(ROW) + END * bool(self.rows)
        return high + (view - high) % tall(ROW) if high > view else high

    def fit(self):
        self.body.resize(self.width(), self.length(self.height()))
        self.bar.setGeometry(self.width() - 12, 0, 12, self.height())
        self.bar.setVisible(self.body.height() > self.height() > tall(ROW)), self.bar.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.oldSize().width() != self.width():
            for row in self.rows:
                row.resize(self.width(), tall(ROW))
        if self.moving:
            self.body.resize(self.width(), self.body.height())
        else:
            self.fit()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        if self.late:
            self.late = False
            self.arrange(self.places())
        if self.missed:
            self.show_failed()

    def paintEvent(self, e):
        p, rows = brush(self.viewport()), self.rows[-1:] + self.gone
        p.fillRect(e.rect(), C["shell"])
        if rows:
            bottom = max(row.y() + row.height() for row in rows) - self.verticalScrollBar().value() + (END if self.bar.isHidden() else self.height())
            look.card(p, self.viewport(), QRectF(0, -20, self.width(), 20 + bottom), 8, C["paper"])
        elif self.height() > tall(64) and not self.window_.songs.lists:
            look.one_line(p, QRectF(self.window_.margin, 16, self.width() - 2 * self.window_.margin, tall(24)), "Your songs show up here", look.font(15), C["faded"])

    # ---------- songs change ----------
    def state_changed(self):
        self.bar.update()
        self.soon.start()

    def shine(self, phase):
        self.phase = phase
        for row in self.rows:
            if row.song.state == "working" and row.song.step != "downloading":
                row.update(row.rule())

    def first(self, state, among=None):
        """Where the first song is that's in this state."""
        return next((i * tall(ROW) for i, row in enumerate(self.rows) if row.song.state == state and (among is None or row.song in among)), None)

    def at_work(self, view):
        """Where to scroll to see what's being made: with one more above it, if there's room for that too."""
        at = [i for i, row in enumerate(self.rows) if row.song.state == "working"]
        return max(0, at[0] - (view // tall(ROW) > at[-1] - at[0] + 1)) * tall(ROW) if at else None

    def in_use(self):
        """The mouse or the keyboard is on a song, or its menu is open."""
        return self.underMouse() or bool(self.held() or QApplication.activePopupWidget())

    def keep_up(self):
        """A long list goes along with the work, until the person scrolls or points at it."""
        if self.changed and not self.moving:  # or else once the songs have come to rest
            self.changed = False
            y = self.at_work(self.height()) if self.follow and not self.in_use() else None
            y is None or self.scroll_to(y, 300)

    def show_failed(self):
        """Everything is done, and some didn't work: the first of them comes into sight. Not one from before, and nothing moves under somebody's hands."""
        y, top, self.missed = self.first("failed", set(self.window_.songs.batch)), self.verticalScrollBar().value(), self.underMouse() or bool(QApplication.activePopupWidget())
        if y is not None and not top <= y <= top + self.height() - tall(ROW) and time.monotonic() - self.hands_off > 3 and not self.in_use():
            self.scroll_to(max(0, y - tall(ROW)), 300)

    def touched(self):
        """The person moves through the list: from now on it stays where they left it, unless they left it where the work is."""
        y, top = self.first("working"), self.aim
        self.hands_off, self.missed = time.monotonic(), False
        self.follow = y is not None and top <= y < top + self.height() and len(self.rows) * tall(ROW) > self.height()

    def look_under(self):
        """The songs moved and the mouse didn't: Qt only sees what's under it when it moves, so the light would stay on the song from before."""
        at, top = QCursor.pos(), self.window()
        if self.underMouse() and not QApplication.mouseButtons() and not QApplication.activePopupWidget():
            QApplication.sendEvent(top.windowHandle(), QMouseEvent(QEvent.Type.MouseMove, QPointF(top.mapFromGlobal(at)), QPointF(at), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def scroll_to(self, y, ms=160):
        bar = self.verticalScrollBar()
        y = max(0, min(bar.maximum(), y))
        bar.setValue(max(y - self.height(), min(y + self.height(), bar.value())))  # from far away only the last bit glides: nothing rushes by
        self.roll.jump(bar.value())
        self.roll.to(y, ms)

    def reveal(self, row):
        """Brings it into sight. Whole songs stay whole."""
        y = self.sight(self.rows.index(row), self.height())
        if y != self.aim:  # not where it is now: it may just be on its way to somewhere else
            self.scroll_to(y, 120)
        self.touched()

    def sight(self, i, view):
        """Where to scroll to so that song number i can be seen: nowhere, if it can be already."""
        y, top, high = i * tall(ROW), self.aim, tall(ROW)
        return top if top <= y <= top + view - high else min(y, max(top, y + high - view // high * high))

    def focusNextPrevChild(self, on):
        """Qt's own would bring the song back into sight that the keyboard just left."""
        return self.window_.focusNextPrevChild(on)

    def wheelEvent(self, e):
        """One click of a mouse wheel glides one song on, or as many as the computer is set to. A touchpad stays direct: it sends any number, and hardly ever whole clicks."""
        turned, high, lines = e.angleDelta().y(), tall(ROW), QApplication.wheelScrollLines()
        if not turned or turned % 120 or e.source() != Qt.MouseEventSource.MouseEventNotSynthesized:  # not pixelDelta: on a Mac and with X11 a wheel has that too
            self.roll.stop()
            super().wheelEvent(e)
        else:
            songs = max(1, round(lines / 3) if lines >= 0 else self.height() // high - 1)  # three lines are one song, and -1 is a page
            self.scroll_to(round(self.aim / high - turned / 120 * songs) * high)
        e.accept()  # or else the window would get it too
        QTimer.singleShot(200, self.touched)


class Menu(QMenu):
    def closeEvent(self, e):
        """Qt gives a press beside an open menu to what's behind it. On the dots it came from, that would open it again at once."""
        again = QApplication.widgetAt(QCursor.pos()) is self.dots
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay, again or not QApplication.mouseButtons())  # here and not earlier: Qt takes it away with every press
        super().closeEvent(e)


# ---------- the window ----------
class Question(QWidget):
    """Asked before closing, on the label itself. The songs go on below it."""

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.sure, self.before, self.paper = window, False, None, QRect()
        self.stay, self.stop = look.Button(self, "Keep going", self.answer_stay, "blue"), look.Button(self, "Stop and close", self.answer_stop, "line")
        self.hide()

    def ask(self):
        self.before = self.before or self.window_.focusWidget()
        self.place(), self.tell(), self.show(), self.raise_()
        self.stay.setFocus(BY_KEY)
        if not system.WINDOWS:  # there a screen reader says the name of what a button is in
            system.speak(self.window_, self.accessibleName(), True)

    def tell(self):
        self.setAccessibleName(f"Stop and close Tapelift? {self.text()}")
        self.update()

    def text(self):
        songs = self.window_.songs
        n, lists = songs.totals().busy, sum(p.reading for p in songs.lists)
        return f"{engine.what(n, lists)} {'is' if n + lists == 1 else 'are'}n't saved yet. Next time you can finish {'it' if n + lists == 1 else 'them'}."

    def answer_stay(self):
        if self.isVisible():
            before, self.before = self.before, None
            try:
                (before if before and before.isVisible() else self.window_.box).setFocus(Qt.FocusReason.PopupFocusReason)  # with its ring, if it had one
            except RuntimeError:  # that song is gone by now
                self.window_.box.setFocus(BY_ITSELF)
            self.hide()

    def answer_stop(self):
        self.sure = True
        self.window_.close()

    def place(self):
        window, high = self.window_, tall(44) + 8
        self.setGeometry(window.rect())
        whole = window.face - 2 * (window.label.y() - window.top)  # in a low window it lies over the folder too, or else half of those words would look out under it
        self.paper = QRect(window.label.x(), window.label.y(), window.label.width(), window.label.height() if window.label.height() >= tall(144) else whole)
        x, y = self.paper.x() + window.pad - 4, self.paper.y() + 12 + tall(40) + tall(24) + 8
        for button in self.stay, self.stop:
            button.setGeometry(x, y, button.sizeHint().width(), high)
            x += button.width() + 4

    def paintEvent(self, _):
        p, window, r = brush(self), self.window_, QRectF(self.paper)
        p.setOpacity(0.72), p.fillRect(self.rect(), C["case"]), p.setOpacity(1)
        look.card(p, self, r, 8, C["paper"], C["edge"] if C["paper"] == C["case"] else None, 2)  # the contrast themes have one color for both
        inside, words = r.adjusted(window.pad, 12, -window.pad, 0), "Stop and close Tapelift?"
        p.setFont(look.font(look.fitting(words, 28, inside.width()), wide=True)), p.setPen(C["ink"])
        p.drawText(QRectF(inside.x(), inside.y(), inside.width(), tall(40)), Qt.AlignmentFlag.AlignVCenter, words)
        stack(p, QRectF(inside.x(), inside.y() + tall(40), inside.width(), tall(24)), [(line, 14, 500, C["faded"], tall(18)) for line in sentence_lines(self.text(), 14, 500, int(inside.width()))])
        free = r.bottom() - self.stay.geometry().bottom() + 3  # from the button's edge: the ring around it is mostly not there
        for i, color in enumerate(look.STRIPES if free > 48 else ()):
            look.card(p, self, QRectF(r.x(), round(r.bottom() - free / 2) - 12 + 8 * i, r.width(), 8 * (3 - i)), 0, color)

    def keyPressEvent(self, e):
        """No key gets to what's behind the question."""
        if e.key() == Qt.Key.Key_Escape:
            self.answer_stay()
        elif e.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.focusNextPrevChild(True)

    def focusNextPrevChild(self, _):
        (self.stop if self.window_.focusWidget() is self.stay else self.stay).setFocus(BY_KEY)
        return True


class Window(look.DropIn, QWidget):
    def __init__(self, songs):
        super().__init__()
        self.songs, self.rows, self.note = songs, {}, engine.Note()
        self.over = self.wrong = self.stopping = False  # over: a link is held over it. wrong: the last link was no good, and it's still on the line or spoken about. stopping: everything was cancelled
        self.last = self.taskbar = self.bar = None  # the song that had the keyboard last. The taskbar comes when the window is shown, and only a Mac has a menu bar
        self.left = self.top = self.pad = self.margin = 0  # place() works these out
        self.taps = [QPointF()]  # where the last two presses were
        self.pasted = "", 0.0  # what, and when
        self.offered = None  # the last offer: when its name is here, it comes once more
        self.label, self.column, self.face, self.ours = QRect(), tall(WIDE), cassette(), cassette()  # ours: the last height that the window chose itself
        self.box, self.go = Line(self), look.Button(self, does=self.press, kind="blue")
        self.says, self.action, self.no = Says(self), look.Button(self, does=self.act), look.Button(self, does=songs.turn_down)
        self.tape, self.folder = Tape(self), Folder(self)
        self.open, self.change_folder = look.Button(self, "Open folder", songs.open_folder, on="case "), look.Button(self, "Change folder", self.ask_folder, on="case ")
        self.all = look.Button(self, does=self.all_of_them, on="case ")
        self.list = List(self)
        self.question = Question(self)
        self.soon = QTimer(self, singleShot=True, interval=200, timeout=self.catch_up)
        for button in self.action, self.no, self.all:
            button.hide()

        self.box.returnPressed.connect(self.press), self.box.textChanged.connect(self.show_next), self.box.textEdited.connect(self.typed)
        songs.added.connect(self.add), songs.removed.connect(self.remove), songs.changed.connect(self.news), songs.pointed.connect(self.point_at)
        songs.counted.connect(self.refresh), songs.grouped.connect(self.refresh), songs.said.connect(self.write)
        songs.offered.connect(self.offer), songs.finished.connect(self.finished)
        songs.spoken.connect(lambda text, now: system.speak(self, text, now))
        if system.MAC:
            self.bar = menu_bar(self)  # its Paste has the same keys
        else:
            paste = QAction("Paste", self, triggered=lambda: self.paste(system.clipboard().text()), autoRepeat=False)
            paste.setShortcuts(QKeySequence.StandardKey.Paste), self.addAction(paste)
        self.setMinimumSize(tall(NARROW), cassette(True) + tall(ROW) + END), self.resize(tall(WIDE), cassette())
        self.show_next(), self.refresh()
        self.box.setFocus()

    # ---------- opening and closing ----------
    def open_up(self):
        """Shows the window where it was last time, and tells the computer about it."""
        room, kept = self.screen().availableGeometry(), self.songs.kept()
        most = QRect(0, 0, room.width() - 16, room.height() - 48).size()  # a small laptop has less room
        self.setMinimumSize(self.minimumSize().boundedTo(most))
        if isinstance(kept.get("window"), str) and self.restoreGeometry(QByteArray.fromBase64(kept["window"].encode("ascii", "ignore"))):
            if not kept.get("sized"):  # it was as high as its songs, and those aren't here any more
                self.ours = self.normalGeometry().height()
                if not self.isMaximized():
                    self.ours = min(cassette(), most.height())
                    self.resize(self.width(), self.ours)
        else:
            self.ours = min(cassette(), most.height())
            self.resize(min(self.width(), most.width()), self.ours)
            full = self.height_for(99, room.y()) + 32  # where it would be in the middle with a long list, so there's room to grow
            self.move(room.center().x() - self.width() // 2, room.y() + max(0, (room.height() - full) // 2))
        self.show()
        self.windowHandle().installEventFilter(self)
        self.color_bar()
        self.taskbar = system.Taskbar(self)
        if system.WINDOWS:
            system.own_pin(self, "Tapelift", "tapelift", look.ASSETS / "icon.ico", look.ASSETS.parent / "app.pyw")
        self.refresh()

    def eventFilter(self, top, e):
        """Two quick taps on two songs are two presses. Qt takes them for a double click: with a finger it doesn't look how far apart they are."""
        if e.type() == QEvent.Type.MouseButtonPress:
            self.taps = self.taps[-1:] + [e.globalPosition()]
        elif e.type() == QEvent.Type.MouseButtonDblClick and (self.taps[-1] - self.taps[0]).manhattanLength() > 24:
            QApplication.sendEvent(top, QMouseEvent(QEvent.Type.MouseButtonPress, e.position(), e.scenePosition(), e.globalPosition(), e.button(), e.buttons(), e.modifiers(), e.source(), e.pointingDevice()))
            return True
        return False

    def closeEvent(self, e):
        if self.songs.busy and not self.question.sure:
            e.ignore()
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
            self.raise_(), self.activateWindow(), QApplication.alert(self)  # closed from the taskbar or the Dock, and maybe behind others: nobody would see the question
            self.question.ask()
        else:
            self.songs.keep(window=bytes(self.saveGeometry().toBase64()).decode(), sized=abs(self.normalGeometry().height() - self.ours) > 1)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.PaletteChange and self.taskbar:  # day and night
            self.color_bar()
        elif e.type() == QEvent.Type.WindowStateChange:
            self.soon.start()
        super().changeEvent(e)

    def color_bar(self):
        """The title bar has the color of what's right under it."""
        look.title_bar(self, *(C[name] for name in (("shell", "ink") if self.left else ("case", "case text"))))

    # ---------- how high it is ----------
    def is_ours(self):
        """It still has the height it chose itself."""
        return not self.isMaximized() and not self.isFullScreen() and abs(self.height() - self.ours) <= 1

    def height_for(self, count, y=None):
        """How high it wants to be with so many songs: not over most of the screen, and not past its lower edge. It never moves by itself."""
        screen, frame, high, least = self.screen().availableGeometry(), self.frameGeometry(), tall(ROW), cassette() + 2 * self.top
        most = max(3, min(7, int((screen.height() * 0.8 - least) / high)))  # songs
        y = frame.y() if y is None else y
        if system.blind():  # so it was opened in the middle, with a title bar above it and a panel below
            y = screen.y() + (screen.height() - cassette() + 80) // 2
        room = screen.bottom() + 1 - y - (frame.height() - self.height())
        want, fit = least + min(count, most) * high + END * bool(count), (room - least - END) // high
        if want > room:  # whole songs, or with less than three of them, the cassette folds
            want = least + fit * high + END if fit >= 3 else room
        return max(want, min(least, screen.height() - 48))

    def fold(self, height, count):
        """How much of the height the cassette gets: in a low window it folds, so there's room for up to three songs."""
        return max(cassette(True), min(cassette(), height - 2 * self.top - min(count, 3) * tall(ROW) - END * bool(count)))

    def view(self, count):
        """How much of the songs can be seen, once everything is where it belongs."""
        high = self.height_for(count) if self.is_ours() and not self.list.late else self.height()
        return high - self.top - self.fold(high, count)

    def grow(self):
        if self.is_ours() and (high := self.height_for(len(self.list.rows))) > self.height():
            self.ours = high
            self.resize(self.width(), high)
        self.place()

    def shrink(self):
        if self.is_ours() and not self.list.late and (high := self.height_for(len(self.list.rows))) != self.height():
            self.ours = high
            self.resize(self.width(), high)
        self.place()

    def catch_up(self):
        """Back at its own height, from full screen for example: maybe songs came in the meantime."""
        if system.pulling():  # with the next move of the mouse, Windows would put the old height back
            self.soon.start()
        elif self.is_ours() and not self.list.moving and self.height_for(len(self.list.rows)) != self.height():
            self.list.arrange(self.list.places())

    # ---------- where everything is ----------
    def resizeEvent(self, _):
        self.place()
        self.soon.start()

    def moveEvent(self, _):
        """There can be more room below it now, or less."""
        self.soon.start()

    def place(self):
        """The window can be so low that the cassette folds: then the tape gets flat and the gaps small."""
        w, before = self.width(), self.left
        self.left = max(0, (w - tall(MOST)) // 8 * 4)  # in steps of 4: never a hairline beside it, and its edges lie on whole pixels
        self.column = w - 2 * self.left - w % 4 * bool(self.left)
        self.top = min(24, self.left)
        self.face = self.fold(self.height(), len(self.list.rows))
        unfolded = (self.face - cassette(True)) / (cassette() - cassette(True))

        def gap(small, big):
            return round(small + (big - small) * unfolded)

        edge, self.pad, line, foot = gap(8, 16), gap(8, 16), gap(tall(44), tall(52)), tall(32) + gap(4, 24)
        self.margin = edge + self.pad  # from the cassette's edge to its words
        self.label = QRect(self.left + edge, self.top + edge, self.column - 2 * edge, self.face - edge - foot)
        left, right, y = self.left + self.margin, self.left + self.column - self.margin, self.label.y() + gap(8, 16)
        blue = max(wide_of(words, 16, 700) for words in ("Get MP3s", "Finish them")) + 32
        self.go.setGeometry(right - blue - 4, y - 4, blue + 8, line + 8)
        self.box.setGeometry(left - Line.FRONT, y, right - blue - 12 - left + Line.FRONT, line)
        y += line + gap(2, 8)
        self.says.setGeometry(left, y, right - left, tall(40))
        self.place_says()
        high = gap(tall(40), tall(80))  # from the bottom up: what the rounding leaves over goes to the gap above it
        self.tape.setGeometry(self.label.x(), self.label.bottom() + 1 - gap(8, 16) - high, self.label.width(), high)

        y = self.label.bottom() + 1 + gap(2, 12)
        for button in self.open, self.change_folder, self.all:
            button.resize(button.sizeHint())
        room = right + 8 - left - self.open.width() - self.change_folder.width() - wide_of("Cancel all", 13, 600) - 16 - 24  # what's kept free stays free
        self.folder.setGeometry(left, y, min(room, wide_of(self.folder.text, 13) + 1), tall(32))
        self.open.move(self.folder.geometry().right() + 9, y), self.change_folder.move(self.open.geometry().right() + 9, y)
        self.all.move(right + 8 - self.all.width(), y)

        self.list.setGeometry(self.left, self.top + self.face, self.column, max(0, self.height() - self.top - self.face))
        if self.question.isVisible():
            self.question.place()
        if bool(before) != bool(self.left) and self.taskbar:
            self.color_bar()
        self.update()

    def place_says(self):
        """What's said gets the room that its buttons leave."""
        r, x = self.says.geometry(), self.left + self.column - self.margin + 8
        for button in self.action, self.no:  # from right to left: what was there already stays where it is when a link is offered
            if not button.isHidden():
                size = button.sizeHint()
                button.setGeometry(x - size.width(), r.y() + (r.height() - size.height()) // 2, size.width(), size.height())
                x = button.x() - 4
        self.says.resize(min(x - 4, self.left + self.column - self.margin) - r.x(), r.height())

    def paintEvent(self, _):
        p, case, songs = brush(self), C["blue" if self.over else "case"], self.list.rows or self.list.gone
        r = QRectF(self.left, self.top, self.column, self.face)
        p.fillRect(self.rect(), C["shell"])
        if songs:  # the cassette lies on the card
            p.fillRect(r.adjusted(0, r.height() - 12, 0, 0), C["paper"])
        if not self.left:  # its upper corners are the window's, and the lower ones too if there's nothing below
            r.adjust(0, -20, 1, 0 if self.list.height() else 20)  # and 1 more on the right: at 125 % the window can end within a pixel
        look.card(p, self, r, 8, case)
        look.card(p, self, self.label, 8, C["paper"])

    # ---------- links ----------
    def paste(self, text):
        """Pasted, typed or dropped. A link that doesn't work stays on the line, selected, until a better one comes. So do those of a list that don't."""
        self.question.answer_stay()
        if self.list.isAncestorOf(self.focusWidget()):  # what's new comes into sight, and the song that has the keyboard may go out of it
            self.box.setFocus(BY_ITSELF)
        good, self.pasted = self.songs.paste(text), (text, time.monotonic())
        self.wrong = not good or bool(self.songs.lost)
        self.box.setText(" ".join(self.songs.lost) if good else text.strip() and text)
        if self.wrong:
            self.box.selectAll(), self.box.setFocus()

    dropped = paste

    def press(self):
        """The blue button, and Enter on the line."""
        if self.box.text():
            self.paste(self.box.text())
        elif self.songs.offer and self.songs.offer.kind == "left":
            self.songs.take()
        elif self.songs.offer:
            self.paste(self.songs.offer.text)
        elif (text := system.clipboard().text()) != self.pasted[0] or time.monotonic() - self.pasted[1] > 3:  # or else it's on its way already: Enter after Ctrl+V, or a double click
            self.wrong, self.pasted = not self.songs.paste_clipboard(), (text, time.monotonic())

    def typed(self):
        """Another link is coming: what was wrong with the last one doesn't matter any more."""
        if self.wrong:
            self.wrong = False
            self.songs.forget_answer()

    def offer(self, offer):
        """The person copied a link, or the offer is over."""
        if offer and self.wrong and offer is not self.offered:  # back with a better one: the wrong link can go
            self.wrong = False
            self.box.setText("")
        self.offered = offer
        if offer and offer is not self.box.offer and not self.question.isVisible():
            self.box.setFocus(BY_ITSELF)  # so Enter takes it
        self.show_next()

    def show_next(self, *_):
        """What's on the line, and what the blue button does with it."""
        offer = self.songs.offer if not self.box.text() else None
        self.box.tell(offer)
        self.go.mean(None, "Get MP3" if self.box.text() else offer.yes if offer else "Paste")
        self.turn(self.no, offer, offer.no if offer else "")
        self.write()

    def look_at_clipboard(self):
        """The window comes to the front. Maybe the person just copied something."""
        if system.may_look():
            songs, box, copied = self.songs, self.box, system.clipboard().text()
            new = copied != songs.copied
            if new and not box.text():  # "Nothing copied yet" isn't true any more
                self.typed()
            songs.look_at_clipboard(copied)
            if (new or self.wrong) and songs.offer and songs.offer.kind != "left" and box.text() and not engine.downloader.links(box.text()):  # words that are no link hide the one that was copied. What's still being typed stays
                box.setText(""), self.typed()

    def hover(self, on):
        """A link is held over the window: the cassette turns blue."""
        self.over = on
        for x in self, self.box, self.folder, self.open, self.change_folder, self.all:
            x.update()

    def event(self, e):
        if e.type() == QEvent.Type.WindowActivate:
            if self.songs.unseen:  # a screen reader says nothing about a window behind others. And first it says which window this is
                QTimer.singleShot(500, self, self.songs.tell_end)
            self.look_at_clipboard(), self.songs.seen()
            system.Taskbar.number(0)
        return super().event(e)

    def undo(self):
        """Ctrl+Z, when there's nothing on the line to take back."""
        if self.note.action == "Undo":
            self.act()

    def copy(self):
        """Copy in a Mac's menu bar: the song that has the keyboard, or what's selected on the line."""
        song = getattr(self.focusWidget(), "song", None)
        self.songs.act("copy", song) if song and song.state == "saved" else self.box.copy()

    # ---------- what the list tells ----------
    def add(self, songs, at=0):
        new = []
        for song in songs:
            if song not in self.rows:
                self.rows[song] = Row(self, song)
                new.append(self.rows[song])
        self.list.add(new, at)

    def remove(self, songs):
        order, gone = [row.song for row in self.list.rows], set(songs)
        held = getattr(self.focusWidget(), "song", None)
        if getattr(self.question.before, "song", None) in gone:
            self.question.before = None
        if held in gone:  # the keyboard goes to the next one that stays. Before the button goes: Qt would hand it to some other song's
            i = order.index(held)
            stay = [song for song in order[i:] + order[i::-1] if song not in gone]
            self.rows[stay[0]].button.setFocus(BY_KEY if self.focusWidget().keys else Qt.FocusReason.MouseFocusReason) if stay else self.box.setFocus(BY_ITSELF)
        self.list.remove([self.rows.pop(song) for song in songs if song in self.rows])

    def news(self, song):
        if song in self.rows:
            self.rows[song].news()

    def finished(self, now):
        """Everything is done. Who is looking somewhere else sees it in the taskbar or the Dock: no pop-ups."""
        self.songs.seen() if self.isActiveWindow() else system.Taskbar.number(now.saved)
        self.list.show_failed()

    def point_at(self, song):
        """This is the one that was there already: it comes into sight and lights up."""
        if song in self.rows:
            self.list.reveal(self.rows[song])
            self.rows[song].shine()

    def refresh(self, *_):
        """How many are done, or the folder, or a playlist is different."""
        songs = self.songs
        now, busy, reading = songs.totals(songs.batch), songs.busy, any(p.reading for p in songs.lists)
        self.stopping = self.stopping and not now.busy
        size = len(songs.batch) if self.stopping else now.size
        part = now.fraction if now.busy else now.saved / size if size and not reading else 0.0  # in the end, what's on the tape is what's saved
        self.tape.tell(part, f"{now.done:,} of {now.size:,}" if now.busy and now.size > 1 else "", busy and not songs.hold)
        self.list.light.run(any(song.state == "working" and song.step != "downloading" for song in songs.batch))
        words = "Cancel all" if reading or busy and len(songs.songs) > 1 else "Clear list" if songs.songs and not busy else ""  # one song has its own Cancel
        later = any(song.busy and song.folder != songs.folder for song in songs.songs)
        if words != self.all.text() or str(songs.folder) != self.folder.toolTip() or later != self.folder.later:
            self.folder.tell(songs.folder_name, str(songs.folder), later)
            self.turn(self.all, words, words)
            self.all.setToolTip("Empties the list. Your MP3s stay in the folder." if words == "Clear list" else "")
            self.place()
        self.setWindowTitle(songs.title())
        if not self.rows:  # its words go while a playlist is being read
            self.list.viewport().update()
        if self.taskbar:
            self.taskbar.show(now.fraction, bool(songs.hold))
        if self.bar:
            self.bar.can["Cancel all"].setEnabled(busy), self.bar.can["Clear list"].setEnabled(bool(songs.songs) and not busy)
        if self.question.isVisible():
            self.question.tell() if busy else self.question.answer_stay()
        self.write()

    def turn(self, button, meaning, words):
        """Other words on a button, or none: then it goes, and the keyboard goes to the line first."""
        if not words and self.focusWidget() is button:  # also when the window isn't in front
            self.box.setFocus(BY_ITSELF)
        button.mean(meaning, words)
        button.setVisible(bool(words))

    def write(self, *_):
        """The line under the link: the answer to what was just done, or else how the songs are doing. How many are done is on the tape already."""
        songs, offer = self.songs, self.box.offer
        now, note = songs.totals(songs.batch), songs.answer or songs.line()
        own = note.bad or note.action and note.do != songs.open_folder  # bad news, or a button of its own: that stays, and stays where it is
        if offer and (note.about == "new" or note.about in ("reading", "count", "end", "moved") and offer.vid and not own):  # that can wait
            note = engine.Note(about="offer")
        text, sign, strong, more, tint = note.text, "bad" * note.bad, False, "", "faded"
        failed = f"{now.failed:,} didn't work." if now.failed and now.busy else ""
        if note.about == "count":
            text, more, tint = self.mixtape("working" if now.working else "waiting"), failed, "bad"
            strong = bool(text)
            if failed and not text:
                text, sign, more = failed, "bad", ""
        elif note.about == "hold":
            more, tint = failed, "bad"
        elif note.about == "end" and text:
            sign, strong, more = "bad" if note.bad else "good", True, self.mixtape("saved", "failed")
        if not text and offer:  # the picture and the name of a copied link are on the line. Of last time's songs there's only how many they are
            text = offer.says if offer.vid else offer.name
        elif not text:
            text = "A song or a whole playlist" if songs.songs or songs.lists else f"On YouTube, press Share, then Copy. Then {'press Paste' if songs.used or not system.may_look() else 'come back'} here."  # a link they said no to isn't offered again
        self.note = note
        words = note.action if note.do != songs.open_folder else ""  # that button is there already
        self.turn(self.action, (note.text, words) if words else None, words)
        self.action.setAccessibleDescription(text if words else "")
        self.says.tell(text, sign, strong, more, tint)
        self.place_says()

    def mixtape(self, *states):
        """The name of the playlist these songs are from, if they're all from the same one. While they come in, a single one in between doesn't matter."""
        lists = {song.playlist for song in self.songs.batch if song.state in states}
        "saved" in states or lists.discard(None)
        return engine.cut(lists.pop().name, 60) if len(lists) == 1 and None not in lists else ""

    def act(self):
        """The button beside what's said."""
        note = self.note
        note.do()
        if self.songs.answer is note:  # it has done its job. After the Undo of "Cancel all" the engine leaves it standing
            self.songs.say("")

    def wheelEvent(self, e):
        """Beside the songs, on the cassette and on the scroll bar too. Not behind the question."""
        self.question.isVisible() or self.list.wheelEvent(e)

    # ---------- the keyboard ----------
    def way_in(self):
        """Where the keyboard comes into the songs: the one that had it last if that's in sight, or else the first one that is."""
        rows, top, high = self.list.rows, self.list.aim, tall(ROW)
        if rows:
            at = min(-(-top // high), len(rows) - 1)
            seen, last = rows[at:max(at + 1, (top + self.list.height()) // high)], self.rows.get(self.last)
            return last if last in seen else seen[0]

    def focus(self, song):
        self.rows[song].button.setFocus(BY_KEY)
        self.list.reveal(self.rows[song])

    def key_on(self, button, e):
        """The keys that work on a song. Returns True if it was one of them."""
        rows, row, song, key = self.list.rows, button.row, button.song, e.key()
        if row not in rows:
            return False
        i, last, page = rows.index(row), len(rows) - 1, max(1, self.list.height() // tall(ROW) - 1)
        to = {Qt.Key.Key_Down: i + 1, Qt.Key.Key_Up: i - 1, Qt.Key.Key_PageDown: i + page, Qt.Key.Key_PageUp: max(0, i - page), Qt.Key.Key_Home: 0, Qt.Key.Key_End: last}.get(key)
        if to is not None:
            self.box.setFocus(BY_ITSELF) if to < 0 else self.focus(rows[min(to, last)].song)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            (row.button if key == Qt.Key.Key_Left else row.more).setFocus(BY_KEY)
        elif key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):  # a Mac calls the second one delete
            if not e.isAutoRepeat():  # one song each time
                button.keys = True  # it may only have been clicked until now, and then the next one wouldn't get the ring
                self.songs.act("cancel" if song.busy else "remove", song)
        elif e.matches(QKeySequence.StandardKey.Copy) and song.state == "saved":
            self.songs.act("copy", song)
        elif key == Qt.Key.Key_Menu or key == Qt.Key.Key_F10 and e.modifiers() == Qt.KeyboardModifier.ShiftModifier:
            self.menu(song)
        else:
            return False
        return True

    def keyPressEvent(self, e):
        offer = self.box.offer
        if e.key() == Qt.Key.Key_Down and self.list.rows:  # from the line into the songs
            self.focus(self.way_in().song)
        elif e.key() == Qt.Key.Key_Escape and self.wrong:
            self.wrong = False
            self.box.setText(""), self.songs.say("")
        elif e.key() == Qt.Key.Key_Escape and offer and offer.kind != "left":  # those would be gone for good
            self.songs.turn_down()
        elif e.matches(QKeySequence.StandardKey.Undo):
            self.undo()
        else:
            super().keyPressEvent(e)

    def focusNextPrevChild(self, on):
        """Tab goes from top to bottom, as it looks. All the songs are one stop, and the dots behind it."""
        now = self.focusWidget()
        row = self.rows.get(getattr(now, "song", None)) or self.way_in()
        stops = [x for x in (self.box, self.go, self.no, self.action, self.open, self.change_folder, self.all, *((row.button, row.more) if row else ())) if x.isVisible()]
        at = stops.index(now) if now in stops else -1
        stop = stops[(at + (1 if on else -1)) % len(stops)]
        if row and stop in (row.button, row.more):
            self.list.reveal(row)
        stop.setFocus(BY_KEY if on else Qt.FocusReason.BacktabFocusReason)
        return True

    def menu(self, song, at=None):
        """What can be done with a song: where the mouse is, or under this button. From the keyboard it opens under the song's own."""
        if song not in self.rows:  # it's just going away
            return
        QScroller.scroller(self.list.viewport()).stop()  # a finger that's still on the songs: where it goes from now on, only the menu hears
        menu, mouse = look.dress_menu(Menu(self)), isinstance(at, QPoint)
        menu.dots = self.rows[song].more
        menu.aboutToHide.connect(lambda: QTimer.singleShot(100, self.list, lambda: self.list.missed and not self.list.underMouse() and self.list.show_failed()))
        for key, words in self.songs.actions(song):
            menu.addAction(words, lambda key=key: self.songs.act(key, song))
        button = at if at and not mouse else self.rows[song].button
        menu.popup(at if mouse else button.mapToGlobal(QPoint(button.width() - 4 - menu.sizeHint().width(), button.height() + 2)))  # their right edges in line
        if not mouse and getattr(self.focusWidget(), "ring", False):
            menu.setActiveAction(menu.actions()[0])

    # ---------- the folder, and the whole list ----------
    def ask_folder(self):
        ask = QFileDialog(self, "Where should songs go?", str(self.songs.folder))
        ask.setFileMode(QFileDialog.FileMode.Directory), ask.setOption(QFileDialog.Option.ShowDirsOnly)
        ask.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        ask.fileSelected.connect(self.songs.choose)
        if system.MAC:  # it says Open there, and the question above isn't shown
            ask.setLabelText(QFileDialog.DialogLabel.Accept, "Save songs here")
        ask.open()

    def all_of_them(self):
        self.cancel_all() if self.all.meaning == "Cancel all" else self.songs.clear()

    def cancel_all(self):
        """The tape goes back to what's saved of everything that was wanted, and stays there until something new begins."""
        self.songs.cancel_all()
        self.stopping = True
        self.refresh()


def menu_bar(window):
    """On a Mac people look for things in the bar at the top of the screen. The same words as in the window, and nothing that isn't in there."""
    bar, key, songs, box = QMenuBar(), QKeySequence.StandardKey, window.songs, window.box
    bar.can = {}  # its items

    def menu(title, *items):
        m = bar.addMenu(title)
        for item in items:
            if not item:
                m.addSeparator()
                continue
            words, do, keys, *role = item
            action = QAction(words, bar, triggered=lambda _=False, do=do: do())
            if role:  # the others stay as they are: then Cut, Copy, Paste and Select all work in the Mac's own folder window too
                action.setMenuRole(role[0])
            if keys:
                action.setShortcut(QKeySequence(keys))
            m.addAction(action)
            bar.can[words] = action

    menu("File", ("Open folder", songs.open_folder, "Ctrl+O"), ("Change folder...", window.ask_folder, ""), None, ("Cancel all", lambda: window.question.answer_stay() if window.question.isVisible() else window.cancel_all(), "Ctrl+."), ("Clear list", songs.clear, ""), None, ("Close", window.close, key.Close),
         ("About Tapelift", lambda: songs.say(f"Tapelift {engine.VERSION}. Free, made by mattlovescode."), "", QAction.MenuRole.AboutRole))
    menu("Edit", ("Undo", lambda: box.undo() if box.isUndoAvailable() else window.undo(), key.Undo), ("Redo", box.redo, key.Redo), None,
         ("Cut", box.cut, key.Cut), ("Copy", window.copy, key.Copy), ("Paste", lambda: window.paste(system.clipboard().text()), key.Paste), ("Select all", box.selectAll, key.SelectAll))
    menu("Window", ("Minimize", window.showMinimized, "Ctrl+M"), ("Zoom", lambda: window.showNormal() if window.isMaximized() else window.showMaximized(), ""))
    menu("Help", ("Tapelift Help", lambda: system.browse("https://github.com/mattlovescode/tapelift#readme"), key.HelpContents))
    return bar
