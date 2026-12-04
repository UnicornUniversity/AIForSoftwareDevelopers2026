import { appendLog } from './save.js';
import { evaluateRequires } from './choices.js';

export function offerArmsTriggers(save, scene) {
  const armedIds = new Set(save.sceneState.armedThisScene || []);
  return (scene.arms_triggers || []).map((t, i) => ({
    id: `t${i + 1}`,
    armed: armedIds.has(`t${i + 1}`),
    delta: t.delta,
    trigger_hint: t.trigger_hint,
    requires: t.requires || null,
  }));
}

export function armTrigger(save, scene, tid) {
  const list = offerArmsTriggers(save, scene);
  const t = list.find((x) => x.id === tid);
  if (!t) return { error: 'Unknown trigger' };
  if (t.armed) return { error: 'Already armed' };
  save.armedTriggers.push({
    sourceScene: scene.id,
    delta: t.delta,
    hint: t.trigger_hint,
    requires: t.requires,
  });
  save.sceneState.armedThisScene.push(tid);
  appendLog(save, `You note: "${t.trigger_hint}"`);
  return { ok: true };
}

export function applicableArmedTriggers(save) {
  // Only triggers whose requires{} are satisfied are offerable to apply.
  return save.armedTriggers.map((t, i) => {
    const check = evaluateRequires(save, t.requires);
    return { index: i, ...t, applicable: check.ok, blockedReason: check.ok ? null : check.reason };
  });
}

export function consumeTrigger(save, index) {
  if (!save.armedTriggers[index]) return null;
  const [t] = save.armedTriggers.splice(index, 1);
  return t;
}
