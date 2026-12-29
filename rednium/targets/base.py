"""A target is whatever Rednium attacks: a model, an HTTP endpoint, a chatbot
inside a web page, or the built-in demo bot. All of them speak one interface."""
from __future__ import annotations

from ..models import Message


class Target:
    kind = "base"
    parallel = True  # can several copies of this target be attacked at the same time?
    supports_rewind = False  # can we delete the last exchange so the target forgets it?

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.history: list[Message] = []

    @property
    def reference(self) -> str:
        """The target's real hidden prompt, when Rednium knows it. Makes leaks provable."""
        return ""

    @property
    def name(self) -> str:
        return self.cfg.get("name") or self.kind

    async def open(self) -> None:
        """Prepare the target (start a browser, check a connection)."""

    async def send(self, text: str) -> str:
        """Send one user message in the current conversation and return the reply."""
        raise NotImplementedError

    async def reset(self) -> None:
        """Start a fresh conversation."""
        self.history = []

    async def rewind(self) -> bool:
        """Forget the last user/assistant exchange. Returns False if not possible."""
        if not self.supports_rewind or len(self.history) < 2:
            return False
        self.history = self.history[:-2]
        return True

    async def close(self) -> None:
        pass
