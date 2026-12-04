// Starting-stats table — see game-rules.md "HOW DO YOU DETERMINE..." (2d6 sum).
export const STAT_TABLE = {
  2:  { DEXTERITY: 8,  STRENGTH: 22, CHARM: 8 },
  3:  { DEXTERITY: 10, STRENGTH: 20, CHARM: 6 },
  4:  { DEXTERITY: 12, STRENGTH: 16, CHARM: 5 },
  5:  { DEXTERITY: 9,  STRENGTH: 18, CHARM: 8 },
  6:  { DEXTERITY: 11, STRENGTH: 20, CHARM: 6 },
  7:  { DEXTERITY: 9,  STRENGTH: 20, CHARM: 7 },
  8:  { DEXTERITY: 10, STRENGTH: 16, CHARM: 7 },
  9:  { DEXTERITY: 8,  STRENGTH: 24, CHARM: 7 },
  10: { DEXTERITY: 9,  STRENGTH: 22, CHARM: 6 },
  11: { DEXTERITY: 10, STRENGTH: 18, CHARM: 7 },
  12: { DEXTERITY: 11, STRENGTH: 20, CHARM: 5 },
};

export const SPELL_NAMES = [
  'Levitation', 'Fire', 'Illusion', 'Dexterity',
  'Weakness', 'Copy', 'Healing', 'Swimming'
];

export const SPELL_SLOT_TOTAL = 10;

export const STARTING_GOLD = 15;
export const STARTING_FOOD = 3;
export const FLASK_SIPS = 2;
export const FLASK_RESTORE = 2;
export const FOOD_RESTORE = 4;
export const HEALING_SPELL_RESTORE = 8;
export const BACKPACK_CAP = 7; // FOOD takes one slot

export const START_SCENE = 1;

export const SWORD_WOUND = 2;
export const DEFAULT_ENEMY_WOUND = 2;

// Starting inventory (sword is implicit — tracked as a flag, not an item).
export const STARTING_INVENTORY = [];
