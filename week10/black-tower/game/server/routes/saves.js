import { Router } from 'express';
import { createSave } from '../engine/save.js';
import { enterScene } from '../engine/index.js';
import { listSaves, loadSave, writeSave, deleteSave } from '../saveStore.js';
import { START_SCENE, SPELL_SLOT_TOTAL } from '../engine/constants.js';

const router = Router();

router.get('/', (req, res) => {
  res.json({ saves: listSaves(req.playerId) });
});

router.post('/', (req, res) => {
  const { name, spellAllocation } = req.body || {};
  // Validate allocation totals <= 10.
  let total = 0;
  for (const v of Object.values(spellAllocation || {})) total += Math.max(0, Math.floor(v || 0));
  if (total > SPELL_SLOT_TOTAL) return res.status(400).json({ error: `Max ${SPELL_SLOT_TOTAL} spell slots.` });

  const save = createSave({ playerId: req.playerId, name, spellAllocation });
  enterScene(save, START_SCENE);
  writeSave(save);
  res.json({ saveId: save.saveId, initialStatRoll: save.initialStatRoll });
});

router.delete('/:id', (req, res) => {
  const save = loadSave(req.params.id);
  if (!save || save.playerId !== req.playerId) return res.status(404).json({ error: 'Not found' });
  deleteSave(req.params.id);
  res.json({ ok: true });
});

router.post('/:id/restart', (req, res) => {
  const old = loadSave(req.params.id);
  if (!old || old.playerId !== req.playerId) return res.status(404).json({ error: 'Not found' });
  const save = createSave({
    playerId: req.playerId,
    name: old.name,
    spellAllocation: old.spells.allocated,
  });
  save.saveId = old.saveId;
  enterScene(save, START_SCENE);
  writeSave(save);
  res.json({ saveId: save.saveId });
});

export default router;
