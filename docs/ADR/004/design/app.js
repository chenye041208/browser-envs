(() => {
  "use strict";

  const MIN = 60_000;
  const DAY = 24 * 60 * MIN;
  const SERVICE_BASE = "http://127.0.0.1:8930";
  const MOCK = {
    listen: "127.0.0.1:8930",
    home: "D:\\data\\browser-envs",
  };
  const prefersReduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[ch]));
  const icon = (name, cls = "") =>
    `<svg class="icon ${cls}" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  const pad = (n) => String(n).padStart(2, "0");
  const formatClock = (ts) => {
    const d = new Date(ts);
    return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  };
  const formatFull = (ts) => {
    const d = new Date(ts);
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  };
  const formatRelative = (ts) => {
    const diff = Date.now() - ts;
    if (diff < MIN) return "刚刚";
    if (diff < 60 * MIN) return `${Math.floor(diff / MIN)} 分钟前`;
    if (diff < DAY) return `${Math.floor(diff / (60 * MIN))} 小时前`;
    if (diff < 7 * DAY) return `${Math.floor(diff / DAY)} 天前`;
    return formatFull(ts).slice(0, 10);
  };

  function seed() {
    const now = Date.now();
    return [
      {
        id: "ag7k2m9p4x1t",
        name: "CRM 后台",
        note: "客户系统，登录态单独存",
        createdAt: now - 6 * DAY,
        running: true,
        port: 19001,
        pid: 42316,
        lastUsed: now - 3 * MIN,
      },
      {
        id: "kx3v8n2q7w5m",
        name: "店铺后台",
        note: "店小秘 + 平台后台",
        createdAt: now - 4 * DAY,
        running: false,
        port: null,
        pid: null,
        lastUsed: null,
      },
      {
        id: "p9r4t6y2u8e1",
        name: "素材站",
        note: "",
        createdAt: now - 1 * DAY,
        running: true,
        port: 19002,
        pid: 45120,
        lastUsed: now - 12_000,
      },
    ];
  }

  const BASE_CHECKS = [
    { name: "Python", ok: true, current: "3.13.1", required: ">= 3.10" },
    { name: "Node", ok: true, current: "v22.11.0", required: ">= 20" },
    { name: "@playwright/mcp", ok: true, current: "0.0.86", required: "0.0.86" },
    {
      name: "Chrome",
      ok: true,
      current: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
      required: "系统已安装",
    },
    { name: "注册", ok: true, current: "D:\\data\\browser-envs", required: "已注册" },
  ];

  const state = {
    expandedId: null,
    starting: new Set(),
    stopping: new Set(),
    loading: false,
    refreshing: false,
    listError: false,
    healthFailed: false,
    updatedAt: Date.now(),
    successInstance: null,
    deleteTarget: null,
  };

  let instances = seed();

  function currentChecks() {
    return BASE_CHECKS.map((check) =>
      state.healthFailed && check.name === "Chrome"
        ? { ...check, ok: false, current: "未安装" }
        : check);
  }

  function configFor(inst) {
    return JSON.stringify(
      { mcpServers: { browser: { url: `${SERVICE_BASE}/${inst.id}` } } },
      null,
      2,
    );
  }

  function logPath(inst) {
    return `${MOCK.home}\\logs\\${inst.id}`;
  }

  function statusOf(inst) {
    if (state.starting.has(inst.id)) return { cls: "starting", label: "启动中…" };
    if (state.stopping.has(inst.id)) return { cls: "stopping", label: "停止中…" };
    if (inst.running) return { cls: "on", label: "运行中" };
    return { cls: "off", label: "已停止" };
  }

  function renderInstance(inst) {
    const status = statusOf(inst);
    const isOpen = state.expandedId === inst.id;
    const busy = state.starting.has(inst.id) || state.stopping.has(inst.id);
    const url = `${SERVICE_BASE}/${inst.id}`;
    const last = inst.lastUsed
      ? `<span title="${esc(formatFull(inst.lastUsed))}">${esc(formatRelative(inst.lastUsed))}</span>`
      : `<span class="muted">—</span>`;
    const runLabel = busy
      ? `${icon("refresh", "spin")}${state.starting.has(inst.id) ? "启动中…" : "停止中…"}`
      : inst.running
        ? `${icon("stop")}停止`
        : `${icon("play")}启动`;

    return `
      <article class="instance" data-id="${esc(inst.id)}" role="listitem">
        <div class="instance-main">
          <div class="cell-name">
            <h3>${esc(inst.name)}</h3>
            <p class="note${inst.note ? "" : " is-empty"}">${esc(inst.note)}</p>
          </div>
          <div class="cell-status"><span class="status status-${status.cls}"><i></i>${status.label}</span></div>
          <div class="cell-url"><code title="${esc(url)}">${esc(url)}</code></div>
          <div class="cell-used"><span class="used-label">最近请求 </span>${last}</div>
          <div class="cell-actions">
            <button class="btn btn-small btn-ghost" type="button" data-action="copy-url" data-id="${esc(inst.id)}">
              ${icon("copy")}复制地址
            </button>
            <button class="btn btn-small btn-text" type="button" data-action="toggle" data-id="${esc(inst.id)}" aria-expanded="${isOpen}" aria-controls="detail-${esc(inst.id)}">
              详情${icon("chevron")}
            </button>
          </div>
        </div>
        <div class="detail-wrap" id="detail-${esc(inst.id)}" data-open="${isOpen}" ${isOpen ? "" : "inert"}>
          <div class="detail-inner">
            <div class="detail-body">
              <div class="detail-config">
                <div class="detail-label">
                  <span>客户端配置</span>
                  <button class="btn btn-small btn-text" type="button" data-action="copy-config" data-id="${esc(inst.id)}">
                    ${icon("copy")}复制配置
                  </button>
                </div>
                <pre class="code-block"><code>${esc(configFor(inst))}</code></pre>
                <p class="detail-hint">粘到 Claude Code / Cursor 的 MCP 配置里；键名可以改成项目名，地址不要改。</p>
              </div>
              <dl class="meta">
                <div><dt>实例 ID</dt><dd><code>${esc(inst.id)}</code></dd></div>
                <div><dt>创建时间</dt><dd>${esc(formatFull(inst.createdAt))}</dd></div>
                <div><dt>最近请求</dt><dd>${inst.lastUsed ? esc(formatFull(inst.lastUsed)) : "—"}</dd></div>
                <div><dt>内部端口</dt><dd>${inst.running && !state.stopping.has(inst.id) && inst.port ? esc(inst.port) : "—"}</dd></div>
                <div><dt>进程 PID</dt><dd>${inst.running && !state.stopping.has(inst.id) && inst.pid ? esc(inst.pid) : "—"}</dd></div>
                <div class="meta-wide">
                  <dt>日志目录</dt>
                  <dd class="path-line">
                    <code>${esc(logPath(inst))}</code>
                    <button class="icon-btn" type="button" data-action="copy-log" data-id="${esc(inst.id)}" aria-label="复制日志目录">
                      ${icon("copy")}
                    </button>
                  </dd>
                </div>
              </dl>
              <div class="detail-actions">
                <button class="btn btn-small btn-ghost" type="button" data-action="toggle-run" data-id="${esc(inst.id)}" ${busy ? "disabled" : ""}>
                  ${runLabel}
                </button>
                <button class="btn btn-small btn-text" type="button" data-action="rename" data-id="${esc(inst.id)}" ${busy ? "disabled" : ""}>
                  ${icon("edit")}重命名
                </button>
                <span class="spacer"></span>
                <button class="danger-link" type="button" data-action="delete" data-id="${esc(inst.id)}" ${busy ? "disabled" : ""}>
                  ${icon("trash")}删除
                </button>
              </div>
            </div>
          </div>
        </div>
      </article>`;
  }

  function renderCheck() {
    const list = currentChecks();
    const failed = list.filter((check) => !check.ok);
    const badge = $("#checkBadge");
    badge.className = `check-badge${failed.length ? " is-warn" : ""}`;
    badge.innerHTML = `${icon(failed.length ? "warning" : "check")}<span>自检 ${list.length - failed.length}/${list.length}</span>`;
    badge.title = "查看环境自检详情";

    const alert = $("#checkAlert");
    alert.hidden = failed.length === 0;
    if (failed.length) {
      $(".check-alert-text strong", alert).textContent = `环境自检有 ${failed.length} 项未通过`;
      $(".check-alert-text span", alert).textContent =
        `${failed.map((check) => check.name).join("、")} 未就绪，新建的实例可能无法启动。`;
    }
  }

  function render(opts = {}) {
    if (state.expandedId && !instances.some((inst) => inst.id === state.expandedId)) {
      state.expandedId = null;
    }

    const blocked = state.loading || state.listError;
    const running = instances.filter(
      (inst) => inst.running && !state.starting.has(inst.id) && !state.stopping.has(inst.id),
    ).length;

    const counts = $("#counts");
    if (state.loading) {
      counts.innerHTML = `<span class="muted">正在加载实例…</span>`;
    } else if (state.listError) {
      counts.innerHTML = `<span class="muted">实例状态未知</span>`;
    } else {
      counts.innerHTML = `<strong>${instances.length}</strong> 个实例 <span class="count-sep" aria-hidden="true">·</span> <strong>${running}</strong> 个运行中`;
    }

    renderCheck();

    const newBtn = $("#newBtn");
    newBtn.disabled = blocked;
    newBtn.title = state.listError ? "列表未加载，先重试" : state.loading ? "正在加载列表" : "";

    const refreshBtn = $("#refreshBtn");
    refreshBtn.disabled = state.loading || state.refreshing;
    refreshBtn.classList.toggle("is-busy", state.refreshing);
    refreshBtn.setAttribute("aria-busy", String(state.refreshing));

    const showList = !blocked;
    const listHead = $(".list-head");
    const rows = $("#rows");
    listHead.hidden = !showList || instances.length === 0;
    rows.hidden = !showList || instances.length === 0;
    if (showList) rows.innerHTML = instances.map(renderInstance).join("");

    $("#skeleton").hidden = !state.loading;
    $("#emptyState").hidden = !(showList && instances.length === 0);
    $("#listError").hidden = !state.listError;
    $("#updatedAt").textContent = state.loading
      ? "加载中…"
      : state.listError
        ? "未更新"
        : `更新于 ${formatClock(state.updatedAt)}`;

    applyFocus(opts.focus);
  }

  function applyFocus(focus) {
    if (!focus) return;
    requestAnimationFrame(() => {
      let el = null;
      if (focus.id && focus.action) {
        el = $$(`[data-action="${focus.action}"][data-id]`).find((node) => node.dataset.id === focus.id) || null;
      } else if (focus.action === "new") {
        el = $("#newBtn");
      } else if (focus.action === "empty") {
        el = $("#emptyNewBtn");
      } else if (focus.action === "retry") {
        el = $("#retryBtn");
      }
      if (el) el.focus({ preventScroll: true });
    });
  }

  function instanceEl(id) {
    return $$(".instance").find((el) => el.dataset.id === id) || null;
  }

  function highlightNew(id) {
    requestAnimationFrame(() => {
      const el = instanceEl(id);
      if (!el) return;
      el.classList.add("is-new");
      setTimeout(() => el.classList.remove("is-new"), 2100);
    });
  }

  function toggleDetail(id) {
    const next = state.expandedId === id ? null : id;
    state.expandedId = next;
    for (const article of $$(".instance")) {
      const isOpen = article.dataset.id === next;
      const wrap = $(".detail-wrap", article);
      const toggle = $('[data-action="toggle"]', article);
      wrap.dataset.open = String(isOpen);
      if (isOpen) wrap.removeAttribute("inert");
      else wrap.setAttribute("inert", "");
      if (toggle) toggle.setAttribute("aria-expanded", String(isOpen));
    }
    if (next) {
      const article = instanceEl(next);
      if (article) {
        requestAnimationFrame(() => {
          article.scrollIntoView({
            block: "nearest",
            behavior: prefersReduced ? "auto" : "smooth",
          });
        });
      }
    }
  }

  async function copyText(text, btn, message) {
    if (!text) return;
    let ok = false;
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.top = "-1000px";
      area.style.opacity = "0";
      document.body.append(area);
      area.select();
      try {
        ok = document.execCommand("copy");
      } catch {
        ok = false;
      }
      area.remove();
    }
    if (!ok) {
      toast("复制失败，请手动选择文本");
      return;
    }
    toast(message);
    flashCopied(btn);
  }

  function flashCopied(btn) {
    if (!btn) return;
    if (btn.classList.contains("icon-btn")) {
      btn.classList.add("is-copied");
      clearTimeout(btn._copyTimer);
      btn._copyTimer = setTimeout(() => btn.classList.remove("is-copied"), 1200);
      return;
    }
    if (!btn.dataset.original) btn.dataset.original = btn.innerHTML;
    btn.innerHTML = `${icon("check")}已复制`;
    btn.classList.add("is-copied");
    clearTimeout(btn._copyTimer);
    btn._copyTimer = setTimeout(() => {
      if (!btn.isConnected) return;
      btn.innerHTML = btn.dataset.original;
      delete btn.dataset.original;
      btn.classList.remove("is-copied");
    }, 1500);
  }

  let toastTimer = 0;
  function toast(message) {
    const el = $("#toast");
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2400);
  }

  function showDialog(dialog, focusSelector) {
    if (!dialog || dialog.open) return;
    dialog._trigger = document.activeElement;
    dialog.dataset.busy = "false";
    dialog.showModal();
    requestAnimationFrame(() => {
      const target = focusSelector ? dialog.querySelector(focusSelector) : null;
      if (target) target.focus();
    });
  }

  function closeDialog(dialog) {
    if (!dialog || !dialog.open) return;
    if (dialog.dataset.busy === "true" || dialog.dataset.closing === "true") return;
    if (prefersReduced) {
      dialog.close();
      return;
    }

    dialog.dataset.closing = "true";
    dialog.classList.add("is-closing");
    let finished = false;
    let timer = 0;
    const finish = () => {
      if (finished) return;
      finished = true;
      dialog.removeEventListener("animationend", onEnd);
      clearTimeout(timer);
      dialog.classList.remove("is-closing");
      dialog.dataset.closing = "false";
      dialog.close();
    };
    const onEnd = (event) => {
      if (event.target === dialog) finish();
    };
    dialog.addEventListener("animationend", onEnd);
    timer = setTimeout(finish, 260);
  }

  for (const dialog of $$("dialog")) {
    dialog.addEventListener("close", () => {
      const trigger = dialog._trigger;
      dialog._trigger = null;
      dialog.dataset.busy = "false";
      dialog.dataset.closing = "false";
      dialog.classList.remove("is-closing");
      if (trigger && document.contains(trigger)) trigger.focus({ preventScroll: true });
    });
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      closeDialog(dialog);
    });
  }

  function showFieldError(input, error, message) {
    input.setAttribute("aria-invalid", "true");
    error.textContent = message;
    error.hidden = false;
    input.focus();
  }

  function randomId() {
    const chars = "abcdefghijklmnopqrstuvwxyz0123456789";
    let id = "";
    do {
      id = Array.from({ length: 12 }, () => chars[Math.floor(Math.random() * chars.length)]).join("");
    } while (instances.some((inst) => inst.id === id));
    return id;
  }

  function openCreate() {
    if (state.loading || state.listError) return;
    const dialog = $("#createDialog");
    $("#createTitle").textContent = "新建实例";
    $("#createForm").reset();
    $("#createForm").hidden = false;
    $("#createSuccess").hidden = true;
    $("#createNameError").hidden = true;
    $("#createName").removeAttribute("aria-invalid");
    $("#createSubmit").disabled = false;
    $("#createSubmit").textContent = "创建实例";
    state.successInstance = null;
    showDialog(dialog, "#createName");
  }

  function showCreateSuccess(inst) {
    state.successInstance = inst;
    $("#createTitle").textContent = "实例已创建";
    $("#createForm").hidden = true;
    $("#createSuccess").hidden = false;
    $("#createSuccessName").textContent = `「${inst.name}」已经可以连接了。`;
    $("#createSuccessUrl").textContent = `${SERVICE_BASE}/${inst.id}`;
    $("#createSuccessConfig").textContent = configFor(inst);
    requestAnimationFrame(() => $("#createTitle").focus());
  }

  function openRename(inst) {
    $("#renameId").value = inst.id;
    $("#renameName").value = inst.name;
    $("#renameNote").value = inst.note;
    $("#renameNameError").hidden = true;
    $("#renameName").removeAttribute("aria-invalid");
    $("#renameSubmit").disabled = false;
    $("#renameSubmit").textContent = "保存";
    showDialog($("#renameDialog"), "#renameName");
  }

  function openDelete(inst) {
    state.deleteTarget = inst;
    $("#deleteTitle").textContent = `删除「${inst.name}」？`;
    $("#deleteLead").textContent = "这个实例的 MCP 地址会立即失效。";
    $("#deleteAck").checked = false;
    $("#deleteConfirm").disabled = true;
    $("#deleteConfirm").textContent = "删除实例";
    showDialog($("#deleteDialog"), "#deleteAck");
  }

  function renderCheckList() {
    const list = currentChecks();
    const failed = list.filter((check) => !check.ok);
    $("#checkSummary").textContent = failed.length
      ? `${failed.length} 项未通过，先处理再建实例。`
      : `${list.length} 项检查全部通过。`;
    $("#checkList").innerHTML = list.map((check) => `
      <li class="${check.ok ? "" : "is-bad"}">
        ${icon(check.ok ? "check" : "warning")}
        <div>
          <span class="check-name">${esc(check.name)}</span>
          <span class="check-detail">${esc(check.current)}${check.ok ? "" : ` · 需要 ${esc(check.required)}`}</span>
        </div>
        <span class="check-state">${check.ok ? "通过" : "未通过"}</span>
      </li>`).join("");
  }

  function openChecks() {
    renderCheckList();
    showDialog($("#checkDialog"), ".dialog-close");
  }

  async function toggleRun(inst) {
    if (state.starting.has(inst.id) || state.stopping.has(inst.id)) return;

    if (inst.running) {
      state.stopping.add(inst.id);
      render();
      await sleep(550);
      state.stopping.delete(inst.id);
      inst.running = false;
      inst.port = null;
      inst.pid = null;
      inst.lastUsed = null;
      render({ focus: { id: inst.id, action: "toggle-run" } });
      toast(`已停止「${inst.name}」`);
      return;
    }

    state.starting.add(inst.id);
    render();
    await sleep(1200);
    state.starting.delete(inst.id);
    inst.running = true;
    inst.port = 19000 + Math.floor(Math.random() * 99);
    inst.pid = 40000 + Math.floor(Math.random() * 9999);
    inst.lastUsed = Date.now();
    render({ focus: { id: inst.id, action: "toggle-run" } });
    toast(`已启动「${inst.name}」`);
  }

  async function refresh() {
    if (state.loading || state.refreshing) return;
    state.refreshing = true;
    const btn = $("#refreshBtn");
    btn.disabled = true;
    btn.classList.add("is-busy");
    await sleep(500);
    state.listError = false;
    state.loading = false;
    state.refreshing = false;
    state.updatedAt = Date.now();
    btn.disabled = false;
    btn.classList.remove("is-busy");
    render();
    toast("已刷新");
  }

  async function retry() {
    if (state.loading) return;
    state.listError = false;
    state.loading = true;
    render();
    await sleep(650);
    state.loading = false;
    state.updatedAt = Date.now();
    render({ focus: { action: "new" } });
    toast("已重新加载");
  }

  function handleAction(action, id, btn) {
    const inst = instances.find((item) => item.id === id);
    switch (action) {
      case "copy-url":
        copyText(`${SERVICE_BASE}/${id}`, btn, "MCP 地址已复制");
        return;
      case "copy-config":
        if (inst) copyText(configFor(inst), btn, "客户端配置已复制");
        return;
      case "copy-log":
        if (inst) copyText(logPath(inst), btn, "日志目录已复制");
        return;
      case "toggle":
        toggleDetail(id);
        return;
      case "toggle-run":
        if (inst) toggleRun(inst);
        return;
      case "rename":
        if (inst) openRename(inst);
        return;
      case "delete":
        if (inst) openDelete(inst);
        return;
      default:
    }
  }

  document.addEventListener("click", (event) => {
    const actionEl = event.target.closest("[data-action]");
    if (actionEl) {
      event.preventDefault();
      handleAction(actionEl.dataset.action, actionEl.dataset.id, actionEl);
      return;
    }

    const demoEl = event.target.closest("[data-demo]");
    if (demoEl) {
      applyDemo(demoEl.dataset.demo);
      const tools = $("#demoTools");
      if (tools) tools.open = false;
      return;
    }

    const closeEl = event.target.closest("[data-close]");
    if (closeEl) {
      closeDialog(closeEl.closest("dialog"));
      return;
    }

    const copyPath = event.target.closest("[data-copy-path]");
    if (copyPath) {
      copyText(MOCK.home, copyPath, "数据目录已复制");
      return;
    }

    const copyUrl = event.target.closest("[data-copy-success-url]");
    if (copyUrl) {
      copyText($("#createSuccessUrl").textContent, copyUrl, "MCP 地址已复制");
      return;
    }

    const copyConfig = event.target.closest("[data-copy-success-config]");
    if (copyConfig) {
      copyText($("#createSuccessConfig").textContent, copyConfig, "客户端配置已复制");
      return;
    }

    if (event.target instanceof HTMLDialogElement) {
      const rect = event.target.getBoundingClientRect();
      const outside = event.clientX < rect.left || event.clientX > rect.right
        || event.clientY < rect.top || event.clientY > rect.bottom;
      if (outside) closeDialog(event.target);
    }
  });

  $("#newBtn").addEventListener("click", openCreate);
  $("#emptyNewBtn").addEventListener("click", openCreate);
  $("#refreshBtn").addEventListener("click", refresh);
  $("#retryBtn").addEventListener("click", retry);
  $("#checkBadge").addEventListener("click", openChecks);
  $("#checkAlertBtn").addEventListener("click", openChecks);

  $("#createForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const nameInput = $("#createName");
    const name = nameInput.value.trim();
    const note = $("#createNote").value.trim();
    if (!name) {
      showFieldError(nameInput, $("#createNameError"), "名称不能为空。");
      return;
    }
    const dialog = $("#createDialog");
    if (dialog.dataset.busy === "true") return;
    dialog.dataset.busy = "true";
    const submit = $("#createSubmit");
    submit.disabled = true;
    submit.textContent = "创建中…";
    await sleep(550);
    const inst = {
      id: randomId(),
      name,
      note,
      createdAt: Date.now(),
      running: false,
      port: null,
      pid: null,
      lastUsed: null,
    };
    instances.push(inst);
    state.expandedId = null;
    dialog.dataset.busy = "false";
    submit.disabled = false;
    submit.textContent = "创建实例";
    showCreateSuccess(inst);
    render();
    toast(`已创建「${name}」`);
  });

  $("#createDone").addEventListener("click", () => {
    const inst = state.successInstance;
    closeDialog($("#createDialog"));
    if (inst) {
      render({ focus: { id: inst.id, action: "toggle" } });
      highlightNew(inst.id);
    }
  });

  $("#renameForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const id = $("#renameId").value;
    const inst = instances.find((item) => item.id === id);
    if (!inst) return;
    const nameInput = $("#renameName");
    const name = nameInput.value.trim();
    const note = $("#renameNote").value.trim();
    if (!name) {
      showFieldError(nameInput, $("#renameNameError"), "名称不能为空。");
      return;
    }
    const dialog = $("#renameDialog");
    if (dialog.dataset.busy === "true") return;
    dialog.dataset.busy = "true";
    const submit = $("#renameSubmit");
    submit.disabled = true;
    submit.textContent = "保存中…";
    await sleep(400);
    inst.name = name;
    inst.note = note;
    dialog.dataset.busy = "false";
    closeDialog(dialog);
    render({ focus: { id, action: "rename" } });
    toast(`已保存「${name}」`);
  });

  $("#deleteAck").addEventListener("change", (event) => {
    $("#deleteConfirm").disabled = !event.target.checked;
  });

  $("#deleteConfirm").addEventListener("click", async () => {
    const inst = state.deleteTarget;
    const dialog = $("#deleteDialog");
    if (!inst || !$("#deleteAck").checked || dialog.dataset.busy === "true") return;
    dialog.dataset.busy = "true";
    const confirm = $("#deleteConfirm");
    confirm.disabled = true;
    confirm.textContent = "删除中…";
    await sleep(650);
    instances = instances.filter((item) => item.id !== inst.id);
    if (state.expandedId === inst.id) state.expandedId = null;
    dialog.dataset.busy = "false";
    closeDialog(dialog);
    state.deleteTarget = null;
    render({ focus: instances.length ? { action: "new" } : { action: "empty" } });
    toast(`已删除「${inst.name}」`);
  });

  $("#recheckBtn").addEventListener("click", async () => {
    const btn = $("#recheckBtn");
    if (btn.disabled) return;
    btn.disabled = true;
    btn.textContent = "检查中…";
    await sleep(700);
    btn.disabled = false;
    btn.textContent = "重新检查";
    renderCheckList();
    toast("自检已更新");
  });

  for (const [inputSel, errorSel] of [
    ["#createName", "#createNameError"],
    ["#renameName", "#renameNameError"],
  ]) {
    const input = $(inputSel);
    const error = $(errorSel);
    input.addEventListener("input", () => {
      if (!error.hidden) {
        error.hidden = true;
        input.removeAttribute("aria-invalid");
      }
    });
  }

  function applyDemo(kind) {
    if (kind === "normal") {
      state.loading = false;
      state.listError = false;
      state.healthFailed = false;
      if (instances.length === 0) instances = seed();
      state.updatedAt = Date.now();
      render();
      toast("已恢复");
      return;
    }
    if (kind === "empty") {
      instances = [];
      state.expandedId = null;
      state.loading = false;
      state.listError = false;
      state.healthFailed = false;
      state.updatedAt = Date.now();
      render({ focus: { action: "empty" } });
      return;
    }
    if (kind === "loading") {
      state.loading = true;
      state.listError = false;
      state.healthFailed = false;
      render();
      return;
    }
    if (kind === "error") {
      state.loading = false;
      state.listError = true;
      state.healthFailed = false;
      render({ focus: { action: "retry" } });
      return;
    }
    if (kind === "health") {
      state.loading = false;
      state.listError = false;
      state.healthFailed = true;
      render();
      toast("已模拟 Chrome 未安装");
      return;
    }
    if (kind === "reset") {
      instances = seed();
      state.expandedId = null;
      state.starting.clear();
      state.stopping.clear();
      state.loading = false;
      state.listError = false;
      state.healthFailed = false;
      state.updatedAt = Date.now();
      render();
      toast("演示数据已重置");
    }
  }

  $("#listen").textContent = MOCK.listen;
  render();
})();
