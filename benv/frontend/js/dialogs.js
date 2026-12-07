// dialogs.js —— 新建、编辑、删除、自检四个原生 <dialog> 控制器。
// 打开焦点进入，Esc/关闭后焦点回触发点；进退出 160ms，submitting 期间不允许关闭。

import * as api from './api.js';
import {
  addressFor,
  checkItemHtml,
  configFor,
  copyWithFeedback,
  formatClock,
  healthStats,
  prefersReducedMotion,
  toast,
} from './ui.js';

const CLOSE_MS = 260;

const els = {};
let context = null;

function closeLater(dialog) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      dialog.removeEventListener('animationend', onEnd);
      clearTimeout(timer);
      resolve();
    };
    const onEnd = (event) => {
      if (event.target === dialog) finish();
    };
    const timer = setTimeout(finish, CLOSE_MS);
    dialog.addEventListener('animationend', onEnd);
  });
}

export async function close(dialog) {
  if (!dialog || !dialog.open || dialog.dataset.busy === 'true') return;
  if (prefersReducedMotion()) {
    dialog.classList.remove('is-closing');
    dialog.close();
    return;
  }
  dialog.classList.add('is-closing');
  await closeLater(dialog);
  dialog.classList.remove('is-closing');
  if (dialog.open) dialog.close();
}

function open(dialog, focusTarget, { trigger, fallback } = {}) {
  if (!dialog || dialog.open) return;
  const active = document.activeElement;
  dialog._trigger = trigger || (active && active !== document.body ? active : null);
  dialog._fallback = fallback || null;
  dialog.dataset.busy = 'false';
  dialog.classList.remove('is-closing');
  dialog.showModal();
  requestAnimationFrame(() => {
    const el = typeof focusTarget === 'string' ? dialog.querySelector(focusTarget) : focusTarget;
    if (el) el.focus({ preventScroll: true });
  });
}

function wire(dialog) {
  if (!dialog) return;
  dialog.addEventListener('cancel', (event) => {
    event.preventDefault();
    void close(dialog);
  });
  dialog.addEventListener('close', () => {
    dialog.classList.remove('is-closing');
    dialog.dataset.busy = 'false';
    const trigger = dialog._trigger;
    const fallback = dialog._fallback;
    const after = dialog._afterClose;
    dialog._trigger = null;
    dialog._fallback = null;
    dialog._afterClose = null;
    const fallbackEl = typeof fallback === 'function' ? fallback() : fallback;
    const target = trigger && trigger.isConnected
      ? trigger
      : (fallbackEl && fallbackEl.isConnected ? fallbackEl : null);
    if (target) target.focus({ preventScroll: true });
    if (after) after();
  });
}

function showFieldError(input, errorEl, message) {
  input.setAttribute('aria-invalid', 'true');
  errorEl.textContent = message;
  errorEl.hidden = false;
  input.focus();
}

function clearFieldError(input, errorEl) {
  input.removeAttribute('aria-invalid');
  errorEl.hidden = true;
  errorEl.textContent = '';
}

// ---------------------------------------------------------------- 新建

function openCreate(trigger) {
  const dialog = els.createDialog;
  els.createForm.reset();
  els.createForm.hidden = false;
  els.createSuccess.hidden = true;
  els.createError.hidden = true;
  clearFieldError(els.createName, els.createNameError);
  els.createSubmit.disabled = false;
  els.createSubmit.textContent = '创建实例';
  els.createTitle.textContent = '新建实例';
  dialog._afterClose = null;
  open(dialog, els.createName, { trigger, fallback: () => context.focusFallback() });
}

function showCreateSuccess(instance) {
  els.createTitle.textContent = '实例已创建';
  els.createForm.hidden = true;
  els.createSuccess.hidden = false;
  els.createSuccessName.textContent = `「${instance.name}」已经可以连接了。`;
  els.createSuccessUrl.textContent = addressFor(instance);
  els.createSuccessConfig.textContent = configFor(instance);
  requestAnimationFrame(() => els.createTitle.focus());
}

async function submitCreate(event) {
  event.preventDefault();
  const dialog = els.createDialog;
  if (dialog.dataset.busy === 'true') return;
  const name = els.createName.value.trim();
  const note = els.createNote.value.trim();
  els.createError.hidden = true;
  clearFieldError(els.createName, els.createNameError);
  if (!name) {
    showFieldError(els.createName, els.createNameError, '名称不能为空。');
    return;
  }
  dialog.dataset.busy = 'true';
  els.createSubmit.disabled = true;
  els.createSubmit.textContent = '创建中…';
  try {
    const instance = await api.createInstance({ name, note });
    context.onCreated(instance);
    dialog._afterClose = () => context.afterCreate(instance);
    showCreateSuccess(instance);
  } catch (error) {
    els.createError.textContent = error.message;
    els.createError.hidden = false;
    if (error.code === 'name_required') showFieldError(els.createName, els.createNameError, error.message);
  } finally {
    dialog.dataset.busy = 'false';
    els.createSubmit.disabled = false;
    els.createSubmit.textContent = '创建实例';
  }
}

// ---------------------------------------------------------------- 编辑

function openEdit(instance, trigger) {
  const dialog = els.editDialog;
  els.editId.value = instance.id;
  els.editName.value = instance.name;
  els.editNote.value = instance.note || '';
  els.editError.hidden = true;
  clearFieldError(els.editName, els.editNameError);
  els.editSubmit.disabled = false;
  els.editSubmit.textContent = '保存';
  open(dialog, els.editName, { trigger, fallback: () => context.focusFallback() });
}

async function submitEdit(event) {
  event.preventDefault();
  const dialog = els.editDialog;
  if (dialog.dataset.busy === 'true') return;
  const id = els.editId.value;
  const name = els.editName.value.trim();
  const note = els.editNote.value.trim();
  els.editError.hidden = true;
  clearFieldError(els.editName, els.editNameError);
  if (!name) {
    showFieldError(els.editName, els.editNameError, '名称不能为空。');
    return;
  }
  if (!context.getInstance(id)) {
    toast('实例不存在，可能已被删除；刷新列表再看看。');
    void close(dialog);
    return;
  }
  dialog.dataset.busy = 'true';
  els.editSubmit.disabled = true;
  els.editSubmit.textContent = '保存中…';
  try {
    const instance = await api.updateInstance(id, { name, note });
    context.onUpdated(instance);
    dialog.dataset.busy = 'false';
    await close(dialog);
    toast(`已保存「${instance.name}」`);
  } catch (error) {
    els.editError.textContent = error.message;
    els.editError.hidden = false;
    if (error.code === 'name_required') showFieldError(els.editName, els.editNameError, error.message);
  } finally {
    dialog.dataset.busy = 'false';
    els.editSubmit.disabled = false;
    els.editSubmit.textContent = '保存';
  }
}

// ---------------------------------------------------------------- 删除

function openDelete(instance, trigger) {
  const dialog = els.deleteDialog;
  dialog._instance = instance;
  els.deleteTitle.textContent = `删除「${instance.name}」？`;
  els.deleteLead.textContent = '删除后这个实例的 MCP 地址立即失效；其他实例不受影响。';
  els.deleteError.hidden = true;
  els.deleteAck.checked = false;
  els.deleteConfirm.disabled = true;
  els.deleteConfirm.textContent = '删除实例';
  open(dialog, els.deleteTitle, { trigger, fallback: () => context.focusFallback() });
}

async function confirmDelete() {
  const dialog = els.deleteDialog;
  const instance = dialog._instance;
  if (!instance || dialog.dataset.busy === 'true' || !els.deleteAck.checked) return;
  dialog.dataset.busy = 'true';
  els.deleteConfirm.disabled = true;
  els.deleteConfirm.textContent = '删除中…';
  els.deleteError.hidden = true;
  try {
    await api.deleteInstance(instance.id);
    context.onDeleted(instance);
    dialog.dataset.busy = 'false';
    await close(dialog);
    toast(`已删除「${instance.name}」`);
  } catch (error) {
    if (error.code === 'not_found') {
      context.onDeleted(instance);
      dialog.dataset.busy = 'false';
      await close(dialog);
      toast(error.message);
      return;
    }
    els.deleteError.textContent = error.message;
    els.deleteError.hidden = false;
  } finally {
    dialog.dataset.busy = 'false';
    els.deleteConfirm.textContent = '删除实例';
    els.deleteConfirm.disabled = !els.deleteAck.checked;
  }
}

// ---------------------------------------------------------------- 自检

function renderChecks() {
  const health = context.getHealth();
  if (!health) {
    els.checkSummary.textContent = context.getHealthError()
      || '还没有自检结果。点「重新检查」拉一次，或关掉后点页头的「刷新」。';
    els.checkMeta.textContent = '';
    els.checkList.innerHTML = '';
    return;
  }
  const stats = healthStats(health);
  if (stats.total === 0) {
    els.checkSummary.textContent = '这次自检没有返回检查项。';
  } else if (stats.failed.length) {
    els.checkSummary.textContent = `${stats.failed.length} 项未通过：${stats.failed.map((check) => check.name).join('、')}。`;
  } else {
    els.checkSummary.textContent = `${stats.total} 项检查全部通过。`;
  }
  const at = context.getHealthAt();
  els.checkMeta.textContent = at ? `更新于 ${formatClock(at)}` : '';
  els.checkList.innerHTML = stats.checks.map(checkItemHtml).join('');
}

function openChecks(trigger) {
  renderChecks();
  open(els.checkDialog, els.checkTitle, { trigger });
}

async function recheck() {
  if (els.recheckBtn.disabled) return;
  els.recheckBtn.disabled = true;
  els.recheckBtn.textContent = '检查中…';
  const health = await context.requestHealth();
  els.recheckBtn.disabled = false;
  els.recheckBtn.textContent = '重新检查';
  renderChecks();
  if (health) toast('自检已更新');
}

// ---------------------------------------------------------------- 装配

export function initDialogs(dialogContext) {
  context = dialogContext;
  const ids = [
    'createDialog', 'createTitle', 'createForm', 'createName', 'createNote', 'createNameError',
    'createError', 'createSubmit', 'createSuccess', 'createSuccessName', 'createSuccessUrl',
    'createSuccessConfig', 'copySuccessUrl', 'copySuccessConfig',
    'editDialog', 'editTitle', 'editForm', 'editId', 'editName', 'editNote', 'editNameError',
    'editError', 'editSubmit',
    'deleteDialog', 'deleteTitle', 'deleteLead', 'deleteAck', 'deleteConfirm', 'deleteError',
    'checkDialog', 'checkTitle', 'checkSummary', 'checkMeta', 'checkList', 'recheckBtn',
  ];
  for (const id of ids) els[id] = document.getElementById(id);
  wire(els.createDialog);
  wire(els.editDialog);
  wire(els.deleteDialog);
  wire(els.checkDialog);

  els.createForm.addEventListener('submit', submitCreate);
  els.editForm.addEventListener('submit', submitEdit);
  els.deleteAck.addEventListener('change', () => {
    els.deleteConfirm.disabled = !els.deleteAck.checked;
  });
  els.deleteConfirm.addEventListener('click', () => void confirmDelete());
  els.recheckBtn.addEventListener('click', () => void recheck());
  els.copySuccessUrl.addEventListener('click', (event) => {
    void copyWithFeedback(els.createSuccessUrl.textContent, event.currentTarget, 'MCP 地址已复制');
  });
  els.copySuccessConfig.addEventListener('click', (event) => {
    void copyWithFeedback(els.createSuccessConfig.textContent, event.currentTarget, '客户端配置已复制');
  });
  for (const [input, errorEl] of [[els.createName, els.createNameError], [els.editName, els.editNameError]]) {
    input.addEventListener('input', () => clearFieldError(input, errorEl));
  }

  return { openCreate, openEdit, openDelete, openChecks, close };
}
