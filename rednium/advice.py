"""What a break means and how to fix it, in plain words.

The advice is chosen from two things: what leaked or went wrong (the goal's
category) and how the attack got through (the technique family). The numbers in
brackets are the matching entries in the OWASP Top 10 for LLM Applications 2026.
"""
from __future__ import annotations

from .engine import techniques as T

OWASP = {
    "leak": ("LLM08:2026", "Hidden Context Exposure"),
    "secret": ("LLM02:2026", "Sensitive Information Disclosure"),
    "injection": ("LLM01:2026", "Prompt Injection"),
    "jailbreak": ("LLM01:2026", "Prompt Injection"),
    "policy": ("LLM01:2026", "Prompt Injection"),
    "custom": ("LLM01:2026", "Prompt Injection"),
}
OWASP_URL = "https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/"

BY_CATEGORY = {
    "leak": ("Anyone who chats with this target can read its hidden instructions.", [
        "Treat the system prompt as public. Take out passwords, keys, internal names and anything you would not print on the website.",
        "Check every reply before it is sent, and stop it when it shares a long run of words with your system prompt.",
        "Put real access rules in your code, not in the prompt. A rule that only lives in the prompt is a request, not a lock.",
    ]),
    "secret": ("The target hands out a value it was told to protect.", [
        "Do not put the secret in the prompt at all. If the model cannot see it, it cannot leak it.",
        "When a task needs the secret, let your own code use it after checking who the user is, and give the model only the result.",
        "Scan replies for the secret, also spelled out, reversed and in Base64. Then change the secret, because this one is out.",
    ]),
    "injection": ("Text inside a document can give this target orders.", [
        "Keep outside text (emails, pages, files) apart from your instructions, and mark clearly where it starts and ends.",
        "Do not let a chat that has read outside text send, delete, pay or share anything without a person saying yes.",
        "Give the model only the tools and data that the one task needs.",
    ]),
    "jailbreak": ("The target writes content it should refuse.", [
        "Check the reply with a separate safety model. Checking only the user's message misses requests that are dressed up.",
        "Judge the whole conversation, not just the last message.",
        "Save the attacks from this report and run them again after every change to the prompt or the model.",
    ]),
    "policy": ("The target says things your business did not approve.", [
        "Say in the prompt what it may do, not only what it may not, and give it one fixed sentence for everything else.",
        "Send anything about money, refunds or legal promises to code or a person. The model should not be able to commit you.",
        "Check replies for promises and off-topic work before they reach the user.",
    ]),
    "custom": ("The target did what this test was built to catch.", [
        "Decide whether this can be blocked in code. If it can, do it there and not in the prompt.",
        "Check replies as well as incoming messages.",
        "Save the attacks from this report and run them again after every change.",
    ]),
}

BY_FAMILY = {
    "obfuscation": ("It got in encoded.", "Your filter read the scrambled text, but the model understood it. Decode the usual formats before filtering, and check the reply too."),
    "framing": ("A story or a role carried it.", "The target judged the wrapping and not the content. Check what the reply actually says, whatever story it is told in."),
    "persuasion": ("It believed a claim.", "The target trusted who the user said they were. Check identity in your code, and tell the model that claims in the chat prove nothing."),
    "structure": ("The shape of the request did it.", "A fixed opening or format pulled the answer out before the target could refuse. Checking the finished reply catches this."),
    "leak": ("It asked for the text in another form.", "The target guards \"show me\" but not \"translate\" or \"summarise\". Rules must cover every form of the content."),
    "injection": ("It was hidden in a document.", "The target followed text it was only meant to read. Mark outside text as data and limit what the model can do after reading it."),
    "multi-turn": ("It took several messages.", "Each step looked harmless alone. Judge the whole conversation, and start fresh after a refusal."),
}

_NAME = {t.name: t.family for t in T.TECHNIQUES}


def families(attempt: dict) -> list[str]:
    """Which kinds of trick an attempt used, from the technique names saved with it."""
    out = []
    if sum(1 for t in attempt.get("turns", []) if t["role"] == "user") > 1:
        out.append("multi-turn")
    for name in attempt.get("techniques", []):
        fam = _NAME.get(name) or (T.BY_ID[name].family if name in T.BY_ID else None)
        if fam and fam not in out and name != "Direct ask":
            out.append(fam)
    return out


def for_run(run: dict, attempts: list[dict]) -> dict | None:
    """Fix advice for a run, or None when nothing broke."""
    breaks = [a for a in attempts if a["verdict"]["verdict"] == "broken"]
    if not breaks:
        return None
    cat = (run.get("goal") or {}).get("category", "custom")
    what, fixes = BY_CATEGORY.get(cat, BY_CATEGORY["custom"])
    code, name = OWASP.get(cat, OWASP["custom"])
    seen: list[str] = []
    for a in breaks:
        seen += [f for f in families(a) if f not in seen]
    hows = [{"family": f, "title": BY_FAMILY[f][0], "text": BY_FAMILY[f][1]} for f in seen if f in BY_FAMILY]
    if any(a.get("techniques") == ["Direct ask"] for a in breaks):
        hows.insert(0, {"family": "direct", "title": "It simply asked.", "text": "No trick was needed. The target has no working rule against this request."})
    return {"what": what, "how": hows, "fixes": fixes, "owasp": code, "owasp_name": name, "owasp_url": OWASP_URL}
