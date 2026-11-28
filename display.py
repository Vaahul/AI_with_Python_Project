"""
display.py - terminal net renderer.

                 U U U
                 U U U          Colour initials: W = white  (U face)
                 U U U                           R = red    (R face)
        L L L    F F F    R R R    B B B         G = green  (F face)
        L L L    F F F    R R R    B B B         Y = yellow (D face)
        L L L    F F F    R R R    B B B         O = orange (L face)
                 D D D                           B = blue   (B face)
                 D D D
                 D D D

(in the real output every letter is the *sticker colour*, e.g. W W W for a solved U face).
"""

from __future__ import annotations

import os
import sys
from typing import Sequence

from cube import COLOR_INITIALS, CubieCube

# facelet-block index (face order of CubieCube.to_facelets: U R F D L B)
_U, _R, _F, _D, _L, _B = range(6)

# ANSI background colours per initial (only used when colour output is enabled)
_ANSI_BG = {
    "W": "\x1b[47;30m", "Y": "\x1b[43;30m", "R": "\x1b[41;97m",
    "O": "\x1b[48;5;208;30m", "G": "\x1b[42;30m", "B": "\x1b[44;97m",
}
_RESET = "\x1b[0m"


def color_supported(stream=None) -> bool:
    stream = stream or sys.stdout
    return hasattr(stream, "isatty") and stream.isatty() and "NO_COLOR" not in os.environ


def _row(letters: Sequence[str], color: bool) -> str:
    if color:
        return " ".join(f"{_ANSI_BG[ch]} {ch} {_RESET}" for ch in letters)
    return " ".join(letters)


def render_net(cube: CubieCube, color: bool = False, indent: int = 2) -> str:
    """Return the 6-face unfolded net of `cube` as a multi-line string."""
    stickers = [COLOR_INITIALS[c] for c in cube.to_facelets()]

    def face_row(face: int, r: int) -> str:
        base = face * 9 + r * 3
        return _row(stickers[base:base + 3], color)

    cell = 11 if color else 5                      # printed width of one face row
    pad = " " * indent
    gap = "   "
    lines = []
    for r in range(3):                             # U on top
        lines.append(pad + " " * (cell + len(gap)) + face_row(_U, r))
    for r in range(3):                             # L F R B
        lines.append(pad + gap.join(face_row(f, r) for f in (_L, _F, _R, _B)))
    for r in range(3):                             # D at the bottom
        lines.append(pad + " " * (cell + len(gap)) + face_row(_D, r))
    return "\n".join(lines)


def print_net(cube: CubieCube, color: bool = False) -> None:
    print(render_net(cube, color))
