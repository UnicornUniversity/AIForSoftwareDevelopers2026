import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SAVES_DIR = path.resolve(__dirname, '..', process.env.SAVES_DIR || 'saves');

if (!fs.existsSync(SAVES_DIR)) fs.mkdirSync(SAVES_DIR, { recursive: true });

export function listSaves(playerId) {
  const files = fs.readdirSync(SAVES_DIR).filter((f) => f.endsWith('.json'));
  const out = [];
  for (const f of files) {
    try {
      const s = JSON.parse(fs.readFileSync(path.join(SAVES_DIR, f), 'utf-8'));
      if (s.playerId === playerId) {
        out.push({
          saveId: s.saveId, name: s.name,
          sceneId: s.sceneId, dead: s.dead, finished: s.finished,
          createdAt: s.createdAt, updatedAt: s.updatedAt,
          strength: s.stats?.STRENGTH, gold: s.gold,
        });
      }
    } catch {}
  }
  out.sort((a, b) => (b.updatedAt || '').localeCompare(a.updatedAt || ''));
  return out;
}

export function loadSave(saveId) {
  const p = path.join(SAVES_DIR, `${saveId}.json`);
  if (!fs.existsSync(p)) return null;
  return JSON.parse(fs.readFileSync(p, 'utf-8'));
}

export function writeSave(save) {
  save.updatedAt = new Date().toISOString();
  const p = path.join(SAVES_DIR, `${save.saveId}.json`);
  fs.writeFileSync(p, JSON.stringify(save, null, 2));
}

export function deleteSave(saveId) {
  const p = path.join(SAVES_DIR, `${saveId}.json`);
  if (fs.existsSync(p)) fs.unlinkSync(p);
}
