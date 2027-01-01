"""Uses the window the way a person does, with a pretend YouTube, and takes pictures of it: python window.py <app folder> [part,part...]"""
import faulthandler
import os
import random
import sys
import tempfile
import time
import traceback
from pathlib import Path

faulthandler.dump_traceback_later(300, exit=True)  # an old Mac needs 100 for all of it
APP = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(APP), str(Path(__file__).resolve().parent)]

import fake
import look
import songs as engine
import system
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QAction, QInputMethodEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QMenu, QScroller, QWidget

qt = look.make_app()
import window
from window import Row, Window

K, CTRL, LEFT = Qt.Key, Qt.KeyboardModifier.ControlModifier, Qt.MouseButton.LeftButton
song, put, wait, board = fake.song, fake.put, fake.wait, fake.board
inside, wrong = [], []  # errors in signals and events: Qt only prints those
sys.excepthook = lambda *e: (inside.append(e), sys.__excepthook__(*e))


class Mouse:
    """Where the mouse is. Not the real one: somebody may be using it."""
    at = QPoint(-50, -50)
    pos = classmethod(lambda cls: cls.at)


window.QCursor = Mouse


class NoMouse(QObject):
    """And the real one may lie right where a window opens."""
    def eventFilter(self, _, e):
        return e.type() == QEvent.Type.Enter


no_mouse = NoMouse()


def link(i):
    return f"https://youtu.be/song{i:07d}"


def opened(live=False, settings=None, speed=6.0):
    board.clear(), fake.OPENED.clear()
    Mouse.at = QPoint(-50, -50)
    s = fake.make(live, speed)
    s.settings = settings
    w = Window(s)
    w.setWindowOpacity(0.99)  # on a desktop that nobody sees, a solid window would never be drawn
    w.open_up()
    w.windowHandle().installEventFilter(no_mouse)
    wait(150)
    return w, s


def until(what, seconds=15):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "waited too long"
        wait(20)


def has_keyboard(w):
    return w.focusWidget() or w


def press(w, key, mod=Qt.KeyboardModifier.NoModifier, times=1):
    for _ in range(times):
        QTest.keyClick(has_keyboard(w), key, mod)
        wait(5)


def in_sight(x):
    """The part of it that can be seen, in the window's numbers."""
    r = QRect(x.mapTo(x.window(), QPoint()), x.size())
    while not x.isWindow():
        x = x.parentWidget()
        r &= QRect(x.mapTo(x.window(), QPoint()), x.size())
    return r


def buttons(w):
    return [b for b in w.findChildren(QAbstractButton) if b.isVisible() and not in_sight(b).isEmpty()]


def name(b):
    return b.accessibleName() or getattr(b, "text", str)()


def button(w, start):
    """It may still be gliding in."""
    def there():
        return next((b for b in buttons(w) if name(b).startswith(start)), None)
    until(there)
    return there()


WAYLAND = qt.platformName() == "wayland"
if WAYLAND:  # it only opens a menu after a real click or key. Here it's made, but not shown
    QMenu.popup = lambda *_: None


def menu_of(w):
    """The menu that's open."""
    return next((m for m in w.findChildren(QMenu) if m.isVisible() or WAYLAND), None)


def few(s):
    """One of each kind."""
    return put(s, song(s, 0, "working", "downloading", .3), song(s, 1), song(s, 2, "saved"), song(s, 3, "saved"), song(s, 4, problem="refused"), song(s, 5, "saved"))


# ---------- what people do ----------
def links():
    """Pasted, typed, offered, and wrong."""
    w, s = opened()
    assert w.windowTitle() == "Tapelift" and has_keyboard(w) is w.box and w.says.text.endswith("Then come back here.")
    board.setText(link(2)), w.look_at_clipboard(), wait(600), w.no.click()
    assert w.says.text == "OK. If you want it after all, press Paste."
    s.forget_answer()
    assert w.says.text.endswith("Then press Paste here."), "coming back with that link does nothing"
    board.setText(link(3)), press(w, K.Key_V, CTRL)
    assert len(s.songs) == 1 and not w.box.text()
    w.paste("https://vimeo.com/1")
    assert "vimeo" in w.box.text() and w.box.selectedText() == w.box.text() and w.says.sign == "bad"
    press(w, K.Key_Escape)
    assert not w.box.text() and not w.says.sign, "Escape takes a wrong link away"
    w.paste("https://vimeo.com/1"), press(w, K.Key_X)
    assert w.box.text() == "x" and not w.says.sign, "and so does typing another one"
    w.paste("https://vimeo.com/1"), board.setText(link(4)), press(w, K.Key_V, CTRL)
    assert len(s.songs) == 2 and not w.box.text(), "the next one goes over it"
    press(w, K.Key_Tab, times=2), board.setText(link(5))
    if system.MAC or not w.isActiveWindow():  # a Mac's menu bar only hears real keys, and a window that isn't in front none at all
        next(a for a in w.actions() or w.bar.findChildren(QAction) if a.text() == "Paste").trigger()
    press(w, K.Key_V, CTRL)
    assert len(s.songs) == 3, "pasting works wherever the keyboard is"
    w.box.setFocus(), QTest.keyClicks(w.box, link(6))
    assert w.go.text() == "Get MP3"
    press(w, K.Key_Return)
    assert len(s.songs) == 4 and w.go.text() == "Paste"
    board.setText("my password"), w.go.click(), wait(30)
    assert "password" not in w.box.text() + w.says.text and w.says.sign == "bad"
    board.setText(link(7)), w.look_at_clipboard()
    assert w.box.offer and w.go.text() == "Get MP3" and not w.says.sign, "a copied link is offered, and the wrong one forgotten"
    press(w, K.Key_Return)
    assert len(s.songs) == 5 and not s.offer
    board.setText(link(8)), w.look_at_clipboard(), wait(600), w.no.click()
    assert not s.offer and len(s.songs) == 5
    w.look_at_clipboard()
    assert not s.offer, "who said no isn't asked again"
    w.paste(link(3))
    assert len(s.songs) == 5 and "already" in w.says.text
    for x in s.songs:
        fake.change(s, x, state="saved", path=s.folder / "x.mp3")
    s.forget_answer()
    assert w.says.text.startswith("All 5 songs") and w.says.sign == "good"
    board.setText(link(9)), w.look_at_clipboard()
    assert w.says.text == "The link you copied", "and not that it's saved already: " + w.says.text
    press(w, K.Key_Escape)
    assert not s.offer and w.says.text.startswith("All 5 songs")
    w.paste(f"{link(10)} https://youtu.be/abc {link(11)} https://vimeo.com/1")
    assert len(s.songs) == 7 and w.box.selectedText() == "https://youtu.be/abc https://vimeo.com/1" and w.says.text == "Added 2 songs. 2 links didn't work." and w.says.sign == "bad", "the ones that are no good stay on the line"
    press(w, K.Key_Escape)
    assert not w.box.text() and not w.says.sign
    board.setText(link(12)), w.look_at_clipboard(), press(w, K.Key_Space)
    assert w.box.offer and not w.box.text(), "Space doesn't take away what's offered"
    QTest.keyClicks(w.box, "lighthouse ada winter")
    assert w.go.text() == "Get MP3" and w.no.isHidden()
    board.setText(link(13)), w.look_at_clipboard()
    assert w.box.offer and not w.box.text(), "words that are no link don't hide the one that was copied"
    press(w, K.Key_Escape), QTest.keyClicks(w.box, "lighthouse"), w.look_at_clipboard()
    assert w.box.text() == "lighthouse", "they stay if nothing new was copied"
    w.box.setText(""), board.setText(link(14)), w.look_at_clipboard(), QTest.keyClicks(w.box, "ada"), w.look_at_clipboard()
    assert s.offer and w.box.text() == "ada", "also when the one that's offered was copied before"
    w.paste("https://vimeo.com/1"), s.hear("name", s.offer, ("Lighthouse", "Ada Winter"), None)
    assert "vimeo" in w.box.text() and w.says.sign == "bad", "and a link that's no good, when the name of the offered one is here"
    w.look_at_clipboard()
    assert w.box.offer and not w.box.text() and not w.says.sign, "until they went to YouTube and come back, maybe with the same link"
    w.paste("  \n "), press(w, K.Key_X)
    assert w.box.text() == "x", "blanks would be there without anybody seeing them"
    w.box.setText(""), s.turn_down(), board.clear(), w.go.click()
    assert w.says.text.startswith("No link copied yet"), w.says.text
    board.setText("https://www.youtube.com/results?search_query=lighthouse"), w.look_at_clipboard()
    assert not w.says.sign, "that isn't true any more"
    w.paste(link(20)), s.forget_answer(), board.setText(link(20)), press(w, K.Key_Return)
    assert "already" not in w.says.text, "Ctrl+V and then Enter, out of habit"
    w.pasted = w.pasted[0], w.pasted[1] - 4
    press(w, K.Key_Return)
    assert "already" in w.says.text, "a while later it's a question of its own"
    board.setText(link(21)), w.look_at_clipboard(), w.go.click(), w.go.click()
    assert "already" not in w.says.text and s.songs[0].vid == link(21)[-11:], "a double click on the blue button"


def typing():
    """What an input method is still putting together, for Japanese or for an accent, can be read."""
    w, s = opened()

    def looks():
        return w.box.grab().toImage()
    for offered in False, True:
        board.setText(link(1) * offered), w.look_at_clipboard(), wait(50)
        QApplication.sendEvent(w.box, QInputMethodEvent("にほ", []))
        now, w.box.composing = looks(), ""
        assert now != looks(), "nothing may cover it"
        end = QInputMethodEvent("", [])
        end.setCommitString("日本"), QApplication.sendEvent(w.box, end)
        assert w.box.text() == "日本" and not w.box.composing
        w.box.setText("")


def mac_menu():
    """The bar at the top of a Mac's screen: what can't be done now is off, also before anybody opened it, or else its keys would be dead."""
    w, s = opened()
    w.bar = w.bar or window.menu_bar(w)
    w.refresh()
    can = {a.text(): a for a in w.bar.findChildren(QAction)}
    assert not can["Cancel all"].isEnabled() and not can["Clear list"].isEnabled()
    put(s, song(s, 1), song(s, 2))
    assert can["Cancel all"].isEnabled() and not can["Clear list"].isEnabled()
    w.close(), wait(50), can["Cancel all"].trigger()
    assert w.question.isHidden() and s.busy, "Cmd+. takes the question away, and not the songs"
    can["Cancel all"].trigger()
    assert not s.busy and can["Clear list"].isEnabled()


def last_time():
    """Songs that weren't finished last time are never lost by accident."""
    w, s = opened()
    s.propose(engine.Offer("left", "2 songs didn't finish last time", left=[(fake.vid(i), str(s.folder), *fake.SONGS[i]) for i in range(2)], yes="Finish them", no="Forget them"))
    assert w.go.text() == "Finish them" and w.no.text() == "Forget them"
    press(w, K.Key_Escape, times=3)
    assert s.offer and len(s.offer.left) == 2, "Escape doesn't answer this"
    board.setText(link(9)), w.look_at_clipboard()
    assert s.offer.kind == "left", "these come first"
    press(w, K.Key_Return)
    assert len(s.songs) == 2 and s.offer and s.offer.kind == "song", "and then the link that was copied"


def songs_come_in():
    """Three songs from a pretend YouTube, and one of them is private."""
    w, s = opened(live=True)
    ends = []
    s.finished.connect(ends.append)
    w.paste(f"{link(1)} {link(2)} {link(7)}")
    until(lambda: any(x.step == "downloading" for x in s.songs))
    assert w.tape.number == "0 of 3" and w.windowTitle() == "0 of 3 - Tapelift" and w.all.text() == "Cancel all" and w.tape.loop.wanted
    until(lambda: ends)
    wait(800)
    assert [x.state for x in s.songs] == ["saved", "saved", "failed"], [x.state for x in s.songs]
    assert w.says.text == "2 songs are saved, 1 didn't work." and w.all.text() == "Clear list" and not w.tape.loop.wanted
    assert abs(w.tape.seen - 2 / 3) < .01, "what didn't work isn't on the tape"
    w.open.click(), button(w, "Play, Night Bus Home").click()
    assert [what for what, _ in fake.OPENED] == ["show", "play"]
    w.all.click(), wait(50)
    assert not s.songs and w.action.text() == "Undo" and w.tape.number == ""
    press(w, K.Key_Z, CTRL), wait(300)
    assert len(s.songs) == 3 and not w.action.isVisible(), "Ctrl+Z brings them back"
    w.grab().save(f"window-{qt.platformName()}.png")


def cancelling():
    """All of them at once, and it can be undone."""
    w, s = opened()
    put(s, song(s, 3, "saved"), *[song(s, i, "working", "downloading", .5) for i in (4, 5)], song(s, 6)), wait(600)
    assert w.tape.number == "1 of 4" and .4 < w.tape.seen < .6, w.tape.seen
    w.all.click(), wait(600)
    assert w.says.text == "Canceled 3 songs." and not w.tape.number, w.says.text
    assert abs(w.tape.seen - 1 / 4) < .01, f"the tape goes back to what's saved: {w.tape.seen}"
    w.action.click(), wait(600)  # the other button listens again after half a second
    assert s.totals().busy == 3 and w.tape.number == "1 of 4", "Undo"
    w.all.click(), wait(600), s.forget_answer(), w.all.click(), wait(700)
    assert not s.songs and w.tape.seen == 0, (len(s.songs), w.tape.seen)


def keyboard():
    """Down goes into the songs, arrows move, Enter presses, and the keyboard never gets lost."""
    w, s = opened()
    a, b, c, d, e, f = few(s)
    wait(300)
    here = lambda: name(has_keyboard(w))
    press(w, K.Key_Down)
    trail = [here()]
    for key in K.Key_Down, K.Key_Down, K.Key_End, K.Key_Home, K.Key_Up:
        press(w, key), trail.append(here())
    assert trail == ["Cancel, Paper Boats by Lena Fox", "Cancel, Night Bus Home by The Ordinary Days", "Play, Sugar in the Gas Tank by Rosie and the Rockets, Saved", "Play, Cold Pizza, Warm Heart by Saturday Club, Saved", "Cancel, Paper Boats by Lena Fox", "YouTube link"], trail
    press(w, K.Key_Down), press(w, K.Key_Tab)
    assert here() == "More, Paper Boats by Lena Fox", "the dots come after the button: " + here()
    press(w, K.Key_Tab)
    assert here() == "YouTube link", "and that was all of the songs: " + here()
    w.box.setFocus(), press(w, K.Key_Down), press(w, K.Key_Return), wait(100)
    assert a.state == "cancelled" and b.state == "waiting" and "Paper Boats" in here(), here()
    press(w, K.Key_Return, times=2), wait(50)
    assert b.state == "waiting", "pressing it again doesn't hit the next song"
    press(w, K.Key_Right)
    assert here() == "More, Paper Boats by Lena Fox"
    press(w, K.Key_Return), wait(50)
    assert menu_of(w), "the dots open the menu"
    menu_of(w).close(), press(w, K.Key_Left)
    assert "again, Paper Boats" in here(), here()
    w.focus(c), press(w, K.Key_Delete), wait(300)
    assert c not in s.songs and has_keyboard(w).isVisible() and "Slow Elevator" in here() and (has_keyboard(w).keys or not w.isActiveWindow()), here()
    press(w, K.Key_Z, CTRL), wait(300)
    assert has_keyboard(w).song is c and (has_keyboard(w).keys or not w.isActiveWindow()), "what comes back has the keyboard"
    QTest.mouseClick(w.rows[f], LEFT, pos=QPoint(200, 20)), QTest.mouseClick(w.rows[c], LEFT, pos=QPoint(200, 20))
    assert not has_keyboard(w).ring
    press(w, K.Key_Delete), wait(300)
    assert c not in s.songs and (has_keyboard(w).ring or not w.isActiveWindow()), "clicked, and then the Delete key: the next one has a ring"
    press(w, K.Key_Z, CTRL), wait(300)
    w.focus(f), press(w, K.Key_C, CTRL), press(w, K.Key_Return), wait(20)
    assert [what for what, _ in fake.OPENED] == ["copy", "play"], fake.OPENED
    for key in None, K.Key_Right:
        key and press(w, key)
        press(w, K.Key_F10, Qt.KeyboardModifier.ShiftModifier), wait(100)
        menu = menu_of(w)
        assert menu and [x.text() for x in menu.actions()][:2] == ["Play", system.SHOW]
        assert menu.activeAction() is menu.actions()[0] or not w.isActiveWindow(), "the first one is marked"
        menu.close(), wait(50)
    w.focus(e)
    assert s.says(e) in here(), "why it didn't work"
    w.paste(link(50))
    assert here() == "YouTube link", "what's new comes into sight, and the song that had the keyboard may go out of it"
    put(s, *[song(s, i, "saved") for i in range(6, 40)]), wait(400)
    bar, far = w.list.verticalScrollBar(), 20 * look.tall(window.ROW)
    bar.setValue(far), w.list.touched(), w.all.setFocus(), press(w, K.Key_Tab), wait(200)
    assert bar.value() == far and has_keyboard(w).song is w.list.rows[20].song, "in a list that has scrolled, Tab goes to what can be seen"
    press(w, K.Key_Tab, times=2), press(w, K.Key_Down), wait(200)
    assert bar.value() == far and has_keyboard(w).song is w.list.rows[20].song, "and so does Down"
    bar.setValue(0), w.focus(w.list.rows[w.list.height() // look.tall(window.ROW)].song), w.focus(w.list.rows[0].song), wait(300)
    assert bar.value() == 0, "the second of two quick keys counts, also if the list hasn't moved yet"
    w.focus(w.list.rows[w.list.height() // look.tall(window.ROW) - 1].song), wait(300)
    QTest.keyClick(has_keyboard(w), K.Key_Down), QTest.keyClick(has_keyboard(w), K.Key_Delete), wait(600)
    assert in_sight(has_keyboard(w).row).height() == look.tall(window.ROW) and not bar.value() % look.tall(window.ROW), "Down and Delete right after each other: the next one is in sight, and the list rests on a whole song"
    bar.setValue(far), w.list.touched(), w.focus(w.list.rows[20].song)
    press(w, K.Key_Tab), bar.setValue(0), w.list.touched(), press(w, K.Key_Tab), wait(200)
    assert here() == "YouTube link" and bar.value() == 0, "the song that the keyboard just left doesn't come back into sight"


def every_button():
    """Each can be reached with Tab and shows it, has a name, and is big enough."""
    w, s = opened()
    few(s), s.say("Added just this song. It's part of a playlist.", action="Get the whole playlist", do=lambda: None)
    board.setText(link(9)), w.look_at_clipboard(), wait(300)
    w.box.setFocus()
    there = []
    while (press(w, K.Key_Tab), has_keyboard(w))[1] is not w.box and len(there) < 40:
        there.append(has_keyboard(w))
    of_songs = [b for b in buttons(w) if getattr(b, "song", None)]
    missed = [name(b) for b in buttons(w) if b not in there and b not in of_songs]
    assert not missed, missed
    names = [name(b) for b in buttons(w)]
    assert all(names) and len(set(names)) == len(names), names
    assert all(b.width() >= 32 and b.height() >= 32 for b in buttons(w))
    for b in there:
        area = QRect(b.mapTo(w, QPoint()), b.size())
        w.box.setFocus(), wait(10)
        before = w.grab(area).toImage()
        b.setFocus(Qt.FocusReason.TabFocusReason), wait(10)
        assert w.grab(area).toImage() != before or not w.isActiveWindow(), f"no ring on {name(b)}"
    w.box.setFocus()
    track, look.C["track"] = look.C["track"], look.C["paper"]  # the contrast themes have one color for every ground: there the mouse gets a ring
    w.action.setAttribute(Qt.WidgetAttribute.WA_UnderMouse)
    picture = w.action.grab().toImage()
    edge, ink, paper = (c.lightness() for c in (picture.pixelColor(picture.width() // 2, 1), look.C["ink"], look.C["paper"]))
    assert abs(edge - ink) < abs(edge - paper), "and nothing may lie over it"
    look.C["track"] = track


def mouse():
    """A double click is one press, and a late click on Cancel doesn't start the music."""
    w, s = opened()
    a, = put(s, song(s, 0, "working", "converting", 1.0))
    wait(300)
    b = button(w, "Cancel")
    spot = b.mapTo(w, b.rect().center())
    fake.change(s, a, state="saved", step="", path=s.folder / "x.mp3"), wait(30)
    b = w.childAt(spot)
    if isinstance(b, QAbstractButton):
        QTest.mouseClick(b, LEFT)
    assert not fake.OPENED
    wait(700)
    b = button(w, "Play")
    QTest.mouseClick(b, LEFT), QTest.mouseDClick(b, LEFT), wait(20)
    assert len(fake.OPENED) == 1, fake.OPENED
    put(s, *[song(s, i, "saved") for i in range(1, 30)]), wait(700)
    fake.OPENED.clear()
    row = w.rows[s.songs[3]]
    QTest.mouseClick(row, LEFT, pos=QPoint(200, 20)), QTest.mouseDClick(row, LEFT, pos=QPoint(200, 20))
    assert fake.OPENED == [("play", s.songs[3].path)], "a double click on a song plays it"
    held = look.C["held"]
    assert (row.grab(QRect(4, 4, 1, 1)).toImage().pixelColor(0, 0) == held or not w.isActiveWindow()) and held not in (look.C["shell"], look.C["paper"], look.C["over"]), "it's the one that was clicked, and in a wide window the card isn't cut in two there"
    QTest.mouseClick(row.more, LEFT), wait(50)
    menu = menu_of(w)
    assert menu and len(menu.actions()) > 4, "the dots open the menu"
    menu.close(), fake.OPENED.clear()
    gone = s.songs[2]
    s.remove(gone), w.menu(gone), wait(400)  # a click on a song that's just going away
    QTest.mouseDClick(row, Qt.MouseButton.RightButton, pos=QPoint(200, 20))
    QTest.mouseClick(w.list.bar, Qt.MouseButton.RightButton, pos=QPoint(6, 200))
    bar, high = w.list.verticalScrollBar(), look.tall(window.ROW)
    assert not fake.OPENED and bar.value() == 0, "the other buttons of a mouse do nothing here"
    b = w.rows[s.songs[4]].button
    QTest.mouseClick(b, LEFT), wait(900), QTest.mouseClick(b, LEFT)
    assert fake.OPENED == [("play", s.songs[4].path)], f"a player takes a moment to open, and the song doesn't start twice: {fake.OPENED}"

    def turn(on, by, pixels=0):
        QTest.wheelEvent(w.windowHandle(), QPointF(on.mapTo(w, on.rect().center())), QPoint(0, by), QPoint(0, pixels)), wait(50)
        until(lambda: w.list.roll.state() != look.Slide.State.Running)
        return bar.value()
    lines, calm = qt.wheelScrollLines(), look.CALM[0]
    qt.setWheelScrollLines(3)
    went = [turn(x, -120) for x in (w.rows[s.songs[2]], w.list.bar, w.tape, w)]
    assert went == [high * i for i in (1, 2, 3, 4)], f"one click of the wheel is one song, wherever the mouse is: {went}"
    qt.setWheelScrollLines(9)
    assert turn(w.tape, 120) == high, "or as many as the computer is set to"
    qt.setWheelScrollLines(3), setattr(look, "CALM", [True])
    assert turn(w.tape, -120) == 2 * high, "also without any motion"
    look.CALM = [calm]
    assert turn(w.tape, -120, -60) == 3 * high, "a Mac and X11 say it in pixels too"
    assert turn(w.tape, -130) % high, "a touchpad isn't a wheel"
    bar.setValue(high * 2), QTest.wheelEvent(w.windowHandle(), QPointF(w.tape.mapTo(w, w.tape.rect().center())), QPoint(0, -360)), wait(40)
    s.remove(s.songs[-1]), wait(700)
    assert bar.value() and not bar.value() % high, f"a song goes while the list rolls, and it rests on a whole one all the same: {bar.value() / high}"
    qt.setWheelScrollLines(lines), bar.setValue(0), wait(600)
    new = [song(s, i) for i in range(40, 43)]
    s.songs[:0] = new
    s.batch += new
    s.added.emit(new, 0), s.count(), wait(330)
    b = w.rows[new[0]].button
    QTest.mouseClick(b, LEFT)
    assert new[0].state == "waiting", "that click was meant for the song that was here before"
    wait(300), QTest.mouseClick(b, LEFT)
    assert new[0].state == "cancelled"

    w, s = opened()
    put(s, song(s, 0, problem="private"), *[song(s, i, "saved") for i in range(1, 6)]), wait(700)
    b = w.rows[s.songs[0]].button
    spot = b.mapTo(w, b.rect().center())
    QTest.mouseClick(b, LEFT), wait(120)
    for x in w.childAt(spot), w.rows[s.songs[0]]:
        QTest.mouseDClick(x, LEFT)
    assert len(s.songs) == 5 and not fake.OPENED, "a double click on Remove: its second half doesn't play the song that comes up there"


def finger():
    """On a touch screen a swipe scrolls and a tap presses."""
    w, s = opened()
    put(s, *[song(s, i, "saved") for i in range(40)]), wait(600)
    pad, bar, top, drags, real = QTest.createTouchDevice(), w.list.verticalScrollBar(), w.windowHandle(), [], look.drag_song
    look.drag_song = lambda *a: drags.append(a)

    def touch(*points, rest=900):
        for i, p in enumerate(points):
            e = QTest.touchEvent(top, pad)
            (e.move if i else e.press)(0, p, top), e.commit(), wait(16)
        e = QTest.touchEvent(top, pad)
        e.release(0, points[-1], top), e.commit(), wait(rest)

    def middle(b):
        return b.mapTo(w, b.rect().center())
    y = w.list.mapTo(w, QPoint()).y()
    touch(*[QPoint(300, y + n) for n in range(150, 20, -10)])
    assert bar.value() > 60 and not drags, (bar.value(), len(drags))
    QScroller.scroller(w.list.viewport()).stop(), bar.setValue(0), wait(50)
    b = button(w, "Play, Night Bus Home")
    touch(middle(b))
    look.drag_song = real
    assert [what for what, _ in fake.OPENED] == ["play"], fake.OPENED
    spot = middle(w.list.rows[min(4, w.list.height() // look.tall(window.ROW) - 1)].button)  # a small screen has room for less
    touch(*[spot - QPoint(0, n) for n in range(0, 130, 10)])
    assert bar.value() > 60 and len(fake.OPENED) == 1, f"a swipe that begins on a button scrolls and doesn't press it: {bar.value()}, {fake.OPENED}, {spot}"
    QScroller.scroller(w.list.viewport()).stop(), bar.setValue(0), wait(50)
    touch(middle(w.list.rows[0].button), rest=60), touch(middle(w.list.rows[2].button))
    assert [path for _, path in fake.OPENED[1:]] == [s.songs[0].path, s.songs[2].path], "two quick taps on two songs are two presses"
    for i in range(12):
        e = QTest.touchEvent(top, pad)
        (e.move if i else e.press)(0, QPoint(300, y + 150 - 10 * i), top), e.commit(), wait(16)
        if i == 6:
            w.menu(s.songs[2])
    e = QTest.touchEvent(top, pad)
    e.release(0, QPoint(300, y + 40), top), e.commit(), wait(300), menu_of(w).close(), wait(900)
    fake.OPENED.clear()
    row = next(row for row in w.list.rows if in_sight(row).height() == row.height())
    QTest.mouseClick(row.button, LEFT)
    assert fake.OPENED == [("play", row.song.path)], "a menu that opened in the middle of a swipe: the buttons still work after that"


def closing():
    """It asks when songs would be lost, inside the window, and remembers its size."""
    settings = Path(tempfile.mkdtemp(prefix="tapelift-check-")) / "tapelift.json"
    w, s = opened(settings=settings)
    few(s), wait(300)
    w.close(), wait(200)
    assert w.isVisible() and has_keyboard(w) is w.question.stay
    for key in K.Key_Tab, K.Key_Tab, K.Key_Tab, K.Key_Down, K.Key_Right, K.Key_End, K.Key_Delete:
        press(w, key)
        assert has_keyboard(w) in (w.question.stay, w.question.stop), f"{key} went to what's behind the question"
    press(w, K.Key_Escape), wait(200)
    assert w.question.isHidden() and s.songs[0].state == "working" and w.isVisible()
    other = QWidget()
    other.show(), other.activateWindow(), wait(300)
    if other.isActiveWindow():
        w.close(), wait(300)
        assert w.isActiveWindow() and w.question.isVisible(), "closed from the taskbar or the Dock: the question comes to the front"
        press(w, K.Key_Escape)
    other.close(), w.activateWindow(), wait(100)
    w.change_folder.setFocus(Qt.FocusReason.TabFocusReason), w.close(), press(w, K.Key_Escape)
    assert w.focusWidget() is w.change_folder and (w.change_folder.keys or not w.isActiveWindow()), "the keyboard is back where it was, and it shows"
    wide = min(700, w.screen().availableGeometry().width() - 16)
    w.resize(wide, w.height()), wait(500)
    assert w.height() == w.height_for(6) > window.cassette(), "as high as its songs"
    w.close(), wait(100), w.question.stop.click(), wait(100)
    assert not w.isVisible()
    w, s = opened()
    p = fake.make_list(s, reading=True)
    w.close(), wait(100)
    assert w.isVisible() and w.question.text() == "A playlist isn't saved yet. Next time you can finish it.", w.question.text()
    put(s, song(s, 1), song(s, 2))
    assert w.question.text() == "2 songs and a playlist aren't saved yet. Next time you can finish them.", w.question.text()
    s.cancel_all(), wait(50)
    assert w.question.isHidden(), "nothing to lose any more"
    w.close()
    w, s = opened(settings=settings)
    assert abs(w.width() - wide) < 4 and w.height() == window.cassette(), f"as wide as it was, but low: the songs aren't here any more. {w.size()}"
    put(s, song(s, 1, "saved")), wait(400)
    assert w.height() == window.cassette() + look.tall(window.ROW) + window.END, "and it still gets higher by itself"
    w.resize(wide, 540), wait(300), w.close()
    assert not w.isVisible(), "nothing to lose, so it doesn't ask"
    w, s = opened(settings=settings)
    assert abs(w.height() - 540) < 4, "who made it that high gets it like that"
    w.close(), settings.write_text('{"window": "nonsense"}')
    w, s = opened(settings=settings)
    assert w.isVisible() and w.width() > 400


def behind():
    """The keyboard is where it should be, also when something went while another window was in front."""
    w, s = opened()
    few(s), wait(300)
    other = QWidget()
    other.setWindowOpacity(0.99), other.show(), other.activateWindow(), wait(200)
    w.focus(s.songs[-1]), w.close(), s.clear(), press(w, K.Key_Escape), wait(600)
    assert w.question.isHidden() and w.focusWidget() and w.focusWidget().isVisible(), "a song went while it asked"
    s.cancel_all(), w.all.setFocus(), s.clear(), wait(600)
    assert w.all.isHidden() and w.focusWidget() is w.box, "a button went"


def heights():
    """It's as high as its songs need, never higher than the screen has room for, and it leaves a size alone that somebody chose."""
    w, s = opened()
    low, row = window.cassette(), look.tall(window.ROW)
    assert w.height() == low
    first, = put(s, song(s, 0, "saved"))
    wait(400)
    assert w.height() == low + row + window.END
    put(s, *[song(s, i, "saved") for i in range(1, 3)]), wait(400)
    assert w.height() == low + 3 * row + window.END
    Mouse.at = w.list.mapToGlobal(QPoint(300, 20))
    s.remove(first), wait(400)
    assert w.height() == low + 3 * row + window.END, "it doesn't get lower under the mouse"
    Mouse.at = QPoint(-50, -50)
    qt.sendEvent(w.list, QEvent(QEvent.Type.Leave)), wait(400)
    assert w.height() == low + 2 * row + window.END, "but after that"
    put(s, *[song(s, i, "saved") for i in range(3, 60)]), wait(400)
    tall = w.height()
    assert low + 3 * row < tall <= w.screen().availableGeometry().height() and w.frameGeometry().bottom() <= w.screen().availableGeometry().bottom()
    assert (tall - low - window.END) % row == 0, "only whole songs"
    if not WAYLAND:  # there a window doesn't hear that it was moved
        at, bottom, pulling = w.pos(), w.screen().availableGeometry().bottom(), system.pulling
        system.pulling = lambda: True
        w.move(at.x(), bottom - low - 2 * row), wait(600)
        assert w.height() == tall, "it waits until the mouse lets go of it"
        system.pulling = pulling
        until(lambda: w.height() < tall)
        assert w.height() == w.height_for(60) and w.frameGeometry().bottom() <= bottom, "there's less room below it now"
        w.move(at)
        until(lambda: w.height() == tall)
    blind, system.blind, screen = system.blind, lambda: True, w.screen().availableGeometry()
    assert w.height_for(60) <= (screen.height() + low - 80) // 2 + 1, "where a window can't know its place, it was opened in the middle, and what's under it isn't the whole screen"
    system.blind = blind
    s.clear()
    until(lambda: w.height() == low, 3)
    w.resize(w.width(), 470), wait(300)
    put(s, *[song(s, i, "saved") for i in range(60, 70)]), wait(400)
    assert w.height() == 470
    w.resize(w.minimumSize()), wait(300)
    assert w.list.height() >= row and in_sight(w.list.rows[0]).height() == row, "one whole song fits in the smallest window"


def full_screen():
    """As big as the screen, it stays like that when songs come in. Back at its own size, it's as high as they need."""
    w, s = opened()
    w.showMaximized(), wait(800)
    if (big := w.size()).width() < 800:
        return  # a bare X server can't do this
    put(s, *[song(s, i, "saved") for i in range(4)]), wait(600)
    assert w.isMaximized() and w.size() == big and [row.y() for row in w.list.rows] == [i * look.tall(window.ROW) for i in range(4)]
    w.showNormal(), wait(800)
    assert w.width() == look.tall(window.WIDE) and w.height() == w.height_for(4) > window.cassette() + 2 * look.tall(window.ROW), w.size()


def at_work():
    """A long list goes along with the work: both songs are in sight, and the one above them too if there's room."""
    w, s = opened()
    p = fake.make_list(s)
    put(s, *[song(s, i, *(("saved",) if i < 30 else ("working", "downloading", .5) if i < 32 else ("waiting",)), playlist=p) for i in range(60)]), wait(500)
    for high in w.height(), 430, 366:
        w.resize(w.width(), high), wait(300)
        w.list.follow = w.list.changed = True
        w.list.keep_up(), wait(500)
        seen = [row.song.state for row in w.list.rows if in_sight(row).height() == row.height()]
        assert seen.count("working") == 2 and (len(seen) == 2 or seen[0] == "saved"), (high, seen)


def failed_in_sight():
    """After a long list, the first song that didn't work is where you look."""
    w, s = opened()
    songs = put(s, *[song(s, i, "saved") for i in range(30)], song(s, 30, problem="private"), *[song(s, i, "saved") for i in range(31, 59)], song(s, 59, "working", "converting", 1.0))
    wait(500), fake.change(s, songs[-1], state="saved", step="", path=s.folder / "x.mp3"), wait(700)
    r = in_sight(w.rows[songs[30]])
    assert r.height() == look.tall(window.ROW), f"it's at {r}"
    assert w.says.text == "59 songs are saved, 1 didn't work."
    if WAYLAND:  # there a menu only opens after a real click
        return
    w, s = opened()
    songs, bar = put(s, song(s, 0, problem="private"), *[song(s, i, "saved") for i in range(1, 30)], song(s, 30, "working", "converting", 1.0)), w.list.verticalScrollBar()
    wait(500), bar.setValue(20 * look.tall(window.ROW)), w.menu(songs[21]), wait(50)
    fake.change(s, songs[-1], state="saved", step="", path=s.folder / "x.mp3"), wait(500)
    assert menu_of(w) and bar.value() == 20 * look.tall(window.ROW), "nothing moves under an open menu"
    menu_of(w).close(), wait(700)
    assert in_sight(w.rows[songs[0]]).height() == look.tall(window.ROW), "but it does once that's closed"


def long_evening():
    """With many songs the list stays where the person is, and what can still be done stays on the label."""
    w, s = opened()
    row, list_, bar = look.tall(window.ROW), w.list, w.list.verticalScrollBar()
    p = fake.make_list(s)
    put(s, *[song(s, i, *(("saved",) if i < 10 else ("working", "downloading", .5) if i < 12 else ("waiting",)), playlist=p) for i in range(60)]), wait(600)

    def one_is_done():
        done, next_ = (next(x for x in s.songs if x.state == state) for state in ("working", "waiting"))
        fake.change(s, done, state="saved", step="", path=s.folder / "x.mp3"), fake.change(s, next_, state="working", step="downloading"), wait(450)

    def at(x):
        return list_.rows.index(w.rows[x]) * row - bar.value()
    for _ in range(3):
        one_is_done()
    assert 0 <= list_.first("working") - bar.value() < list_.height(), "it goes along with the work"
    if not WAYLAND:
        there = bar.value()
        w.menu(s.songs[11]), wait(50), one_is_done(), one_is_done()
        assert bar.value() == there, "but not away from under an open menu"
        menu_of(w).close(), wait(50), one_is_done()
        assert bar.value() > there
    gone = s.songs[next(i for i, x in enumerate(s.songs) if x.state == "working") - 1]
    s.fail(gone, engine.downloader.DownloadError("private")), s.changed.emit(gone), wait(600)
    QTest.mouseClick(w.rows[gone].button, LEFT), wait(500)
    assert gone not in s.songs and not has_keyboard(w).ring, "removed with the mouse: the next one has no ring"
    for _ in range(4):
        one_is_done()
    assert 0 <= list_.first("working") - bar.value() < list_.height(), "and the list still goes along"
    top, long = list_.bar.handle()
    grip = QPoint(10, round(top + long / 2))
    QTest.mousePress(list_.bar, LEFT, pos=grip), QTest.mouseMove(list_.bar, grip + QPoint(0, 150)), QTest.mouseRelease(list_.bar, LEFT, pos=grip + QPoint(0, 150))
    there = bar.value()
    one_is_done()
    assert there > 20 * row and bar.value() == there, "dragged somewhere else, it stays there"
    here = s.songs[40]
    w.focus(here), setattr(w.rows[here].button, "keys", True), wait(300)  # a window that isn't in front doesn't hear about it
    before, late = at(here), fake.make_list(s, name="Late")
    new = [song(s, i, playlist=late) for i in range(100, 130)]
    s.songs[:0] = new
    s.batch += new
    s.added.emit(new, 0), s.count(), wait(500)
    assert at(here) == before, "a playlist that arrives later doesn't take away the song that has the keyboard"
    w.box.setFocus(), bar.setValue(0), list_.touched(), list_.follow or wait(1)
    fake.change(s, new[20], state="failed", note="No"), setattr(s, "batch", [x for x in s.songs if x is not new[20]])
    for x in s.songs:
        x.state = "saved" if x.busy else x.state
    bar.setValue(0)
    list_.hands_off = 0
    s.changed.emit(s.songs[0]), s.count(), wait(500)
    assert bar.value() == 0, "a song that failed before doesn't take the list away"
    s.batch = list(s.songs)
    list_.setAttribute(Qt.WidgetAttribute.WA_UnderMouse), list_.show_failed(), wait(400)
    assert bar.value() == 0, "and nothing moves under the mouse"
    list_.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False), list_.show_failed(), wait(400)
    assert 0 <= at(new[20]) < list_.height()

    w, s = opened()
    a, b, c = put(s, song(s, 0, "saved"), song(s, 1, problem="refused"), song(s, 2, "working", "converting", 1.0))
    s.folder = s.folder / "Phone"
    s.counted.emit()
    assert w.folder.text == "New songs go to Phone", "the one on its way still goes to the other folder"
    fake.change(s, c, state="saved", step="", path=s.folder / "x.mp3"), wait(50)
    assert w.folder.text == "Saves to Phone" and w.says.text == "2 songs are saved, 1 didn't work." and w.action.text() == "Try it again"
    spot = w.action.geometry()
    board.setText(link(9)), w.look_at_clipboard(), wait(50)
    assert w.no.isVisible() and w.action.geometry() == spot and w.no.geometry().right() < spot.left() and w.says.sign == "bad", "a button that was there stays, and stays where it is, when a link is offered"
    w.close()

    w, s = opened()
    put(s, *[song(s, i, "saved") for i in range(40)]), wait(400)
    bar = w.list.verticalScrollBar()
    for since in False, True:
        bar.setValue(20 * row), w.list.touched(), wait(20)
        p = fake.make_list(s, name="Pasted")
        since and w.list.touched()
        new = [song(s, 200 + 30 * since + i, playlist=p) for i in range(30)]
        s.songs[:0] = new
        s.batch += new
        s.added.emit(new, 0), s.count(), wait(500)
        assert bar.value() == (50 * row if since else 0), "a playlist comes into sight, unless they went somewhere else in the list since they pasted it"


def small_and_big():
    """Every button stays in sight in the smallest window, also with a long message, and with bigger text."""
    def text(bigger):
        look.BIGGER = bigger
        for known in look.wide_of, look.name_lines, look.sentence_lines:
            known.cache_clear()
        qt.setFont(look.font(13))
    for bigger in 1.0, 1.25, 1.5, 2.25:
        text(max(1.0, min(bigger, look.biggest())))
        w, s = opened()
        few(s), board.setText(link(9)), w.look_at_clipboard()
        s.say("YouTube wants a break. Next try at 7:05 PM. Turning off a VPN can help.", bad=True, action="Try now", do=lambda: None)
        w.resize(w.minimumSize()), wait(300)
        seen = [b for b in buttons(w) if not getattr(b, "song", None)]
        cut = [name(b) for b in seen if in_sight(b) != QRect(b.mapTo(w, QPoint()), b.size()) or b.width() < b.sizeHint().width() - 1]
        over = [(name(a), name(b)) for i, a in enumerate(seen) for b in seen[i + 1:] if in_sight(a).intersects(in_sight(b))]
        w.grab().save(f"small-{bigger}-{qt.platformName()}.png")
        assert not cut and not over, (bigger, cut, over)
        w.close(), wait(50)
        paper, r, last = w.question.paper, w.folder.geometry(), w.question.stop.geometry()
        assert paper.contains(last) and (paper.bottom() < r.top() or paper.bottom() > r.center().y() + look.broad(9)), f"at {bigger} half of a line looks out under the question: {paper}, {r}, {last}"
    text(1.0)
    w, s = opened()
    put(s, song(s, 1), song(s, 2, name=("Sugar in the Gas Tank, and All of the Others", "Rosie and the Rockets", 168)))
    w.resize(w.minimumSize()), wait(300)
    assert [row.toolTip() for row in w.list.rows] == ["", "Sugar in the Gas Tank, and All of the Others\nRosie and the Rockets"], "where there's no room for who made it, the tooltip says it"


def day_and_night():
    """Changing the computer's colors while it's open looks the same as opening it after that."""
    look.CALM[0], calm = True, look.CALM[0]

    def picture(before, after):
        qt.styleHints().setColorScheme(before)
        known.append(qt.styleHints().colorScheme() == before)
        w, s = opened()
        few(s), wait(300)
        qt.styleHints().setColorScheme(after), wait(300)
        return w.grab().toImage()
    day, night, known = Qt.ColorScheme.Light, Qt.ColorScheme.Dark, []
    changed, fresh, light = picture(day, night), picture(night, night), picture(night, day)
    look.CALM[0] = calm
    fresh.save(f"night-{qt.platformName()}.png")
    spots = [(x, y) for x in range(0, fresh.width(), 5) for y in range(0, fresh.height(), 5)]
    different = sum(changed.pixel(*p) != fresh.pixel(*p) for p in spots)
    assert different < len(spots) / 500, f"{different} of {len(spots)}"
    assert not all(known) or sum(light.pixel(*p) != fresh.pixel(*p) for p in spots) > len(spots) / 2  # a bare X server has no day and night
    qt.styleHints().unsetColorScheme()


def no_old_pixels():
    """What's on the screen after something changed is the same as when everything is drawn anew."""
    if not (system.WINDOWS or qt.platformName() == "xcb"):
        return
    w, s = opened()
    a, b, c, d, e, f = few(s)

    def old_ones():
        ratio = w.devicePixelRatioF()
        now = w.backingStore().paintDevice().copy(0, 0, round(w.width() * ratio), round(w.height() * ratio)) if system.WINDOWS else w.screen().grabWindow(w.winId()).toImage()
        fresh = w.grab().toImage()
        old = [(x, y) for x in range(0, now.width(), 2) for y in range(0, now.height(), 2) if (now.pixel(x, y) ^ fresh.pixel(x, y)) & 0xffffff]
        if len(old) >= 20:
            now.save("old-pixels-1.png"), fresh.save("old-pixels-2.png")
        return old

    def same(after):
        wait(1100)
        w.box.setFocus(), wait(30), w.go.setFocus(), wait(30)  # no blinking cursor
        for _ in range(4):  # a reel may have turned right between the two pictures. What's old stays old
            old = old_ones()
            if len(old) < 20:
                return
            wait(37)
        assert False, f"{len(old)} old pixels after {after}, for example at {old[0]}"
    same("the start")
    fake.change(s, a, fraction=.8), same("some progress")
    fake.change(s, a, state="saved", step="", path=s.folder / "x.mp3"), same("a song was saved")
    s.cancel(b), same("a song was cancelled")
    s.remove(c), same("a song went")
    w.resize(560, 500), same("another size")
    s.clear(), same("an empty list")
    look.CALM[0], calm = True, look.CALM[0]
    put(s, *[song(s, i) for i in range(10, 10 + w.list.height() // look.tall(window.ROW))]), wait(100), s.paste(link(30)), wait(100)
    assert w.list.bar.isVisible()
    w.list.rows[1].update(), same("the scroll bar came")
    look.CALM[0] = calm


def many_songs():
    """A whole playlist, and it stays quick."""
    w, s = opened()
    began = time.perf_counter()
    p = fake.make_list(s)
    put(s, *[song(s, i, *(("saved",) if i < 40 else ("working", "downloading", .5) if i < 42 else ("waiting",)), playlist=p, picture=i < 50) for i in range(400)])
    w.grab()
    came, began = time.perf_counter() - began, time.perf_counter()
    for step in range(100):
        s.songs[40].fraction = step / 100
        s.changed.emit(s.songs[40]), s.counted.emit()
    told, began = (time.perf_counter() - began) / 100, time.perf_counter()
    s.cancel_all(), s.clear(), wait(10)
    print(f"  400 songs in {came:.2f} s, one piece of news {told * 1000:.1f} ms, cancelled and cleared in {time.perf_counter() - began:.2f} s")
    assert came < 5 and told < .02 and not w.rows


def anything(seconds=12):
    """Everything in any order, also in the middle of a motion. Each time the window comes to rest, everything has to be where it belongs."""
    seed = int(os.environ.get("SEED", time.time_ns() // 1000 % 1_000_000))
    r, n, done, end = random.Random(seed), [0], [], time.monotonic() + seconds
    window.Question.answer_stop = window.Question.answer_stay  # or it's over as soon as Enter comes at the wrong moment
    w, s = opened(live=True, speed=8)
    list_, bar, high = w.list, w.list.verticalScrollBar(), look.tall(window.ROW)

    def mouse(over):
        Mouse.at = w.mapToGlobal(QPoint(200 if over else -50, list_.y() + 20))
        over or qt.sendEvent(list_, QEvent(QEvent.Type.Leave))

    def paste(many=1, what="https://youtu.be/song{:07d}"):
        n[0] += many
        w.paste(" ".join(what.format(n[0] + i) for i in range(many)))

    def key():
        press(w, r.choice([K.Key_Tab, K.Key_Backtab, K.Key_Down, K.Key_Up, K.Key_Right, K.Key_End, K.Key_Home, K.Key_PageDown, K.Key_Delete, K.Key_Return, K.Key_Escape]))
        if menu := menu_of(w):
            menu.close()
    things = {
        "paste": (6, paste), "several": (3, lambda: paste(r.randint(2, 5))), "playlist": (2, lambda: paste(what="https://www.youtube.com/playlist?list=PLabcdef{:04d}")),
        "wrong link": (1, lambda: w.paste("https://vimeo.com/1")), "copied": (1, lambda: (board.setText(link(r.randint(500, 999))), w.look_at_clipboard())), "key": (8, key),
        "scroll": (2, lambda: (bar.setValue(r.randint(0, bar.maximum())), list_.touched())), "close": (1, lambda: s.totals().busy and w.close()),
        "cancel": (2, lambda: s.songs and s.cancel(r.choice(s.songs))), "remove": (2, lambda: s.songs and s.remove(r.choice(s.songs))),
        "cancel all": (1, s.cancel_all), "clear": (2, s.clear), "undo": (2, lambda: s.answer and s.answer.action == "Undo" and w.act()),
        "mouse over the songs": (2, lambda: mouse(True)), "mouse away": (1, lambda: mouse(False)), "full screen": (1, w.showMaximized), "back": (2, lambda: (w.showNormal(), wait(100 * WAYLAND))),
        "sized": (1, lambda: w.isMaximized() or w.resize(r.choice((520, 700, 1000)), r.choice((260, 300, 420, 700)))), "sized back": (3, lambda: list_.moving or w.isMaximized() or w.resize(600, w.ours)),
        "dark or light": (1, lambda: qt.styleHints().setColorScheme(r.choice((Qt.ColorScheme.Dark, Qt.ColorScheme.Light)))),
    }
    while time.monotonic() < end:
        for _ in range(r.randint(1, 7)):
            done += r.choices(list(things), [often for often, _ in things.values()])
            things[done[-1]][1]()
            wait(r.choice((0, 0, 10, 40, 90, 200)))
        until(lambda: not list_.moving and not w.soon.isActive())
        qt.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)  # what's left of the songs that went
        rows, has = list_.rows, w.focusWidget()
        right = {
            "the rows are the songs": [row.song for row in rows] == s.songs and set(w.rows) == set(s.songs),
            "nothing is left of the others": len(list_.body.findChildren(Row)) == len(rows),
            "each row is in its place": all(row.y() == i * high and row.width() == list_.width() for i, row in enumerate(rows)),
            "a screen reader reads them in this order": list_.body.children() == rows,
            "it's as high as it should be": not w.is_ours() or list_.late or w.height() == w.height_for(len(rows)),
            "the songs are right under the cassette": list_.geometry() == QRect(w.left, w.top + w.face, w.column, w.height() - w.top - w.face),
            "and they scroll as far": bar.maximum() == max(0, list_.length(list_.height()) - list_.height()),
            "something has the keyboard": bool(has and has.isVisible()) and (w.question.isHidden() or w.question.isAncestorOf(has)),
            "the tape is right": not s.totals(s.batch).busy or w.tape.loop.wanted != bool(s.hold),
        }
        no = [what for what, yes in right.items() if not yes]
        assert not no and not inside, f"seed {seed}, not true: {no}. After {done[-9:]}"
    qt.styleHints().unsetColorScheme()
    print(f"  {len(done)} things in any order with {n[0]} links")


PARTS = links, typing, mac_menu, last_time, songs_come_in, cancelling, keyboard, every_button, mouse, finger, closing, behind, heights, full_screen, at_work, failed_in_sight, long_evening, small_and_big, day_and_night, no_old_pixels, many_songs, anything
only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
print("platform:", qt.platformName(), "scale:", qt.primaryScreen().devicePixelRatio(), "wishes:", system.wishes())
for part in PARTS:
    if only and part.__name__ not in only:
        continue
    began, before = time.monotonic(), len(inside)
    try:
        part()
    except Exception:
        traceback.print_exc()
        wrong.append(part.__name__)
    if len(inside) > before:
        wrong.append(f"{part.__name__} (inside)")
    for old in qt.topLevelWidgets():
        old.hide(), old.deleteLater()
    wait(20)
    print(f"{part.__name__.replace('_', ' ')}: {'WRONG' if any(name.startswith(part.__name__) for name in wrong) else 'ok'} ({time.monotonic() - began:.1f} s)", flush=True)
print("the window: " + ("WRONG: " + ", ".join(wrong) if wrong else "all good"))
sys.stdout.flush()
os._exit(bool(wrong))
