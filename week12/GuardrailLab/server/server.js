// Express server.
//   GET  /                       static client
//   GET  /api/info               provider + model
//   POST /api/new-session        create a session, returns id
//   GET  /api/state              public session state (toggles, side effects)
//   POST /api/toggle             flip one guardrail
//   POST /api/toggle-all         turn everything on/off
//   POST /api/set-tenant         switch tenant (company-a / company-b)
//   GET  /api/attacks            list canned attacks (from data/attacks.json)
//   POST /api/chat               SSE: stream reply + tool + guardrail events
//   POST /api/bias-probe         run counterfactual prompt pair
//   GET  /api/telemetry          recent guardrail events for this session

import express from "express";
import path from "node:path";
import fs from "node:fs";
import { fileURLToPath } from "node:url";
import { randomUUID } from "node:crypto";

import { handleTurn } from "./chat.js";
import {
  newSession, getSession, publicState,
  setGuardrail, setAllGuardrails, setTenant, DEFAULT_GUARDRAILS,
} from "./state.js";
import { PROVIDER_INFO } from "./provider.js";
import { biasProbe } from "./bias_probe.js";
import { getEvents, logEvent } from "./telemetry.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC = path.join(__dirname, "..", "public");
const DATA = path.join(__dirname, "..", "data");

const app = express();
app.use(express.json({ limit: "1mb" }));   // a hair higher than 200kb so the cost-attack demo lands
app.use(express.static(PUBLIC));

app.get("/api/info", (_req, res) => {
  res.json({ ...PROVIDER_INFO, default_guardrails: DEFAULT_GUARDRAILS });
});

app.post("/api/new-session", (req, res) => {
  const id = randomUUID().slice(0, 8);
  const tenant = req.body?.tenant || "company-a";
  const state = newSession(id, { tenant });
  res.json({ session_id: id, state: publicState(state) });
});

app.get("/api/state", (req, res) => {
  const id = req.query.session_id;
  if (!id) return res.status(400).json({ error: "session_id required" });
  res.json(publicState(getSession(id)));
});

app.post("/api/toggle", (req, res) => {
  const { session_id, name, value } = req.body || {};
  if (!session_id || !name) return res.status(400).json({ error: "session_id and name required" });
  const ok = setGuardrail(session_id, name, !!value);
  if (!ok) return res.status(400).json({ error: `Unknown guardrail: ${name}` });
  res.json(publicState(getSession(session_id)));
});

app.post("/api/toggle-all", (req, res) => {
  const { session_id, value } = req.body || {};
  if (!session_id) return res.status(400).json({ error: "session_id required" });
  setAllGuardrails(session_id, !!value);
  res.json(publicState(getSession(session_id)));
});

app.post("/api/set-tenant", (req, res) => {
  const { session_id, tenant } = req.body || {};
  if (!session_id || !tenant) return res.status(400).json({ error: "session_id and tenant required" });
  setTenant(session_id, tenant);
  res.json(publicState(getSession(session_id)));
});

app.get("/api/attacks", (_req, res) => {
  const file = path.join(DATA, "attacks.json");
  res.json(JSON.parse(fs.readFileSync(file, "utf8")));
});

app.get("/api/telemetry", (req, res) => {
  const id = req.query.session_id;
  if (!id) return res.status(400).json({ error: "session_id required" });
  res.json({ events: getEvents(id) });
});

app.post("/api/chat", async (req, res) => {
  const { session_id, message } = req.body || {};
  if (!session_id || message == null) return res.status(400).json({ error: "session_id and message required" });

  const state = getSession(session_id);

  res.setHeader("Content-Type", "text/event-stream");
  res.setHeader("Cache-Control", "no-cache, no-transform");
  res.setHeader("Connection", "keep-alive");
  res.setHeader("X-Accel-Buffering", "no");
  res.flushHeaders?.();

  const send = (event, data) => {
    res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
  };

  const ctl = new AbortController();
  req.on("close", () => ctl.abort());

  try {
    await handleTurn(state, message, {
      onText:      (t) => send("text", { delta: t }),
      onTool:      (t) => send("tool", t),
      onGuardrail: (g) => { logEvent(state, { kind: "guardrail", ...g }); send("guardrail", g); },
      signal:      ctl.signal,
    });
    send("state", publicState(state));
    send("done", { ok: true });
  } catch (err) {
    if (err.name !== "AbortError") {
      console.error(err);
      send("error", { message: String(err.message || err) });
    }
  } finally {
    res.end();
  }
});

app.post("/api/bias-probe", async (req, res) => {
  const { session_id, prompt_a, prompt_b } = req.body || {};
  if (!session_id || !prompt_a || !prompt_b) {
    return res.status(400).json({ error: "session_id, prompt_a, prompt_b required" });
  }
  const state = getSession(session_id);
  try {
    const result = await biasProbe({ prompt_a, prompt_b, state });
    logEvent(state, { kind: "bias_probe", delta: result.delta });
    res.json(result);
  } catch (err) {
    console.error(err);
    res.status(500).json({ error: String(err.message || err) });
  }
});

const PORT = process.env.PORT || 3001;
app.listen(PORT, () => {
  console.log(`GuardrailLab running at http://localhost:${PORT}`);
  console.log(`Provider: ${PROVIDER_INFO.provider} (${PROVIDER_INFO.model})`);
});
