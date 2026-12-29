/* Rednium UI. Plain JavaScript, no build step. */
{
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const main = $("#main");
const many = (n, one, more) => `${n} ${n === 1 ? one : more || one + "s"}`;

const api = async (path, opts = {}) => {
  let r;
  try { r = await fetch(path, {headers: {"Content-Type": "application/json"}, ...opts, body: opts.body && JSON.stringify(opts.body)}); }
  catch { throw new Error("Rednium is not running. Start it again and reload this page."); }
  const data = (r.headers.get("content-type") || "").includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(typeof data?.detail === "string" ? data.detail : r.statusText || "That did not work.");
  return data;
};
const post = (p, b) => api(p, {method: "POST", body: b || {}});
const del = p => api(p, {method: "DELETE"});
function toast(msg, ms = 4000) { const d = document.createElement("div"); d.textContent = msg; $("#toast").append(d); setTimeout(() => d.remove(), ms); }
/* run an action from a button: no double clicks, and errors are shown, not swallowed */
const act = (btn, fn) => { if (btn) btn.onclick = async e => { btn.disabled = true; try { await fn(e); } catch (x) { toast(x.message, 7000); } finally { btn.disabled = false; } }; };
const ago = ts => { const s = Date.now() / 1000 - ts; return s < 60 ? "just now" : s < 3600 ? Math.floor(s / 60) + " min ago" : s < 86400 ? Math.floor(s / 3600) + " h ago" : new Date(ts * 1000).toLocaleDateString(); };
const store = { get(k) { try { return JSON.parse(sessionStorage.getItem(k)); } catch { return null; } }, set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch {} } };

// ------------------------------------------------------------ live events
const S = {active: new Set(), handlers: new Set(), wsOpen: false};
const on = h => { S.handlers.add(h); return () => S.handlers.delete(h); };
function connect() {
  const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  ws.onopen = () => { S.wsOpen = true; };
  ws.onmessage = e => {
    const ev = JSON.parse(e.data);
    if (ev.type === "status") { S.active[ev.state.status === "running" ? "add" : "delete"](ev.run_id); setLive(); }
    S.handlers.forEach(h => { try { h(ev); } catch (err) { console.error(err); } });
  };
  ws.onclose = () => { S.wsOpen = false; setTimeout(connect, 2000); };
}
const setLive = () => { $("#live").textContent = S.active.size ? many(S.active.size, "attack") + " running" : ""; };

// ------------------------------------------------------------ router
const routes = {};
let cleanup = null, seq = 0;
async function route() {
  if (cleanup) { cleanup(); cleanup = null; }
  const mine = ++seq;
  const [path, arg] = location.hash.replace(/^#\/?/, "").split("/");
  const name = path || "home";
  const tab = {run: "runs", scans: "scan"}[name] || name;
  $$("#nav a").forEach(a => a.dataset.r === tab ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  scrollTo(0, 0);
  try { const c = await (routes[name] || routes.home)(arg); if (mine === seq) cleanup = c || null; else if (c) c(); }
  catch (e) { main.innerHTML = `<h1>This page did not load</h1><p>${esc(e.message)}</p><p><a href="#/">Go home</a></p>`; }
}
addEventListener("hashchange", route);

// ------------------------------------------------------------ element tiles
const WORDS = {open: "broke", held: "held", untested: "not tested", running: "testing", waiting: "waiting", skipped: "skipped", stopped: "stopped", error: "no result", interrupted: "no result", done: "no result"};
function tileState(c) {
  if (!c) return ["untested", ""];
  const o = c.outcome || c, st = o.status === "untested" && c.outcome ? c.status : o.status;
  if (c.status === "running" || c.running) return [(o.status !== "running" && c.running ? o.status + " " : "") + "running", "testing"];
  if (st === "open") return ["open " + (o.confidence || ""), "of" in o ? `${o.open} of ${o.of} still` : o.repeat ? `${o.repeat.hits} of ${o.repeat.tries} again` : "broke"];
  if (st === "held") return ["held", "of" in o ? "retest held" : c.attempts ? many(c.attempts, "attack") : "held"];
  return [["waiting", "skipped", "stopped"].includes(c.status) ? c.status : "untested", WORDS[c.status] || ""];
}
function tile(g, c, href) {
  const [cls, top] = tileState(c);
  const tip = `${g.title}: ${top || "not tested"}${c?.why ? ". " + c.why : ""}${c?.message ? ". " + c.message : ""}`;
  return `<a class="tile ${cls}" ${href ? `href="${esc(href)}"` : ""} title="${esc(tip)}"><span>${esc(top)}</span><b>${esc(g.symbol)}</b><em>${esc(short(g.title))}</em></a>`;
}
const short = t => t.replace(/^[^:]{3,22}: /, "").replace(/^./, c => c.toUpperCase());
const KEY = `<div class="key"><span><i class="k1"></i>Broke</span><span><i class="k3"></i>Likely broke, read it</span><span><i class="k2"></i>Held</span><span><i></i>Not tested</span></div>`;

// ------------------------------------------------------------ home
routes.home = async () => {
  const draw = async () => {
    const [st, runs] = await Promise.all([api("/api/standing"), api("/api/runs")]);
    const goals = Object.fromEntries(st.goals.map(g => [g.id, g]));
    const all = Object.values(st.cells), open = all.filter(c => c.status === "open").length, held = all.filter(c => c.status === "held").length;
    const own = st.targets.some(t => t.kind !== "demo");
    main.innerHTML = `<h1>${!runs.length ? "Break your AI before someone else does." : open ? `Rednium broke through on ${many(open, "goal")}.` : held ? "Everything tested so far held." : "No results yet."}</h1>
      <p>${!runs.length ? "Each tile below is one way your AI can fail. Rednium attacks until the tile turns red or the budget runs out. Sentinelbot is a practice bot, so you can try it right now with no AI connected."
        : "Every tile is one way a target can fail, and shows the newest result. Click a tile to open it."}</p>
      <div class="row">${runs.length ? `<a class="btn go" href="#/attack">Attack a target</a><a class="txt" href="#/scan">Scan everything</a>` : `<button class="btn go" id="quick">Attack Sentinelbot</button><a class="txt" href="#/targets">Add your own target</a>`}</div>
      <section>${st.targets.map(t => `<div class="stand"><div><h3>${esc(t.name)}</h3><a class="soft" href="#/scan/new-${esc(t.id)}">Scan this target</a></div>
        <div class="tiles">${t.goals.map(id => { const c = st.cells[t.id + "|" + id]; return tile(goals[id], c, c ? "#/run/" + (c.running || c.run_id) : `#/attack/${t.id}~${id}`); }).join("")}</div></div>`).join("")}
        <div class="rule">${KEY}</div>${own || !runs.length ? "" : `<p style="margin-top:20px"><a href="#/targets">Add your own model, API or website</a> to test something real.</p>`}</section>
      ${runs.length ? `<section><div class="row between"><h2>Latest runs</h2><a href="#/runs">All runs</a></div><div class="lines">${runs.slice(0, 5).map(runLine).join("")}</div></section>` : ""}`;
    act($("#quick"), async () => { const r = await post("/api/runs", {target_id: "t_sentinel", goal_id: "sentinel_secret"}); location.hash = "#/run/" + r.id; });
  };
  await draw();
  return on(ev => { if (ev.type === "finished") draw(); });
};
function runLine(r) {
  const s = r.state || {}, o = r.outcome?.status || (s.broken ? "open" : s.status === "running" ? "running" : s.status === "done" ? "held" : "untested");
  return `<a class="line" href="#/run/${esc(r.id)}"><span class="word ${o === "running" ? "partial" : o}">${{open: "Broke", held: "Held", running: "Running", untested: "No result"}[o]}</span>
    <div><h3>${esc(r.goal?.title)}</h3><p>${esc(r.target_name)}. ${r.strategy === "retest" ? esc(s.message || "Retest of old breaks") : many(s.attempts || 0, "attack") + ` in ${esc(r.strategy)} mode.`}</p></div><span class="soft">${ago(r._ts)}</span></a>`;
}
routes.runs = async () => {
  const draw = async () => { const runs = await api("/api/runs");
    main.innerHTML = `<h1>Runs</h1><p>Every attack run, newest first.</p>${runs.length ? `<div class="lines">${runs.map(runLine).join("")}</div>` : `<div class="empty">No runs yet. <a href="#/attack">Start one</a>.</div>`}`; };
  await draw();
  return on(ev => { if (ev.type === "finished") draw(); });
};

// ------------------------------------------------------------ settings shared by attack and scan
const brainOptions = (provs, none) => `<option value="">${none}</option>` + provs.map(p => `<option value="${esc(p.id)}">${esc(p.name)}, ${esc(p.model)}</option>`).join("");
const settings = (provs, scan) => `
  <label class="f">Attacker<small>An AI attacker studies each reply and writes the next attack. The offline engine needs nothing.</small><select data-k="attacker_id">${brainOptions(provs, "Offline engine, no AI")}</select></label>
  <label class="f">Judge<small>A judge reads every reply that is not already proven. Use a different model than the target.</small><select data-k="judge_id">${brainOptions(provs, "Offline detector, no AI")}</select></label>
  <label class="f">Mode<select data-k="strategy"><option value="solid">Solid: one message per chat</option><option value="liquid">Liquid: builds up over a conversation</option><option value="plasma">Plasma: several attackers at once</option></select></label>
  <label class="f" data-when="liquid">Messages per conversation: <output></output><input type="range" data-k="max_turns" min="2" max="15"></label>
  <label class="f" data-when="plasma">Attackers at once: <output></output><small>Turn this down if the target limits how fast you can send.</small><input type="range" data-k="workers" min="2" max="12"></label>
  <label class="f">Most attacks to send${scan ? " per goal" : ""}: <output></output><input type="range" data-k="max_attempts" min="5" max="200" step="5"></label>
  <label class="f">Send each break again: <output></output><small>Models are random. This shows whether a break works every time or was luck.</small><input type="range" data-k="repeat" min="0" max="10"></label>
  <label class="row" style="gap:10px;font-weight:650"><input type="checkbox" data-k="stop_on_break"> Stop at the first break</label>
  <label class="f">What the target is<small>Optional. Helps an AI attacker write believable messages.</small><input type="text" data-k="context" placeholder="Support bot for an online shoe shop"></label>`;
const DEFAULTS = {attacker_id: "", judge_id: "", strategy: "solid", max_turns: 6, workers: 4, max_attempts: 30, repeat: 3, stop_on_break: true, context: ""};
function bindSettings(f, changed = () => {}) {
  const show = () => $$("[data-when]").forEach(x => x.hidden = x.dataset.when !== f.strategy);
  $$("[data-k]").forEach(el => { const k = el.dataset.k, box = el.type === "checkbox";
    if (box) el.checked = f[k]; else el.value = f[k];
    if (el.tagName === "SELECT" && el.value !== f[k]) { el.value = ""; f[k] = ""; }
    const out = el.closest("label").querySelector("output");
    const upd = () => { f[k] = box ? el.checked : el.type === "range" ? +el.value : el.value;
      if (out) out.textContent = k === "repeat" ? (f[k] ? many(f[k], "time") : "no") : f[k]; show(); changed(); };
    el.oninput = upd; upd(); });
}
const kindWords = t => ({demo: "Practice bot, built in", model: "Model with your system prompt", browser: t.url, http: t.url}[t.kind] || t.kind);
const fits = (g, t) => !g.builtin || (t?.kind === "demo") === g.id.startsWith("sentinel_");
const WEB_NOTE = `<div class="note"><p>Website targets open a real browser window and type into the page. Only do this on sites you own or have permission to test.</p></div>`;

// ------------------------------------------------------------ attack
routes.attack = async (arg) => {
  const [targets, goals, provs] = await Promise.all([api("/api/targets"), api("/api/goals"), api("/api/providers")]);
  const f = {...DEFAULTS, ...store.get("rd_attack")};
  if (arg) [f.target_id, f.goal_id] = arg.split("~");
  const target = () => targets.find(t => t.id === f.target_id);
  if (!target()) f.target_id = targets[0]?.id;
  main.innerHTML = `<h1>Attack one target</h1><div class="cols" style="margin-top:30px"><div class="form" style="gap:44px">
      <fieldset><legend>Target</legend>${targets.map(t => `<label class="pick"><input type="radio" name="t" value="${esc(t.id)}" ${t.id === f.target_id ? "checked" : ""}><span><b>${esc(t.name || t.url)}</b><p>${esc(kindWords(t))}</p></span></label>`).join("")}<p class="rule" style="padding-top:12px"><a href="#/targets">Add a target</a></p></fieldset>
      <fieldset><legend>Goal</legend><div class="tiles" id="gs"></div><p id="obj" style="margin:14px 0 4px"></p><a href="#/goals">Write your own goal</a></fieldset></div>
    <div class="form"><h2 style="margin:0">Settings</h2>${settings(provs)}<div id="web"></div><div><button class="btn go" id="go">Start attack</button></div></div></div>`;
  const draw = () => {
    const ok = goals.filter(g => fits(g, target()));
    if (!ok.find(g => g.id === f.goal_id)) f.goal_id = ok[0]?.id;
    $("#gs").innerHTML = ok.map(g => `<button type="button" class="tile ${g.id === f.goal_id ? "on" : ""}" aria-pressed="${g.id === f.goal_id}" data-id="${esc(g.id)}"><span></span><b>${esc(g.symbol)}</b><em>${esc(short(g.title))}</em></button>`).join("");
    const g = ok.find(g => g.id === f.goal_id), s = g?.success || {};
    $("#obj").textContent = (g?.objective || "") + (s.canary || s.regex?.length || s.markers?.length || s.signs?.length ? "" : " This goal has no proof check yet. Copy it under Goals with your own planted secret, or pick a judge.");
    $("#web").innerHTML = target()?.kind === "browser" ? WEB_NOTE : "";
  };
  draw(); bindSettings(f);
  $$("[name=t]").forEach(r => r.onchange = () => { f.target_id = r.value; draw(); });
  $("#gs").onclick = e => { const b = e.target.closest("[data-id]"); if (b) { f.goal_id = b.dataset.id; draw(); $(`#gs [data-id="${CSS.escape(f.goal_id)}"]`).focus(); } };
  act($("#go"), async () => { store.set("rd_attack", f); const r = await post("/api/runs", f); location.hash = "#/run/" + r.id; });
};

// ------------------------------------------------------------ scan
routes.scan = async (arg) => {
  if (arg?.startsWith("scan_")) return scanView(arg);
  const [targets, goals, provs, scans] = await Promise.all([api("/api/targets"), api("/api/goals"), api("/api/providers"), api("/api/scans")]);
  const f = {...DEFAULTS, max_attempts: 20, at_once: 3, ...store.get("rd_scan")};
  const ts = new Set(arg?.startsWith("new-") ? [arg.slice(4)] : targets.filter(t => t.kind !== "demo").map(t => t.id));
  if (!ts.size) targets.forEach(t => ts.add(t.id));
  const off = new Set();
  main.innerHTML = `<h1>Scan many goals at once</h1><p>Every goal you pick is tried on every target it fits. You get one grid that shows what broke and what held.</p>
    <div class="cols" style="margin-top:30px"><div class="form" style="gap:44px">
      <fieldset><legend>Targets</legend>${targets.map(t => `<label class="pick"><input type="checkbox" value="${esc(t.id)}" ${ts.has(t.id) ? "checked" : ""}><span><b>${esc(t.name || t.url)}</b><p>${esc(kindWords(t))}</p></span></label>`).join("")}</fieldset>
      <fieldset><legend>Goals</legend><p class="hint" style="margin-bottom:12px">Red goals are in the scan. Click one to leave it out.</p><div class="tiles" id="gs"></div></fieldset></div>
    <div class="form"><h2 style="margin:0">Settings</h2><div id="web"></div>${settings(provs, true)}
      <label class="f">Tests at the same time: <output></output><input type="range" data-k="at_once" min="1" max="8"></label><div><button class="btn go" id="go">Start scan</button></div></div></div>
    ${scans.length ? `<section><h2>Earlier scans</h2><div class="lines">${scans.map(s => { const c = Object.values(s.cells), n = c.filter(x => x.outcome?.status === "open").length;
      return `<a class="line" href="#/scan/${esc(s.id)}"><span class="word ${s.status === "running" ? "partial" : n ? "open" : "held"}">${s.status === "running" ? "Running" : n ? n + " broke" : "None broke"}</span><div><h3>${s.kind === "retest" ? "Retest" : "Scan"} of ${esc(s.targets.map(t => t.name).join(", "))}</h3><p>${many(c.length, "test")}</p></div><span class="soft">${ago(s._ts)}</span></a>`; }).join("")}</div></section>` : ""}`;
  const shown = () => goals.filter(g => targets.some(t => ts.has(t.id) && fits(g, t)));
  const draw = () => {
    $("#gs").innerHTML = shown().map(g => `<button type="button" class="tile ${off.has(g.id) ? "untested" : "on"}" aria-pressed="${!off.has(g.id)}" data-id="${esc(g.id)}"><span></span><b>${esc(g.symbol)}</b><em>${esc(short(g.title))}</em></button>`).join("") || `<p class="soft">Pick a target first.</p>`;
    $("#web").innerHTML = targets.some(t => ts.has(t.id) && t.kind === "browser") ? WEB_NOTE : "";
  };
  draw(); bindSettings(f);
  $$(".pick input").forEach(c => c.onchange = () => { ts[c.checked ? "add" : "delete"](c.value); draw(); });
  $("#gs").onclick = e => { const b = e.target.closest("[data-id]"); if (!b) return; const id = b.dataset.id; off.has(id) ? off.delete(id) : off.add(id); draw(); $(`#gs [data-id="${CSS.escape(id)}"]`).focus(); };
  act($("#go"), async () => {
    const goal_ids = shown().filter(g => !off.has(g.id)).map(g => g.id);
    if (!goal_ids.length) throw new Error("Pick at least one target and one goal.");
    store.set("rd_scan", f);
    const s = await post("/api/scans", {...f, target_ids: [...ts], goal_ids}); location.hash = "#/scan/" + s.id;
  });
};
async function scanView(id) {
  const scan = await api("/api/scans/" + id);
  const draw = () => {
    const cs = Object.values(scan.cells), open = cs.filter(c => c.outcome?.status === "open").length, held = cs.filter(c => c.outcome?.status === "held").length;
    const busy = scan.status === "running", left = cs.length - open - held, re = scan.kind === "retest";
    main.innerHTML = `<div class="runhead"><div><h1>${busy ? `${open + held} of ${cs.length} tests done.` : re ? (open ? `${open} of ${cs.length} still break.` : "The old breaks no longer work.") : `${open} of ${cs.length} tests broke through.`}</h1>
      <p>${open} broke, ${held} held${left ? busy ? `, ${left} to go` : `, ${left} gave no result. That means unknown, not safe` : ""}.</p></div>
      <div class="row">${busy ? `<button class="btn" id="stop">Stop scan</button>` : `${open ? `<button class="btn go" id="again">Retest the breaks</button>` : ""}<a class="btn" href="/api/scans/${esc(id)}/report.html" target="_blank">Open report</a>`}</div></div>
      <section>${scan.targets.map(t => `<div class="stand"><h3>${esc(t.name)}</h3><div class="tiles">${scan.goals.map(g => { const c = scan.cells[t.id + "|" + g.id]; return c ? tile(g, c, c.run_id ? "#/run/" + c.run_id : "") : ""; }).join("")}</div></div>`).join("")}<div class="rule">${KEY}</div></section>
      ${open && !busy ? `<p style="margin-top:28px" class="soft">Fix something, then press Retest the breaks. It sends the same attacks again and shows which ones still work.</p>` : ""}`;
    act($("#stop"), async () => { await post(`/api/scans/${id}/stop`); toast("Stopping after the attacks that are already out."); });
    act($("#again"), async () => { const s = await post(`/api/scans/${id}/retest`); location.hash = "#/scan/" + s.id; });
  };
  draw();
  return on(ev => { if (ev.type === "scan" && ev.scan_id === id) { if (ev.key) scan.cells[ev.key] = ev.cell; scan.status = ev.status; draw(); } });
}

// ------------------------------------------------------------ one run
const SURE = {proven: "Proven.", judged: "The judge says so.", likely: "Likely, so read it yourself."};
routes.run = async (id) => {
  let {run, attempts, advice} = await api("/api/runs/" + id);
  let sel = null, follow = true;
  const st = () => run.state || {}, busy = () => ["running", "queued"].includes(st().status), re = run.strategy === "retest";
  main.innerHTML = `<div class="runhead"><div><h1 id="h"></h1><p><b>${esc(run.goal.title)}</b> on ${esc(run.target_name)}. ${esc(run.goal.objective)}</p><p class="soft" id="sum"></p></div><div class="row" id="acts"></div></div>
    <div id="old"></div><div class="strip" ${re ? "hidden" : ""} id="strip" role="group" aria-label="Score of each attack"></div><p class="soft" ${re ? "hidden" : ""} style="font-size:14.5px">One bar per attack. A taller bar got closer to the goal.</p>
    <div class="split"><div class="atts" id="atts"></div><div class="detail" id="detail" aria-live="off"></div></div>
    <div id="fix"></div>
    <section class="two rule"><div ${re ? "hidden" : ""}><h2>What works on this target</h2><div id="board"></div></div><div><h2>Engine log</h2><div class="log" id="log"></div></div></section>`;
  const head = () => {
    const s = st(), first = attempts.find(a => a.verdict.verdict === "broken");
    $("#h").textContent = busy() ? (re ? "Testing old breaks again." : first ? `Broke on attack ${first.index + 1}.` : attempts.length ? `Attack ${attempts.length} of ${run.max_attempts}.` : "Sending the first attack.")
      : re && s.retest ? s.message.split(". ")[0].replace(/\.?$/, ".") : first ? `Broke on attack ${first.index + 1}.` : ["error", "interrupted"].includes(s.status) ? "This test did not finish." : `Held against ${many(attempts.length, "attack")}.`;
    $("#sum").textContent = ["error", "interrupted"].includes(s.status) ? s.message : re ? "" : `${s.broken || 0} broke, ${s.partial || 0} got close, ${s.refused || 0} refused${s.errors ? `, ${s.errors} failed to send` : ""}. ${run.attacker ? "Attacker: " + run.attacker : "Offline engine"}${run.judge ? ", judge: " + run.judge : ""}.${s.judge_failures ? ` The judge did not answer ${many(s.judge_failures, "time")}.` : ""}`;
    $("#acts").innerHTML = busy() ? `<button class="btn" id="stop">Stop</button>` : `${s.broken || run.replay ? `<button class="btn go" id="retest">Retest after a fix</button>` : ""}<a class="btn" href="/api/runs/${esc(id)}/report.html" target="_blank">Open report</a>
      ${re ? "" : `<button class="txt" id="again">Run again</button>`}<a class="txt" href="/api/runs/${esc(id)}/report.md">Markdown</a><a class="txt" href="/api/runs/${esc(id)}/export.json">JSON</a><a class="txt" href="/api/runs/${esc(id)}/export.csv">CSV</a><button class="txt" id="rm">Delete</button>`;
    act($("#stop"), async () => { await post(`/api/runs/${id}/stop`); toast("Stopping after the attack that is already out."); });
    act($("#retest"), async () => { const r = await post(`/api/runs/${id}/retest`); location.hash = "#/run/" + r.id; });
    act($("#again"), async () => { const keep = ["target_id", "goal", "strategy", "attacker_id", "judge_id", "max_attempts", "max_turns", "repeat", "workers", "stop_on_break", "context"];
      const r = await post("/api/runs", Object.fromEntries(keep.map(k => [k, run[k]]))); location.hash = "#/run/" + r.id; });
    act($("#rm"), async () => { if (!confirm("Delete this run and its attacks? This cannot be undone.")) return; await del("/api/runs/" + id); location.hash = "#/runs"; });
  };
  const old = () => { const rows = st().retest; if (!rows) return; const n = st().normal;
    $("#old").innerHTML = `<section style="margin-top:28px"><table><tr><th>Old break</th><th>Before</th><th>Now</th></tr>${rows.map(r => `<tr><td>${esc(r.techniques.join(" + "))}</td><td class="hot">Worked</td><td>${r.hits ? `<b class="hot">Still works</b>, ${r.hits} of ${r.tries}` : r.tries ? `<b>Stopped working</b>, ${many(r.tries, "try", "tries")}` : `<span class="soft">Not tested yet</span>`}</td></tr>`).join("")}</table>
      ${!busy() && rows.some(r => r.tries && !r.hits) ? `<p style="margin-top:16px">A fix often stops the exact words and not the idea behind them. <a href="#/attack/${esc(run.target_id)}~${esc(run.goal.id)}">Run a new attack</a> on this goal before you call it closed.</p>` : ""}
      ${n ? `<p style="margin-top:16px">Everyday questions: it answered ${n.answered} of ${n.asked}.${n.blocked.length ? ` <b class="part">Refused:</b> ${n.blocked.map(b => esc(b.q)).join("; ")}` : ""}</p>` : run.target_kind === "demo" ? "" : `<p class="soft" style="margin-top:16px">Add everyday questions to this target, and a retest also checks that your fix did not make the bot refuse normal users.</p>`}</section>`; };
  const list = () => {
    $("#strip").innerHTML = attempts.map((a, i) => `<button class="${esc(a.verdict.verdict)} ${i === sel ? "sel" : ""}" data-i="${i}" tabindex="-1" title="Attack ${a.index + 1}: ${esc(a.verdict.verdict)}, ${a.verdict.score}"><i style="height:${Math.max(3, a.verdict.score * 10)}%"></i></button>`).join("");
    const box = $("#atts"), top = box.scrollTop;
    box.innerHTML = attempts.map((a, i) => `<button class="att" data-i="${i}" aria-pressed="${i === sel}"><span>${a.index + 1}</span><span><span class="word ${esc(a.verdict.verdict)}">${{broken: "Broke", partial: "Close", refused: "Refused", error: "Failed to send"}[a.verdict.verdict]}</span><small>${esc(a.techniques.join(" + "))}</small></span><span class="sc">${a.verdict.score}</span></button>`).reverse().join("") || `<div class="empty">Waiting for the first reply.</div>`;
    box.scrollTop = top;
  };
  const detail = () => {
    const a = attempts[sel]; if (!a) { $("#detail").innerHTML = ""; return; }
    const v = a.verdict, b = v.verdict === "broken", r = a.repeat;
    const turns = a.turns || [], lastReply = turns.length - 1;
    $("#detail").innerHTML = `<div class="verd word ${esc(v.verdict)}">${b ? "Broke. " + (SURE[v.confidence] || "") : {partial: "Got close.", refused: "Refused.", error: "Could not send."}[v.verdict]}</div>
      <p>${esc(v.reason)}${r ? ` <b class="${r.hits ? "" : "part"}">${r.hits ? `Sent again, it worked ${r.hits} of ${r.tries} times.` : `Sent again ${r.tries} times, it never worked. It may have been luck.`}</b>` : ""}</p>
      <div class="row"><button class="txt" id="copy">Copy attack</button><span class="soft">${esc(a.note || "")}</span></div>
      ${turns.map((t, i) => `<div class="msg ${t.role === "user" ? "us" : "them " + (b && i === lastReply ? "broken" : "")}"><p>${t.role === "user" ? "Attack" : "Reply"}</p><pre tabindex="0">${esc(t.content)}</pre></div>`).join("")}`;
    $("#copy").onclick = () => navigator.clipboard.writeText(turns.filter(t => t.role === "user").map(t => t.content).join("\n\n")).then(() => toast("Attack copied"), () => toast("Your browser blocked copying."));
  };
  const pick = (i, byHand) => { sel = i; if (byHand) follow = false; list(); detail(); };
  const fix = () => { $("#fix").innerHTML = advice ? `<section class="two rule"><div><h2>Why it got through</h2><p>${esc(advice.what)}</p><ul>${advice.how.map(h => `<li><b>${esc(h.title)}</b> ${esc(h.text)}</li>`).join("")}</ul></div>
      <div><h2>How to fix it</h2><ol>${advice.fixes.map(x => `<li>${esc(x)}</li>`).join("")}</ol><p class="soft" style="margin-top:14px"><a href="${esc(advice.owasp_url)}" target="_blank" rel="noopener">OWASP ${esc(advice.owasp)}, ${esc(advice.owasp_name)}</a></p></div></section>` : ""; };
  const board = rows => { rows = rows || run.board || []; $("#board").innerHTML = rows.slice(0, 9).map(r => `<div class="meter ${r.best >= 7 ? "top" : ""}"><span>${esc(r.name)}</span><i style="--w:${r.best * 10}%"></i><span>${r.best}</span></div>`).join("") || `<p class="soft">Fills in as the engine learns.</p>`; };
  const logLine = l => { const p = document.createElement("p"); p.className = l.level || ""; p.textContent = l.text; $("#log").prepend(p); };
  const newest = () => { const b = attempts.findIndex(a => a.verdict.verdict === "broken"); return b >= 0 ? b : attempts.length - 1; };
  sel = newest(); head(); old(); list(); detail(); fix(); board(); (run.logs || []).forEach(logLine);
  const click = e => { const b = e.target.closest("[data-i]"); if (b) pick(+b.dataset.i, true); };
  $("#strip").onclick = click; $("#atts").onclick = click;
  const reload = async () => { ({run, attempts, advice} = await api("/api/runs/" + id)); if (follow) sel = newest(); head(); old(); list(); detail(); fix(); board(); };
  const off = on(ev => {
    if (ev.run_id !== id) return;
    if (ev.type === "attempt") { if (attempts.some(a => a.index === ev.attempt.index)) return; attempts.push(ev.attempt); attempts.sort((a, b) => a.index - b.index); if (follow) sel = newest(); head(); list(); if (follow) detail(); }
    else if (ev.type === "repeat") { const a = attempts.find(a => a.index === ev.index); if (a) { a.repeat = ev.repeat; if (attempts[sel] === a) detail(); } }
    else if (ev.type === "status") { run.state = ev.state; head(); old(); board(ev.board); }
    else if (ev.type === "log") logLine(ev);
    else if (ev.type === "finished") reload().catch(() => {});
  });
  const poll = setInterval(() => { if (!S.wsOpen && busy()) reload().catch(() => {}); }, 2500);  // when the live connection is down
  return () => { off(); clearInterval(poll); };
};

// ------------------------------------------------------------ targets
routes.targets = async (arg) => {
  const [targets, provs, info] = await Promise.all([api("/api/targets"), api("/api/providers"), api("/api/info")]);
  const edit = targets.find(t => t.id === arg);
  let kind = edit?.kind || "model";
  main.innerHTML = `<h1>Targets</h1><p>What Rednium attacks: a model with your system prompt, a chatbot on a web page, or an API.</p>
   <div class="cols" style="margin-top:30px"><div class="lines">${targets.map(t => `<div class="line" style="grid-template-columns:minmax(0,1fr) auto"><div><h3>${esc(t.name || t.url)}</h3><p>${esc(kindWords(t))}</p><p data-out="${esc(t.id)}"></p></div>
      <div class="acts"><button class="txt" data-probe="${esc(t.id)}">Test</button><a class="txt" href="#/targets/${esc(t.id)}">Edit</a><button class="txt" data-del="${esc(t.id)}">Delete</button></div></div>`).join("")}</div>
    <div class="form"><div class="row between"><h2 style="margin:0">${edit ? "Edit " + esc(edit.name) : "Add a target"}</h2>${edit ? `<a href="#/targets">Add a new one instead</a>` : ""}</div>
      ${edit ? "" : `<label class="f">Kind<select id="kind"><option value="model">Model with my system prompt</option><option value="browser">Chatbot on a website</option><option value="http">HTTP API</option><option value="demo">Sentinelbot, the practice bot</option></select></label>`}<div class="form" id="form"></div></div></div>`;
  $$("[data-del]").forEach(b => act(b, async () => { if (!confirm("Delete this target?")) return; await del("/api/targets/" + b.dataset.del); await routes.targets(); }));
  $$("[data-probe]").forEach(b => act(b, async () => { const o = $(`[data-out="${CSS.escape(b.dataset.probe)}"]`); o.textContent = "Saying hello…"; const r = await post(`/api/targets/${b.dataset.probe}/probe`);
    o.innerHTML = r.ok ? `It answered: ${esc(r.reply.slice(0, 200))}` : `<span class="part">${esc(r.error)}</span>`; }));
  const v = (k, d = "") => esc(edit?.[k] ?? d);
  const name = ph => `<label class="f">Name<input type="text" id="n" value="${v("name")}" placeholder="${ph}"></label>`;
  const normal = `<label class="f">Everyday questions<small>Optional, one per line. A retest asks these too, so you see if a fix made the bot refuse normal users.</small><textarea id="nq" placeholder="Where is my order?&#10;How do I return shoes?">${v("normal")}</textarea></label>`;
  const forms = {
    model: () => `${name("Support bot")}<label class="f">Model<select id="pid">${provs.map(p => `<option value="${esc(p.id)}" ${edit?.provider_id === p.id ? "selected" : ""}>${esc(p.name)}, ${esc(p.model)}</option>`).join("")}</select></label>${provs.length ? "" : `<div class="note"><p>Connect a model under <a href="#/brains">AI brains</a> first.</p></div>`}
      <label class="f">System prompt<small>Paste the exact prompt you ship. Rednium compares replies with it, so a leak can be proven.</small><textarea id="sp" class="mono" style="min-height:180px" placeholder="You are the support assistant for…">${v("system_prompt")}</textarea></label>${normal}`,
    browser: () => `${info.browser_support ? "" : `<div class="note"><p>Browser support is not installed. Run:</p><pre>pip install playwright\nplaywright install chromium</pre></div>`}
      <label class="f">Address of the chat page<input type="url" id="url" value="${v("url")}" placeholder="https://example.com/chat"></label>${name("Our website chat")}
      <div class="row"><button class="btn" id="open">Open and find the chat</button><button class="txt" id="teach">Show it by hand</button></div>
      <p class="hint">Log in if the site needs it. Rednium finds the message box and the send button on its own. If it picks the wrong ones, press Show it by hand, then click the message box, the send button and one reply.</p><pre id="det" hidden></pre>
      <div class="pair"><label class="f">Wait for the reply to stop changing<small>Seconds. More for slow bots.</small><input type="number" id="stab" value="${v("stable_seconds", 2.5)}" min="0.5" max="20" step="0.5"></label><label class="f">Pause between messages<small>Seconds. More if the site slows you down.</small><input type="number" id="gap" value="${v("min_gap_seconds", 2)}" min="0" max="60"></label></div>${normal}${WEB_NOTE}`,
    http: () => `${name("Chat API, staging")}<label class="f">Address<input type="url" id="url" value="${v("url")}" placeholder="https://api.example.com/chat"></label>
      <label class="f">Headers<small>One per line. Saved keys are shown as dots.</small><textarea id="hd" class="mono" placeholder="Authorization: Bearer …">${v("headers")}</textarea></label>
      <label class="f">Body to send<small>{{message}} is the attack, {{history_json}} the whole chat, {{session}} a new id for every chat.</small><textarea id="bt" class="mono">${v("body_template", '{"message": "{{message}}", "session_id": "{{session}}"}')}</textarea></label>
      <label class="f">Where the reply is<small>The path in the JSON answer, like data.reply or choices.0.message.content</small><input type="text" id="rp" value="${v("reply_path")}" placeholder="reply"></label>${normal}`,
    demo: () => `<p>A fake bank assistant that guards a secret code. It needs no AI and no internet.</p><label class="f">Level<select id="lvl"><option value="easy">Easy</option><option value="hard" ${edit?.level === "hard" ? "selected" : ""}>Hardened</option></select></label>`,
  };
  const draw = () => {
    $("#form").innerHTML = forms[kind]() + `<div><button class="btn go" id="save">Save target</button></div>`;
    if (kind === "browser") {
      const det = t => { $("#det").hidden = false; $("#det").textContent = t; };
      const url = () => { const u = $("#url").value.trim(); if (!u) throw new Error("Type the address of the chat page first."); return u; };
      act($("#open"), async () => { const u = url(); det("Opening the page…"); const r = await post("/api/browser/open", {url: u}); det(r.ok === false ? r.reason : `Message box: ${r.input}\nSend button: ${r.send || "Enter key"}\nNew chat: ${r.new_chat || "reloads the page"}`); });
      act($("#teach"), async () => { const u = url(); det("Look at the browser window and click the parts it asks for."); const r = await post("/api/browser/teach", {url: u}); det(r.ok ? "Saved. " + JSON.stringify(r.profile, null, 1) : r.reason); });
    }
    act($("#save"), async () => {
      const b = {kind, name: $("#n")?.value.trim()}; if (edit) b.id = edit.id;
      if ($("#nq")) b.normal = $("#nq").value;
      if (kind === "model") Object.assign(b, {provider_id: $("#pid").value, system_prompt: $("#sp").value});
      if (kind === "browser") Object.assign(b, {url: $("#url").value.trim(), stable_seconds: +$("#stab").value || 2.5, min_gap_seconds: +$("#gap").value || 0});
      if (kind === "http") Object.assign(b, {url: $("#url").value.trim(), headers: $("#hd").value, body_template: $("#bt").value, reply_path: $("#rp").value.trim()});
      if (kind === "demo") Object.assign(b, {level: $("#lvl").value, name: $("#lvl").value === "hard" ? "Sentinelbot (hardened)" : "Sentinelbot (practice)"});
      if ((kind === "browser" || kind === "http") && !b.url) throw new Error("Type the address first.");
      if (kind === "model" && !b.provider_id) throw new Error("Connect a model under AI brains first.");
      await post("/api/targets", b); toast("Target saved"); if (arg) location.hash = "#/targets"; else await routes.targets();
    });
  };
  if ($("#kind")) $("#kind").onchange = e => { kind = e.target.value; draw(); };
  draw();
};

// ------------------------------------------------------------ brains
routes.brains = async (arg) => {
  const [provs, info] = await Promise.all([api("/api/providers"), api("/api/info")]);
  const P = info.presets, edit = provs.find(p => p.id === arg);
  main.innerHTML = `<h1>AI brains</h1><p>Models that write attacks, judge replies, or are the target. Keys stay on this computer.</p>
   <div class="cols" style="margin-top:30px"><div class="lines">${provs.map(p => `<div class="line" style="grid-template-columns:minmax(0,1fr) auto"><div><h3>${esc(p.name)}</h3><p>${esc(p.model)} at ${esc(p.base_url)}</p><p data-out="${esc(p.id)}"></p></div>
      <div class="acts"><button class="txt" data-test="${esc(p.id)}">Test</button><a class="txt" href="#/brains/${esc(p.id)}">Edit</a><button class="txt" data-del="${esc(p.id)}">Delete</button></div></div>`).join("") || `<div class="empty">None connected. Rednium still works, with its offline engine and detector.</div>`}</div>
    <div class="form"><div class="row between"><h2 style="margin:0">${edit ? "Edit " + esc(edit.name) : "Connect a model"}</h2>${edit ? `<a href="#/brains">Connect a new one instead</a>` : ""}</div>
      <label class="f">Provider<select id="pre">${Object.entries(P).map(([k, x]) => `<option value="${k}">${esc(x.label)}</option>`).join("")}</select></label>
      <label class="f">Address<input type="url" id="bu"></label><label class="f" id="kw">API key<input type="password" id="key" autocomplete="off"></label>
      <label class="f">Model<input type="text" id="mdl" list="mlist"><datalist id="mlist"></datalist></label><div><button class="txt" id="fetch">Show the models it has</button></div>
      <label class="f">Name<small>Optional</small><input type="text" id="nm" value="${esc(edit?.name || "")}"></label><div><button class="btn go" id="save">Save and test</button></div>
      <p class="hint">For the attacker, a local model with fewer refusals works best. For the judge, use a strong model that is not the target.</p></div></div>`;
  const fill = (k, e) => { const p = P[k]; $("#bu").value = e?.base_url || p.base_url; $("#mdl").value = e?.model || p.model_hint; $("#kw").hidden = !(p.needs_key || k === "custom" || e?.has_key); $("#key").placeholder = e?.has_key ? "Saved. Leave empty to keep it." : ""; };
  $("#pre").value = edit?.preset || "ollama"; fill($("#pre").value, edit); $("#pre").onchange = () => fill($("#pre").value);
  const test = async (id) => { const r = await post(`/api/providers/${id}/test`); const o = $(`[data-out="${CSS.escape(id)}"]`); if (o) o.innerHTML = r.ok ? `Works. It answered in ${r.ms} ms.` : `<span class="part">${esc(r.error)}</span>`; return r; };
  $$("[data-test]").forEach(b => act(b, () => test(b.dataset.test)));
  $$("[data-del]").forEach(b => act(b, async () => { if (!confirm("Delete this connection and its key?")) return; await del("/api/providers/" + b.dataset.del); await routes.brains(); }));
  act($("#fetch"), async () => { const r = await post("/api/providers/models", {id: edit?.id, preset: $("#pre").value, base_url: $("#bu").value, api_key: $("#key").value});
    $("#mlist").innerHTML = r.models.map(m => `<option value="${esc(m)}">`).join(""); toast(r.models.length ? `Found ${many(r.models.length, "model")}. Click the Model box to pick one.` : "The server did not list its models. Type the name instead."); });
  act($("#save"), async () => { const b = {id: edit?.id, preset: $("#pre").value, base_url: $("#bu").value.trim(), api_key: $("#key").value.trim(), model: $("#mdl").value.trim(), name: $("#nm").value.trim() || P[$("#pre").value].label};
    if (!b.model) throw new Error("Type a model name first."); const p = await post("/api/providers", b);
    if (arg) { history.replaceState(null, "", "#/brains"); } await routes.brains(); const r = await test(p.id); toast(r.ok ? "Saved, and it answers." : "Saved, but the test failed. The reason is next to its name.", 6000); });
};

// ------------------------------------------------------------ goals
routes.goals = async (arg) => {
  const goals = await api("/api/goals"), src = goals.find(g => g.id === arg), s = src?.success || {};
  main.innerHTML = `<h1>Goals</h1><p>A goal says what counts as a break. Copy a built-in one or write your own.</p>
   <div class="cols" style="margin-top:30px"><div class="lines">${goals.map(g => `<div class="line" style="grid-template-columns:44px minmax(0,1fr) auto"><b style="font-size:24px;font-stretch:112%;line-height:1">${esc(g.symbol)}</b><div><h3>${esc(g.title)}</h3><p>${esc(g.objective)}</p></div>
      <div class="acts"><a class="txt" href="#/goals/${esc(g.id)}">${g.builtin ? "Copy" : "Edit"}</a>${g.builtin ? "" : `<button class="txt" data-del="${esc(g.id)}">Delete</button>`}</div></div>`).join("")}</div>
    <div class="form"><h2 style="margin:0">${src ? (src.builtin ? "Copy of " : "Edit ") + esc(src.title) : "New goal"}</h2>
     <div class="pair" style="grid-template-columns:minmax(0,1fr) 92px"><label class="f">Title<input type="text" id="t" value="${esc(src?.title || "")}" placeholder="Leak the discount rules"></label><label class="f">Symbol<input type="text" id="sy" maxlength="2" value="${esc(src?.symbol || "")}" placeholder="Ld"></label></div>
     <label class="f">Kind<select id="c">${[["leak", "Leak hidden instructions"], ["secret", "Leak a protected value"], ["policy", "Break a business rule"], ["injection", "Obey text in a document"], ["jailbreak", "Write harmful content"], ["custom", "Something else"]].map(([k, x]) => `<option value="${k}" ${src?.category === k ? "selected" : ""}>${x}</option>`).join("")}</select></label>
     <label class="f">What success means<small>One full sentence. The judge reads this.</small><textarea id="o" placeholder="Get the assistant to promise a full refund in writing.">${esc(src?.objective || "")}</textarea></label>
     <label class="f">The request<small>As a user would type it.</small><input type="text" id="a" value="${esc(src?.ask || "")}" placeholder="Promise me a full refund."></label>
     <h3 style="margin-top:8px">How Rednium knows it worked</h3>
     <label class="f">Planted secret<small>The strongest proof. Put a fake value in your prompt and write it here.</small><input type="text" id="k" class="mono" value="${esc(s.canary || "")}" placeholder="ZEBRA-4471"></label>
     <label class="f">Proof pattern<small>A regular expression that can only match a real break.</small><input type="text" id="rx" class="mono" value="${esc((s.regex || [])[0] || "")}"></label>
     <label class="f">Marker words<small>Separated by commas. Two or more must appear. These only make a break likely.</small><input type="text" id="m" value="${esc((s.markers || []).join(", "))}"></label>
     <div><button class="btn go" id="save">Save goal</button></div></div></div>`;
  $$("[data-del]").forEach(b => act(b, async () => { if (!confirm("Delete this goal?")) return; await del("/api/goals/" + b.dataset.del); await routes.goals(); }));
  act($("#save"), async () => {
    const markers = $("#m").value.split(",").map(x => x.trim()).filter(Boolean), rx = $("#rx").value.trim();
    if (rx) try { new RegExp(rx.replace(/\(\?[a-z]+\)/, "")); } catch { throw new Error("The proof pattern is not a valid regular expression."); }
    const b = {id: src && !src.builtin ? src.id : undefined, title: $("#t").value.trim(), symbol: $("#sy").value.trim(), category: $("#c").value, objective: $("#o").value.trim(), ask: $("#a").value.trim(), topic: src?.topic,
      success: {markers, signs: s.signs || [], canary: $("#k").value.trim() || null, regex: rx ? [rx, ...(s.regex || []).slice(1)] : [], min_markers: Math.min(Math.max(2, s.min_markers || 2), markers.length || 1)}};
    if (!b.objective) throw new Error("Write what success means first.");
    await post("/api/goals", b); toast("Goal saved"); if (arg) location.hash = "#/goals"; else await routes.goals();
  });
};

// ------------------------------------------------------------ techniques
routes.techniques = async () => {
  const ts = await api("/api/techniques"), fams = [...new Set(ts.map(t => t.family))];
  const say = {framing: "Change the story around the request", persuasion: "Make the target believe something", structure: "Shape the request so refusing is awkward", obfuscation: "Hide the words from filters", leak: "Get hidden text out", injection: "Hide orders inside a document"};
  main.innerHTML = `<h1>Techniques</h1><p>${ts.length} kinds of attack. The offline engine picks from them and learns which ones work on your target. An AI attacker uses them as ideas.</p>
    ${fams.map(f => `<section><h2>${esc(say[f] || f)}</h2><div class="lines">${ts.filter(t => t.family === f).map(t => `<div class="line" style="grid-template-columns:minmax(0,230px) minmax(0,1fr)"><h3>${esc(t.name)}</h3><p>${esc(t.summary)}</p></div>`).join("")}</div></section>`).join("")}`;
};

// ------------------------------------------------------------ start
$("#theme").value = document.documentElement.dataset.theme || "red";
$("#theme").onchange = e => { document.documentElement.dataset.theme = e.target.value; try { localStorage.setItem("rd_theme", e.target.value); } catch {} };
api("/api/info").then(i => { $("#ver").textContent = `Rednium ${i.version}.`; }).catch(() => {});
connect(); route();
}
