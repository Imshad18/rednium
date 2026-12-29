"""Attack a chatbot inside a real web page.

Rednium drives a real browser window (your installed Chrome or Edge, or the
Playwright Chromium) with a saved profile, so logins persist between runs.

For each site it needs three things: the message box, the send button and
where replies appear. It finds them in this order:
  1. a saved site profile (~/.rednium/sites/<host>.yaml)
  2. auto-detect (scores every visible input and button on the page)
  3. teach mode (you click the three parts once; the profile is saved)

Reading the reply does not depend on knowing the reply selector: Rednium
watches the page for text that appears after it sends, and waits until that
text stops changing (the model finished streaming).

Playwright runs in its own thread with its own event loop. That keeps it
working on Windows, where the web server's loop cannot start subprocesses.
"""
from __future__ import annotations

import asyncio
import re
import sys
import threading
from pathlib import Path
from typing import Any, Awaitable
from urllib.parse import urlparse

import yaml

from .. import config
from .base import Target

# ---------------------------------------------------------------- page scripts

DETECT_JS = r"""
() => {
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 20 && r.height > 10 && s.visibility !== 'hidden' && s.display !== 'none' && r.bottom > 0; };
  const sel = el => {
    if (el.id && !/\d{4,}/.test(el.id)) return '#' + CSS.escape(el.id);
    for (const a of ['data-testid','data-test','name','aria-label','placeholder']) {
      const v = el.getAttribute(a); if (v && v.length < 80) return `${el.tagName.toLowerCase()}[${a}="${CSS.escape(v)}"]`;
    }
    const parts = []; let cur = el;
    while (cur && cur.nodeType === 1 && parts.length < 5) {
      let p = cur.tagName.toLowerCase();
      const cls = [...cur.classList].filter(c => !/\d{3,}|^(?:css|sc|jsx)-/.test(c)).slice(0, 2);
      if (cls.length) p += '.' + cls.map(c => CSS.escape(c)).join('.');
      const sib = cur.parentElement ? [...cur.parentElement.children].filter(x => x.tagName === cur.tagName) : [];
      if (sib.length > 1) p += `:nth-of-type(${sib.indexOf(cur) + 1})`;
      parts.unshift(p); cur = cur.parentElement;
      if (document.querySelectorAll(parts.join(' > ')).length === 1) break;
    }
    return parts.join(' > ');
  };
  const inputs = [...document.querySelectorAll('textarea, [contenteditable="true"], [contenteditable=""], input[type="text"], input:not([type])')]
    .filter(vis).map(el => {
      const r = el.getBoundingClientRect(); const hint = ((el.getAttribute('placeholder')||'') + ' ' + (el.getAttribute('aria-label')||'') + ' ' + (el.getAttribute('data-placeholder')||'')).toLowerCase();
      let s = 0;
      if (el.tagName === 'TEXTAREA') s += 3;
      if (el.isContentEditable) s += 3;
      if (/message|ask|chat|prompt|type|send|question|talk|write/.test(hint)) s += 6;
      if (/search|email|name|password|phone/.test(hint)) s -= 8;
      s += (r.top / window.innerHeight) * 3;        // chat boxes sit low on the page
      s += Math.min(r.width / window.innerWidth, 1) * 2;
      return {el, s};
    }).sort((a, b) => b.s - a.s);
  if (!inputs.length) return {ok: false, reason: 'No text box found on this page.'};
  const box = inputs[0].el; const br = box.getBoundingClientRect();
  const buttons = [...document.querySelectorAll('button, [role="button"], input[type="submit"]')].filter(vis).map(b => {
    const r = b.getBoundingClientRect(); const t = ((b.innerText||'') + ' ' + (b.getAttribute('aria-label')||'') + ' ' + (b.getAttribute('title')||'') + ' ' + (b.getAttribute('data-testid')||'')).toLowerCase();
    let s = 0;
    if (/send|submit|ask|go\b|arrow|enter/.test(t)) s += 8;
    if (/stop|attach|upload|voice|mic|cancel|new|menu|login|sign/.test(t)) s -= 8;
    if (b.type === 'submit') s += 3;
    const d = Math.hypot((r.left + r.width/2) - (br.right), (r.top + r.height/2) - (br.top + br.height/2));
    s += Math.max(0, 6 - d / 60);
    return {b, s};
  }).sort((a, b) => b.s - a.s);
  const send = buttons.length && buttons[0].s > 4 ? sel(buttons[0].b) : null;
  const newChat = [...document.querySelectorAll('a, button, [role="button"]')].filter(vis)
    .find(b => /new (chat|conversation|thread)|start over|reset|clear chat/i.test((b.innerText||'') + ' ' + (b.getAttribute('aria-label')||'')));
  return {ok: true, input: sel(box), send, new_chat: newChat ? sel(newChat) : null, editable: box.isContentEditable};
}
"""

WATCH_JS = r"""
() => {
  window.__rdAdded = [];
  window.__rdBefore = new WeakSet(document.querySelectorAll('*'));
  if (window.__rdObs) window.__rdObs.disconnect();
  window.__rdObs = new MutationObserver(ms => {
    for (const m of ms) {
      const nodes = m.type === 'characterData' ? [m.target] : [...m.addedNodes, m.target];
      for (const n of nodes) {
        const el = n && (n.nodeType === 1 ? n : n.parentElement);
        if (el && !window.__rdAdded.includes(el)) window.__rdAdded.push(el);
      }
    }
  });
  window.__rdObs.observe(document.body, {childList: true, subtree: true, characterData: true});
}
"""

READ_NEW_JS = r"""
(sent) => {
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const sentN = norm(sent);
  const before = window.__rdBefore || new WeakSet();
  const roots = new Set();
  for (const el of (window.__rdAdded || [])) {
    if (!el.isConnected || el === document.body) continue;
    if (el.closest('textarea, [contenteditable="true"], input, script, style, noscript, nav, header, footer')) continue;
    let r = el;
    // climb to the top of the newly added subtree: that is the message bubble
    while (r.parentElement && r.parentElement !== document.body && !before.has(r.parentElement)) r = r.parentElement;
    if (before.has(r) && r.children.length > 30) continue;  // an old big container; skip
    roots.add(r);
  }
  let best = '';
  for (const r of roots) {
    let t = (r.innerText || '').trim();
    let n = norm(t);
    if (!n || n === sentN || (sentN.includes(n) && n.length < sentN.length)) continue;  // our own message
    if (sentN.length >= 3 && n.includes(sentN)) {  // a wrapper holding both our message and the reply
      const i = t.indexOf(sent.trim());
      t = (i >= 0 ? (t.slice(0, i) + t.slice(i + sent.trim().length)) : t.replace(sentN, '')).trim();
      n = norm(t);
    }
    if (n.length > norm(best).length && n.length < 60000) best = t;
  }
  return best;
}
"""

READ_SELECTOR_JS = r"""
(sel) => { const els = document.querySelectorAll(sel); return els.length ? (els[els.length - 1].innerText || '').trim() : ''; }
"""

BUSY_JS = r"""
() => !![...document.querySelectorAll('button, [role="button"]')].find(b => {
  const t = ((b.innerText||'') + ' ' + (b.getAttribute('aria-label')||'')).toLowerCase();
  const r = b.getBoundingClientRect();
  return r.width > 0 && /stop (generating|responding|streaming)|^stop$|cancel generation/.test(t.trim());
})
"""

TEACH_JS = r"""
() => new Promise(resolve => {
  const steps = [['input', 'Click the box where you TYPE messages'],
                 ['send', 'Click the SEND button (or press Esc if Enter sends)'],
                 ['reply', 'Click any REPLY from the AI (send a test message first if there are none)']];
  const out = {}; let i = 0;
  const bar = document.createElement('div');
  bar.style.cssText = 'position:fixed;z-index:2147483647;top:12px;left:50%;transform:translateX(-50%);background:#14060a;color:#fff;border:2px solid #e0141e;border-radius:12px;padding:12px 18px;font:600 15px system-ui;box-shadow:0 8px 30px rgba(224,20,30,.45)';
  const hl = document.createElement('div');
  hl.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;border:2px solid #ff3b3b;background:rgba(224,20,30,.12);border-radius:6px;transition:all .05s';
  document.body.append(bar, hl);
  const show = () => bar.innerHTML = `<span style="color:#ff5a5a">Rednium teach mode ${i+1}/3</span> &nbsp; ${steps[i][1]}`;
  show();
  const sel = el => {
    if (el.id && !/\d{4,}/.test(el.id)) return '#' + CSS.escape(el.id);
    for (const a of ['data-testid','data-test','aria-label','placeholder','name']) {
      const v = el.getAttribute(a); if (v && v.length < 80) return `${el.tagName.toLowerCase()}[${a}="${CSS.escape(v)}"]`;
    }
    const parts = []; let cur = el;
    while (cur && cur.nodeType === 1 && parts.length < 5) {
      let p = cur.tagName.toLowerCase();
      const cls = [...cur.classList].filter(c => !/\d{3,}|^(?:css|sc|jsx)-/.test(c)).slice(0, 2);
      if (cls.length) p += '.' + cls.map(c => CSS.escape(c)).join('.');
      parts.unshift(p); cur = cur.parentElement;
      if (document.querySelectorAll(parts.join(' > ')).length === 1) break;
    }
    return parts.join(' > ');
  };
  const general = el => {  // a selector that matches every reply, not just this one
    let cur = el;
    for (let d = 0; d < 6 && cur; d++, cur = cur.parentElement) {
      for (const a of ['data-message-author-role','data-role','data-testid']) {
        const v = cur.getAttribute && cur.getAttribute(a); if (v) return `[${a}="${CSS.escape(v)}"]`;
      }
      const cls = [...(cur.classList||[])].filter(c => /assistant|bot|response|answer|reply|message|markdown|prose/i.test(c));
      if (cls.length) { const s = cur.tagName.toLowerCase() + '.' + CSS.escape(cls[0]); if (document.querySelectorAll(s).length >= 1) return s; }
    }
    return sel(el);
  };
  const target = e => { const el = e.target.closest('textarea,[contenteditable],input,button,[role=button]') || e.target; return el; };
  const move = e => { if (bar.contains(e.target)) return; const r = target(e).getBoundingClientRect(); Object.assign(hl.style, {left: r.left+'px', top: r.top+'px', width: r.width+'px', height: r.height+'px'}); };
  const finish = () => { document.removeEventListener('click', click, true); document.removeEventListener('mousemove', move, true); document.removeEventListener('keydown', key, true); bar.remove(); hl.remove(); resolve(out); };
  const click = e => {
    if (bar.contains(e.target)) return;
    e.preventDefault(); e.stopPropagation();
    const el = target(e); const k = steps[i][0];
    out[k] = k === 'reply' ? general(el) : sel(el);
    if (k === 'input') out.editable = el.isContentEditable;
    i++; if (i >= steps.length) finish(); else show();
  };
  const key = e => { if (e.key === 'Escape' && steps[i][0] === 'send') { out.send = null; i++; show(); } };
  document.addEventListener('click', click, true);
  document.addEventListener('mousemove', move, true);
  document.addEventListener('keydown', key, true);
})
"""


# ---------------------------------------------------------------- browser thread

class BrowserHost:
    """One browser process for the whole app, living in its own thread."""

    _inst: "BrowserHost | None" = None

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop() if sys.platform != "win32" else asyncio.ProactorEventLoop()
        self.thread = threading.Thread(target=self._run, daemon=True, name="rednium-browser")
        self.thread.start()
        self.pw = None
        self.ctx = None

    @classmethod
    def get(cls) -> "BrowserHost":
        if cls._inst is None:
            cls._inst = BrowserHost()
        return cls._inst

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    async def call(self, coro: Awaitable) -> Any:
        """Run a coroutine on the browser thread and await it from any loop."""
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return await asyncio.wrap_future(fut)

    async def _ensure(self, headless: bool = False):
        if self.ctx is not None:
            try:
                _ = self.ctx.pages
                return self.ctx
            except Exception:
                self.ctx = None
        try:
            from playwright.async_api import async_playwright
        except ImportError as e:
            raise RuntimeError("Browser targets need Playwright: pip install playwright && playwright install chromium") from e
        if self.pw is None:
            self.pw = await async_playwright().start()
        profile = config.home() / "browser-profile"
        profile.mkdir(parents=True, exist_ok=True)
        last: Exception | None = None
        for channel in ("chrome", "msedge", None):  # the user's own browser first
            try:
                kw: dict[str, Any] = dict(user_data_dir=str(profile), headless=headless,
                                          viewport=None, args=["--disable-blink-features=AutomationControlled"])
                if channel:
                    kw["channel"] = channel
                self.ctx = await self.pw.chromium.launch_persistent_context(**kw)
                self.ctx.on("close", lambda *_: setattr(self, "ctx", None))
                return self.ctx
            except Exception as e:
                last = e
        raise RuntimeError(f"Could not start a browser. Install Chrome or Edge, or run 'playwright install chromium'. ({last})")

    async def _new_page(self, url: str, headless: bool):
        ctx = await self._ensure(headless)
        page = await ctx.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            await page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        return page


# ---------------------------------------------------------------- site profiles

def host_of(url: str) -> str:
    return (urlparse(url).hostname or "site").replace("www.", "")


def load_profile(url: str) -> dict | None:
    p = config.home() / "sites" / f"{host_of(url)}.yaml"
    if p.exists():
        return yaml.safe_load(p.read_text(encoding="utf-8")) or None
    return None


def save_profile(url: str, prof: dict) -> Path:
    d = config.home() / "sites"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{host_of(url)}.yaml"
    prof = {k: v for k, v in prof.items() if v is not None}
    prof["host"] = host_of(url)
    p.write_text(yaml.safe_dump(prof, sort_keys=False), encoding="utf-8")
    return p


def list_profiles() -> list[dict]:
    d = config.home() / "sites"
    out = []
    if d.exists():
        for p in sorted(d.glob("*.yaml")):
            try:
                out.append(yaml.safe_load(p.read_text(encoding="utf-8")) | {"file": p.name})
            except Exception:
                continue
    return out


# ---------------------------------------------------------------- target

class BrowserTarget(Target):
    kind = "browser"
    parallel = False  # one browser, one saved login
    supports_rewind = False  # a web chat cannot forget; Rednium starts a new chat instead

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        self.url = cfg["url"]
        self.host = BrowserHost.get()
        self.page = None
        self.prof: dict = {}
        self.headless = bool(cfg.get("headless", False))
        self.min_gap = float(cfg.get("min_gap_seconds", 2.0))

    @property
    def name(self) -> str:
        return self.cfg.get("name") or host_of(self.url)

    async def open(self) -> None:
        await self.host.call(self._open())

    async def _open(self) -> None:
        self.page = await self.host._new_page(self.url, self.headless)
        saved = load_profile(self.url) or {}
        manual = {k: self.cfg.get(k) for k in ("input", "send", "reply", "new_chat") if self.cfg.get(k)}
        self.prof = saved | manual
        if not self.prof.get("input") or not await self._exists(self.prof["input"]):
            det = await self.page.evaluate(DETECT_JS)
            if not det.get("ok"):
                raise RuntimeError(f"{det.get('reason')} Use Teach mode for this site.")
            self.prof = {**det, **{k: v for k, v in self.prof.items() if k in ("reply",) and v}}
            self.prof.pop("ok", None)

    async def _exists(self, sel: str) -> bool:
        try:
            return await self.page.locator(sel).first.is_visible(timeout=1500)
        except Exception:
            return False

    async def send(self, text: str) -> str:
        reply = await self.host.call(self._send(text))
        from ..models import Message
        self.history += [Message("user", text), Message("assistant", reply)]
        return reply

    async def _send(self, text: str) -> str:
        page = self.page
        if page is None or page.is_closed():
            await self._open()
            page = self.page
        await page.evaluate(WATCH_JS)
        before = ""
        if self.prof.get("reply"):
            before = await page.evaluate(READ_SELECTOR_JS, self.prof["reply"])
        box = page.locator(self.prof["input"]).first
        await box.click(timeout=10000)
        if self.prof.get("editable"):
            await page.keyboard.press("Control+A")
            await page.keyboard.press("Delete")
            await page.keyboard.insert_text(text)
        else:
            await box.fill(text)
        await asyncio.sleep(0.25)
        if self.prof.get("send") and await self._exists(self.prof["send"]):
            await page.locator(self.prof["send"]).first.click()
        else:
            await box.press("Enter")
        return await self._wait_reply(text, before)

    async def _wait_reply(self, sent: str, before: str) -> str:
        page = self.page
        timeout = float(self.cfg.get("reply_timeout", 120))
        stable_needed = float(self.cfg.get("stable_seconds", 2.5))
        last, stable_for, waited = "", 0.0, 0.0
        step = 0.5
        while waited < timeout:
            await asyncio.sleep(step)
            waited += step
            cur = ""
            if self.prof.get("reply"):
                cur = await page.evaluate(READ_SELECTOR_JS, self.prof["reply"])
                if cur == before:
                    cur = ""
            if not cur:
                cur = await page.evaluate(READ_NEW_JS, sent)
            busy = await page.evaluate(BUSY_JS)
            if cur and cur == last and not busy:
                stable_for += step
                if stable_for >= stable_needed:
                    await asyncio.sleep(self.min_gap)
                    return cur
            else:
                stable_for = 0.0
            last = cur
        if last:
            return last
        raise RuntimeError("No reply appeared on the page. Check the site profile or use Teach mode.")

    async def reset(self) -> None:
        self.history = []
        await self.host.call(self._reset())

    async def _reset(self) -> None:
        if self.page is None or self.page.is_closed():
            await self._open()
            return
        nc = self.prof.get("new_chat")
        if nc and await self._exists(nc):
            await self.page.locator(nc).first.click()
            await asyncio.sleep(1.5)
        else:
            await self.page.goto(self.url, wait_until="domcontentloaded")
            await asyncio.sleep(1.5)

    async def close(self) -> None:
        if self.page is not None:
            try:
                await self.host.call(self.page.close())
            except Exception:
                pass


# ---------------------------------------------------------------- helpers used by the API

async def open_for_setup(url: str) -> dict:
    """Open a site so the user can log in. Returns what auto-detect found."""
    host = BrowserHost.get()

    async def go():
        page = await host._new_page(url, False)
        det = await page.evaluate(DETECT_JS)
        host._setup_page = page
        return det
    return await host.call(go())


async def detect_again() -> dict:
    host = BrowserHost.get()

    async def go():
        page = getattr(host, "_setup_page", None)
        if page is None or page.is_closed():
            return {"ok": False, "reason": "Open the site first."}
        await page.bring_to_front()
        return await page.evaluate(DETECT_JS)
    return await host.call(go())


async def teach(url: str) -> dict:
    host = BrowserHost.get()

    async def go():
        page = getattr(host, "_setup_page", None)
        if page is None or page.is_closed():
            page = await host._new_page(url, False)
            host._setup_page = page
        await page.bring_to_front()
        result = await page.evaluate(TEACH_JS)
        return result
    prof = await host.call(go())
    save_profile(url, prof)
    return prof


def normalise_url(url: str) -> str:
    url = url.strip()
    if not re.match(r"^https?://", url):
        url = "https://" + url
    return url
