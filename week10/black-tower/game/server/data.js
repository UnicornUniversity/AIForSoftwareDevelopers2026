import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..', '..');

function readJson(file) {
  return JSON.parse(fs.readFileSync(path.join(ROOT, file), 'utf-8'));
}

const scenesList = readJson('scenes.json');
const entities = readJson('entities.json');

const scenesById = new Map();
for (const sc of scenesList) scenesById.set(sc.id, sc);

let sceneArt = {};
const sceneArtPath = path.join(__dirname, '..', 'scene-art.json');
if (fs.existsSync(sceneArtPath)) {
  try { sceneArt = JSON.parse(fs.readFileSync(sceneArtPath, 'utf-8')); } catch {}
}

export function getScene(id) {
  return scenesById.get(Number(id));
}

export function allScenes() { return scenesList; }
export function getEntities() { return entities; }
export function getSceneArt(id) {
  return sceneArt[String(id)] || sceneArt[id] || null;
}

export function itemCatalog() { return entities.items || {}; }
