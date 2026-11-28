from time import perf_counter

from cube import MOVE_CP, MOVE_EP, MOVE_NAMES, PHASE2_MOVES, perm_rank, VERIFY_MESSAGES

NONE_FACE = 6


# skips moves that are pointless after the last one (R R, U D U ...)
def _allowed(last, face):
    if last == NONE_FACE:
        return True
    if face == last:
        return False
    if face % 3 == last % 3 and face < last:
        return False
    return True


NEXT1 = tuple(tuple((m, m // 3) for m in range(18) if _allowed(last, m // 3))
              for last in range(7))
NEXT2 = tuple(tuple((j, mv // 3) for j, mv in enumerate(PHASE2_MOVES) if _allowed(last, mv // 3))
              for last in range(7))
NON_G1 = tuple(m not in PHASE2_MOVES for m in range(18))


class _Timeout(Exception):
    pass


class _LevelDone(Exception):
    pass


class Solution:
    def __init__(self, moves, length, elapsed_ms, nodes, phase1_len):
        self.moves = moves
        self.length = length
        self.elapsed_ms = elapsed_ms
        self.nodes = nodes
        self.phase1_len = phase1_len

    def __str__(self):
        return " ".join(MOVE_NAMES[m] for m in self.moves) or "(already solved)"


class SearchResult:
    def __init__(self):
        self.best = None
        self.solutions = []
        self.exhausted = False
        self.timed_out = False
        self.nodes = 0
        self.elapsed_ms = 0.0


class TwoPhaseSolver:
    def __init__(self, tables):
        self.t = tables

    def solve(self, cube, timeout=5.0, max_length=30,
              on_solution=None,
              first_d2_cap=12, verify=True):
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
        path = [0] * 64
        path2 = [0] * 32

        nodes = 0
        bound = max_length
        cap_active = True
        found_under_cap = False
        found_level = 0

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
                if nrem == 0:
                    return True
                if p2(ncp, nud, nsl, face, nrem, depth + 1):
                    return True
            return False

        def run_phase2(d1, last_face):
            nonlocal nodes, bound, cap_active, found_under_cap, found_level
            nodes += 1
            max_d2 = bound - d1
            if cap_active and max_d2 > first_d2_cap:
                max_d2 = first_d2_cap
            if max_d2 < 0:
                return
            cp, ep = start_cp, start_ep
            for i in range(d1):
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
            while d2 <= max_d2:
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
            bound = total - 1
            if cap_active:
                cap_active = False
                found_under_cap = True
                found_level = d1
            if on_solution is not None:
                on_solution(sol)
            if bound < d1:
                raise _LevelDone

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
                if nrem == 0:
                    if NG1[m]:
                        run_phase2(depth + 1, face)
                else:
                    p1(nt, nf, ns, face, nrem, depth + 1)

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
                if found_under_cap:
                    found_under_cap = False
                    if found_level - 2 >= h0:
                        revisit_end, resume, d1 = found_level - 2, found_level + 1, h0
                        continue
                elif cap_active and d1 >= h0 + 3:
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
