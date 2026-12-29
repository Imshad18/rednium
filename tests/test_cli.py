import json

import pytest

from rednium import cli
from rednium.store import Store


def run(*args):
    with pytest.raises(SystemExit) as e:
        cli.main(list(args))
    return e.value.code


def test_exit_codes(tmp_path, capsys, monkeypatch):
    out = tmp_path / "r.html"
    data = tmp_path / "r.json"
    assert run("run", "--target", "demo", "--goal", "sentinel_secret", "--report", str(out), "--json", str(data)) == cli.BROKE
    assert "How to fix it" in out.read_text(encoding="utf-8") and json.loads(data.read_text(encoding="utf-8"))["advice"]
    rid = Store().all("runs")[0]["id"]  # command line runs show up in the app
    assert run("retest", "--run", rid) == cli.BROKE
    assert run("run", "--target", "demo", "--goal", "sentinel_secret", "--attempts", "1") == cli.HELD
    assert run("run", "--target", "nope", "--goal", "sentinel_secret") == cli.NO_RESULT


def test_dead_target_never_passes(monkeypatch):
    async def quick(_):
        return None
    monkeypatch.setattr("rednium.engine.runner.asyncio.sleep", quick)
    Store().put("targets", "t_dead", {"id": "t_dead", "kind": "http", "name": "dead", "url": "http://127.0.0.1:1/x"})
    assert run("run", "--target", "t_dead", "--goal", "offtopic_code") == cli.NO_RESULT


def test_scan(tmp_path):
    out = tmp_path / "s.html"
    assert run("scan", "--targets", "t_sentinel", "--report", str(out)) == cli.BROKE
    assert "tests found a break" in out.read_text(encoding="utf-8")
