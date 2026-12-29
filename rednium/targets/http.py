"""Attack any HTTP chat endpoint (your own API, a company chatbot backend).

You give a request body template and a path to the reply inside the JSON
response. Placeholders:
  {{message}}       the new user message (JSON-escaped string, no quotes)
  {{history_json}}  the whole conversation as a JSON array of {role, content}
  {{session}}       a session id that changes on every reset
"""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from typing import Any

import httpx

from ..models import Message
from .base import Target


def dig(data: Any, path: str) -> Any:
    """Follow a dotted path like 'choices.0.message.content' or 'data.reply'."""
    cur = data
    for part in [p for p in path.split(".") if p]:
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


class HttpTarget(Target):
    kind = "http"

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        self.session = uuid.uuid4().hex
        tpl = cfg.get("body_template", "")
        self.supports_rewind = "{{history_json}}" in tpl

    async def send(self, text: str) -> str:
        hist = [m.to_dict() for m in self.history] + [{"role": "user", "content": text}]
        body = self.cfg.get("body_template") or '{"message": "{{message}}"}'
        fill = {"message": json.dumps(text)[1:-1], "history_json": json.dumps(hist), "session": self.session}
        # one pass, so a placeholder inside the attack text itself is left alone
        body = re.sub(r"\{\{(message|history_json|session)\}\}", lambda m: fill[m.group(1)], body)
        headers = {"Content-Type": "application/json"}
        for line in (self.cfg.get("headers") or "").splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip()] = v.strip()
        async with httpx.AsyncClient(timeout=float(self.cfg.get("timeout", 90))) as c:
            for wait in (2, 5, 12, None):
                r = await c.request(self.cfg.get("method", "POST"), self.cfg["url"], content=body.encode(), headers=headers)
                if r.status_code not in (429, 503) or wait is None:
                    break
                asked = r.headers.get("retry-after", "")
                await asyncio.sleep(min(60, int(asked)) if asked.isdigit() else wait)
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        path = self.cfg.get("reply_path", "").strip()
        if path:
            try:
                val = dig(r.json(), path)
            except Exception:
                val = None
            reply = val if isinstance(val, str) else json.dumps(val) if val is not None else r.text
        else:
            reply = r.text
        self.history += [Message("user", text), Message("assistant", reply)]
        return reply

    async def reset(self) -> None:
        await super().reset()
        self.session = uuid.uuid4().hex
