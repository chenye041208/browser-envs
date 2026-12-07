// ui.js —— 文本与时间格式化、地址与客户端配置、日志目录、行的增量渲染、toast、剪贴板。
// 用户输入（名称、备注、ID）一律经 textContent 或属性写入，不拼 innerHTML。

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;
const WEEK = 7 * DAY;

const pad2 = (value) => String(value).padStart(2, '0');

export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

function toDate(value) {
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  if (typeof value === 'number') return new Date(value);
  if (typeof value === 'string' && value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
  }
  return null;
}

export function formatClock(ts = Date.now()) {
  const date = toDate(ts);
  if (!date) return '—';
  return `${pad2(date.getHours())}:${pad2(date.getMinutes())}:${pad2(date.getSeconds())}`;
}

export function formatFull(value) {
  const date = toDate(value);
  if (!date) return '—';
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
}

export function formatRelative(value, now = Date.now()) {
  const date = toDate(value);
  if (!date) return '—';
  const diff = now - date.getTime();
  if (diff < MINUTE) return '刚刚';
  if (diff < HOUR) return `${Math.floor(diff / MINUTE)} 分钟前`;
  if (diff < DAY) return `${Math.floor(diff / HOUR)} 小时前`;
  if (diff < WEEK) return `${Math.floor(diff / DAY)} 天前`;
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

export function serviceOrigin(loc = globalThis.location) {
  if (!loc || !loc.protocol || !loc.host || loc.protocol === 'file:') return null;
  const host = String(loc.host).replace(/^0\.0\.0\.0(?=:|$)/, '127.0.0.1');
  return `${loc.protocol}//${host}`;
}

export function listenAddress(loc = globalThis.location) {
  const origin = serviceOrigin(loc);
  return origin ? origin.replace(/^[a-z]+:\/\//, '') : '';
}

export function addressFor(instance, loc = globalThis.location) {
  const origin = serviceOrigin(loc);
  if (origin && instance && instance.id) return `${origin}/${instance.id}`;
  return String((instance && instance.url) || '');
}

export function configFor(instance, loc = globalThis.location) {
  return JSON.stringify({ mcpServers: { browser: { url: addressFor(instance, loc) } } }, null, 2);
}

export function logPath(home, id) {
  if (!home || !id) return '';
  return `${String(home).replace(/[\\/]+$/, '')}\\logs\\${id}`;
}

export function statusOf(instance, busy) {
  if (busy === 'starting') return { key: 'starting', label: '启动中…' };
  if (busy === 'stopping') return { key: 'stopping', label: '停止中…' };
  if (instance && instance.running) return { key: 'on', label: '运行中' };
  return { key: 'off', label: '已停止' };
}

export function failureText(kind, path) {
  return path
    ? `${kind}：日志在 ${path}`
    : `${kind}：日志目录未知，刷新后从自检结果读取数据目录`;
}

export function healthStats(health) {
  const checks = health && Array.isArray(health.checks) ? health.checks : [];
  const failed = checks.filter((check) => !(check && check.ok));
  return { checks, failed, passed: checks.length - failed.length, total: checks.length };
}

export function checkItemHtml(check) {
  const ok = Boolean(check && check.ok);
  const name = esc(check && check.name);
  const current = esc(check && check.current);
  const required = esc(check && check.required);
  return `<li class="${ok ? 'is-ok' : 'is-bad'}">`
    + `<svg class="icon" aria-hidden="true"><use href="#i-${ok ? 'check' : 'warning'}"></use></svg>`
    + `<div><span class="check-name">${name}</span>`
    + `<span class="check-detail">${current}${ok ? '' : ` · 需要 ${required}`}</span></div>`
    + `<span class="check-state">${ok ? '通过' : '未通过'}</span></li>`;
}

export function prefersReducedMotion() {
  return typeof globalThis.matchMedia === 'function'
    && globalThis.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

// ---------------------------------------------------------------- 行渲染

const refsCache = new WeakMap();

function refsOf(root) {
  const cached = refsCache.get(root);
  if (cached) return cached;
  const pick = (selector) => root.querySelector(selector);
  const refs = {
    name: pick('.inst-name'),
    note: pick('.note'),
    status: pick('.status'),
    statusLabel: pick('.status-label'),
    url: pick('.url-code'),
    used: pick('.used-value'),
    toggle: pick('[data-action="toggle"]'),
    run: pick('[data-action="toggle-run"]'),
    runIcon: pick('.run-icon use'),
    runLabel: pick('.run-label'),
    rename: pick('[data-action="rename"]'),
    remove: pick('[data-action="delete"]'),
    error: pick('.row-error'),
    errorText: pick('.row-error-text'),
    wrap: pick('.detail-wrap'),
    config: pick('.cfg-code'),
    id: pick('.meta-id'),
    created: pick('.meta-created'),
    last: pick('.meta-last'),
    port: pick('.meta-port'),
    pid: pick('.meta-pid'),
    log: pick('.meta-log'),
    logBtn: pick('[data-action="copy-log"]'),
  };
  refsCache.set(root, refs);
  return refs;
}

function setText(el, value) {
  const next = value == null ? '' : String(value);
  if (el && el.textContent !== next) el.textContent = next;
}

export function createRow(template, instance) {
  const fragment = template.content.cloneNode(true);
  const el = fragment.querySelector('.instance');
  const refs = refsOf(el);
  el.dataset.id = instance.id;
  const detailId = `detail-${instance.id}`;
  refs.wrap.id = detailId;
  refs.toggle.setAttribute('aria-controls', detailId);
  setText(refs.id, instance.id);
  return { id: instance.id, el, refs, cache: {} };
}

export function updateRow(row, instance, view) {
  const refs = row.refs;
  setText(refs.name, instance.name);
  refs.name.title = instance.name || '';
  setText(refs.note, instance.note || '');
  refs.note.classList.toggle('is-empty', !instance.note);
  refs.note.title = instance.note || '';

  const status = statusOf(instance, view.busy);
  if (row.cache.statusKey !== status.key) {
    row.cache.statusKey = status.key;
    refs.status.className = `status status-${status.key}`;
  }
  setText(refs.statusLabel, status.label);

  setText(refs.url, view.address);
  refs.url.title = view.address || '';
  setText(refs.used, instance.lastUsed ? formatRelative(instance.lastUsed) : '—');
  refs.used.title = instance.lastUsed ? formatFull(instance.lastUsed) : '';

  const busy = Boolean(view.busy);
  const runLabel = view.busy === 'starting' ? '启动中…' : view.busy === 'stopping' ? '停止中…' : instance.running ? '停止' : '启动';
  setText(refs.runLabel, runLabel);
  const iconHref = busy ? '#i-refresh' : instance.running ? '#i-stop' : '#i-play';
  if (refs.runIcon.getAttribute('href') !== iconHref) refs.runIcon.setAttribute('href', iconHref);
  refs.run.classList.toggle('is-busy', busy);
  refs.run.setAttribute('aria-disabled', String(busy));
  refs.rename.disabled = busy;
  refs.remove.disabled = busy;

  setText(refs.config, view.config);
  setText(refs.created, formatFull(instance.createdAt));
  setText(refs.last, instance.lastUsed ? formatFull(instance.lastUsed) : '—');
  setText(refs.port, instance.running && instance.port ? instance.port : '—');
  setText(refs.pid, instance.running && instance.pid ? instance.pid : '—');
  setText(refs.log, view.logPath || '日志目录未知（数据目录来自自检，刷新后读取）');
  refs.log.classList.toggle('is-muted', !view.logPath);
  refs.log.title = view.logPath || '';
  refs.logBtn.disabled = !view.logPath;

  setText(refs.errorText, view.error || '');
  refs.error.hidden = !view.error;

  setExpanded(row, Boolean(view.expanded));
}

export function setExpanded(row, open) {
  if (row.cache.expanded === open) return;
  row.cache.expanded = open;
  row.refs.wrap.dataset.open = String(open);
  row.refs.toggle.setAttribute('aria-expanded', String(open));
  if (open) row.refs.wrap.removeAttribute('inert');
  else row.refs.wrap.setAttribute('inert', '');
}

export function highlightRow(row) {
  const el = row.el;
  el.classList.remove('is-new');
  void el.offsetWidth;
  el.classList.add('is-new');
  clearTimeout(el._newTimer);
  el._newTimer = setTimeout(() => el.classList.remove('is-new'), 2100);
}

// ---------------------------------------------------------------- 反馈

let toastTimer = 0;

export function toast(message) {
  if (typeof document === 'undefined') return;
  const el = document.getElementById('toast');
  if (!el) return;
  el.textContent = message;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2400);
}

function legacyCopy(text) {
  if (typeof document === 'undefined') return false;
  const area = document.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', 'readonly');
  area.setAttribute('aria-hidden', 'true');
  area.style.position = 'fixed';
  area.style.top = '-1000px';
  area.style.opacity = '0';
  document.body.append(area);
  area.select();
  area.setSelectionRange(0, text.length);
  let ok = false;
  try {
    ok = document.execCommand('copy');
  } catch {
    ok = false;
  }
  area.remove();
  return ok;
}

export async function copyText(value) {
  const text = String(value ?? '');
  if (!text) return false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // 剪贴板不可用时退回选中文本
  }
  return legacyCopy(text);
}

export function flashCopied(button) {
  if (!button) return;
  const label = button.querySelector('.btn-copy-label');
  const original = label ? label.textContent : '';
  if (label) label.textContent = '已复制';
  button.classList.add('is-copied');
  clearTimeout(button._copiedTimer);
  button._copiedTimer = setTimeout(() => {
    button.classList.remove('is-copied');
    if (label && label.isConnected) label.textContent = original;
  }, 1500);
}

export async function copyWithFeedback(value, button, message) {
  const ok = await copyText(value);
  if (!ok) {
    toast('复制失败，请手动选择文本');
    return false;
  }
  flashCopied(button);
  toast(message);
  return true;
}
