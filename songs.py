"""Tapelift's list of songs: what gets added, what happens to each one, and what there is to say about it. No window in here."""
import itertools
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter, namedtuple
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTime, QTimer, QLocale, Signal

import downloader
import system
from downloader import cut

VERSION = "1.1"
HERE = Path(__file__).resolve().parent
STAMP = Path(sys.prefix) / "last-update"  # its time says when the downloader was last updated
NEWEST = "https://github.com/mattlovescode/tapelift/releases/latest"
GET = "https://github.com/mattlovescode/tapelift#get-it"  # what to do on Windows, a Mac and Linux: that page only has the Windows file
AT_ONCE = 2  # songs downloading at the same time
STUCK = 5  # goes for a song that gets stuck while the internet is fine
BREAKS = 30  # goes for a song while YouTube wants a break, ten minutes apart
BROKEN = ImportError, SyntaxError, EOFError  # a file of the downloader is gone, or only half there: the power went off during an update

Totals = namedtuple("Totals", "waiting working saved failed cancelled busy fraction size done")
Hold = namedtuple("Hold", "kind until")  # nothing gets downloaded for now: "offline", or a "break" until then (time.time())


def many(n, thing="song"):
    return f"{n:,} {thing}" if n == 1 else f"{n:,} {thing}s"


def what(songs, lists, first=True):
    """3 songs and a playlist. first: a sentence starts with it."""
    words = " and ".join([many(songs)] * bool(songs) + ["a playlist" if lists == 1 else f"{lists:,} playlists"] * bool(lists))
    return words[:1].upper() + words[1:] if first else words


def some(names, n):
    """Paper Boats, Night Bus Home and 7 more: what n things are called, as far as that's known."""
    words = [cut(name) for name in names if name][:2]
    words += [f"{n - len(words):,} more"] * bool(words and n > len(words))
    return " and ".join(filter(None, (", ".join(words[:-1]), *words[-1:])))


def clock(moment):
    """7:05 PM or 19:05, the way this computer writes it."""
    return QLocale().toString(QTime(*time.localtime(moment)[3:5]), QLocale.FormatType.ShortFormat)


class Note:
    """One line for the person: the text, if it's bad news, and maybe one thing they can do about it.

    about: "answer" (to what they just did), "link" (why what they pasted is no good), "inside" (the song is from a playlist), "folder" (it isn't there), "hold", "update", "reading", "count", "end", "moved" (some of them are somewhere else by now) or "new" (a new Tapelift), for a window that shows some of these elsewhere.
    """

    def __init__(self, text="", bad=False, action="", do=None, about="answer"):
        self.text, self.bad, self.action, self.do, self.about = text, bad, action, do, about
        self.spoken = text + (f" Button: {action}." if action else "")


class Offer:
    """Something to say yes or no to: the link that was just copied, or the songs that weren't finished last time.

    kind        what it is                          says
    song        one song                            The link you copied
    playlist    a playlist                          The playlist you copied
    several     more than one link (`links`)        The 5 links you copied
    left        songs from last time (`left`)       9 songs didn't finish last time

    title, artist and cover come a moment later for a song or a playlist, like in a Song. For what's left from last time the title is what it's called.
    yes and no are the words for the buttons.
    """

    def __init__(self, kind, says, code="", links=(), left=(), yes="Get MP3", no="No thanks"):
        self.kind, self.says, self.vid, self.links, self.left, self.yes, self.no = kind, says, code, links, left, yes, no
        self.title, self.artist, self.cover, self.looking, self.bare = "", "", None, bool(code), False

    def still(self, left):
        """This is left from last time: songs, and playlists that weren't read yet."""
        lists, n = [x for x in left if len(x) == 2], len(left)
        self.left, self.says, self.title = left, f"{what(n - len(lists), len(lists))} didn't finish last time", some([x[2] for x in left if len(x) > 2] + [x[1] for x in lists], n)
        self.yes, self.no = ("Finish them", f"Forget the {n:,}") if n > 1 else ("Finish it", "Forget it")

    @property
    def name(self):
        """What to show under `says`. Empty while it's being looked up."""
        return self.title or ("" if self.looking else "A YouTube playlist" if self.kind == "playlist" else "A YouTube song" if self.kind == "song" else "")

    @property
    def spoken(self):
        return " by ".join(filter(None, (self.name, self.artist)))


class Playlist:
    """A playlist that was pasted. `songs` are the ones it brought into the list, empty while `reading`."""

    def __init__(self, code):
        self.code, self.name, self.cover, self.songs, self.reading = code, "", None, [], True
        self.waits = self.bare = self.more = False  # waits for the internet, or while YouTube wants a break. bare: there's no picture to be had. more: it has more songs than Tapelift takes
        self.breaks, self.go, self.asked = 0, 0, time.monotonic()  # which go at reading it this is, and when it was pasted


class Song:
    """One song in the list. Only the window's own thread changes it.

    state      what it means                                what else is filled in
    waiting    its turn hasn't come yet
    working    step: starting, downloading (fraction), converting, again (it got stuck and has another go)
    saved      the MP3 is at `path`                         had: it was there already.  lost: the file was moved or deleted since
    failed     it didn't work                               note says why, problem is that in one word, raw in the downloader's words
    cancelled  the person stopped it
    """

    def __init__(self, vid, folder, title="", artist="", seconds=None, playlist=None, inside=""):
        self.vid, self.folder, self.title, self.artist, self.seconds, self.playlist = vid, Path(folder), title, artist, seconds, playlist
        self.inside = inside  # the playlist its link came from, if only this song was wanted
        self.cover, self.bare = None, False  # a small JPEG as bytes, once it's here. bare: there's none to be had
        self.looking = not title  # its name is on its way
        self.path, self.had, self.lost, self.turn, self.place, self.breaks = None, False, False, (0, 0), (0, 0), 0
        self.restart()

    def restart(self):
        self.state, self.step, self.fraction, self.note, self.problem, self.raw, self.slow, self.stuck = "waiting", "", 0.0, "", "", "", False, 0
        self.cancel = threading.Event()  # a new one each time, so what an earlier go still reports doesn't count

    kind = "song"

    @property
    def link(self):
        return f"https://youtu.be/{self.vid}"

    @property
    def name(self):
        """Empty for the short moment it's being looked up: show a gray bar there. For a screen reader use `spoken`."""
        return self.title or ("" if self.looking else f"youtu.be/{self.vid}")

    @property
    def spoken(self):
        return " by ".join(filter(None, (self.title, self.artist))) or self.name or "New song"

    @property
    def busy(self):
        return self.state in ("waiting", "working")

    @property
    def length(self):
        """3:12 or 1:02:07, or nothing if it isn't known yet."""
        if not self.seconds:
            return ""
        minutes, seconds = divmod(round(self.seconds), 60)
        return f"{minutes}:{seconds:02}" if minutes < 60 else f"{minutes // 60}:{minutes % 60:02}:{seconds:02}"


class Songs(QObject):
    added = Signal(object, int)  # these songs (a list) are in `songs` now, the first of them at this place
    changed = Signal(object)  # something about this song is different
    removed = Signal(object)  # these songs (a list) left the list
    grouped = Signal(object)  # a Playlist came, changed or went (then it isn't in `lists` any more)
    offered = Signal(object)  # `offer` is different: an Offer, or None
    counted = Signal()  # totals(), hold, updating or folder are different
    pointed = Signal(object)  # what the line says is about this song, so it should be in sight
    said = Signal(object)  # what the line under the link box should say now: a Note, maybe an empty one
    spoken = Signal(str, bool)  # what a screen reader should say, and if it should interrupt
    finished = Signal(object)  # nothing is busy any more: the Totals of the batch that just ended
    _heard = Signal(str, object, object, object)  # how other threads reach the window's thread

    def __init__(self, settings=None, start=True):
        super().__init__()
        self.settings = settings  # a small JSON file
        self.songs = []  # the newest on top. A playlist keeps its own order
        self.lists = []  # the playlists that are being read or have songs in the list, the newest first
        self.batch = []  # the songs added since everything was last finished: what the overall progress is about
        self.running = set()
        self.hold = None  # a Hold while nothing can be downloaded
        self.blocked = 0  # how often in a row YouTube wanted a break
        self.ready = False  # the downloader is up to date and may be used
        self.updating = False  # it's getting its daily update, and songs wait for that
        self.offer = None
        self.used = set()  # links that were added or turned down, so they aren't offered again
        self.lost = []  # the links of the last paste that are no good
        self.copied = ""
        self.answer = self.result = self.shown = None
        self.going = False  # a batch is on its way
        self.trouble = None  # a Note about a playlist that couldn't be read: it has no row that could say so
        self.unread = {}  # those that could work another day: their codes and names
        self.unseen = False  # something finished and the person hasn't looked at the window since
        self.looked = 0.0  # when they did
        self.told = False  # that there's a new Tapelift, to a screen reader
        self.numbers, self.names = itertools.count(1), queue.PriorityQueue()
        self._heard.connect(self.hear, Qt.ConnectionType.QueuedConnection)
        self.talking, self.writing = threading.RLock(), threading.Lock()  # one of them is telling something, or is writing down what isn't finished
        system.no_player = lambda: self.report("no player")
        self.folder_look = self.away = None  # a thread that looks if the folder is there, and that folder if it isn't
        self.folder, self.newest = self.saved_folder(), self.kept().get("newest", "")
        self.fade = QTimer(self, singleShot=True, timeout=self.fade_answer)
        self.pause = QTimer(self, interval=10000, timeout=self.look_at_clock)
        self.watch = QTimer(self, interval=2000, timeout=self.look_for_slow)
        self.save = QTimer(self, singleShot=True, interval=1000, timeout=lambda: self.keep_unfinished(False))
        self.offer_unfinished()
        if start:
            for job in self.prepare, self.look, self.look:
                threading.Thread(target=job, daemon=True).start()

    # ---------- links ----------
    def paste(self, text):
        """Adds every YouTube link in the text and starts. Without one it says what's wrong and returns False."""
        found, self.lost = downloader.links(text), []
        if not found:
            self.say(downloader.why_not(text), bad=True, about="link")
            return False
        self.used.update(found)
        self.trouble = None
        known = self.offer if self.offer and self.offer.title else None
        if self.offer and self.offer.kind != "left":
            self.propose(None)
        codes = [code for kind, code in found if kind == "song"]
        inside = downloader.IN_PLAYLIST.search(text) if len(found) == 1 and codes else None
        songs = [Song(code, self.folder, inside=inside[1] if inside else "") for code in codes]
        for song in songs:
            if known and song.vid == known.vid:  # its name was here already
                song.title, song.artist, song.cover, song.looking = known.title, known.artist, known.cover, False
        new, again, there = self.add(songs)
        for kind, code in found:
            if kind == "playlist":
                self.read(code)
        words, bad = text.split(), ""
        if all(re.match(r"(?:https?://|www\.)\S", w, re.I) or downloader.links(w) for w in words):  # a list of links, not a text with links in it
            self.lost = [w for w in words if not downloader.links(w)]
            bad = f" {many(len(self.lost), 'link')} didn't work." if self.lost else ""
        if inside and not self.hold and not any(p.code == inside[1] for p in self.lists):
            for song in new + again + there:
                song.inside = inside[1]
            says = "Added just this song." if new else "Trying that song again." if again else "That song is already in the list."
            self.say(f"{says} It's part of a playlist.{bad}", bad=bool(bad), action="Get the whole playlist", do=lambda: self.read(inside[1]), about="inside")
        elif len(codes) == 1:
            if new:
                self.say(f"Added 1 song.{bad}" if bad else "", bad=bool(bad), spoken=f"Added. {many(len(self.songs))} in the list.{bad}")
            else:
                self.say(("Trying that song again." if again else "That song is already in the list.") + bad, bad=bool(bad))
        elif codes:
            if new or again:
                says = [f"Added {many(len(new))}."] * bool(new) + [f"Trying {many(len(again))} again."] * bool(again)
                self.say(" ".join(says) + (f" {len(there):,} {'was' if len(there) == 1 else 'were'} already in the list." if there else "") + bad, bad=bool(bad))
            else:
                self.say(f"Those {len(codes):,} songs are already in the list.{bad}", bad=bool(bad))
        elif bad:
            self.say(bad.strip(), bad=True)
        if len(codes) == 1 and not new:
            self.pointed.emit((again + there)[0])
        return True

    def paste_clipboard(self):
        """For the button. What's on the clipboard is never shown: it could be a password."""
        return self.paste(system.clipboard().text())

    def look_at_clipboard(self, text):
        """If the text is a new YouTube link, it gets offered. Nothing starts by itself."""
        self.copied = text
        if self.offer and self.offer.kind == "left":
            return
        found = downloader.links(text) if len(text) < 5000 else []
        if len(found) > 1 and downloader.WHOLE_LINK.sub("", text).strip(" \t\r\n,;") or len(text) > 300 and len(found) == 1:
            found = []  # a text with links somewhere in it isn't a copied link
        if not any(f not in self.used and not any(("song", s.vid) == f for s in self.songs) for f in found):
            self.propose(None)
        elif len(found) > 1:
            if not self.offer or list(self.offer.links) != found:
                self.propose(Offer("several", f"The {len(found)} links you copied", links=found, yes="Get MP3s"))
        elif not self.offer or (self.offer.kind, self.offer.vid) != found[0]:
            kind, code = found[0]
            self.propose(Offer(kind, "The playlist you copied", code, links=found, yes="Get MP3s") if kind == "playlist" else Offer(kind, "The link you copied", code, links=found))
            self.look_up(self.offer)
        if self.offer:
            self.offer.text = text

    def propose(self, offer):
        if offer or self.offer:
            self.offer = offer
            self.offered.emit(offer)
            if offer and self.answer and self.answer.about != "folder" and (self.answer.about == "link" or not self.answer.action):  # that was about something else
                self.forget_answer()
            if offer and not offer.looking:  # a song or a playlist gets its name first
                self.tell_offer()

    def tell_offer(self):
        if offer := self.offer:
            self.spoken.emit(", ".join(filter(None, (offer.says, offer.spoken))) + f". Button: {offer.yes}.", False)

    def take(self):
        """Yes to the offer."""
        offer = self.offer
        if offer and offer.kind == "left":
            self.propose(None)
            songs, lists = [Song(*x) for x in offer.left if len(x) > 2], [x for x in offer.left if len(x) == 2]
            for song in songs:
                if song.folder == self.away:  # they go where the window says that songs go for now
                    song.folder = self.folder
            self.add(songs, turn=1)
            for code, _ in lists:
                self.read(code)
            if songs:
                self.say(f"Finishing the {'song' if len(songs) == 1 else f'{len(songs):,} songs'} from last time.")
            self.look_at_clipboard(self.copied)
        elif offer:
            self.paste(offer.text)

    def turn_down(self):
        """No to the offer. The same link isn't offered again."""
        offer = self.offer
        if offer:
            self.used.update(offer.links)
            self.propose(None)
            if offer.kind == "left":
                def undo():
                    self.say("", spoken="They're back.")
                    self.propose(offer)
                    self.not_left({(s.vid, s.folder) for s in self.songs})
                    self.keep_unfinished()

                self.keep_unfinished()
                lists = sum(len(x) == 2 for x in offer.left)
                self.say(f"Forgot {what(len(offer.left) - lists, lists, False)}.", action="Undo", do=undo)
                self.look_at_clipboard(self.copied)
            elif not self.songs and not self.lists:
                self.say(f"OK. If you want {'it' if len(offer.links) == 1 else 'them'} after all, press Paste.")

    # ---------- the list ----------
    def add(self, songs, turn=0):
        """Puts new songs on top. Returns the ones that are new, that get another go, and that were there already."""
        there, new, again, old = {(s.vid, s.folder): s for s in self.songs}, [], [], []
        for song in songs:
            known = there.get((song.vid, song.folder))
            if not known:
                there[song.vid, song.folder] = song
                new.append(song)
            elif known in again:
                pass
            elif known.state in ("failed", "cancelled") or self.is_lost(known, True):
                again.append(known)
            elif known not in new:
                old.append(known)
        if new:
            self.songs[:0] = new
            self.added.emit(new, 0)
            self.line_up(new, turn)
        if again:
            self.again(*again)
        self.not_left(there)
        self.count()
        return new, again, old

    def not_left(self, there):
        """What's in the list by now isn't left from last time any more."""
        offer = self.offer
        if offer and offer.kind == "left" and len(left := [x for x in offer.left if (x[0], Path(x[1]) if len(x) > 2 else None) not in there]) < len(offer.left):
            offer.still(left)
            self.offer = offer if left else None
            self.offered.emit(self.offer)

    def read(self, code):
        """Adds the songs of a playlist, once it has been read."""
        if not any(p.code == code and p.reading for p in self.lists):
            playlist, self.trouble = Playlist(code), None
            self.lists.insert(0, playlist)
            self.unread.pop(code, None)
            self.not_left({(code, None)})
            self.look_up(playlist)
            self.grouped.emit(playlist)
            self.say("", spoken="Reading the playlist.")
            if self.ready:
                self.start_reading(playlist)
            self.count()

    def start_reading(self, playlist):
        playlist.waits, playlist.go = False, playlist.go + 1
        threading.Thread(target=self.read_playlist, args=(playlist, go := playlist.go), daemon=True).start()
        QTimer.singleShot(25000, self, lambda: playlist.reading and playlist.go == go and self.look_for_internet())

    def cancel(self, *songs, quiet=False):
        """At once: what's still busy in another thread ends by itself and doesn't count any more. quiet: a screen reader hears about it from somewhere else."""
        songs = [s for s in songs if s.busy]
        for song in songs:
            song.cancel.set()
            song.state = "cancelled"
            self.running.discard(song)
            self.changed.emit(song)
        if songs:
            if len(songs) == 1 and not quiet:
                self.spoken.emit(f"Canceled, {songs[0].spoken}.", False)
            self.count(quiet)
        return songs

    def cancel_all(self, songs=None):
        """All of them, or these. It can be undone."""
        lists = [p for p in self.lists if p.reading] if songs is None else []
        for playlist in lists:
            self.drop(playlist)
        stopped = self.cancel(*(self.songs if songs is None else songs), quiet=True)
        if not stopped:
            self.count(True)

        def undo():
            self.say("", spoken=f"Trying {many(len(stopped))} again." if stopped else "")
            self.again(*[s for s in stopped if s.state == "cancelled"])
            for playlist in lists:
                self.read(playlist.code)

        if stopped or lists:
            self.say(f"Canceled {many(len(stopped)) if stopped else 'the playlist'}.", action="Undo", do=undo)

    def again(self, *songs):
        """Another go for these: they're next."""
        songs = [s for s in dict.fromkeys(songs) if not s.busy and s in self.songs]
        for song in songs:
            if song.problem in downloader.FOLDER:
                song.folder = self.folder
            song.restart()
            song.path, song.lost, song.had, song.breaks = None, False, False, 0
        self.line_up(songs, 0 if len(songs) < 4 else 1)
        for song in songs:
            self.changed.emit(song)
        self.count()

    def failed(self):
        """The ones that didn't work and still can: this time, and before."""
        mine, all_ = set(self.batch), [s for s in self.songs if s.state == "failed" and s.problem not in downloader.HOPELESS]
        return [s for s in all_ if s in mine], [s for s in all_ if s not in mine]

    def try_again(self, songs):
        self.say("", spoken=f"Trying {many(len(songs))} again.")
        self.again(*songs)

    def clear(self):
        """Takes everything out of the list that isn't busy."""
        self.trouble, self.unread = None, {}
        self.remove(*self.songs, everything=True)

    def remove(self, *songs, everything=False):
        """Takes these songs out of the list. The files stay. It can be undone."""
        songs = [s for s in songs if not s.busy and s in self.songs]
        if not songs:
            return
        place, gone, batch = self.songs.index(songs[0]), set(songs), self.batch
        self.songs[:] = [s for s in self.songs if s not in gone]
        self.batch = [s for s in self.batch if s not in gone]
        self.removed.emit(songs)
        self.tidy_lists()
        saved = any(s.state == "saved" and not s.lost for s in songs)
        stay = f" {'Your MP3s stay' if everything else 'The MP3 stays'} in the folder." if saved else ""
        self.result = None if self.going else self.result_of(self.totals(self.batch))  # one less, and the others can still be tried again
        self.say(("List cleared." if everything else "Removed from the list.") + stay, action="Undo", do=lambda: self.put_back(songs, len(self.songs) if everything else place, batch))
        self.count()

    def put_back(self, songs, place, batch):
        songs = [s for s in songs if not any((s.vid, s.folder) == (o.vid, o.folder) for o in self.songs)]
        if songs:
            place = min(place, len(self.songs))
            self.songs[place:place] = songs
            self.added.emit(songs, place)
            for playlist in dict.fromkeys(s.playlist for s in songs if s.playlist):
                if playlist not in self.lists:
                    self.lists.append(playlist)
                playlist.songs = [s for s in self.songs if s.playlist is playlist]
                self.grouped.emit(playlist)
            if not self.batch or not set(self.batch).isdisjoint(batch):  # nothing else has begun since: so they count again
                mine = set(batch)
                self.batch = self.batch + [s for s in songs if s in mine]
                if not self.going:
                    self.result = self.result_of(self.totals(self.batch))
        self.say("", spoken="Back in the list.")
        self.count()

    def drop(self, playlist):
        if playlist in self.lists:
            self.lists.remove(playlist)
            self.grouped.emit(playlist)

    def tidy_lists(self):
        there = set(self.songs)
        for playlist in [p for p in self.lists if not p.reading]:
            left = [s for s in playlist.songs if s in there]
            if len(left) != len(playlist.songs):
                playlist.songs = left
                self.grouped.emit(playlist) if left else self.drop(playlist)

    def totals(self, songs=None):
        """How many are in each state, of everything in the list or of these. `size` is how many count, `done` how many of those are finished,
        and `fraction` how far along they are together: 0 to 1, or None when nothing is busy. For the overall progress use totals(songs.batch)."""
        songs = self.songs if songs is None else songs
        n = Counter(s.state for s in songs)
        busy, size = n["waiting"] + n["working"], len(songs) - n["cancelled"]
        so_far = n["saved"] + n["failed"] + sum(s.fraction * 0.95 for s in songs if s.state == "working")
        return Totals(n["waiting"], n["working"], n["saved"], n["failed"], n["cancelled"], busy, so_far / size if busy else None, size, n["saved"] + n["failed"])

    @property
    def busy(self):
        """Something is still on its way: songs, or a playlist that's being read."""
        return any(p.reading for p in self.lists) or any(s.busy for s in self.songs)

    # ---------- one song ----------
    def says(self, song):
        """The second line of a song's row."""
        if song.state == "waiting":
            return "Waiting for the internet" if self.hold and self.hold.kind == "offline" else "Waiting for YouTube" if self.hold else "Waiting" if self.ready else "Getting ready"
        if song.state == "working":
            return "Slow internet, still going" if song.slow else {"downloading": f"Downloading, {int(song.fraction * 100)}%", "converting": "Making the MP3", "again": "Trying again"}.get(song.step, "Starting")
        if song.state == "saved":
            return "Not in the folder anymore" if song.lost else "Already in your folder" if song.had else "Saved"
        return song.note if song.state == "failed" else "Canceled"

    def actions(self, song):
        """What can be done with this song, as (key, words), the most useful first: that one belongs in its row, the rest in the right-click menu."""
        web = [("web", "Open on YouTube"), ("link", "Copy link")]
        if song.inside:
            web.append(("playlist", "Get the whole playlist"))
        if song.busy:
            return [("cancel", "Cancel"), *web]
        if song.state == "saved" and not song.lost:
            return [("play", "Play"), ("show", system.SHOW), ("copy", "Copy MP3"), *web, ("remove", "Remove from list")]
        if song.state == "failed":
            web.append(("details", "Copy details"))
            if song.problem in downloader.HOPELESS:
                return [("remove", "Remove"), ("again", "Try again"), *web]
        return [("again", "Get it again" if song.state == "saved" else "Try again"), *web, ("remove", "Remove from list")]

    def act(self, key, song):
        """Does one of those."""
        if key == "again" and song.lost and not self.is_lost(song):  # the stick it's on is back in
            return
        if key in ("play", "show", "copy"):
            if song.path and not self.is_lost(song):  # its menu can be older than what it says
                {"play": system.play, "show": system.show, "copy": system.copy_file}[key](song.path)
                if key == "copy":
                    self.say("MP3 copied. Paste it where you want it.")
        elif key == "web":
            system.browse(song.link)
        elif key == "link":
            self.used.add(("song", song.vid))
            system.clipboard().setText(song.link)
            self.say("Link copied.")
        elif key == "details":
            system.clipboard().setText(f"{song.link}\n{song.note}\n{song.raw}")
            self.say("Details copied.")
        elif key == "playlist":
            self.read(song.inside)
        else:
            if key == "again" and song.state == "cancelled" and not any((s.vid, s.folder) == (song.vid, self.folder) for s in self.songs):
                song.folder = self.folder  # maybe it was stopped because it went to the wrong one
            {"cancel": self.cancel, "again": self.again, "remove": self.remove}[key](song)

    def is_lost(self, song, quiet=False):
        """Looks if the MP3 is still where it was saved. Call it before a drag too. quiet: when it's about many at once, files_moved() comes after them."""
        lost = song.state == "saved" and not os.path.exists(song.path)  # this one never raises, whatever the disk says
        if lost != song.lost:
            song.lost = lost
            self.changed.emit(song)
            if not quiet:
                self.files_moved()
                self.spoken.emit(f"{song.spoken}, {self.says(song)}.", False)
        return lost

    def files_moved(self):
        """Away or back: then there can be something else to say about how it ended."""
        if not self.going:
            self.result = self.result_of(self.totals(self.batch))
            self.show_line()

    # ---------- the line under the link box, the title bar, the screen reader ----------
    def say(self, text, bad=False, action="", do=None, spoken="", about="answer"):
        """Answers what the person just did. After a while the line goes back to how the list is doing."""
        self.answer = Note(text, bad, action, do, about) if text else None
        self.fade.stop()
        if text:
            self.fade.start(60000 if action or bad else 8000)
        self.show_line()
        if spoken or text:
            self.spoken.emit(spoken or text + (f" Button: {action}." if action else ""), bad)

    def fade_answer(self):
        if self.answer and self.answer.bad and not self.line().text:  # bad news stays until there's something else to say
            return self.fade.start(60000)
        self.forget_answer()

    def forget_answer(self):
        self.answer = None
        self.show_line()

    def show_line(self):
        note = self.answer or self.line()
        if not self.shown or note is self.answer is not self.shown or (note.text, note.action, note.bad) != (self.shown.text, self.shown.action, self.shown.bad):
            self.shown = note
            self.said.emit(note)
            if note.about == "update" or note.about == "new" and not self.told:  # nothing else happens for a while
                self.told = self.told or note.about == "new"
                self.spoken.emit(note.spoken, False)

    def line(self):
        """How the list is doing, when there's no answer to show."""
        now, reading = self.totals(self.batch), [p for p in self.lists if p.reading]
        if self.hold and (now.busy or reading):
            if self.hold.kind == "offline":
                return Note("Can't reach YouTube. Check your internet. Tapelift keeps trying.", True, "Try now", self.try_now, "hold")
            return Note(f"YouTube wants a break. Next try at {clock(self.hold.until)}. Turning off a VPN can help.", True, "Try now", self.try_now, "hold")
        if self.updating and (now.busy or reading):
            return Note("Updating the downloader first. This can take a minute.", about="update")
        if reading:
            return Note(("Waiting to read " if reading[0].waits else "Reading ") + (f'"{cut(reading[0].name)}"' if reading[0].name else "the playlist"), about="reading")
        if self.trouble and not (self.result and self.result.bad):
            return self.trouble
        if now.busy and now.size > 1:
            return Note(f"{now.done:,} of {now.size:,} done" + (f", {now.failed:,} didn't work" if now.failed else ""), about="count")
        read = not self.result or self.result.action in ("", "Open folder") and not self.unseen and time.monotonic() - self.looked > 8  # how it ended
        return read and not now.busy and self.new_version() or self.result or Note(about="count")

    def new_version(self):
        if parts(self.newest) > parts(VERSION):
            return Note(f"Tapelift {self.newest} is out.", False, "Get it", lambda: system.browse(GET), "new")

    def result_of(self, t):
        """What to say when everything is finished."""
        songs = [s for s in self.batch if s.state != "cancelled"]
        places = {s.folder for s in songs if s.state == "saved"}
        where = f"in {cut(folder_name(*places))}" if len(places) == 1 else "saved"
        show = self.open_folder if len(places) != 1 or self.folder in places else lambda: self.open_folder(*places)  # where these songs are, also when the folder is another one by now
        now, before = self.failed()  # the ones that can have another go

        if any(s.lost for s in songs) and not now and not before:  # "All 5 songs are in Music." isn't true any more. And not how many still are: nobody has looked at all of them
            if all(s.lost for s in songs if s.state == "saved"):
                return None
            return Note(f"Not all of these songs are {where if len(places) == 1 else 'in their folders'} anymore." + f" {t.failed:,} didn't work." * bool(t.failed), bool(t.failed), "Open folder", show, "moved")

        def again(songs, failed=0):
            return (f"Try {len(songs):,} again" if len(songs) < failed else "Try those again" if len(songs) > 1 else "Try it again"), lambda: self.try_again(songs)

        if t.size < 2 and not t.saved:  # one that didn't work says it itself
            return Note(f"{many(len(now + before))} didn't work.", True, *again(now + before), "end") if before else None
        button = again(now, t.failed) if now else again(before) if before else ("Open folder", show)
        rest = f" {len(before):,} from before didn't work." if before and not now else ""
        if not t.saved:
            return Note(("Neither song worked." if t.size == 2 else f"None of the {t.size:,} songs worked.") + rest, True, *(button if now or before else ("", None)), "end")
        rest = rest or " For the rest of the playlist, paste their links." * any(s.playlist and s.playlist.more for s in songs)
        if t.failed:
            return Note(f"{many(t.saved)} {'is' if t.saved == 1 else 'are'} saved, {t.failed:,} didn't work.{rest}", True, *button, "end")
        had = sum(s.had for s in songs)
        if t.size == 1:  # its row says it too
            return Note(f"{'Already in' if had else 'Saved to'} {cut(folder_name(*places))}.{rest}" if rest or not had else "", False, *(button if before else ("", None)), "end")
        if rest:
            return Note(f"{many(t.saved)} are {where}.{rest}", False, *button, "end")
        all_ = f"{t.saved:,}" if t.cancelled else "Both" if t.saved == 2 else f"All {t.saved:,}"
        return Note(f"{all_} songs are {where}." + (f" {had:,} {'was' if had == 1 else 'were'} there already." if 0 < had < t.saved else ""), False, *button, "end")

    def title(self):
        """For the title bar and the taskbar: the number first, because the end gets cut off there."""
        now = self.totals(self.batch)
        if self.hold and self.busy:
            return ("Can't reach YouTube" if self.hold.kind == "offline" else f"Next try at {clock(self.hold.until)}") + " - Tapelift"
        if now.busy:
            return (f"{now.done:,} of {now.size:,}" if now.size > 1 else f"{int(sum(s.fraction for s in self.batch if s.busy) * 100)}%") + " - Tapelift"  # the same percent as in its row
        if self.unseen:
            return (f"{now.failed:,} didn't work" if now.failed else "Done") + " - Tapelift"
        return "Tapelift"

    def seen(self):
        """The person is looking at the window."""
        if lost := [s for s in self.songs if s.lost]:  # the stick they're on can be back in. In a thread, because a disk can take its time
            threading.Thread(target=lambda: self.report("back", [s for s in lost if os.path.exists(s.path)]), daemon=True).start()
        if self.unseen:
            self.unseen, self.looked = False, time.monotonic()
            QTimer.singleShot(9000, self, self.show_line)  # then there's room for a new version
            self.counted.emit()

    def tell_end(self):
        """How it ended, for a screen reader."""
        one = next((s for s in self.batch if s.state != "cancelled"), None)
        if self.result and self.result.text:
            self.spoken.emit(self.result.spoken, False)
        elif one:
            self.spoken.emit(f"{one.spoken}, {self.says(one).rstrip('.')}.", False)

    # ---------- the folder ----------
    def kept(self):
        try:
            found = json.loads(self.settings.read_text("utf-8"))
            return found if isinstance(found, dict) else {}
        except (OSError, ValueError, AttributeError, RecursionError):
            return {}

    def keep(self, **values):
        """Remembers something for next time. Not being able to is no disaster."""
        if self.settings:
            write(self.settings, {**self.kept(), **values})

    def saved_folder(self):
        folder = self.kept().get("folder")
        if not isinstance(folder, str) or not folder:
            return downloader.MUSIC
        # in a thread: a network drive can take 20 seconds to say no, and a disk that sleeps 10 to say yes
        self.folder_look = threading.Thread(target=lambda: os.path.isdir(folder) or self.report("no folder", Path(folder)), daemon=True)
        self.folder_look.start()
        return Path(folder)

    @property
    def folder_name(self):
        return folder_name(self.folder)

    def choose(self, folder):
        """Songs that are already in the list still go where they were going, if they can."""
        folder = Path(folder)
        if downloader.cant_save(folder):
            return self.say(f"Can't save in {cut(folder_name(folder))}. Choose another folder.", bad=True)
        bad = {s.folder for s in self.songs if s.problem in downloader.FOLDER}
        moved = [s for s in self.songs if s.state == "waiting" and s.folder in bad]
        for song in moved:
            song.folder = folder
        self.folder = folder
        self.keep(folder=str(folder))
        if self.result:  # its button still opens the folder those songs are in
            self.result = self.result_of(self.totals(self.batch))
        self.say(f"Songs you add from now on go to {cut(self.folder_name)}." if self.songs and not moved else f"Songs go to {cut(self.folder_name)} now.")
        self.counted.emit()

    def open_folder(self, folder=None):
        folder = folder or self.folder
        try:
            if folder == downloader.MUSIC:
                folder.mkdir(parents=True, exist_ok=True)
            if folder.is_dir():  # with the newest song selected: who knows how many are in there
                before = sum(s.lost for s in self.songs)
                newest = next((s.path for s in self.songs if s.state == "saved" and s.folder == folder and not self.is_lost(s, True)), folder)
                if (gone := sum(s.lost for s in self.songs) - before) > 0:  # all of them went to a phone, for example: that's one sentence, and not one each
                    self.spoken.emit(f"{many(gone)} {'is' if gone == 1 else 'are'} not in the folder anymore.", False)
                self.files_moved()
                return system.show(newest)
        except OSError:
            pass
        self.say(f"Can't find {where(folder)}. Press Change folder to choose another.", bad=True)

    # ---------- what wasn't finished when Tapelift closed ----------
    def unfinished_file(self):
        return self.settings and self.settings.with_name("unfinished.json")

    def keep_unfinished(self, now=True):
        """So a restart, or a PC that turned itself off, doesn't lose a long list. A song is five things in there, and a playlist that wasn't read yet two.
        In another thread, because a disk can take its time. now: it's written when this returns."""
        file = self.unfinished_file()
        if not file:
            return
        left = [[s.vid, str(s.folder), s.title, s.artist, s.seconds] for s in self.songs if s.busy or s.problem in downloader.PASSING] + [[p.code, p.name] for p in self.lists if p.reading] + [[code, name] for code, name in self.unread.items()] + [list(s) for s in (self.offer.left if self.offer else ())]
        self.left = list({(s[0], s[1]): s for s in left}.values())  # no doubles

        def job():
            with self.writing:  # whoever comes last writes the newest
                write(file, self.left)
        thread = threading.Thread(target=job, daemon=True)
        thread.start(), now and thread.join()

    def offer_unfinished(self):
        try:
            left = [(str(x[0]), str(x[1])) if len(x) == 2 else (*map(str, x[:4]), x[4] if isinstance(x[4], (int, float)) and 0 <= x[4] < 1e9 else None)
                    for x in json.loads(self.unfinished_file().read_text("utf-8")) if isinstance(x, list) and (len(x) == 2 or len(x) > 4)]
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            return
        if left:
            self.offer = mine = Offer("left", "")
            mine.still(left)
            QTimer.singleShot(0, lambda: QTimer.singleShot(2000, lambda: self.offer is mine and self.tell_offer()))  # two seconds after the window is up: before that nobody knows there's a screen reader

    def leave(self):
        """The window is closing."""
        self.keep_unfinished()
        for timer in self.save, self.pause, self.watch, self.fade:
            timer.stop()
        for song in self.songs:
            song.cancel.set()
        system.stay_awake(False)
        self.talking.acquire()  # and never given back: whoever still tells something while all of this is taken down would crash it

    # ---------- whose turn it is ----------
    def line_up(self, songs, turn=0):
        """Songs that were pasted one by one go before the ones from a playlist."""
        if songs:
            there = set(self.batch)
            if there.isdisjoint(songs) and not self.going:  # everything before was finished, and no playlist that came with it is still being read
                self.batch, there = [], set()
            self.batch += [s for s in songs if s not in there]
            self.going, self.result = True, None
            for song in songs:
                song.turn = (turn, next(self.numbers))
                self.look_up(song, turn)
            if self.hold and self.hold.kind == "break" and not turn:
                self.try_now()

    def next(self):
        return min((s for s in self.songs if s.state == "waiting"), key=lambda s: s.turn, default=None)

    def push(self):
        """Starts the next songs."""
        while self.ready and not self.hold and len(self.running) < AT_ONCE and (song := self.next()):
            song.state, song.step = "working", "starting"
            self.running.add(song)
            self.go(song)
            self.changed.emit(song)

    def go(self, song):
        song.heard = time.monotonic()
        threading.Thread(target=self.fetch, args=(song, song.cancel), daemon=True).start()

    def count(self, quiet=False):
        """After anything that changes how many are busy."""
        busy = self.busy
        if self.hold and not busy:
            self.hold = None
            self.pause.stop()
        self.push()
        if bool(self.running) != self.watch.isActive():
            self.watch.start() if self.running else self.watch.stop()
        self.save.start()
        system.stay_awake(busy and not (self.hold and self.hold.kind == "offline" and time.time() > self.hold.until + 3600))  # an hour without internet: then the computer may sleep
        if self.going and not busy:
            self.going, now = False, self.totals(self.batch)
            self.result = self.result_of(now)
            if now.size:  # not when everything was cancelled
                self.unseen = True
                if not (self.answer and self.answer.action):
                    self.answer = None
                if now.size > 1 and not quiet:
                    self.tell_end()
                self.finished.emit(now)
        elif self.result and not busy:  # one got saved that was cancelled a moment ago
            self.result = self.result_of(self.totals(self.batch))
        self.show_line()
        self.counted.emit()

    def look_at_clock(self):
        """Is the break over? Not one long timer: those stand still while a laptop sleeps, and then the time it says is long gone."""
        if not self.hold or not 0 < self.hold.until - time.time() <= downloader.WAITS["break"]:  # longer than a whole break: the clock was wrong, and isn't any more
            self.try_now()

    def try_now(self):
        """Ends a break early. If it's still too soon, YouTube will say so."""
        self.hold = None
        self.pause.stop()
        for playlist in self.lists:
            if playlist.waits:
                self.start_reading(playlist)
        for song in self.songs:
            if song.busy:
                self.changed.emit(song)
                if not song.title:
                    self.look_up(song, song.turn[0])
        self.count()

    def wait_for(self, kind, seconds):
        self.hold = Hold(kind, time.time() + seconds)
        if self.answer and (not self.answer.action or self.answer.about == "inside"):  # this matters more. The whole playlist is in the song's own menu too
            self.answer = None
        if kind == "break":
            self.pause.start()
        else:
            threading.Thread(target=self.wait_for_internet, args=(self.hold,), daemon=True).start()
            QTimer.singleShot(3_660_000, self, self.count)
        self.waiting_changed()

    def waiting_changed(self):
        """They all say something else now."""
        for song in self.songs:
            if song.state == "waiting":
                self.changed.emit(song)

    def look_for_slow(self):
        for song in list(self.running):
            slow = time.monotonic() - song.heard > {"downloading": 10, "starting": 25}.get(song.step, 1e9)
            if slow != song.slow:
                song.slow = slow
                self.changed.emit(song)
                self.counted.emit()
                if slow and song.step == "starting":
                    self.look_for_internet()

    def look_for_internet(self):
        """Some networks swallow everything, and then it takes minutes until the downloader says so."""
        if not self.hold:
            threading.Thread(target=lambda: downloader.online() or self.report("nothing"), daemon=True).start()

    # ---------- what the other threads report ----------
    def hear(self, kind, thing, value, cancel):
        if kind in ("name", "cover"):
            return self.hear_name(kind, thing, value)
        if kind == "updating":
            self.updating = not self.ready
            self.waiting_changed()
            return self.count()
        if kind == "no folder":
            if self.folder == thing:
                self.folder, self.away = downloader.MUSIC, thing
                for song in self.songs:
                    if song.state == "waiting" and song.folder == thing:
                        song.folder = self.folder
                self.say(f"Can't find {where(thing)}. Songs go to your Music folder for now.", bad=True, about="folder")
                self.counted.emit()
            return
        if kind == "no player":
            return self.say("Nothing on this computer plays MP3s yet. Get a music player, then press Play.", bad=True)
        if kind == "back":
            for song in thing:
                self.is_lost(song, True)
            return self.files_moved()
        if kind == "ready":
            self.ready, self.updating = True, False
            for playlist in self.lists:
                if playlist.reading:
                    self.start_reading(playlist)
            self.waiting_changed()
            return self.count()
        if kind == "nothing":  # no answer from YouTube at all
            reading = [p for p in self.lists if p.reading]
            if (self.running or reading) and not self.hold:
                for playlist in reading:  # another go once the internet is back, whenever this one ends
                    playlist.waits = True
                self.wait_for("offline", downloader.WAITS["offline"])
                self.count()
            return
        if kind == "online":
            if self.hold is thing:
                self.try_now()
            return
        if kind == "newest":
            self.newest = value
            self.keep(newest=value)
            return self.show_line()
        if kind in ("playlist", "no playlist"):
            return self.hear_playlist(kind, thing, value, cancel)
        song = thing
        if song not in self.songs or cancel is not song.cancel or cancel.is_set() and kind != "saved":  # from before it was cancelled, removed or started again
            return
        if kind in ("found", "downloading", "converting"):
            song.heard, song.slow, song.step = time.monotonic(), False, "starting" if kind == "found" else kind
            if kind == "found":
                song.title, song.artist, song.seconds, song.looking = value[0] or song.title, value[1] or song.artist, value[2] or song.seconds, False
                if not song.cover:  # it was added while there was no internet
                    self.look_up(song)
            else:
                song.fraction = 1.0 if kind == "converting" else value
            self.changed.emit(song)
            return self.counted.emit()
        if kind == "later":
            return self.hear_later(song, *value)
        self.running.discard(song)
        song.looking, few = False, len(self.batch) <= 3
        if kind == "saved":
            self.blocked = 0
            for other in self.songs:
                if other.turn[0] == 2 and other.breaks == 1:  # YouTube answers again, so this one gets its place back. Only once: after that it's the song
                    other.turn = other.place
            song.state, (song.path, song.had) = "saved", value
            if few:
                self.spoken.emit(f"{song.spoken}, {'already in your folder' if song.had else 'saved'}.", False)
        else:
            self.fail(song, value)
            if value.key == "full":  # the next ones would download first and then run into the same thing
                for other in self.songs:
                    if other.state == "waiting" and other.folder == song.folder:
                        self.fail(other, value)
                        self.changed.emit(other)
            if few:
                self.spoken.emit(f"{song.spoken}. {song.note}", False)
        self.changed.emit(song)
        now = self.totals(self.batch)
        if not few and now.busy and now.done % 10 == 0:
            self.spoken.emit(f"{now.done:,} of {now.size:,} done.", False)
        self.count()

    def fail(self, song, problem):
        song.state, song.note, song.problem, song.raw = "failed", str(problem), problem.key, problem.raw
        self.update_soon(problem)

    def update_soon(self, problem):
        """After some problems the next start gets the newest downloader, however short ago the last time was. Without the stamp it gets all of it, and that repairs it too."""
        try:
            if problem.key == "part":
                STAMP.unlink(missing_ok=True)
            elif problem.key in ("changed", "refused", "no list"):
                os.utime(STAMP, (0, 0))
        except OSError:
            pass

    def hear_later(self, song, problem, took, online):
        """Not this song's fault, or so it seems: it can have another go."""
        if problem.key == "offline" and online:  # the rest of the internet is fine, so this one is stuck
            song.stuck += 1 if took < 30 else 2
            if song.stuck >= STUCK:
                return self.hear("failed", song, downloader.DownloadError("stuck", problem.raw), song.cancel)
            song.step, song.fraction = "again", 0.0
            cancel = song.cancel
            QTimer.singleShot(5000, lambda: song.cancel is cancel and song.state == "working" and self.go(song))
        else:
            self.running.discard(song)
            song.state, song.step, song.fraction = "waiting", "", 0.0
            if problem.key == "break":
                self.blocked += 1
                song.breaks += 1
                if song.breaks >= BREAKS:
                    self.fail(song, problem)
                elif self.blocked == 1 and any(s.state == "waiting" for s in self.songs if s is not song):  # maybe it's only this one: let another one try first
                    song.place, song.turn = song.turn, (2, next(self.numbers))
            if not self.hold and (problem.key == "offline" or self.blocked > 1 or not any(s.state == "waiting" for s in self.songs if s is not song)) and song.busy:
                self.wait_for(problem.key, problem.wait)
                self.spoken.emit(self.line().spoken, False)
        self.changed.emit(song)
        self.count()

    def hear_name(self, kind, thing, value):
        """A song's, an offer's or a playlist's name or picture is here, or can't be found (None)."""
        if kind == "cover":
            thing.cover = value or thing.cover
            thing.bare = not thing.cover
        elif isinstance(thing, Playlist):
            thing.name = thing.name or (value[0] if value else "")
        else:
            thing.looking = False
            if value and not thing.title:
                thing.title, thing.artist = value
        if thing is self.offer:
            self.offered.emit(thing)
            if kind == "name":
                self.tell_offer()
        elif thing in self.songs:  # not if it was just removed, but then it can still come back with its name
            self.changed.emit(thing)
        elif thing in self.lists:
            self.grouped.emit(thing)
            self.show_line()

    def hear_playlist(self, kind, playlist, value, go):
        if playlist not in self.lists or not playlist.reading or kind == "no playlist" and go != playlist.go:  # cancelled, here already, or an earlier go that gave up
            return
        value, away = value if kind == "no playlist" else (value, False)
        away = away or kind == "no playlist" and playlist.waits and value.key == "offline"  # the go that never got an answer ends just when the internet is back
        playlist.waits = False
        playlist.breaks += bool(away and value.key == "break")
        if away and playlist.breaks < BREAKS:  # it waits, like a song
            playlist.waits = True
            if not self.hold and (value.key == "offline" or not self.running):
                self.wait_for(value.key, value.wait)
                self.spoken.emit(self.line().spoken, False)
            elif not self.hold:  # songs do come in, and they don't have to wait for this
                QTimer.singleShot(value.wait * 1000, self.try_now)
            return self.count()
        if kind == "no playlist":
            if value.key == "offline":  # the internet is fine by now, and this line stays
                value = downloader.DownloadError("no list", value.raw)
            self.drop(playlist)
            self.update_soon(value)
            if value.key in downloader.PASSING | {"no list"}:
                self.unread[playlist.code] = playlist.name
            self.trouble = Note(str(value), True, "Try again", lambda: self.read(playlist.code))
            self.say(str(value), bad=True, action="Try again", do=self.trouble.do)
            return self.count()
        name, songs, skipped, more = value
        playlist.name, playlist.reading, playlist.more = name, False, more
        new, again, there = self.add([Song(vid, self.folder, title, artist, seconds, playlist) for vid, title, artist, seconds in songs], turn=1)
        playlist.songs = new
        self.grouped.emit(playlist) if new else self.drop(playlist)
        fresh, name = len(new) + len(again), f'"{cut(name)}"'
        if not fresh:
            which = f"The first {len(songs):,} songs" if more else f"All {len(songs):,} songs" if len(songs) > 2 else "Both songs"
            text = f"{which} from {name} are already in the list." if len(songs) > 1 else f"The song from {name} is already in the list."
            text += " For the rest, paste their links." if more else ""
        elif more:
            text = f"Added {many(fresh)}. Tapelift takes the first {downloader.PLAYLIST_MAX:,} of a playlist. For the rest, paste their links."
        else:
            text = " ".join([f"Added {many(len(new))} from {name}."] * bool(new) + [f"Trying {many(len(again))} again."] * bool(again))
            if there:
                text += f" {len(there):,} {'was' if len(there) == 1 else 'were'} already in the list."
            elif skipped:
                text += f" {skipped:,} {'other is' if skipped == 1 else 'others are'} private or deleted."
        self.say(text)
        self.count()

    def look_up(self, thing, turn=0):
        """The name and the picture of a song, a playlist or an offer get looked up. Asked for again, only the last time counts."""
        thing.asking = next(self.numbers)
        self.names.put((turn, thing.asking, thing))

    # ---------- other threads: they only talk to the list through report() ----------
    def report(self, kind, thing=None, value=None, cancel=None):
        with self.talking:
            self._heard.emit(kind, thing, value, cancel)

    def prepare(self):
        downloader.tidy()
        if self.folder_look:
            self.folder_look.join()  # before any song starts
        if not 0 <= time.time() - (os.path.getmtime(STAMP) if os.path.exists(STAMP) else 0) < 28800:  # 8 hours: once a day for whoever opens it at about the same time each day
            soon = threading.Timer(1.5, lambda: self.report("updating"))  # most days there's nothing new, and nobody needs to know
            soon.start()
            update_downloader(STAMP)
            soon.cancel()
            self.report("ready")
            try:
                with downloader.ask(NEWEST, "HEAD") as answer:  # it leads to .../releases/tag/v1.2
                    if new := version_in(answer.url):
                        self.report("newest", None, new)
            except Exception:  # tomorrow is another day
                pass
        else:
            self.report("ready")

    def look(self):
        """Finds the name and the picture of a song, so its row looks right before the download starts."""
        while True:
            _, number, thing = self.names.get()
            name = thing.name if isinstance(thing, Playlist) else thing.title
            code = thing.code if isinstance(thing, Playlist) else thing.vid
            kind = "playlist" if isinstance(thing, Playlist) else thing.kind
            if name and thing.cover or number != thing.asking:
                continue
            picture = f"https://i.ytimg.com/vi/{code}/mqdefault.jpg"
            try:
                if not name or kind == "playlist":
                    title, artist, picture = downloader.look_up(kind, code)
                    self.report("name", thing, (title, artist))
                    name = title
                self.report("cover", thing, downloader.get(picture))
            except Exception:  # no internet, or a private video: the download itself will say so
                if not name:
                    self.report("name", thing)
                self.report("cover", thing)

    def read_playlist(self, playlist, go):
        away = False  # not its fault: it can have another go later
        try:
            return self.report("playlist", playlist, downloader.playlist(playlist.code), go)
        except downloader.DownloadError as error:
            problem, away = error, isinstance(error, downloader.Later) and (error.key == "break" or not downloader.online())
        except BROKEN as error:
            problem = downloader.DownloadError("part", str(error))
        except Exception as error:
            problem = downloader.DownloadError("no list", str(error))
        self.report("no playlist", playlist, (problem, away), go)

    def fetch(self, song, cancel):
        """One go at one song."""
        last = [0.0]

        def tell(kind, value=None):
            if kind == "downloading":  # it says this many times a second
                if time.monotonic() - last[0] < 0.1 and value < 1:
                    return
                last[0] = time.monotonic()
            self.report(kind, song, value, cancel)

        began = time.monotonic()
        try:
            tell("saved", downloader.download(song.vid, song.folder, tell, cancel.is_set, song.title))
        except downloader.Cancelled:
            pass
        except downloader.Later as problem:
            took = time.monotonic() - began
            tell("later", (problem, took, problem.key == "offline" and downloader.online()))
        except downloader.DownloadError as problem:
            tell("failed", problem)
        except BROKEN as error:
            tell("failed", downloader.DownloadError("part", str(error)))
        except Exception as error:
            tell("failed", downloader.DownloadError("full" if getattr(error, "errno", 0) == 28 else "odd", f"{type(error).__name__}: {error}"))

    def wait_for_internet(self, hold):
        while self.hold is hold:
            time.sleep(4)
            if downloader.online():
                return self.report("online", hold)


def version_in(address):
    """1.2, if this is the page of a release. A school or a company can send a page of its own, with any number in its address."""
    found = re.search(r"/releases/tag/v(\d[\d.]*)$", address)
    return found and found[1]


def parts(version):
    """1.10 comes after 1.9."""
    return [int(n) for n in re.findall(r"\d{1,9}", str(version))]


def folder_name(folder):
    """Music, or E:\\ for a whole drive. Another folder that's called Music too says where it is: E:\\Music."""
    folder = Path(folder)
    if folder != downloader.MUSIC and folder.name.lower() == downloader.MUSIC.name.lower():
        return str(Path(*folder.parts[-2:]))
    return folder.name or str(folder)


def where(folder):
    """For a folder that can't be found: E:\\Mixtapes says more than Mixtapes. Only the name if that gets too long."""
    return cut(str(folder) if len(str(folder)) <= 50 else folder_name(folder), 50)


def write(file, what):
    """Never leaves half a file behind, also when the power goes. With nothing to write there's no file."""
    try:
        if not what:
            return file.unlink(missing_ok=True)
        new = file.with_name(file.name + ".new")
        with open(new, "w", encoding="utf-8") as f:
            f.write(json.dumps(what)), f.flush(), os.fsync(f.fileno())  # or else its name can be on the disk before what's in it
        os.replace(new, file)
    except OSError:
        pass


def find_uv():
    """The installer puts uv next to the app. A copy run from source uses the system's."""
    name = "uv.exe" if sys.platform == "win32" else "uv"
    ours = HERE.parent / "uv" / name
    return str(ours) if ours.exists() else shutil.which("uv") or str(Path.home() / ".local/bin" / name)


def update_downloader(stamp):
    """YouTube breaks old versions, so refresh yt-dlp once a day. If that doesn't work, it's tried again an hour later.
    Without a stamp something in it was broken: then it's all made new, also when there's no newer version."""
    broken = not stamp.exists()
    try:
        done = subprocess.run(
            [find_uv(), "pip", "install", "-q", "-U", *["--reinstall"] * broken, "--no-cache", "--python", sys.executable, "yt-dlp[default]"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        done = False
    if broken and not done:  # so the next start tries that again
        return
    try:
        stamp.touch()
        if not done:
            os.utime(stamp, (time.time() - 25200,) * 2)
    except OSError:
        pass
