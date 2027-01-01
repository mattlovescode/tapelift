"""Checks an installed copy without touching YouTube: python check.py <app folder>"""
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
wrong = [part for part in ("list", "parts", "window") if subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name(f"{part}.py")), sys.argv[1]]).returncode]
print("WRONG: " + ", ".join(wrong) if wrong else "Everything is good.")
sys.exit(bool(wrong))
