import heapq
import itertools
import random
from math import comb
from time import perf_counter

from cube import MOVE_CO, MOVE_CP, MOVE_EO, MOVE_EP, MOVE_NAMES
from tables import N_FLIP, N_TWIST

N_MOVES = 18
SOLVED = tuple(range(8)) + (0,) * 8 + tuple(range(12)) + (0,) * 12
SOLVED_KEY = bytes(SOLVED)

SOLVED_STATUS = "solved"
TIMEOUT = "timeout"
EXHAUSTED = "exhausted"
STUCK = "stuck"


def state_of(cube):
    return tuple(cube.cp) + tuple(cube.co) + tuple(cube.ep) + tuple(cube.eo)


def apply_move(st, m):
    cpi, cpo = MOVE_CP[m], MOVE_CO[m]
    epi, epo = MOVE_EP[m], MOVE_EO[m]
    return (tuple(st[j] for j in cpi)
            + tuple((st[8 + j] + c) % 3 for j, c in zip(cpi, cpo))
            + tuple(st[16 + j] for j in epi)
            + tuple((st[28 + j] + c) % 2 for j, c in zip(epi, epo)))


def _coords(st):
    t = 0
    for i in range(8, 15):
        t = 3 * t + st[i]
    f = 0
    for i in range(28, 39):
        f = 2 * f + st[i]
    rank = 0
    k = 0
    for pos in range(12):
        if st[16 + pos] >= 8:
            k += 1
            rank += comb(pos, k)
    return t, f, 494 - rank


def heuristic(st, T):
    t, f, s = _coords(st)
    return max(T.prune_flipslice[s * N_FLIP + f],
               T.prune_twistslice[s * N_TWIST + t],
               T.prune_fliptwist[t * N_FLIP + f])


def _allowed(last_face, face):
    if last_face < 0:
        return True
    if face == last_face:
        return False
    if face % 3 == last_face % 3 and face < last_face:
        return False
    return True


def _path(parent, key):
    moves = []
    while True:
        pk, m = parent[key]
        if pk is None:
            break
        moves.append(m)
        key = pk
    moves.reverse()
    return moves


class _Stop(Exception):
    pass


class _Ctx:
    __slots__ = ("deadline", "nodes", "timed_out", "peak")

    def __init__(self, timeout):
        self.deadline = perf_counter() + timeout
        self.nodes = 0
        self.timed_out = False
        self.peak = 0

    def tick(self):
        self.nodes += 1
        if not self.nodes & 511 and perf_counter() > self.deadline:
            self.timed_out = True
        return self.timed_out


# the 5 search algorithms, each returns (status, moves)
def bfs(start, T, ctx, max_depth=None):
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


def ids(start, T, ctx, max_depth=20):
    if start == SOLVED:
        return SOLVED_STATUS, []
    path = []

    def dfs(st, last_face, limit):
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


def astar(start, T, ctx):
    if start == SOLVED:
        return SOLVED_STATUS, []
    k0 = bytes(start)
    g_best = {k0: 0}
    parent = {k0: (None, -1)}
    heap = [(heuristic(start, T), 0, next(_counter), start)]
    while heap:
        _, neg_g, _, st = heapq.heappop(heap)
        g = -neg_g
        k = bytes(st)
        if g > g_best[k]:
            continue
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


def greedy(start, T, ctx):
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


def hill(start, T, ctx, restarts=50, max_sideways=20,
         max_steps=100, seed=1):
    if start == SOLVED:
        return SOLVED_STATUS, []
    rng = random.Random(seed)
    ctx.peak = max(ctx.peak, 1)
    for _ in range(restarts):
        st = start
        path = []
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
                if last >= 0 and m // 3 == last // 3:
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
                sideways += 1
            else:
                break
            last, st = rng.choice(cands)
            path.append(last)
            h_cur = best
            if st == SOLVED:
                ctx.peak = 1
                return SOLVED_STATUS, path
    return STUCK, None


class AlgoSpec:
    def __init__(self, key, label, course_topic, optimal_when_solved, fn):
        self.key = key
        self.label = label
        self.course_topic = course_topic
        self.optimal_when_solved = optimal_when_solved
        self.fn = fn


ALGORITHMS = {
    "bfs": AlgoSpec("bfs", "Breadth-first search", "uninformed search", True, bfs),
    "ids": AlgoSpec("ids", "Iterative deepening DFS", "uninformed search", True, ids),
    "astar": AlgoSpec("astar", "A* search", "informed search", True, astar),
    "greedy": AlgoSpec("greedy", "Greedy best-first", "informed search", False, greedy),
    "hill": AlgoSpec("hill", "Hill climbing (restarts)", "local search", False, hill),
    "twophase": AlgoSpec("twophase", "Two-phase IDA* (Kociemba, reference)",
                         "reference solver", False, None),
}
COURSE_ALGORITHMS = ["bfs", "ids", "astar", "greedy", "hill"]


class AlgoResult:
    def __init__(self, algorithm, key, status, solved, length, moves, optimal,
                 time_ms, states_generated, stored_states, verified):
        self.algorithm = algorithm
        self.key = key
        self.status = status
        self.solved = solved
        self.length = length
        self.moves = moves
        self.optimal = optimal
        self.time_ms = time_ms
        self.states_generated = states_generated
        self.stored_states = stored_states
        self.verified = verified

    def to_dict(self):
        return dict(self.__dict__)


def run_algorithm(key, cube, tables, timeout=5.0,
                  two_phase_solver=None, **opts):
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


def run_all(cube, tables, timeout=5.0, keys=None):
    from search import TwoPhaseSolver
    keys = keys or COURSE_ALGORITHMS + ["twophase"]
    tp = TwoPhaseSolver(tables) if "twophase" in keys else None
    return [run_algorithm(k, cube, tables, timeout=timeout, two_phase_solver=tp) for k in keys]
