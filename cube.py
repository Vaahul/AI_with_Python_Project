"""
cube.py - cubie-level and coordinate-level representation of a 3x3x3 Rubik's Cube.

Conventions (identical to Herbert Kociemba's reference implementation)
---------------------------------------------------------------------
Faces      : U=0, R=1, F=2, D=3, L=4, B=5
Corners    : URF, UFL, ULB, UBR, DFR, DLF, DBL, DRB            (0..7)
Edges      : UR, UF, UL, UB, DR, DF, DL, DB, FR, FL, BL, BR    (0..11)
Facelets   : 54 stickers, order U1..U9 R1..R9 F1..F9 D1..D9 L1..L9 B1..B9
Move index : 3 * face + k   with k = 0 (clockwise), 1 (half turn), 2 (counter-clockwise)
             -> U U2 U' R R2 R' F F2 F' D D2 D' L L2 L' B B2 B'
             (this is the *internal* order; MOVE_NAMES lists the names in it)

A cubie cube is four arrays:
    cp[i] : which corner cubie sits at corner position i
    co[i] : twist (0,1,2) of the corner at position i
    ep[i] : which edge cubie sits at edge position i
    eo[i] : flip  (0,1)   of the edge at position i

Coordinates (all 0 for the solved cube)
---------------------------------------
    twist   0..2186     orientation of the 8 corners (3^7)
    flip    0..2047     orientation of the 12 edges  (2^11)
    slice   0..494      WHERE the four UD-slice edges (FR,FL,BL,BR) are (C(12,4))
    --- phase 2 only (valid once the cube is in G1 = <U,D,R2,L2,F2,B2>) ---
    cperm   0..40319    permutation of the 8 corners
    udperm  0..40319    permutation of the 8 U/D-layer edges
    sperm   0..23       permutation of the 4 slice edges
"""

from __future__ import annotations

import random
import re
from math import comb

# --------------------------------------------------------------------------- #
# Symbolic constants
# --------------------------------------------------------------------------- #
U, R, F, D, L, B = range(6)
FACE_NAMES = "URFDLB"

(URF, UFL, ULB, UBR, DFR, DLF, DBL, DRB) = range(8)
(UR, UF, UL, UB, DR, DF, DL, DB, FR, FL, BL, BR) = range(12)

# Sticker colours of the six faces, in face order U R F D L B.
COLOR_INITIALS = "WRGYOB"          # White Red Green Yellow Orange Blue

MOVE_NAMES = [f + s for f in FACE_NAMES for s in ("", "2", "'")]
# NOTE: index 3*f+1 is the half turn "X2", index 3*f+2 is the inverse "X'".

N_MOVES = 18

# --------------------------------------------------------------------------- #
# The six basic clockwise quarter turns
# --------------------------------------------------------------------------- #
_BASE_MOVES = {
    U: dict(cp=(UBR, URF, UFL, ULB, DFR, DLF, DBL, DRB), co=(0,) * 8,
            ep=(UB, UR, UF, UL, DR, DF, DL, DB, FR, FL, BL, BR), eo=(0,) * 12),
    R: dict(cp=(DFR, UFL, ULB, URF, DRB, DLF, DBL, UBR), co=(2, 0, 0, 1, 1, 0, 0, 2),
            ep=(FR, UF, UL, UB, BR, DF, DL, DB, DR, FL, BL, UR), eo=(0,) * 12),
    F: dict(cp=(UFL, DLF, ULB, UBR, URF, DFR, DBL, DRB), co=(1, 2, 0, 0, 2, 1, 0, 0),
            ep=(UR, FL, UL, UB, DR, FR, DL, DB, UF, DF, BL, BR),
            eo=(0, 1, 0, 0, 0, 1, 0, 0, 1, 1, 0, 0)),
    D: dict(cp=(URF, UFL, ULB, UBR, DLF, DBL, DRB, DFR), co=(0,) * 8,
            ep=(UR, UF, UL, UB, DF, DL, DB, DR, FR, FL, BL, BR), eo=(0,) * 12),
    L: dict(cp=(URF, ULB, DBL, UBR, DFR, UFL, DLF, DRB), co=(0, 1, 2, 0, 0, 2, 1, 0),
            ep=(UR, UF, BL, UB, DR, DF, FL, DB, FR, UL, DL, BR), eo=(0,) * 12),
    B: dict(cp=(URF, UFL, UBR, DRB, DFR, DLF, ULB, DBL), co=(0, 0, 1, 2, 0, 0, 2, 1),
            ep=(UR, UF, UL, BR, DR, DF, DL, BL, FR, FL, UB, DB),
            eo=(0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 1)),
}

# --------------------------------------------------------------------------- #
# Permutation helpers (Lehmer code, lexicographic rank, identity -> 0)
# --------------------------------------------------------------------------- #
_FACT = [1, 1, 2, 6, 24, 120, 720, 5040, 40320]


def perm_rank(p) -> int:
    """Lexicographic rank of a permutation of 0..n-1 (identity -> 0)."""
    n = len(p)
    rank = 0
    for i in range(n - 1):
        pi = p[i]
        c = 0
        for j in range(i + 1, n):
            if p[j] < pi:
                c += 1
        rank += c * _FACT[n - 1 - i]
    return rank


def perm_parity(p) -> int:
    """0 for an even permutation, 1 for an odd one."""
    n = len(p)
    inv = 0
    for i in range(n):
        for j in range(i + 1, n):
            if p[i] > p[j]:
                inv += 1
    return inv & 1


# --------------------------------------------------------------------------- #
# Facelet <-> cubie tables
# --------------------------------------------------------------------------- #
def _fl(spec: str):
    """'U9 R1 F3' -> (8, 9, 20)  (face * 9 + (n - 1))."""
    return tuple(FACE_NAMES.index(tok[0]) * 9 + int(tok[1]) - 1 for tok in spec.split())


CORNER_FACELET = tuple(_fl(s) for s in (
    "U9 R1 F3", "U7 F1 L3", "U1 L1 B3", "U3 B1 R3",
    "D3 F9 R7", "D1 L9 F7", "D7 B9 L7", "D9 R9 B7"))
CORNER_COLOR = ((U, R, F), (U, F, L), (U, L, B), (U, B, R),
                (D, F, R), (D, L, F), (D, B, L), (D, R, B))
EDGE_FACELET = tuple(_fl(s) for s in (
    "U6 R2", "U8 F2", "U4 L2", "U2 B2", "D6 R8", "D2 F8",
    "D4 L8", "D8 B8", "F6 R4", "F4 L6", "B6 L4", "B4 R6"))
EDGE_COLOR = ((U, R), (U, F), (U, L), (U, B), (D, R), (D, F),
              (D, L), (D, B), (F, R), (F, L), (B, L), (B, R))

# Error codes returned by CubieCube.verify()
VERIFY_MESSAGES = {
    0: "ok",
    1: "not exactly one facelet of each colour / invalid sticker combination",
    2: "not all 12 edges exist exactly once",
    3: "flip error: one edge has to be flipped",
    4: "not all 8 corners exist exactly once",
    5: "twist error: one corner has to be twisted",
    6: "parity error: two corners or two edges have to be exchanged",
}


# --------------------------------------------------------------------------- #
# CubieCube
# --------------------------------------------------------------------------- #
class CubieCube:
    __slots__ = ("cp", "co", "ep", "eo")

    def __init__(self, cp=None, co=None, ep=None, eo=None):
        self.cp = list(cp) if cp is not None else list(range(8))
        self.co = list(co) if co is not None else [0] * 8
        self.ep = list(ep) if ep is not None else list(range(12))
        self.eo = list(eo) if eo is not None else [0] * 12

    # ------------------------------------------------------------------ basics
    def copy(self) -> "CubieCube":
        return CubieCube(self.cp, self.co, self.ep, self.eo)

    def __eq__(self, other):
        return (isinstance(other, CubieCube) and self.cp == other.cp and
                self.co == other.co and self.ep == other.ep and self.eo == other.eo)

    def is_solved(self) -> bool:
        return (self.cp == list(range(8)) and self.ep == list(range(12)) and
                not any(self.co) and not any(self.eo))

    def multiply(self, b: "CubieCube") -> "CubieCube":
        """Return the cube obtained by applying `self` first, then `b`."""
        bcp, bep = b.cp, b.ep
        return CubieCube(
            [self.cp[bcp[i]] for i in range(8)],
            [(self.co[bcp[i]] + b.co[i]) % 3 for i in range(8)],
            [self.ep[bep[i]] for i in range(12)],
            [(self.eo[bep[i]] + b.eo[i]) % 2 for i in range(12)],
        )

    def apply_move(self, m: int) -> "CubieCube":
        """Return a new cube with move index `m` (0..17) applied."""
        return self.multiply(MOVES[m])

    def apply_moves(self, moves) -> "CubieCube":
        c = self
        for m in moves:
            c = c.multiply(MOVES[m])
        return c

    # ------------------------------------------------------- phase-1 coordinates
    def twist(self) -> int:
        t = 0
        for i in range(7):
            t = 3 * t + self.co[i]
        return t

    def flip(self) -> int:
        t = 0
        for i in range(11):
            t = 2 * t + self.eo[i]
        return t

    def slice_coord(self) -> int:
        """Position of the 4 UD-slice edges among the 12 edge slots (0..494, solved = 0)."""
        rank = 0
        k = 0
        for pos in range(12):
            if self.ep[pos] >= 8:          # FR, FL, BL, BR
                k += 1
                rank += comb(pos, k)
        return 494 - rank

    # ------------------------------------------------------- phase-2 coordinates
    def phase2_coords(self):
        """(cperm, udperm, sperm); only meaningful when the cube is in G1."""
        return (perm_rank(self.cp),
                perm_rank(self.ep[:8]),
                perm_rank([e - 8 for e in self.ep[8:]]))

    # ------------------------------------------------------------- validation
    def verify(self) -> int:
        """0 if this is a reachable cube state, otherwise one of VERIFY_MESSAGES."""
        if sorted(self.ep) != list(range(12)):
            return 2
        if sum(self.eo) % 2:
            return 3
        if sorted(self.cp) != list(range(8)):
            return 4
        if sum(self.co) % 3:
            return 5
        if perm_parity(self.ep) != perm_parity(self.cp):
            return 6
        return 0

    # ---------------------------------------------------------------- facelets
    def to_facelets(self) -> list:
        """54 face indices (0..5 = U R F D L B colour) in facelet order."""
        f = [0] * 54
        for face in range(6):
            for i in range(9):
                f[face * 9 + i] = face          # centres + default
        for i in range(8):
            j, ori = self.cp[i], self.co[i]
            for n in range(3):
                f[CORNER_FACELET[i][(n + ori) % 3]] = CORNER_COLOR[j][n]
        for i in range(12):
            j, ori = self.ep[i], self.eo[i]
            for n in range(2):
                f[EDGE_FACELET[i][(n + ori) % 2]] = EDGE_COLOR[j][n]
        return f

    @staticmethod
    def from_facelets(s: str) -> "CubieCube":
        """
        Build a cube from a 54-character facelet string in Kociemba order
        (U1..U9 R1..R9 F1..F9 D1..D9 L1..L9 B1..B9) using the letters URFDLB
        (each letter names the face whose centre has that colour).
        Raises ValueError if the sticker pattern is impossible.
        """
        s = s.strip().upper()
        if len(s) != 54 or any(ch not in FACE_NAMES for ch in s):
            raise ValueError("facelet string must be 54 characters from 'URFDLB'")
        f = [FACE_NAMES.index(ch) for ch in s]
        if any(f.count(c) != 9 for c in range(6)):
            raise ValueError(VERIFY_MESSAGES[1])
        cc = CubieCube()
        for i in range(8):
            for ori in range(3):
                if f[CORNER_FACELET[i][ori]] in (U, D):
                    break
            c1 = f[CORNER_FACELET[i][(ori + 1) % 3]]
            c2 = f[CORNER_FACELET[i][(ori + 2) % 3]]
            for j in range(8):
                if c1 == CORNER_COLOR[j][1] and c2 == CORNER_COLOR[j][2]:
                    cc.cp[i], cc.co[i] = j, ori
                    break
            else:
                raise ValueError(VERIFY_MESSAGES[1])
        for i in range(12):
            for j in range(12):
                a, b = f[EDGE_FACELET[i][0]], f[EDGE_FACELET[i][1]]
                if (a, b) == EDGE_COLOR[j]:
                    cc.ep[i], cc.eo[i] = j, 0
                    break
                if (b, a) == EDGE_COLOR[j]:
                    cc.ep[i], cc.eo[i] = j, 1
                    break
            else:
                raise ValueError(VERIFY_MESSAGES[1])
        err = cc.verify()
        if err:
            raise ValueError(VERIFY_MESSAGES[err])
        return cc


# --------------------------------------------------------------------------- #
# The 18 move cubes
# --------------------------------------------------------------------------- #
def _build_moves():
    moves = []
    for face in range(6):
        base = CubieCube(**_BASE_MOVES[face])
        half = base.multiply(base)
        inv = half.multiply(base)
        moves.extend([base, half, inv])
    return moves


MOVES = _build_moves()                       # list[CubieCube], index = 3*face + k
MOVE_CP = [tuple(m.cp) for m in MOVES]       # plain tuples for the hot path
MOVE_EP = [tuple(m.ep) for m in MOVES]
MOVE_CO = [tuple(m.co) for m in MOVES]
MOVE_EO = [tuple(m.eo) for m in MOVES]

# Moves that stay inside G1 = <U, D, R2, L2, F2, B2>, in the order used by phase 2:
#   U U2 U' D D2 D' R2 F2 L2 B2
PHASE2_MOVES = (0, 1, 2, 9, 10, 11, 4, 7, 13, 16)


# --------------------------------------------------------------------------- #
# Scramble parser
# --------------------------------------------------------------------------- #
_TOKEN = re.compile(r"([URFDLB])(2'|'2|2|3|'|\u2019)?")
_SUFFIX_K = {None: 0, "2": 1, "2'": 1, "'2": 1, "3": 2, "'": 2, "\u2019": 2}


def parse_scramble(text: str) -> list:
    """
    Parse e.g. "R U R' U' F2 D" into a list of move indices (0..17).
    Accepts whitespace-free input ("RUR'U'"), "R2'" / "R'2" / "R3" variants and
    the typographic apostrophe.  Raises ValueError on anything else.
    """
    text = text.strip()
    pos = 0
    out = []
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        m = _TOKEN.match(text, pos)
        if not m:
            raise ValueError(f"cannot parse scramble at position {pos + 1}: {text[pos:pos + 6]!r}")
        out.append(3 * FACE_NAMES.index(m.group(1)) + _SUFFIX_K[m.group(2)])
        pos = m.end()
    return out


def scramble_to_cube(text: str) -> CubieCube:
    return CubieCube().apply_moves(parse_scramble(text))


def moves_to_string(moves) -> str:
    return " ".join(MOVE_NAMES[m] for m in moves)


def random_scramble(length: int = 25, rng: random.Random | None = None) -> str:
    """A random-move scramble with no trivially redundant consecutive moves."""
    rng = rng or random
    seq, last = [], -1
    while len(seq) < length:
        face = rng.randrange(6)
        if face == last or (last >= 0 and face % 3 == last % 3 and face < last):
            continue
        seq.append(3 * face + rng.randrange(3))
        last = face
    return moves_to_string(seq)
