import { Router } from 'express';
import { loadSave, writeSave } from '../saveStore.js';
import { handleAction, viewModel } from '../engine/index.js';

const router = Router();

function loadScoped(req, res) {
  const save = loadSave(req.params.id);
  if (!save || save.playerId !== req.playerId) {
    res.status(404).json({ error: 'Save not found' });
    return null;
  }
  return save;
}

router.get('/:id/state', (req, res) => {
  const save = loadScoped(req, res);
  if (!save) return;
  res.json(viewModel(save));
});

router.post('/:id/action', (req, res) => {
  const save = loadScoped(req, res);
  if (!save) return;
  const result = handleAction(save, req.body || {});
  writeSave(save);
  const state = viewModel(save);
  res.json({ ...result, state });
});

export default router;
