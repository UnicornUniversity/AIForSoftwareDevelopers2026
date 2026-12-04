import { getScene, getSceneArt } from '../data.js';
import { applyOnEnter } from './onEnter.js';
import { filterChoices, applyConsumes, logChoice, evaluateRequires } from './choices.js';
import { visibleOfferings, takeOffering } from './offerings.js';
import { offerArmsTriggers, armTrigger, applicableArmedTriggers, consumeTrigger } from './armsTriggers.js';
import { combatRound } from './combat.js';
import { testLuck, testCharm } from './rolls.js';
import { appendLog, spellsAvailable, hasSpell, consumeSpell } from './save.js';
import { FLASK_RESTORE, FOOD_RESTORE, HEALING_SPELL_RESTORE } from './constants.js';

// Mounts a scene: run on_enter, charm_checks, etc. Called whenever we land on a new scene.
export function enterScene(save, sceneId, rng = Math.random) {
  save.sceneId = sceneId;
  save.sceneState = { onEnterApplied: false, offeringsTakenIds: [], armedThisScene: [] };
  save.pendingCharmCheck = null;
  save.lastCombatOutcome = null;
  if (!save.enteredScenes.includes(sceneId)) save.enteredScenes.push(sceneId);

  const scene = getScene(sceneId);
  if (!scene) {
    save.dead = true;
    save.paused = 'dead';
    appendLog(save, `(Error: scene ${sceneId} not found.)`);
    return;
  }

  // Check victory/game-over outcomes.
  if (scene.outcome === 'victory') {
    save.finished = true;
    save.finishedOutcome = 'victory';
    save.paused = 'finished';
    appendLog(save, '✦ You have won. ✦');
    return;
  }
  if (scene.outcome === 'game_over') {
    save.dead = true;
    save.paused = 'dead';
    appendLog(save, 'Your journey ends here.');
    return;
  }

  const res = applyOnEnter(save, scene);
  if (res.paused === 'combat' || res.paused === 'dead' || res.paused === 'finished') return;

  // If the scene has a charm_check and no on_enter combat, present it as a pending choice menu.
  if ((scene.charm_checks || []).length) {
    save.pendingCharmCheck = scene.charm_checks[0];
    save.paused = 'charm_check';
    return;
  }
  save.paused = null;
}

// Resolve the final target of a choice (int or roll).
function resolveTarget(save, choice, rng) {
  const t = choice.target;
  if (typeof t === 'number') return { target: t };
  if (t && t.kind === 'roll') {
    if (t.type === 'luck') {
      const r = testLuck(save, rng);
      appendLog(save, `Luck test: rolled ${r.roll} — ${r.lucky ? 'lucky' : 'out of luck'}.`);
      return { target: r.lucky ? t.pass : t.fail, rollEvent: { kind: 'luck', ...r } };
    }
    if (t.type === 'charm') {
      const r = testCharm(save, rng);
      appendLog(save, `CHARM test: rolled ${r.roll} vs CHARM ${r.charm} — ${r.pass ? 'pass' : 'fail'}.`);
      return { target: r.pass ? t.pass : t.fail, rollEvent: { kind: 'charm', ...r } };
    }
  }
  return { target: null };
}

export function handleAction(save, action, rng = Math.random) {
  if (save.dead) return { error: 'You are dead. Start a new save.' };
  if (save.finished) return { error: 'The game is already over.' };

  const scene = getScene(save.sceneId);

  switch (action.action) {
    case 'advance': {
      if (save.paused === 'combat') return { error: 'Resolve combat first.' };
      if (save.paused === 'offerings' || save.paused === 'arms_triggers') save.paused = null;
      const choice = (scene.choices || []).find((c) => c.id === action.choiceId);
      if (!choice) return { error: 'Unknown choice' };
      const chk = evaluateRequires(save, choice.requires);
      if (!chk.ok) return { error: chk.reason };

      logChoice(save, choice);
      applyConsumes(save, choice.consumes);

      const { target, rollEvent } = resolveTarget(save, choice, rng);
      if (!target) return { error: 'Choice has no resolvable target.' };

      let finalTarget = target;
      // Apply an armed trigger if requested with the choice.
      if (action.applyTriggerIndex != null) {
        const t = consumeTrigger(save, action.applyTriggerIndex);
        if (t) {
          finalTarget = target + t.delta;
          appendLog(save, `You apply "${t.hint.slice(0, 80)}…" (+${t.delta}) → ${finalTarget}.`);
        }
      }
      enterScene(save, finalTarget, rng);
      return { ok: true, rollEvent };
    }
    case 'resolveCharm': {
      if (save.paused !== 'charm_check') return { error: 'No pending CHARM check.' };
      const cc = save.pendingCharmCheck;
      const r = testCharm(save, rng);
      appendLog(save, `CHARM test: rolled ${r.roll} vs ${r.charm} — ${r.pass ? 'pass' : 'fail'}.`);
      save.pendingCharmCheck = null;
      enterScene(save, r.pass ? cc.pass : cc.fail, rng);
      return { ok: true, rollEvent: { kind: 'charm', ...r } };
    }
    case 'takeOffering': {
      return takeOffering(save, scene, action.offeringId);
    }
    case 'armTrigger': {
      return armTrigger(save, scene, action.triggerId);
    }
    case 'combatAction': {
      if (!save.combat) return { error: 'No combat in progress.' };
      const result = combatRound(save, action.payload || {}, rng);
      if (save.combat === null && result.combatResolved) {
        save.lastCombatOutcome = { outcome: 'won' };
      }
      return result;
    }
    case 'useFlask': {
      if (save.combat) return { error: 'Not during combat.' };
      if (save.flaskSipsLeft <= 0) return { error: 'Flask is empty.' };
      save.flaskSipsLeft -= 1;
      save.stats.STRENGTH = Math.min(save.stats.STRENGTH_INITIAL, save.stats.STRENGTH + FLASK_RESTORE);
      appendLog(save, `You sip from the flask (+${FLASK_RESTORE} STRENGTH, now ${save.stats.STRENGTH}).`);
      return { ok: true };
    }
    case 'eatFood': {
      if (save.combat) return { error: 'Not during combat.' };
      if (save.food <= 0) return { error: 'No food.' };
      save.food -= 1;
      save.stats.STRENGTH = Math.min(save.stats.STRENGTH_INITIAL, save.stats.STRENGTH + FOOD_RESTORE);
      appendLog(save, `You eat (+${FOOD_RESTORE} STRENGTH, now ${save.stats.STRENGTH}).`);
      return { ok: true };
    }
    case 'castHealing': {
      if (save.combat) return { error: 'Not during combat.' };
      if (!hasSpell(save, 'Healing')) return { error: 'No Healing spell left.' };
      consumeSpell(save, 'Healing');
      save.stats.STRENGTH = Math.min(save.stats.STRENGTH_INITIAL, save.stats.STRENGTH + HEALING_SPELL_RESTORE);
      appendLog(save, `You cast Healing (+${HEALING_SPELL_RESTORE} STRENGTH, now ${save.stats.STRENGTH}).`);
      return { ok: true };
    }
    case 'setFastCombat': {
      save.fastCombat = !!action.value;
      return { ok: true };
    }
    default:
      return { error: `Unknown action: ${action.action}` };
  }
}

export function viewModel(save) {
  const scene = getScene(save.sceneId) || null;
  const vm = {
    saveId: save.saveId,
    name: save.name,
    paused: save.paused,
    dead: save.dead,
    finished: save.finished,
    finishedOutcome: save.finishedOutcome,
    stats: save.stats,
    luckSquares: save.luckSquares,
    gold: save.gold,
    food: save.food,
    flaskSipsLeft: save.flaskSipsLeft,
    inventory: save.inventory,
    spells: {
      allocated: save.spells.allocated,
      used: save.spells.used,
      available: spellsAvailable(save),
    },
    armedTriggers: applicableArmedTriggers(save),
    combat: save.combat,
    log: save.log.slice(-50),
    fastCombat: save.fastCombat,
    scene: scene && {
      id: scene.id,
      text: scene.text,
      outcome: scene.outcome,
      art: getSceneArt(scene.id),
    },
    offerings: scene ? visibleOfferings(save, scene) : [],
    armsOffered: scene ? offerArmsTriggers(save, scene) : [],
    choices: scene ? filterChoices(save, scene) : [],
    pendingCharmCheck: save.pendingCharmCheck,
  };
  return vm;
}
