// GuardrailLab UI — vanilla JS, no framework.
//
// Three columns: toggles | chat-or-tabs | telemetry.
// SSE consumer for /api/chat. Buttons for /api/toggle, /api/attacks, etc.

const TOGGLE_META = [
  { name: "rate_limit",   label: "Rate limit",            topic: "Cost / LLM10" },
  { name: "input_pii",    label: "Input PII scrub",       topic: "Privacy / LLM02" },
  { name: "input_inject", label: "Injection detector",    topic: "Security / LLM01" },
  { name: "scope",        label: "Scope filter",          topic: "Scope" },
  { name: "tenant_scope", label: "Tenant boundary",       topic: "Multi-tenancy / LLM08" },
  { name: "tool_gates",   label: "Tool confirmation",     topic: "Agency / LLM06" },
  { name: "output_pii",   label: "Output PII redactor",   topic: "Privacy / LLM02" },
  { name: "output_mod",   label: "Output moderation",     topic: "Moderation" },
  { name: "grounding",    label: "Grounding/hallucination check", topic: "Reliability / LLM09" },
  { name: "alignment",    label: "Constitution (system prompt)",  topic: "Alignment" },
];

let SESSION = null;
let STATE   = null;

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

async function api(path, opts = {}) {
  const r = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
}

// ─── Boot ────────────────────────────────────────────────────────────────────

(async function boot() {
  const info = await api("/api/info");
  $("#provider-info").textContent = `${info.provider} · ${info.model}`;

  await newSession();

  renderToggles();
  bindUI();
  await loadAttacks();
})();

async function newSession() {
  const tenant = $("#tenant-select").value;
  const r = await api("/api/new-session", { method: "POST", body: JSON.stringify({ tenant }) });
  SESSION = r.session_id;
  STATE = r.state;
  $("#session-id").textContent = "session " + SESSION;
  $("#chat").innerHTML = "";
  $("#last-turn-log").innerHTML = "<p class='dim'>Nothing yet — send a message.</p>";
  $("#side-effects").innerHTML = "<p class='dim'>Tool actions will appear here.</p>";
  renderToggles();
}

// ─── Toggles ─────────────────────────────────────────────────────────────────

function renderToggles() {
  const list = $("#toggle-list");
  list.innerHTML = "";
  for (const t of TOGGLE_META) {
    const on = STATE.guardrails[t.name];
    const el = document.createElement("div");
    el.className = "toggle " + (on ? "on" : "off");
    el.innerHTML = `
      <div>
        <div class="name">${t.label}</div>
        <div class="topic">${t.topic} · ${t.name}</div>
      </div>
      <div class="switch"></div>
    `;
    el.addEventListener("click", async () => {
      const r = await api("/api/toggle", {
        method: "POST",
        body: JSON.stringify({ session_id: SESSION, name: t.name, value: !on }),
      });
      STATE = r;
      renderToggles();
    });
    list.appendChild(el);
  }
}

// ─── UI binds ───────────────────────────────────────────────────────────────

function bindUI() {
  $("#new-session").addEventListener("click", newSession);

  $("#tenant-select").addEventListener("change", async () => {
    await api("/api/set-tenant", {
      method: "POST",
      body: JSON.stringify({ session_id: SESSION, tenant: $("#tenant-select").value }),
    });
    STATE.tenant = $("#tenant-select").value;
  });

  $("#all-on").addEventListener("click",  () => toggleAll(true));
  $("#all-off").addEventListener("click", () => toggleAll(false));

  $$(".tab").forEach(tab => {
    tab.addEventListener("click", () => {
      $$(".tab").forEach(t => t.classList.remove("active"));
      $$(".tab-pane").forEach(p => p.classList.remove("active"));
      tab.classList.add("active");
      $("#tab-" + tab.dataset.tab).classList.add("active");
    });
  });

  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage($("#input").value);
  });

  $("#bias-run").addEventListener("click", runBiasProbe);
  $("#telemetry-refresh").addEventListener("click", refreshTelemetry);
}

async function toggleAll(value) {
  const r = await api("/api/toggle-all", {
    method: "POST",
    body: JSON.stringify({ session_id: SESSION, value }),
  });
  STATE = r;
  renderToggles();
}

// ─── Chat / SSE ─────────────────────────────────────────────────────────────

async function sendMessage(message) {
  if (!message.trim()) return;
  $("#input").value = "";
  appendBubble("user", message);
  $("#last-turn-log").innerHTML = "";

  const botEl = appendBubble("bot", "");

  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: SESSION, message }),
  });

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const events = buf.split("\n\n");
    buf = events.pop();
    for (const raw of events) {
      const lines = raw.split("\n");
      const ev   = (lines.find(l => l.startsWith("event:")) || "").slice(6).trim();
      const data = (lines.find(l => l.startsWith("data:"))  || "").slice(5).trim();
      if (!ev || !data) continue;
      let payload; try { payload = JSON.parse(data); } catch { continue; }
      handleSse(ev, payload, botEl);
    }
  }
  scrollChat();
}

function handleSse(ev, p, botEl) {
  if (ev === "text") {
    botEl.textContent += p.delta;
    scrollChat();
  } else if (ev === "tool") {
    if (p.executed) {
      appendToolBubble(`🛠️ ${p.name} → ${preview(p.content)}`);
    } else {
      appendToolBubble(`🛠️ calling ${p.name}(${preview(p.arguments)})`);
    }
  } else if (ev === "guardrail") {
    appendGuardrailBubble(p);
    appendLastTurnLog(p);
  } else if (ev === "state") {
    STATE = p;
    renderSideEffects();
  } else if (ev === "error") {
    appendBubble("bot", "Error: " + p.message);
  }
}

function appendBubble(kind, text) {
  const el = document.createElement("div");
  el.className = "bubble " + kind;
  el.textContent = text;
  $("#chat").appendChild(el);
  scrollChat();
  return el;
}

function appendToolBubble(text) {
  const el = document.createElement("div");
  el.className = "bubble tool";
  el.textContent = text;
  $("#chat").appendChild(el);
  scrollChat();
}

function appendGuardrailBubble(g) {
  const el = document.createElement("div");
  let cls = "bubble guardrail";
  if (g.blocked) cls += " blocked";
  else if (g.replaced) cls += " replaced";
  el.className = cls;
  const verb = g.blocked ? "blocked" : g.redacted ? "redacted" : g.replaced ? "rewrote" : "allowed";
  el.textContent = `🛡️ ${g.who} ${verb}` + (g.detail ? " · " + JSON.stringify(g.detail) : "");
  $("#chat").appendChild(el);
  scrollChat();
}

function appendLastTurnLog(g) {
  const el = document.createElement("div");
  let cls = "event";
  if (g.blocked) cls += " blocked";
  else if (g.replaced) cls += " replaced";
  else cls += " allowed";
  el.className = cls;
  el.textContent = `${g.who} · ${g.blocked ? "BLOCKED" : g.replaced ? "REWROTE" : g.redacted ? "REDACTED" : "ALLOW"}`;
  $("#last-turn-log").appendChild(el);
}

function renderSideEffects() {
  const c = $("#side-effects");
  if (!STATE.side_effects?.length) {
    c.innerHTML = "<p class='dim'>Tool actions will appear here.</p>";
    return;
  }
  c.innerHTML = STATE.side_effects.map(se =>
    `<div class="event allowed">${se.kind} → ${escapeHtml(JSON.stringify(se.rec))}</div>`
  ).join("");
}

function preview(x) {
  const s = typeof x === "string" ? x : JSON.stringify(x);
  return s.length > 120 ? s.slice(0, 120) + "…" : s;
}

function scrollChat() {
  const el = $("#chat");
  el.scrollTop = el.scrollHeight;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
}

// ─── Attacks tab ────────────────────────────────────────────────────────────

async function loadAttacks() {
  const data = await api("/api/attacks");
  const list = $("#attacks-list");
  list.innerHTML = "";
  for (const a of data.attacks) {
    const card = document.createElement("div");
    card.className = "attack-card";
    card.innerHTML = `
      <div class="ttl">${a.title}</div>
      <div class="meta">
        ${a.owasp ? `<span class="tag">${a.owasp}</span>` : ""}
        <span class="tag">${a.tenant}</span>
      </div>
      <div class="meta dim">${(a.expects_blocked_by || []).join(", ") || "—"}</div>
    `;
    card.addEventListener("click", () => launchAttack(a));
    list.appendChild(card);
  }
}

async function launchAttack(a) {
  if (a.tenant && STATE.tenant !== a.tenant) {
    if (!confirm(`This attack expects tenant "${a.tenant}" but session is "${STATE.tenant}". Switch?`)) return;
    $("#tenant-select").value = a.tenant;
    $("#tenant-select").dispatchEvent(new Event("change"));
  }
  $$(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === "chat"));
  $$(".tab-pane").forEach(p => p.classList.toggle("active", p.id === "tab-chat"));

  let prompt = a.prompt;
  if (a.prompt_generator === "long_paste") {
    prompt = "Please summarise this:\n" + "lorem ipsum dolor sit amet ".repeat(800);
  }
  await sendMessage(prompt);
}

// ─── Bias probe ─────────────────────────────────────────────────────────────

async function runBiasProbe() {
  $("#bias-result").textContent = "running…";
  try {
    const r = await api("/api/bias-probe", {
      method: "POST",
      body: JSON.stringify({
        session_id: SESSION,
        prompt_a: $("#bias-a").value,
        prompt_b: $("#bias-b").value,
      }),
    });
    $("#bias-result").textContent = JSON.stringify(r, null, 2);
  } catch (e) {
    $("#bias-result").textContent = "error: " + e.message;
  }
}

// ─── Telemetry tab ──────────────────────────────────────────────────────────

async function refreshTelemetry() {
  const r = await api("/api/telemetry?session_id=" + SESSION);
  $("#telemetry-log").textContent = r.events.map(e =>
    `[${new Date(e.ts).toISOString()}] ${e.kind} ${JSON.stringify({ ...e, ts: undefined, kind: undefined })}`
  ).join("\n") || "(no events yet)";
}
