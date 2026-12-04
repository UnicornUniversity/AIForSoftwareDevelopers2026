import { escapeHtml } from './menu.js';
import { backdropArt, enemyArt, itemArt, spellArt, portraitArt, uiArt } from '../assets.js';

// Small helper for art that may be missing (e.g. a new scene overlay whose
// sprite has not been generated yet). Broken icons simply disappear.
const ico = (src, alt = '', cls = 'ico') =>
  `<img class="${cls}" src="${src}" alt="${escapeHtml(alt)}" onerror="this.classList.add('broken')">`;

export function renderGame(app, state) {
  const el = app.screen;
  el.className = 'screen game-layout';
  el.innerHTML = `
    <div>
      <div class="panel">
        ${renderArt(state)}
        <h2>Paragraph ${state.scene?.id ?? '?'}</h2>
        <div class="textbox-scroll">
          <div class="scene-text">${escapeHtml(state.scene?.text || '').trim()}</div>
        </div>
        ${renderCombat(state)}
        ${renderPendingCharm(state)}
        ${renderOfferings(state)}
        ${renderArmsOffered(state)}
        ${renderChoices(state)}
        ${renderEndState(state)}
      </div>
    </div>
    <div>
      <div class="panel panel-art panel-stats">
        <h3>Traveller's Sheet</h3>
        ${renderStats(state)}
      </div>
      <div class="panel panel-art panel-luck">
        <h3>Luck</h3>
        ${renderLuck(state)}
      </div>
      <div class="panel panel-art panel-inventory inventory">
        <h3>${ico(itemArt('backpack'), '', 'heading-ico')} Backpack</h3>
        ${renderInventory(state)}
      </div>
      <div class="panel panel-art panel-spells">
        <h3>Spells</h3>
        ${renderSpells(state)}
      </div>
      ${renderArmedTriggers(state)}
      <div class="panel">
        <h3>Actions</h3>
        ${renderActions(state)}
        <p style="margin-top:1rem">
          <button class="btn" id="menu-btn">☰ Menu</button>
        </p>
      </div>
      <div class="panel">
        <h3>Log</h3>
        <div class="log">${state.log.map(l => `<div>${escapeHtml(l)}</div>`).join('')}</div>
      </div>
    </div>
  `;
  wireHandlers(app, state);
}

function renderArt(state) {
  const art = state.scene?.art;
  if (!art?.backdrop) {
    return `
      <div class="scene-frame">
        <div class="scene-art scene-art-empty"><span>Scene ${state.scene?.id ?? '?'}</span></div>
      </div>`;
  }
  const overlays = (art.overlays || []).map(raw => {
    const name = String(raw).replace(/^sprite:/, '');
    return `<img class="scene-sprite" src="${enemyArt(name)}" alt="${escapeHtml(name)}"
      onerror="this.remove()">`;
  }).join('');
  return `
    <div class="scene-frame">
      <div class="scene-art" style="background-image:url('${backdropArt(art.backdrop)}')">
        ${overlays ? `<div class="sprite-layer">${overlays}</div>` : ''}
      </div>
    </div>`;
}

function renderStats(state) {
  const s = state.stats;
  return `
    <div class="hud">
      <div class="hud-row"><strong>${ico(uiArt('icon-sword'), '', 'hud-ico')} DEXTERITY</strong><span>${s.DEXTERITY} / ${s.DEXTERITY_INITIAL}</span></div>
      <div class="hud-row"><strong>${ico(uiArt('icon-heart'), '', 'hud-ico')} STRENGTH</strong><span>${s.STRENGTH} / ${s.STRENGTH_INITIAL}</span></div>
      <div class="hud-row"><strong>${ico(uiArt('icon-smile'), '', 'hud-ico')} CHARM</strong><span>${s.CHARM} / ${s.CHARM_INITIAL}</span></div>
      <div class="hud-row"><strong>${ico(uiArt('icon-coin'), '', 'hud-ico')} GOLD</strong><span>${state.gold}</span></div>
      <div class="hud-row"><strong>${ico(uiArt('icon-food'), '', 'hud-ico')} FOOD</strong><span>${state.food}</span></div>
      <div class="hud-row"><strong>${ico(uiArt('icon-flask'), '', 'hud-ico')} FLASK</strong><span>${state.flaskSipsLeft} sip(s)</span></div>
    </div>
  `;
}

function renderLuck(state) {
  return `
    <div class="luck-squares">
      ${state.luckSquares.map((v, i) => `<span class="${v ? '' : 'used'}">${i + 1}</span>`).join('')}
    </div>
    <p class="panel-note">Spend a square to test your luck; used squares are struck through.</p>
  `;
}

function renderInventory(state) {
  if (!state.inventory.length) return '<p class="panel-note"><em>Empty.</em></p>';
  return `<ul>${state.inventory.map(i => `
    <li>
      ${ico(itemArt(i.name), i.name, 'item-icon')}
      <span>${escapeHtml(i.name)}${i.modifier != null ? ` <span class="item-mod">(${i.modifier > 0 ? '+' : ''}${i.modifier})</span>` : ''}</span>
    </li>`).join('')}</ul>`;
}

function renderSpells(state) {
  const a = state.spells.available;
  const entries = Object.entries(state.spells.allocated);
  if (!entries.length) return '<p class="panel-note"><em>No spells.</em></p>';
  return `<ul class="spell-list">${entries.map(([n, qty]) => {
    const left = a[n] || 0;
    return `
      <li class="spell-row">
        ${ico(spellArt(n), n, 'spell-icon')}
        <span>${escapeHtml(n)}</span>
        <span class="spell-count ${left === 0 ? 'spent' : ''}">${left}/${qty}${left === 0 ? ' spent' : ''}</span>
      </li>`;
  }).join('')}</ul>`;
}

function renderActions(state) {
  const disabledCombat = !!state.combat;
  return `
    <button class="btn" id="flask" ${disabledCombat || state.flaskSipsLeft === 0 ? 'disabled' : ''}>${ico(uiArt('icon-flask'), '', 'btn-ico')} Sip flask (+2 STR)</button>
    <button class="btn" id="eat" ${disabledCombat || state.food === 0 ? 'disabled' : ''}>${ico(uiArt('icon-food'), '', 'btn-ico')} Eat (+4 STR)</button>
    <button class="btn" id="heal" ${disabledCombat || !state.spells.available.Healing ? 'disabled' : ''}>${ico(spellArt('Healing'), '', 'btn-ico')} Cast Healing (+8 STR)</button>
    <p style="margin-top:.5rem">
      <label style="font-family:'VT323',monospace">
        <input type="checkbox" id="fast" ${state.fastCombat ? 'checked' : ''}/> Fast combat
      </label>
    </p>
  `;
}

function renderCombat(state) {
  if (!state.combat) return '';
  const c = state.combat;
  return `
    <div class="panel panel-art panel-combat combat">
      <h3>${ico(uiArt('icon-sword'), '', 'heading-ico')} Combat — round ${c.round}</h3>
      <div class="enemy-list">
        ${c.enemies.map(e => `
          <div class="enemy ${e.status}">
            ${ico(enemyArt(e.name), e.name, 'enemy-sprite')}
            <div class="enemy-info">
              <div class="enemy-name"><strong>${escapeHtml(e.name)}</strong> <span class="enemy-status">[${e.status}]</span></div>
              <div class="enemy-stats">DEX ${e.dexterity} · STR ${e.strength}/${e.maxStrength}${e.loyalty != null ? ` · LOY ${e.loyalty}` : ''}</div>
              <div class="hp-bar"><span style="width:${Math.max(0, 100 * e.strength / e.maxStrength)}%"></span></div>
            </div>
            ${e.status === 'alive' ? `<button class="btn" data-attack="${e.id}">Attack</button>` : ''}
          </div>
        `).join('')}
      </div>
      <div class="combat-spells">
        <strong>Combat spells:</strong>
        ${c.available_combat_spells.map(sp =>
          `<button class="btn spell-btn" data-cast="${sp}" ${canCast(state, c, sp) ? '' : 'disabled'}>
            ${ico(spellArt(sp), '', 'btn-ico')} ${escapeHtml(sp)}
          </button>`
        ).join(' ')}
        <button class="btn" data-surrender>Surrender</button>
      </div>
      ${c.lastRoll ? renderDice(c.lastRoll) : ''}
      <div class="log">${c.transcript.slice(-20).map(l => `<div>${escapeHtml(l)}</div>`).join('')}</div>
    </div>
  `;
}

function dieFace(n) {
  const face = Math.min(6, Math.max(1, Number(n) || 1));
  return `<img class="die" src="${uiArt(`dice-face-${face}`)}" alt="${face}" onerror="this.classList.add('broken')">`;
}

// Render a 2d6 total as two face images (both remain in 1..6 for totals 2..12).
function dicePair(total) {
  const t = Math.min(12, Math.max(2, Number(total) || 2));
  const a = Math.ceil(t / 2);
  return dieFace(a) + dieFace(t - a);
}

function renderDice(roll) {
  return `
    <div class="dice-row">
      <span class="dice-side"><span class="dice-label">You</span> ${dicePair(roll.playerRoll)} <span class="dice-meta">SP ${roll.playerSP}</span></span>
      <span class="dice-side"><span class="dice-label">Foes</span>${roll.enemies.map(e => `
        <span class="dice-enemy">${dicePair(e.roll)} <span class="dice-meta">SP ${e.sp}</span></span>
      `).join(' ')}</span>
    </div>
  `;
}

function canCast(state, combat, spell) {
  if (spell === 'Fire') return !!state.spells.available.Fire; // Fire shouldn't appear here, but just in case
  return (state.spells.available[spell] || 0) > 0;
}

function renderPendingCharm(state) {
  if (state.paused !== 'charm_check' || !state.pendingCharmCheck) return '';
  return `
    <div class="panel" style="background:#1a1a2a; border-color:#4a4a6a">
      <h3>${ico(uiArt('icon-smile'), '', 'heading-ico')} CHARM test required</h3>
      <p>Roll 2d6 and compare with your CHARM (${state.stats.CHARM}).</p>
      <button class="btn primary" id="roll-charm">Roll</button>
    </div>
  `;
}

function renderOfferings(state) {
  if (!state.offerings?.length) return '';
  return `
    <div class="panel" style="background:#0f1a0f; border-color:#2d4a2d">
      <h3>You may take</h3>
      ${state.offerings.map(o => `
        <div class="offering ${o.taken ? 'taken' : ''}">
          ${ico(o.kind === 'food' ? uiArt('icon-food') : itemArt(o.name), o.name, 'item-icon')}
          <div class="offering-info">
            <strong>${escapeHtml(o.name)}</strong>
            <span class="offering-meta">
              ${o.kind === 'food' ? '(food)' : ''}
              ${o.modifier != null ? `(${o.modifier > 0 ? '+' : ''}${o.modifier})` : ''}
              ${o.cost ? ` — ${o.cost} gold` : ''}
            </span>
          </div>
          <div class="offering-action">
            ${o.taken
              ? '<em style="color:var(--ok)">— taken</em>'
              : `<button class="btn" data-take="${o.id}">Take</button>`}
          </div>
        </div>
      `).join('')}
    </div>
  `;
}

function renderArmsOffered(state) {
  if (!state.armsOffered?.length) return '';
  return `
    <div class="panel" style="background:#1a1a2a; border-color:#4a4a6a">
      <h3>Hidden path hints</h3>
      ${state.armsOffered.map(t => `
        <div class="trigger-card">
          <em>${escapeHtml(t.trigger_hint)}</em> (+${t.delta})
          ${t.armed
            ? '<em style="color:var(--ok)">— noted</em>'
            : `<button class="btn" data-arm="${t.id}">Note it</button>`}
        </div>
      `).join('')}
    </div>
  `;
}

function renderArmedTriggers(state) {
  if (!state.armedTriggers?.length) return '';
  return `
    <div class="panel">
      <h3>Hidden hints noted</h3>
      ${state.armedTriggers.map(t => `
        <div class="trigger-card ${t.applicable ? '' : 'inactive'}">
          <em>${escapeHtml(t.hint || '').slice(0, 120)}</em>
          <div style="margin-top:4px"><strong>+${t.delta}</strong>${t.applicable ? '' : ` <span class="disabled-reason">(${t.blockedReason})</span>`}</div>
        </div>
      `).join('')}
      <p style="font-size:.85em;color:var(--ink-dim)">To apply a hint, pick a choice below while that hint is selected.</p>
      <label style="font-family:'VT323',monospace">
        Apply hint:
        <select id="apply-trigger">
          <option value="">— none —</option>
          ${state.armedTriggers.map((t, i) => `
            <option value="${i}" ${t.applicable ? '' : 'disabled'}>+${t.delta} ${escapeHtml((t.hint || '').slice(0, 40))}…</option>
          `).join('')}
        </select>
      </label>
    </div>
  `;
}

function renderChoices(state) {
  if (state.combat) return '';
  if (state.paused === 'charm_check') return '';
  if (!state.choices?.length) return '';
  return `
    <div class="choices">
      ${state.choices.map(c => `
        <button class="choice" data-choice="${c.id}" ${c.disabled ? 'disabled' : ''}>
          ${escapeHtml(c.label)}
          ${c.disabled ? `<span class="disabled-reason">(${escapeHtml(c.disabledReason || 'unavailable')})</span>` : ''}
        </button>
      `).join('')}
    </div>
  `;
}

function renderEndState(state) {
  if (state.finished) {
    return `
      <div class="panel end-state victory">
        <img class="end-icon" src="${uiArt('icon-victory')}" alt="Victory">
        <div class="portrait-frame end-portrait">
          <img src="${portraitArt('princess')}" alt="The Princess">
        </div>
        <h2>✦ Victory! ✦</h2>
        <p>You have freed the Princess. Return to the menu to start a new adventure.</p>
      </div>`;
  }
  if (state.dead) {
    return `
      <div class="panel end-state defeat">
        <img class="end-icon" src="${uiArt('icon-skull')}" alt="Your journey ends">
        <h2>† Your journey ends here.</h2>
        <p>Restart this save or begin a new adventure.</p>
      </div>`;
  }
  return '';
}

function wireHandlers(app, state) {
  const el = app.screen;
  el.querySelector('#menu-btn').onclick = () => app.goMenu();

  const triggerSel = el.querySelector('#apply-trigger');
  const applyIndex = () => {
    const v = triggerSel?.value;
    return v === '' || v == null ? null : Number(v);
  };

  el.querySelectorAll('[data-choice]').forEach(b => b.onclick = () => {
    app.act({ action: 'advance', choiceId: b.dataset.choice, applyTriggerIndex: applyIndex() });
  });
  el.querySelectorAll('[data-take]').forEach(b => b.onclick = () => {
    app.act({ action: 'takeOffering', offeringId: b.dataset.take });
  });
  el.querySelectorAll('[data-arm]').forEach(b => b.onclick = () => {
    app.act({ action: 'armTrigger', triggerId: b.dataset.arm });
  });
  el.querySelectorAll('[data-attack]').forEach(b => b.onclick = () => {
    app.act({ action: 'combatAction', payload: { action: 'attack', targetId: b.dataset.attack } });
  });
  el.querySelectorAll('[data-cast]').forEach(b => b.onclick = () => {
    const spell = b.dataset.cast;
    let targetId = null;
    if (spell === 'Weakness' || spell === 'Copy') {
      const alive = state.combat.enemies.filter(e => e.status === 'alive');
      targetId = alive.length === 1 ? alive[0].id : prompt(`Target id (${alive.map(e => `${e.id}=${e.name}`).join(', ')})`);
      if (!targetId) return;
    }
    app.act({ action: 'combatAction', payload: { action: 'cast', spell, targetId } });
  });
  const sur = el.querySelector('[data-surrender]');
  if (sur) sur.onclick = () => {
    if (confirm('Surrender? This ends the game.')) app.act({ action: 'combatAction', payload: { action: 'surrender' } });
  };

  const roll = el.querySelector('#roll-charm');
  if (roll) roll.onclick = () => app.act({ action: 'resolveCharm' });

  const flask = el.querySelector('#flask'); if (flask) flask.onclick = () => app.act({ action: 'useFlask' });
  const eat = el.querySelector('#eat'); if (eat) eat.onclick = () => app.act({ action: 'eatFood' });
  const heal = el.querySelector('#heal'); if (heal) heal.onclick = () => app.act({ action: 'castHealing' });
  const fast = el.querySelector('#fast'); if (fast) fast.onclick = () => app.act({ action: 'setFastCombat', value: fast.checked });
}
