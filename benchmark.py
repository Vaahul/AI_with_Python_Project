#!/usr/bin/env python3
"""
benchmark.py - compare the course search algorithms on identical, seeded scrambles.

    python benchmark.py                                # default: depths 2..12, 5 trials, 5 s each
    python benchmark.py --depths 2 4 6 --trials 3      # quick run
    python benchmark.py --timeout 10 --out results

Every algorithm sees exactly the same scrambles (same seed), so differences come from the
algorithms, not the luck of the draw.  Outputs (in --out):

    benchmark.csv     one row per (algorithm, scramble)
    summary.md        per-depth table: solved rate, median time, states, solution quality
    *.png             plots, only if matplotlib is installed

Metrics
-------
time_ms           wall-clock time; a timed-out run is recorded with its full time budget
states_generated  successor states evaluated (the "explored states" measure)
stored_states     peak number of states held in memory (the memory measure)
length            moves in the returned solution; `optimal` says whether it is provably shortest
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import statistics
import sys
import time
from collections import defaultdict

from ai_solvers import ALGORITHMS, COURSE_ALGORITHMS, run_all
from cube import random_scramble, scramble_to_cube
from tables import load_tables

ALL_KEYS = COURSE_ALGORITHMS + ["twophase"]


def make_scrambles(depths, trials, seed):
    """Deterministic scrambles: one list per depth, shared by all algorithms."""
    out = {}
    for d in depths:
        for t in range(trials):
            rng = random.Random(f"{seed}-{d}-{t}")
            out[(d, t)] = random_scramble(d, rng=rng)
    return out


def run_benchmark(depths, trials, timeout, seed, keys, tables, log=print):
    scrambles = make_scrambles(depths, trials, seed)
    rows = []
    total = len(scrambles) * len(keys)
    done = 0
    for (d, t), scr in sorted(scrambles.items()):
        cube = scramble_to_cube(scr)
        for res in run_all(cube, tables, timeout=timeout, keys=keys):
            done += 1
            rows.append({
                "algorithm": res.key,
                "label": res.algorithm,
                "scramble_length": d,
                "trial": t,
                "scramble": scr,
                "status": res.status,
                "solved": int(res.solved),
                "length": res.length if res.length is not None else "",
                "optimal": int(res.optimal),
                "time_ms": res.time_ms,
                "states_generated": res.states_generated,
                "stored_states": res.stored_states,
                "verified": int(res.verified),
                "excess": "",
            })
            log(f"  [{done:>3}/{total}] depth {d:>2} trial {t}  {res.key:<9} "
                f"{res.status:<9} len={res.length!s:<4} {res.time_ms:9.1f} ms  "
                f"states={res.states_generated:,}")
    return rows


def write_csv(rows, path):
    if not rows:
        return
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def add_excess(rows):
    """excess = moves above the optimal length, using A* (provably optimal) as the reference."""
    best = {(r["scramble_length"], r["trial"]): r["length"]
            for r in rows if r["algorithm"] == "astar" and r["solved"]}
    for r in rows:
        ref = best.get((r["scramble_length"], r["trial"]))
        r["excess"] = (r["length"] - ref) if (r["solved"] and ref is not None) else ""
    return rows


def summarise(rows, timeout, keys, depths):
    """Aggregate per (algorithm, depth). Returns dict[(key, depth)] -> metrics."""
    groups = defaultdict(list)
    for r in rows:
        groups[(r["algorithm"], r["scramble_length"])].append(r)
    stats = {}
    for key in keys:
        for d in depths:
            g = groups.get((key, d), [])
            if not g:
                continue
            solved = [r for r in g if r["solved"]]
            times = [r["time_ms"] for r in g]          # timeouts count at the full budget
            stats[(key, d)] = {
                "n": len(g),
                "solved_rate": len(solved) / len(g),
                "median_time_ms": statistics.median(times),
                "median_states": statistics.median(r["states_generated"] for r in g),
                "median_stored": statistics.median(r["stored_states"] for r in g),
                "median_len": (statistics.median(r["length"] for r in solved)
                               if solved else None),
                "optimal_rate": (sum(r["optimal"] for r in solved) / len(solved)
                                 if solved else None),
                "median_excess": (statistics.median(r["excess"] for r in solved if r["excess"] != "")
                                  if any(r["excess"] != "" for r in solved) else None),
                "all_verified": all(r["verified"] for r in solved),
            }
    return stats


def fmt(v, spec):
    return "-" if v is None else format(v, spec)


def write_summary(stats, keys, depths, timeout, trials, path):
    lines = [
        "# Benchmark summary",
        "",
        f"Scrambles per depth: {trials}.  Time budget per run: {timeout:g} s "
        f"(timed-out runs count as the full budget in the time column).",
        "",
        "Columns: **solved** = share of runs that returned a valid solution; **time** = median "
        "wall-clock ms; **states** = median successor states generated; **stored** = median peak "
        "number of states held in memory; **len** = median solution length; **opt** = share of "
        "solved runs proven shortest; **extra moves** = median (solution length minus the optimal "
        "length from A* on the same scramble), over solved runs.",
        "",
    ]
    for d in depths:
        lines += [f"## Scramble length {d}", "",
                  "| algorithm | solved | time (ms) | states | stored | len | opt | extra moves |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for key in keys:
            s = stats.get((key, d))
            if not s:
                continue
            lines.append(
                f"| {ALGORITHMS[key].label} | {s['solved_rate']*100:.0f}% | "
                f"{s['median_time_ms']:,.1f} | {s['median_states']:,.0f} | "
                f"{s['median_stored']:,.0f} | {fmt(s['median_len'], '.0f')} | "
                f"{fmt(None if s['optimal_rate'] is None else s['optimal_rate']*100, '.0f')}"
                f"{'' if s['optimal_rate'] is None else '%'} | "
                f"{fmt(s['median_excess'], '+.0f')} |")
        lines.append("")
    with open(path, "w") as fh:
        fh.write("\n".join(lines))


def make_plots(stats, keys, depths, outdir, log=print):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        log("matplotlib not installed: skipping plots (pip install matplotlib to enable).")
        return
    panels = [
        ("median_time_ms", "Median time (ms, log scale)", True),
        ("median_states", "Median states generated (log scale)", True),
        ("solved_rate", "Share of runs solved", False),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    for ax, (metric, title, logy) in zip(axes, panels):
        for key in keys:
            xs, ys = [], []
            for d in depths:
                s = stats.get((key, d))
                if s:
                    xs.append(d)
                    ys.append(s[metric] * (100 if metric == "solved_rate" else 1))
            if xs:
                ax.plot(xs, ys, marker="o", label=ALGORITHMS[key].label,
                        linestyle="--" if key == "twophase" else "-")
        ax.set_title(title)
        ax.set_xlabel("scramble length (moves)")
        if logy:
            ax.set_yscale("log")
        ax.grid(alpha=0.3)
    axes[2].set_ylabel("%")
    axes[2].set_ylim(-5, 105)
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    path = os.path.join(outdir, "comparison.png")
    fig.savefig(path, dpi=120)
    log(f"plot written to {path}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare the course search algorithms on the cube.")
    ap.add_argument("--depths", type=int, nargs="+", default=[2, 4, 6, 8, 10, 12])
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=5.0, help="seconds per run")
    ap.add_argument("--seed", type=int, default=2024)
    ap.add_argument("--algorithms", nargs="+", default=ALL_KEYS, choices=ALL_KEYS)
    ap.add_argument("--out", default="results")
    ap.add_argument("--cache-dir", default=None)
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    tables = load_tables(args.cache_dir, verbose=False)
    print(f"Benchmark: depths {args.depths}, {args.trials} trials, {args.timeout:g} s per run, "
          f"algorithms {args.algorithms}", flush=True)
    t0 = time.perf_counter()
    rows = run_benchmark(args.depths, args.trials, args.timeout, args.seed,
                         args.algorithms, tables, log=print)
    rows = add_excess(rows)
    write_csv(rows, os.path.join(args.out, "benchmark.csv"))  # includes the excess column
    stats = summarise(rows, args.timeout, args.algorithms, args.depths)
    write_summary(stats, args.algorithms, args.depths, args.timeout, args.trials,
                  os.path.join(args.out, "summary.md"))
    make_plots(stats, args.algorithms, args.depths, args.out)
    bad = [r for r in rows if r["solved"] and not r["verified"]]
    print(f"\nFinished in {time.perf_counter() - t0:.0f} s.  Results in {args.out}/")
    if bad:
        print(f"ERROR: {len(bad)} returned solutions did not solve the cube.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
