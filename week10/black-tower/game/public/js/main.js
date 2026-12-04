import { api } from './net.js';
import { renderMenu } from './view/menu.js';
import { renderCharCreate } from './view/charCreate.js';
import { renderGame } from './view/game.js';

const screen = document.getElementById('screen');

const app = {
  screen,
  async goMenu() {
    const { saves } = await api('/api/saves');
    renderMenu(this, saves);
  },
  goCharCreate() { renderCharCreate(this); },
  async goGame(saveId) {
    this.saveId = saveId;
    await this.refresh();
  },
  async refresh() {
    const state = await api(`/api/session/${this.saveId}/state`);
    renderGame(this, state);
  },
  async act(action) {
    const resp = await api(`/api/session/${this.saveId}/action`, { method: 'POST', body: action });
    if (resp.error) { alert(resp.error); return; }
    renderGame(this, resp.state);
  },
  async createSave({ name, spellAllocation }) {
    const { saveId } = await api('/api/saves', { method: 'POST', body: { name, spellAllocation } });
    this.goGame(saveId);
  },
  async deleteSave(id) {
    if (!confirm('Delete this save?')) return;
    await api(`/api/saves/${id}`, { method: 'DELETE' });
    this.goMenu();
  },
  async restart(id) {
    if (!confirm('Restart this save from the beginning?')) return;
    await api(`/api/saves/${id}/restart`, { method: 'POST' });
    this.goGame(id);
  },
};

app.goMenu();
