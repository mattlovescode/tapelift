"""Clicks through a setup window on a spare PC, and takes a picture of every page: python watch.py <app name>"""
import ctypes
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

ctypes.windll.shcore.SetProcessDpiAwareness(2)
user32, name = ctypes.windll.user32, sys.argv[1]
user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


def text(window):
    out = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(window, out, 300)
    return out.value


def windows(parent=None):
    found = []
    each = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(lambda h, _: found.append(h) or True)
    user32.EnumChildWindows(parent, each, 0) if parent else user32.EnumWindows(each, 0)
    return [h for h in found if user32.IsWindowVisible(h)]


def spot(window):
    r = wintypes.RECT()
    user32.GetWindowRect(window, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


pages, start, last = [], time.time(), 0
end = start + 400
while time.time() < end:
    time.sleep(0.4)
    setup = next((h for h in windows() if (text(h).startswith("Setup") or text(h).endswith("Setup")) and spot(h)[2] - spot(h)[0] > 100), None)  # the setup also has an empty window
    if not setup:
        if pages:
            break
        continue
    page = [t for t in (text(h).strip() for h in windows(setup)) if t and t != text(setup)]
    new = not pages or pages[-1] != page
    if new:
        pages.append(page)
        print(f"{text(setup)}: {' | '.join(page)}", flush=True)
        time.sleep(0.6)  # it needs a moment to draw
    if new or time.time() - last > 4:
        last = time.time()
        ImageGrab.grab(spot(setup)).save(f"page{len(pages)}-{int(last - start)}s.png")
    for h in windows(setup):
        if text(h).replace("&", "") in ("Next >", "Next", "Install", "Finish") and user32.IsWindowEnabled(h):
            user32.PostMessageW(h, 0xF5, 0, 0)  # click
            break
opened = False
for _ in range(60):  # the last page opens the app
    if any(text(h) == name for h in windows()):
        opened = True
        break
    time.sleep(0.5)
time.sleep(2)
ImageGrab.grab().save("page-last.png")
print("opened by the setup:", opened)
sys.exit(not (pages and opened))
