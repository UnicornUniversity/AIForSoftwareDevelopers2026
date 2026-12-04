import { randomUUID } from 'node:crypto';
import {
  STAT_TABLE, STARTING_GOLD, STARTING_FOOD, FLASK_SIPS,
  SPELL_NAMES, START_SCENE
} from './constants.js';
import { roll2d6, initialLuckSquares } from './rolls.js';

export function createSave({ playerId, name, spellAllocation, rng }) {
  const stat = roll2d6(rng);
  const row = STAT_TABLE[stat.sum];
  const stats = {
    DEXTERITY: row.DEXTERITY, STRENGTH: row.STRENGTH, CHARM: row.CHARM,
    DEXTERITY_INITIAL: row.DEXTERITY, STRENGTH_INITIAL: row.STRENGTH, CHARM_INITIAL: row.CHARM,
  };
  // allocated: { Fire: 2, Healing: 2, ... } totalling 10
  const allocated = normalizeAllocation(spellAllocation);
  const used = {};
  for (const n of Object.keys(allocated)) used[n] = 0;

  return {
    saveId: randomUUID(),
    playerId,
    name: name || 'New adventure',
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    sceneId: START_SCENE,
    paused: null,       // null, 'offerings', 'combat', 'charm_check', 'dead', 'finished'
    stats,
    luckSquares: initialLuckSquares(stat.a, stat.b),
    initialStatRoll: stat,
    gold: STARTING_GOLD,
    food: STARTING_FOOD,
    flaskSipsLeft: FLASK_SIPS,
    inventory: [],
    spells: { allocated, used },
    armedTriggers: [],
    combat: null,
    pendingCharmCheck: null,
    pendingCombatResolution: null, // array of alternative continuation choices after combat
    enteredScenes: [START_SCENE],
    log: [],
    dead: false,
    finished: false,
    finishedOutcome: null,
    fastCombat: false,
    // Scene progression:
    sceneState: {
      onEnterApplied: false,
      offeringsTakenIds: [],
      armedThisScene: [],
    },
  };
}

function normalizeAllocation(alloc) {
  const out = {};
  const src = alloc || {};
  let total = 0;
  for (const name of SPELL_NAMES) {
    const v = Math.max(0, Math.floor(src[name] || 0));
    if (v > 0) out[name] = v;
    total += v;
  }
  if (total === 0) {
    // Sensible default — balanced starter kit (sums to 10).
    return { Fire: 2, Healing: 2, Swimming: 1, Dexterity: 2, Weakness: 1, Copy: 1, Illusion: 1 };
  }
  return out;
}

export function appendLog(save, line) {
  save.log.push(line);
  if (save.log.length > 300) save.log = save.log.slice(-200);
}

export function spellsAvailable(save) {
  const out = {};
  for (const [name, qty] of Object.entries(save.spells.allocated)) {
    const used = save.spells.used[name] || 0;
    out[name] = Math.max(0, qty - used);
  }
  return out;
}

export function hasSpell(save, name) {
  return (spellsAvailable(save)[name] || 0) > 0;
}

export function consumeSpell(save, name) {
  save.spells.used[name] = (save.spells.used[name] || 0) + 1;
}

export function totalBackpackSlots(save) {
  // FOOD occupies a single backpack slot when food > 0.
  const foodSlot = save.food > 0 ? 1 : 0;
  return save.inventory.length + foodSlot;
}
