"""Tapelift: paste YouTube links, get MP3s. This starts it: one window at a time, where it was last time."""
import os
import sys
from pathlib import Path

import downloader
import look
import system
from songs import Songs
from window import Window


def main():
    app = look.make_app()
    only = system.OnlyOne()
    if not only.first:  # it's open already, and its window comes to the front
        return
    songs = Songs(Path(sys.prefix) / "tapelift.json")
    only.window = window = Window(songs)
    window.open_up()
    app.exec()
    songs.leave()
    only.server.close()  # started again by now, it has to wait for this one and not wave at it
    app.shutdown()
    downloader.saving.acquire(timeout=20)  # a song that's just being put in its folder gets there whole
    os._exit(0)  # at once, also when a song is still on its way in another thread


if __name__ == "__main__":
    main()
