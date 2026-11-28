#!/usr/bin/env python3
"""selftest.py - quick correctness checks (about 10 s).   Run: python selftest.py"""

import random
import sys

from cube import (COLOR_INITIALS, FACE_NAMES, MOVE_NAMES, PHASE2_MOVES, CubieCube,
                  parse_scramble, random_scramble, scramble_to_cube)
from search import NEXT1, TwoPhaseSolver
from tables import load_tables

U, R, F, D, L, B = range(6)
rng = random.Random(2024)
ok = True


def check(name, cond):
    global ok
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    ok &= bool(cond)


def order(seq):
    c = scramble_to_cube(seq)
    x, k = c, 1
    while not x.is_solved():
        x, k = x.multiply(c), k + 1
    return k


def faces(seq):
    f = scramble_to_cube(seq).to_facelets()
    return {n: [f[i * 9 + j] for j in range(9)] for i, n in enumerate(FACE_NAMES)}


print("cube.py")
check("every quarter turn has order 4", all(order(f) == 4 for f in FACE_NAMES))
check("(R U) has order 105, (R U R' U') has order 6", order("R U") == 105 and order("R U R' U'") == 6)
check("R U2 D' B D' has order 1260", order("R U2 D' B D'") == 1260)
d = faces("U"); ok1 = d["F"][:3] == [R] * 3 and d["L"][:3] == [F] * 3 and d["B"][:3] == [L] * 3
d = faces("R"); ok2 = ([d["U"][i] for i in (2, 5, 8)] == [F] * 3 and [d["F"][i] for i in (2, 5, 8)] == [D] * 3
                       and [d["D"][i] for i in (2, 5, 8)] == [B] * 3 and [d["B"][i] for i in (0, 3, 6)] == [U] * 3)
d = faces("F"); ok3 = d["D"][:3] == [R] * 3 and [d["R"][i] for i in (0, 3, 6)] == [U] * 3 and d["U"][6:] == [L] * 3
check("U, R, F turn clockwise like a physical cube", ok1 and ok2 and ok3)
check("scramble parser variants", parse_scramble("R2' U'2 F3 B") == parse_scramble("R2 U2 F' B"))
cubes = [scramble_to_cube(random_scramble(30, rng)) for _ in range(200)]
check("random scrambles stay valid", all(c.verify() == 0 for c in cubes))
check("facelet round trip",
      all(CubieCube.from_facelets("".join(FACE_NAMES[x] for x in c.to_facelets())) == c for c in cubes))

print("tables.py")
T = load_tables(verbose=False)
good = True
for c in cubes:
    m = rng.randrange(18)
    n = c.apply_move(m)
    good &= (T.twist_move[c.twist()][m] == n.twist() and T.flip_move[c.flip()][m] == n.flip()
             and T.slice_move[c.slice_coord()][m] == n.slice_coord())
check("phase-1 move tables match cubie moves", good)
good = True
for _ in range(200):
    c = CubieCube().apply_moves([PHASE2_MOVES[rng.randrange(10)] for _ in range(25)])
    j = rng.randrange(10)
    a, b = c.phase2_coords(), c.apply_move(PHASE2_MOVES[j]).phase2_coords()
    good &= (T.cp_move[a[0]][j], T.ud_move[a[1]][j], T.slice2_move[a[2]][j]) == b
check("phase-2 move tables match cubie moves", good)
check("pruning tables fully populated",
      all(int((T.arrays[n] == 255).sum()) == 0 for n in
          ("prune_flipslice", "prune_twistslice", "prune_fliptwist", "prune_slice_cp", "prune_slice_ud")))

print("search.py")
S = TwoPhaseSolver(T)
good = True
for c in cubes[:5]:
    r = S.solve(c, timeout=1.0)
    good &= r.best is not None and c.apply_moves(r.best.moves).is_solved() and r.best.length <= 30
check("solutions of random 30-move scrambles are valid", good)

# optimality proof vs brute force (BFS over canonical sequences up to depth 4)
key = lambda c: (tuple(c.cp), tuple(c.co), tuple(c.ep), tuple(c.eo))
dist, frontier = {key(CubieCube()): 0}, [(CubieCube(), 6)]
for depth in range(1, 5):
    nxt = []
    for c, last in frontier:
        for m, face in NEXT1[last]:
            n = c.apply_move(m)
            if key(n) not in dist:
                dist[key(n)] = depth
                nxt.append((n, face))
    frontier = nxt
good = True
for _ in range(60):
    c = scramble_to_cube(random_scramble(rng.randrange(0, 6), rng))
    r = S.solve(c, timeout=10)
    good &= r.exhausted and (key(c) not in dist or r.best.length == dist[key(c)])
    good &= key(c) in dist or r.best.length >= 5
check("exhausted searches agree with brute-force optimal length", good)

print("\nALL TESTS PASSED" if ok else "\nSOME TESTS FAILED")
sys.exit(0 if ok else 1)
