"""Record the README demo (docs/demo/lisa-demo.gif) from a real `lisa` session.

Drives the installed `lisa` command in a pseudo-terminal, replays the screen with pyte
and draws each frame with Pillow. No network, no account. It never answers a PHQ-9, so
the demo shows no self-harm content. Run from the repository root:

    pip install pyte pillow pexpect
    pip install -e .
    python docs/demo/record_demo.py            # writes docs/demo/lisa-demo.gif

The session below is the single source of truth for what the GIF shows.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pexpect
import pyte
from PIL import Image, ImageDraw, ImageFont

COLS, ROWS = 110, 44
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
    "/Library/Fonts/Menlo.ttc",
]
BG, FG, DIM, CURSOR = (22, 24, 29), (220, 223, 228), (120, 128, 140), (230, 230, 230)
OUT = Path(__file__).with_name("lisa-demo.gif")

# (command, [(text to type, pause after typing in seconds), ...], final pause)
SESSION = [
    (
        "lisa chat",
        [
            ("I have been tired and stressed at work lately.", 1.2),
            ("I keep worrying about my deadlines.", 1.2),
            ("good-bye", 0.6),
        ],
        1.5,
    ),
    (
        "lisa checkin --measure gad7",
        [(a, 0.5) for a in ["1", "1", "2", "1", "0", "1", "1", "1"]],
        4.0,
    ),
]


class Term:
    def __init__(self) -> None:
        self.screen = pyte.Screen(COLS, ROWS)
        self.stream = pyte.Stream(self.screen)
        self.frames: list[tuple[list[str], tuple[int, int], float]] = []

    def feed(self, text: str) -> None:
        self.stream.feed(text.replace("\r\n", "\n").replace("\n", "\r\n"))

    def snap(self, seconds: float) -> None:
        self.frames.append(
            (list(self.screen.display), (self.screen.cursor.x, self.screen.cursor.y), seconds)
        )


def drain(child: pexpect.spawn, term: Term, wait: float = 0.15) -> None:
    while True:
        try:
            term.feed(child.read_nonblocking(65536, timeout=wait).decode("utf-8", "replace"))
        except (pexpect.TIMEOUT, pexpect.EOF):
            return


def type_text(child: pexpect.spawn, term: Term, text: str, per_char: float = 0.045) -> None:
    for ch in text:
        child.send(ch)
        drain(child, term, 0.02)
        term.snap(per_char)


def record() -> Term:
    term = Term()
    home = tempfile.mkdtemp(prefix="lisa-demo-")
    env = {
        "HOME": home,
        "PATH": os.environ["PATH"],
        "TERM": "dumb",
        "NO_COLOR": "1",
        "COLUMNS": str(COLS),
        "LINES": str(ROWS),
        "LC_ALL": "C.UTF-8",
    }
    for command, inputs, final_pause in SESSION:
        term.feed("\x1b[2J\x1b[H")
        term.feed("$ ")
        term.snap(0.6)
        for ch in command:
            term.feed(ch)
            term.snap(0.05)
        term.snap(0.4)
        term.feed("\n")
        child = pexpect.spawn(
            sys.executable,
            ["-m", "lisa_companion", *command.split()[1:]],
            env=env,
            dimensions=(ROWS, COLS),
            echo=True,
        )
        drain(child, term, 0.8)
        term.snap(2.5)  # time to read the disclaimer
        for text, pause in inputs:
            type_text(child, term, text)
            child.send("\r")
            drain(child, term, 0.6)
            term.snap(pause)
        drain(child, term, 1.0)
        term.snap(final_pause)
        child.close()
    return term


def render(term: Term) -> None:
    font_path = next(p for p in FONT_CANDIDATES if Path(p).exists())
    font = ImageFont.truetype(font_path, 15)
    cw = round(font.getlength("M"))
    ch = 21
    pad = 12
    size = (COLS * cw + 2 * pad, ROWS * ch + 2 * pad)
    images, durations = [], []
    for lines, (cx, cy), seconds in term.frames:
        img = Image.new("RGB", size, BG)
        draw = ImageDraw.Draw(img)
        for y, line in enumerate(lines):
            draw.text((pad, pad + y * ch), line.rstrip(), font=font, fill=FG)
        draw.rectangle(
            [pad + cx * cw, pad + cy * ch + 2, pad + (cx + 1) * cw, pad + (cy + 1) * ch - 2],
            fill=CURSOR,
        )
        images.append(img.convert("P", palette=Image.Palette.ADAPTIVE, colors=8))
        durations.append(int(seconds * 1000))
    # Merge identical neighbours so the file stays small.
    merged: list[tuple[Image.Image, int]] = []
    for img, d in zip(images, durations, strict=True):
        if merged and merged[-1][0].tobytes() == img.tobytes():
            merged[-1] = (merged[-1][0], merged[-1][1] + d)
        else:
            merged.append((img, d))
    merged[0][0].save(
        OUT,
        save_all=True,
        append_images=[m[0] for m in merged[1:]],
        duration=[m[1] for m in merged],
        loop=0,
        optimize=True,
    )
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB, {len(merged)} frames)")


if __name__ == "__main__":
    t0 = time.time()
    render(record())
    print(f"{time.time() - t0:.0f}s")
