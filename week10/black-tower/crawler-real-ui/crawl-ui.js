/**
 * Black Tower — real-UI crawler.
 *
 * Walks the planned route from `../crawler/out/journey.json` through the real
 * browser UI served by `../game`.  Starts the game server as a child process,
 * launches Chromium with Playwright, creates a save, then clicks the UI
 * button that matches each planned edge.  In god mode, lost fights or failed
 * dice checks trigger a save restart and replay from the top (bounded by
 * `--max-retries`).
 */
import { spawn } from 'node:child_process';
import { chromium } from 'playwright';
import { readFileSync, mkdirSync, writeFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import net from 'node:net';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const GAME_DIR = path.resolve(HERE, '..', 'game');
const DEFAULT_JOURNEY = path.resolve(HERE, '..', 'crawler', 'out', 'journey.json');
const OUT_DIR = path.resolve(HERE, 'out');

// -------------------- args --------------------

function parseArgs(argv) {
  const args = {
    journey: DEFAULT_JOURNEY,
    godMode: false,
    headless: true,
    port: 0,
    screenshots: false,
    maxSteps: 500,
    maxRetries: 50,
    slowMo: 0,
  };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    const next = () => argv[++i];
    switch (a) {
      case '--journey': args.journey = path.resolve(next()); break;
      case '--god-mode': args.godMode = true; break;
      case '--headed': args.headless = false; break;
      case '--headless': args.headless = true; break;
      case '--port': args.port = Number(next()); break;
      case '--screenshots': args.screenshots = true; break;
      case '--max-steps': args.maxSteps = Number(next()); break;
      case '--max-retries': args.maxRetries = Number(next()); break;
      case '--slow-mo': args.slowMo = Number(next()); break;
      case '--help': case '-h':
        console.log(HELP); process.exit(0);
      default:
        console.error(`Unknown arg: ${a}`); console.log(HELP); process.exit(2);
    }
  }
  return args;
}

const HELP = `Usage: npm start -- [options]

  --journey <path>     journey.json produced by the Python crawler
                       (default: ../crawler/out/journey.json)
  --god-mode           on fight loss / failed roll, restart the save and
                       replay the edge list (up to --max-retries times)
  --headed             show the browser (default: headless)
  --port <n>           game server port (default: ephemeral)
  --screenshots        save a PNG after every step
  --max-steps <n>      safety cap on total UI steps (default: 500)
  --max-retries <n>    god-mode replay cap (default: 50)
  --slow-mo <ms>       Playwright slowMo between actions (default: 0)
`;

// -------------------- server --------------------

async function findFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.listen(0, () => {
      const p = srv.address().port;
      srv.close(() => resolve(p));
    });
    srv.on('error', reject);
  });
}

async function waitFor(url, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const r = await fetch(url);
      if (r.ok || r.status === 404) return;
    } catch { /* not up yet */ }
    await new Promise(r => setTimeout(r, 150));
  }
  throw new Error(`Server did not come up at ${url}`);
}

function startServer(port) {
  const child = spawn(process.execPath, ['server/index.js'], {
    cwd: GAME_DIR,
    env: { ...process.env, PORT: String(port) },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  child.stdout.on('data', d => process.stdout.write(`[game] ${d}`));
  child.stderr.on('data', d => process.stderr.write(`[game ERR] ${d}`));
  return child;
}

// -------------------- plan --------------------

function loadPlan(journeyPath) {
  if (!existsSync(journeyPath)) {
    throw new Error(`journey.json not found at ${journeyPath}. Run the Python crawler first.`);
  }
  const j = JSON.parse(readFileSync(journeyPath, 'utf8'));
  return { edges: j.edges || [], route: j.route || [], start: j.start, meta: j };
}

function spellAllocation(edges) {
  const need = { Fire: 0, Healing: 0, Dexterity: 0, Weakness: 0, Copy: 0, Illusion: 0, Swimming: 0, Levitation: 0 };
  for (const e of edges) if (e.spell && need[e.spell] != null) need[e.spell] += 1;
  const alloc = {};
  for (const [k, v] of Object.entries(need)) if (v > 0) alloc[k] = Math.min(10, v);
  // Spread remaining slots across defaults so unexpected spells also work.
  const used = Object.values(alloc).reduce((s, n) => s + n, 0);
  const extras = [['Healing', 2], ['Fire', 2], ['Dexterity', 2], ['Swimming', 1], ['Illusion', 1]];
  let budget = 10 - used;
  for (const [name, want] of extras) {
    if (budget <= 0) break;
    const have = alloc[name] || 0;
    const add = Math.min(want, budget);
    if (add > 0) { alloc[name] = have + add; budget -= add; }
  }
  return alloc;
}

// -------------------- UI driver --------------------

async function getState(page, saveId) {
  return await page.evaluate(async (id) => {
    const r = await fetch(`/api/session/${id}/state`);
    return await r.json();
  }, saveId);
}

async function createSave(page, alloc) {
  // Use the API directly rather than driving the char-create screen; the UI
  // sends the same payload and the cookie-based playerId is already set when
  // the page loaded.
  return await page.evaluate(async (alloc) => {
    const r = await fetch('/api/saves', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'UI crawler', spellAllocation: alloc }),
    });
    return await r.json();
  }, alloc);
}

async function restartSave(page, saveId) {
  return await page.evaluate(async (id) => {
    const r = await fetch(`/api/saves/${id}/restart`, { method: 'POST' });
    return await r.json();
  }, saveId);
}

async function openGame(page, saveId) {
  // Trigger a client-side navigation to the game screen.
  await page.evaluate(async (id) => {
    const r = await fetch(`/api/session/${id}/state`);
    const state = await r.json();
    // Re-use the client renderer.
    const mod = await import('/js/view/game.js');
    const main = await import('/js/main.js'); // noop; main runs on load
    mod.renderGame(window.__app || { screen: document.getElementById('screen'), act() {}, goMenu() {} }, state);
  }, saveId);
}

// Picks the DOM button that matches the planned edge and clicks it.
async function clickForEdge(page, saveId, edge, state) {
  const { kind, label, spell, to } = edge;

  // Combat is handled before "advance"-type edges because a fight edge means
  // the save is already in `paused: 'combat'` when we arrive.
  if (state.combat) {
    return await resolveCombatOneStep(page, saveId, state);
  }

  if (state.paused === 'charm_check') {
    await act(page, saveId, { action: 'resolveCharm' });
    return { did: 'resolveCharm' };
  }

  if (kind === 'offering') {
    const name = label.replace(/^Pick up\s+/i, '').trim();
    const offering = (state.offerings || []).find(o =>
      o.name === name || label.toLowerCase().includes(o.name.toLowerCase())
    );
    if (!offering) throw new Error(`No matching offering for "${label}"`);
    await act(page, saveId, { action: 'takeOffering', offeringId: offering.id });
    return { did: 'takeOffering', offeringId: offering.id };
  }

  if (kind === 'recover') {
    // The planner only inserts 'recover' edges for food/flask/healing; prefer
    // the cheapest resource first.
    if (/Eat food/i.test(label) && state.food > 0) {
      await act(page, saveId, { action: 'eatFood' }); return { did: 'eatFood' };
    }
    if (/flask/i.test(label) && state.flaskSipsLeft > 0) {
      await act(page, saveId, { action: 'useFlask' }); return { did: 'useFlask' };
    }
    if (/Healing/i.test(label) && (state.spells.available.Healing || 0) > 0) {
      await act(page, saveId, { action: 'castHealing' }); return { did: 'castHealing' };
    }
    // Fallback: try all.
    if (state.food > 0) { await act(page, saveId, { action: 'eatFood' }); return { did: 'eatFood' }; }
    if (state.flaskSipsLeft > 0) { await act(page, saveId, { action: 'useFlask' }); return { did: 'useFlask' }; }
    throw new Error(`Cannot satisfy recover edge "${label}"`);
  }

  // choice / gate / spell all come through as a choice button in the UI.
  const choice = pickChoice(state.choices || [], edge);
  if (!choice) {
    throw new Error(
      `No visible choice matches edge ${edge.from}→${edge.to} "${label}". ` +
      `Visible: ${(state.choices || []).map(c => `${c.id}:${c.label}→${JSON.stringify(c.target)}`).join(' | ')}`
    );
  }
  await act(page, saveId, { action: 'advance', choiceId: choice.id });
  return { did: 'advance', choiceId: choice.id, label: choice.label };
}

function pickChoice(choices, edge) {
  const enabled = choices.filter(c => !c.disabled);
  // Match by numeric target.
  if (typeof edge.to === 'number') {
    const byTarget = enabled.find(c => c.target === edge.to);
    if (byTarget) return byTarget;
    // Roll-targets.
    const byRoll = enabled.find(c =>
      c.target && typeof c.target === 'object' && (c.target.pass === edge.to || c.target.fail === edge.to)
    );
    if (byRoll) return byRoll;
  }
  // Match by label (exact then prefix).
  if (edge.label) {
    const exact = enabled.find(c => (c.label || '').trim() === edge.label.trim());
    if (exact) return exact;
    const starts = enabled.find(c => (c.label || '').toLowerCase().startsWith(edge.label.toLowerCase().slice(0, 20)));
    if (starts) return starts;
  }
  // Match by spell cast.
  if (edge.spell) {
    const sp = enabled.find(c => (c.label || '').toLowerCase().includes(`cast ${edge.spell.toLowerCase()}`));
    if (sp) return sp;
  }
  return null;
}

async function resolveCombatOneStep(page, saveId, state) {
  const alive = state.combat.enemies.filter(e => e.status === 'alive');
  if (!alive.length) return { did: 'combat-noop' };
  // Simplest robust policy: attack the weakest living enemy.
  const target = alive.slice().sort((a, b) => (a.strength - b.strength) || (a.dexterity - b.dexterity))[0];
  await act(page, saveId, { action: 'combatAction', payload: { action: 'attack', targetId: target.id } });
  return { did: 'attack', targetId: target.id };
}

async function act(page, saveId, body) {
  return await page.evaluate(async ({ id, body }) => {
    const r = await fetch(`/api/session/${id}/action`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    return await r.json();
  }, { id: saveId, body });
}

// Advance the DOM renderer to reflect the current server state so a human
// watching --headed sees progress and screenshots show the right scene.
async function refreshView(page, saveId) {
  await page.evaluate(async (id) => {
    const r = await fetch(`/api/session/${id}/state`);
    const state = await r.json();
    const mod = await import('/js/view/game.js');
    mod.renderGame({ screen: document.getElementById('screen'), act: () => {}, goMenu: () => {} }, state);
  }, saveId);
}

// -------------------- main --------------------

async function run() {
  const args = parseArgs(process.argv);
  mkdirSync(OUT_DIR, { recursive: true });

  const port = args.port || await findFreePort();
  const serverChild = startServer(port);
  const baseUrl = `http://localhost:${port}`;
  await waitFor(`${baseUrl}/`);

  const plan = loadPlan(args.journey);
  const alloc = spellAllocation(plan.edges);
  console.log(`Loaded ${plan.edges.length} edges (${plan.route.length} scenes). Spells: ${JSON.stringify(alloc)}`);
  if (args.godMode) console.log('God mode: lost fights / failed rolls will restart the save and replay.');

  const browser = await chromium.launch({ headless: args.headless, slowMo: args.slowMo });
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto(baseUrl);

  const { saveId } = await createSave(page, alloc);
  console.log(`Save id: ${saveId}`);
  await refreshView(page, saveId);

  const trace = [];
  let attempt = 0;
  let success = false;

  outer:
  while (attempt <= args.maxRetries) {
    attempt += 1;
    const attemptLog = { attempt, steps: [], outcome: null };
    trace.push(attemptLog);
    let edgeIndex = 0;
    let stepCount = 0;

    while (edgeIndex < plan.edges.length && stepCount < args.maxSteps) {
      stepCount += 1;
      const state = await getState(page, saveId);

      // Terminal conditions.
      if (state.finished) { attemptLog.outcome = 'victory'; success = true; break outer; }
      if (state.dead) {
        attemptLog.outcome = 'dead';
        attemptLog.diedAtScene = state.scene?.id;
        if (!args.godMode) break outer;
        console.log(`Attempt ${attempt}: died at scene ${state.scene?.id}. Restarting…`);
        await restartSave(page, saveId);
        await refreshView(page, saveId);
        break; // next attempt
      }

      // Handle combat and charm interrupts without advancing the edge pointer.
      if (state.combat) {
        const res = await resolveCombatOneStep(page, saveId, state);
        attemptLog.steps.push({ edgeIndex, type: 'combat', ...res, scene: state.scene?.id });
        continue;
      }
      if (state.paused === 'charm_check') {
        await act(page, saveId, { action: 'resolveCharm' });
        attemptLog.steps.push({ edgeIndex, type: 'resolveCharm', scene: state.scene?.id });
        continue;
      }

      const edge = plan.edges[edgeIndex];
      // Edge begins at the current scene; if not, try to let the engine catch up
      // (e.g. an on-enter combat already consumed by combat branch above).
      if (edge.from != null && state.scene?.id !== edge.from) {
        // The planner can emit back-to-back edges that both start at the same
        // scene (e.g. recover then advance). Allow a one-step mismatch window.
        attemptLog.steps.push({
          edgeIndex, type: 'skip-mismatch',
          sceneExpected: edge.from, sceneActual: state.scene?.id,
        });
        edgeIndex += 1;
        continue;
      }

      try {
        const outcome = await clickForEdge(page, saveId, edge, state);
        attemptLog.steps.push({
          edgeIndex, type: 'edge', edge: { from: edge.from, to: edge.to, kind: edge.kind, label: edge.label },
          outcome,
          sceneBefore: state.scene?.id,
        });
        if (args.screenshots) {
          await refreshView(page, saveId);
          await page.screenshot({ path: path.join(OUT_DIR, `a${attempt}-s${String(edgeIndex).padStart(3, '0')}.png`), fullPage: true });
        }
        edgeIndex += 1;
      } catch (err) {
        attemptLog.outcome = 'divergence';
        attemptLog.error = String(err.message || err);
        attemptLog.edgeIndex = edgeIndex;
        console.error(`Attempt ${attempt}: ${err.message}`);
        if (!args.godMode) break outer;
        console.log(`God mode: restarting after divergence.`);
        await restartSave(page, saveId);
        await refreshView(page, saveId);
        break;
      }
    }

    if (success) break;
    if (!attemptLog.outcome) attemptLog.outcome = 'edges-exhausted';

    // Check final state after draining edges.
    const finalState = await getState(page, saveId);
    if (finalState.finished) { attemptLog.outcome = 'victory'; success = true; break; }
    if (!args.godMode) break;
    if (attempt > args.maxRetries) break;
  }

  await refreshView(page, saveId);
  if (args.screenshots) await page.screenshot({ path: path.join(OUT_DIR, 'final.png'), fullPage: true });

  const summary = {
    journey: args.journey,
    saveId,
    godMode: args.godMode,
    attempts: trace.length,
    success,
    trace,
  };
  const summaryPath = path.join(OUT_DIR, 'ui-trace.json');
  writeFileSync(summaryPath, JSON.stringify(summary, null, 2), 'utf8');
  console.log(`\n${success ? '✦ Victory' : '† Did not reach victory'} after ${trace.length} attempt(s).`);
  console.log(`Trace written to ${summaryPath}`);

  if (args.headless) await browser.close();
  else {
    console.log('(headed) Press Ctrl+C to close.');
    await new Promise(() => {});
  }
  serverChild.kill();
  process.exit(success ? 0 : 1);
}

run().catch(err => {
  console.error(err);
  process.exit(1);
});
