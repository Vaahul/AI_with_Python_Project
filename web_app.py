#!/usr/bin/env python3
"""
web_app.py - visual front-end for the course algorithms (standard library only).

    python web_app.py                 # then open http://127.0.0.1:8000
    python web_app.py --port 8080 --timeout-max 30

The page (web/index.html) draws the cube net, lets you pick an algorithm, runs it with a
time budget, animates the returned solution move by move, and compares all algorithms on
the same scramble.  The server does the search; the browser only draws.

JSON API
--------
GET /api/random?length=25                      -> {"scramble": "..."}
GET /api/cube?scramble=...                     -> {"facelets": [54 ints], "valid": bool, "message": str}
GET /api/solve?scramble=...&algo=astar&timeout=5
                                               -> {"result": {...}, "frames": [[54 ints], ...]}
GET /api/compare?scramble=...&timeout=5        -> {"results": [{...}, ...]}
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from ai_solvers import ALGORITHMS, COURSE_ALGORITHMS, run_algorithm, run_all
from cube import VERIFY_MESSAGES, CubieCube, random_scramble
from main import parse_input
from tables import load_tables

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX_HTML = os.path.join(HERE, "web", "index.html")
MAX_SCRAMBLE_CHARS = 400

TABLES = None          # loaded once in main()
TIMEOUT_MAX = 30.0


def _parse_cube(text: str) -> CubieCube:
    if not text or not text.strip():
        raise ValueError("enter a scramble, e.g. R U R' U' F2 D")
    if len(text) > MAX_SCRAMBLE_CHARS:
        raise ValueError("scramble is too long")
    cube = parse_input(text)
    err = cube.verify()
    if err:
        raise ValueError(VERIFY_MESSAGES[err])
    return cube


def _clamp_timeout(raw: str | None) -> float:
    try:
        t = float(raw) if raw else 5.0
    except ValueError:
        raise ValueError("timeout must be a number")
    return max(0.5, min(t, TIMEOUT_MAX))


def _frames(scramble_cube: CubieCube, moves: list[str]) -> list[list[int]]:
    """Facelet colours after every move of the solution (frame 0 = the scramble)."""
    from cube import MOVE_NAMES
    index = {name: i for i, name in enumerate(MOVE_NAMES)}
    cube = scramble_cube
    frames = [cube.to_facelets()]
    for name in moves:
        cube = cube.apply_move(index[name])
        frames.append(cube.to_facelets())
    return frames


class Handler(BaseHTTPRequestHandler):
    server_version = "CourseSolver/1.0"

    # ---------------------------------------------------------------- helpers
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, msg: str, code: int = 400) -> None:
        self._json({"error": msg}, code)

    def log_message(self, fmt, *args):            # keep the console quiet
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ----------------------------------------------------------------- routes
    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path in ("/", "/index.html"):
                with open(INDEX_HTML, "rb") as fh:
                    return self._send(200, fh.read(), "text/html; charset=utf-8")
            if url.path == "/api/random":
                length = max(1, min(int(q.get("length", 25)), 60))
                return self._json({"scramble": random_scramble(length)})
            if url.path == "/api/algorithms":
                return self._json({"algorithms": [
                    {"key": k, "label": ALGORITHMS[k].label, "topic": ALGORITHMS[k].course_topic}
                    for k in COURSE_ALGORITHMS + ["twophase"]]})
            if url.path == "/api/cube":
                cube = _parse_cube(q.get("scramble", ""))
                return self._json({"facelets": cube.to_facelets(), "valid": True, "message": ""})
            if url.path == "/api/solve":
                cube = _parse_cube(q.get("scramble", ""))
                key = q.get("algo", "astar")
                if key not in ALGORITHMS:
                    return self._error(f"unknown algorithm {key!r}")
                timeout = _clamp_timeout(q.get("timeout"))
                res = run_algorithm(key, cube, TABLES, timeout=timeout)
                frames = _frames(cube, res.moves) if res.solved else [cube.to_facelets()]
                return self._json({"result": res.to_dict(), "frames": frames})
            if url.path == "/api/compare":
                cube = _parse_cube(q.get("scramble", ""))
                timeout = _clamp_timeout(q.get("timeout"))
                results = run_all(cube, TABLES, timeout=timeout)
                return self._json({"results": [r.to_dict() for r in results]})
            return self._error("not found", 404)
        except ValueError as exc:
            return self._error(str(exc))
        except Exception as exc:                  # never leak a traceback to the browser
            sys.stderr.write(f"internal error: {exc!r}\n")
            return self._error("internal error", 500)


def main(argv=None):
    global TABLES, TIMEOUT_MAX
    ap = argparse.ArgumentParser(description="Visual interface for the course search algorithms.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--timeout-max", type=float, default=30.0,
                    help="largest time budget a browser request may ask for (seconds)")
    ap.add_argument("--cache-dir", default=None)
    args = ap.parse_args(argv)
    TIMEOUT_MAX = args.timeout_max
    TABLES = load_tables(args.cache_dir, verbose=True)
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Open http://{args.host}:{args.port} in your browser (Ctrl+C to stop).", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
