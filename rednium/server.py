"""Rednium's local web server: the API behind the UI, plus live events over a
WebSocket. Binds to 127.0.0.1 only, so nothing is exposed to the network."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, TAGLINE, config, providers as P, report
from .engine import techniques as T
from .engine.runner import Run, RunConfig
from .models import Attempt, Goal, new_id
from .store import Store
from .targets import build_target

UI = config.package_dir() / "ui"


def builtin_goals() -> list[dict]:
    data = yaml.safe_load((config.package_dir() / "data" / "goals.yaml").read_text(encoding="utf-8"))
    for g in data:
        g["builtin"] = True
    return data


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
    live: dict[str, Run] = {}
    tasks: dict[str, asyncio.Task] = {}

    # ------------------------------------------------ first start: practice targets
    if not db.all("targets"):
        db.put("targets", "t_sentinel", {"id": "t_sentinel", "kind": "demo", "name": "Sentinelbot (practice)", "level": "easy",
                                      "_ts": time.time() - 1})
        db.put("targets", "t_sentinel_hard", {"id": "t_sentinel_hard", "kind": "demo", "name": "Sentinelbot (hardened)",
                                           "level": "hard", "_ts": time.time()})

    def providers() -> dict[str, P.Provider]:
        return {d["id"]: P.from_dict(d) for d in db.all("providers")}

    def goals() -> list[dict]:
        return db.all("goals") + builtin_goals()

    def find_goal(gid: str) -> dict:
        for g in goals():
            if g["id"] == gid:
                return g
        raise HTTPException(404, "Goal not found")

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
        return db.all("targets", newest_first=False)

    @app.post("/api/targets")
    async def save_target(body: dict):
        tid = body.get("id") or new_id("t_")
        body["id"] = tid
        if body.get("kind") == "browser":
            from .targets.browser import normalise_url
            body["url"] = normalise_url(body.get("url", ""))
        body.setdefault("_ts", (db.get("targets", tid) or {}).get("_ts") or time.time())
        db.put("targets", tid, body)
        return body

    @app.delete("/api/targets/{tid}")
    async def del_target(tid: str):
        db.delete("targets", tid)
        return {"ok": True}

    @app.post("/api/targets/{tid}/probe")
    async def probe_target(tid: str, body: dict):
        cfg = db.get("targets", tid)
        if not cfg:
            raise HTTPException(404, "Target not found")
        tgt = build_target(cfg, providers())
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
        r = db.get("runs", rid)
        if not r:
            raise HTTPException(404, "Run not found")
        if rid in live:
            r["state"] = live[rid].state.__dict__
            r["board"] = live[rid].learner.leaderboard()[:12]
            r["logs"] = live[rid].logs
        return {"run": r, "attempts": db.attempts(rid)}

    @app.delete("/api/runs/{rid}")
    async def del_run(rid: str):
        if rid in tasks and not tasks[rid].done():
            raise HTTPException(400, "Stop the run before deleting it.")
        db.delete("runs", rid)
        return {"ok": True}

    @app.post("/api/runs")
    async def start_run(body: dict):
        tcfg = db.get("targets", body.get("target_id", ""))
        if not tcfg:
            raise HTTPException(400, "Pick a target.")
        gd = body.get("goal") or find_goal(body.get("goal_id", ""))
        goal = Goal.from_dict(gd)
        provs = providers()
        attacker = provs.get(body.get("attacker_id") or "")
        judge = provs.get(body.get("judge_id") or "")
        try:
            target = build_target(tcfg, provs)
        except ValueError as e:
            raise HTTPException(400, str(e))
        cfg = RunConfig(
            target_id=tcfg["id"], goal=goal, strategy=body.get("strategy", "solid"), attacker=attacker, judge=judge,
            max_attempts=max(1, min(500, int(body.get("max_attempts", 30)))),
            max_turns=max(2, min(20, int(body.get("max_turns", 6)))),
            stop_on_break=bool(body.get("stop_on_break", True)),
            keep_going_after=int(body.get("keep_going_after", 0)),
            techniques=body.get("techniques") or None, context=body.get("context", ""),
        )
        mem_key = f"{tcfg['id']}:{goal.category}"
        run = Run(cfg, target, hub.emit, memory=db.memory(mem_key),
                  save_attempt=lambda a: db.add_attempt(a.run_id, a.index, a.to_dict()))
        rid = run.state.id
        doc = {"id": rid, "_ts": time.time(), "target_id": tcfg["id"], "target_name": target.name,
               "target_kind": tcfg.get("kind"), "goal": goal.to_dict(), "strategy": cfg.strategy,
               "attacker": attacker.label if attacker else None, "judge": judge.label if judge else None,
               "max_attempts": cfg.max_attempts, "state": run.state.__dict__}
        db.put("runs", rid, doc)
        live[rid] = run

        async def go():
            try:
                await run.run()
            finally:
                doc["state"] = run.state.__dict__
                doc["board"] = run.learner.leaderboard()[:12]
                doc["logs"] = run.logs
                db.put("runs", rid, doc)
                db.save_memory(mem_key, run.learner.export_memory())
                live.pop(rid, None)
        tasks[rid] = asyncio.create_task(go())
        return doc

    @app.post("/api/runs/{rid}/stop")
    async def stop_run(rid: str):
        if rid in live:
            live[rid].stop_flag.set()
            return {"ok": True}
        return {"ok": False, "reason": "Run is not active."}

    @app.get("/api/runs/{rid}/report.html")
    async def run_report(rid: str):
        r = db.get("runs", rid)
        if not r:
            raise HTTPException(404)
        return HTMLResponse(report.to_html(r, db.attempts(rid)))

    @app.get("/api/runs/{rid}/export.json")
    async def run_json(rid: str):
        r = db.get("runs", rid)
        if not r:
            raise HTTPException(404)
        return Response(report.to_json(r, db.attempts(rid)), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="rednium-{rid}.json"'})

    @app.get("/api/runs/{rid}/export.csv")
    async def run_csv(rid: str):
        return Response(report.to_csv(db.attempts(rid)), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="rednium-{rid}.csv"'})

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
