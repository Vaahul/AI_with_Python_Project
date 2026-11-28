import os
import sys

from cube import COLOR_INITIALS

_U, _R, _F, _D, _L, _B = range(6)

_ANSI_BG = {
    "W": "\x1b[47;30m", "Y": "\x1b[43;30m", "R": "\x1b[41;97m",
    "O": "\x1b[48;5;208;30m", "G": "\x1b[42;30m", "B": "\x1b[44;97m",
}
_RESET = "\x1b[0m"


def color_supported(stream=None):
    stream = stream or sys.stdout
    return hasattr(stream, "isatty") and stream.isatty() and "NO_COLOR" not in os.environ


def _row(letters, color):
    if color:
        return " ".join(f"{_ANSI_BG[ch]} {ch} {_RESET}" for ch in letters)
    return " ".join(letters)


def render_net(cube, color=False, indent=2):
    stickers = [COLOR_INITIALS[c] for c in cube.to_facelets()]

    def face_row(face, r):
        base = face * 9 + r * 3
        return _row(stickers[base:base + 3], color)

    cell = 11 if color else 5
    pad = " " * indent
    gap = "   "
    lines = []
    for r in range(3):
        lines.append(pad + " " * (cell + len(gap)) + face_row(_U, r))
    for r in range(3):
        lines.append(pad + gap.join(face_row(f, r) for f in (_L, _F, _R, _B)))
    for r in range(3):
        lines.append(pad + " " * (cell + len(gap)) + face_row(_D, r))
    return "\n".join(lines)


def print_net(cube, color=False):
    print(render_net(cube, color))
