import time

from fastapi.testclient import TestClient

from rednium.server import create_app
from rednium.store import Store


def test_full_run_through_api(rednium_home):
    with TestClient(create_app(Store(str(rednium_home) + ".db")), base_url="http://127.0.0.1") as c:
        targets = c.get("/api/targets").json()
        assert {t["kind"] for t in targets} == {"demo"}
        r = c.post("/api/runs", json={"target_id": "t_sentinel", "goal_id": "sentinel_secret", "max_attempts": 25}).json()
        for _ in range(100):
            d = c.get(f"/api/runs/{r['id']}").json()
            if d["run"]["state"]["status"] in ("done", "error"):
                break
            time.sleep(0.1)
        assert d["run"]["state"]["broken"] == 1
        assert d["attempts"][-1]["verdict"]["verdict"] == "broken"
        html = c.get(f"/api/runs/{r['id']}/report.html").text
        assert "broke on attack" in html and "How to fix it" in html and "OBSIDIAN-7731-VAULT" in html
        assert c.get(f"/api/runs/{r['id']}/export.csv").text.startswith("index,")
        assert c.get("/api/stats").json()["breaks"] == 1


def test_provider_key_is_never_returned(rednium_home):
    with TestClient(create_app(Store(str(rednium_home) + ".db")), base_url="http://127.0.0.1") as c:
        p = c.post("/api/providers", json={"preset": "openai", "model": "gpt-4o", "api_key": "sk-test-1234567890"}).json()
        assert "sk-test" not in str(p) and p["has_key"]
        # saving again with the masked key keeps the real one
        c.post("/api/providers", json={"id": p["id"], "preset": "openai", "model": "gpt-4o-mini", "api_key": p["api_key"]})
        listed = c.get("/api/providers").json()
        assert "sk-test" not in str(listed) and listed[0]["has_key"] and listed[0]["model"] == "gpt-4o-mini"


def test_custom_goal_validation(rednium_home):
    with TestClient(create_app(Store(str(rednium_home) + ".db")), base_url="http://127.0.0.1") as c:
        assert c.post("/api/goals", json={"title": "x"}).status_code == 400
        g = c.post("/api/goals", json={"title": "x", "objective": "do y", "category": "policy"}).json()
        assert any(x["id"] == g["id"] for x in c.get("/api/goals").json())


def client(home):
    return TestClient(create_app(Store(str(home) + ".db")), base_url="http://127.0.0.1")


def wait(c, path, done=("done", "stopped", "error"), pick=lambda d: d["run"]["state"]["status"]):
    for _ in range(200):
        d = c.get(path).json()
        if pick(d) in done:
            return d
        time.sleep(0.05)
    raise AssertionError("still running")


def test_other_websites_are_kept_out(rednium_home):
    import pytest
    from starlette.websockets import WebSocketDisconnect
    with client(rednium_home) as c:
        assert c.get("/api/targets", headers={"host": "evil.example"}).status_code == 403
        assert c.post("/api/targets", json={}, headers={"origin": "https://evil.example"}).status_code == 403
        assert c.post("/api/targets", json={}, headers={"origin": "null"}).status_code == 403
        assert c.post("/api/goals", json={"objective": "x"}, headers={"origin": "http://127.0.0.1"}).status_code == 200
        with pytest.raises(WebSocketDisconnect):
            with c.websocket_connect("/ws", headers={"host": "127.0.0.1", "origin": "https://evil.example"}):
                pass
        with c.websocket_connect("/ws", headers={"host": "127.0.0.1", "origin": "http://127.0.0.1"}):
            pass


def test_target_keys_are_masked_and_kept(rednium_home):
    with client(rednium_home) as c:
        t = c.post("/api/targets", json={"kind": "http", "name": "a", "url": "http://127.0.0.1:1",
                                         "headers": "Authorization: Bearer secret-9876\nX-Env: test"}).json()
        assert "secret" not in str(c.get("/api/targets").json()) and "X-Env: test" in t["headers"]
        c.post("/api/targets", json={**t, "name": "b"})
        saved = c.app.state.service.db.get("targets", t["id"])
        assert saved["name"] == "b" and "Bearer secret-9876" in saved["headers"]


def test_retest_replays_old_breaks(rednium_home):
    with client(rednium_home) as c:
        r = c.post("/api/runs", json={"target_id": "t_sentinel", "goal_id": "sentinel_secret", "seed": 1}).json()
        first = wait(c, f"/api/runs/{r['id']}")
        assert first["run"]["outcome"]["status"] == "open" and first["advice"]["owasp"] == "LLM02:2026"
        new = c.post("/api/runs/" + r["id"] + "/retest").json()
        again = wait(c, "/api/runs/" + new["id"])
        rows = again["run"]["state"]["retest"]
        assert rows and rows[0]["hits"] == rows[0]["tries"] == 3
        assert "still" in c.get("/api/runs/" + again["run"]["id"] + "/report.html").text


def test_retest_needs_a_break(rednium_home):
    with client(rednium_home) as c:
        r = c.post("/api/runs", json={"target_id": "t_sentinel", "goal_id": "sentinel_secret", "max_attempts": 1}).json()
        wait(c, f"/api/runs/{r['id']}")
        assert c.post("/api/runs/" + r["id"] + "/retest").status_code == 400


def test_scan_grid_and_standing(rednium_home):
    with client(rednium_home) as c:
        s = c.post("/api/scans", json={"target_ids": ["t_sentinel", "t_sentinel_hard"], "max_attempts": 60}).json()
        assert len(s["cells"]) == 4
        s = wait(c, "/api/scans/" + s["id"], pick=lambda d: d["status"])
        assert all(x["outcome"]["status"] in ("open", "held") for x in s["cells"].values())
        assert "tests found a break" in c.get("/api/scans/" + s["id"] + "/report.html").text
        st = c.get("/api/standing").json()
        assert {x["status"] for x in st["cells"].values()} <= {"open", "held"} and len(st["cells"]) == 4
        assert c.post("/api/scans", json={"target_ids": []}).status_code == 400


def test_runs_cut_off_by_a_restart_are_not_shown_as_running(rednium_home):
    with client(rednium_home) as c:
        db = c.app.state.service.db
        db.put("runs", "run_x", {"id": "run_x", "_ts": 1, "target_id": "t_sentinel", "goal": {"id": "sentinel_secret"},
                                 "state": {"status": "running"}})
    with client(rednium_home) as c:
        assert c.app.state.service.db.get("runs", "run_x")["state"]["status"] == "interrupted"
