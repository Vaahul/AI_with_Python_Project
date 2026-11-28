#!/usr/bin/env python3
"""
main.py - interactive command line front-end for the Python two-phase Rubik's Cube solver.

    python main.py                       # interactive prompt
    python main.py --timeout 10          # search up to 10 s per scramble
    python main.py "R U R' U' F2 D"      # one-shot mode
"""

from __future__ import annotations

import argparse
import sys
import time

from cube import (FACE_NAMES, CubieCube, VERIFY_MESSAGES, parse_scramble,
                  random_scramble)
from display import color_supported, render_net
from search import SearchResult, Solution, TwoPhaseSolver
from tables import load_tables

PROMPT = "Enter scramble sequence (eg: R U R' U' ...) -> "
HELP = ("  Type a scramble such as  R U R' U' F2 D  (any of U D R L F B with ' or 2),\n"
        "  a 54-letter facelet string (URFDLB order U1-9 R1-9 F1-9 D1-9 L1-9 B1-9),\n"
        "  'random' for a random scramble, or 'q' to quit.")


def parse_input(text: str) -> CubieCube:
    """Scramble sequence *or* 54-character facelet string -> CubieCube."""
    compact = "".join(text.split()).upper()
    if (len(compact) == 54 and set(compact) <= set(FACE_NAMES) and
            all(compact.count(f) == 9 for f in FACE_NAMES)):
        return CubieCube.from_facelets(compact)
    return CubieCube().apply_moves(parse_scramble(text))


def solve_and_stream(solver: TwoPhaseSolver, cube: CubieCube, timeout: float,
                     max_length: int) -> SearchResult:
    counter = [0]

    def on_solution(sol: Solution) -> None:
        counter[0] += 1
        print(f"  Solution {counter[0]:>2}: {sol.length:>2} moves | {sol.elapsed_ms:9.1f} ms | "
              f"{sol.nodes:>12,} nodes | {sol}", flush=True)

    res = solver.solve(cube, timeout=timeout, max_length=max_length, on_solution=on_solution)

    if res.best is None:
        if res.timed_out:
            print(f"  No solution of at most {max_length} moves found within {timeout:g} s "
                  f"({res.nodes:,} nodes). Try a larger --timeout or --max-length.")
        else:
            print(f"  No solution of at most {max_length} moves exists "
                  f"(search space exhausted, {res.nodes:,} nodes).")
    elif res.exhausted:
        print(f"  Search finished: {res.best.length} moves is OPTIMAL "
              f"(proven in {res.elapsed_ms:.1f} ms, {res.nodes:,} nodes).")
    else:
        rate = res.nodes / max(res.elapsed_ms, 1e-9) * 1000.0
        print(f"  Timeout after {timeout:g} s: best found is {res.best.length} moves "
              f"(optimality not proven; {res.nodes:,} nodes, {rate:,.0f} nodes/s).")
    return res


def handle(text: str, solver: TwoPhaseSolver, args, use_color: bool) -> None:
    try:
        cube = parse_input(text)
    except ValueError as exc:
        print(f"  Input error: {exc}")
        return
    err = cube.verify()
    if err:
        print(f"  Invalid cube: {VERIFY_MESSAGES[err]}")
        return

    print()
    print(render_net(cube, use_color))
    print()
    if cube.is_solved():
        print("  The cube is already solved (0 moves).")
        return
    try:
        solve_and_stream(solver, cube, args.timeout, args.max_length)
    except KeyboardInterrupt:
        print("\n  Search interrupted.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="High-speed Kociemba two-phase Rubik's Cube solver (Python).")
    ap.add_argument("scramble", nargs="*", help="scramble to solve (omit for interactive mode)")
    ap.add_argument("--timeout", type=float, default=5.0,
                    help="max search time per cube in seconds (default: 5)")
    ap.add_argument("--max-length", type=int, default=30,
                    help="longest acceptable solution in moves (default: 30; use 20 to demand <= 20)")
    ap.add_argument("--cache-dir", default=None, help="directory for the generated tables")
    ap.add_argument("--rebuild-tables", action="store_true", help="regenerate the table cache")
    ap.add_argument("--color", choices=("auto", "always", "never"), default="auto",
                    help="coloured stickers in the net (default: auto)")
    args = ap.parse_args(argv)
    if args.timeout <= 0:
        ap.error("--timeout must be positive")

    use_color = color_supported() if args.color == "auto" else args.color == "always"

    t0 = time.perf_counter()
    tables = load_tables(args.cache_dir, verbose=True, rebuild=args.rebuild_tables)
    solver = TwoPhaseSolver(tables)
    print(f"Tables ready in {time.perf_counter() - t0:.2f} s "
          f"(timeout {args.timeout:g} s, max length {args.max_length}).", file=sys.stderr)

    if args.scramble:
        handle(" ".join(args.scramble), solver, args, use_color)
        return 0

    print("Kociemba two-phase solver (Python).  Type 'help' for input formats, 'q' to quit.")
    while True:
        try:
            text = input(PROMPT).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        low = text.lower()
        if not text:
            continue
        if low in ("q", "quit", "exit"):
            return 0
        if low in ("h", "help", "?"):
            print(HELP)
            continue
        if low == "random":
            text = random_scramble(25)
            print(f"  Scramble: {text}")
        handle(text, solver, args, use_color)
        print()


if __name__ == "__main__":
    sys.exit(main())
