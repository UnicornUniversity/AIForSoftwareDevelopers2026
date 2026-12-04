import { portraitArt, uiArt } from '../assets.js';

const CAST = [
  ['king', 'The King'],
  ['mailin', 'Master Mailin'],
  ['princess', 'The Princess'],
  ['herald', 'The Herald'],
  ['barlad_dert', 'Barlad Dert'],
];

export function renderMenu(app, saves) {
  const el = app.screen;
  el.className = 'screen';
  el.innerHTML = `
    <div class="panel menu-screen">
      <h1>Black Tower</h1>
      <p style="text-align:center; color: var(--ink-dim)">A browser dungeon crawler of the Enchanted Forest.</p>

      <h2>Dramatis Personae</h2>
      <div class="cast-strip">
        ${CAST.map(([id, name]) => `
          <figure class="portrait-card">
            <div class="portrait-frame portrait-small">
              <img src="${portraitArt(id)}" alt="${escapeHtml(name)}" loading="lazy">
            </div>
            <figcaption>${escapeHtml(name)}</figcaption>
          </figure>
        `).join('')}
      </div>

      <h2>Your adventures</h2>
      ${saves.length === 0
        ? '<p><em>No saves yet. Begin a new adventure below.</em></p>'
        : `<ul class="saves-list">${saves.map(s => `
          <li>
            <div>
              <strong>${escapeHtml(s.name)}</strong>
              <div style="font-size:.85em; color:var(--ink-dim)">
                Scene ${s.sceneId} · STR ${s.strength} · GOLD ${s.gold}
                ${s.finished ? ' · ✦ VICTORY' : (s.dead ? ' · † dead' : '')}
              </div>
            </div>
            <div>
              <button class="btn" data-resume="${s.saveId}">Resume</button>
              <button class="btn" data-restart="${s.saveId}">Restart</button>
              <button class="btn" data-delete="${s.saveId}">×</button>
            </div>
          </li>`).join('')}
        </ul>`}
      <p style="text-align:center; margin-top: 1.5rem">
        <button class="btn primary" id="new-save"><img class="btn-ico" src="${uiArt('icon-sword')}" alt=""> Begin a new adventure</button>
      </p>
    </div>
  `;
  el.querySelector('#new-save').onclick = () => app.goCharCreate();
  el.querySelectorAll('[data-resume]').forEach(b => b.onclick = () => app.goGame(b.dataset.resume));
  el.querySelectorAll('[data-restart]').forEach(b => b.onclick = () => app.restart(b.dataset.restart));
  el.querySelectorAll('[data-delete]').forEach(b => b.onclick = () => app.deleteSave(b.dataset.delete));
}

export function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
