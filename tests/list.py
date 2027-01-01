"""Checks the list of songs, without a window and without YouTube: python list.py <app folder>"""
import faulthandler, json, os, shutil, sys, tempfile, threading, time, types
from pathlib import Path
faulthandler.dump_traceback_later(150, exit=True)
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
qt = QCoreApplication([])
import downloader, songs as engine, system

wrong = []
sys.excepthook = lambda *e: (wrong.append(e), sys.__excepthook__(*e))


class Board:
    value = ""
    def text(self): return self.value
    def setText(self, t): self.value = t
    def setMimeData(self, d): self.value = d


board, opened, calls, titles, gates, answers, net = Board(), [], [], [], {}, {}, {"up": True}
system.clipboard, system.stay_awake = lambda: board, lambda on: None
system.play = system.show = system.browse = lambda p: opened.append(p)


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(what, seconds=8):
    end = time.time() + seconds
    while not what():
        assert time.time() < end, "waited too long"
        wait(10)


tmp = Path(tempfile.mkdtemp(prefix="tapelift-check-"))
engine.STAMP = tmp / "last-update"


def download(vid, folder, tell, cancelled, title="", log=None):
    """Each song waits at its gate until the check lets it go on, and then ends the way `answers` says."""
    calls.append(vid), titles.append(title)
    tell("found", (f"Title {vid[-2:]}", "Artist", 61))
    tell("downloading", .5)
    gate = gates.setdefault(vid, threading.Event())
    while not gate.wait(.01):
        if cancelled():
            raise downloader.Cancelled
    if cancelled():  # from the part before this one: it doesn't take the answer away
        raise downloader.Cancelled
    how = answers.get(vid)
    if isinstance(how, list):
        how = how.pop(0) if how else None
    if how:
        raise downloader.Later(how) if how in downloader.WAITS else downloader.DownloadError(how, "raw words")
    path = Path(folder) / f"{vid}.mp3"
    had = path.exists()
    path.write_bytes(b"x")
    return path, had


downloader.download, downloader.online, downloader.MUSIC = download, lambda: net["up"], tmp
downloader.look_up = lambda kind, code: (f"Name {code[-2:]}", "Artist", "https://x/y.jpg")
downloader.get = lambda link: b"jpg"
downloader.playlist = lambda code: ("Road trip", [(f"list{code[-1]}{i:06d}", f"List {i}", "A", 100) for i in range(12)], 3, False)


def v(n): return f"song{n:07d}"
def link(n): return f"https://youtu.be/{v(n)}"
def go(*ns):
    for n in ns: gates.setdefault(v(n) if isinstance(n, int) else n, threading.Event()).set()


def make(settings=None):
    calls.clear(), titles.clear(), gates.clear(), answers.clear(), opened.clear()
    net["up"], board.value = True, ""
    s = engine.Songs(settings, start=False)
    s.log, s.ends = [], []
    s.said.connect(lambda n: s.log.append(n)), s.finished.connect(s.ends.append)
    s.heard = []
    s.spoken.connect(lambda t, now: s.heard.append((t, now)))
    for job in s.look, s.look:
        threading.Thread(target=job, daemon=True).start()
    s.ready = True
    return s


def states(s): return [x.state for x in s.songs]


# ---------- links ----------
s = make()
assert s.paste(link(1)) and [x.vid for x in s.songs] == [v(1)]
until(lambda: s.songs[0].title)
assert not s.paste("hello") and s.log[-1].bad and "not a link" in s.log[-1].text and s.heard[-1][1]
assert s.paste(link(1)) and len(s.songs) == 1 and s.log[-1].text == "That song is already in the list."
s.paste(f"{link(2)}\n{link(3)} and {link(1)}")
assert [x.vid for x in s.songs] == [v(2), v(3), v(1)], "the newest on top, a paste keeps its own order"
assert s.log[-1].text == "Added 2 songs. 1 was already in the list."
until(lambda: calls == [v(1), v(2)])
wait(60)
assert calls == [v(1), v(2)] and states(s) == ["working", "waiting", "working"], "two at a time, first come first served"
go(1, 2, 3)
until(lambda: s.ends)
assert states(s) == ["saved"] * 3 and s.log[-1].text == f"All 3 songs are in {engine.cut(tmp.name)}." and s.log[-1].action == "Open folder" and s.unseen and s.title() == "Done - Tapelift"
s.seen()
assert s.title() == "Tapelift" and len(s.ends) == 1 and s.ends[0].saved == 3
s.act("play", s.songs[0]), s.act("show", s.songs[1])
assert opened == [s.songs[0].path, s.songs[1].path]
s.songs[0].path.unlink()
s.act("play", s.songs[0])
assert len(opened) == 2 and s.songs[0].lost and s.says(s.songs[0]) == "Not in the folder anymore" and s.actions(s.songs[0])[0] == ("again", "Get it again") and len(calls) == 3, "never downloads again by itself"
s.act("again", s.songs[0])
s.act("play", s.songs[0]), s.act("copy", s.songs[0])
assert len(opened) == 2 and not board.value, "a menu that was open while its song started again"
until(lambda: len(s.ends) == 2)
assert states(s) == ["saved"] * 3 and not s.songs[0].lost
s.paste(link(1).replace("youtu.be/", "www.youtube.com/watch?v="))
assert len(calls) == 4 and s.log[-1].text == "That song is already in the list."
print("links ok")

# ---------- cancel, undo, late reports ----------
s = make()
s.paste(" ".join(map(link, range(1, 7))))
until(lambda: s.songs[1].step == "downloading")
old = s.songs[0].cancel
s.cancel(s.songs[0])
assert states(s)[:3] == ["cancelled", "working", "working"], "cancelling is instant and the next one starts"
s.hear("downloading", s.songs[0], .9, old), s.hear("failed", s.songs[0], downloader.DownloadError("odd"), old)
assert s.songs[0].state == "cancelled" and s.songs[0].fraction < .9
s.again(s.songs[0])
s.hear("saved", s.songs[0], (tmp / "x.mp3", False), old)
assert s.songs[0].state == "waiting", "what an earlier go still says doesn't count"
s.heard.clear(), s.cancel_all()
assert states(s) == ["cancelled"] * 6 and s.log[-1].text == "Canceled 6 songs." and not s.running and s.title() == "Tapelift" and not s.ends
undo = s.log[-1].do
undo()
assert [t for t, _ in s.heard] == ["Canceled 6 songs. Button: Undo.", "Trying 6 songs again."], s.heard
assert s.totals().busy == 6 and len(s.running) == 2
go(*range(1, 7))
until(lambda: s.ends)
assert s.ends[0].saved == 6 and s.ends[0].size == 6
one = s.songs[2]
s.remove(one)
assert one not in s.songs and s.log[-1].text == "Removed from the list. The MP3 stays in the folder."
s.log[-1].do()
assert s.songs[2] is one
s.clear()
assert not s.songs and s.log[-1].text == "List cleared. Your MP3s stay in the folder."
s.log[-1].do()
assert len(s.songs) == 6 and s.songs[2] is one and states(s) == ["saved"] * 6
print("cancel and undo ok")

# ---------- playlists ----------
s = make()
s.paste("https://www.youtube.com/playlist?list=PLxxxx1")
assert s.lists and s.lists[0].reading and s.shown.about == "reading"
until(lambda: len(s.songs) == 12)
assert s.lists[0].songs == s.songs and s.lists[0].name == "Road trip" and s.log[-1].text == 'Added 12 songs from "Road trip". 3 others are private or deleted.'
until(lambda: len(titles) == 2)
assert titles == ["List 0", "List 1"], "the downloader gets the title: a song that's there already doesn't have to ask YouTube"
s.paste(link(50))
assert s.songs[0].vid == v(50) and s.next() is s.songs[0], "a song pasted by hand goes before the ones from a playlist"
s.paste("https://www.youtube.com/playlist?list=PLxxxx1")
until(lambda: "already" in s.log[-1].text)
assert s.log[-1].text == 'All 12 songs from "Road trip" are already in the list.' and len(s.lists) == 1
s.cancel_all(s.lists[0].songs)
assert s.songs[0].busy and s.totals(s.lists[0].songs).cancelled == 12
s.clear()
assert len(s.songs) == 1 and not s.lists
s.log[-1].do()
assert len(s.lists) == 1 and len(s.lists[0].songs) == 12 and len(s.songs) == 13
go(50)
until(lambda: s.ends)
s = make()
s.paste("https://www.youtube.com/watch?v=song0000001&list=PLxxxx2")
assert s.log[-1].text == "Added just this song. It's part of a playlist." and s.log[-1].action == "Get the whole playlist" and len(s.songs) == 1 and ("playlist", "Get the whole playlist") in s.actions(s.songs[0])
s.log[-1].do()
until(lambda: len(s.songs) == 13)
real = downloader.playlist
def broken(code): raise downloader.DownloadError("private list")
downloader.playlist = broken
s.paste("https://www.youtube.com/playlist?list=PLxxxx3")
until(lambda: s.log[-1].bad)
assert s.log[-1].action == "Try again" and not any(p.reading for p in s.lists)
downloader.playlist = real
s.log[-1].do()
until(lambda: len(s.songs) == 25)
s.cancel_all()
print("playlists ok")

# ---------- trouble ----------
s = make()
answers[v(1)], answers[v(2)], answers[v(3)] = "private", "refused", "full"
go(1, 2)
s.paste(" ".join(map(link, (1, 2, 3, 4, 5, 6))))
until(lambda: states(s)[:2] == ["failed"] * 2)
assert s.actions(s.songs[0])[0] == ("remove", "Remove") and s.actions(s.songs[1])[0] == ("again", "Try again") and s.songs[0].raw == "raw words"
go(4)
until(lambda: s.songs[3].state == "saved" and s.songs[4].state == "working")
go(3)
until(lambda: s.songs[5].state == "failed")
assert states(s)[4] == "working" and s.songs[5].note.startswith("Your disk is full"), "a full disk stops what's waiting"
go(5)
until(lambda: s.ends)
assert s.log[-1].text == "2 songs are saved, 4 didn't work." and s.log[-1].action == "Try 3 again" and s.failed() == ([s.songs[1], s.songs[2], s.songs[5]], []) and s.title() == "4 didn't work - Tapelift"
answers.clear()
go(6)
s.log[-1].do()
until(lambda: len(s.ends) == 2)
assert states(s) == ["failed"] + ["saved"] * 5 and s.ends[-1].size == 6, "the same batch goes on"

# no internet: the list waits and goes on, nothing fails
s = make()
answers[v(1)], answers[v(2)], net["up"] = ["offline"], ["offline"], False
go(1, 2, 3)
s.paste(" ".join(map(link, (1, 2, 3))))
until(lambda: s.hold)
until(lambda: not s.running)
assert s.hold.kind == "offline" and states(s) == ["waiting"] * 3 and s.says(s.songs[2]) == "Waiting for the internet" and s.shown.about == "hold" and s.shown.action == "Try now"
wait(200)
assert len(calls) == 2, "nobody tries while the internet is away"
net["up"] = True
until(lambda: s.ends)
assert states(s) == ["saved"] * 3 and not s.hold

# one video that gets stuck while the internet is fine doesn't hold up the others, and gives up after a few goes
s = make()
answers[v(1)] = "offline"
s.STUCK_WAIT = 0
real_shot, QTimer_ = engine.QTimer.singleShot, engine.QTimer
engine.QTimer.singleShot = staticmethod(lambda ms, what: real_shot(min(ms, 20), what))
go(1, 2, 3)
s.paste(" ".join(map(link, (1, 2, 3))))
until(lambda: s.ends)
engine.QTimer.singleShot = real_shot
assert states(s) == ["failed", "saved", "saved"] and calls.count(v(1)) == engine.STUCK and s.songs[0].problem == "stuck"

# YouTube wants a break: one song that hears it lets another one try first, then everything waits
s = make()
answers[v(1)], answers[v(2)] = ["break"], ["break"]
s.paste(" ".join(map(link, (1, 2, 3))))
until(lambda: s.songs[1].step == "downloading" and s.songs[0].step == "downloading")
go(1)
until(lambda: s.songs[2].state == "working")
assert not s.hold and s.songs[0].state == "waiting"
go(2)
until(lambda: s.hold)
assert s.hold.kind == "break" and s.says(s.songs[0]) == "Waiting for YouTube" and "Next try at" in s.shown.text and s.pause.isActive() and s.title().startswith("Next try at")
n = len(calls)
go(3)
until(lambda: s.songs[2].state == "saved")
assert s.hold and len(calls) == n
s.shown.do()
until(lambda: s.ends)
assert states(s) == ["saved"] * 3 and not s.hold and not s.pause.isActive()

# the laptop slept during a break: it's over as soon as the clock says so
s = make()
answers[v(1)] = ["break"]
go(1), s.paste(link(1))
until(lambda: s.hold)
s.look_at_clock()
assert s.hold and s.pause.isActive()
s.hold = s.hold._replace(until=time.time() - 7200)
s.look_at_clock()
until(lambda: s.ends)
assert states(s) == ["saved"]
s = make()  # and when the clock was two hours ahead, and somebody puts it right
answers[v(1)] = ["break"]
go(1), s.paste(link(1))
until(lambda: s.hold)
s.hold = s.hold._replace(until=s.hold.until + 7200)
s.look_at_clock()
until(lambda: s.ends)
assert states(s) == ["saved"]

# without internet the computer stays awake for an hour, and then it may sleep
s, nights, net["up"], system.stay_awake = make(), [], False, lambda on: nights.append(on)
answers[v(1)] = ["offline"]
go(1), s.paste(link(1))
until(lambda: s.hold)
s.count()
assert nights[-1] is True
s.hold = s.hold._replace(until=time.time() - 3601)
s.count()
assert nights[-1] is False
net["up"], system.stay_awake = True, lambda on: None
s.cancel_all()

# a new link during a break is tried at once, and cancelling everything ends the break
s = make()
answers[v(1)] = ["break", "break"]
go(1, 2)
s.paste(link(1))
until(lambda: s.hold)
s.paste(link(2))
until(lambda: s.songs[0].state == "saved" and s.hold)
s.cancel_all()
assert not s.hold and not s.pause.isActive()
print("trouble ok")

# ---------- the clipboard ----------
s = make()
seen = []
s.offered.connect(seen.append)
s.look_at_clipboard(link(1))
assert s.offer.kind == "song" and not s.songs and s.offer.name == ""
until(lambda: s.offer.cover)
assert s.offer.name == "Name 01"
s.look_at_clipboard(link(1))
assert s.offer.cover, "the same link again doesn't start over"
s.turn_down()
s.look_at_clipboard(link(1))
assert not s.offer and s.shown.text == "OK. If you want it after all, press Paste.", "a no by accident"
s.look_at_clipboard("https://www.youtube.com/playlist?list=PLxxxx1")
assert s.offer.kind == "playlist"
s.look_at_clipboard("my password")
assert not s.offer and seen[-1] is None
s.look_at_clipboard(link(2) + "\n" + link(3))
assert s.offer.kind == "several" and s.offer.says == "The 2 links you copied"
s.take()
assert len(s.songs) == 2 and not s.offer
s.look_at_clipboard(link(3))
assert not s.offer, "it's in the list already"
s.look_at_clipboard(f"look at {link(4)} and {link(5)}, so good")
assert not s.offer
s.look_at_clipboard("x" * 300 + link(4))
assert not s.offer
assert not s.paste_clipboard() and s.log[-1].text.startswith("No link copied yet")
board.value = link(6)
assert s.paste_clipboard() and s.songs[0].vid == v(6)
s.act("link", s.songs[0])
s.look_at_clipboard(board.value)
assert not s.offer
s.cancel_all()
print("clipboard ok")

# ---------- the folder, and what wasn't finished ----------
settings = tmp / "settings" / "tapelift.json"
settings.parent.mkdir()
s = make(settings)
there = tmp / "there"
s.choose(there)
assert there.is_dir() and s.folder == there and s.kept()["folder"] == str(there) and s.log[-1].text == "Songs go to there now."
s.paste(" ".join(map(link, (1, 2, 3))))
s.choose(tmp)
assert s.log[-1].text.startswith("Songs you add from now on go to") and s.songs[0].folder == there
s.paste(link(1))
assert len(s.songs) == 4, "for another folder it's another song"
go(2)
until(lambda: s.songs[2].state == "saved")
s.leave()
left = json.loads((settings.parent / "unfinished.json").read_text("utf-8"))
assert [x[0] for x in left] == [v(1), v(1), v(3)]
again = make(settings)
assert again.offer.kind == "left" and again.offer.says == "3 songs didn't finish last time" and again.folder == tmp
again.look_at_clipboard(link(9))
assert again.offer.kind == "left"
again.paste(link(8))
again.leave()
assert len(json.loads((settings.parent / "unfinished.json").read_text("utf-8"))) == 4, "an offer nobody answered isn't lost"
again = make(settings)
again.look_at_clipboard(link(9))
again.take()
assert len(again.songs) == 4 and again.songs[-1].folder and again.offer.kind == "song"
again.cancel_all()
until(lambda: not (settings.parent / "unfinished.json").exists(), 3)
settings.write_text(json.dumps({"folder": str(tmp / "gone")}), "utf-8")
s = make(settings)
until(lambda: s.log and s.log[-1].bad)
assert s.folder == tmp and s.log[-1].text.startswith("Can't find ") and "gone. Songs go to your Music folder" in s.log[-1].text
s.look_at_clipboard(link(5))
assert s.offer and "Can't find" in s.shown.text, "a link that was copied before doesn't hide that"
(settings.parent / "unfinished.json").write_text(json.dumps([[v(1), str(tmp / "gone"), "A", "B", 60]]), "utf-8")
s = make(settings)
until(lambda: s.folder == tmp)
s.take()
assert s.songs[0].folder == tmp, "songs from last time go where it says that songs go"
s.cancel_all(), s.leave()
settings.write_text("broken", "utf-8")
assert make(settings).folder == tmp
for text in "[" * 100000, '{"newest": "%s", "window": 5}' % ("9" * 5000):
    settings.write_text(text, "utf-8"), (settings.parent / "unfinished.json").write_text('[["abc", "x", "A", "B", "long"], ["abd", "x", "A", "B", 1e999], ["abe", "x", "A", "B", 61], 7, null, ["abf"], "abcde", {"a": 1}]', "utf-8")
    s = make(settings)
    s.show_line()
    assert [x[4] for x in s.offer.left] == [None, None, 61], "whatever is in there, it opens"
(settings.parent / "unfinished.json").unlink()
s = make(settings)
s.paste(link(1) + " " + link(2)), s.keep_unfinished(False), s.cancel_all(), s.keep_unfinished()
wait(50)
assert not (settings.parent / "unfinished.json").exists(), "whoever writes last writes the newest"
s.leave()
late = threading.Thread(target=s.report, args=("nothing",), daemon=True)
late.start(), late.join(.2)
assert late.is_alive(), "nobody tells anything any more once the window is closed: that could crash it"
wait(50)
assert [engine.folder_name(f) for f in (tmp, tmp / "x", tmp / "stick" / tmp.name)] == [tmp.name, "x", str(Path("stick", tmp.name))], "another folder with the name of the usual one says where it is"
s = make()
x = s.add([engine.Song(v(1), tmp / "a file.txt" / "no")])[0][0]
(tmp / "a file.txt").write_text("x")
s.choose(tmp / "a file.txt" / "no")
assert s.log[-1].text.startswith("Can't save in") and s.log[-1].bad and s.folder == tmp
s.cancel(x), s.fail(x, downloader.DownloadError("no folder"))
s.again(x)
assert x.folder == tmp, "after a problem with the folder it uses the one of now"
s.cancel_all()
print("folder and unfinished ok")

# ---------- the daily update ----------
s = make()
s.ready = False
s.paste(link(1) + " " + link(2)), s.paste("https://www.youtube.com/playlist?list=PLxxxx1")
s.hear("updating", None, True, None)
assert s.says(s.songs[0]) == "Getting ready" and s.updating and not calls
s.fade.stop(), s.forget_answer()
assert s.shown.about == "update"
s.hear("ready", None, None, None)
s.hear("updating", None, True, None)  # comes in too late
assert not s.updating
until(lambda: len(s.songs) == 14 and len(calls) == 2)
s.cancel_all()

# ---------- a new Tapelift ----------
settings.write_text("{}", "utf-8")
s = make(settings)
s.hear("newest", None, engine.VERSION, None)
assert not any(n.text for n in s.log) and s.line().text == ""
s.hear("newest", None, "10.2", None)
assert s.log[-1].text == "Tapelift 10.2 is out." and s.log[-1].about == "new"
s.log[-1].do()
assert opened == [engine.GET]
s.paste(link(77))
assert s.shown.text == "", "it only shows while nothing is going on"
go(77)
until(lambda: s.ends)
assert s.shown.text.startswith("Saved to")
s.show_line()
assert s.shown.text.startswith("Saved to")
s.seen(), s.show_line()
assert s.shown.text.startswith("Saved to"), "first they read how it ended"
s.looked -= 9
s.show_line()
assert s.shown.about == "new", "and then there's room for it: whoever comes with a copied link would never know"
answers[v(78)] = "refused"
go(78, 79), s.paste(link(78) + " " + link(79))
until(lambda: len(s.ends) == 2)
s.seen(), setattr(s, "looked", s.looked - 9), s.show_line()
assert s.shown.action == "Try it again", "but not where there's still something to do"
answers.clear()
assert [engine.version_in(a) for a in ("https://github.com/mattlovescode/tapelift/releases/tag/v1.10", "http://filter/blocked?category=12&address=192.168.4.20", "http://filter/v2/blocked.html?id=77")] == ["1.10", None, None]
s.leave()
assert make(settings).line().text == "Tapelift 10.2 is out."

# ---------- words ----------
for text, says in (("", "No link copied yet."), ("https://open.spotify.com/track/1", "That link isn't from YouTube."), ("https://www.youtube.com/@someone", "That's not a song or a playlist."),
                   ("https://www.youtube.com", "That's not a song or a playlist."), ("https://youtu.be/abc", "Part of that link is missing."), ("https://www.youtube.com/playlist?list=WL", "Only you can see that playlist."),
                   ("https://music.youtube.com/playlist?list=LM", "Only you can see that playlist."), ("https://www.youtube.com/playlist?list=RDMM", "Only you can see that playlist."), ("https://www.google.com/url?q=https%3A%2F%2Fopen.spotify.com%2Ftrack", "That link isn't from YouTube.")):
    assert not downloader.links(text) and downloader.why_not(text).startswith(says), (text, downloader.why_not(text))
assert engine.Song(v(1), tmp, seconds=3727).length == "1:02:07" and engine.Song(v(1), tmp, seconds=61.4).length == "1:01" and engine.Song(v(1), tmp).length == ""
for key, text in downloader.TEXTS.items():
    assert len(text) < 78 and "\u2014" not in text and not text.endswith("..."), key
assert downloader.cut("\u05d0" * 3) == "\u2068" + "\u05d0" * 3 + "\u2069" and downloader.cut("abc") == "abc"
began = time.time()
downloader.links("x" * 20000), downloader.why_not("x" * 20000)
assert time.time() - began < .3, "a long text without spaces doesn't freeze the window"

# ---------- what the reviewers found ----------
# an older answer's button never stays under a newer answer
s = make()
s.paste(" ".join(map(link, (1, 2, 3)))), s.cancel_all()
first = s.shown
s.again(*s.songs), s.cancel_all()
assert s.shown is not first and s.shown.text == first.text == "Canceled 3 songs."
s.shown.do()
assert s.totals().busy == 3 and s.shown.text == "0 of 3 done", "after Undo the line says how it goes"
s.cancel_all()

# only a playlist is being read: Cancel all stops it, tells the window, and can be undone
s = make()
s.ready, told = False, []
s.paste("https://www.youtube.com/playlist?list=PLxxxx1")
s.counted.connect(lambda: told.append(1))
s.cancel_all()
assert not s.lists and told and s.shown.text == "Canceled the playlist." and s.shown.action == "Undo"
s.ready = True
s.shown.do()
until(lambda: len(s.songs) == 12)
s.cancel_all()

# a playlist that's pasted without internet waits like a song, and bad news that's over goes away
s = make()
def away(code): raise downloader.Later("offline")
downloader.playlist, net["up"], answers[v(1)] = away, False, ["offline"]
go(1)
s.paste(link(1)), s.paste("https://www.youtube.com/playlist?list=PLxxxx1")
until(lambda: s.hold and s.lists[0].waits and not s.running)
assert s.shown.about == "hold" and s.lists[0].reading
downloader.playlist, net["up"] = real, True
until(lambda: len(s.songs) == 13 and s.songs[-1].state == "saved")
assert not s.hold and "Added 12 songs" in s.log[-1].text
s.cancel_all()
s = make()
downloader.playlist = away
s.paste("https://www.youtube.com/playlist?list=PLxxxx1")  # the internet is fine, only this list isn't
engine.STAMP.touch()
until(lambda: s.log[-1].bad)
assert s.log[-1].text == "Couldn't read that playlist." and not s.hold and not s.lists and engine.STAMP.stat().st_mtime < 10
engine.STAMP.unlink()
s.fade_answer()
assert s.shown.bad, "bad news stays while there's nothing else to say"
s.paste(link(5)), s.say("Bad", bad=True), s.paste(link(6))
s.say("Bad", bad=True), s.fade_answer()
assert not s.shown.bad
downloader.playlist = real
s.cancel_all()

# the button under the result is about these songs
s = make()
here = tmp / "here"
s.choose(here)
go(1, 2)
s.paste(link(1) + " " + link(2))
until(lambda: s.ends)
assert s.shown.text == "Both songs are in here." and s.shown.do == s.open_folder
s.choose(tmp), s.forget_answer()
assert s.shown.action == "Open folder"
s.shown.do()
assert opened == [s.songs[0].path] and s.songs[0].path.parent == here, "the folder those songs are in, not the new one, with the newest song selected"
answers[v(3)], answers[v(4)] = "refused", "refused"
go(3, 4, 5)
s.paste(link(3))
until(lambda: len(s.ends) == 2)
s.paste(link(4) + " " + link(5))
until(lambda: len(s.ends) == 3)
assert s.shown.text == "1 song is saved, 1 didn't work." and s.shown.action == "Try it again" and s.failed() == ([s.songs[0]], [s.songs[2]])
answers[v(6)], answers[v(7)] = "private", "private"
go(6, 7)
s.paste(link(6) + " " + link(7))
until(lambda: len(s.ends) == 4)
assert s.shown.text == "Neither song worked. 2 from before didn't work." and s.shown.action == "Try those again"
assert engine.STAMP.exists() is False or engine.STAMP.stat().st_mtime < 10
for problem in "changed", "refused":
    engine.STAMP.touch()
    s.fail(s.songs[0], downloader.DownloadError(problem))
    assert engine.STAMP.stat().st_mtime < 10, "the next start gets the newest downloader"

# something in the downloader is broken: the next start makes all of it new, and if that doesn't work the one after it does
real_run, orders, works = engine.subprocess.run, [], []
engine.subprocess.run = lambda order, **_: (orders.append("--reinstall" in order), types.SimpleNamespace(returncode=int(not works)))[1]
engine.update_downloader(engine.STAMP)
assert orders == [False] and engine.STAMP.exists()
s.fail(s.songs[0], downloader.DownloadError("part"))
assert not engine.STAMP.exists()
engine.update_downloader(engine.STAMP)
assert orders == [False, True] and not engine.STAMP.exists()
works.append(1)
engine.update_downloader(engine.STAMP)
assert orders == [False, True, True] and engine.STAMP.stat().st_mtime > time.time() - 60
engine.subprocess.run = real_run
download_it = downloader.download
for broken in ImportError("cannot import name"), SyntaxError("source code string cannot contain null bytes"), EOFError("marshal data too short"):
    def half(*_): raise broken
    downloader.download, s = half, make()
    s.paste(link(1))
    until(lambda: s.ends)
    assert s.songs[0].problem == "part" and "Close and reopen it" in s.songs[0].note, s.songs[0].raw
downloader.download = download_it

# songs that failed for something that passes are offered again next time, each once
s = make(settings)
s.offer = None
answers[v(1)], answers[v(2)], answers[v(3)] = "full", "private", "blocked"
go(1, 2, 3)
s.paste(" ".join(map(link, (1, 2, 3))))
until(lambda: s.ends)
s.leave()
again = make(settings)
assert again.offer.kind == "left" and {x[0] for x in again.offer.left} == {v(1), v(3)}
again.paste(link(1))
again.leave()
assert len(json.loads((settings.parent / "unfinished.json").read_text("utf-8"))) == 2, "no doubles"
again.turn_down(), again.cancel_all(), again.leave()

# one that a school doesn't let through: trying again is no use there, but at home it can work
s = make(settings)
answers[v(1)] = "network"
go(1)
s.paste(link(1))
until(lambda: s.ends)
assert s.actions(s.songs[0])[0][0] == "remove" and s.failed() == ([], [])
s.leave()
again = make(settings)
assert [x[0] for x in again.offer.left] == [v(1)]
again.turn_down(), again.leave()

# so is a playlist that wasn't read yet, alone or with songs
for links, says, yes, called in ((link(1) + " https://www.youtube.com/playlist?list=PLxxxx1", "1 song and a playlist", "Finish them", "Name 01 and Name x1"), ("https://www.youtube.com/playlist?list=PLxxxx1", "A playlist", "Finish it", "Name x1")):
    s = make(settings)
    s.ready = False
    s.paste(links)
    until(lambda: s.lists[0].name and all(x.title for x in s.songs))
    assert s.busy
    s.leave()
    s = make(settings)
    assert (s.offer.says, s.offer.yes, s.offer.name) == (f"{says} didn't finish last time", yes, called), (s.offer.says, s.offer.name)
    s.take()
    until(lambda: len(s.songs) == 12 + ("song0" in links))
    s.cancel_all(), s.leave()
assert engine.some(["A", "B", "C"], 9) == "A, B and 7 more" and engine.some(["A", ""], 2) == "A and 1 more" and engine.some(["", ""], 2) == ""

# and one that couldn't be read because of something that passes, also when something else was pasted after it. Not a private one
s = make(settings)
def three_ways(code): raise downloader.DownloadError({"1": "blocked", "2": "private list", "3": "no list"}[code[-1]])
downloader.playlist = three_ways
for n in "123":
    s.paste(f"https://www.youtube.com/playlist?list=PLxxxx{n}")
    until(lambda: not s.lists)
go(1), s.paste(link(1))
until(lambda: s.ends)
s.leave()
s = make(settings)
assert s.offer.says == "2 playlists didn't finish last time" and {x[0] for x in s.offer.left} == {"PLxxxx1", "PLxxxx3"}, s.offer and s.offer.says
downloader.playlist = real
s.take()
until(lambda: len(s.songs) == 24)
s.cancel_all(), s.leave()
assert not make(settings).offer
s = make(settings)
downloader.playlist = three_ways
s.paste("https://www.youtube.com/playlist?list=PLxxxx1")
until(lambda: not s.lists)
s.clear(), s.leave()
assert not make(settings).offer, "who clears the list doesn't want it any more"
downloader.playlist = real

# a playlist with more songs than Tapelift takes: it says so at the start and in the end
s = make()
downloader.playlist = lambda code: ("All videos", [(v(n), f"List {n}", "A", 100) for n in (1, 2)], 0, True)
go(1, 2)
s.paste("https://www.youtube.com/playlist?list=PLxxxx1")
until(lambda: s.ends)
assert "Added 2 songs. Tapelift takes the first 5,000 of a playlist. For the rest, paste their links." in [n.text for n in s.log]
s.forget_answer()
assert s.shown.text == f"2 songs are in {engine.cut(tmp.name)}. For the rest of the playlist, paste their links.", s.shown.text
downloader.playlist = real

# several links with a bad one among them, the same link twice, links that hide in another one
s = make()
for text, says in ((f"{link(1)} https://open.spotify.com/track/1", "Added 1 song. 1 link didn't work."), (f"{link(2)} {link(3)} https://youtu.be/abc www.x.com/y", "Added 2 songs. 2 links didn't work."),
                   (f"My song {link(4)} and https://instagram.com/me", ""), ("https://www.google.com/url?sa=t&url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3Dsong0000008&usg=x", ""),
                   (f"{link(1)} {link(1)}", "That song is already in the list.")):
    s.paste(text)
    assert s.shown.text in (says, s.line().text) and (not says or s.shown.text == says), (text, s.shown.text)
    assert s.shown.bad == bool(s.lost) == ("didn't work" in says), (text, s.lost)
assert s.songs[0].vid == v(8)
s.cancel_all()
s.paste(" ".join(map(link, (1, 2, 20))))
assert s.shown.text == "Added 1 song. Trying 2 songs again."
s.cancel_all()
for text, found in {"https://youtube.com/embed/videoseries?list=PLabc": [("playlist", "PLabc")], "HTTPS://WWW.YOUTUBE.COM/WATCH?V=dQw4w9WgXcQ": [("song", "dQw4w9WgXcQ")], "https://music.youtube.com/browse/MPREb_abc": [("playlist", "MPREb_abc")],
                    "https://www.youtubekids.com/watch?v=dQw4w9WgXcQ": [("song", "dQw4w9WgXcQ")], "https://youtu.be/dQw4w9WgXcQ\u306f\u3044": [("song", "dQw4w9WgXcQ")], "https://youtu.be/dQw4w9WgXcQhttps://youtu.be/jNQXAC9IVRw": [("song", "dQw4w9WgXcQ"), ("song", "jNQXAC9IVRw")],
                    "https://music.youtube.com/playlist?list=RDCLAK5uy_x": [("playlist", "RDCLAK5uy_x")], "https://nam02.safelinks.protection.outlook.com/?url=https%3A%2F%2Fyoutu.be%2FdQw4w9WgXcQ%3Fsi%3Dx&data=05": [("song", "dQw4w9WgXcQ")]}.items():
    assert downloader.links(text) == found, (text, downloader.links(text))

# a song that waited for others to try gets its place back when YouTube answers again
s = make()
answers[v(1)] = ["break"]
go(1)
s.paste(" ".join(map(link, range(1, 6))))
until(lambda: s.songs[0].turn[0] == 2)
go(2)
until(lambda: s.songs[1].state == "saved")
assert s.songs[0].turn[0] == 0
s.cancel_all()

# a stick that was pulled out and is back: the song just plays again
s = make()
go(1)
s.paste(link(1))
until(lambda: s.ends)
path = s.songs[0].path
path.rename(path.with_suffix(".away"))
s.act("play", s.songs[0])
assert s.songs[0].lost and not opened
path.with_suffix(".away").rename(path)
s.seen()
until(lambda: not s.songs[0].lost)
s.songs[0].lost, n = True, len(calls)
s.act("again", s.songs[0])
assert not s.songs[0].lost and len(calls) == n
s.remove(s.songs[0])
assert s.shown.text == "Removed from the list. The MP3 stays in the folder."

# for people with a screen reader
s = make()
s.look_at_clipboard(link(1))
until(lambda: s.heard)
assert s.heard[-1][0] == "The link you copied, Name 01 by Artist. Button: Get MP3."
s.paste("https://www.youtube.com/playlist?list=PLxxxx1")
assert ("Reading the playlist.", False) in s.heard
s.cancel_all()

# a taken offer brings its name and picture along, and "already in the list" points at the song
s = make()
pointed = []
s.pointed.connect(pointed.append)
assert not s.paste("https://youtu.be/abc") and s.shown.bad and s.shown.about == "link"
s.look_at_clipboard(link(1))
assert not s.shown.bad, "a new link, so the bad one doesn't matter any more"
until(lambda: s.offer.cover)
s.take()
assert s.songs[0].title == "Name 01" and s.songs[0].cover and not s.songs[0].looking and not pointed
s.paste(link(1))
assert pointed == [s.songs[0]]
s.cancel_all()

# a picture that can't be had: the window gets to know that it never comes
get, downloader.get = downloader.get, lambda address: 1 / 0
s = make()
s.paste(link(2))
until(lambda: s.songs[0].bare)
assert s.songs[0].title and not s.songs[0].cover
downloader.get = get
s.look_up(s.songs[0])
until(lambda: s.songs[0].cover)
assert not s.songs[0].bare

s._heard.emit("cover", s.songs[0], None, None), wait(50)
assert s.songs[0].cover and not s.songs[0].bare, "what's here stays"
s.cancel_all()
s = make()
s.ready = False
s.paste(link(1))
assert s.says(s.songs[0]) == "Getting ready"
s.cancel_all()

# a network that swallows everything: after a while the list says so, in place of "Starting"
s = make()
s.paste(link(1))
until(lambda: s.songs[0].step == "downloading")
s.songs[0].step, s.songs[0].heard, net["up"] = "starting", time.monotonic() - 26, False
s.look_for_slow()
until(lambda: s.hold)
assert s.says(s.songs[0]) == "Slow internet, still going" and s.shown.about == "hold"
go(1)
net["up"] = True
until(lambda: s.ends)

# ---------- an evening with a lot of songs ----------
here, whole = f"in {engine.cut(tmp.name)}", "https://www.youtube.com/playlist?list=PLxxxx1"
# a song and a playlist at once: the song is through before the playlist has been read, and counts in the end
s = make()
read, answers[v(1)] = threading.Event(), "private"
downloader.playlist = lambda code: read.wait(5) and real(code)
go(1)
s.paste(f"{link(1)} {whole}")
until(lambda: s.songs[0].state == "failed")
read.set()
until(lambda: len(s.songs) == 13)
go(*(x.vid for x in s.songs))
# and one that's taken out by mistake and comes back counts again
until(lambda: s.totals().saved > 2)
size = len(s.batch)
s.remove(next(x for x in s.songs if x.state == "saved"))
assert len(s.batch) == size - 1
s.shown.do()
assert len(s.batch) == size
until(lambda: s.ends)
s.forget_answer()
assert s.shown.text == "12 songs are saved, 1 didn't work." and s.ends[0].size == 13, s.shown.text
downloader.playlist = real

# a network that swallows everything, and only a playlist is being read: what the first go says when its patience is over doesn't count any more
s = make()
patience, tries = threading.Event(), []
def silent(code):
    tries.append(code)
    if len(tries) > 1: return real(code)
    patience.wait(9)
    raise downloader.Later("offline")
downloader.playlist, net["up"] = silent, False
s.paste(whole)
until(lambda: tries)
s.look_for_internet()
until(lambda: s.hold)
assert s.shown.about == "hold" and s.lists[0].waits
net["up"] = True
s.hear("online", s.hold, None, None)
until(lambda: len(s.songs) == 12)
patience.set(), wait(100)
assert len(tries) == 2 and not s.hold and s.shown.text.startswith("Added 12 songs") and not s.lists[0].waits, s.shown.text
s.cancel_all()
downloader.playlist = real

# and when that first go ends just when the internet is back, it isn't the playlist's fault either
s, hold = make(), None
patience.clear(), tries.clear()
downloader.playlist, net["up"] = silent, False
s.paste(whole)
until(lambda: tries)
s.look_for_internet()
until(lambda: s.hold)
hold, net["up"] = s.hold, True
patience.set(), wait(150)
assert s.hold is hold and s.lists[0].waits and not s.shown.text.startswith("Couldn't"), s.shown.text
s.hear("online", hold, None, None)
until(lambda: len(s.songs) == 12)
s.cancel_all()
downloader.playlist = real

# Try now, again and again: each name is looked up once more, not five times
s, asked, real_look = engine.Songs(None, start=False), [], downloader.look_up
s.paste(" ".join(map(link, (1, 2, 3))))
for _ in range(5): s.try_now()
downloader.look_up = lambda kind, code: (asked.append(code), 1 / 0)
threading.Thread(target=s.look, daemon=True).start()
until(lambda: s.names.empty() and all(x.bare for x in s.songs))
assert sorted(asked) == [v(1), v(2), v(3)], asked
downloader.look_up = real_look

# a playlist that can't be read: the line says so until there's another link
s = make()
def one_is_private(code):
    if code[-1] == "3": raise downloader.DownloadError("private list")
    return real(code)
downloader.playlist = one_is_private
s.paste(f"{whole[:-1]}3 {whole}")
until(lambda: len(s.songs) == 12 and s.trouble)
s.forget_answer()
assert s.shown.bad and "private or gone" in s.shown.text and s.shown.action == "Try again"
s.paste(link(5)), s.forget_answer()
assert not s.shown.bad
s.cancel_all()
# while YouTube wants a break it waits with the songs, and comes with them
s = make()
tries = []
def break_first(code):
    tries.append(code)
    if len(tries) == 1: raise downloader.Later("break")
    return real(code)
downloader.playlist, answers[v(1)] = break_first, ["break"]
go(1)
s.paste(link(1))
until(lambda: s.hold)
s.paste(whole)
until(lambda: s.lists[0].waits)
s.forget_answer()
assert s.hold.kind == "break" and s.shown.about == "hold" and s.busy
s.try_now()
until(lambda: len(s.songs) == 13 and s.songs[-1].state == "saved")
assert len(tries) == 2
s.cancel_all()
# but while songs do come in, they don't have to wait for it
s = make()
tries.clear()
s.paste(link(1))
until(lambda: s.songs[0].step == "downloading")
s.paste(whole)
until(lambda: s.lists[0].waits)
assert not s.hold and s.shown.text == 'Waiting to read "Name x1"' or s.shown.text == "Waiting to read the playlist", s.shown.text
s.cancel_all()
downloader.playlist = real

# what's left from last time isn't left any more once it's pasted again, as songs or as a playlist
s = make(settings)
s.ready = False
s.paste(" ".join(map(link, (1, 2, 3)))), s.paste(whole)
s.leave()
s = make(settings)
told = []
s.offered.connect(told.append)
assert s.offer.says == "3 songs and a playlist didn't finish last time" and s.offer.no == "Forget the 4"
mine = s.offer
s.paste(link(1))
assert s.offer is mine and told == [mine] and mine.says == "2 songs and a playlist didn't finish last time"
s.paste(whole)
assert mine.says == "2 songs didn't finish last time"
s.paste(f"{link(2)} {link(3)}")
assert s.offer is None and told[-1] is None
s.cancel_all(), s.leave()

# "Forget them" can be taken back, also with a link that was copied in the meantime
s = make(settings)
s.ready = False
s.paste(" ".join(map(link, (1, 2, 3)))), s.paste(whole)
s.leave()
s = make(settings)
kept, mine = settings.with_name("unfinished.json"), s.offer
s.look_at_clipboard(link(9)), s.turn_down()
assert not kept.exists() and s.shown.text == "Forgot 3 songs and a playlist." and s.shown.action == "Undo" and s.offer.kind == "song"
s.shown.do()
assert s.offer is mine and len(mine.left) == 4 and len(json.loads(kept.read_text("utf-8"))) == 4 and s.shown.about != "answer"
s.turn_down(), s.leave()

# trouble comes before "Added just this song"
s = make()
answers[v(1)] = ["break", "break"]
go(1)
s.paste("https://www.youtube.com/watch?v=song0000001&list=PLxxxx1")
assert s.shown.action == "Get the whole playlist"
until(lambda: s.hold)
assert s.shown.about == "hold" and s.shown.action == "Try now"
s.cancel_all()

# what a screen reader hears: once, and what it's about
s = make()
answers[v(3)] = "private"
go(1, 2, 3)
s.paste(" ".join(map(link, range(1, 7))))
until(lambda: s.totals().done == 3)
s.heard.clear(), s.cancel_all()
assert [t for t, _ in s.heard] == ["Canceled 3 songs. Button: Undo."], s.heard
s.heard.clear(), s.tell_end()
assert s.heard == [("2 songs are saved, 1 didn't work. Button: Open folder.", False)], s.heard
real_look, downloader.look_up = downloader.look_up, lambda *_: 1 / 0
s = make()
answers[v(1)], download_it = "private", downloader.download
downloader.download = lambda *_: (_ for _ in ()).throw(downloader.DownloadError("private"))
s.paste(link(1))
until(lambda: s.ends)
assert s.songs[0].spoken == f"youtu.be/{v(1)}" and s.heard[-1][0].startswith(f"youtu.be/{v(1)}. "), s.heard
s.heard.clear(), s.tell_end()
assert s.heard[0][0].startswith(f"youtu.be/{v(1)}, "), s.heard
downloader.look_up, downloader.download = real_look, download_it
s = make()
s.hear("newest", None, "10.2", None)
assert s.heard == [("Tapelift 10.2 is out. Button: Get it.", False)], s.heard

# one more song after some that didn't work: they can still be tried again, and so they can when one of them is taken out, or all of them and back
s = make()
answers.update({v(1): "refused", v(2): "refused", v(3): "private"})
go(*range(1, 7))
s.paste(" ".join(map(link, (1, 2, 3, 4))))
until(lambda: s.ends)
assert s.shown.text == "1 song is saved, 3 didn't work." and s.shown.action == "Try 2 again"
s.remove(s.songs[2]), s.forget_answer()
assert s.shown.text == "1 song is saved, 2 didn't work." and s.shown.action == "Try those again"
s.clear()
undo = s.shown.do
s.forget_answer()
assert not s.shown.text
undo()
assert s.shown.text == "1 song is saved, 2 didn't work." and s.shown.action == "Try those again" and s.totals(s.batch).size == 3
s.paste(link(31)), go(31)
until(lambda: len(s.ends) == 2)
assert s.shown.text == f"Saved to {engine.cut(tmp.name)}. 2 from before didn't work." and s.shown.action == "Try those again" and not s.shown.bad, s.shown.text
answers[v(6)] = "refused"
s.paste(link(6))
until(lambda: len(s.ends) == 3)
assert s.shown.text == "3 songs didn't work." and s.shown.action == "Try those again" and s.shown.bad
answers.clear()
s.shown.do()
until(lambda: len(s.ends) == 4)
assert s.shown.text == f"All 3 songs are {here}." and states(s) == ["saved"] * 5

# one of three was cancelled: then it isn't all of them. And it goes to the folder of now when it's wanted after all
s = make()
go(1, 2)
s.paste(" ".join(map(link, (1, 2, 3))))
s.cancel(s.songs[2])
until(lambda: s.ends)
assert s.shown.text == f"2 songs are {here}."
elsewhere = tmp / "elsewhere"
s.choose(elsewhere), go(3), s.act("again", s.songs[2])
until(lambda: len(s.ends) == 2)
assert s.songs[2].path.parent == elsewhere

# one is put on a phone while the others come in: the end still says something. And no number, because there can be more that went
s = make()
go(1)
s.paste(" ".join(map(link, (1, 2, 3, 4))))
until(lambda: s.songs[0].state == "saved")
s.songs[0].path.unlink(), s.act("play", s.songs[0])
go(2, 3, 4)
until(lambda: s.ends)
assert s.shown.text == f"Not all of these songs are {here} anymore." and s.shown.action == "Open folder" and s.heard[-1] == (f"Not all of these songs are {here} anymore. Button: Open folder.", False), s.heard[-1]
# then the others go too: that's one sentence and not three. And when they're back, they're back
s.heard.clear()
for x in s.songs[1:]:
    x.path.rename(x.path.with_suffix(".away"))
s.open_folder()
assert opened[-1] == s.folder and all(x.lost for x in s.songs) and not s.shown.text and s.heard == [("3 songs are not in the folder anymore.", False)], s.heard
for x in s.songs[1:]:
    x.path.with_suffix(".away").rename(x.path)
s.heard.clear(), s.seen()
until(lambda: s.shown.text)
assert s.shown.text == f"Not all of these songs are {here} anymore." and [x.lost for x in s.songs] == [True, False, False, False] and not s.heard, s.heard
s = make()  # also when there's one that can't be had at all
answers[v(5)] = "private"
go(1, 2, 5), s.paste(" ".join(map(link, (1, 2, 5))))
until(lambda: s.ends)
s.songs[0].path.unlink(), s.act("play", s.songs[0])
assert s.shown.text == f"Not all of these songs are {here} anymore. 1 didn't work." and s.shown.bad and s.shown.action == "Open folder", s.shown.text

# cancelled at the very last moment, and saved all the same: then it counts. And when one isn't there any more, it never says that all of them are
s = make()
go(41, 42)
s.paste(" ".join(map(link, (41, 42, 43))))
until(lambda: s.totals().saved == 2 and s.songs[2].step == "downloading")
s.cancel(s.songs[2])
assert s.ends and s.shown.text == f"2 songs are {here}."
(tmp / "late.mp3").write_bytes(b"x")
s.hear("saved", s.songs[2], (tmp / "late.mp3", False), s.songs[2].cancel)
assert s.shown.text == f"All 3 songs are {here}." and len(s.ends) == 1
(tmp / "late.mp3").rename(tmp / "gone.mp3"), s.act("play", s.songs[2])
assert s.songs[2].lost and s.shown.text == f"Not all of these songs are {here} anymore."
s.remove(s.songs[0]), s.forget_answer()
assert s.shown.text == f"Not all of these songs are {here} anymore."
(tmp / "gone.mp3").rename(tmp / "late.mp3"), s.is_lost(s.songs[1])
assert s.shown.text == f"Both songs are {here}."

# a folder that doesn't work: what still waits goes to the new one, and the others when they're tried again
s = make()
s.folder, answers[v(1)] = tmp / "stick", "no access"
go(1)
s.paste(" ".join(map(link, range(1, 6))))
until(lambda: s.songs[0].state == "failed" and len(s.running) == 2)
s.choose(tmp)
assert states(s)[3:] == ["waiting"] * 2 and {x.folder for x in s.songs[3:]} == {tmp} and s.shown.text == f"Songs go to {engine.cut(tmp.name)} now."
s.cancel_all()

# the disk is full before the downloader can say so
s, download_it = make(), downloader.download
def no_room(*_): raise OSError(28, "No space left on device")
downloader.download = no_room
s.paste(link(1))
until(lambda: s.ends)
assert s.songs[0].problem == "full"
downloader.download = download_it

# another evening can help: these are offered again
for problem in "stuck", "soon", "live":
    s = make(settings)
    s.offer, answers[v(1)] = None, problem
    go(1)
    s.paste(link(1))
    until(lambda: s.ends)
    s.leave()
    assert make(settings).offer.says == "1 song didn't finish last time", problem
(settings.parent / "unfinished.json").unlink()

# the same percent in the title as in the row
s = make()
s.paste(link(1))
until(lambda: s.songs[0].step == "downloading")
assert s.title() == "50% - Tapelift" and s.says(s.songs[0]) == "Downloading, 50%"
s.cancel_all()

# when the update runs: after 8 hours, or when the clock was wrong
ran = []
engine.update_downloader, downloader.tidy, downloader.ask = lambda stamp: ran.append(stamp), lambda: None, lambda *a: 1 / 0
for age, runs in ((7.9, 0), (8.1, 1), (-1, 1)):
    ran.clear(), engine.STAMP.touch()
    os.utime(engine.STAMP, (time.time() - age * 3600,) * 2)
    s.prepare()
    assert len(ran) == runs, age
assert not wrong, wrong
print("the list: all good")
shutil.rmtree(tmp, ignore_errors=True)
sys.stdout.flush()
os._exit(0)
