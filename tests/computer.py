"""Checks what's different on Windows, Mac and Linux, with the real thing: python computer.py <app folder>"""
import ctypes
import faulthandler
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

faulthandler.dump_traceback_later(150, exit=True)
if sys.argv[1] in ("second", "waiting"):  # started by this check itself
    sys.path.insert(0, sys.argv[2])
    import system
    from PySide6.QtCore import QCoreApplication, QTimer
    app = QCoreApplication([])
    print("here", flush=True)
    only = system.OnlyOne("tapelift-check")
    print("first" if only.first else "not first", flush=True)
    if sys.argv[1] == "waiting" and only.first:
        QTimer.singleShot(4000, app.quit), app.exec()
    sys.exit(0 if not only.first else 5)

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import look
import system
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QWidget

app = look.make_app()


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(what, seconds=10):
    end = time.time() + seconds
    while not what():
        assert time.time() < end, "waited too long"
        wait(20)


less, bigger, contrast = system.wishes()
assert isinstance(less, bool) and 1 <= bigger <= 2.25 and isinstance(contrast, bool)
print("less motion, bigger text, more contrast:", less, bigger, contrast)
if not system.WINDOWS and not system.MAC:  # with GNOME's big letters, less motion and high contrast, and with a gsettings that says nonsense
    with tempfile.TemporaryDirectory() as tmp:
        path, pretend = os.environ["PATH"], Path(tmp) / "gsettings"
        pretend.write_text('#!/bin/sh\ncase $3 in text-scaling-factor) echo 1.25;; enable-animations) echo false;; *) echo true;; esac\n')
        pretend.chmod(0o755)
        os.environ["PATH"] = f"{tmp}:{path}"
        assert system.wishes() == (True, 1.25 if app.platformName() == "wayland" else 1.0, True), system.wishes()  # X11 makes everything bigger by itself
        pretend.write_text("#!/bin/sh\necho No such schema\n")
        assert system.wishes() == (False, 1.0, False), system.wishes()
        os.environ["PATH"] = path

# the list keeps the computer awake, and lets go again, also where there's nothing to do that with
def locks():  # what keeps a Mac awake
    return subprocess.run(["pmset", "-g", "assertions"], capture_output=True, text=True).stdout


system.stay_awake(True), system.stay_awake(True), wait(300)
if system.MAC:
    assert "Songs are downloading" in locks(), locks()
elif not system.WINDOWS and system.awake is not True:
    print("kept awake by", system.awake.args[0], "" if system.awake.poll() is None else f"(ended with {system.awake.returncode})")
system.stay_awake(False)
assert not system.awake
if system.MAC:
    wait(300)
    assert "Songs are downloading" not in locks(), locks()
    system.stay_awake(True), system.stay_awake(False)  # and once more
path, calls = os.environ["PATH"], []
if not system.WINDOWS:
    os.environ["PATH"] = "/nowhere"
    system.stay_awake(True), system.stay_awake(False)
    assert not system.awake
    system.no_player = lambda: calls.append(1)
    system.play(Path("/nowhere/song.mp3")), system.show(Path("/nowhere")), system.show(Path(sys.executable))
    until(lambda: calls)
    os.environ["PATH"] = path

# a copied song
if not system.WINDOWS and not system.MAC:
    kinds = []
    system.clipboard = lambda: type("Board", (), {"setMimeData": lambda self, data: kinds.append((data.formats(), bytes(data.data("x-special/gnome-copied-files"))))})()
    system.copy_file(Path("/tmp/Cold Pizza, Warm Heart.mp3"))
    assert set(kinds[0][0]) == {"text/uri-list", "x-special/gnome-copied-files", "x-special/mate-copied-files"} and kinds[0][1] == b"copy\nfile:///tmp/Cold%20Pizza,%20Warm%20Heart.mp3", kinds

# one Tapelift at a time: a second one brings the first to the front and ends
one, came = system.OnlyOne("tapelift-check"), []
assert one.first
one.window = QWidget()
one.come = lambda token="": came.append(token)
with tempfile.TemporaryDirectory() as tmp:
    began, second = time.time(), subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "second", sys.path[0]], cwd=tmp)
    until(lambda: second.poll() is not None, 20)
    until(lambda: came)
    assert second.returncode == 0, second.returncode
    print(f"the second one was gone after {time.time() - began:.1f} s")
    if system.WINDOWS:  # the first one is just closing when somebody clicks twice: one of the two opens, at once, and the other one brings it forward
        one.server.close()
        two = [subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "waiting", sys.path[0]], cwd=tmp, stdout=subprocess.PIPE, text=True) for _ in range(2)]
        for other in two:
            other.stdout.readline()
        time.sleep(0.4)
        ctypes.windll.kernel32.CloseHandle(one.mutex)
        began = time.time()
        said, took = sorted(other.stdout.readline().strip() for other in two), time.time() - began
        for other in two:
            other.wait(10)
        assert said == ["first", "not first"] and took < 3, (said, took)
        print(f"and one of two that waited was the first after {took:.1f} s")
print("this computer: all good")
sys.stdout.flush()
os._exit(0)
