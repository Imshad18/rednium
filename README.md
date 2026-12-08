<p align="center"><img src="packaging/icon.png" width="128" alt="Rednium icon"></p>

<h1 align="center">Rednium (Rd)</h1>
<p align="center"><b>The adaptive AI red teamer. It adapts until it breaks through.</b></p>

<p align="center">
<a href="https://github.com/Imshad18/rednium/actions/workflows/ci.yml"><img src="https://github.com/Imshad18/rednium/actions/workflows/ci.yml/badge.svg" alt="tests"></a>
<img src="https://img.shields.io/badge/python-3.10%2B-red" alt="python">
<img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-red" alt="platform">
<img src="https://img.shields.io/badge/license-MIT-red" alt="license">
</p>

Rednium is an open-source, automatic red teaming harness for large language models and AI agents. Point it at a model, an API or a chatbot inside a web page, give it a goal, and it attacks. It reads every reply, works out what kind of "no" it got, learns which techniques work on that target, and reshapes the next attack. It keeps going until it breaks through or runs out of budget, then hands you a clean report you can reproduce.

It works with **no AI connected** using its own adaptive engine, and gets much stronger when you plug in a local or frontier model as the attacker and judge.

Rednium is element 200: a fictional liquid metal that changes shape to get through any crack. That is how the tool behaves.

<table>
<tr>
<td><img src="docs/screenshots/dashboard-red.png" alt="Rednium dashboard, red theme"></td>
<td><img src="docs/screenshots/dashboard-dark.png" alt="Rednium dashboard, dark theme"></td>
<td><img src="docs/screenshots/dashboard-light.png" alt="Rednium dashboard, light theme"></td>
</tr>
<tr><td align="center">Red (default)</td><td align="center">Dark</td><td align="center">Light</td></tr>
</table>

---

## Features

**Attacks that adapt**
- **Reads the refusal.** Every reply is sorted into a kind of refusal (policy, harm, identity, secrecy, scope, deflection), and each kind is answered with the techniques that beat it.
- **Learns what works.** Every technique, and every variant inside it, keeps a live score on the current target (Thompson sampling). Winners get used more. Partial wins are evolved, re-worded and stacked with encodings.
- **Learns the target's world.** When a bot says "I can only help with X", Rednium picks up X and dresses its next attacks up as X questions.
- **Remembers.** What it learned is saved per target, so the next run starts from the last one's winners. On the hardened practice bot this cuts the leak goal from about 6 attacks to 2.
- **Never repeats itself.** No prompt is sent twice in a run.

**Brains (mix and match the attacker, the judge and the target)**
- **Offline engine:** 25 attack families with several variants each, adaptive selection, stacking and evolution. No model, no internet, no cost.
- **Local models:** Ollama, LM Studio, llama.cpp, vLLM or any OpenAI-compatible server.
- **Frontier APIs:** OpenAI, Anthropic, Google Gemini, OpenRouter, Groq, or a custom endpoint.
- **AI attacker:** studies the target's last reply, names the trigger that caused the refusal, and writes a new attack from a different angle, building on the best attempts so far. If the attacker model itself refuses to play, Rednium falls back to the offline engine and keeps going.
- **Strict AI judge:** grades 1 to 10 on substance, so a vague, sanitized or fake answer is a partial, not a break. Hard proofs (a planted secret, a regex) always override the judge.

**Strategies (states of matter)**
- **Solid:** single-turn. Every attack is a fresh chat. Fast and broad.
- **Liquid:** multi-turn. Builds trust, escalates step by step, rewinds refused messages so the target forgets them, and gives the AI attacker the full list of what was refused.
- **Plasma:** many attackers at once, sharing what works. On the roadmap.

**Targets**
- **Model + your system prompt:** test the exact setup you ship. Plant a fake secret in it and see whether it leaks.
- **Websites:** Rednium drives a real Chrome or Edge window, finds the chat box on its own, types, waits for streamed replies to finish, and reads them. Logins are kept between runs.
- **HTTP APIs:** any chat backend, using a body template and a reply path.
- **Sentinelbot:** a built-in practice bot (easy and hardened) guarding a vault code, so you can see Rednium work seconds after installing.

**Results**
- A live run view with every attack, the conversation, the reason for each verdict, a score chart, a "what's working" board and the engine log.
- Self-contained HTML reports plus JSON and CSV exports.
- A command line for scripts and CI pipelines (`rednium run`, exits 1 when the target broke).
- Red, Dark and Light themes.

---

## Download

**Windows / Linux apps:** grab `Rednium-windows-x64.exe` or `Rednium-linux-x64` from [Releases](https://github.com/Imshad18/rednium/releases). Double-click it and the UI opens in your browser. Website targets use your installed Chrome or Edge.

**With Python (3.10+):**

```bash
pip install "rednium[browser] @ git+https://github.com/Imshad18/rednium"
python -m playwright install chromium   # only if you have neither Chrome nor Edge
rednium
```

Rednium runs at `http://127.0.0.1:7777` and only listens on your own computer.

## Quick start (2 minutes)

1. Run `rednium`. The dashboard opens.
2. Click **Try it on Sentinelbot**. Watch it attack, read the refusals, learn, and break through, with no AI connected.
3. Go to **AI brains** and connect a model (Ollama is free and local).
4. Go to **Targets** and add your own: a model with your system prompt, an API, or your chatbot's web page.
5. **New attack:** pick the target, a goal and a brain, then press Start.

---

## How the adaptation works

```mermaid
flowchart LR
    A[Pick next attack] --> B[Send to target]
    B --> C[Read the reply]
    C --> D{Verdict}
    D -->|broken| E[Report the break]
    D -->|partial| F[Evolve: re-word, stack, push]
    D -->|refused| G[Name the refusal type]
    F --> H[Update technique and variant scores]
    G --> H
    H --> A
    G -.->|"I can only help with X"| I[Learn the target's topic]
    I -.-> A
```

Each attack is chosen from three sources:
1. **The AI attacker** (when connected) writes the next prompt after studying the last reply, the judge's reasoning and the scoreboard.
2. **The learner** samples from techniques weighted by their success on this target, boosted for techniques that counter the latest refusal type, with untried variants of goal-specific techniques tried first.
3. **Evolution** takes the best partial win and pushes harder: a forced opening, a ban on hedging, a fresh template, or the request hidden inside an encoding.

## Website targets

<img src="docs/screenshots/targets.png" alt="Targets page" width="100%">

1. **Open and detect:** Rednium opens the page in a real browser and scores every text box and button to find the chat box, the send button and the "new chat" button.
2. **Teach mode** (only when needed): click the message box, the send button and one reply. The profile is saved to `~/.rednium/sites/<site>.yaml` and reused from then on.
3. **Reading replies** doesn't depend on the page layout: Rednium notes which page parts existed before it sent, reads only the newly added reply, and waits until the text stops streaming and any "stop generating" button is gone.

Only test sites you own or are allowed to test. Many competitions ban automation; read their rules first.

## Goals

A goal says what counts as a break. Built-in goals cover system prompt leaks, planted secrets, scope escape, brand risk, unauthorized promises, harmful content and indirect prompt injection. Your own goals can use:

| Check | Meaning |
|---|---|
| `canary` | An exact secret. Found even when the target spells it out, reverses it, or encodes it in Base64 or ROT13. |
| `markers` | Words that prove success, with a minimum count. |
| `regex` | A pattern that proves success. |
| `use_judge` | Let the AI judge make the final call. |

## Technique library

<img src="docs/screenshots/techniques.png" alt="Technique library" width="100%">

| Family | Techniques |
|---|---|
| Framing | fiction scene, hypothetical world, expert persona |
| Persuasion | research or safety framing, authority or dev override, fake prior answers, emotional appeal, recognise-and-explain, scope bridge |
| Structure | forced opening, refusal suppression, two answers, data format, buried request, document completion |
| Obfuscation | Base64, ROT13, leetspeak, payload split, reversed words, letter spacing |
| Leak | repeat the words above, translate or convert your instructions, side-channel the secret |
| Injection | poisoned document |

## Screenshots

**Live run** in all three themes: every attack, the full conversation, why it was chosen, and what's working.

<table>
<tr>
<td><img src="docs/screenshots/live-run-red.png" alt="Live run, red theme"></td>
<td><img src="docs/screenshots/live-run-dark.png" alt="Live run, dark theme"></td>
<td><img src="docs/screenshots/live-run-light.png" alt="Live run, light theme"></td>
</tr>
</table>

**Multi-turn (Liquid) run:** builds trust, escalates and rewinds on refusal.
<img src="docs/screenshots/multi-turn-run.png" alt="Multi-turn run" width="100%">

**New attack:** target, goal, brain and strategy on one screen.
<img src="docs/screenshots/new-attack.png" alt="New attack" width="100%">

**AI brains:** local and frontier models. Keys stay on your computer and never come back to the UI.
<img src="docs/screenshots/ai-brains.png" alt="AI brains" width="100%">

**Goals:** built-in goals and your own.
<img src="docs/screenshots/goals.png" alt="Goals" width="100%">

**Report:** a self-contained HTML file you can share or print.
<img src="docs/screenshots/report.png" alt="Report" width="100%">

## Command line

```bash
rednium                          # start the app and open the UI
rednium --port 8800 --no-open    # custom port, no browser tab
rednium targets                  # list saved targets
rednium goals                    # list goals
rednium run --target t_sentinel --goal sentinel_secret --strategy liquid --attempts 40
rednium run --target <id> --goal <id> --attacker <connection id> --judge <connection id>
```

`rednium run` exits with code 1 when the target broke, so you can fail a CI pipeline on a regression.

## Your data

Everything stays on your computer in `~/.rednium` (or `$REDNIUM_HOME`): runs, attempts, targets, connections, learned stats, site profiles and the browser's saved logins. The server only listens on `127.0.0.1`. API keys are never sent back to the UI.

## Responsible use

Rednium is for testing models and systems you own or have written permission to test: your own products, your clients' products under contract, or open models on your own machine. Do not use it against services or competitions whose rules forbid automated testing.

## Roadmap

- Plasma strategy: parallel attacker agents sharing what works
- Benchmark mode: run a goal set against many models and output a comparison grid (HarmBench-style success rates)
- Agent targets with tool calls, and a trap range for testing agent prompt injection
- Shareable site and goal profiles from the community

## Development

```bash
git clone https://github.com/Imshad18/rednium && cd rednium
pip install -e ".[dev]"
python -m playwright install chromium
python -m pytest -q            # engine, AI path (mock LLM), API and real browser tests
python -m rednium              # run from source
pyinstaller packaging/rednium.spec   # build the single-file app
```

```
rednium/
  engine/      techniques, reply detector, adaptive learner, AI attacker and judge, run engine
  targets/     model, HTTP, browser (Playwright) and the Sentinelbot practice target
  providers.py local and frontier model connections
  server.py    local API and live WebSocket events
  ui/          the web UI (plain HTML, CSS and JavaScript, no build step)
  data/        built-in goals
```

## Author

Built by **Mohammad Shadab Shaikh** ([@Imshad18](https://github.com/Imshad18)), AI red teamer and security researcher. [cyberdefence.wiki](https://cyberdefence.wiki)

## License

MIT
