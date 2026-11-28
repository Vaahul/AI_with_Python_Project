"""
tables.py - move-transition tables and pruning (heuristic) tables for the two-phase solver.

Phase 1 (target G1):                       coordinates  twist(2187)  flip(2048)  slice(495)
    move tables      : twist_move[2187][18]  flip_move[2048][18]  slice_move[495][18]
    pruning tables   : flip-slice  (2048*495)    index = slice * 2048 + flip
                       twist-slice (2187*495)    index = slice * 2187 + twist
                       flip-twist  (2187*2048)   index = twist * 2048 + flip
Phase 2 (G1 -> solved, 10 moves):          coordinates  cperm(40320)  udperm(40320)  sperm(24)
    move tables      : cp_move[40320][10]  ud_move[40320][10]  slice2_move[24][10]
    pruning tables   : slice-cperm  (24*40320)   index = sperm * 40320 + cperm
                       slice-udperm (24*40320)   index = sperm * 40320 + udperm

All tables are generated with vectorised numpy code and BFS, then stored in one
uncompressed .npz file (~12 MB).  Later runs just load it (well under a second).

`load_tables()` returns a `Tables` object whose members are plain Python
lists / bytes objects: that is what the pure-Python hot loop indexes fastest
(numpy scalar indexing is several times slower than list / bytes indexing).
"""

from __future__ import annotations

import os
import sys
import time
from itertools import combinations, permutations
from math import comb
from pathlib import Path

import numpy as np

from cube import MOVE_CO, MOVE_CP, MOVE_EO, MOVE_EP, N_MOVES, PHASE2_MOVES

TABLE_VERSION = 3

N_TWIST = 2187
N_FLIP = 2048
N_SLICE = 495
N_PERM8 = 40320
N_SPERM = 24
N_P2_MOVES = len(PHASE2_MOVES)

_MCP = np.array(MOVE_CP, dtype=np.int64)     # (18, 8)
_MCO = np.array(MOVE_CO, dtype=np.int64)
_MEP = np.array(MOVE_EP, dtype=np.int64)     # (18, 12)
_MEO = np.array(MOVE_EO, dtype=np.int64)

_NAMES = ("twist_move", "flip_move", "slice_move", "cp_move", "ud_move", "slice2_move",
          "prune_flipslice", "prune_twistslice", "prune_fliptwist",
          "prune_slice_cp", "prune_slice_ud")


# --------------------------------------------------------------------------- #
# Move tables
# --------------------------------------------------------------------------- #
def _build_twist_move() -> np.ndarray:
    t = np.arange(N_TWIST)
    co = np.zeros((N_TWIST, 8), dtype=np.int64)
    for i in range(6, -1, -1):
        co[:, i] = t % 3
        t //= 3
    co[:, 7] = (-co[:, :7].sum(axis=1)) % 3
    weights = 3 ** np.arange(6, -1, -1)
    out = np.empty((N_TWIST, N_MOVES), dtype=np.int16)
    for m in range(N_MOVES):
        new = (co[:, _MCP[m]] + _MCO[m]) % 3
        out[:, m] = new[:, :7] @ weights
    return out


def _build_flip_move() -> np.ndarray:
    t = np.arange(N_FLIP)
    eo = np.zeros((N_FLIP, 12), dtype=np.int64)
    for i in range(10, -1, -1):
        eo[:, i] = t % 2
        t //= 2
    eo[:, 11] = eo[:, :11].sum(axis=1) % 2
    weights = 2 ** np.arange(10, -1, -1)
    out = np.empty((N_FLIP, N_MOVES), dtype=np.int16)
    for m in range(N_MOVES):
        new = (eo[:, _MEP[m]] + _MEO[m]) % 2
        out[:, m] = new[:, :11] @ weights
    return out


_BINOM = np.array([[comb(n, k) for k in range(5)] for n in range(12)], dtype=np.int64)


def _slice_coords(masks: np.ndarray) -> np.ndarray:
    """Vectorised twin of CubieCube.slice_coord for 0/1 masks of shape (N, 12)."""
    cum = np.cumsum(masks, axis=1)
    contrib = masks * _BINOM[np.arange(12)[None, :], cum]
    return 494 - contrib.sum(axis=1)


def _build_slice_move() -> np.ndarray:
    combos = np.array(list(combinations(range(12), 4)))               # (495, 4)
    masks = np.zeros((N_SLICE, 12), dtype=np.int64)
    masks[np.arange(N_SLICE)[:, None], combos] = 1
    by_coord = np.empty_like(masks)
    by_coord[_slice_coords(masks)] = masks                            # row index == coordinate
    out = np.empty((N_SLICE, N_MOVES), dtype=np.int16)
    for m in range(N_MOVES):
        out[:, m] = _slice_coords(by_coord[:, _MEP[m]])
    return out


def _perm_rank_np(p: np.ndarray) -> np.ndarray:
    """Vectorised lexicographic rank of the rows of p (identity -> 0)."""
    n = p.shape[1]
    rank = np.zeros(p.shape[0], dtype=np.int64)
    fact = 1
    for i in range(n - 2, -1, -1):
        fact *= n - 1 - i
        rank += (p[:, i + 1:] < p[:, i:i + 1]).sum(axis=1) * fact
    return rank


_PERMS8 = np.array(list(permutations(range(8))), dtype=np.int8)       # lexicographic order
_PERMS4 = np.array(list(permutations(range(4))), dtype=np.int8)


def _build_phase2_moves():
    cp = np.empty((N_PERM8, N_P2_MOVES), dtype=np.uint16)
    ud = np.empty((N_PERM8, N_P2_MOVES), dtype=np.uint16)
    sl = np.empty((N_SPERM, N_P2_MOVES), dtype=np.uint8)
    for j, m in enumerate(PHASE2_MOVES):
        assert _MEP[m][:8].max() < 8 and _MEP[m][8:].min() >= 8      # G1 move
        cp[:, j] = _perm_rank_np(_PERMS8[:, _MCP[m]])
        ud[:, j] = _perm_rank_np(_PERMS8[:, _MEP[m][:8]])
        sl[:, j] = _perm_rank_np(_PERMS4[:, _MEP[m][8:] - 8])
    return cp, ud, sl


# --------------------------------------------------------------------------- #
# Pruning tables (breadth-first search over a pair of coordinates)
# --------------------------------------------------------------------------- #
def _bfs_prune(move_a: np.ndarray, move_b: np.ndarray, n_moves: int) -> np.ndarray:
    """
    dist[a * size_b + b] = number of moves needed to bring the coordinate pair
    (a, b) to (0, 0).  255 marks unreachable pairs.  Move sets are closed under
    inversion, so BFS from the goal gives the exact distance to the goal.
    """
    size_a, size_b = move_a.shape[0], move_b.shape[0]
    dist = np.full(size_a * size_b, 255, dtype=np.uint8)
    dist[0] = 0
    frontier = np.array([0], dtype=np.int64)
    depth = 0
    while frontier.size:
        a = frontier // size_b
        b = frontier - a * size_b
        for m in range(n_moves):
            ni = move_a[a, m].astype(np.int64) * size_b + move_b[b, m]
            ni = ni[dist[ni] == 255]
            dist[ni] = depth + 1
        depth += 1
        frontier = np.flatnonzero(dist == depth)
    return dist


# --------------------------------------------------------------------------- #
# Generation + cache
# --------------------------------------------------------------------------- #
def generate_tables(verbose: bool = True) -> dict:
    log = (lambda s: print(s, file=sys.stderr, flush=True)) if verbose else (lambda s: None)
    t0 = time.perf_counter()
    out = {}

    def step(name, fn):
        t = time.perf_counter()
        res = fn()
        log(f"  {name:<34s} {time.perf_counter() - t:6.2f}s")
        return res

    log("Generating tables (first run only) ...")
    out["twist_move"] = step("twist move table", _build_twist_move)
    out["flip_move"] = step("flip move table", _build_flip_move)
    out["slice_move"] = step("UD-slice move table", _build_slice_move)
    out["cp_move"], out["ud_move"], out["slice2_move"] = step("phase-2 move tables", _build_phase2_moves)

    tw, fl, sl = out["twist_move"], out["flip_move"], out["slice_move"]
    out["prune_flipslice"] = step("prune: flip x slice", lambda: _bfs_prune(sl, fl, N_MOVES))
    out["prune_twistslice"] = step("prune: twist x slice", lambda: _bfs_prune(sl, tw, N_MOVES))
    out["prune_fliptwist"] = step("prune: flip x twist", lambda: _bfs_prune(tw, fl, N_MOVES))
    out["prune_slice_cp"] = step("prune (phase 2): slice x cperm",
                                 lambda: _bfs_prune(out["slice2_move"], out["cp_move"], N_P2_MOVES))
    out["prune_slice_ud"] = step("prune (phase 2): slice x udperm",
                                 lambda: _bfs_prune(out["slice2_move"], out["ud_move"], N_P2_MOVES))
    log(f"Tables generated in {time.perf_counter() - t0:.1f}s")
    return out


def default_cache_dir() -> Path:
    return Path(os.environ.get("KOCIEMBA_CACHE", Path(__file__).resolve().parent / "table_cache"))


def _cache_file(cache_dir: Path) -> Path:
    return cache_dir / f"kociemba_tables_v{TABLE_VERSION}.npz"


def _save(arrays: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + f".{os.getpid()}.tmp.npz")
    np.savez(tmp, version=np.array([TABLE_VERSION]), **arrays)    # uncompressed -> fast load
    os.replace(tmp, path)


def _load(path: Path):
    with np.load(path) as z:
        if int(z["version"][0]) != TABLE_VERSION:
            return None
        arrays = {n: z[n] for n in _NAMES}
    exp = {"twist_move": (N_TWIST, N_MOVES), "flip_move": (N_FLIP, N_MOVES),
           "slice_move": (N_SLICE, N_MOVES), "cp_move": (N_PERM8, N_P2_MOVES),
           "ud_move": (N_PERM8, N_P2_MOVES), "slice2_move": (N_SPERM, N_P2_MOVES),
           "prune_flipslice": (N_FLIP * N_SLICE,), "prune_twistslice": (N_TWIST * N_SLICE,),
           "prune_fliptwist": (N_TWIST * N_FLIP,), "prune_slice_cp": (N_SPERM * N_PERM8,),
           "prune_slice_ud": (N_SPERM * N_PERM8,)}
    if any(arrays[n].shape != s for n, s in exp.items()):
        return None
    return arrays


class Tables:
    """Hot-path friendly view of the tables (python lists + bytes)."""

    def __init__(self, a: dict):
        # Row-per-state lists: row = TW[t]; row[m] is the successor coordinate.
        self.twist_move = a["twist_move"].tolist()
        self.flip_move = a["flip_move"].tolist()
        self.slice_move = a["slice_move"].tolist()
        self.cp_move = a["cp_move"].tolist()
        self.ud_move = a["ud_move"].tolist()
        self.slice2_move = a["slice2_move"].tolist()
        # Pruning tables as immutable bytes: b[i] returns a small int, very fast.
        self.prune_flipslice = a["prune_flipslice"].tobytes()
        self.prune_twistslice = a["prune_twistslice"].tobytes()
        self.prune_fliptwist = a["prune_fliptwist"].tobytes()
        self.prune_slice_cp = a["prune_slice_cp"].tobytes()
        self.prune_slice_ud = a["prune_slice_ud"].tobytes()
        self.arrays = a                                              # numpy originals (tests / stats)


def load_tables(cache_dir=None, verbose: bool = True, rebuild: bool = False) -> Tables:
    """Load the tables from disk, (re)generating and caching them when necessary."""
    cache_dir = Path(cache_dir) if cache_dir else default_cache_dir()
    path = _cache_file(cache_dir)
    arrays = None
    if not rebuild and path.exists():
        try:
            arrays = _load(path)
        except Exception as exc:                                       # corrupt / truncated file
            if verbose:
                print(f"Ignoring unreadable table cache ({exc}); rebuilding.", file=sys.stderr)
    if arrays is None:
        arrays = generate_tables(verbose)
        try:
            _save(arrays, path)
            if verbose:
                print(f"Tables cached in {path}", file=sys.stderr)
        except OSError as exc:
            if verbose:
                print(f"Warning: could not write table cache ({exc}).", file=sys.stderr)
    return Tables(arrays)
