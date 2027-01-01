"""Checks an installed copy without touching YouTube: python check.py <app folder>"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")


def check(part):
    done = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name(f"{part}.py")), sys.argv[1]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    return part, done.returncode, done.stdout


wrong = []
with ThreadPoolExecutor() as all_at_once:
    for part, code, said in all_at_once.map(check, ("list", "parts", "computer", "window")):
        print(f"--- {part}\n{said}")
        wrong += [part] * bool(code)
print("WRONG: " + ", ".join(wrong) if wrong else "Everything is good.")
sys.exit(bool(wrong))
