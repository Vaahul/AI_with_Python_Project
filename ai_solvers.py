"""
ai_solvers.py - classical AI search algorithms from the AI with Python course, applied to the
3x3x3 Rubik's Cube.  Used by benchmark.py, web_app.py and ai_selftest.py.

Problem formulation (shared by every algorithm)
-----------------------------------------------
State      A reachable cube configuration, packed into a flat 40-tuple:
           (cp[0..7], co[0..7], ep[0..11], eo[0..11]).
Initial    The scrambled cube handed to the solver.
Goal       The solved cube (every piece at home with orientation 0).
Actions    The 18 face turns U U2 U' ... B2 B' (half-turn metric).  Legality is
           implicit: every reachable state is legal, so the constraints are the
           cube's own group structure (parity and orientation sum rules).
Path cost  One per move, so cost = solution length.
Heuristic  h(s) = max of three exact pattern-distance tables from tables.py:
             flip x slice, twist x slice, flip x twist.  Each entry is the true
             number of moves needed to bring that projection of the cube to solved.
             Solved => every projection is solved, so h never over-estimates the
             real distance (admissible).  It is also consistent (changes by at most
             1 per move), which is what makes A* return optimal solutions.

Algorithms (course section in brackets)
---------------------------------------
bfs         Breadth-first search        [uninformed; optimal; memory grows as b^d]
ids         Iterative-deepening DFS     [uninformed; optimal; memory linear in d]
astar       A* search with h            [informed; optimal with admissible h]
greedy      Greedy best-first with h    [informed; fast; not guaranteed optimal]
hill        Hill climbing with restarts [local search; incomplete; no path memory]

The reference solver "twophase" is the Kociemba two-phase IDA* from search.py.  It is
not a course algorithm; it is included to show what a domain-specialised search can do.
"""

from __future__ import annotations

import heapq
import itertools
import random
from dataclasses import dataclass, asdict
from math import comb
from time import perf_counter
from typing import Callable, Dict, List, Optional, Tuple

from cube import MOVE_CO, MOVE_CP, MOVE_EO, MOVE_EP, MOVE_NAMES, CubieCube
from tables import N_FLIP, N_SLICE, N_TWIST

N_MOVES = 18
SOLVED: Tuple[int, ...] = tuple(range(8)) + (0,) * 8 + tuple(range(12)) + (0,) * 12
SOLVED_KEY = bytes(SOLVED)

# Status strings returned by every search routine
SOLVED_STATUS = "solved"
TIMEOUT = "timeout"
EXHAUSTED = "exhausted"     # search space (within the depth limit) fully explored, no solution
STUCK = "stuck"             # local search gave up (hill climbing)


# --------------------------------------------------------------------------- #
# State representation and transition function
# --------------------------------------------------------------------------- #
def state_of(cube: CubieCube) -> Tuple[int, ...]:
    return tuple(cube.cp) + tuple(cube.co) + tuple(cube.ep) + tuple(cube.eo)


def apply_move(st: Tuple[int, ...], m: int) -> Tuple[int, ...]:
    """Successor of state `st` under move `m`.  Mirrors CubieCube.multiply exactly."""
    cpi, cpo = MOVE_CP[m], MOVE_CO[m]
    epi, epo = MOVE_EP[m], MOVE_EO[m]
    return (tuple(st[j] for j in cpi)
            + tuple((st[8 + j] + c) % 3 for j, c in zip(cpi, cpo))
            + tuple(st[16 + j] for j in epi)
            + tuple((st[28 + j] + c) % 2 for j, c in zip(epi, epo)))


def _coords(st: Tuple[int, ...]) -> Tuple[int, int, int]:
    """(twist, flip, slice) coordinates, same definitions as CubieCube.twist/flip/slice_coord."""
    t = 0
    for i in range(8, 15):                   # corner orientations of positions 0..6
        t = 3 * t + st[i]
    f = 0
    for i in range(28, 39):                  # edge orientations of positions 0..10
        f = 2 * f + st[i]
    rank = 0
    k = 0
    for pos in range(12):                    # where the four UD-slice edges sit
        if st[16 + pos] >= 8:
            k += 1
            rank += comb(pos, k)
    return t, f, 494 - rank


def heuristic(st: Tuple[int, ...], T) -> int:
    """Admissible, consistent estimate of the number of moves still needed."""
    t, f, s = _coords(st)
    return max(T.prune_flipslice[s * N_FLIP + f],
               T.prune_twistslice[s * N_TWIST + t],
               T.prune_fliptwist[t * N_FLIP + f])


def _allowed(last_face: int, face: int) -> bool:
    """Axis pruning: no repeated face, and opposite faces only in one canonical order."""
    if last_face < 0:
        return True
    if face == last_face:
        return False
    if face % 3 == last_face % 3 and face < last_face:
        return False
    return True


def _path(parent: dict, key: bytes) -> List[int]:
    moves = []
    while True:
        pk, m = parent[key]
        if pk is None:
            break
        moves.append(m)
        key = pk
    moves.reverse()
    return moves


# --------------------------------------------------------------------------- #
# Budget / metrics shared by all searches
# --------------------------------------------------------------------------- #
class _Stop(Exception):
    pass


class _Ctx:
    """Counts generated states and enforces the wall-clock budget."""
    __slots__ = ("deadline", "nodes", "timed_out", "peak")

    def __init__(self, timeout: float):
        self.deadline = perf_counter() + timeout
        self.nodes = 0          # states generated (successor evaluations)
        self.timed_out = False
        self.peak = 0           # largest number of states held in memory at once

    def tick(self) -> bool:
        self.nodes += 1
        if not self.nodes & 511 and perf_counter() > self.deadline:
            self.timed_out = True
        return self.timed_out


# --------------------------------------------------------------------------- #
# Algorithms.  Each returns (status, moves-or-None).  Optimality is decided by the spec.
# --------------------------------------------------------------------------- #
def bfs(start, T, ctx: _Ctx, max_depth: Optional[int] = None):
    """Breadth-first search with duplicate detection.  Finds a shortest solution."""
    if start == SOLVED:
        return SOLVED_STATUS, []
    parent = {bytes(start): (None, -1)}
    frontier = [start]
    depth = 0
    while frontier:
        if max_depth is not None and depth >= max_depth:
            return EXHAUSTED, None
        depth += 1
        nxt = []
        for st in frontier:
            pk = bytes(st)
            for m in range(N_MOVES):
                ns = apply_move(st, m)
                if ctx.tick():
                    ctx.peak = max(ctx.peak, len(parent))
                    return TIMEOUT, None
                k = bytes(ns)
                if k in parent:
                    continue
                parent[k] = (pk, m)
                if k == SOLVED_KEY:
                    ctx.peak = len(parent)
                    return SOLVED_STATUS, _path(parent, k)
                nxt.append(ns)
        ctx.peak = max(ctx.peak, len(parent))
        frontier = nxt
    return EXHAUSTED, None


def ids(start, T, ctx: _Ctx, max_depth: int = 20):
    """Iterative-deepening depth-first search.  Optimal like BFS, memory linear in depth."""
    if start == SOLVED:
        return SOLVED_STATUS, []
    path: List[int] = []

    def dfs(st, last_face: int, limit: int) -> bool:
        for m in range(N_MOVES):
            face = m // 3
            if not _allowed(last_face, face):
                continue
            ns = apply_move(st, m)
            if ctx.tick():
                raise _Stop
            path.append(m)
            if len(path) > ctx.peak:
                ctx.peak = len(path)
            if limit == 1:
                if ns == SOLVED:
                    return True
            elif dfs(ns, face, limit - 1):
                return True
            path.pop()
        return False

    try:
        for limit in range(1, max_depth + 1):
            path.clear()
            if dfs(start, -1, limit):
                ctx.peak = len(path)
                return SOLVED_STATUS, list(path)
    except _Stop:
        return TIMEOUT, None
    return EXHAUSTED, None


_counter = itertools.count()


def astar(start, T, ctx: _Ctx):
    """A* with f = g + h.  Because h is admissible and consistent, the first solved state
    removed from the frontier is reached by a shortest path."""
    if start == SOLVED:
        return SOLVED_STATUS, []
    k0 = bytes(start)
    g_best = {k0: 0}
    parent = {k0: (None, -1)}
    heap = [(heuristic(start, T), 0, next(_counter), start)]     # (f, -g, tie, state)
    while heap:
        _, neg_g, _, st = heapq.heappop(heap)
        g = -neg_g
        k = bytes(st)
        if g > g_best[k]:
            continue                                            # stale heap entry
        if k == SOLVED_KEY:
            ctx.peak = len(g_best)
            return SOLVED_STATUS, _path(parent, k)
        ng = g + 1
        for m in range(N_MOVES):
            ns = apply_move(st, m)
            if ctx.tick():
                ctx.peak = max(ctx.peak, len(g_best))
                return TIMEOUT, None
            nk = bytes(ns)
            old = g_best.get(nk)
            if old is not None and old <= ng:
                continue
            g_best[nk] = ng
            parent[nk] = (k, m)
            heapq.heappush(heap, (ng + heuristic(ns, T), -ng, next(_counter), ns))
    return EXHAUSTED, None


def greedy(start, T, ctx: _Ctx):
    """Greedy best-first search: always expand the state with the smallest h.
    Ignores the cost already paid, so it is fast but the path is not guaranteed shortest."""
    if start == SOLVED:
        return SOLVED_STATUS, []
    k0 = bytes(start)
    parent = {k0: (None, -1)}
    heap = [(heuristic(start, T), next(_counter), start)]
    while heap:
        _, _, st = heapq.heappop(heap)
        k = bytes(st)
        for m in range(N_MOVES):
            ns = apply_move(st, m)
            if ctx.tick():
                ctx.peak = max(ctx.peak, len(parent))
                return TIMEOUT, None
            nk = bytes(ns)
            if nk in parent:
                continue
            parent[nk] = (k, m)
            if nk == SOLVED_KEY:
                ctx.peak = len(parent)
                return SOLVED_STATUS, _path(parent, nk)
            heapq.heappush(heap, (heuristic(ns, T), next(_counter), ns))
        ctx.peak = max(ctx.peak, len(parent))
    return EXHAUSTED, None


def hill(start, T, ctx: _Ctx, restarts: int = 50, max_sideways: int = 20,
         max_steps: int = 100, seed: int = 1):
    """Steepest-ascent hill climbing on h with sideways moves and random restarts.
    Keeps only the current state (no memory of the path), so it cannot backtrack out of
    a local optimum; each restart breaks ties differently."""
    if start == SOLVED:
        return SOLVED_STATUS, []
    rng = random.Random(seed)
    ctx.peak = max(ctx.peak, 1)
    for _ in range(restarts):
        st = start
        path: List[int] = []
        h_cur = heuristic(st, T)
        sideways = 0
        last = -1
        for _step in range(max_steps):
            if st == SOLVED:
                ctx.peak = 1
                return SOLVED_STATUS, path
            best = None
            cands = []
            for m in range(N_MOVES):
                if last >= 0 and m // 3 == last // 3:          # never turn the same face twice
                    continue
                ns = apply_move(st, m)
                if ctx.tick():
                    return TIMEOUT, None
                hn = heuristic(ns, T)
                if best is None or hn < best:
                    best, cands = hn, [(m, ns)]
                elif hn == best:
                    cands.append((m, ns))
            if best < h_cur:
                sideways = 0
            elif best == h_cur and sideways < max_sideways:
                sideways += 1                                   # plateau: allow a sideways step
            else:
                break                                           # local optimum: restart
            last, st = rng.choice(cands)
            path.append(last)
            h_cur = best
            if st == SOLVED:
                ctx.peak = 1
                return SOLVED_STATUS, path
    return STUCK, None


# --------------------------------------------------------------------------- #
# Registry and uniform runner
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class AlgoSpec:
    key: str
    label: str
    course_topic: str
    optimal_when_solved: bool
    fn: Optional[Callable]


ALGORITHMS: Dict[str, AlgoSpec] = {
    "bfs": AlgoSpec("bfs", "Breadth-first search", "uninformed search", True, bfs),
    "ids": AlgoSpec("ids", "Iterative deepening DFS", "uninformed search", True, ids),
    "astar": AlgoSpec("astar", "A* search", "informed search", True, astar),
    "greedy": AlgoSpec("greedy", "Greedy best-first", "informed search", False, greedy),
    "hill": AlgoSpec("hill", "Hill climbing (restarts)", "local search", False, hill),
    "twophase": AlgoSpec("twophase", "Two-phase IDA* (Kociemba, reference)",
                         "reference solver", False, None),
}
COURSE_ALGORITHMS = ["bfs", "ids", "astar", "greedy", "hill"]


@dataclass
class AlgoResult:
    algorithm: str
    key: str
    status: str                 # solved / timeout / exhausted / stuck
    solved: bool
    length: Optional[int]
    moves: List[str]
    optimal: bool               # True only when optimality is guaranteed (or proven)
    time_ms: float
    states_generated: int
    stored_states: int          # peak number of states held in memory
    verified: bool              # moves re-applied to the scramble really reach the solved cube

    def to_dict(self) -> dict:
        return asdict(self)


def run_algorithm(key: str, cube: CubieCube, tables, timeout: float = 5.0,
                  two_phase_solver=None, **opts) -> AlgoResult:
    """Run one algorithm on `cube` with a wall-clock budget and return uniform metrics."""
    if key not in ALGORITHMS:
        raise KeyError(f"unknown algorithm {key!r}")
    spec = ALGORITHMS[key]
    start = state_of(cube)
    ctx = _Ctx(timeout)
    t0 = perf_counter()

    if key == "twophase":
        if two_phase_solver is None:
            from search import TwoPhaseSolver
            two_phase_solver = TwoPhaseSolver(tables)
        res = two_phase_solver.solve(cube, timeout=timeout, max_length=opts.get("max_length", 30))
        elapsed = (perf_counter() - t0) * 1000
        moves = res.best.moves if res.best else None
        status = SOLVED_STATUS if res.best else (TIMEOUT if res.timed_out else EXHAUSTED)
        optimal = bool(res.best and res.exhausted)
        nodes = res.nodes
        stored = 0
    else:
        status, moves = spec.fn(start, tables, ctx, **opts)
        elapsed = (perf_counter() - t0) * 1000
        nodes = ctx.nodes
        stored = ctx.peak
        optimal = bool(status == SOLVED_STATUS and spec.optimal_when_solved)

    solved = status == SOLVED_STATUS
    verified = False
    if solved:
        st = start
        for m in moves:
            st = apply_move(st, m)
        verified = st == SOLVED
    return AlgoResult(
        algorithm=spec.label, key=key, status=status, solved=solved,
        length=len(moves) if solved else None,
        moves=[MOVE_NAMES[m] for m in moves] if solved else [],
        optimal=optimal, time_ms=round(elapsed, 3), states_generated=nodes,
        stored_states=stored, verified=verified,
    )


def run_all(cube: CubieCube, tables, timeout: float = 5.0, keys=None) -> List[AlgoResult]:
    """Run every (or the listed) algorithm on the same cube, sharing one reference solver."""
    from search import TwoPhaseSolver
    keys = keys or COURSE_ALGORITHMS + ["twophase"]
    tp = TwoPhaseSolver(tables) if "twophase" in keys else None
    return [run_algorithm(k, cube, tables, timeout=timeout, two_phase_solver=tp) for k in keys]
