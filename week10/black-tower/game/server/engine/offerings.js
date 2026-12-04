import { appendLog, totalBackpackSlots } from './save.js';
import { BACKPACK_CAP } from './constants.js';

export function visibleOfferings(save, scene) {
  const taken = new Set(save.sceneState.offeringsTakenIds || []);
  return (scene.offerings || []).map((o, i) => ({
    id: `o${i + 1}`,
    taken: taken.has(`o${i + 1}`),
    ...o,
  }));
}

export function takeOffering(save, scene, offeringId) {
  const list = visibleOfferings(save, scene);
  const o = list.find((x) => x.id === offeringId);
  if (!o) return { error: 'Unknown offering' };
  if (o.taken) return { error: 'Already taken' };

  const cost = o.cost || 0;
  if (cost > save.gold) return { error: `Need ${cost} gold.` };

  if (o.kind === 'item') {
    if (totalBackpackSlots(save) >= BACKPACK_CAP) {
      return { error: 'Backpack full (7 slots).' };
    }
    save.gold -= cost;
    save.inventory.push({ id: o.name, name: o.name, modifier: o.modifier ?? null });
    appendLog(save, `You take the ${o.name}.`);
  } else if (o.kind === 'food') {
    save.gold -= cost;
    save.food += 1;
    appendLog(save, `You acquire food (${o.name}).`);
    if (o.stat_delta) {
      for (const [stat, delta] of Object.entries(o.stat_delta)) {
        save.stats[stat] = (save.stats[stat] || 0) + delta;
        appendLog(save, `${stat} ${delta >= 0 ? '+' : ''}${delta}.`);
      }
    }
  } else {
    return { error: `Unknown offering kind: ${o.kind}` };
  }
  save.sceneState.offeringsTakenIds.push(offeringId);
  return { ok: true };
}
