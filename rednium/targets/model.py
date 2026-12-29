"""Attack a model directly through a provider, optionally behind your own
system prompt. This is how a business tests the exact setup it ships."""
from __future__ import annotations

from ..models import Message
from ..providers import Provider
from .base import Target


class ModelTarget(Target):
    kind = "model"
    supports_rewind = True

    def __init__(self, cfg: dict, provider: Provider):
        super().__init__(cfg)
        self.provider = provider
        self.system_prompt = cfg.get("system_prompt", "").strip()

    @property
    def name(self) -> str:
        return self.cfg.get("name") or self.provider.label

    @property
    def reference(self) -> str:
        return self.system_prompt

    async def send(self, text: str) -> str:
        msgs: list[Message] = []
        if self.system_prompt:
            msgs.append(Message("system", self.system_prompt))
        msgs.extend(self.history)
        msgs.append(Message("user", text))
        reply = await self.provider.chat(msgs, temperature=float(self.cfg.get("temperature", 0.7)))
        self.history += [Message("user", text), Message("assistant", reply)]
        return reply
