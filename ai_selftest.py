#!/usr/bin/env python3
"""
ai_selftest.py - correctness checks for the course algorithms in ai_solvers.py.

    python ai_selftest.py          (about 30-60 s)

Checks:
  * the tuple state transition agrees with the cubie-level cube model
  * the heuristic never over-estimates (admissibility), checked against optimal lengths
  * BFS, iterative deepening and A* return solutions of identical (optimal) length
  * every solution returned by any algorithm really solves the cube
  * the depth limit of an exhaustive search is respected
"""

import random
import sys
import time

from ai_solvers import (ALGORITHMS, EXHAUSTED, SOLVED, apply_move, bfs, heuristic, ids,
                        run_algorithm, state_of)
from ai_solvers import _Ctx as Ctx
from cube import CubieCube, random_scramble, scramble_to_cube
from tables import load_tables

FAILS = []


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    t0 = time.perf_counter()
    print("loading tables ...")
    T = load_tables(verbose=False)
    rng = random.Random(42)

    print("state transitions")
    ok = True
    for _ in range(200):
        c = scramble_to_cube(random_scramble(rng.randint(1, 20), rng=rng))
        st = state_of(c)
        for _ in range(4):
            m = rng.randrange(18)
            c = c.apply_move(m)
            st = apply_move(st, m)
            if state_of(c) != st:
                ok = False
    check("apply_move on tuples matches CubieCube.apply_move", ok)
    check("solved tuple is the solved cube", state_of(CubieCube()) == SOLVED)
    check("heuristic(solved) == 0", heuristic(SOLVED, T) == 0)

    print("optimal algorithms agree and heuristic is admissible")
    agree = True
    admiss = True
    details = []
    for d in (1, 2, 3, 4):
        for _ in range(3):
            scr = random_scramble(d, rng=rng)
            cube = scramble_to_cube(scr)
            res = {k: run_algorithm(k, cube, T, timeout=60) for k in ("bfs", "ids", "astar")}
            lengths = {r.length for r in res.values()}
            if len(lengths) != 1 or None in lengths:
                agree = False
                details.append(f"{scr}: {[r.length for r in res.values()]}")
                continue
            opt = lengths.pop()
            if heuristic(state_of(cube), T) > opt:
                admiss = False
                details.append(f"h={heuristic(state_of(cube), T)} > opt={opt} for {scr}")
    check("BFS, IDS and A* return equal optimal lengths", agree, "; ".join(details[:3]))
    check("heuristic <= optimal distance on every test state", admiss, "; ".join(details[:3]))

    print("every returned solution is verified")
    all_verified = True
    for k in ("bfs", "ids", "astar", "greedy", "hill", "twophase"):
        for d in (2, 3, 5, 6):
            cube = scramble_to_cube(random_scramble(d, rng=rng))
            r = run_algorithm(k, cube, T, timeout=5)
            if r.solved and not r.verified:
                all_verified = False
    check("all algorithms return verified solutions", all_verified)

    print("A* explores fewer states than BFS over a batch of depth-4 scrambles")
    total_a = total_b = 0
    for _ in range(10):
        cube = scramble_to_cube(random_scramble(4, rng=rng))
        total_a += run_algorithm("astar", cube, T, timeout=30).states_generated
        total_b += run_algorithm("bfs", cube, T, timeout=30).states_generated
    check("total A* states < total BFS states", total_a < total_b, f"A*={total_a} BFS={total_b}")

    print("depth limits and edge cases")
    cube = scramble_to_cube("R U R' U' F2")
    c = Ctx(30)
    status, moves = bfs(state_of(cube), T, c, max_depth=2)
    check("BFS with max_depth below the optimum reports exhausted", status == EXHAUSTED)
    c = Ctx(30)
    status, moves = ids(state_of(cube), T, c, max_depth=3)
    check("IDS with max_depth below the optimum reports exhausted", status == EXHAUSTED)
    r = run_algorithm("astar", CubieCube(), T, timeout=5)
    check("already-solved cube: 0-move solution", r.solved and r.length == 0)
    try:
        run_algorithm("nope", cube, T)
        check("unknown algorithm raises KeyError", False)
    except KeyError:
        check("unknown algorithm raises KeyError", True)
    check("registry contains all required course algorithms",
          all(k in ALGORITHMS for k in ("bfs", "ids", "astar", "greedy", "hill")))

    dt = time.perf_counter() - t0
    print()
    if FAILS:
        print(f"{len(FAILS)} CHECK(S) FAILED: {FAILS}")
        return 1
    print(f"ALL AI CHECKS PASSED ({dt:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
