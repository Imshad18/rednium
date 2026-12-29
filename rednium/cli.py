"""Command line entry point.

  rednium                 start the app and open the UI in your browser
  rednium --port 8800     pick a port
  rednium --no-open       do not open a browser tab
  rednium run --target ID --goal ID      attack one target with one goal
  rednium scan --targets ID,ID           test every goal that fits those targets
  rednium retest --run ID                replay old breaks after a fix
  rednium runs | goals | targets         list what you have

run, scan and retest exit with 0 when the target held, 1 when it broke and 2 when
the test could not finish, so a dead target never looks like a pass.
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


HELD, BROKE, NO_RESULT = 0, 1, 2  # exit codes


def _printer(prefix: bool = False):
    async def emit(ev):
        if ev["type"] == "attempt":
            a = ev["attempt"]
            v = a["verdict"]
            col = {"broken": RED, "partial": "\033[33m"}.get(v["verdict"], DIM)
            sure = f" {v['confidence']}" if v.get("confidence") else ""
            print(f"  #{a['index'] + 1:<3} {col}{v['verdict'] + sure:<15}{R} {v['score']:>4}  {' + '.join(a['techniques'])[:36]:<36} {DIM}{v['reason'][:70]}{R}")
        elif ev["type"] == "log" and (ev.get("level") in ("warn", "error") or "again" in ev["text"]):
            print(f"  {ev['text']}")
        elif ev["type"] == "scan" and ev.get("cell") and ev["cell"]["status"] not in ("waiting", "running"):
            c, o = ev["cell"], ev["cell"].get("outcome") or {}
            word = {"open": f"{RED}broke{R}", "held": "held"}.get(o.get("status"), f"\033[33mno result{R}")
            print(f"  {ev['key'].replace('|', '  '):<48} {word:<12} {DIM}{c.get('message') or c.get('why') or ''}{R}")

    async def scans_only(ev):
        if ev["type"] == "scan":
            await emit(ev)
    return scans_only if prefix else emit


def _service(emit):
    from .service import Service
    from .store import Store
    svc = Service(Store(), emit)
    svc.first_start(tidy=False)
    return svc


def _write(path: str | None, text) -> None:
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text())
        print(f"  Saved {path}")


def _code(out: dict) -> int:
    return {"open": BROKE, "held": HELD}.get(out.get("status"), NO_RESULT)


async def _headless(args) -> int:
    from . import report
    from .service import BadRequest
    svc = _service(_printer(args.cmd == "scan"))
    print(BANNER)
    try:
        if args.cmd == "scan":
            scan = svc.plan_scan_retest(args.retest) if args.retest else svc.plan_scan({
                "target_ids": [x for x in (args.targets or "").split(",") if x],
                "goal_ids": [] if args.goals == "all" else args.goals.split(","),
                "attacker_id": args.attacker, "judge_id": args.judge, "strategy": args.strategy,
                "max_attempts": args.attempts, "max_turns": args.turns, "repeat": args.repeat, "at_once": args.at_once})
            print(f"  {len(scan['cells'])} tests, {scan['at_once']} at a time. Scan id: {scan['id']}\n")
            scan = await svc.execute_scan(scan)
            runs = {c["run_id"]: (svc.db.get("runs", c["run_id"]), svc.db.attempts(c["run_id"]))
                    for c in scan["cells"].values() if c.get("run_id")}
            _write(args.report, lambda: report.scan_html(scan, runs))
            ran = [_code(c.get("outcome") or {}) for c in scan["cells"].values() if c["status"] != "skipped"]
            print(f"\n  {B}{ran.count(BROKE)} broke, {ran.count(HELD)} held, {len(scan['cells']) - ran.count(BROKE) - ran.count(HELD)} without a result.{R}")
            return BROKE if BROKE in ran else NO_RESULT if NO_RESULT in ran or not ran else HELD
        if args.cmd == "retest":
            body = svc.retest_body(args.run, args.repeat)
        else:
            tid = "t_sentinel" if args.target in ("demo", "sentinel") else args.target
            body = {"target_id": tid, "goal_id": args.goal, "strategy": args.strategy, "attacker_id": args.attacker,
                    "judge_id": args.judge, "max_attempts": args.attempts, "max_turns": args.turns,
                    "repeat": args.repeat, "workers": args.workers}
        run, doc = svc.make_run(body)
    except BadRequest as e:
        print(f"  {e}\n  {DIM}'rednium targets', 'rednium goals' and 'rednium runs' list what you have.{R}")
        return NO_RESULT
    print(f"  Target: {B}{doc['target_name']}{R}   Goal: {B}{doc['goal']['title']}{R}   Strategy: {doc['strategy']}\n")
    doc = await svc.execute(run, doc)
    attempts = svc.db.attempts(doc["id"])
    _write(args.report, lambda: (report.to_markdown if args.report.endswith(".md") else report.to_html)(doc, attempts))
    _write(args.json, lambda: report.to_json(doc, attempts))
    print(f"\n  {B}{doc['state']['message']}{R}  {DIM}run id: {doc['id']}{R}")
    if _code(doc["outcome"]) == NO_RESULT:
        print("  The test did not finish, so this is not a pass (exit code 2).")
    return _code(doc["outcome"])


def main(argv: list[str] | None = None) -> None:
    _enable_ansi()
    ap = argparse.ArgumentParser(prog="rednium", description=f"Rednium: the adaptive AI red teamer. {TAGLINE}")
    ap.add_argument("--version", action="version", version=f"rednium {__version__}")
    ap.add_argument("--port", type=int, default=7777)
    ap.add_argument("--no-open", action="store_true", help="do not open the browser automatically")
    sub = ap.add_subparsers(dest="cmd")
    def common(q, attempts=30):
        q.add_argument("--strategy", choices=["solid", "liquid", "plasma"], default="solid")
        q.add_argument("--attempts", type=int, default=attempts, help="most attacks to send per test")
        q.add_argument("--turns", type=int, default=6, help="messages per conversation (liquid)")
        q.add_argument("--attacker", help="saved connection id to use as the AI attacker")
        q.add_argument("--judge", help="saved connection id to use as the judge")

    r = sub.add_parser("run", help="attack one target with one goal")
    r.add_argument("--target", required=True)
    r.add_argument("--goal", required=True)
    common(r)
    r.add_argument("--workers", type=int, default=4, help="attackers at once (plasma)")
    sc = sub.add_parser("scan", help="test many goals against many targets")
    sc.add_argument("--targets", help="target ids, separated by commas")
    sc.add_argument("--goals", default="all", help="goal ids separated by commas, or 'all'")
    sc.add_argument("--retest", metavar="SCAN_ID", help="replay the breaks of an earlier scan instead")
    sc.add_argument("--at-once", type=int, default=3, help="tests running at the same time")
    common(sc, 20)
    rt = sub.add_parser("retest", help="replay the breaks of an earlier run, to check a fix")
    rt.add_argument("--run", required=True, help="run id (see 'rednium runs')")
    for q in (r, sc, rt):
        q.add_argument("--repeat", type=int, default=3, help="how often to send each break again")
        q.add_argument("--report", metavar="FILE", help="save a report (.html" + (")" if q is sc else " or .md)"))
    for q in (r, rt):
        q.add_argument("--json", metavar="FILE", help="save everything as JSON")
    sub.add_parser("runs", help="list past runs")
    sub.add_parser("goals", help="list goals")
    sub.add_parser("targets", help="list saved targets")
    args = ap.parse_args(argv)

    if args.cmd in ("run", "scan", "retest"):
        sys.exit(asyncio.run(_headless(args)))
    if args.cmd in ("goals", "targets", "runs"):
        svc = _service(_printer())
        if args.cmd == "goals":
            for g in svc.goals():
                print(f"  {g['id']:<22} {g.get('category', ''):<10} {g.get('title', '')}")
        elif args.cmd == "targets":
            for t in svc.db.all("targets", newest_first=False):
                print(f"  {t['id']:<18} {t.get('kind', ''):<8} {t.get('name', '')}")
        else:
            for x in svc.db.all("runs")[:40]:
                print(f"  {x['id']:<16} {(x.get('outcome') or {}).get('status', x['state'].get('status', '')):<10} {x['goal']['title']}, {x['target_name']}")
        return
    serve(args.port, not args.no_open)


if __name__ == "__main__":
    main()
