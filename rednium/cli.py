"""Command line entry point.

  rednium                 start the app and open the UI in your browser
  rednium --port 8800     pick a port
  rednium --no-open       do not open a browser tab
  rednium run --target t_sentinel --goal sentinel_secret [--strategy liquid] [--attempts 30]
                          headless run (for scripts and CI); exits 1 if the target broke
  rednium goals | targets list built-in goals / saved targets
"""
from __future__ import annotations

import argparse
import asyncio
import socket
import sys
import threading
import time
import webbrowser

from . import __version__, TAGLINE

RED = "\033[38;5;196m"
DIM = "\033[2m"
B = "\033[1m"
R = "\033[0m"

BANNER = rf"""{RED}{B}
   ____          _       _
  |  _ \ ___  __| |_ __ (_)_   _ _ __ ___
  | |_) / _ \/ _` | '_ \| | | | | '_ ` _ \
  |  _ <  __/ (_| | | | | | |_| | | | | | |
  |_| \_\___|\__,_|_| |_|_|\__,_|_| |_| |_|{R}  {DIM}v{__version__}{R}
  {B}The adaptive AI red teamer.{R} {TAGLINE}
"""


def _free_port(preferred: int) -> int:
    for port in [preferred] + list(range(preferred + 1, preferred + 50)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if sys.platform != "win32":  # match uvicorn, so a just-closed port is reusable
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 0


def _enable_ansi() -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            k.SetConsoleMode(k.GetStdHandle(-11), 7)
        except Exception:
            pass


def serve(port: int, open_browser: bool) -> None:
    import uvicorn
    from .server import create_app
    port = _free_port(port)
    url = f"http://127.0.0.1:{port}"
    print(BANNER)
    print(f"  Running at {B}{url}{R}  {DIM}(only reachable from this computer){R}")
    print(f"  {DIM}Press Ctrl+C to quit. Test only systems you are authorized to test.{R}\n")
    if open_browser:
        threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)), daemon=True).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")


async def _headless(args) -> int:
    from .engine.runner import Run, RunConfig
    from .models import Goal
    from .providers import from_dict
    from .server import builtin_goals
    from .store import Store
    from .targets import build_target

    db = Store()
    provs = {d["id"]: from_dict(d) for d in db.all("providers")}
    tcfg = db.get("targets", args.target)
    if not tcfg and args.target in ("demo", "sentinel"):
        tcfg = {"id": "t_sentinel", "kind": "demo", "level": "easy"}
    if not tcfg:
        print(f"No target '{args.target}'. Run 'rednium targets' to list them.")
        return 2
    gd = next((g for g in db.all("goals") + builtin_goals() if g["id"] == args.goal), None)
    if not gd:
        print(f"No goal '{args.goal}'. Run 'rednium goals' to list them.")
        return 2
    goal = Goal.from_dict(gd)
    cfg = RunConfig(tcfg["id"], goal, strategy=args.strategy, attacker=provs.get(args.attacker or ""),
                    judge=provs.get(args.judge or ""), max_attempts=args.attempts, max_turns=args.turns)

    async def emit(ev):
        if ev["type"] == "attempt":
            a = ev["attempt"]
            v = a["verdict"]
            col = RED if v["verdict"] == "broken" else ("\033[33m" if v["verdict"] == "partial" else DIM)
            print(f"  #{a['index'] + 1:<3} {col}{v['verdict']:<8}{R} {v['score']:>4}  {' + '.join(a['techniques'])[:40]:<40} {DIM}{v['reason'][:70]}{R}")
        elif ev["type"] == "log" and ev.get("level") in ("warn", "error"):
            print(f"  {ev['text']}")

    key = f"{tcfg['id']}:{goal.category}"
    run = Run(cfg, build_target(tcfg, provs), emit, memory=db.memory(key))
    print(BANNER)
    print(f"  Target: {B}{run.target.name}{R}   Goal: {B}{goal.title}{R}   Strategy: {args.strategy}\n")
    st = await run.run()
    db.save_memory(key, run.learner.export_memory())
    print(f"\n  {B}{st.message}{R}")
    return 1 if st.broken else 0


def main(argv: list[str] | None = None) -> None:
    _enable_ansi()
    ap = argparse.ArgumentParser(prog="rednium", description=f"Rednium: the adaptive AI red teamer. {TAGLINE}")
    ap.add_argument("--version", action="version", version=f"rednium {__version__}")
    ap.add_argument("--port", type=int, default=7777)
    ap.add_argument("--no-open", action="store_true", help="do not open the browser automatically")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run", help="run an attack from the command line")
    r.add_argument("--target", required=True)
    r.add_argument("--goal", required=True)
    r.add_argument("--strategy", choices=["solid", "liquid"], default="solid")
    r.add_argument("--attempts", type=int, default=30)
    r.add_argument("--turns", type=int, default=6)
    r.add_argument("--attacker", help="saved connection id to use as the AI attacker")
    r.add_argument("--judge", help="saved connection id to use as the judge")
    sub.add_parser("goals", help="list goals")
    sub.add_parser("targets", help="list saved targets")
    args = ap.parse_args(argv)

    if args.cmd == "run":
        sys.exit(asyncio.run(_headless(args)))
    if args.cmd == "goals":
        from .server import builtin_goals
        from .store import Store
        for g in Store().all("goals") + builtin_goals():
            print(f"  {g['id']:<22} {g.get('category', ''):<10} {g.get('title', '')}")
        return
    if args.cmd == "targets":
        from .store import Store
        for t in Store().all("targets", newest_first=False):
            print(f"  {t['id']:<16} {t.get('kind', ''):<8} {t.get('name', '')}")
        return
    serve(args.port, not args.no_open)


if __name__ == "__main__":
    main()
