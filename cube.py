import random
import re
from math import comb

# faces, corners and edges are numbered like in kociemba's solver
U, R, F, D, L, B = range(6)
FACE_NAMES = "URFDLB"

(URF, UFL, ULB, UBR, DFR, DLF, DBL, DRB) = range(8)
(UR, UF, UL, UB, DR, DF, DL, DB, FR, FL, BL, BR) = range(12)

COLOR_INITIALS = "WRGYOB"

MOVE_NAMES = [f + s for f in FACE_NAMES for s in ("", "2", "'")]

N_MOVES = 18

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

_FACT = [1, 1, 2, 6, 24, 120, 720, 5040, 40320]


def perm_rank(p):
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


def perm_parity(p):
    n = len(p)
    inv = 0
    for i in range(n):
        for j in range(i + 1, n):
            if p[i] > p[j]:
                inv += 1
    return inv & 1


def _fl(spec):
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

VERIFY_MESSAGES = {
    0: "ok",
    1: "not exactly one facelet of each colour / invalid sticker combination",
    2: "not all 12 edges exist exactly once",
    3: "flip error: one edge has to be flipped",
    4: "not all 8 corners exist exactly once",
    5: "twist error: one corner has to be twisted",
    6: "parity error: two corners or two edges have to be exchanged",
}


class CubieCube:
    __slots__ = ("cp", "co", "ep", "eo")

    def __init__(self, cp=None, co=None, ep=None, eo=None):
        self.cp = list(cp) if cp is not None else list(range(8))
        self.co = list(co) if co is not None else [0] * 8
        self.ep = list(ep) if ep is not None else list(range(12))
        self.eo = list(eo) if eo is not None else [0] * 12

    def copy(self):
        return CubieCube(self.cp, self.co, self.ep, self.eo)

    def __eq__(self, other):
        return (isinstance(other, CubieCube) and self.cp == other.cp and
                self.co == other.co and self.ep == other.ep and self.eo == other.eo)

    def is_solved(self):
        return (self.cp == list(range(8)) and self.ep == list(range(12)) and
                not any(self.co) and not any(self.eo))

    def multiply(self, b):
        bcp, bep = b.cp, b.ep
        return CubieCube(
            [self.cp[bcp[i]] for i in range(8)],
            [(self.co[bcp[i]] + b.co[i]) % 3 for i in range(8)],
            [self.ep[bep[i]] for i in range(12)],
            [(self.eo[bep[i]] + b.eo[i]) % 2 for i in range(12)],
        )

    def apply_move(self, m):
        return self.multiply(MOVES[m])

    def apply_moves(self, moves):
        c = self
        for m in moves:
            c = c.multiply(MOVES[m])
        return c

    def twist(self):
        t = 0
        for i in range(7):
            t = 3 * t + self.co[i]
        return t

    def flip(self):
        t = 0
        for i in range(11):
            t = 2 * t + self.eo[i]
        return t

    def slice_coord(self):
        rank = 0
        k = 0
        for pos in range(12):
            if self.ep[pos] >= 8:
                k += 1
                rank += comb(pos, k)
        return 494 - rank

    def phase2_coords(self):
        return (perm_rank(self.cp),
                perm_rank(self.ep[:8]),
                perm_rank([e - 8 for e in self.ep[8:]]))

    def verify(self):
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

    def to_facelets(self):
        f = [0] * 54
        for face in range(6):
            for i in range(9):
                f[face * 9 + i] = face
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
    def from_facelets(s):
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


def _build_moves():
    moves = []
    for face in range(6):
        base = CubieCube(**_BASE_MOVES[face])
        half = base.multiply(base)
        inv = half.multiply(base)
        moves.extend([base, half, inv])
    return moves


MOVES = _build_moves()
MOVE_CP = [tuple(m.cp) for m in MOVES]
MOVE_EP = [tuple(m.ep) for m in MOVES]
MOVE_CO = [tuple(m.co) for m in MOVES]
MOVE_EO = [tuple(m.eo) for m in MOVES]

PHASE2_MOVES = (0, 1, 2, 9, 10, 11, 4, 7, 13, 16)


_TOKEN = re.compile(r"([URFDLB])(2'|'2|2|3|'|\u2019)?")
_SUFFIX_K = {None: 0, "2": 1, "2'": 1, "'2": 1, "3": 2, "'": 2, "\u2019": 2}


def parse_scramble(text):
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


def scramble_to_cube(text):
    return CubieCube().apply_moves(parse_scramble(text))


def moves_to_string(moves):
    return " ".join(MOVE_NAMES[m] for m in moves)


def random_scramble(length=25, rng=None):
    rng = rng or random
    seq, last = [], -1
    while len(seq) < length:
        face = rng.randrange(6)
        if face == last or (last >= 0 and face % 3 == last % 3 and face < last):
            continue
        seq.append(3 * face + rng.randrange(3))
        last = face
    return moves_to_string(seq)
