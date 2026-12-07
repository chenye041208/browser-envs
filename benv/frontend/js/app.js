// app.js —— 页面入口：状态、轮询、刷新、动作分发、渲染调度与健康检查时机。
import * as api from './api.js';
import * as ui from './ui.js';
import { initDialogs } from './dialogs.js';

const POLL_MS = 5000;

const EL_IDS = (
  'counts listenCode checkBadge checkBadgeText checkAlert checkAlertTitle checkAlertText '
  + 'checkAlertBtn newReason refreshBtn newBtn listAlert listAlertText listRetry updatedAt '
  + 'rows skeleton emptyState emptyNewBtn listError listErrorMessage retryBtn homePath copyHomeBtn'
).split(' ');

const state = {
  instances: [], status: 'loading', loaded: false, listError: '', expanding: null,
  starting: new Set(), stopping: new Set(), rowErrors: new Map(),
  health: null, healthState: 'idle', healthError: '', healthAt: 0, refreshing: false, updatedAt: 0,
};

const els = {};
const rows = new Map();
let dialogs = null;
let pollTimer = 0;
let listBusy = false;
let listSeq = 0;

// ---------------------------------------------------------------- 渲染

function cacheEls() {
  for (const id of EL_IDS) els[id] = document.getElementById(id);
  els.badgeIcon = els.checkBadge ? els.checkBadge.querySelector('use') : null;
  els.rowTemplate = document.getElementById('rowTemplate'); els.listHead = document.querySelector('.list-head');
}

function viewFor(instance) {
  const busy = state.starting.has(instance.id) ? 'starting' : state.stopping.has(instance.id) ? 'stopping' : '';
  return {
    busy, expanded: state.expanding === instance.id, address: ui.addressFor(instance),
    config: ui.configFor(instance), logPath: ui.logPath(state.health && state.health.home, instance.id),
    error: state.rowErrors.get(instance.id) || '',
  };
}

function renderChrome() {
  const loading = state.status === 'loading';
  const failed = state.status === 'error';
  const ready = state.status === 'ready';
  const showRows = ready && state.instances.length > 0;
  const empty = ready && state.instances.length === 0;
  const running = state.instances.filter((instance) => instance.running).length;

  els.counts.textContent = loading
    ? '正在读取实例…'
    : (failed || state.listError ? '实例状态未知' : `${state.instances.length} 个实例 · ${running} 个运行中`);

  els.newBtn.disabled = loading || failed;
  els.newReason.hidden = !(loading || failed);
  els.newReason.textContent = failed ? '列表还没加载出来，先点「重试」。' : '正在读取实例列表，稍等一下。';

  els.refreshBtn.classList.toggle('is-busy', state.refreshing);
  els.refreshBtn.setAttribute('aria-busy', String(state.refreshing));

  els.skeleton.hidden = !loading;
  els.listHead.hidden = !showRows;
  els.rows.hidden = !showRows;
  els.emptyState.hidden = !empty;
  els.listError.hidden = !failed;
  if (failed && state.listError) els.listErrorMessage.textContent = state.listError;

  const stale = ready && Boolean(state.listError);
  els.listAlert.hidden = !stale;
  els.listAlertText.textContent = stale ? `列表没能更新：${state.listError}` : '';

  els.updatedAt.textContent = loading
    ? '正在读取…'
    : failed ? '未更新' : state.updatedAt ? `更新于 ${ui.formatClock(state.updatedAt)}` : '—';
}

function renderHealth() {
  const stats = ui.healthStats(state.health);
  let label = '自检';
  let warn = false;
  if (state.healthState === 'loading') label = '自检…';
  else if (state.healthState === 'error') {
    label = '自检失败';
    warn = true;
  } else if (stats.total) {
    label = `自检 ${stats.passed}/${stats.total}`;
    warn = stats.failed.length > 0;
  }
  els.checkBadgeText.textContent = label;
  els.checkBadge.classList.toggle('is-warn', warn);
  if (els.badgeIcon) els.badgeIcon.setAttribute('href', warn ? '#i-warning' : '#i-check');

  els.checkAlert.hidden = stats.failed.length === 0;
  if (stats.failed.length) {
    els.checkAlertTitle.textContent = `环境自检有 ${stats.failed.length} 项未通过`;
    const names = stats.failed.map((check) => check.name).join('、');
    els.checkAlertText.textContent = `${names} 未就绪，新建的实例可能启动不了。`;
  }

  const home = (state.health && state.health.home) || '';
  els.homePath.textContent = home || '数据目录未知（来自自检）';
  els.copyHomeBtn.disabled = !home;
  els.listenCode.textContent = (state.health && state.health.listen) || ui.listenAddress() || '—';
}

function syncRows() {
  const seen = new Set();
  state.instances.forEach((instance, index) => {
    seen.add(instance.id);
    let row = rows.get(instance.id);
    if (!row) {
      row = ui.createRow(els.rowTemplate, instance);
      rows.set(instance.id, row);
    }
    ui.updateRow(row, instance, viewFor(instance));
    const current = els.rows.children[index] || null;
    if (current !== row.el) els.rows.insertBefore(row.el, current);
  });
  for (const [id, row] of [...rows]) if (!seen.has(id)) dropRow(id, row);
}

function dropRow(id, row) {
  const active = document.activeElement;
  const hadFocus = active instanceof Element && row.el.contains(active);
  row.el.remove(); rows.delete(id);
  state.rowErrors.delete(id); state.starting.delete(id); state.stopping.delete(id);  if (state.expanding === id) state.expanding = null;
  if (hadFocus) focusFallback()?.focus({ preventScroll: true });
}

function render() {
  renderChrome();
  renderHealth();
  syncRows();
}

const focusFallback = () => (els.emptyState && !els.emptyState.hidden ? els.emptyNewBtn : els.newBtn);
const getInstance = (id) => state.instances.find((instance) => instance.id === id) || null;

// ---------------------------------------------------------------- 数据

async function loadList({ initial = false, force = false } = {}) {
  if (listBusy && !force) return;
  if (initial) {
    state.status = 'loading';
    state.listError = '';
    render();
  }
  listBusy = true;
  const seq = ++listSeq;
  try {
    const data = await api.listInstances();
    if (seq !== listSeq) return;
    state.instances = Array.isArray(data && data.instances) ? data.instances : [];
    state.status = 'ready';
    state.loaded = true;
    state.listError = '';
    state.updatedAt = Date.now();
  } catch (error) {
    if (seq !== listSeq) return;
    state.listError = error.message;
    if (!state.loaded) state.status = 'error';
  } finally {
    listBusy = false;
    render();
  }
}

async function loadHealth() {
  state.healthState = 'loading';
  renderHealth();
  try {
    const data = await api.getHealth();
    state.health = data;
    state.healthAt = Date.now();
    state.healthError = '';
    state.healthState = 'ready';
    return data;
  } catch (error) {
    state.healthState = 'error';
    state.healthError = error.message;
    return null;
  } finally {
    renderHealth();
  }
}

async function retryList() {
  if (state.status === 'loading' || state.refreshing) return;
  if (!state.loaded) {
    state.status = 'loading';
    state.listError = '';
    render();
  }
  await loadList({ force: true });
  const target = state.status === 'error' ? els.retryBtn : els.newBtn;
  requestAnimationFrame(() => target.focus({ preventScroll: true }));
}

async function refreshAll() {
  if (state.refreshing) return;
  state.refreshing = true;
  const hadFocus = document.activeElement === els.refreshBtn;
  render();
  await Promise.all([loadList({ force: true }), loadHealth()]);
  state.refreshing = false;
  render();
  if (hadFocus) els.refreshBtn.focus({ preventScroll: true });
  ui.toast(state.listError ? '刷新失败，稍后再试' : '已刷新');
}

// ---------------------------------------------------------------- 轮询

function stopPolling() {
  if (!pollTimer) return;
  clearInterval(pollTimer);
  pollTimer = 0;
}

function startPolling() {
  stopPolling();
  if (document.hidden) return;
  pollTimer = setInterval(() => void loadList(), POLL_MS);
}

// ---------------------------------------------------------------- 动作

function onCreated(instance) {
  state.instances = [...state.instances.filter((item) => item.id !== instance.id), instance];
  state.status = 'ready';
  state.updatedAt = Date.now();
  render();
  void loadList({ force: true });
}

function afterCreate(instance) {
  const row = rows.get(instance.id);
  if (!row) return;
  row.el.scrollIntoView({ block: 'nearest' });
  ui.highlightRow(row);
  requestAnimationFrame(() => row.refs.toggle.focus({ preventScroll: true }));
}

function onUpdated(instance) {
  state.instances = state.instances.map((item) => (item.id === instance.id ? instance : item));
  render();
}

function onDeleted(instance) {
  state.instances = state.instances.filter((item) => item.id !== instance.id);
  if (state.expanding === instance.id) state.expanding = null;
  render();
  void loadList({ force: true });
}

function toggleRow(id) {
  state.expanding = state.expanding === id ? null : id;
  syncRows();
  const row = rows.get(state.expanding);
  if (!row) return;
  requestAnimationFrame(() => {
    row.el.scrollIntoView({ block: 'nearest', behavior: ui.prefersReducedMotion() ? 'auto' : 'smooth' });
  });
}

async function runInstance(instance) {
  const id = instance.id;
  if (state.starting.has(id) || state.stopping.has(id)) return;
  const starting = !instance.running;
  const bucket = starting ? state.starting : state.stopping;
  bucket.add(id);
  state.rowErrors.delete(id);
  render();
  try {
    await (starting ? api.startInstance(id) : api.stopInstance(id));
    ui.toast(starting ? `已启动「${instance.name}」` : `已停止「${instance.name}」`);
    await loadList({ force: true });
  } catch (error) {
    bucket.delete(id);
    if (error.code === 'not_found') {
      ui.toast(error.message);
      await loadList({ force: true });
      return;
    }
    let home = (state.health && state.health.home) || '';
    if (starting) home = ((await loadHealth()) || {}).home || home;
    state.rowErrors.set(id, ui.failureText(starting ? '启动失败' : '停止失败', ui.logPath(home, id)));
  } finally {
    bucket.delete(id);
    render();
  }
}

function copyHome(button) {
  const home = state.health && state.health.home;
  if (home) void ui.copyWithFeedback(home, button, '数据目录已复制');
}

const ACTIONS = {
  'copy-url': (instance, button) => void ui.copyWithFeedback(ui.addressFor(instance), button, 'MCP 地址已复制'),
  'copy-config': (instance, button) => void ui.copyWithFeedback(ui.configFor(instance), button, '客户端配置已复制'),
  'copy-log': (instance, button) => {
    const path = ui.logPath(state.health && state.health.home, instance.id);
    if (!path) return void ui.toast('还不知道日志目录，等自检结果出来后再复制');
    void ui.copyWithFeedback(path, button, '日志目录已复制');
  },
  toggle: (instance) => toggleRow(instance.id),
  'toggle-run': (instance) => void runInstance(instance),
  rename: (instance, button) => dialogs.openEdit(instance, button),
  delete: (instance, button) => dialogs.openDelete(instance, button),
};

const COMMANDS = {
  newBtn: (button) => dialogs.openCreate(button),
  emptyNewBtn: (button) => dialogs.openCreate(button),
  refreshBtn: () => void refreshAll(),
  retryBtn: () => void retryList(),
  listRetry: () => void retryList(),
  checkBadge: (button) => dialogs.openChecks(button),
  checkAlertBtn: (button) => dialogs.openChecks(button),
  copyHomeBtn: (button) => copyHome(button),
};

// ---------------------------------------------------------------- 事件

function onClick(event) {
  const target = event.target instanceof Element ? event.target : null;
  if (!target) return;

  const closeEl = target.closest('[data-close]');
  if (closeEl) {
    event.preventDefault();
    void dialogs.close(closeEl.closest('dialog'));
    return;
  }

  const actionEl = target.closest('[data-action]');
  if (actionEl) {
    const rowEl = actionEl.closest('.instance');
    const instance = getInstance(rowEl ? rowEl.dataset.id : '');
    const handler = instance ? ACTIONS[actionEl.dataset.action] : null;
    if (handler) {
      event.preventDefault();
      handler(instance, actionEl);
    }
    return;
  }

  if (target.tagName === 'DIALOG') {
    const rect = target.getBoundingClientRect();
    const outside = event.clientX < rect.left || event.clientX > rect.right
      || event.clientY < rect.top || event.clientY > rect.bottom;
    if (outside) void dialogs.close(target);
    return;
  }

  const button = target.closest('button');
  const command = button ? COMMANDS[button.id] : null;
  if (command) {
    event.preventDefault();
    command(button);
  }
}

function bindEvents() {
  document.addEventListener('click', onClick);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return void stopPolling();
    void loadList({ force: true });
    startPolling();
  });
}

function init() {
  cacheEls();
  bindEvents();
  dialogs = initDialogs({
    getInstance,
    getHealth: () => state.health,
    getHealthAt: () => state.healthAt,
    getHealthError: () => state.healthError,
    requestHealth: () => loadHealth(),
    onCreated,
    afterCreate,
    onUpdated,
    onDeleted,
    focusFallback,
  });
  els.listenCode.textContent = ui.listenAddress() || '—';
  render();
  void loadList({ initial: true }); void loadHealth();
  startPolling();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init, { once: true });
} else {
  init();
}
