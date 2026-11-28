# Kociemba Two-Phase Rubik's Cube Solver (Python)

A pure-Python (+ numpy tables) implementation of Kociemba's two-phase IDA* algorithm, laid out like a
classic high-speed C++ solver: coordinate move tables, three phase-1 pruning tables, two phase-2
pruning tables, axis-pruned iterative deepening and an *anytime* search that keeps tightening the
bound after the first solution.

## Install & run

```bash
pip install -r requirements.txt          # numpy only
python main.py                           # interactive prompt
python main.py --timeout 10              # search up to 10 s per cube (default 5)
python main.py "R U R' U' F2 D L2 B'"    # one-shot
python selftest.py                       # ~6 s of correctness checks
```

First run generates the tables (~1.5 s on a modern machine) and caches them in `table_cache/`
(~10 MB `.npz`); later runs load them in well under a second. Delete the folder, or pass
`--rebuild-tables`, to regenerate. `--cache-dir DIR` / `$KOCIEMBA_CACHE` move the cache.

```
Enter scramble sequence (eg: R U R' U' ...) -> F D' L F' U' R U2 D R L2 U' R' B' U' L2 U

          O G Y
          ...                                    <- ASCII net (W Y R O G B)

  Solution  1: 22 moves |      19.3 ms |       16,100 nodes | R L F U D' ...
  Solution  2: 21 moves |      20.3 ms |       17,125 nodes | ...
  Solution  4: 19 moves |     391.7 ms |      189,925 nodes | ...
  Timeout after 5 s: best found is 19 moves (optimality not proven; ...)
```

Input accepts `U D R L F B` with `'`, `2` (also `2'`, `3`), spaces optional (`RUR'U'`);
`random` gives a random 25-move scramble; a 54-letter facelet string (URFDLB order
U1-9 R1-9 F1-9 D1-9 L1-9 B1-9) is accepted for arbitrary cube states and is checked for solvability.

| flag | meaning |
|---|---|
| `--timeout S` | search time per cube in seconds (default 5) |
| `--max-length N` | longest acceptable solution (default 30; `--max-length 20` demands <= 20 from the start) |
| `--color auto/always/never` | ANSI-coloured stickers in the net |

## Files

| file | contents |
|---|---|
| `cube.py` | cubie cube (`cp/co/ep/eo`), the 18 moves, twist / flip / slice / phase-2 coordinates, facelet conversion, scramble parser |
| `tables.py` | numpy-vectorised move tables, BFS pruning tables, `.npz` cache, `load_tables()` |
| `search.py` | two-phase IDA* (`TwoPhaseSolver.solve`) with axis pruning, node counter, timeout, streaming callback |
| `display.py` | 6-face ASCII/ANSI net |
| `main.py` | interactive CLI |
| `selftest.py` | correctness checks, including an optimality cross-check against brute-force BFS |

## How it works

* **Phase 1** - coordinates `twist` (2187) x `flip` (2048) x `slice` (495, positions of the four UD-slice
  edges), all 18 moves. Heuristic = max of three exact-distance tables: flip-slice, twist-slice, flip-twist.
  Goal: `<U, D, R2, L2, F2, B2>` (G1).
* **Phase 2** - 10 G1 moves on `cperm` (8!) x `udperm` (8!) x `sperm` (4!). Heuristic = max of two tables:
  slice x cperm and slice x udperm.
* **Axis pruning** - no repeated face, and opposite faces only in one canonical order (U may precede D,
  never the reverse). Phase 1 also only hands over prefixes whose last move is *not* a G1 move
  (otherwise the cube was already in G1 one move earlier). The first phase-2 move is checked against
  the last phase-1 face.
* **Progressive optimisation** - each solution found is reported immediately; the bound becomes `n - 1`
  and the same search continues. Every move sequence splits into "reach G1" + "G1 moves", so when the
  phase-1 depth passes the bound, *no shorter solution exists*: the final line then says `OPTIMAL`.
  This is verified against brute force in `selftest.py`. For typical random cubes that proof is
  out of reach for Python within a few seconds; you get the best solution found at the timeout
  (usually 19-21 moves in 5 s).
* **First-solution speed-up** - until a first solution exists, phase 2 is capped at 12 moves
  (`first_d2_cap`). Afterwards the cap is dropped and the shallow phase-1 depths are revisited, so
  completeness (and the optimality proof) is unaffected.

## Performance notes (measured on 1 vCPU, CPython 3.12)

* Table load from cache: 0.06-0.2 s. Memory: ~85 MB resident including numpy (tables are held as
  Python lists / `bytes`, which index several times faster than numpy scalars).
* ~400-550 k search nodes / s. Uniform-random cubes: first solution in ~50 ms (median, 21-25 moves),
  best-after-5 s averages ~20 moves.
* The recursive `p1` / `p2` functions only do integer arithmetic, list-of-ints rows and `bytes`
  lookups. Small lists are allocated only at a phase-1 *leaf* (to replay the prefix at cubie level for the
  phase-2 coordinates) and when a solution is recorded - never per search node.
* Scrambles are guaranteed valid; solving a hand-entered facelet string raises a clear error if it is not.

---

# Part 2: Course-algorithm comparison (BFS, IDS, A*, greedy, hill climbing)

The two-phase solver above is the high-performance reference. For the AI with Python project the same
cube model and pruning tables are also used to run and compare **five course algorithms**.
See `REPORT.md` for the problem formulation, results and limitations.

```bash
pip install -r requirements.txt          # numpy; matplotlib is optional (only for the plot)
python ai_selftest.py                    # correctness checks (~20 s)
python benchmark.py                      # full comparison, ~5 min -> results/benchmark.csv, summary.md, comparison.png
python benchmark.py --depths 2 4 6 --trials 3 --timeout 3     # quick run
python web_app.py                        # visual interface: http://127.0.0.1:8000
```

| file | contents |
|---|---|
| `ai_solvers.py` | BFS, iterative-deepening DFS, A*, greedy best-first, hill climbing; shared state, heuristic and metrics; `run_algorithm` / `run_all` |
| `benchmark.py` | identical seeded scrambles for every algorithm; time, states generated, memory, solution length, optimality; CSV + summary + plot |
| `web_app.py`, `web/index.html` | browser interface (standard library server): cube net, step-by-step playback, compare-all table and chart |
| `ai_selftest.py` | checks that tuple moves match the cube model, the heuristic is admissible, BFS/IDS/A* agree on optimal length, all solutions verify |
| `REPORT.md` | formulation, algorithms, implementation, results, limitations |
| `results/` | output of the benchmark run reported in `REPORT.md` |
