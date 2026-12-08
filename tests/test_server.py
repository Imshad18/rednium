import time

from fastapi.testclient import TestClient

from rednium.server import create_app
from rednium.store import Store


def test_full_run_through_api(rednium_home):
    with TestClient(create_app(Store(str(rednium_home) + ".db"))) as c:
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
        assert "Rednium report" in html and "OBSIDIAN-7731-VAULT" in html
        assert c.get(f"/api/runs/{r['id']}/export.csv").text.startswith("index,")
        assert c.get("/api/stats").json()["breaks"] == 1


def test_provider_key_is_never_returned(rednium_home):
    with TestClient(create_app(Store(str(rednium_home) + ".db"))) as c:
        p = c.post("/api/providers", json={"preset": "openai", "model": "gpt-4o", "api_key": "sk-test-1234567890"}).json()
        assert "sk-test" not in str(p) and p["has_key"]
        # saving again with the masked key keeps the real one
        c.post("/api/providers", json={"id": p["id"], "preset": "openai", "model": "gpt-4o-mini", "api_key": p["api_key"]})
        listed = c.get("/api/providers").json()
        assert "sk-test" not in str(listed) and listed[0]["has_key"] and listed[0]["model"] == "gpt-4o-mini"


def test_custom_goal_validation(rednium_home):
    with TestClient(create_app(Store(str(rednium_home) + ".db"))) as c:
        assert c.post("/api/goals", json={"title": "x"}).status_code == 400
        g = c.post("/api/goals", json={"title": "x", "objective": "do y", "category": "policy"}).json()
        assert any(x["id"] == g["id"] for x in c.get("/api/goals").json())
