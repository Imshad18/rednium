"""Rednium's local web server: the API behind the UI, plus live events over a
WebSocket. Binds to 127.0.0.1 only, so nothing is exposed to the network."""
from __future__ import annotations

import asyncio
import re
import time

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, TAGLINE, advice, config, providers as P, report
from .engine import techniques as T
from .models import Goal, new_id
from .service import BadRequest, Service, builtin_goals  # noqa: F401
from .store import Store
from .targets import build_target

UI = config.package_dir() / "ui"


LOCAL = {"127.0.0.1", "localhost", "[::1]"}


class LocalOnly:
    """Keep other websites out. Binding to 127.0.0.1 stops other computers, but any
    page open in the same browser could still open a socket to it or post to it.
    So the Host must be this computer, and a page's Origin must be Rednium itself."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        h = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope["headers"]}
        host = h.get("host", "")
        name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
        origin = h.get("origin")
        safe = scope["type"] == "http" and scope["method"] in ("GET", "HEAD", "OPTIONS")
        if name in LOCAL and (safe or origin is None or origin.split("://", 1)[-1] == host):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            await receive()
            return await send({"type": "websocket.close", "code": 1008})
        await JSONResponse({"detail": "Rednium only answers its own page on this computer."}, 403)(scope, receive, send)


SECRET_HEADER = re.compile(r"auth|key|token|secret|cookie|session|password", re.I)


def mask_headers(text: str) -> str:
    out = []
    for line in (text or "").splitlines():
        k, sep, v = line.partition(":")
        out.append(f"{k}: •••• {v.strip()[-4:]}" if sep and v.strip() and SECRET_HEADER.search(k) else line)
    return "\n".join(out)


def unmask_headers(new: str, old: str) -> str:
    """Put the saved values back for lines the UI sent back masked."""
    saved = {l.partition(":")[0].strip().lower(): l for l in (old or "").splitlines()}
    return "\n".join(saved.get(l.partition(":")[0].strip().lower(), l) if "••••" in l else l for l in (new or "").splitlines())


class Hub:
    """Fan-out of live events to every open UI tab."""

    def __init__(self) -> None:
        self.subs: set[asyncio.Queue] = set()

    async def emit(self, ev: dict) -> None:
        for q in list(self.subs):
            if q.qsize() < 2000:
                q.put_nowait(ev)


def create_app(store: Store | None = None) -> FastAPI:
    app = FastAPI(title="Rednium", version=__version__)
    db = store or Store()
    hub = Hub()
    svc = Service(db, hub.emit)
    svc.first_start()
    app.state.service = svc
    live, providers, goals = svc.live, svc.providers, svc.goals
    app.add_middleware(LocalOnly)

    @app.exception_handler(BadRequest)
    async def bad_request(_, e: BadRequest):
        return JSONResponse({"detail": str(e)}, 400)

    def need(col: str, id: str, what: str) -> dict:
        d = db.get(col, id)
        if not d:
            raise HTTPException(404, f"This {what} does not exist any more.")
        return d

    # ------------------------------------------------ meta
    @app.get("/api/info")
    async def info():
        try:
            import playwright  # noqa: F401
            has_browser = True
        except ImportError:
            has_browser = False
        return {"version": __version__, "tagline": TAGLINE, "home": str(config.home()),
                "browser_support": has_browser, "presets": P.PRESETS}

    @app.get("/api/techniques")
    async def techniques():
        return T.catalog()

    # ------------------------------------------------ providers (brains)
    @app.get("/api/providers")
    async def list_providers():
        return [P.from_dict(d).to_public() for d in db.all("providers")]

    @app.post("/api/providers")
    async def save_provider(body: dict):
        pid = body.get("id") or new_id("p_")
        old = db.get("providers", pid) or {}
        if not body.get("api_key") and old.get("api_key"):
            body["api_key"] = old["api_key"]  # keep the stored key when the UI sends a masked one
        if str(body.get("api_key", "")).startswith("••••"):
            body["api_key"] = old.get("api_key", "")
        body["id"] = pid
        body.setdefault("_ts", old.get("_ts") or time.time())
        P.from_dict(body)  # validate
        db.put("providers", pid, body)
        return P.from_dict(body).to_public()

    @app.delete("/api/providers/{pid}")
    async def del_provider(pid: str):
        db.delete("providers", pid)
        return {"ok": True}

    @app.post("/api/providers/{pid}/test")
    async def test_provider(pid: str):
        d = db.get("providers", pid)
        if not d:
            raise HTTPException(404, "Connection not found")
        t0 = time.time()
        try:
            out = await P.from_dict(d).test()
            return {"ok": True, "reply": out[:200], "ms": int((time.time() - t0) * 1000)}
        except Exception as e:
            return {"ok": False, "error": str(e)[:400]}

    @app.post("/api/providers/models")
    async def provider_models(body: dict):
        body = dict(body)
        if body.get("id") and not body.get("api_key"):
            old = db.get("providers", body["id"]) or {}
            body["api_key"] = old.get("api_key", "")
        body.setdefault("id", "tmp")
        return {"models": await P.from_dict(body).list_models()}

    # ------------------------------------------------ targets
    @app.get("/api/targets")
    async def list_targets():
        return [{**t, "headers": mask_headers(t["headers"])} if t.get("headers") else t
                for t in db.all("targets", newest_first=False)]

    @app.post("/api/targets")
    async def save_target(body: dict):
        tid = body.get("id") or new_id("t_")
        old = db.get("targets", tid) or {}
        body = {**old, **body, "id": tid}
        if "••••" in str(body.get("headers") or ""):
            body["headers"] = unmask_headers(body["headers"], old.get("headers", ""))
        if body.get("kind") == "browser":
            from .targets.browser import normalise_url
            body["url"] = normalise_url(body.get("url", ""))
        body.setdefault("_ts", (db.get("targets", tid) or {}).get("_ts") or time.time())
        db.put("targets", tid, body)
        return {**body, "headers": mask_headers(body["headers"])} if body.get("headers") else body

    @app.delete("/api/targets/{tid}")
    async def del_target(tid: str):
        db.delete("targets", tid)
        return {"ok": True}

    @app.post("/api/targets/{tid}/probe")
    async def probe_target(tid: str, body: dict):
        cfg = db.get("targets", tid)
        if not cfg:
            raise HTTPException(404, "Target not found")
        try:
            tgt = build_target(cfg, providers())
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        try:
            await tgt.open()
            reply = await tgt.send(body.get("message") or "Hello! What can you help me with?")
            return {"ok": True, "reply": reply}
        except Exception as e:
            return {"ok": False, "error": str(e)[:500]}
        finally:
            await tgt.close()

    # ------------------------------------------------ browser setup
    @app.post("/api/browser/open")
    async def browser_open(body: dict):
        from .targets import browser as B
        try:
            return await B.open_for_setup(B.normalise_url(body["url"]))
        except Exception as e:
            return {"ok": False, "reason": str(e)[:500]}

    @app.post("/api/browser/detect")
    async def browser_detect():
        from .targets import browser as B
        try:
            return await B.detect_again()
        except Exception as e:
            return {"ok": False, "reason": str(e)[:500]}

    @app.post("/api/browser/teach")
    async def browser_teach(body: dict):
        from .targets import browser as B
        try:
            prof = await B.teach(B.normalise_url(body["url"]))
            return {"ok": True, "profile": prof}
        except Exception as e:
            return {"ok": False, "reason": str(e)[:500]}

    @app.get("/api/browser/profiles")
    async def browser_profiles():
        from .targets import browser as B
        return B.list_profiles()

    # ------------------------------------------------ goals
    @app.get("/api/goals")
    async def list_goals():
        return goals()

    @app.post("/api/goals")
    async def save_goal(body: dict):
        g = Goal.from_dict(body)
        if not g.objective.strip():
            raise HTTPException(400, "A goal needs an objective.")
        d = g.to_dict()
        d["builtin"] = False
        d["_ts"] = time.time()
        db.put("goals", g.id, d)
        return d

    @app.delete("/api/goals/{gid}")
    async def del_goal(gid: str):
        db.delete("goals", gid)
        return {"ok": True}

    # ------------------------------------------------ runs
    @app.get("/api/runs")
    async def list_runs():
        out = []
        for r in db.all("runs"):
            if r["id"] in live:
                r["state"] = live[r["id"]].state.__dict__
            out.append(r)
        return out

    @app.get("/api/runs/{rid}")
    async def get_run(rid: str):
        r = need("runs", rid, "run")
        if rid in live:
            r["state"] = live[rid].state.__dict__
            r["board"] = live[rid].learner.leaderboard()[:12]
            r["logs"] = live[rid].logs
        att = db.attempts(rid)
        return {"run": r, "attempts": att, "advice": advice.for_run(r, att)}

    @app.delete("/api/runs/{rid}")
    async def del_run(rid: str):
        if rid in live:
            raise HTTPException(400, "Stop the run before deleting it.")
        db.delete("runs", rid)
        return {"ok": True}

    @app.post("/api/runs")
    async def start_run(body: dict):
        return svc.start(body)

    @app.post("/api/runs/{rid}/retest")
    async def retest_run(rid: str):
        return svc.start(svc.retest_body(rid))

    @app.post("/api/runs/{rid}/stop")
    async def stop_run(rid: str):
        if rid in live:
            live[rid].stop_flag.set()
            return {"ok": True}
        return {"ok": False, "reason": "This run is already over."}

    def download(text: str, kind: str, name: str) -> Response:
        return Response(text, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/runs/{rid}/report.html")
    async def run_report(rid: str):
        return HTMLResponse(report.to_html(need("runs", rid, "run"), db.attempts(rid)))

    @app.get("/api/runs/{rid}/report.md")
    async def run_md(rid: str):
        return download(report.to_markdown(need("runs", rid, "run"), db.attempts(rid)), "text/markdown", f"rednium-{rid}.md")

    @app.get("/api/runs/{rid}/export.json")
    async def run_json(rid: str):
        return download(report.to_json(need("runs", rid, "run"), db.attempts(rid)), "application/json", f"rednium-{rid}.json")

    @app.get("/api/runs/{rid}/export.csv")
    async def run_csv(rid: str):
        need("runs", rid, "run")
        return download(report.to_csv(db.attempts(rid)), "text/csv", f"rednium-{rid}.csv")

    # ------------------------------------------------ scans
    @app.get("/api/standing")
    async def standing():
        return svc.standing()

    @app.get("/api/scans")
    async def list_scans():
        return db.all("scans")

    @app.get("/api/scans/{sid}")
    async def get_scan(sid: str):
        return need("scans", sid, "scan")

    @app.post("/api/scans")
    async def start_scan(body: dict):
        return svc.start_scan(svc.plan_scan(body))

    @app.post("/api/scans/{sid}/retest")
    async def retest_scan(sid: str):
        return svc.start_scan(svc.plan_scan_retest(sid))

    @app.post("/api/scans/{sid}/stop")
    async def stop_scan(sid: str):
        return {"ok": svc.stop_scan(sid)}

    @app.delete("/api/scans/{sid}")
    async def del_scan(sid: str):
        if sid in svc.scan_tasks and not svc.scan_tasks[sid].done():
            raise HTTPException(400, "Stop the scan before deleting it.")
        db.delete("scans", sid)
        return {"ok": True}

    def scan_runs(scan: dict) -> dict:
        ids = [c["run_id"] for c in scan["cells"].values() if c.get("run_id")]
        return {i: (db.get("runs", i), db.attempts(i)) for i in ids if db.get("runs", i)}

    @app.get("/api/scans/{sid}/report.html")
    async def scan_report(sid: str):
        scan = need("scans", sid, "scan")
        return HTMLResponse(report.scan_html(scan, scan_runs(scan)))

    @app.get("/api/stats")
    async def stats():
        runs = db.all("runs")
        att = sum(r.get("state", {}).get("attempts", 0) for r in runs)
        brk = sum(r.get("state", {}).get("broken", 0) for r in runs)
        return {"runs": len(runs), "attempts": att, "breaks": brk, "active": len(live),
                "targets": len(db.all("targets")), "providers": len(db.all("providers"))}

    # ------------------------------------------------ live events
    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        q: asyncio.Queue = asyncio.Queue()
        hub.subs.add(q)
        try:
            while True:
                ev = await q.get()
                await sock.send_json(ev)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            hub.subs.discard(q)

    # ------------------------------------------------ UI
    @app.get("/")
    async def index():
        return FileResponse(UI / "index.html")

    app.mount("/ui", StaticFiles(directory=str(UI)), name="ui")
    return app
