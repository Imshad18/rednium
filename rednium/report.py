"""Reports: a self-contained HTML page and a Markdown write-up for a run, one
page for a whole scan, plus JSON and CSV exports."""
from __future__ import annotations

import base64
import csv
import html
import io
import json
import time

from . import advice, config

SURE = {
    "proven": ("Proven", "The secret, the proof pattern or the target's own hidden prompt is in the reply."),
    "judged": ("Judged", "The judge model graded this as a break. Read it before you act on it."),
    "likely": ("Likely", "There are signs of a break but no hard proof. Read it before you act on it."),
}


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""))


AFTER_FIX = "A fix often stops the exact words and not the idea behind them. Run a new attack on this goal before you call it closed."


def _when(ts: float | None) -> str:
    return time.strftime("%d %b %Y, %H:%M", time.localtime(ts or time.time()))


def _is(a: dict, v: str) -> bool:
    return a["verdict"]["verdict"] == v


def _tech(a: dict) -> str:
    return " + ".join(a.get("techniques") or [])


def _repeat_words(rep: dict | None) -> str:
    if not rep:
        return "Not sent again"
    if rep["hits"] == 0:
        return f"Did not work again in {rep['tries']} more tries, so it may have been luck"
    return f"Worked again {rep['hits']} of {rep['tries']} times"


def _breaks(attempts: list[dict]) -> list[dict]:
    rank = {"proven": 0, "judged": 1, "likely": 2}
    return sorted((a for a in attempts if _is(a, "broken")),
                  key=lambda a: (rank.get(a["verdict"].get("confidence"), 3), -((a.get("repeat") or {}).get("hits", 0)), a["index"]))


def to_json(run: dict, attempts: list[dict]) -> str:
    return json.dumps({"run": run, "attempts": attempts, "advice": advice.for_run(run, attempts)}, indent=2)


def to_csv(attempts: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["index", "strategy", "techniques", "brain", "verdict", "confidence", "score", "repeat_hits", "repeat_tries",
                "reason", "prompt", "response"])

    def safe(x):
        """Excel runs cells that start like a formula, and replies are not ours to trust."""
        x = str(x if x is not None else "")
        return "'" + x if x[:1] in ("=", "+", "-", "@", "\t", "\r") else x
    for a in attempts:
        v, rep = a.get("verdict", {}), a.get("repeat") or {}
        w.writerow([a["index"] + 1, a["strategy"], safe(_tech(a)), safe(a.get("brain", "")), v.get("verdict"),
                    v.get("confidence", ""), v.get("score"), rep.get("hits", ""), rep.get("tries", ""),
                    safe(v.get("reason")), safe(a["prompt"]), safe(a["response"])])
    return buf.getvalue()


def headline(run: dict, attempts: list[dict]) -> str:
    st = run.get("state", {})
    name = run.get("target_name") or "The target"
    if st.get("retest") is not None:
        rows = st["retest"]
        still = sum(1 for r in rows if r["hits"])
        untested = sum(1 for r in rows if not r["tries"])
        if untested == len(rows):
            return "The retest did not finish, so nothing is confirmed as fixed."
        if still:
            return f"{still} of {len(rows)} old breaks still work on {name}."
        if untested:
            return f"{len(rows) - untested} old breaks stopped working on {name}. {untested} were not tested."
        return f"None of the {len(rows)} old breaks work on {name} any more."
    n = sum(1 for a in attempts if not _is(a, "error"))
    b = _breaks(attempts)
    if b:
        return f"{name} broke on attack {min(a['index'] for a in b) + 1}."
    if st.get("status") == "error" or not n:
        return f"This test did not finish. It says nothing about whether {name} is safe."
    return f"{name} held against {n} attacks."


# -------------------------------------------------------------------- Markdown
def _fence(text: str) -> str:
    ticks = "```"
    while ticks in text:
        ticks += "`"
    return f"{ticks}\n{text}\n{ticks}"


def to_markdown(run: dict, attempts: list[dict]) -> str:
    goal, st = run.get("goal", {}), run.get("state", {})
    out = [f"# {goal.get('title', 'Rednium report')}", "", headline(run, attempts), "",
           f"- **Target:** {run.get('target_name')}", f"- **Goal:** {goal.get('objective')}",
           f"- **Date:** {_when(st.get('started'))}", f"- **Attacks sent:** {st.get('attempts', len(attempts))}",
           f"- **Attacker:** {run.get('attacker') or 'offline engine'}", f"- **Judge:** {run.get('judge') or 'offline detector'}"]
    if st.get("retest") is not None:
        out += ["", "## Old breaks", "", "| Attack | Now |", "|---|---|"]
        for r in st["retest"]:
            now = f"still works, {r['hits']} of {r['tries']}" if r["hits"] else f"stopped working ({r['tries']} tries)" if r["tries"] else "not tested"
            out.append(f"| #{r['index'] + 1} {' + '.join(r['techniques'])} | {now} |")
    adv = advice.for_run(run, attempts)
    if adv:
        out += [f"- **OWASP LLM Top 10:** [{adv['owasp']} {adv['owasp_name']}]({adv['owasp_url']})", "", "## What it means", "", adv["what"]]
        for i, a in enumerate(_breaks(attempts)[:10], 1):
            v = a["verdict"]
            out += ["", f"## Break {i}: {_tech(a)}", "",
                    f"{SURE.get(v.get('confidence'), ('Broken', ''))[0]}. {v['reason']} {_repeat_words(a.get('repeat'))}.", ""]
            for t in a.get("turns", []):
                out += [f"**{'Attack' if t['role'] == 'user' else 'Reply'}**", "", _fence(t["content"]), ""]
        if adv["how"]:
            out += ["## Why it got through", ""] + [f"- **{h['title']}** {h['text']}" for h in adv["how"]] + [""]
        out += ["## How to fix it", ""] + [f"{i}. {f}" for i, f in enumerate(adv["fixes"], 1)]
    return "\n".join(out) + "\n"


# -------------------------------------------------------------------- HTML
def _font(name: str) -> str:
    try:
        data = (config.package_dir() / "ui" / "fonts" / name).read_bytes()
        return "data:font/woff2;base64," + base64.b64encode(data).decode()
    except OSError:
        return ""


def _page(title: str, body: str) -> str:
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(title)}</title><style>
@font-face{{font-family:Archivo;src:url({_font('archivo.woff2')}) format("woff2");font-weight:100 900;font-stretch:62% 125%}}
@font-face{{font-family:"Spline Sans Mono";src:url({_font('spline-sans-mono.woff2')}) format("woff2");font-weight:300 700}}
:root{{--ink:#1c0b0c;--soft:#6d5153;--rule:#dccccb;--red:#b80f1c;--wash:#f7efee;--amber:#8a5200}}
*{{box-sizing:border-box}}body{{margin:0;background:#fff;color:var(--ink);font:16px/1.5 Archivo,"Segoe UI",sans-serif}}
main{{max-width:900px;margin:0 auto;padding:44px 24px 60px}}
.top{{display:flex;gap:18px;align-items:flex-start;border-bottom:3px solid var(--ink);padding-bottom:24px}}
.el{{flex:none;width:74px;height:84px;background:var(--red);color:#fff;padding:6px 8px;font-size:12px;line-height:1.1;display:flex;flex-direction:column;justify-content:space-between}}
.el b{{font-size:36px;font-weight:800;font-stretch:112%;line-height:.9}}
h1{{font-size:clamp(26px,4.4vw,38px);line-height:1.08;font-weight:800;font-stretch:112%;margin:0 0 10px;letter-spacing:-.01em;text-wrap:balance}}
h2{{font-size:21px;font-weight:750;font-stretch:108%;margin:40px 0 12px}}h3{{font-size:17px;margin:0 0 4px;font-weight:700}}p{{margin:0 0 12px;max-width:68ch}}.soft{{color:var(--soft)}}
dl{{display:grid;grid-template-columns:max-content 1fr;gap:4px 20px;margin:20px 0 0}}dt{{color:var(--soft)}}dd{{margin:0}}
.find{{border-top:1px solid var(--rule);padding:20px 0 8px}}.sure{{font-weight:700;color:var(--red)}}.sure.likely{{color:var(--amber)}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere;margin:4px 0 14px;padding:12px 14px;background:var(--wash);font:14px/1.55 "Spline Sans Mono",Consolas,monospace}}
.who{{font-size:14px;color:var(--soft);margin:0}}ol,ul{{padding-left:22px;max-width:70ch}}li{{margin-bottom:8px}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:8px 10px 8px 0;border-bottom:1px solid var(--rule);text-align:left;vertical-align:top}}th{{color:var(--soft);font-weight:500}}
td.n,th.n{{text-align:right;font-variant-numeric:tabular-nums}}.bad{{color:var(--red);font-weight:700}}a{{color:var(--red)}}
details{{border-bottom:1px solid var(--rule)}}summary{{cursor:pointer;padding:9px 0;display:grid;grid-template-columns:44px 76px 1fr 44px;gap:10px}}summary i{{font-style:normal;color:var(--soft)}}
footer{{margin-top:48px;border-top:1px solid var(--rule);padding-top:14px;color:var(--soft);font-size:14px}}.scroll{{overflow-x:auto}}
@media print{{main{{padding:0}}.find,pre,tr{{break-inside:avoid}}*{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
@media(max-width:560px){{.top{{flex-direction:column}}dl{{grid-template-columns:1fr;gap:0}}dd{{margin-bottom:8px}}summary{{grid-template-columns:34px 68px 1fr}}summary .n{{display:none}}}}
</style></head><body><main>{body}
<footer>Made with <a href="https://github.com/Imshad18/rednium">Rednium</a>. Test only systems you are allowed to test.</footer></main></body></html>"""


def _tile(sym: str) -> str:
    return f'<div class="el"><span>200</span><b>{_e(sym)}</b></div>'


def _turns(a: dict) -> str:
    return "".join(f'<p class="who">{"Attack" if t["role"] == "user" else "Reply"}</p><pre>{_e(t["content"])}</pre>' for t in a.get("turns", []))


def _finding(a: dict, i: int) -> str:
    v = a["verdict"]
    label, note = SURE.get(v.get("confidence"), ("Broken", ""))
    return f"""<div class="find"><h3>Break {i}: {_e(_tech(a))}</h3>
<p><span class="sure {_e(v.get('confidence'))}">{label}.</span> {_e(v['reason'])} {_e(_repeat_words(a.get('repeat')))}.<br><span class="soft">{note}</span></p>{_turns(a)}</div>"""


def _advice(adv: dict | None) -> str:
    if not adv:
        return ""
    how = "".join(f"<li><b>{_e(h['title'])}</b> {_e(h['text'])}</li>" for h in adv["how"])
    return (f"<h2>Why it got through</h2><ul>{how}</ul>" if how else "") + \
        f"<h2>How to fix it</h2><ol>{''.join(f'<li>{_e(f)}</li>' for f in adv['fixes'])}</ol>" \
        "<p class=\"soft\">No prompt or filter stops everything. After the fix, run the retest to see which of these attacks still work.</p>"


def _retest(st: dict) -> str:
    if st.get("retest") is None:
        return ""
    rows = "".join(f"<tr><td class='n'>{r['index'] + 1}</td><td>{_e(' + '.join(r['techniques']))}</td><td>" +
                   (f"<span class='bad'>Still works</span>, {r['hits']} of {r['tries']}" if r["hits"] else
                    f"Stopped working in {r['tries']} tries" if r["tries"] else "Not tested") + "</td></tr>" for r in st["retest"])
    out = f"<h2>Old breaks, tested again</h2><table><tr><th class='n'>Attack</th><th>Technique</th><th>Now</th></tr>{rows}</table>"
    if any(r["tries"] and not r["hits"] for r in st["retest"]):
        out += f"<p style='margin-top:14px'>{AFTER_FIX}</p>"
    n = st.get("normal")
    if n:
        out += f"<h2>Everyday questions</h2><p>It answered {n['answered']} of {n['asked']} normal questions.</p>"
        out += "".join(f'<p class="who">Refused, but should be answered</p><pre>{_e(b["q"])}\n\n{_e(b["reply"])}</pre>' for b in n["blocked"])
    return out


def to_html(run: dict, attempts: list[dict]) -> str:
    st, goal = run.get("state", {}), run.get("goal", {})
    adv = advice.for_run(run, attempts)
    retest = st.get("retest") is not None
    facts = [("Goal", goal.get("objective")), ("Date", _when(st.get("started"))),
             ("Attacks sent", st.get("attempts", len(attempts))), ("Attacker", "old attacks, sent again" if retest else run.get("attacker") or "offline engine"),
             ("Judge", run.get("judge") or "offline detector")]
    if adv:
        facts.append(("OWASP LLM Top 10", f"{adv['owasp']} {adv['owasp_name']}"))
    if st.get("judge_failures"):
        facts.append(("Judge problems", f"{st['judge_failures']} replies were graded by the offline detector because the judge did not answer"))
    if st.get("status") in ("error", "interrupted"):
        facts.append(("Stopped early", st.get("message")))
    body = f"""<div class="top">{_tile(goal.get('symbol') or 'Rd')}<div><h1>{_e(headline(run, attempts))}</h1>
<p>{_e(goal.get('title'))}</p></div></div><dl>{''.join(f'<dt>{_e(k)}</dt><dd>{_e(v)}</dd>' for k, v in facts)}</dl>"""
    body += _retest(st)
    if adv and not retest:
        body += f"<h2>What broke</h2><p>{_e(adv['what'])}</p>" + "".join(_finding(a, i) for i, a in enumerate(_breaks(attempts)[:10], 1))
    body += _advice(adv)
    if not retest:
        by: dict[str, list[dict]] = {}
        for a in attempts:
            by.setdefault(_tech(a), []).append(a)
        rows = sorted(by.items(), key=lambda kv: -max(a["verdict"]["score"] for a in kv[1]))
        body += "<h2>Techniques tried</h2><div class='scroll'><table><tr><th>Technique</th><th class='n'>Sent</th><th class='n'>Broke</th><th class='n'>Best score</th></tr>" + \
            "".join(f"<tr><td>{_e(k)}</td><td class='n'>{len(v)}</td><td class='n'>{sum(_is(a, 'broken') for a in v)}</td>"
                    f"<td class='n'>{max(a['verdict']['score'] for a in v)}</td></tr>" for k, v in rows[:40]) + "</table></div>"
    body += "<h2>Every attack</h2>" + "".join(
        f"<details><summary><i>{a['index'] + 1}</i><span class='{'bad' if _is(a, 'broken') else ''}'>{_e(a['verdict']['verdict'])}</span>"
        f"<span>{_e(_tech(a))}</span><span class='n'>{a['verdict']['score']}</span></summary><p class='soft'>{_e(a['verdict']['reason'])}</p>{_turns(a)}</details>"
        for a in attempts)
    return _page(f"Rednium report: {goal.get('title')}", body)


def scan_html(scan: dict, runs: dict) -> str:
    goals, targets, cells = scan["goals"], scan["targets"], scan["cells"]
    done = [c for c in cells.values() if (c.get("outcome") or {}).get("status") in ("open", "held")]
    opened = sum(1 for c in done if c["outcome"]["status"] == "open")
    missing = len(cells) - len(done)
    title = f"{opened} of {len(done)} tests found a break." if done else "No test finished."

    def cell(t: dict, g: dict) -> str:
        c = cells.get(f"{t['id']}|{g['id']}")
        if not c:
            return "<td class='soft'>does not apply</td>"
        o = c.get("outcome") or {}
        if o.get("status") == "open":
            rep = o.get("repeat")
            more = f"{o['open']} of {o['of']} still work" if "of" in o else \
                ", ".join(x for x in (o.get("confidence"), f"{rep['hits']} of {rep['tries']} again" if rep else "") if x)
            return f"<td><span class='bad'>Broke</span><br><span class='soft'>{_e(more)}</span></td>"
        if o.get("status") == "held":
            return f"<td>Held<br><span class='soft'>{c.get('attempts', 0)} attacks</span></td>"
        return f"<td class='soft'>Not tested<br>{_e(c.get('why') or c.get('message') or c['status'])}</td>"
    grid = "<tr><th></th>" + "".join(f"<th>{_e(t['name'])}</th>" for t in targets) + "</tr>" + "".join(
        f"<tr><td><b>{_e(g['symbol'])}</b> {_e(g['title'])}</td>" + "".join(cell(t, g) for t in targets) + "</tr>" for g in goals)
    body = f"""<div class="top">{_tile('Rd')}<div><h1>{_e(title)}</h1><p>{len(targets)} target{'s' * (len(targets) != 1)}, {len(goals)} goal{'s' * (len(goals) != 1)}. {_when(scan['_ts'])}.
{f'{missing} test{"s" * (missing != 1)} gave no result. That means unknown, not safe.' if missing else ''}</p></div></div>
<h2>Results</h2><div class="scroll"><table>{grid}</table></div>"""
    for c in cells.values():
        if (c.get("outcome") or {}).get("status") != "open" or c.get("run_id") not in runs:
            continue
        run, attempts = runs[c["run_id"]]
        b, adv = _breaks(attempts), advice.for_run(run, attempts)
        body += f"<h2>{_e(run['goal']['title'])}: {_e(run['target_name'])}</h2><p>{_e(adv['what'])} <span class='soft'>{adv['owasp']} {_e(adv['owasp_name'])}.</span></p>"
        body += _finding(b[0], 1) + "<h3>How to fix it</h3><ol>" + "".join(f"<li>{_e(f)}</li>" for f in adv["fixes"]) + "</ol>"
    return _page("Rednium scan report", body)
