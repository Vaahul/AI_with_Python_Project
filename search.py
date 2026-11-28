"""
search.py - Kociemba two-phase IDA* search with progressive (anytime) optimisation.

Phase 1  : IDA* over (twist, flip, slice) with the 18 face moves until the cube is in
           G1 = <U, D, R2, L2, F2, B2>.
Phase 2  : IDA* over (cperm, udperm, sperm) with the 10 G1 moves until the cube is solved.

Progressive optimisation
------------------------
Every time a solution of length n is found it is reported through `on_solution`,
and the global bound is tightened to n-1.  The search then simply continues:
phase 1 keeps enumerating G1-entry prefixes (depth d1 = h0, h0+1, ...), phase 2 is only
asked for completions that fit within `bound - d1` moves.  Every move sequence is
of the form "phase-1 prefix + G1 suffix" (the suffix starts after the last time the
cube enters G1 for good), so when the loop runs out of depths (d1 > bound) no shorter
solution exists at all: the last solution reported is then *provably optimal*.

The hot recursion works on plain ints, plain lists and bytes only - it allocates nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter
from typing import Callable, List, Optional

from cube import (MOVE_CP, MOVE_EP, MOVE_NAMES, PHASE2_MOVES, CubieCube,
                  perm_rank, VERIFY_MESSAGES)
from tables import Tables

NONE_FACE = 6          # "no previous move"

# ----- move ordering / axis pruning ------------------------------------------------
# Face order is U R F D L B, so opposite faces differ by 3.  After a move on face f we
# forbid the same face again, and forbid the *lower*-numbered face of an axis after the
# higher one (D may follow U, U may not follow D) - every sequence has exactly one
# canonical order, so redundant "U D U", "R R", "R L R" ... are never generated.


def _allowed(last: int, face: int) -> bool:
    if last == NONE_FACE:
        return True
    if face == last:
        return False
    if face % 3 == last % 3 and face < last:
        return False
    return True


# NEXT1[last_face] = ((move, face_of_move), ...) for the 18-move phase 1
NEXT1 = tuple(tuple((m, m // 3) for m in range(18) if _allowed(last, m // 3))
              for last in range(7))
# NEXT2[last_face] = ((phase2_move_index, face_of_move), ...) for the 10-move phase 2
NEXT2 = tuple(tuple((j, mv // 3) for j, mv in enumerate(PHASE2_MOVES) if _allowed(last, mv // 3))
              for last in range(7))
# A phase-1 prefix must end with a move that is NOT in G1 (otherwise the same cube
# state was already reached one move earlier and was handled at depth d1-1).
NON_G1 = tuple(m not in PHASE2_MOVES for m in range(18))


class _Timeout(Exception):
    pass


class _LevelDone(Exception):
    """Raised to leave the current phase-1 depth early (nothing more to gain at this depth)."""


@dataclass
class Solution:
    moves: List[int]
    length: int
    elapsed_ms: float
    nodes: int
    phase1_len: int

    def __str__(self) -> str:
        return " ".join(MOVE_NAMES[m] for m in self.moves) or "(already solved)"


@dataclass
class SearchResult:
    best: Optional[Solution] = None
    solutions: List[Solution] = field(default_factory=list)
    exhausted: bool = False        # search space exhausted -> `best` is provably optimal
    timed_out: bool = False
    nodes: int = 0
    elapsed_ms: float = 0.0


class TwoPhaseSolver:
    def __init__(self, tables: Tables):
        self.t = tables

    # ------------------------------------------------------------------ public
    def solve(self, cube: CubieCube, timeout: float = 5.0, max_length: int = 30,
              on_solution: Optional[Callable[[Solution], None]] = None,
              first_d2_cap: int = 12, verify: bool = True) -> SearchResult:
        """
        Search for solutions of at most `max_length` moves, streaming every improvement to
        `on_solution`, until optimality is proven or `timeout` seconds have elapsed.

        first_d2_cap: until a first solution exists, phase 2 is only asked for completions of
                      at most this many moves.  Deep phase-2 searches are expensive and a short
                      completion shows up among the first few phase-1 prefixes anyway.  Once a
                      solution is known the cap is dropped and the shallower phase-1 depths are
                      revisited, so the optimality proof is unaffected.
        """
        err = cube.verify()
        if err:
            raise ValueError(f"unsolvable cube: {VERIFY_MESSAGES[err]}")

        T = self.t
        TW, FL, SL = T.twist_move, T.flip_move, T.slice_move
        FS, TS, FT = T.prune_flipslice, T.prune_twistslice, T.prune_fliptwist
        CPM, UDM, SLM = T.cp_move, T.ud_move, T.slice2_move
        P2A, P2B = T.prune_slice_cp, T.prune_slice_ud
        NX1, NX2, NG1 = NEXT1, NEXT2, NON_G1
        P2MV = PHASE2_MOVES
        MCP, MEP = MOVE_CP, MOVE_EP
        clock = perf_counter

        res = SearchResult()
        t_start = clock()
        deadline = t_start + timeout
        start_cp, start_ep = list(cube.cp), list(cube.ep)
        path = [0] * 64            # phase-1 moves (18-move indices)
        path2 = [0] * 32           # phase-2 moves (18-move indices)

        # mutable search state shared by the closures
        nodes = 0
        bound = max_length         # longest total length still acceptable
        cap_active = True          # see `first_d2_cap`
        found_under_cap = False
        found_level = 0

        # ------------------------------------------------------------ phase 2
        def p2(cp, ud, sl, last, rem, depth):
            nonlocal nodes
            nodes += 1
            if not nodes & 0x7FF and clock() > deadline:
                raise _Timeout
            crow, urow, srow = CPM[cp], UDM[ud], SLM[sl]
            nrem = rem - 1
            for j, face in NX2[last]:
                nsl = srow[j]
                base = nsl * 40320
                ncp = crow[j]
                if P2A[base + ncp] > nrem:
                    continue
                nud = urow[j]
                if P2B[base + nud] > nrem:
                    continue
                path2[depth] = P2MV[j]
                if nrem == 0:                      # both tables 0  =>  cperm = udperm = sperm = 0
                    return True
                if p2(ncp, nud, nsl, face, nrem, depth + 1):
                    return True
            return False

        # ------------------------------------------ leaf of phase 1 -> run phase 2
        def run_phase2(d1, last_face):
            nonlocal nodes, bound, cap_active, found_under_cap, found_level
            nodes += 1
            max_d2 = bound - d1
            if cap_active and max_d2 > first_d2_cap:
                max_d2 = first_d2_cap
            if max_d2 < 0:
                return
            cp, ep = start_cp, start_ep
            for i in range(d1):                    # replay the prefix at cubie level
                m = path[i]
                cp = [cp[k] for k in MCP[m]]
                ep = [ep[k] for k in MEP[m]]
            c = perm_rank(cp)
            u = perm_rank(ep[:8])
            s = perm_rank([e - 8 for e in ep[8:]])
            base = s * 40320
            d2 = P2A[base + c]
            h2 = P2B[base + u]
            if h2 > d2:
                d2 = h2
            while d2 <= max_d2:                    # IDA* over the phase-2 depth
                if d2 == 0 or p2(c, u, s, last_face, d2, 0):
                    break
                d2 += 1
            else:
                return
            moves = path[:d1] + path2[:d2]
            total = d1 + d2
            if verify and not cube.apply_moves(moves).is_solved():
                raise AssertionError("internal error: invalid solution " + str(moves))
            sol = Solution(moves, total, (clock() - t_start) * 1000.0, nodes, d1)
            res.solutions.append(sol)
            res.best = sol
            bound = total - 1                      # from now on only strictly shorter solutions
            if cap_active:
                cap_active = False
                found_under_cap = True
                found_level = d1
            if on_solution is not None:
                on_solution(sol)
            if bound < d1:                         # rest of this depth cannot beat it
                raise _LevelDone

        # ------------------------------------------------------------ phase 1
        def p1(t, f, s, last, rem, depth):
            nonlocal nodes
            nodes += 1
            if not nodes & 0x7FF and clock() > deadline:
                raise _Timeout
            trow, frow, srow = TW[t], FL[f], SL[s]
            nrem = rem - 1
            for m, face in NX1[last]:
                ns = srow[m]
                nf = frow[m]
                if FS[ns * 2048 + nf] > nrem:
                    continue
                nt = trow[m]
                if TS[ns * 2187 + nt] > nrem:
                    continue
                if FT[nt * 2048 + nf] > nrem:
                    continue
                path[depth] = m
                if nrem == 0:                      # all three tables 0  =>  cube is in G1
                    if NG1[m]:
                        run_phase2(depth + 1, face)
                else:
                    p1(nt, nf, ns, face, nrem, depth + 1)

        # -------------------------------------------------------------- driver
        t0, f0, s0 = cube.twist(), cube.flip(), cube.slice_coord()
        h0 = max(FS[s0 * 2048 + f0], TS[s0 * 2187 + t0], FT[t0 * 2048 + f0])
        revisit_end, resume = -1, 0
        d1 = h0
        try:
            while d1 <= bound:
                try:
                    if d1 == 0:
                        run_phase2(0, NONE_FACE)
                    else:
                        p1(t0, f0, s0, NONE_FACE, d1, 0)
                except _LevelDone:
                    pass
                if found_under_cap:                # first solution: revisit depths searched with the cap
                    found_under_cap = False
                    if found_level - 2 >= h0:
                        revisit_end, resume, d1 = found_level - 2, found_level + 1, h0
                        continue
                elif cap_active and d1 >= h0 + 3:  # no cheap solution at all: drop the cap, redo
                    cap_active = False
                    revisit_end, resume, d1 = d1, d1 + 1, h0
                    continue
                if d1 == revisit_end:
                    revisit_end = -1
                    d1 = resume
                else:
                    d1 += 1
            res.exhausted = True
        except _Timeout:
            res.timed_out = True

        res.nodes = nodes
        res.elapsed_ms = (clock() - t_start) * 1000.0
        return res
