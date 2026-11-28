# Rubik's Cube Solver: comparing AI search algorithms

**Course:** AI with Python  **Application:** Rubik's Cube solver (3x3x3)
**Group members and contributions:** *(fill in: name, roll number, what each member designed / implemented / tested / analysed)*

| Member | Design | Implementation | Testing | Analysis |
|---|---|---|---|---|
| | | | | |

---

## 1. Problem and motivation

A scrambled Rubik's Cube must be returned to the solved state using face turns. It is a good
AI problem because the state space is enormous (about 4.3 x 10^19 reachable states), the goal is
exact, every move has the same cost, and good solutions need either brute-force search that
scales badly or informed search guided by a heuristic. That makes it a clean test bed for
comparing uninformed, informed and local search.

## 2. Problem formulation

| Element | Definition |
|---|---|
| **State** | Position and orientation of the 8 corner and 12 edge cubies, stored as `(cp, co, ep, eo)` (a 40-tuple). Centres never move. |
| **Initial state** | The scrambled cube supplied by the user (or generated from a random move sequence). |
| **Goal state** | The solved cube: all cubies in their home positions with orientation 0. |
| **Actions** | 18 face turns: `U U2 U' D D2 D' R R2 R' L L2 L' F F2 F' B B2 B'` (half-turn metric). |
| **Transition** | Permute and re-orient cubies according to the move (`apply_move` in `ai_solvers.py`). |
| **Step cost** | 1 per move, so path cost = solution length. |
| **Constraints** | Only reachable cubes are valid: edge flips sum to 0 mod 2, corner twists sum to 0 mod 3, and corner and edge permutation parities match (`CubieCube.verify`). Face turns preserve these, so every generated state is legal. |
| **Heuristic h(s)** | Maximum of three exact pattern-distance tables: (edge flip, UD-slice position), (corner twist, UD-slice position), (corner twist, edge flip). Each table was built by breadth-first search outward from the solved cube over a *projection* of the state, so it holds the true number of moves needed to solve that part. |

**Why h is admissible and consistent.** The solved cube has every projection solved, so the
true distance to the goal is at least the distance of any projection. The maximum of lower
bounds is still a lower bound, so `h` never overestimates. One move changes each projection by
at most one step, so `|h(s) - h(s')| <= 1` (consistency). Together these guarantee that A*
returns an optimal solution. This is verified in `ai_selftest.py` (h never exceeds the optimal
length found by BFS/IDS on test scrambles).

## 3. Algorithms

| Algorithm | Course topic | Uses h | Optimal | Memory | Role in this project |
|---|---|---|---|---|---|
| Breadth-first search (BFS) | uninformed search | no | yes | grows as b^d | baseline; stores every visited state |
| Iterative deepening DFS (IDS) | uninformed search | no | yes | linear in depth | baseline with tiny memory |
| A* search | informed search | yes, f = g + h | yes (h admissible) | grows with explored states | main informed method |
| Greedy best-first | informed search | yes, f = h | no | grows with explored states | speed vs quality trade-off |
| Hill climbing, sideways moves, random restarts | local search | yes | no, incomplete | one state | shows local optima and plateaus |
| *Two-phase IDA\* (Kociemba)* | reference solver | specialised tables | proven only if search finishes | small | domain-specific upper bound on what is achievable |

Notes on the implementations:

* **BFS** keeps a visited dictionary (`bytes` key to parent and move) so a state is never expanded twice.
* **IDS** increases the depth limit one move at a time. It uses axis pruning (never turn the same face twice in a row, and fix an order for opposite faces) which removes only redundant sequences, so the first solution found is still shortest.
* **A*** uses a priority queue keyed by `g + h`, a best-known-cost dictionary, and ignores stale queue entries.
* **Greedy** orders only by `h` and never re-opens a visited state.
* **Hill climbing** moves to the best neighbour (lowest `h`), allows up to 20 sideways steps on a plateau, forbids turning the same face twice, and restarts up to 50 times with different random tie-breaks. It stops when the cube is solved.
* All solutions are replayed on the scramble and checked to reach the solved cube (`verified` column).

## 4. Implementation

| File | Purpose |
|---|---|
| `cube.py`, `tables.py` | Cube model, 18 moves, coordinates, move and pruning tables (from the earlier project work) |
| `search.py` | Kociemba two-phase IDA* (reference solver) |
| `ai_solvers.py` | **BFS, IDS, A*, greedy, hill climbing**, shared state/heuristic code, uniform runner `run_algorithm` |
| `benchmark.py` | Runs all algorithms on identical seeded scrambles; writes CSV, summary table, plot |
| `web_app.py`, `web/index.html` | Visual interface: cube net, algorithm selection, step-by-step playback, comparison table and chart |
| `ai_selftest.py`, `selftest.py` | Automated correctness checks |

**Metrics recorded per run:** wall-clock time; states generated (successor states evaluated);
stored states (peak memory in states); solution length; whether optimality is guaranteed; and
for the summary, extra moves over the optimal length (A* is the reference).

**Experiment setup:** scramble lengths 2, 4, 6, 8, 10, 12; 5 scrambles per length; the same
scrambles for every algorithm (fixed seed 2024); 5 s budget per run. Hardware: 1 vCPU, CPython
3.12, pure Python. Exact times depend on the machine; the *shape* of the results does not.
Reproduce with `python benchmark.py`.

## 5. Results

Medians over 5 scrambles per row. A timed-out run counts as the full 5 s budget in the time column.
Full table in `results/summary.md`, raw data in `results/benchmark.csv`, chart in `results/comparison.png`.

| Scramble length | Algorithm | Solved | Time (ms) | States generated | Stored | Length |
|---:|---|---:|---:|---:|---:|---:|
| 4 | BFS | 100% | 72.3 | 14,824 | 11,006 | 4 |
| 4 | IDS | 100% | 34.6 | 11,892 | 4 | 4 |
| 4 | A* | 100% | 0.9 | 162 | 139 | 4 |
| 4 | Greedy | 100% | 0.4 | 72 | 63 | 4 |
| 4 | Hill climbing | 80% | 22.5 | 4,419 | 1 | 4 |
| 4 | Two-phase (ref.) | 100% | 0.1 | 14 | 0 | 4 |
| 8 | BFS | 0% | 5,113 (limit) | 1,394,176 | 1,029,440 | - |
| 8 | IDS | 0% | 5,001 (limit) | 1,735,168 | - | - |
| 8 | A* | 80% | 87.7 | 18,468 | 14,316 | 8 |
| 8 | Greedy | 40% | 5,228 | 946,688 | 686,502 | 8 |
| 8 | Hill climbing | 20% | 69.7 | 17,400 | 1 | 8 |
| 8 | Two-phase (ref.) | 100% | 2.8 | 1,100 | 0 | 8 |
| 10 | A* | 100% | 317.7 | 53,118 | 40,883 | 10 |
| 10 | Greedy | 20% | 5,287 | 979,456 | 710,492 | 10 |
| 10 | Hill climbing | 0% | 49.8 | 11,940 | 1 | - |
| 10 | Two-phase (ref.) | 100% | 16.0 | 10,143 | 0 | 10 |
| 12 | A* | 0% | 5,284 (limit) | 781,824 | 606,511 | - |
| 12 | Two-phase (ref.) | 100% | 822.8 | 374,050 | 0 | 12 |

For length 12, BFS, IDS, greedy and hill climbing also solved 0% within the budget (see `results/summary.md`).
"Stored" for IDS is the deepest path held (a handful of moves); for hill climbing it is the single current state.

### Observations

1. **Uninformed search hits a wall at about 5 moves.** BFS and IDS return optimal answers for
   scrambles up to length 4 in tens of milliseconds, but already at length 6 they solve only 1 of 5
   scrambles in 5 s, and at length 8 and above none. The branching factor is about 13 to 18 per
   move, so work grows by more than a factor of ten per extra move. BFS also holds up to about a million states
   in memory by the time it stops; IDS uses almost none but repeats work and is no faster.
2. **The heuristic is worth orders of magnitude.** At length 4, A* generates 162 states
   against 14,824 for BFS (about 90x fewer) and 11,892 for IDS, and still returns the optimal
   length. At length 10 it solves every scramble in about 0.3 s, a size where BFS and IDS solve none.
3. **Greedy best-first is quick when the heuristic is decisive and fragile when it is not.** At lengths 2 to 6 it
   generates about as few states as A* or fewer, and in all 16 runs where it solved a scramble that A* also solved, its
   solution had exactly the optimal length (this is not guaranteed in general; it held for these short scrambles).
   But `h` has many ties and plateaus, and ignoring path cost lets it wander: at length 8 it fails on 3 of 5
   scrambles after generating about 950,000 states, which is worse than A*, whose
   cost term keeps the search focused.
4. **Hill climbing uses almost no memory but is incomplete.** It solves all length-2 and
   length-6 scrambles here, but only 80% at length 4, 20% at length 8 and none at length 10 or 12:
   the search ends in local optima or plateaus of `h` and, keeping no history, cannot back out. Its
   solutions are not guaranteed shortest: of the 15 solved runs that can be compared with A*, 13 were optimal
   and 2 were longer by up to 3 moves (median excess 0). These are also the easier scrambles, since it fails on the harder ones.
5. **Optimal search eventually runs out too.** A* solved 4 of 5 length-8 scrambles within 5 s
   and all of length 10, but none at length 12. Its memory (about 600,000 states at the limit) is the
   bottleneck as much as time.
6. **Domain knowledge beats generic search.** The Kociemba two-phase solver, which splits the
   problem into two smaller coordinate searches with dedicated pruning tables, solved every
   scramble in every group (all five length-12 scrambles in under a second each, and every solution matched the optimal length
   found by A* where A* finished), and is the only method here that scales to fully random cubes.
   It is a reference, not one of the course algorithms.

## 6. User interface

`python web_app.py` starts a local page (standard library only; no extra packages). The user can
type or randomise a scramble, see the unfolded cube, choose an algorithm and time limit, press
**Solve**, and step through or play the solution move by move on the cube. **Compare all
algorithms** runs every method on the same scramble and shows a table plus a bar chart of time. The terminal
interface `python main.py` (the two-phase solver) remains available.

## 7. Limitations

* **Pure Python speed.** Measured throughput was roughly 150,000 successor states per second for A*
  and 260,000 to 340,000 for BFS and IDS, so the usable depth for BFS/IDS/A* is far below what C++ would allow. The relative
  ordering of algorithms would be the same; the cut-off depths would shift.
* **Short scrambles only in the comparison.** Scramble lengths up to 12 were used so that several
  algorithms could finish. Random cubes need about 17 to 20 moves in the optimal case, which only the
  two-phase solver handles; A* with this heuristic cannot reach that in Python.
* **Small sample.** Five scrambles per length. Percentages move in steps of 20 points, and borderline
  cases flip with machine speed (for example BFS and IDS solving 1 of 5 length-6 scrambles near the
  5 s limit). Use `--trials` and `--timeout` for a larger study.
* **Weak-ish heuristic.** The three projections ignore how corners and edges are permuted, so `h`
  never exceeds 9 (mean about 7.5 on random cubes, which need roughly 17 to 20 moves) and has wide plateaus. A larger pattern database (for example all 8 corners)
  would help A* and greedy but needs far more memory and build time.
* **Greedy and hill climbing guarantee nothing.** Success, speed and length depend on tie-breaking and
  restart settings; we used fixed seeds for reproducibility.
* **Counting conventions.** "States generated" counts successor evaluations; "stored" is an estimate of
  peak memory in states, not bytes, and is not tracked for the two-phase reference solver (shown as 0).
* **Move metric.** Half-turns count as one move (half-turn metric). A quarter-turn metric would give
  different lengths.

## 8. How to run

```bash
pip install -r requirements.txt        # numpy (matplotlib optional, for the plot)
python ai_selftest.py                  # correctness checks for the course algorithms
python benchmark.py                    # full comparison -> results/
python benchmark.py --depths 2 4 6 --trials 3 --timeout 3     # quick run
python web_app.py                      # visual interface at http://127.0.0.1:8000
python main.py "R U R' U' F2 D"        # terminal two-phase solver
```
The first run builds the lookup tables (about 2 s) and caches them in `table_cache/`.
