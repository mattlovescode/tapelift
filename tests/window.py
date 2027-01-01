"""Checks the window with a pretend YouTube, and takes pictures of it: python window.py <app folder>"""
import faulthandler
import os
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

faulthandler.dump_traceback_later(100, exit=True)
APP = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(APP), str(Path(__file__).resolve().parent)]

import fake
import look
import songs as engine
import system
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

wrong = []
sys.excepthook = lambda *e: (wrong.append(e), sys.__excepthook__(*e))
qt = look.make_app()
print("platform:", qt.platformName(), "scale:", qt.primaryScreen().devicePixelRatio(), "wishes:", system.wishes())
app = SourceFileLoader("tapelift_app", str(APP / "app.pyw")).load_module()
s = fake.make(live=True, speed=6)
w = app.Window(s)
w.show()
fake.wait(600)
assert w.isVisible() and (w.windowHandle().isExposed() or "CI" not in os.environ), "no window"
w.paste("https://youtu.be/song0000001 https://youtu.be/song0000002 https://youtu.be/song0000007")
ends = []
s.finished.connect(ends.append)
for _ in range(200):
    fake.wait(50)
    if ends:
        break
assert [x.state for x in s.songs] == ["saved", "saved", "failed"], [x.state for x in s.songs]
w.grab().save(f"window-{qt.platformName()}.png")


class Specimen(QWidget):
    def paintEvent(self, _):
        p, C = QPainter(self), look.C
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), C["shell"])
        look.one_line(p, QRectF(20, 10, 600, 44), "Paste a YouTube link", look.font(28, wide=True), C["ink"])
        y = 60
        for size in 12, 13, 14, 16, 20:
            for i, weight in enumerate((500, 600, 700)):
                look.one_line(p, QRectF(20 + i * 210, y, 200, size + 10), f"Night Bus Home {size} {weight}", look.font(size, weight), C["ink"])
            y += size + 12
        look.one_line(p, QRectF(20, y, 600, 22), "31% 40% 11:11 12 of 150 done, tabular digits", look.font(13, digits=True), C["faded"])
        y += 30
        for name in [n[0] for n in fake.HARD]:
            look.card(p, self, QRectF(20, y, 620, 40), 8, C["paper"], C["rule"])
            look.one_line(p, QRectF(100, y, 530, 40), name, look.font(14, 600), C["ink"])
            p.drawPixmap(26, int(y + 2), look.cover(fake.cover(int(y) % 12), 64, 36, 4, self.devicePixelRatioF()))
            y += 48


for theme in Qt.ColorScheme.Light, Qt.ColorScheme.Dark:
    qt.styleHints().setColorScheme(theme)
    x = Specimen()
    x.resize(660, 640), x.show()
    fake.wait(300)
    x.grab().save(f"letters-{theme.name}-{qt.platformName()}.png")
    x.close()
if system.MAC:
    w.raise_(), w.activateWindow(), fake.wait(800)
    subprocess.run(["screencapture", "-x", "screen.png"])
assert not wrong, wrong
print("the window: all good")
sys.stdout.flush()
os._exit(0)
