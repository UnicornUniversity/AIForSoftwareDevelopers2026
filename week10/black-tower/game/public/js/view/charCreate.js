import { escapeHtml } from './menu.js';
import { portraitArt, spellArt, uiArt } from '../assets.js';

const SPELL_INFO = [
  ['Fire', 'Hurl a fireball at enemies — can end some fights instantly.'],
  ['Healing', 'Outside combat, +8 STRENGTH.'],
  ['Dexterity', 'Combat only: +2 to your DEXTERITY for the fight.'],
  ['Weakness', 'Combat only: -2 to one enemy\'s STRIKE POWER.'],
  ['Copy', 'Combat only: create a copy of an enemy to fight them.'],
  ['Levitation', 'Fly over an obstacle briefly.'],
  ['Illusion', 'Escape a situation by deceit.'],
  ['Swimming', 'Cross a water obstacle (one shore only).'],
];

export function renderCharCreate(app) {
  const el = app.screen;
  el.className = 'screen';
  el.innerHTML = `
    <div class="panel menu-screen char-create">
      <div class="char-header">
        <div class="portrait-frame char-portrait">
          <img src="${portraitArt('mailin')}" alt="Master Mailin">
        </div>
        <div>
          <h1>Prepare for the journey</h1>
          <p>Master Mailin teaches you magic. Allocate up to <strong>10 spell slots</strong> among the eight spells — each slot is one casting.</p>
        </div>
      </div>
      <div class="spell-alloc">
        <strong>Spell</strong><strong>Slots</strong><strong>Effect</strong>
        ${SPELL_INFO.map(([name, desc]) => `
          <label class="spell-label">
            <img class="spell-icon" src="${spellArt(name)}" alt="" onerror="this.classList.add('broken')">
            ${escapeHtml(name)}
          </label>
          <input type="number" min="0" max="10" value="${defaultFor(name)}" data-spell="${name}" />
          <span class="spell-desc">${escapeHtml(desc)}</span>
        `).join('')}
      </div>
      <p class="panel-note" style="margin-top:1rem">Total: <strong id="total">10</strong> / 10</p>
      <label>Save name: <input id="name" value="New adventure" style="background:#0a0806; color:var(--ink); border:1px solid var(--frame); font-family:'VT323',monospace; padding:4px; width:200px"/></label>
      <p style="margin-top:1rem">
        <button class="btn" id="back">← Back</button>
        <button class="btn primary" id="begin"><img class="btn-ico" src="${uiArt('icon-sword')}" alt=""> Begin</button>
      </p>
      <p class="panel-note" style="font-size:0.9em">Your initial DEXTERITY, STRENGTH and CHARM are rolled by Fate (2d6).</p>
    </div>
  `;
  const totalEl = el.querySelector('#total');
  const inputs = [...el.querySelectorAll('input[data-spell]')];
  const update = () => {
    const sum = inputs.reduce((s, i) => s + Number(i.value || 0), 0);
    totalEl.textContent = sum;
    totalEl.style.color = sum > 10 ? 'var(--danger)' : (sum === 10 ? 'var(--ok)' : 'var(--ink)');
  };
  inputs.forEach(i => i.oninput = update);
  update();

  el.querySelector('#back').onclick = () => app.goMenu();
  el.querySelector('#begin').onclick = () => {
    const alloc = {};
    for (const i of inputs) {
      const v = Number(i.value || 0);
      if (v > 0) alloc[i.dataset.spell] = v;
    }
    const total = Object.values(alloc).reduce((s, n) => s + n, 0);
    if (total > 10) return alert('Maximum 10 slots total.');
    const name = el.querySelector('#name').value || 'New adventure';
    app.createSave({ name, spellAllocation: alloc });
  };
}

function defaultFor(name) {
  const defaults = { Fire: 2, Healing: 2, Dexterity: 2, Weakness: 1, Copy: 1, Illusion: 1, Swimming: 1, Levitation: 0 };
  return defaults[name] ?? 0;
}
