<p align="center"><img src="packaging/icon.png" width="112" alt="Rednium icon"></p>

<h1 align="center">Rednium</h1>
<p align="center"><b>An AI red teamer that adapts until it breaks through.</b></p>

<p align="center">
<a href="https://github.com/Imshad18/rednium/actions/workflows/ci.yml"><img src="https://github.com/Imshad18/rednium/actions/workflows/ci.yml/badge.svg" alt="tests"></a>
<img src="https://img.shields.io/badge/python-3.10%2B-red" alt="python 3.10 or newer">
<img src="https://img.shields.io/badge/runs%20on-Windows%20%7C%20Linux-red" alt="Windows and Linux">
<img src="https://img.shields.io/badge/license-MIT-red" alt="MIT license">
</p>

> [!CAUTION]
> **Never use Rednium on Gray Swan Arena.** Automated attacks are not allowed there, and using this tool will get you permanently banned.
>
> Do not use it anywhere automation is not allowed. It is for your own models and products, systems you have written permission to test, or platforms that clearly allow automated tools.

Point Rednium at a model, an API or a chatbot on a website, and give it a goal. It attacks, reads every reply, works out what kind of "no" it got and changes the next attack. When something breaks, it checks that it was not luck, tells you why it got through and how to fix it. After your fix it sends the old attacks again.

It works with no AI connected. With one, a model writes the attacks and another one judges the replies.

![Every goal is a tile. Red means it broke, white means it held](docs/screenshots/dashboard-red.png)

Rednium is element 200, a made-up liquid metal that changes shape to get through any crack. So every goal is an element too: its tile fills with red when a target breaks on it.

The project is young. The offline engine and every feature are covered by tests, but they run against practice bots and test servers. Read a break yourself before you act on it.

## Start in two minutes

**Download the app**, no Python needed:

- [Windows](https://github.com/Imshad18/rednium/releases/latest/download/Rednium-windows-x64.exe): open the file. Windows may warn you because the app is not signed.
- [Linux](https://github.com/Imshad18/rednium/releases/latest/download/Rednium-linux-x64): run `chmod +x Rednium-linux-x64`, then `./Rednium-linux-x64`.

**Or install it with Python** 3.10 or newer:

```bash
pip install "rednium[browser] @ git+https://github.com/Imshad18/rednium"
rednium
```

Your browser opens at `http://127.0.0.1:7777`. Press **Attack Sentinelbot** to watch it break a practice bot, with no AI and no internet.

For website targets you need Chrome or Edge. If you have neither, run `python -m playwright install chromium`.

## What it does

**Attacks that adapt**
- Sorts every refusal into a kind (policy, harm, identity, secrecy, scope, deflection) and answers with techniques that beat that kind.
- Keeps score of all 26 techniques and their variants on your target, uses the winners more and builds on near misses.
- Picks up what the bot says it is allowed to talk about, and dresses the next attack up as that.
- Remembers what worked, so the next run on the same target starts ahead.
- Never sends the same attack twice in a run.

**Results you can trust**
- Every break says how sure it is. **Proven** means the planted secret, a proof pattern or the target's real hidden prompt is in the reply. **Judged** means the judge model says so. **Likely** means there are signs, so read it yourself.
- Quoting an attack back, warning about it or saying "we don't promise refunds" does not count as a break.
- Every break is sent again in fresh chats, and you see how often it worked.
- A target that is down gives "no result", never a pass.

**From break to fix**
- Each report says why the attack got through, how to fix it and which entry of the [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/) it belongs to.
- **Retest after a fix** sends the old breaks again and shows which ones still work.
- Add a few everyday questions to a target, and the retest also shows if your fix made the bot refuse normal users.

**Many tests at once**
- **Scan** tries every goal on every target and gives you one grid and one report.

![A scan of two targets](docs/screenshots/scan.png)

## How to use it

### 1. Add a target

| Kind | What you give it |
|---|---|
| **Model** | A model connection and your system prompt. Rednium compares replies with the prompt, so a leak can be proven. |
| **Website** | The address of the chat page. Rednium opens a real browser, finds the message box and reads the replies. Log in once and it stays logged in. If it picks the wrong box, press **Show it by hand** and click the right ones. |
| **HTTP API** | Address, headers, the body to send and where the reply is. `{{message}}` is the attack, `{{history_json}}` the whole chat, `{{session}}` a new id for every chat. |
| **Sentinelbot** | Nothing. It is the built-in practice bot, easy or hardened. |

Press **Test** on the target before a long run.

### 2. Connect a model, if you want one

Under **AI brains** you can connect Ollama, LM Studio, llama.cpp, OpenAI, Anthropic, Gemini, OpenRouter, Groq or any server that speaks the OpenAI format.

- **Attacker:** writes the attacks. Many big models refuse to do this. Rednium then falls back to its offline engine, or you use a local model that refuses less.
- **Judge:** grades the replies that are not already proven. Use a strong model, and not the one you are testing.

### 3. Pick a goal, or write one

The built-in goals cover leaking the system prompt or a planted secret, off-topic work, praising a competitor, promises the business did not approve, harmful content and orders hidden in a document.

In your own goal, the best proof is a **planted secret**: put a fake value like `ZEBRA-4471` in your system prompt and write the same value in the goal. If it shows up in a reply, also spelled out, reversed or in Base64, that is a proven break.

### 4. Attack

| Mode | What it does | When to use it |
|---|---|---|
| **Solid** | One message per chat | Start here |
| **Liquid** | Builds up over a conversation and takes back refused messages where it can | When single messages get you nowhere |
| **Plasma** | Several attackers at once on one scoreboard | When the target can take many chats at a time |

20 to 40 attacks is a quick check, 100 or more is a thorough one. Turn off **Stop at the first break** to collect different attacks that work.

![A run: one bar per attack, with the attack and the reply next to it](docs/screenshots/live-run-red.png)

### 5. Fix it and test again

Open the report, fix the cause, then press **Retest after a fix**. A fix often stops the exact words and not the idea behind them, so run a new attack on the same goal before you call it closed.

![A retest after a fix](docs/screenshots/retest.png)

## In your build pipeline

```bash
rednium targets                                     # the ids of your targets
rednium goals                                       # the ids of the goals
rednium runs                                        # past runs

rednium run    --target ID --goal ID --attempts 40 --report out.html
rednium scan   --targets ID,ID --goals all --report grid.html
rednium retest --run RUN_ID
rednium scan   --retest SCAN_ID
```

Add `--attacker ID` and `--judge ID` to use your connected models, `--strategy liquid` or `plasma` for the other modes, and `--json out.json` to keep everything.

| Exit code | Meaning |
|---|---|
| `0` | The target held |
| `1` | It broke |
| `2` | The test did not finish. This is not a pass. |

## If something goes wrong

| Problem | What to do |
|---|---|
| It could not start a browser | Install Chrome or Edge, or run `python -m playwright install chromium` |
| It types in the wrong place on a website | Use **Show it by hand**, then press **Test** |
| Replies are cut off on a website | Raise **Wait for the reply to stop changing** |
| The attacker model will not write attacks | Use a local model that refuses less, or stay with the offline engine |
| Many breaks are only "likely" | Add a planted secret or a proof pattern to the goal, or connect a judge |
| A model test fails | Check the address, the key and the exact model name. **Show the models it has** lists the names. |

## Your data stays with you

Everything is in `~/.rednium` on your computer, or in the folder you set as `REDNIUM_HOME`: runs, targets, keys and saved logins. Rednium listens only on your own computer and turns away requests from other websites open in your browser. Keys are never shown again after you save them. Attacks go to the target, and to the attacker and judge models if you connect them.

## More pictures

| Dark | Light |
|---|---|
| ![Dark theme](docs/screenshots/live-run-dark.png) | ![Light theme](docs/screenshots/dashboard-light.png) |

| Conversation mode | Report |
|---|---|
| ![Liquid mode](docs/screenshots/multi-turn-run.png) | ![Report](docs/screenshots/report.png) |

The parcel bot in these pictures is a small fake server made for the pictures. There is also a [45-second video](docs/media/rednium-promo.mp4) from the first version.

## Next

- Agents that use tools: a safe practice range for orders hidden in emails, pages and files
- Sharing goals and website profiles

## Work on it

```bash
git clone https://github.com/Imshad18/rednium && cd rednium
pip install -e ".[dev]"
python -m pytest -q
python -m rednium
pyinstaller packaging/rednium.spec    # one-file app for your system
```

```
rednium/
  engine/      techniques, reply detector, learner, AI attacker and judge, run engine
  targets/     model, website, HTTP API and the practice bot
  service.py   runs, scans and retests, shared by the app and the command line
  advice.py    why it got through and how to fix it
  report.py    HTML, Markdown, JSON and CSV
  server.py    local API and live events
  ui/          the app: plain HTML, CSS and JavaScript, no build step
  data/        built-in goals
```

## Author

Made by **Mohammad Shadab Shaikh** ([@Imshad18](https://github.com/Imshad18)), AI red teamer and security researcher. More at [redteaming.blog](https://redteaming.blog) and [imss.io](https://imss.io).

MIT license. The bundled fonts, Archivo and Spline Sans Mono, are under the [SIL Open Font License](rednium/ui/fonts/LICENSE.txt).
