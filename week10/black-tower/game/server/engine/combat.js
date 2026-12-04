import { d6, roll2d6 } from './rolls.js';
import { consumeSpell, hasSpell, appendLog } from './save.js';
import { DEFAULT_ENEMY_WOUND, SWORD_WOUND } from './constants.js';

const COMBAT_SPELLS = new Set(['Dexterity', 'Weakness', 'Copy']);

export function startCombat(save, enemies, { availableSpells } = {}) {
  // Materialize enemies with stable ids and alive status.
  const now = enemies.map((e, i) => ({
    id: `e${i + 1}`,
    name: e.name,
    dexterity: e.dexterity,
    strength: e.strength,
    maxStrength: e.strength,
    loyalty: e.loyalty ?? null,
    initialLoyalty: e.loyalty ?? null,
    wound_dmg: e.wound_dmg ?? DEFAULT_ENEMY_WOUND,
    status: 'alive',
  }));

  save.combat = {
    round: 0,
    enemies: now,
    available_combat_spells: availableSpells
      ? availableSpells.filter((s) => COMBAT_SPELLS.has(s) || s === 'Fire')
      : ['Dexterity', 'Weakness', 'Copy'],
    modifiers: {
      player_dex_bonus: 0,
      enemy_dex_malus_by_id: {},
      copies: {},
      consecutive_parries_by_id: {},
    },
    lastRoll: null,
    transcript: [],
    pendingSurrender: null,
    outcome: null,
  };
  save.paused = 'combat';
  appendLog(save, `Combat begins: ${now.map((e) => e.name).join(', ')}.`);
}

function alive(c) { return c.enemies.filter((e) => e.status === 'alive'); }

function pushT(c, line) { c.transcript.push(line); if (c.transcript.length > 200) c.transcript.shift(); }

export function combatRound(save, intent, rng = Math.random) {
  const c = save.combat;
  if (!c) throw new Error('No active combat');

  // Handle out-of-order spell actions (do not advance a round, just apply the effect).
  if (intent.action === 'cast') {
    const spell = intent.spell;
    if (!hasSpell(save, spell)) return { error: `No ${spell} spell available` };
    if (!c.available_combat_spells.includes(spell)) return { error: `${spell} not available here` };

    if (spell === 'Dexterity') {
      consumeSpell(save, spell);
      c.modifiers.player_dex_bonus += 2;
      pushT(c, `You cast Dexterity: +2 to your DEXTERITY for this fight.`);
    } else if (spell === 'Weakness') {
      if (!intent.targetId) return { error: 'Weakness needs a target' };
      consumeSpell(save, spell);
      c.modifiers.enemy_dex_malus_by_id[intent.targetId] =
        (c.modifiers.enemy_dex_malus_by_id[intent.targetId] || 0) + 2;
      pushT(c, `You cast Weakness on ${enemyName(c, intent.targetId)}: -2 to its STRIKE POWER.`);
    } else if (spell === 'Copy') {
      if (!intent.targetId) return { error: 'Copy needs a target' };
      const e = c.enemies.find((x) => x.id === intent.targetId);
      if (!e || e.status !== 'alive') return { error: 'Target not available' };
      consumeSpell(save, spell);
      c.modifiers.copies[intent.targetId] = { strength: e.strength, dexterity: e.dexterity };
      pushT(c, `A Copy of ${e.name} springs up and attacks it.`);
    } else {
      return { error: `${spell} is not a combat spell` };
    }
    return { ok: true };
  }

  if (intent.action === 'surrender') {
    save.combat.outcome = { outcome: 'lost' };
    appendLog(save, 'You surrender. The adventure ends.');
    save.dead = true;
    save.paused = 'dead';
    return { ok: true };
  }

  if (intent.action !== 'attack') return { error: `Unknown combat action: ${intent.action}` };
  const target = c.enemies.find((e) => e.id === intent.targetId && e.status === 'alive');
  if (!target) return { error: 'Invalid target' };

  c.round += 1;
  const playerDex = save.stats.DEXTERITY + c.modifiers.player_dex_bonus;
  const playerRoll = d6(rng);
  const playerSP = playerRoll * 2 + playerDex;

  // Resolve copies first — each copy fights its enemy before the enemy acts.
  for (const [eid, copy] of Object.entries(c.modifiers.copies)) {
    const en = c.enemies.find((x) => x.id === eid && x.status === 'alive');
    if (!en || !copy) continue;
    const copyRoll = d6(rng);
    const enRoll = d6(rng);
    const copySP = copyRoll * 2 + copy.dexterity;
    const enSP = enRoll * 2 + (en.dexterity - (c.modifiers.enemy_dex_malus_by_id[eid] || 0));
    if (copySP > enSP) {
      copy.enemySP = enSP; // ignored
      en.strength -= SWORD_WOUND;
      pushT(c, `Copy of ${en.name} wounds it (${en.strength} STR left).`);
      if (en.strength <= 0) { en.status = 'dead'; pushT(c, `${en.name} is slain by its Copy.`); c.modifiers.copies[eid] = null; }
    } else if (enSP > copySP) {
      copy.strength -= DEFAULT_ENEMY_WOUND;
      pushT(c, `${en.name} wounds its Copy (${copy.strength} STR left).`);
      if (copy.strength <= 0) { c.modifiers.copies[eid] = null; pushT(c, `The Copy dissolves.`); }
    } else {
      pushT(c, `Copy and ${en.name} parry.`);
    }
  }

  // Enemies roll.
  const enemyRolls = [];
  for (const en of alive(c)) {
    if (c.modifiers.copies[en.id]) continue; // busy with copy
    const r = d6(rng);
    const eDex = en.dexterity - (c.modifiers.enemy_dex_malus_by_id[en.id] || 0);
    enemyRolls.push({ en, roll: r, sp: r * 2 + eDex });
  }

  let playerWoundedBy = null;
  let targetHit = false;
  // Compare with target: who wounds whom?
  const targetRow = enemyRolls.find((x) => x.en.id === target.id);
  if (targetRow) {
    if (playerSP > targetRow.sp) {
      targetHit = true;
      target.strength -= SWORD_WOUND;
      pushT(c, `You wound ${target.name} (${target.strength} STR left).`);
      if (target.loyalty != null) {
        target.loyalty -= 2;
        pushT(c, `${target.name}'s LOYALTY drops to ${target.loyalty}.`);
      }
      // Reset parry counter for this target.
      c.modifiers.consecutive_parries_by_id[target.id] = 0;
    } else if (playerSP < targetRow.sp) {
      playerWoundedBy = targetRow.en;
      pushT(c, `${target.name} wounds you.`);
      c.modifiers.consecutive_parries_by_id[target.id] = 0;
    } else {
      // Parry
      c.modifiers.consecutive_parries_by_id[target.id] =
        (c.modifiers.consecutive_parries_by_id[target.id] || 0) + 1;
      pushT(c, `You parry ${target.name}.`);
      if (c.modifiers.consecutive_parries_by_id[target.id] >= 2 && target.loyalty != null) {
        target.loyalty -= 1;
        c.modifiers.consecutive_parries_by_id[target.id] = 0;
        pushT(c, `${target.name}'s resolve wavers; LOYALTY ${target.loyalty}.`);
      }
    }
  }

  // Other enemies — they only wound the player if their SP > player SP.
  for (const row of enemyRolls) {
    if (row.en.id === target.id) continue;
    if (row.sp > playerSP) {
      playerWoundedBy = row.en;
      pushT(c, `${row.en.name} also wounds you.`);
    }
  }

  // Apply wounds to player.
  if (playerWoundedBy) {
    const extraFromLoyalty = (playerWoundedBy.loyalty != null && playerWoundedBy.loyalty > 18) ? 1 : 0;
    const dmg = (playerWoundedBy.wound_dmg ?? DEFAULT_ENEMY_WOUND) + extraFromLoyalty;
    save.stats.STRENGTH -= dmg;
    pushT(c, `You lose ${dmg} STRENGTH (${save.stats.STRENGTH} left).`);
    // LOYALTY of the wounder rises.
    if (playerWoundedBy.loyalty != null) {
      playerWoundedBy.loyalty += 1;
      pushT(c, `${playerWoundedBy.name}'s LOYALTY rises to ${playerWoundedBy.loyalty}.`);
    }
  }

  // Kill check.
  for (const en of c.enemies) {
    if (en.status === 'alive' && en.strength <= 0) {
      en.status = 'dead';
      pushT(c, `${en.name} falls.`);
    }
  }
  // LOYALTY surrender/flee check.
  for (const en of alive(c)) {
    if (en.loyalty != null && en.loyalty <= 3) {
      en.status = 'fled';
      pushT(c, `${en.name} flees (LOYALTY ${en.loyalty}).`);
    }
  }

  c.lastRoll = { playerRoll, playerSP, enemies: enemyRolls.map((r) => ({ id: r.en.id, roll: r.roll, sp: r.sp })) };

  if (save.stats.STRENGTH <= 0) {
    save.dead = true;
    save.paused = 'dead';
    c.outcome = { outcome: 'lost' };
    appendLog(save, 'You have fallen.');
    return { ok: true };
  }

  const remaining = alive(c);
  if (remaining.length === 0) {
    const anyFled = c.enemies.some((e) => e.status === 'fled');
    const anyDead = c.enemies.some((e) => e.status === 'dead');
    const key = anyFled && !anyDead ? 'all-fled' : (anyFled ? 'partial' : 'all-killed');
    c.outcome = { outcome: 'won', combatOutcomeKey: key };
    appendLog(save, 'Victory!');
    save.paused = null;
    save.combat = null;
    return { ok: true, combatResolved: true };
  }
  return { ok: true };
}

function enemyName(c, id) {
  const e = c.enemies.find((x) => x.id === id);
  return e ? e.name : id;
}

export function canFleeCombat() { return false; } // not supported in V1
