import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture(autouse=True)
def rednium_home(tmp_path, monkeypatch):
    monkeypatch.setenv("REDNIUM_HOME", str(tmp_path / "rd"))
    yield tmp_path / "rd"


def _port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def serve_app(app):
    import uvicorn
    port = _port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    return server, port


@pytest.fixture(scope="session")
def mock_llm():
    from mock_llm import app
    server, port = serve_app(app)
    yield f"http://127.0.0.1:{port}/v1"
    server.should_exit = True
