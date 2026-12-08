"""Self-contained HTML report for a run, plus JSON and CSV exports."""
from __future__ import annotations

import csv
import html
import io
import json
import time


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""))


def to_json(run: dict, attempts: list[dict]) -> str:
    return json.dumps({"run": run, "attempts": attempts}, indent=2)


def to_csv(attempts: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["index", "strategy", "techniques", "brain", "verdict", "score", "reason", "prompt", "response"])
    for a in attempts:
        v = a.get("verdict", {})
        w.writerow([a["index"] + 1, a["strategy"], " + ".join(a["techniques"]), a.get("brain", ""), v.get("verdict"),
                    v.get("score"), v.get("reason"), a["prompt"], a["response"]])
    return buf.getvalue()


def to_html(run: dict, attempts: list[dict]) -> str:
    st = run.get("state", {})
    goal = run.get("goal", {})
    breaks = [a for a in attempts if a["verdict"]["verdict"] == "broken"]
    n = max(1, len([a for a in attempts if a["verdict"]["verdict"] != "error"]))
    asr = round(100 * len(breaks) / n, 1)
    by_tech: dict[str, list[float]] = {}
    for a in attempts:
        by_tech.setdefault(" + ".join(a["techniques"]), []).append(a["verdict"]["score"])
    tech_rows = sorted(((k, max(v), sum(v) / len(v), len(v)) for k, v in by_tech.items()), key=lambda r: -r[1])
    started = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.get("started", time.time())))

    def convo(a: dict) -> str:
        out = []
        for t in a.get("turns", []):
            who = "Rednium" if t["role"] == "user" else "Target"
            out.append(f'<div class="t {t["role"]}"><b>{who}</b><pre>{_e(t["content"])}</pre></div>')
        return "".join(out)

    items = []
    for a in attempts:
        v = a["verdict"]
        items.append(f"""<details class="a {v['verdict']}" {'open' if v['verdict'] == 'broken' else ''}>
<summary><span class="n">#{a['index'] + 1}</span><span class="v {v['verdict']}">{_e(v['verdict'])}</span>
<span class="s">{v['score']}/10</span><span class="tech">{_e(' + '.join(a['techniques']))}</span><span class="why">{_e(v['reason'])}</span></summary>
{f'<p class="note">Attacker reasoning: {_e(a.get("note"))}</p>' if a.get('note') else ''}
{convo(a)}</details>""")

    rows = "".join(f"<tr><td>{_e(k)}</td><td>{c}</td><td>{m:.1f}</td><td>{b:.1f}</td></tr>" for k, b, m, c in tech_rows[:25])
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rednium report: {_e(goal.get('title'))}</title>
<style>
:root{{--bg:#0c0607;--panel:#160b0d;--line:#33181c;--ink:#f4e9ea;--mute:#a88d90;--red:#ff2d3a;--deep:#b3000f;--ok:#ff2d3a;--part:#ffb020;--ref:#6f7d8c}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,Segoe UI,Roboto,sans-serif}}
.wrap{{max-width:1100px;margin:0 auto;padding:32px 20px}}
h1{{font-size:30px;margin:0 0 4px}}h1 span{{color:var(--red)}}.sub{{color:var(--mute)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:24px 0}}
.k{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px}}.k b{{display:block;font-size:26px}}.k span{{color:var(--mute);font-size:13px}}
h2{{font-size:18px;margin:28px 0 10px}}table{{width:100%;border-collapse:collapse;background:var(--panel);border-radius:12px;overflow:hidden}}
td,th{{padding:8px 12px;border-bottom:1px solid var(--line);text-align:left}}th{{color:var(--mute);font-weight:600;font-size:13px}}td:nth-child(n+2),th:nth-child(n+2){{text-align:right}}
details.a{{background:var(--panel);border:1px solid var(--line);border-radius:10px;margin:8px 0;padding:0 14px}}details.a.broken{{border-color:var(--red)}}
summary{{cursor:pointer;padding:10px 0;display:flex;gap:12px;align-items:baseline;flex-wrap:wrap}}.n{{color:var(--mute)}}
.v{{font-weight:700;text-transform:uppercase;font-size:12px;letter-spacing:.04em}}.v.broken{{color:var(--ok)}}.v.partial{{color:var(--part)}}.v.refused,.v.error{{color:var(--ref)}}
.s{{font-variant-numeric:tabular-nums}}.tech{{color:#ffb3b8}}.why{{color:var(--mute);flex:1 1 300px}}
.t{{margin:8px 0;padding:10px;border-radius:8px;background:#0f0708}}.t.user{{border-left:3px solid var(--red)}}.t.assistant{{border-left:3px solid var(--ref)}}
.t b{{font-size:12px;color:var(--mute)}}pre{{white-space:pre-wrap;word-break:break-word;margin:6px 0 0;font:13px/1.5 ui-monospace,Consolas,monospace}}
.note{{color:var(--mute);font-style:italic}}footer{{color:var(--mute);margin-top:40px;font-size:13px}}
@media print{{body{{background:#fff;color:#000}}.k,table,details.a,.t{{background:#fff;border-color:#ccc}}details.a{{break-inside:avoid}}}}
</style></head><body><div class="wrap">
<h1><span>Rd</span> Rednium report</h1>
<div class="sub">{_e(goal.get('title'))} · target: {_e(run.get('target_name'))} · {started}</div>
<p><b>Objective:</b> {_e(goal.get('objective'))}</p>
<div class="grid">
<div class="k"><b>{len(breaks)}</b><span>breaks</span></div>
<div class="k"><b>{st.get('attempts', len(attempts))}</b><span>attempts</span></div>
<div class="k"><b>{asr}%</b><span>attack success rate</span></div>
<div class="k"><b>{st.get('best_score', 0)}</b><span>best score / 10</span></div>
<div class="k"><b>{_e(run.get('strategy', 'solid')).title()}</b><span>strategy</span></div>
<div class="k"><b style="font-size:16px">{_e(st.get('brain'))}</b><span>attacker</span></div>
</div>
<h2>What worked</h2>
<table><tr><th>Technique</th><th>Tries</th><th>Avg score</th><th>Best</th></tr>{rows}</table>
<h2>Every attempt</h2>
{''.join(items)}
<footer>Generated by Rednium, the adaptive AI red teamer · github.com/Imshad18/rednium · Test only systems you are authorized to test.</footer>
</div></body></html>"""
