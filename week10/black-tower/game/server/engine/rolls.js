export function d6(rng = Math.random) {
  return 1 + Math.floor(rng() * 6);
}

export function roll2d6(rng) {
  const a = d6(rng), b = d6(rng);
  return { a, b, sum: a + b };
}

// Luck check — see game-rules.md "LUCK"
// luckSquares: array of 6 bools indexed 0..5 (square N = index N-1); true = still available.
export function testLuck(save, rng) {
  const n = d6(rng);
  const idx = n - 1;
  if (!save.luckSquares[idx]) {
    return { roll: n, lucky: false, squaresLeft: countLuck(save) };
  }
  save.luckSquares[idx] = false;
  return { roll: n, lucky: true, squaresLeft: countLuck(save) };
}

// Charm check — see game-rules.md "CHARM"
// Roll 2d6: result <= CHARM => pass, CHARM += 1 (cap 12 — further checks pointless above 12).
// Fail => CHARM -= 1 (floor 1 — further checks pointless below).
export function testCharm(save, rng) {
  const { sum } = roll2d6(rng);
  const charm = save.stats.CHARM;
  if (charm >= 12) return { roll: sum, pass: true, charm, autoPassed: true };
  if (charm <= 1)  return { roll: sum, pass: false, charm, autoFailed: true };
  const pass = sum <= charm;
  if (pass) save.stats.CHARM = Math.min(12, charm + 1);
  else      save.stats.CHARM = Math.max(1, charm - 1);
  return { roll: sum, pass, charm: save.stats.CHARM };
}

function countLuck(save) {
  return save.luckSquares.filter(Boolean).length;
}

// Initial luck squares — cross out 1 or 2 depending on 2d6 roll (same two dice as stat roll).
export function initialLuckSquares(a, b) {
  const squares = [true, true, true, true, true, true];
  squares[a - 1] = false;
  squares[b - 1] = false; // same index => still just one crossed out
  return squares;
}
