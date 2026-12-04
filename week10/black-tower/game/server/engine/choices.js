import { hasSpell, consumeSpell, appendLog } from './save.js';

// Evaluate `requires` → { ok, reason? }
export function evaluateRequires(save, requires) {
  if (!requires) return { ok: true };
  if (requires.spell && !hasSpell(save, requires.spell)) {
    return { ok: false, reason: `needs ${requires.spell} spell` };
  }
  if (requires.combat_won) {
    const combatDone = !save.combat && save.lastCombatOutcome?.outcome === 'won';
    if (!combatDone) return { ok: false, reason: 'defeat enemies first' };
  }
  if (Array.isArray(requires.items_all)) {
    for (const name of requires.items_all) {
      if (!save.inventory.find((it) => it.id === name || it.name === name)) {
        return { ok: false, reason: `needs ${name}` };
      }
    }
  }
  if (requires.stat_min) {
    for (const [stat, min] of Object.entries(requires.stat_min)) {
      if ((save.stats[stat] ?? 0) < min) return { ok: false, reason: `needs ${stat} ≥ ${min}` };
    }
  }
  return { ok: true };
}

export function filterChoices(save, scene) {
  const out = [];
  for (const c of scene.choices || []) {
    const check = evaluateRequires(save, c.requires);
    out.push({
      ...c,
      disabled: !check.ok,
      disabledReason: check.ok ? null : check.reason,
    });
  }
  return out;
}

export function applyConsumes(save, consumes) {
  if (!consumes) return;
  if (consumes.spell) consumeSpell(save, consumes.spell);
  if (consumes.luck_square) {
    // Caller must have performed the luck test and crossed out the square already.
  }
  if (Array.isArray(consumes.items)) {
    for (const name of consumes.items) {
      const idx = save.inventory.findIndex((it) => it.id === name || it.name === name);
      if (idx >= 0) save.inventory.splice(idx, 1);
    }
  }
}

export function logChoice(save, choice) {
  appendLog(save, `→ "${choice.label}"`);
}
