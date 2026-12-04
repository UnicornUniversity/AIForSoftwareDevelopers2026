// Maps raw game IDs to the generated art files in public/assets/.
//
// Keep in sync with _normalize_filename() in art-generator/generate.py:
// whitespace -> underscore, hyphens -> underscore for sprite categories,
// case is folded per category, and everything except [A-Za-z0-9_-] is dropped
// (so "dragon’s claw" becomes "dragons_claw").

export function assetStem(raw, { upper = false, hyphen = 'underscore' } = {}) {
  let s = String(raw ?? '').trim().replace(/\s+/g, '_');
  if (hyphen === 'underscore') s = s.replace(/-/g, '_');
  s = upper ? s.toUpperCase() : s.toLowerCase();
  return s.replace(/[^A-Za-z0-9_-]/g, '');
}

export const backdropArt = id => `/assets/backdrops/${assetStem(id, { hyphen: 'keep' })}.png`;
export const enemyArt    = name => `/assets/enemies/${assetStem(name, { upper: true })}.png`;
export const itemArt     = name => `/assets/items/${assetStem(name)}.png`;
export const spellArt    = name => `/assets/spells/${assetStem(name)}.png`;
export const portraitArt = id => `/assets/portraits/${assetStem(id, { hyphen: 'keep' })}.png`;
export const uiArt       = name => `/assets/ui/${name}.png`;
export const uiDerived   = name => `/assets/ui/_derived/${name}.png`;
