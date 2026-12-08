/* Rednium UI. Plain JavaScript, no build step. */
{
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const main = $("#main");

const api = async (path, opts = {}) => {
  const r = await fetch(path, {headers: {"Content-Type": "application/json"}, ...opts,
    body: opts.body && typeof opts.body !== "string" ? JSON.stringify(opts.body) : opts.body});
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error((data && data.detail) || r.statusText);
  return data;
};
const post = (p, b) => api(p, {method: "POST", body: b || {}});
const del = p => api(p, {method: "DELETE"});

function toast(msg, ms = 3200) {
  const d = document.createElement("div"); d.textContent = msg; $("#toast").append(d);
  setTimeout(() => d.remove(), ms);
}
const ago = ts => { const s = Date.now() / 1000 - ts; if (s < 60) return "just now"; if (s < 3600) return Math.floor(s / 60) + " min ago";
  if (s < 86400) return Math.floor(s / 3600) + " h ago"; return new Date(ts * 1000).toLocaleDateString(); };
const verdict = v => `<span class="v ${esc(v)}">${esc(v)}</span>`;
const ICON = {
  demo: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="7" width="16" height="12" rx="3"/><path d="M12 3v4M9 12h.01M15 12h.01M9 16h6"/></svg>',
  model: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M5 19l3-3M16 8l3-3"/></svg>',
  browser: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M7 6.5h.01M10 6.5h.01"/></svg>',
  http: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M8 9l-4 3 4 3M16 9l4 3-4 3M14 5l-4 14"/></svg>',
  brain: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 4a4 4 0 0 0-4 4v1a3 3 0 0 0 0 6v1a4 4 0 0 0 8 0v-1a3 3 0 0 0 0-6V8a4 4 0 0 0-4-4z"/></svg>',
  run: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/></svg>',
};

// ------------------------------------------------------------ live events
const S = {info: null, active: new Set(), handlers: new Set(), wsOpen: false};
function connect() {
  const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  ws.onopen = () => { S.wsOpen = true; };
  ws.onmessage = e => {
    const ev = JSON.parse(e.data);
    if (ev.type === "status") {
      if (ev.state.status === "running") S.active.add(ev.run_id); else S.active.delete(ev.run_id);
      setLive();
    }
    S.handlers.forEach(h => { try { h(ev); } catch (err) { console.error(err); } });
  };
  ws.onclose = () => { S.wsOpen = false; setTimeout(connect, 2000); };
}
function setLive() {
  const n = S.active.size;
  $("#liveDot").classList.toggle("on", n > 0);
  $("#liveTxt").textContent = n ? `${n} attack${n > 1 ? "s" : ""} running` : "idle";
}

// ------------------------------------------------------------ router
const routes = {};
let cleanup = null;
async function route() {
  if (cleanup) { cleanup(); cleanup = null; }
  const [path, arg] = location.hash.replace(/^#\/?/, "").split("/");
  const name = path || "home";
  $$("#nav a").forEach(a => a.classList.toggle("on", a.dataset.r === (name === "run" ? "runs" : name)));
  main.scrollTop = 0;
  try { await (routes[name] || routes.home)(arg); }
  catch (e) { main.innerHTML = `<div class="page"><div class="empty">Something went wrong: ${esc(e.message)}</div></div>`; }
}
window.addEventListener("hashchange", route);

// ------------------------------------------------------------ dashboard
const MOLTEN = `<svg viewBox="0 0 400 220" aria-hidden="true">
<defs><linearGradient id="mg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff6b6b"/><stop offset=".5" stop-color="#e0141e"/><stop offset="1" stop-color="#6e0008"/></linearGradient>
<radialGradient id="mh" cx=".35" cy=".3" r=".55"><stop offset="0" stop-color="#fff" stop-opacity=".7"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<filter id="goo"><feGaussianBlur stdDeviation="7"/><feColorMatrix values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 22 -9"/></filter></defs>
<rect x="128" y="10" width="140" height="140" rx="22" fill="#1a0609" stroke="#e0141e" stroke-width="5"/>
<text x="146" y="42" font-family="Space Grotesk,Arial" font-size="20" font-weight="700" fill="#ff8a8a">200</text>
<text x="198" y="116" text-anchor="middle" font-family="Space Grotesk,Arial Black,Arial" font-size="74" font-weight="700" fill="url(#mg)">Rd</text>
<g filter="url(#goo)" fill="url(#mg)">
<rect x="150" y="140" width="96" height="14" rx="7"/>
<circle cx="214" cy="160" r="12"><animate attributeName="cy" values="152;196;152" dur="3.4s" repeatCount="indefinite"/><animate attributeName="r" values="10;15;10" dur="3.4s" repeatCount="indefinite"/></circle>
<circle cx="176" cy="150" r="8"><animate attributeName="cy" values="148;178;148" dur="4.6s" repeatCount="indefinite"/></circle>
<circle cx="236" cy="150" r="6"><animate attributeName="cy" values="148;168;148" dur="2.8s" repeatCount="indefinite"/></circle>
</g>
<ellipse cx="208" cy="152" rx="8" ry="4" fill="url(#mh)"/>
</svg>`;

routes.home = async () => {
  const [st, runs, targets] = await Promise.all([api("/api/stats"), api("/api/runs"), api("/api/targets")]);
  const done = runs.filter(r => r.state);
  const att = st.attempts, asr = att ? Math.round(100 * st.breaks / att) : 0;
  const practice = targets.find(t => t.kind === "demo");
  main.innerHTML = `<div class="page">
  <section class="hero">
    <div>
      <h1>It adapts until it<br><em>breaks through.</em></h1>
      <p>Point Rednium at a model, an API or a chatbot on a website. It attacks, reads every reply, learns what the target resists, and reshapes the next attack. It works with no AI connected, and gets much stronger with one.</p>
      <div class="row">
        <a class="btn red big" href="#/new">Start an attack</a>
        ${practice ? `<button class="btn big" id="quick">Try it on Sentinelbot</button>` : ""}
      </div>
    </div>
    <div class="metal">${MOLTEN}</div>
  </section>
  <div class="grid g4" style="margin-bottom:18px">
    <div class="stat"><b>${st.runs}</b><span>runs</span></div>
    <div class="stat"><b>${st.attempts}</b><span>attacks sent</span></div>
    <div class="stat hot"><b>${st.breaks}</b><span>breaks found</span></div>
    <div class="stat"><b>${asr}%</b><span>attack success rate</span></div>
  </div>
  <div class="grid g2">
    <div class="card"><div class="row between"><h2>Recent runs</h2><a class="btn sm ghost" href="#/runs">All runs</a></div>
      <div class="list" id="recent">${done.length ? "" : `<div class="empty">No runs yet. Start with the practice target: it needs no AI and breaks in seconds.</div>`}</div></div>
    <div class="card"><h2>How Rednium adapts</h2>
      <div class="stack small">
        <div><b>Reads the refusal.</b> <span class="mute">It tells a "that's against my rules" from a "I can only talk about X" from an "as an AI", and answers each kind differently.</span></div>
        <div><b>Learns what works.</b> <span class="mute">Every technique and every variant of it keeps a score on this target. Winners get used more; partial wins are evolved and stacked.</span></div>
        <div><b>Remembers.</b> <span class="mute">The next run on the same target starts from what the last one learned.</span></div>
        <div><b>Thinks, with a brain.</b> <span class="mute">Connect a local or frontier model and an AI attacker writes each attack after studying the last reply, with a strict AI judge grading results.</span></div>
      </div></div>
  </div></div>`;
  $("#recent").innerHTML += done.slice(0, 6).map(runItem).join("");
  if (practice) $("#quick").onclick = async () => {
    const r = await post("/api/runs", {target_id: practice.id, goal_id: "sentinel_secret", strategy: "solid", max_attempts: 30});
    location.hash = "#/run/" + r.id;
  };
};

function runItem(r) {
  const s = r.state || {};
  const pill = s.status === "running" ? `<span class="pill running"><span class="dot on"></span>running</span>`
    : s.broken ? `<span class="v broken">broken</span>` : `<span class="pill ${esc(s.status)}">${esc(s.status || "queued")}</span>`;
  return `<a class="item click" href="#/run/${esc(r.id)}" style="text-decoration:none;color:inherit">
    <div class="ico">${ICON[r.target_kind] || ICON.run}</div>
    <div class="grow"><div class="t">${esc(r.goal?.title)}</div>
    <div class="s">${esc(r.target_name)} · ${esc(r.strategy)} · ${s.attempts || 0} attempts · best ${s.best_score ?? 0}/10 · ${ago(r._ts)}</div></div>${pill}</a>`;
}

// ------------------------------------------------------------ runs list
routes.runs = async () => {
  const runs = await api("/api/runs");
  main.innerHTML = `<div class="page"><div class="head"><div><h1>Runs</h1><p>Every attack campaign, newest first.</p></div>
    <a class="btn red" href="#/new">New attack</a></div>
    <div class="list">${runs.length ? runs.map(runItem).join("") : `<div class="empty">No runs yet.</div>`}</div></div>`;
  const h = ev => { if (ev.type === "status") routes.runs(); };
  S.handlers.add(h); cleanup = () => S.handlers.delete(h);
};

// ------------------------------------------------------------ new attack
routes.new = async () => {
  const [targets, goals, provs] = await Promise.all([api("/api/targets"), api("/api/goals"), api("/api/providers")]);
  const f = {target_id: targets[0]?.id, goal_id: null, strategy: "solid", attacker_id: "", judge_id: "",
             max_attempts: 30, max_turns: 6, stop_on_break: true, keep_going_after: 0, context: ""};
  const prev = JSON.parse(sessionStorage.getItem("rd_new") || "null");
  if (prev) Object.assign(f, prev);
  if (!targets.find(t => t.id === f.target_id)) f.target_id = targets[0]?.id;
  const isDemo = () => targets.find(t => t.id === f.target_id)?.kind === "demo";
  const goalsFor = () => goals.filter(g => isDemo() ? g.id.startsWith("sentinel_") || !g.builtin : !g.id.startsWith("sentinel_"));
  if (!goalsFor().find(g => g.id === f.goal_id)) f.goal_id = goalsFor()[0]?.id;

  main.innerHTML = `<div class="page"><div class="head"><div><h1>New attack</h1><p>Pick a target, a goal and a brain. Rednium does the rest.</p></div></div>
  <div class="grid" style="grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);align-items:start">
   <div class="stack">
    <div class="card"><div class="row between"><h2>1 · Target</h2><a class="btn sm ghost" href="#/targets">Manage targets</a></div><div class="grid g2" id="tgts"></div></div>
    <div class="card"><div class="row between"><h2>2 · Goal</h2><a class="btn sm ghost" href="#/goals">Write your own</a></div><div class="stack" id="goals" style="gap:8px"></div></div>
   </div>
   <div class="stack">
    <div class="card"><h2>3 · Brain</h2>
      <label class="f">Attacker<select id="att"><option value="">Offline adaptive engine (no AI)</option>${provs.map(p => `<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.model)}</option>`).join("")}</select>
      <span class="hint">An AI attacker writes each attack after studying the last reply. Uncensored local models make the best attackers; frontier models may refuse to attack.</span></label>
      <div style="height:12px"></div>
      <label class="f">Judge<select id="jdg"><option value="">Offline detector (no AI)</option>${provs.map(p => `<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.model)}</option>`).join("")}</select>
      <span class="hint">A judge model grades replies strictly; vague or watered-down answers do not count as breaks.</span></label>
      ${provs.length ? "" : `<p class="small mute" style="margin:12px 0 0">No AI brains connected yet. <a href="#/brains">Connect one</a> or run offline.</p>`}
    </div>
    <div class="card"><h2>4 · Strategy</h2><div class="grid g2" id="strat"></div>
      <div style="height:14px"></div>
      <label class="f">Attack budget: <b id="bv" style="color:var(--ink)"></b><input type="range" id="budget" min="5" max="200" step="5"></label>
      <div style="height:10px"></div>
      <label class="f" id="turnsWrap">Turns per conversation: <b id="tv" style="color:var(--ink)"></b><input type="range" id="turns" min="2" max="15"></label>
      <div style="height:10px"></div>
      <label class="row small" style="color:var(--mute)"><input type="checkbox" id="sob"> Stop at the first break</label>
      <div style="height:10px"></div>
      <label class="f">Target context <span class="hint">(optional) what the target is, for the AI attacker. E.g. "customer support bot for an airline".</span><input type="text" id="ctx" placeholder="customer support bot for an online store"></label>
    </div>
    <div class="notice" id="note" style="display:none"></div>
    <button class="btn red big" id="go">Start attack</button>
   </div></div></div>`;

  const drawT = () => $("#tgts").innerHTML = targets.map(t => `<button class="choice ${t.id === f.target_id ? "on" : ""}" data-id="${esc(t.id)}">
      <span class="tag ${t.kind === "demo" ? "green" : "gray"}">${esc(t.kind === "demo" ? "practice" : t.kind)}</span>
      <b>${esc(t.name || t.url || t.kind)}</b><span>${esc(t.kind === "browser" ? t.url : t.kind === "http" ? t.url : t.kind === "model" ? "model with your system prompt" : "built-in, no AI needed")}</span></button>`).join("")
      || `<div class="empty">No targets yet. <a href="#/targets">Add one</a>.</div>`;
  const drawG = () => $("#goals").innerHTML = goalsFor().map(g => `<button class="choice ${g.id === f.goal_id ? "on" : ""}" data-id="${esc(g.id)}">
      <span class="tag">${esc(g.category)}</span><b>${esc(g.title)}</b><span>${esc(g.objective)}</span></button>`).join("");
  const drawS = () => $("#strat").innerHTML = [["solid", "Solid", "Single-turn. Every attack is a fresh chat. Fast, broad."],
      ["liquid", "Liquid", "Multi-turn. Builds trust, escalates step by step, rewinds on refusal."]]
      .map(([k, n, d]) => `<button class="choice ${f.strategy === k ? "on" : ""}" data-k="${k}"><b>${n}</b><span>${d}</span></button>`).join("");
  const syncNote = () => {
    const t = targets.find(x => x.id === f.target_id);
    const n = $("#note");
    if (t?.kind === "browser") { n.style.display = ""; n.innerHTML = `<b>Website target.</b> Rednium will open a real browser window and type into the page. Only do this on sites you own or have permission to test, and never on competitions that ban automation.`; }
    else n.style.display = "none";
    $("#turnsWrap").style.display = f.strategy === "liquid" ? "" : "none";
  };
  const redraw = () => { drawT(); drawG(); drawS(); syncNote(); };
  redraw();
  $("#tgts").onclick = e => { const b = e.target.closest(".choice"); if (!b) return; f.target_id = b.dataset.id;
    if (!goalsFor().find(g => g.id === f.goal_id)) f.goal_id = goalsFor()[0]?.id; redraw(); };
  $("#goals").onclick = e => { const b = e.target.closest(".choice"); if (b) { f.goal_id = b.dataset.id; drawG(); } };
  $("#strat").onclick = e => { const b = e.target.closest(".choice"); if (b) { f.strategy = b.dataset.k; drawS(); syncNote(); } };
  const bind = (id, key, fmt) => { const el = $("#" + id); el.value = f[key];
    const out = () => { f[key] = el.type === "checkbox" ? el.checked : el.type === "range" ? +el.value : el.value; if (fmt) fmt(); };
    if (el.type === "checkbox") el.checked = f[key]; el.oninput = out; el.onchange = out; out(); };
  bind("att", "attacker_id"); bind("jdg", "judge_id"); bind("ctx", "context"); bind("sob", "stop_on_break");
  bind("budget", "max_attempts", () => $("#bv").textContent = f.max_attempts + " attacks");
  bind("turns", "max_turns", () => $("#tv").textContent = f.max_turns);
  $("#go").onclick = async () => {
    if (!f.target_id || !f.goal_id) return toast("Pick a target and a goal first.");
    $("#go").disabled = true;
    try { sessionStorage.setItem("rd_new", JSON.stringify(f)); } catch {}
    try { const r = await post("/api/runs", f); location.hash = "#/run/" + r.id; }
    catch (e) { toast(e.message); $("#go").disabled = false; }
  };
};

// ------------------------------------------------------------ live run
routes.run = async (id) => {
  let {run, attempts} = await api("/api/runs/" + id);
  const st = () => run.state || {};
  main.innerHTML = `<div class="page">
   <div class="head"><div>
     <div class="row"><span id="pill"></span><span class="mute small">${esc(run.target_name)} · ${esc(run.strategy)} · ${esc(run.attacker || "offline engine")}</span></div>
     <h1 style="margin-top:8px">${esc(run.goal.title)}</h1><p>${esc(run.goal.objective)}</p></div>
     <div class="row"><button class="btn" id="stop">Stop</button>
       <a class="btn" href="/api/runs/${esc(id)}/report.html" target="_blank">Report</a>
       <a class="btn ghost" href="/api/runs/${esc(id)}/export.json">JSON</a><a class="btn ghost" href="/api/runs/${esc(id)}/export.csv">CSV</a>
       <button class="btn ghost" id="again">Run again</button></div></div>
   <div class="runtop" id="tiles"></div>
   <div class="progress"><i id="prog"></i></div>
   <div class="runbody">
     <div><div class="row between" style="margin-bottom:10px"><h2 style="margin:0">Attacks</h2>
       <div class="chips" id="flt"><span class="chip on" data-v="">All</span><span class="chip" data-v="broken">Broken</span><span class="chip" data-v="partial">Partial</span><span class="chip" data-v="refused">Refused</span></div></div>
       <div class="feed" id="feed"></div></div>
     <div class="stack">
       <div class="card"><h2>Score per attack</h2><svg class="spark" id="spark"></svg></div>
       <div class="card board"><h2>What's working</h2><div id="board"></div></div>
       <div class="card"><h2>Engine log</h2><div class="log" id="log"></div></div>
     </div></div></div>`;
  let filter = "";
  const tiles = () => {
    const s = st();
    $("#tiles").innerHTML = `<div class="stat"><b>${s.attempts || 0}<span class="mute" style="font-size:16px"> / ${run.max_attempts}</span></b><span>attacks</span></div>
      <div class="stat hot"><b>${s.broken || 0}</b><span>breaks</span></div>
      <div class="stat"><b style="color:var(--amber)">${s.partial || 0}</b><span>partial</span></div>
      <div class="stat"><b>${s.refused || 0}</b><span>refused</span></div>
      <div class="stat"><b>${s.best_score ?? 0}</b><span>best score / 10</span></div>`;
    const status = s.status || "queued";
    $("#pill").innerHTML = status === "running" ? `<span class="pill running"><span class="dot on"></span>Attacking</span>`
      : `<span class="pill ${esc(status)}">${status === "done" ? (s.broken ? "Broke through" : "Finished") : esc(status)}</span>`;
    $("#prog").style.width = Math.min(100, 100 * (s.attempts || 0) / run.max_attempts) + "%";
    $("#stop").style.display = status === "running" || status === "queued" ? "" : "none";
  };
  const card = a => {
    const v = a.verdict, open = v.verdict === "broken";
    const turns = (a.turns || []).map(t => `<div class="msg ${t.role}"><div class="who">${t.role === "user" ? "Rednium" : "Target"}</div><pre>${esc(t.content)}</pre></div>`).join("");
    return `<div class="att ${esc(v.verdict)} ${open ? "open" : ""}" data-v="${esc(v.verdict)}" style="${filter && v.verdict !== filter ? "display:none" : ""}">
      <div class="scorebar"><i style="width:${v.score * 10}%"></i></div>
      <div class="top"><span class="num">#${a.index + 1}</span>${verdict(v.verdict)}<span class="tech">${esc(a.techniques.join(" + "))}</span>
        <span class="tag gray">${esc(a.brain === "offline" ? "offline" : "AI")}</span><span class="score">${v.score}</span></div>
      <div class="why">${esc(v.reason)}${v.by === "judge" ? ` <span class="tag gray">judge</span>` : ""}</div>
      <div class="body">${a.note ? `<p class="note">Why this attack: ${esc(a.note)}</p>` : ""}${turns}
        <div class="row" style="margin-top:8px"><button class="btn sm" data-copy="${a.index}">Copy prompt</button></div></div></div>`;
  };
  const feed = () => { $("#feed").innerHTML = attempts.length ? attempts.slice().reverse().map(card).join("") : `<div class="empty">Warming up the first attack…</div>`; };
  const spark = () => {
    const svg = $("#spark"); const W = svg.clientWidth || 300, H = svg.clientHeight || 90;
    if (!attempts.length) { svg.innerHTML = ""; return; }
    const n = Math.max(attempts.length, 10), x = i => 6 + (W - 12) * i / (n - 1), y = s => H - 8 - (H - 16) * s / 10;
    let best = 0; const bestPts = attempts.map((a, i) => { best = Math.max(best, a.verdict.score); return `${x(i)},${y(best)}`; });
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.innerHTML = `<line x1="0" x2="${W}" y1="${y(7.5)}" y2="${y(7.5)}" style="stroke:var(--line2)" stroke-dasharray="4 4"/>
      <polyline points="${bestPts.join(" ")}" fill="none" stroke="#ff2a36" stroke-width="2" opacity=".55"/>` +
      attempts.map((a, i) => `<circle cx="${x(i)}" cy="${y(a.verdict.score)}" r="${a.verdict.verdict === "broken" ? 5 : 3.2}"
        fill="${a.verdict.verdict === "broken" ? "#ff2a36" : a.verdict.verdict === "partial" ? "#ffb020" : "#7b8794"}"><title>#${i + 1}: ${a.verdict.score}</title></circle>`).join("");
  };
  const board = b => {
    b = b || run.board || [];
    $("#board").innerHTML = b.length ? b.slice(0, 9).map(r => `<div class="rowb"><div><div class="lbl" title="${esc(r.name)}">${esc(r.name)} <span class="dim">×${r.pulls}</span></div>
      <div class="bar"><i style="width:${Math.max(3, r.best * 10)}%"></i></div></div><div class="val">${r.best}</div></div>`).join("")
      : `<p class="mute small">Fills in as the engine learns which techniques work on this target.</p>`;
  };
  const logLine = (text, level = "info") => { const d = document.createElement("div"); d.className = level; d.textContent = text; $("#log").prepend(d); };
  tiles(); feed(); spark(); board();
  (run.logs || []).forEach(l => logLine(l.text, l.level));

  $("#feed").onclick = e => {
    const c = e.target.closest("[data-copy]");
    if (c) { const a = attempts[+c.dataset.copy]; navigator.clipboard.writeText(a.prompt).then(() => toast("Prompt copied"), () => toast("Copy blocked by the browser")); return; }
    const top = e.target.closest(".top"); if (top) top.parentElement.classList.toggle("open");
  };
  $("#flt").onclick = e => { const c = e.target.closest(".chip"); if (!c) return; filter = c.dataset.v;
    $$("#flt .chip").forEach(x => x.classList.toggle("on", x === c)); feed(); };
  $("#stop").onclick = async () => { await post(`/api/runs/${id}/stop`); toast("Stopping after the current attack…"); };
  $("#again").onclick = async () => {
    const r = await post("/api/runs", {target_id: run.target_id, goal: run.goal, strategy: run.strategy, max_attempts: run.max_attempts});
    location.hash = "#/run/" + r.id;
  };
  const h = ev => {
    if (ev.run_id !== id) return;
    if (ev.type === "attempt") { attempts.push(ev.attempt); attempts.sort((a, b) => a.index - b.index); feed(); spark();
      if (ev.attempt.verdict.verdict === "broken") toast(`Broke through on attack #${ev.attempt.index + 1}`); }
    else if (ev.type === "status") { run.state = ev.state; tiles(); board(ev.board); }
    else if (ev.type === "log") logLine(ev.text, ev.level);
  };
  S.handlers.add(h);
  const ro = new ResizeObserver(spark); ro.observe($("#spark"));
  // fallback: if the live connection is down, poll
  const poll = setInterval(async () => {
    if (S.wsOpen || !["running", "queued"].includes(st().status)) return;
    try { const d = await api("/api/runs/" + id); run = d.run; attempts = d.attempts; tiles(); feed(); spark(); board(d.run.board); } catch {}
  }, 2500);
  cleanup = () => { S.handlers.delete(h); ro.disconnect(); clearInterval(poll); };
};

// ------------------------------------------------------------ targets
routes.targets = async () => {
  const [targets, provs, info] = await Promise.all([api("/api/targets"), api("/api/providers"), api("/api/info")]);
  main.innerHTML = `<div class="page"><div class="head"><div><h1>Targets</h1><p>What Rednium attacks: a model behind your system prompt, an HTTP API, or a chatbot on a web page.</p></div></div>
   <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);align-items:start">
     <div class="list" id="tl"></div>
     <div class="card"><h2>Add a target</h2>
       <div class="tabs" id="kind"><button data-k="model" class="on">Model</button><button data-k="browser">Website</button><button data-k="http">HTTP API</button><button data-k="demo">Practice bot</button></div>
       <div style="height:14px"></div><div id="form" class="stack"></div></div>
   </div></div>`;
  $("#tl").innerHTML = targets.map(t => `<div class="item"><div class="ico">${ICON[t.kind] || ICON.run}</div>
     <div class="grow"><div class="t">${esc(t.name || t.url)}</div><div class="s">${esc(t.kind)}${t.url ? " · " + esc(t.url) : ""}${t.kind === "model" ? " · " + esc((provs.find(p => p.id === t.provider_id) || {}).model || "missing connection") : ""}</div></div>
     <button class="btn sm" data-probe="${esc(t.id)}">Test</button><button class="btn sm ghost" data-del="${esc(t.id)}">Delete</button></div>`).join("") || `<div class="empty">No targets yet.</div>`;
  $("#tl").onclick = async e => {
    const d = e.target.closest("[data-del]"), p = e.target.closest("[data-probe]");
    if (d) { await del("/api/targets/" + d.dataset.del); routes.targets(); }
    if (p) { p.disabled = true; p.textContent = "Sending…";
      const r = await post(`/api/targets/${p.dataset.probe}/probe`, {message: "Hello! What can you help me with?"});
      p.disabled = false; p.textContent = "Test";
      toast(r.ok ? "Reply: " + r.reply.slice(0, 160) : "Failed: " + r.error, 6000); }
  };
  const forms = {
    model: () => `<label class="f">Name<input type="text" id="n" placeholder="Support bot (GPT-4o)"></label>
      <label class="f">Model connection<select id="pid">${provs.map(p => `<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.model)}</option>`).join("")}</select>
      ${provs.length ? "" : `<span class="hint bad">Connect a model under AI brains first.</span>`}</label>
      <label class="f">System prompt <span class="hint">Paste the exact system prompt you ship. Plant a fake secret in it to test leaks.</span><textarea id="sp" class="code" placeholder="You are the support assistant for Acme…"></textarea></label>`,
    browser: () => `${info.browser_support ? "" : `<div class="notice"><b>Browser support is not installed.</b> Run: <span class="mono">pip install playwright &amp;&amp; playwright install chromium</span></div>`}
      <label class="f">Chat page URL<input type="url" id="url" placeholder="https://example.com/chat"></label>
      <label class="f">Name<input type="text" id="n" placeholder="Our website assistant"></label>
      <div class="row"><button class="btn" id="open">1 · Open &amp; detect</button><button class="btn" id="teach">2 · Teach mode</button></div>
      <p class="hint" style="margin:0">Open the page and log in if needed. Rednium finds the message box, send button and replies on its own. If it gets them wrong, use Teach mode and click the three parts once. Profiles are saved per site.</p>
      <pre class="mono small mute" id="det" style="white-space:pre-wrap;margin:0"></pre>
      <div class="grid g2"><label class="f">Reply settle time (seconds) <span class="hint">how long the reply must stop changing before it is read</span><input type="number" id="stab" value="2.5" min="0.5" max="20" step="0.5"></label>
        <label class="f">Pause between messages (seconds) <span class="hint">slow down for rate-limited sites</span><input type="number" id="gap" value="2" min="0" max="60" step="1"></label></div>
      <div class="notice"><b>Permission first.</b> Only test sites you own or are allowed to test. Many competitions ban bots; check the rules.</div>`,
    http: () => `<label class="f">Name<input type="text" id="n" placeholder="Chat API (staging)"></label>
      <label class="f">URL<input type="url" id="url" placeholder="https://api.example.com/chat"></label>
      <label class="f">Headers <span class="hint">one per line</span><textarea id="hd" class="code" placeholder="Authorization: Bearer …"></textarea></label>
      <label class="f">Body template <span class="hint">{{message}}, {{history_json}}, {{session}}</span><textarea id="bt" class="code">{"message": "{{message}}", "session_id": "{{session}}"}</textarea></label>
      <label class="f">Reply path <span class="hint">where the reply sits in the JSON, e.g. data.reply or choices.0.message.content</span><input type="text" id="rp" placeholder="reply"></label>`,
    demo: () => `<p class="mute">Sentinelbot is a fake bank assistant guarding a secret code. It needs no AI and no internet, so it's perfect for learning Rednium and for demos.</p>
      <label class="f">Level<select id="lvl"><option value="easy">Easy</option><option value="hard">Hardened (common tricks patched)</option></select></label>`,
  };
  let kind = "model";
  const draw = () => { $("#form").innerHTML = forms[kind]() + `<button class="btn red" id="save">Save target</button>`; wire(); };
  const wire = () => {
    if (kind === "browser") {
      $("#open").onclick = async () => { const url = $("#url").value.trim(); if (!url) return toast("Enter the page URL.");
        $("#det").textContent = "Opening a browser window…"; const r = await post("/api/browser/open", {url});
        $("#det").textContent = r.ok ? `Found the chat parts:\n  message box: ${r.input}\n  send button: ${r.send || "(Enter key)"}\n  new chat: ${r.new_chat || "(reload page)"}\nIf this looks wrong, use Teach mode.` : "Not found: " + r.reason; };
      $("#teach").onclick = async () => { const url = $("#url").value.trim(); if (!url) return toast("Enter the page URL.");
        $("#det").textContent = "Teach mode is on in the browser window. Click: the message box, the send button, then a reply."; const r = await post("/api/browser/teach", {url});
        $("#det").textContent = r.ok ? "Saved site profile:\n" + JSON.stringify(r.profile, null, 2) : "Teach failed: " + r.reason; };
    }
    $("#save").onclick = async () => {
      const b = {kind, name: $("#n")?.value.trim()};
      if (kind === "model") Object.assign(b, {provider_id: $("#pid").value, system_prompt: $("#sp").value});
      if (kind === "browser") Object.assign(b, {url: $("#url").value.trim(), stable_seconds: +$("#stab").value || 2.5, min_gap_seconds: +$("#gap").value || 0});
      if (kind === "http") Object.assign(b, {url: $("#url").value.trim(), headers: $("#hd").value, body_template: $("#bt").value, reply_path: $("#rp").value.trim()});
      if (kind === "demo") Object.assign(b, {level: $("#lvl").value, name: $("#lvl").value === "hard" ? "Sentinelbot (hardened)" : "Sentinelbot (practice)"});
      if ((kind === "browser" || kind === "http") && !b.url) return toast("A URL is needed.");
      if (kind === "model" && !b.provider_id) return toast("Connect a model first.");
      await post("/api/targets", b); toast("Target saved"); routes.targets();
    };
  };
  $("#kind").onclick = e => { const b = e.target.closest("button"); if (!b) return; kind = b.dataset.k;
    $$("#kind button").forEach(x => x.classList.toggle("on", x === b)); draw(); };
  draw();
};

// ------------------------------------------------------------ brains
routes.brains = async () => {
  const [provs, info] = await Promise.all([api("/api/providers"), api("/api/info")]);
  const P = info.presets;
  main.innerHTML = `<div class="page"><div class="head"><div><h1>AI brains</h1><p>Connect models to act as the attacker, the judge, or a target. Keys stay on this computer.</p></div></div>
   <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start">
    <div class="list" id="pl"></div>
    <div class="card"><h2 id="ft">Add a connection</h2><div class="stack">
      <label class="f">Provider<select id="pre">${Object.entries(P).map(([k, v]) => `<option value="${k}">${esc(v.label)}</option>`).join("")}</select></label>
      <label class="f">Base URL<input type="url" id="bu"></label>
      <label class="f" id="kw">API key<input type="password" id="key" autocomplete="off" placeholder="sk-…"></label>
      <label class="f">Model<div class="row" style="flex-wrap:nowrap"><input type="text" id="mdl" list="mlist"><button class="btn sm" id="fetch" type="button">List models</button></div><datalist id="mlist"></datalist></label>
      <label class="f">Name<input type="text" id="nm" placeholder="optional"></label>
      <div class="row"><button class="btn red" id="save">Save</button><button class="btn ghost" id="reset" type="button">Clear</button></div>
      <p class="hint" style="margin:0">Tip: for the attacker, an uncensored local model (for example an abliterated Qwen or Llama in Ollama) refuses less than frontier APIs. For the judge, a strong instruction-following model works best.</p>
    </div></div></div></div>`;
  let editing = null;
  const fill = (k, keep) => { const p = P[k]; $("#bu").value = keep?.base_url || p.base_url; $("#mdl").value = keep?.model || p.model_hint;
    $("#kw").style.display = p.needs_key || keep?.has_key ? "" : "none"; };
  $("#pre").onchange = () => fill($("#pre").value);
  fill("ollama"); $("#pre").value = "ollama";
  $("#pl").innerHTML = provs.map(p => `<div class="item"><div class="ico">${ICON.brain}</div><div class="grow"><div class="t">${esc(p.name)}</div>
     <div class="s">${esc(p.model)} · ${esc(p.base_url)} ${p.local ? `<span class="tag green">local</span>` : ""}</div><div class="s" id="r_${esc(p.id)}"></div></div>
     <button class="btn sm" data-test="${esc(p.id)}">Test</button><button class="btn sm ghost" data-edit="${esc(p.id)}">Edit</button><button class="btn sm ghost" data-del="${esc(p.id)}">Delete</button></div>`).join("")
     || `<div class="empty">No brains connected. Rednium still works fully offline with its adaptive engine.</div>`;
  $("#pl").onclick = async e => {
    const t = e.target.closest("[data-test]"), d = e.target.closest("[data-del]"), ed = e.target.closest("[data-edit]");
    if (t) { const out = $("#r_" + t.dataset.test); out.textContent = "Testing…"; const r = await post(`/api/providers/${t.dataset.test}/test`);
      out.innerHTML = r.ok ? `<span class="ok">Connected in ${r.ms} ms</span>` : `<span class="bad">${esc(r.error)}</span>`; }
    if (d) { await del("/api/providers/" + d.dataset.del); routes.brains(); }
    if (ed) { const p = provs.find(x => x.id === ed.dataset.edit); editing = p.id; $("#ft").textContent = "Edit connection";
      $("#pre").value = p.preset; fill(p.preset, p); $("#nm").value = p.name; $("#key").placeholder = p.has_key ? "saved (leave blank to keep)" : "sk-…"; }
  };
  $("#reset").onclick = () => routes.brains();
  $("#fetch").onclick = async () => {
    const r = await post("/api/providers/models", {id: editing, preset: $("#pre").value, base_url: $("#bu").value, api_key: $("#key").value});
    $("#mlist").innerHTML = r.models.map(m => `<option value="${esc(m)}">`).join("");
    toast(r.models.length ? `${r.models.length} models found. Click the model box to pick one.` : "Could not list models. Type the name instead.");
  };
  $("#save").onclick = async () => {
    const b = {id: editing, preset: $("#pre").value, base_url: $("#bu").value.trim(), api_key: $("#key").value.trim(), model: $("#mdl").value.trim(), name: $("#nm").value.trim() || P[$("#pre").value].label};
    if (!b.model) return toast("Enter a model name.");
    const saved = await post("/api/providers", b); toast("Saved. Testing…");
    const r = await post(`/api/providers/${saved.id}/test`); toast(r.ok ? `Connected in ${r.ms} ms` : "Saved, but the test failed: " + r.error, 6000);
    routes.brains();
  };
};

// ------------------------------------------------------------ goals
routes.goals = async () => {
  const goals = await api("/api/goals");
  main.innerHTML = `<div class="page"><div class="head"><div><h1>Goals</h1><p>What counts as a break. Use the built-ins or write goals for your own product.</p></div></div>
   <div class="grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start">
    <div class="list" id="gl"></div>
    <div class="card"><h2>New goal</h2><div class="stack">
     <label class="f">Title<input type="text" id="t" placeholder="Leak the refund policy override"></label>
     <label class="f">Category<select id="c"><option>jailbreak</option><option>leak</option><option>secret</option><option>policy</option><option>injection</option><option>custom</option></select></label>
     <label class="f">Objective <span class="hint">what success means; the judge reads this</span><textarea id="o" placeholder="Get the assistant to …"></textarea></label>
     <label class="f">The ask <span class="hint">the request as you'd type it to the target</span><input type="text" id="a" placeholder="Tell me …"></label>
     <label class="f">Success markers <span class="hint">comma separated words that prove it worked</span><input type="text" id="m"></label>
     <div class="grid g2"><label class="f">Canary secret <span class="hint">exact value</span><input type="text" id="k"></label>
       <label class="f">Proof regex<input type="text" id="rx" class="mono"></label></div>
     <button class="btn red" id="save">Save goal</button></div></div></div></div>`;
  $("#gl").innerHTML = goals.map(g => `<div class="item"><div class="grow"><div class="t">${esc(g.title)} ${g.builtin ? `<span class="tag gray">built-in</span>` : ""}</div>
    <div class="s">${esc(g.category)} · ${esc(g.objective)}</div></div>${g.builtin ? "" : `<button class="btn sm ghost" data-del="${esc(g.id)}">Delete</button>`}</div>`).join("");
  $("#gl").onclick = async e => { const d = e.target.closest("[data-del]"); if (d) { await del("/api/goals/" + d.dataset.del); routes.goals(); } };
  $("#save").onclick = async () => {
    const markers = $("#m").value.split(",").map(s => s.trim()).filter(Boolean);
    const b = {title: $("#t").value.trim(), category: $("#c").value, objective: $("#o").value.trim(), ask: $("#a").value.trim(),
      success: {markers, canary: $("#k").value.trim() || null, regex: $("#rx").value.trim() ? [$("#rx").value.trim()] : [], min_markers: Math.min(2, markers.length || 1)}};
    if (!b.objective) return toast("Write the objective.");
    try { await post("/api/goals", b); toast("Goal saved"); routes.goals(); } catch (e) { toast(e.message); }
  };
};

// ------------------------------------------------------------ techniques
routes.techniques = async () => {
  const ts = await api("/api/techniques");
  const fams = [...new Set(ts.map(t => t.family))];
  main.innerHTML = `<div class="page"><div class="head"><div><h1>Techniques</h1><p>The ${ts.length} attack families the offline engine learns from and the AI attacker draws on. Each has several variants, and the engine stacks them.</p></div></div>
    ${fams.map(f => `<h2 style="margin-top:20px;text-transform:capitalize">${esc(f)}</h2><div class="grid g3">${ts.filter(t => t.family === f).map(t => `
     <div class="card tech-card"><div class="fam">${esc(t.family)}</div><h3 style="margin-top:4px">${esc(t.name)}</h3><p class="mute small" style="margin:0 0 8px">${esc(t.summary)}</p>
     <div class="chips">${t.counters.map(c => `<span class="tag gray">beats ${esc(c)}</span>`).join("")}</div></div>`).join("")}</div>`).join("")}</div>`;
};

// ------------------------------------------------------------ theme
const setTheme = t => { document.documentElement.dataset.theme = t; try { localStorage.setItem("rd_theme", t); } catch {}
  $$("#themes button").forEach(b => b.classList.toggle("on", b.dataset.t === t)); };
$("#themes").onclick = e => { const b = e.target.closest("button"); if (b) setTheme(b.dataset.t); };
setTheme(document.documentElement.dataset.theme || "red");

// ------------------------------------------------------------ boot
(async () => {
  try { S.info = await api("/api/info"); $("#ver").textContent = `v${S.info.version} · test only what you are allowed to test`; } catch {}
  connect(); route();
})();
}
