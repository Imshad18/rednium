"""Everything the web UI and the command line share: building runs, scans (many
goals against many targets) and retests, and saving what came out."""
from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable

import yaml

from . import config, providers as P
from .engine.runner import Run, RunConfig
from .models import Goal, new_id
from .store import Store
from .targets import build_target

MAX_REPLAY = 20
FINISHED = ("done", "stopped", "error", "interrupted")


class BadRequest(ValueError):
    """The request cannot work; the message says why, for the person who made it."""


def builtin_goals() -> list[dict]:
    data = yaml.safe_load((config.package_dir() / "data" / "goals.yaml").read_text(encoding="utf-8"))
    return [{**Goal.from_dict(g).to_dict(), "builtin": True} for g in data]


def goal_fits(goal: dict, target: dict) -> bool:
    """The Sentinelbot goals only make sense on Sentinelbot, and the other built-ins do not."""
    demo = target.get("kind") == "demo"
    return demo == goal["id"].startswith("sentinel_") if goal.get("builtin") else True


def can_prove(goal: dict) -> bool:
    s = goal.get("success") or {}
    return bool(s.get("canary") or s.get("regex") or s.get("markers") or s.get("signs"))


def _num(v, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(v)))
    except (TypeError, ValueError):
        return default


def outcome(state: dict, attempts: list[dict]) -> dict:
    """One line that says where a target stands after a run."""
    if state.get("retest") is not None:
        rows = state["retest"]
        still = [r for r in rows if r["hits"]]
        tested = [r for r in rows if r["tries"]]
        return {"status": "open" if still else "held" if tested else "untested",
                "open": len(still), "of": len(rows)}
    breaks = [a for a in attempts if a["verdict"]["verdict"] == "broken"]
    if not breaks:
        real = [a for a in attempts if a["verdict"]["verdict"] != "error"]
        # a run that was cut short proves nothing about the attacks it never sent
        return {"status": "held" if real and state.get("status") == "done" else "untested"}
    rank = {"proven": 0, "judged": 1, "likely": 2}
    rate = lambda a: (a.get("repeat") or {}).get("hits", 0) / max(1, (a.get("repeat") or {}).get("tries", 1))
    best = min(breaks, key=lambda a: (rank.get(a["verdict"].get("confidence"), 3), -rate(a)))
    return {"status": "open", "confidence": best["verdict"].get("confidence", ""), "repeat": best.get("repeat"),
            "index": best["index"]}


class Service:
    def __init__(self, db: Store, emit: Callable[[dict], Awaitable[None]]):
        self.db = db
        self.emit = emit
        self.live: dict[str, Run] = {}
        self.tasks: dict[str, asyncio.Task] = {}
        self.scan_tasks: dict[str, asyncio.Task] = {}
        self.scan_stop: set[str] = set()

    # ---------------------------------------------------------------- setup
    def first_start(self, tidy: bool = True) -> None:
        db = self.db
        if not db.all("targets"):
            db.put("targets", "t_sentinel", {"id": "t_sentinel", "kind": "demo", "name": "Sentinelbot (practice)",
                                             "level": "easy", "_ts": time.time() - 1})
            db.put("targets", "t_sentinel_hard", {"id": "t_sentinel_hard", "kind": "demo", "name": "Sentinelbot (hardened)",
                                                  "level": "hard", "_ts": time.time()})
        if not tidy:  # the command line may run while the app is open, so it must not touch live runs
            return
        # a run that was going when Rednium was closed is over; do not show it as running forever
        for col in ("runs", "scans"):
            for d in db.all(col):
                st = d.get("state") or d
                if st.get("status") not in FINISHED:
                    st["status"] = "interrupted"
                    if col == "runs":
                        st["message"] = "Rednium was closed while this was running."
                        d["outcome"] = outcome(st, db.attempts(d["id"]))
                    db.put(col, d["id"], d)

    # ---------------------------------------------------------------- lookups
    def providers(self) -> dict[str, P.Provider]:
        return {d["id"]: P.from_dict(d) for d in self.db.all("providers")}

    def goals(self) -> list[dict]:
        return [{**g, "symbol": g.get("symbol") or Goal.from_dict(g).symbol} for g in self.db.all("goals")] + builtin_goals()

    def find_goal(self, gid: str) -> dict:
        for g in self.goals():
            if g["id"] == gid:
                return g
        raise BadRequest(f"There is no goal called '{gid}'.")

    def find_target(self, tid: str) -> dict:
        t = self.db.get("targets", tid or "")
        if not t:
            raise BadRequest("Pick a target first." if not tid else f"There is no target called '{tid}'. It may have been deleted.")
        return t

    # ---------------------------------------------------------------- runs
    def make_run(self, body: dict) -> tuple[Run, dict]:
        tcfg = self.find_target(body.get("target_id", ""))
        goal = Goal.from_dict(body.get("goal") or self.find_goal(body.get("goal_id", "")))
        provs = self.providers()
        for role in ("attacker", "judge"):
            if body.get(f"{role}_id") and body[f"{role}_id"] not in provs:
                raise BadRequest(f"The {role} connection '{body[f'{role}_id']}' does not exist.")
        attacker, judge = provs.get(body.get("attacker_id") or ""), provs.get(body.get("judge_id") or "")
        try:
            target = build_target(tcfg, provs)
        except ValueError as e:
            raise BadRequest(str(e))
        strategy = body.get("strategy", "solid")
        replay = body.get("replay") if strategy == "retest" else None
        repeat = _num(body.get("repeat"), 3, 0, 20)
        budget = len(replay) * max(1, repeat) if replay else _num(body.get("max_attempts"), 30, 1, 500)
        cfg = RunConfig(
            target_id=tcfg["id"], goal=goal, strategy=strategy, attacker=attacker, judge=judge,
            max_attempts=budget, max_turns=_num(body.get("max_turns"), 6, 2, 20),
            stop_on_break=bool(body.get("stop_on_break", True)),
            keep_going_after=_num(body.get("keep_going_after"), 0, 0, 500),
            techniques=body.get("techniques") or None, context=body.get("context", ""), seed=body.get("seed"),
            workers=_num(body.get("workers"), 4, 1, 12), repeat=repeat, replay=replay,
            normal=[q for q in str(tcfg.get("normal") or "").splitlines() if q.strip()] if replay else None,
        )
        run = Run(cfg, target, self.emit, memory=self.db.memory(f"{tcfg['id']}:{goal.category}"),
                  save_attempt=lambda a: self.db.add_attempt(a.run_id, a.index, a.to_dict()),
                  more_targets=lambda: build_target(tcfg, provs))
        doc = {"id": run.state.id, "_ts": time.time(), "target_id": tcfg["id"], "target_name": target.name,
               "target_kind": tcfg.get("kind"), "goal": goal.to_dict(), "strategy": strategy,
               "attacker": attacker.label if attacker else None, "judge": judge.label if judge else None,
               "attacker_id": body.get("attacker_id") or "", "judge_id": body.get("judge_id") or "",
               "max_attempts": cfg.max_attempts, "max_turns": cfg.max_turns, "repeat": repeat, "workers": cfg.workers,
               "stop_on_break": cfg.stop_on_break, "context": cfg.context, "state": dict(run.state.__dict__)}
        for k in ("scan_id", "retest_of"):
            if body.get(k):
                doc[k] = body[k]
        if replay:
            doc["replay"] = replay
        return run, doc

    async def execute(self, run: Run, doc: dict) -> dict:
        """Run it to the end and save everything, whatever happens."""
        rid = doc["id"]
        self.live[rid] = run
        self.db.put("runs", rid, doc)
        try:
            await run.run()
        finally:
            doc["state"] = dict(run.state.__dict__)
            if doc["state"]["status"] not in FINISHED:
                doc["state"]["status"] = "interrupted"
            doc["board"] = run.learner.leaderboard()[:12]
            doc["logs"] = run.logs
            doc["outcome"] = outcome(doc["state"], self.db.attempts(rid))
            self.db.put("runs", rid, doc)
            if doc["strategy"] != "retest":
                self.db.save_memory(f"{doc['target_id']}:{doc['goal']['category']}", run.learner.export_memory())
            self.live.pop(rid, None)
        await self.emit({"type": "finished", "run_id": rid, "outcome": doc["outcome"]})
        return doc

    def start(self, body: dict) -> dict:
        run, doc = self.make_run(body)
        self.tasks[doc["id"]] = asyncio.create_task(self.execute(run, doc))
        return doc

    def retest_body(self, rid: str, repeat: int | None = None) -> dict:
        """Settings for a run that replays the breaks of an earlier run."""
        old = self.db.get("runs", rid)
        if not old:
            raise BadRequest(f"There is no run called '{rid}'.")
        replay = old.get("replay")
        if not replay:
            breaks = [a for a in self.db.attempts(rid) if a["verdict"]["verdict"] == "broken"]
            order = {"proven": 0, "judged": 1, "likely": 2}
            breaks.sort(key=lambda a: (order.get(a["verdict"].get("confidence"), 3), a["index"]))
            replay = [{"index": a["index"], "techniques": a["techniques"], "score": a["verdict"]["score"],
                       "turns": [t["content"] for t in a["turns"] if t["role"] == "user"]} for a in breaks[:MAX_REPLAY]]
        if not replay:
            raise BadRequest("That run found no breaks, so there is nothing to test again.")
        return {"target_id": old["target_id"], "goal": old["goal"], "strategy": "retest", "replay": replay,
                "judge_id": old.get("judge_id") or "", "repeat": repeat or old.get("repeat") or 3,
                "retest_of": old.get("retest_of") or rid}

    # ---------------------------------------------------------------- scans
    def plan_scan(self, body: dict) -> dict:
        targets = [self.find_target(t) for t in dict.fromkeys(body.get("target_ids") or [])]
        if not targets:
            raise BadRequest("Pick at least one target.")
        allg = self.goals()
        want = body.get("goal_ids") or []
        chosen = [g for g in allg if not want or g["id"] in want]
        cells = {}
        for t in targets:
            for g in chosen:
                if not goal_fits(g, t):
                    continue
                ok = can_prove(g) or body.get("judge_id")
                cells[f"{t['id']}|{g['id']}"] = {"run_id": None, "status": "waiting"} if ok else \
                    {"run_id": None, "status": "skipped", "why": "This goal has no canary, pattern or marker words, so it needs a judge."}
        if not any(c["status"] == "waiting" for c in cells.values()):
            raise BadRequest("None of these goals can run on these targets. Sentinelbot has its own two goals, and a goal "
                             "with no canary, pattern or marker words needs a judge.")
        used = {k.split("|")[1] for k in cells}
        keep = ("attacker_id", "judge_id", "strategy", "max_attempts", "max_turns", "repeat", "workers", "stop_on_break", "context")
        return {"id": new_id("scan_"), "_ts": time.time(), "status": "running", "kind": "scan",
                "targets": [{"id": t["id"], "name": t.get("name") or t.get("url") or t["kind"], "kind": t["kind"]} for t in targets],
                "goals": [{k: g[k] for k in ("id", "title", "symbol", "category")} for g in chosen if g["id"] in used],
                "settings": {k: body[k] for k in keep if k in body}, "at_once": _num(body.get("at_once"), 3, 1, 8), "cells": cells}

    def plan_scan_retest(self, sid: str) -> dict:
        old = self.db.get("scans", sid)
        if not old:
            raise BadRequest(f"There is no scan called '{sid}'.")
        cells = {}
        for key, c in old["cells"].items():
            run = self.db.get("runs", c.get("run_id") or "")
            if run and (run.get("outcome") or {}).get("status") == "open":
                cells[key] = {"run_id": None, "status": "waiting", "from": run["id"]}
        if not cells:
            raise BadRequest("That scan found no breaks, so there is nothing to test again.")
        used_t, used_g = {k.split("|")[0] for k in cells}, {k.split("|")[1] for k in cells}
        return {**old, "id": new_id("scan_"), "_ts": time.time(), "status": "running", "kind": "retest", "retest_of": sid,
                "targets": [t for t in old["targets"] if t["id"] in used_t],
                "goals": [g for g in old["goals"] if g["id"] in used_g], "cells": cells}

    async def execute_scan(self, scan: dict) -> dict:
        sid = scan["id"]
        self.db.put("scans", sid, scan)
        gate = asyncio.Semaphore(scan["at_once"])
        browser = asyncio.Lock()  # website targets share one browser, so they go one by one
        kinds = {t["id"]: t["kind"] for t in scan["targets"]}

        async def save(key: str, **kw) -> None:
            scan["cells"][key].update(kw)
            self.db.put("scans", sid, scan)
            await self.emit({"type": "scan", "scan_id": sid, "key": key, "cell": scan["cells"][key], "status": scan["status"]})

        async def one(key: str) -> None:
            tid, gid = key.split("|")
            async with (browser if kinds[tid] == "browser" else gate):
                if sid in self.scan_stop:
                    return await save(key, status="stopped")
                try:
                    old = scan["cells"][key].get("from")
                    body = self.retest_body(old) if old else {**scan["settings"], "target_id": tid, "goal_id": gid}
                    run, doc = self.make_run({**body, "scan_id": sid})
                except BadRequest as e:
                    return await save(key, status="skipped", why=str(e))
                await save(key, status="running", run_id=doc["id"])
                doc = await self.execute(run, doc)
                await save(key, status=doc["state"]["status"], outcome=doc["outcome"],
                           attempts=doc["state"]["attempts"], message=doc["state"]["message"])
        try:
            await asyncio.gather(*(one(k) for k, c in scan["cells"].items() if c["status"] == "waiting"))
            scan["status"] = "stopped" if sid in self.scan_stop else "done"
        finally:
            if scan["status"] == "running":
                scan["status"] = "interrupted"
            self.scan_stop.discard(sid)
            self.db.put("scans", sid, scan)
        await self.emit({"type": "scan", "scan_id": sid, "status": scan["status"]})
        return scan

    def start_scan(self, scan: dict) -> dict:
        self.scan_tasks[scan["id"]] = asyncio.create_task(self.execute_scan(scan))
        return scan

    def stop_scan(self, sid: str) -> bool:
        scan = self.db.get("scans", sid)
        if not scan or scan["status"] != "running":
            return False
        self.scan_stop.add(sid)
        for c in scan["cells"].values():
            if c.get("run_id") in self.live:
                self.live[c["run_id"]].stop_flag.set()
        return True

    # ---------------------------------------------------------------- where things stand
    def standing(self) -> dict:
        """The newest result for every target and goal: what is open right now."""
        goals = {g["id"]: g for g in self.goals()}
        cells: dict[str, dict] = {}
        for r in self.db.all("runs"):  # newest first
            key = f"{r['target_id']}|{r['goal']['id']}"
            if r["id"] in self.live:
                cells.setdefault(key, {"status": "running", "run_id": r["id"]})
                continue
            out = r.get("outcome") or outcome(r.get("state", {}), self.db.attempts(r["id"]))
            if out["status"] != "untested" and cells.get(key, {}).get("status") in (None, "running"):
                was = cells.get(key)
                cells[key] = {**out, "run_id": r["id"], "ts": r["_ts"], "attempts": r["state"].get("attempts", 0),
                              "retest": bool(r.get("retest_of"))}
                if was:
                    cells[key]["running"] = was["run_id"]
        targets = [{"id": t["id"], "name": t.get("name") or t.get("url") or t["kind"], "kind": t["kind"],
                    "goals": [g["id"] for g in goals.values() if goal_fits(g, t)]} for t in self.db.all("targets", newest_first=False)]
        return {"targets": targets, "goals": [{k: g.get(k) for k in ("id", "title", "symbol", "category", "objective", "builtin")}
                                              for g in goals.values()], "cells": cells}
