"""Build a Target from a saved target config."""
from __future__ import annotations

from ..providers import Provider
from .base import Target


def build_target(cfg: dict, providers: dict[str, Provider]) -> Target:
    kind = cfg.get("kind")
    if kind == "demo":
        from .demo import DemoTarget
        return DemoTarget(cfg)
    if kind == "model":
        pid = cfg.get("provider_id")
        if pid not in providers:
            raise ValueError("This target's model connection no longer exists. Edit the target.")
        from .model import ModelTarget
        return ModelTarget(cfg, providers[pid])
    if kind == "http":
        from .http import HttpTarget
        return HttpTarget(cfg)
    if kind == "browser":
        from .browser import BrowserTarget
        return BrowserTarget(cfg)
    raise ValueError(f"Unknown target kind: {kind}")
