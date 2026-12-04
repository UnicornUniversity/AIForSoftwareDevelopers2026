import { appendLog } from './save.js';
import { startCombat } from './combat.js';

// Apply on_enter[] in order. Returns:
//   { paused: 'combat' } — further scene processing waits for combat resolution
//   { paused: null }     — scene can proceed
export function applyOnEnter(save, scene) {
  if (save.sceneState.onEnterApplied) return { paused: save.paused };
  save.sceneState.onEnterApplied = true;

  for (const step of scene.on_enter || []) {
    if (step.kind === 'stat_delta') {
      save.stats[step.stat] = (save.stats[step.stat] || 0) + step.delta;
      appendLog(save, `${step.stat} ${step.delta >= 0 ? '+' : ''}${step.delta}.`);
      if (step.stat === 'STRENGTH' && save.stats.STRENGTH <= 0) {
        save.dead = true;
        save.paused = 'dead';
        appendLog(save, 'You have died.');
        return { paused: 'dead' };
      }
    } else if (step.kind === 'combat') {
      startCombat(save, step.enemies, {
        availableSpells: step.available_combat_spells,
      });
      return { paused: 'combat' };
    }
  }
  return { paused: save.paused };
}
