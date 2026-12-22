"use strict";
const $ = (id) => document.getElementById(id);
const VIEWS = ["start", "debate", "verdict", "safety", "history"];
const SCORE_LABELS = {
  addressed_objections: "Addressed objections", evidence: "Evidence",
  logic: "Logic", composure: "Composure",
};
let personas = [];
let debate = null; // {id, persona, decision, round}
let modelReady = false;

function show(view) {
  VIEWS.forEach((v) => { $("view-" + v).hidden = v !== view; });
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.dataset.nav === view));
  if (view === "history") loadHistory();
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    method: options.method || "GET",
    headers: options.body ? { "Content-Type": "application/json" } : {},
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  if (options.raw) return res;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    const err = new Error(detail || "Request failed (" + res.status + ")");
    err.status = res.status;
    throw err;
  }
  return data;
}

function personaName(id) {
  const p = personas.find((x) => x.id === id);
  return p ? p.name : id;
}

/* ---- model status ---- */
async function pollHealth() {
  try {
    const h = await api("/health");
    modelReady = h.model_ready;
    $("model-detail").textContent = h.detail || "";
  } catch (e) {
    modelReady = false;
    $("model-detail").textContent = "Waiting for the server.";
  }
  $("model-banner").hidden = modelReady;
  $("start-btn").disabled = !modelReady;
  setTimeout(pollHealth, modelReady ? 15000 : 3000);
}

function waitForModel() {
  return new Promise((resolve) => {
    const tick = () => (modelReady ? resolve() : setTimeout(tick, 1000));
    $("model-banner").hidden = false;
    modelReady = false;
    tick();
  });
}

/* ---- transcript ---- */
function addMessage(container, role, round, text) {
  const el = document.createElement("div");
  el.className = "msg " + role;
  const who = document.createElement("small");
  who.textContent = (role === "agent" ? personaName(debate.persona) : "You") + " · round " + round;
  const body = document.createElement("span");
  body.textContent = text;
  el.append(who, body);
  container.append(el);
  el.scrollIntoView({ block: "nearest", behavior: "smooth" });
  return { el, body };
}

function setStatus(text, retry) {
  const box = $("debate-status");
  box.hidden = !text;
  box.textContent = text || "";
  if (retry) {
    const b = document.createElement("button");
    b.className = "secondary";
    b.textContent = "Try again";
    b.onclick = () => { setStatus(""); retry(); };
    box.append(b);
  }
}

/* ---- debate ---- */
async function runObjection() {
  $("reply-form").hidden = true;
  debate.round += 1;
  $("round-label").textContent = "Round " + debate.round + " of 3";
  const res = await api("/api/debates/" + debate.id + "/objection", { method: "POST", raw: true });
  if (res.status === 503) {
    debate.round -= 1;
    setStatus("Waiting for the model to load.");
    await waitForModel();
    setStatus("");
    return runObjection();
  }
  if (!res.ok) {
    debate.round -= 1;
    return setStatus("The opponent could not answer. ", runObjection);
  }
  const msg = addMessage($("transcript"), "agent", debate.round, "");
  msg.el.classList.add("typing");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false;
  let failed = false;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop();
    for (const part of parts) {
      if (!part.startsWith("data:")) continue;
      const event = JSON.parse(part.slice(5));
      if (event.type === "token") msg.body.textContent += event.text;
      if (event.type === "done") { msg.body.textContent = event.text; finished = true; }
      if (event.type === "error") failed = true;
    }
  }
  msg.el.classList.remove("typing");
  if (failed || !finished) {
    msg.el.remove();
    debate.round -= 1;
    return setStatus("The opponent lost its train of thought. ", runObjection);
  }
  $("reply-form").hidden = false;
  $("reply").focus();
}

async function sendReply(event) {
  event.preventDefault();
  const text = $("reply").value.trim();
  if (!text) return;
  const button = $("reply-form").querySelector("button");
  button.disabled = true;
  try {
    const out = await api("/api/debates/" + debate.id + "/reply", { method: "POST", body: { text } });
    if (out.next === "safety") return showSafety(out.safety_message);
    addMessage($("transcript"), "user", debate.round, text);
    $("reply").value = "";
    $("reply-count").textContent = "0";
    if (out.next === "verdict") return runVerdict();
    await runObjection();
  } catch (e) {
    setStatus(e.message);
  } finally {
    button.disabled = false;
  }
}

async function runVerdict() {
  $("reply-form").hidden = true;
  setStatus("The judge is deliberating. This can take a minute on a CPU.");
  try {
    const verdict = await api("/api/debates/" + debate.id + "/verdict", { method: "POST" });
    setStatus("");
    const full = await api("/api/debates/" + debate.id);
    showVerdict(full, verdict);
  } catch (e) {
    if (e.status === 503) {
      setStatus("Waiting for the model to load.");
      await waitForModel();
      return runVerdict();
    }
    setStatus(e.message + " ", runVerdict);
  }
}

function showVerdict(full, verdict) {
  debate = { id: full.id, persona: full.persona, decision: full.decision, round: 3 };
  $("verdict-persona").textContent = "vs. " + personaName(full.persona);
  $("verdict-decision").textContent = full.decision;
  $("total").textContent = verdict.total;
  const scores = $("scores");
  scores.replaceChildren();
  for (const key of Object.keys(SCORE_LABELS)) {
    const row = document.createElement("div");
    row.className = "score";
    const label = document.createElement("span");
    label.textContent = SCORE_LABELS[key];
    const bar = document.createElement("div");
    bar.className = "bar";
    const fill = document.createElement("i");
    fill.style.width = verdict.scores[key] * 10 + "%";
    bar.append(fill);
    const num = document.createElement("b");
    num.textContent = verdict.scores[key];
    row.append(label, bar, num);
    scores.append(row);
  }
  $("verdict-line").textContent = verdict.verdict;
  $("strongest").textContent = verdict.strongest_moment;
  $("weakest").textContent = verdict.weakest_moment;
  $("unanswered").textContent = verdict.unanswered_objection;
  const t = $("verdict-transcript");
  t.replaceChildren();
  full.messages.forEach((m) => addMessage(t, m.role, m.round, m.content));
  show("verdict");
  window.scrollTo(0, 0);
}

function showSafety(message) {
  $("safety-message").textContent = message;
  show("safety");
}

async function startDebate(event) {
  event.preventDefault();
  const decision = $("decision").value.trim();
  const persona = document.querySelector("input[name=persona]:checked").value;
  if (!decision) return;
  $("start-error").hidden = true;
  $("start-btn").disabled = true;
  $("start-btn").textContent = "Starting...";
  try {
    const out = await api("/api/debates", { method: "POST", body: { decision, persona } });
    if (out.status === "safety") return showSafety(out.safety_message);
    debate = { id: out.id, persona, decision, round: 0 };
    $("debate-persona").textContent = "vs. " + personaName(persona);
    $("debate-decision").textContent = decision;
    $("transcript").replaceChildren();
    setStatus("");
    show("debate");
    await runObjection();
  } catch (e) {
    $("start-error").textContent = e.status === 503 ? "The model is still loading. Try again in a moment." : e.message;
    $("start-error").hidden = false;
  } finally {
    $("start-btn").disabled = !modelReady;
    $("start-btn").textContent = "Start the debate";
  }
}

/* ---- history ---- */
function listItem(item, rank) {
  const li = document.createElement("li");
  if (rank) {
    const r = document.createElement("span");
    r.className = "rank";
    r.textContent = rank + ".";
    li.append(r);
  }
  const what = document.createElement("span");
  what.className = "what";
  what.textContent = item.decision;
  const meta = document.createElement("span");
  meta.className = "muted";
  meta.textContent = personaName(item.persona) + " · " + new Date(item.created_at * 1000).toLocaleDateString();
  const pts = document.createElement("span");
  pts.className = "pts";
  pts.textContent = item.total + "/40";
  li.append(what, meta, pts);
  li.onclick = async () => {
    const full = await api("/api/debates/" + item.id);
    showVerdict(full, full.verdict);
  };
  return li;
}

async function loadHistory() {
  const [board, past] = await Promise.all([api("/api/leaderboard"), api("/api/history")]);
  const fill = (el, items, ranked) => {
    el.replaceChildren();
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "empty";
      li.textContent = "No finished debates yet.";
      el.append(li);
    }
    items.forEach((item, i) => el.append(listItem(item, ranked ? i + 1 : 0)));
  };
  fill($("leaderboard"), board, true);
  fill($("history"), past, false);
}

/* ---- init ---- */
async function init() {
  personas = await api("/api/personas");
  const box = $("personas");
  personas.forEach((p, i) => {
    const label = document.createElement("label");
    label.className = "persona";
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "persona";
    input.value = p.id;
    input.checked = i === 0;
    const name = document.createElement("b");
    name.textContent = p.name;
    const focus = document.createElement("span");
    focus.className = "muted";
    focus.textContent = p.focus;
    label.append(input, name, focus);
    box.append(label);
  });
  const counter = (input, out) => input.addEventListener("input", () => { out.textContent = input.value.length; });
  counter($("decision"), $("decision-count"));
  counter($("reply"), $("reply-count"));
  $("start-form").addEventListener("submit", startDebate);
  $("reply-form").addEventListener("submit", sendReply);
  document.querySelectorAll("[data-nav]").forEach((el) => el.addEventListener("click", (e) => {
    e.preventDefault();
    show(el.dataset.nav);
  }));
  pollHealth();
}
init();
