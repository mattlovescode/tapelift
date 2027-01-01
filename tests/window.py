"""Uses the window the way a person does, with a pretend YouTube, and takes pictures of it: python window.py <app folder> [part,part...]"""
import faulthandler
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

faulthandler.dump_traceback_later(100, exit=True)
APP = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(APP), str(Path(__file__).resolve().parent)]

import fake
import look
import songs as engine
import system
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QScroller

qt = look.make_app()
from window import Window

K, CTRL, LEFT = Qt.Key, Qt.KeyboardModifier.ControlModifier, Qt.MouseButton.LeftButton
song, put, wait, board = fake.song, fake.put, fake.wait, fake.board
inside, wrong = [], []  # errors in signals and events: Qt only prints those
sys.excepthook = lambda *e: (inside.append(e), sys.__excepthook__(*e))


def link(i):
    return f"https://youtu.be/song{i:07d}"


def opened(live=False, settings=None, speed=6.0):
    board.clear(), fake.OPENED.clear()
    s = fake.make(live, speed)
    s.settings = settings
    w = Window(s)
    w.setWindowOpacity(0.99)  # on a desktop that nobody sees, a solid window would never be drawn
    w.open_up()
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
    return next(b for b in buttons(w) if name(b).startswith(start))


def few(s):
    """One of each kind."""
    return put(s, song(s, 0, "working", "downloading", .3), song(s, 1), song(s, 2, "saved"), song(s, 3, "saved"), song(s, 4, problem="refused"), song(s, 5, "saved"))


# ---------- what people do ----------
def links():
    """Pasted, typed, offered, and wrong."""
    w, s = opened()
    assert w.windowTitle() == "Tapelift" and has_keyboard(w) is w.box
    board.setText(link(3)), press(w, K.Key_V, CTRL)
    assert len(s.songs) == 1 and not w.box.text()
    w.paste("https://vimeo.com/1")
    assert "vimeo" in w.box.text() and w.box.selectedText() == w.box.text() and w.answer.note.bad
    press(w, K.Key_Escape)
    assert not w.box.text() and not w.answer.note.text, "Escape takes a wrong link away"
    w.paste("https://vimeo.com/1"), board.setText(link(4)), press(w, K.Key_V, CTRL)
    assert len(s.songs) == 2 and not w.box.text(), "the next one goes over it"
    press(w, K.Key_Tab, times=2), board.setText(link(5)), press(w, K.Key_V, CTRL)
    assert len(s.songs) == 3, "pasting works wherever the keyboard is"
    w.box.setFocus(), QTest.keyClicks(w.box, link(6))
    assert w.go.text() == "Get MP3"
    press(w, K.Key_Return)
    assert len(s.songs) == 4 and w.go.text() == "Paste"
    board.setText("my password"), w.go.click(), wait(30)
    assert "password" not in w.box.text() + w.answer.note.text and w.answer.note.bad
    board.setText(link(7)), w.look_at_clipboard()
    assert w.box.offer and w.go.text() == "Get MP3" and not w.answer.note.text, "a copied link is offered, and the wrong one forgotten"
    press(w, K.Key_Return)
    assert len(s.songs) == 5 and not s.offer
    board.setText(link(8)), w.look_at_clipboard(), wait(600), w.box.no.click()
    assert not s.offer and len(s.songs) == 5
    w.look_at_clipboard()
    assert not s.offer, "who said no isn't asked again"
    w.paste(link(3))
    assert len(s.songs) == 5 and "already" in w.answer.note.text


def songs_come_in():
    """Three songs from a pretend YouTube, and one of them is private."""
    w, s = opened(live=True)
    ends = []
    s.finished.connect(ends.append)
    w.paste(f"{link(1)} {link(2)} {link(7)}")
    until(lambda: any(s.seats and x and x.step == "downloading" for s in (w,) for x in w.seats))
    assert w.flag.note.text == "0 of 3 done" and w.windowTitle() == "0 of 3 - Tapelift" and w.all.text() == "Cancel all"
    until(lambda: ends)
    wait(800)
    assert [x.state for x in s.songs] == ["saved", "saved", "failed"], [x.state for x in s.songs]
    assert w.flag.note.text == "2 songs are saved, 1 didn't work." and w.seats == [None, None] and w.all.text() == "Clear list"
    w.flag.buttons[2].click(), button(w, "Play, Night Bus Home").click()
    assert [what for what, _ in fake.OPENED] == ["show", "play"]
    w.all.click(), wait(50)
    assert not s.songs and "Undo" in w.answer.button.text()
    press(w, K.Key_Z, CTRL), wait(300)
    assert len(s.songs) == 3, "Ctrl+Z brings them back"
    w.grab().save(f"window-{qt.platformName()}.png")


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
    assert trail == ["Cancel, Paper Boats", "Cancel, Night Bus Home", "Play, Sugar in the Gas Tank", "Play, Cold Pizza, Warm Heart", "Cancel, Paper Boats", "YouTube link"], trail
    press(w, K.Key_Down), press(w, K.Key_Tab)
    assert "Boats" not in here() and "Bus" not in here(), "all the songs are one stop for Tab"
    w.box.setFocus(), press(w, K.Key_Down), press(w, K.Key_Return), wait(100)
    assert a.state == "cancelled" and b.state == "waiting" and "Paper Boats" in here(), here()
    press(w, K.Key_Return, times=2), wait(50)
    assert b.state == "waiting", "pressing it again doesn't hit the next song"
    w.focus(c), press(w, K.Key_Delete), wait(300)
    assert c not in s.songs and has_keyboard(w).isVisible() and "Slow Elevator" in here(), here()
    w.focus(f), press(w, K.Key_C, CTRL), press(w, K.Key_Return), wait(20)
    assert [what for what, _ in fake.OPENED] == ["copy", "play"], fake.OPENED
    press(w, K.Key_F10, Qt.KeyboardModifier.ShiftModifier), wait(100)
    menu = QApplication.activePopupWidget()
    assert menu and [x.text() for x in menu.actions()][:2] == ["Play", system.SHOW]
    menu.close(), wait(50)
    w.focus(e)
    assert has_keyboard(w).accessibleDescription() == s.says(e), "why it didn't work"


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
        assert w.grab(area).toImage() != before, f"no ring on {name(b)}"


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
    QTest.mouseDClick(row, LEFT, pos=QPoint(200, 20))
    assert fake.OPENED == [("play", s.songs[3].path)], "a double click on a song plays it"


def finger():
    """On a touch screen a swipe scrolls and a tap presses."""
    w, s = opened()
    put(s, *[song(s, i, "saved") for i in range(40)]), wait(600)
    pad, bar, top, drags, real = QTest.createTouchDevice(), w.list.verticalScrollBar(), w.windowHandle(), [], look.drag_song
    look.drag_song = lambda *a: drags.append(a)

    def touch(*points):
        for i, p in enumerate(points):
            e = QTest.touchEvent(top, pad)
            (e.move if i else e.press)(0, p, top), e.commit(), wait(16)
        e = QTest.touchEvent(top, pad)
        e.release(0, points[-1], top), e.commit(), wait(900)
    y = w.list.mapTo(w, QPoint()).y()
    touch(*[QPoint(300, y + n) for n in range(150, 20, -10)])
    assert bar.value() > 60 and not drags, (bar.value(), len(drags))
    QScroller.scroller(w.list.viewport()).stop(), bar.setValue(0), wait(50)
    b = button(w, "Play, Night Bus Home")
    touch(b.mapTo(w, b.rect().center()))
    look.drag_song = real
    assert [what for what, _ in fake.OPENED] == ["play"], fake.OPENED


def closing():
    """It asks when songs would be lost, inside the window, and remembers its size."""
    settings = Path(tempfile.mkdtemp(prefix="tapelift-check-")) / "tapelift.json"
    w, s = opened(settings=settings)
    few(s), wait(300)
    w.close(), wait(200)
    assert w.isVisible() and has_keyboard(w) is w.question.stay
    press(w, K.Key_Tab, times=5)
    assert has_keyboard(w) in (w.question.stay, w.question.stop)
    press(w, K.Key_Escape), wait(200)
    assert w.question.isHidden() and s.songs[0].state == "working" and w.isVisible()
    w.resize(700, 500), wait(200)
    w.close(), wait(100), w.question.stop.click(), wait(100)
    assert not w.isVisible()
    w, s = opened(settings=settings)
    assert abs(w.width() - 700) < 4 and abs(w.height() - 500) < 4, w.size()
    w.close()
    assert not w.isVisible(), "nothing to lose, so it doesn't ask"
    settings.write_text('{"window": "nonsense"}')
    w, s = opened(settings=settings)
    assert w.isVisible() and w.width() > 400


def small_and_big():
    """Every button stays in sight in the smallest window, also with a long message, and with the biggest text."""
    for bigger in 1.0, 2.25:
        look.BIGGER = bigger
        qt.setFont(look.font(13))
        w, s = opened()
        few(s), s.say("YouTube wants a break. Next try at 7:05 PM. Turning off a VPN can help.", bad=True, action="Try now", do=lambda: None)
        board.setText(link(9)), w.look_at_clipboard()
        w.resize(w.minimumSize()), wait(300)
        seen = [b for b in buttons(w) if not getattr(b, "song", None)]
        cut = [name(b) for b in seen if in_sight(b) != QRect(b.mapTo(w, QPoint()), b.size()) or b.width() < b.sizeHint().width() - 1]
        over = [(name(a), name(b)) for i, a in enumerate(seen) for b in seen[i + 1:] if in_sight(a).intersects(in_sight(b))]
        w.grab().save(f"small-{bigger}-{qt.platformName()}.png")
        assert not cut and not over, (bigger, cut, over)
    look.BIGGER = 1.0
    qt.setFont(look.font(13))


def day_and_night():
    """Changing the computer's colors while it's open looks the same as opening it after that."""
    look.CALM[0], calm = True, look.CALM[0]

    def picture(before, after):
        qt.styleHints().setColorScheme(before)
        w, s = opened()
        few(s), wait(300)
        qt.styleHints().setColorScheme(after), wait(300)
        return w.grab().toImage()
    day, night = Qt.ColorScheme.Light, Qt.ColorScheme.Dark
    changed, fresh, light = picture(day, night), picture(night, night), picture(night, day)
    look.CALM[0] = calm
    fresh.save(f"night-{qt.platformName()}.png")
    spots = [(x, y) for x in range(0, fresh.width(), 5) for y in range(0, fresh.height(), 5)]
    different = sum(changed.pixel(*p) != fresh.pixel(*p) for p in spots)
    assert different < len(spots) / 500, f"{different} of {len(spots)}"
    assert sum(light.pixel(*p) != fresh.pixel(*p) for p in spots) > len(spots) / 2
    qt.styleHints().unsetColorScheme()


def no_old_pixels():
    """What's on the screen after something changed is the same as when everything is drawn anew."""
    if not (system.WINDOWS or qt.platformName() == "xcb"):
        return
    w, s = opened()
    a, b, c, d, e, f = few(s)

    def same(after):
        wait(1100)
        ratio = w.devicePixelRatioF()
        now, fresh = w.backingStore().paintDevice().copy(0, 0, round(w.width() * ratio), round(w.height() * ratio)), w.grab().toImage()
        spots = [(x, y) for x in range(0, now.width(), 2) for y in range(0, now.height(), 2)]
        old = [p for p in spots if now.pixel(*p) != fresh.pixel(*p)]
        assert len(old) < 20, f"{len(old)} old pixels after {after}, for example at {old[0]}"
    same("the start")
    fake.change(s, a, fraction=.8), same("some progress")
    fake.change(s, a, state="saved", step="", path=s.folder / "x.mp3"), same("a song was saved")
    s.cancel(b), same("a song was cancelled")
    s.remove(c), same("a song went")
    w.resize(560, 500), same("another size")
    s.clear(), same("an empty list")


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


PARTS = links, songs_come_in, keyboard, every_button, mouse, finger, closing, small_and_big, day_and_night, no_old_pixels, many_songs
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
    for window in qt.topLevelWidgets():
        window.hide(), window.deleteLater()
    wait(20)
    print(f"{part.__name__.replace('_', ' ')}: {'WRONG' if any(name.startswith(part.__name__) for name in wrong) else 'ok'} ({time.monotonic() - began:.1f} s)", flush=True)
print("the window: " + ("WRONG: " + ", ".join(wrong) if wrong else "all good"))
sys.stdout.flush()
os._exit(bool(wrong))
