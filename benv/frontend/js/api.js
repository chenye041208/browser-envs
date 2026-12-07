// api.js —— 接口封装：超时、错误码转中文、网络失败处理。不碰 DOM。

const TIMEOUTS = { list: 10_000, mutate: 15_000, run: 40_000, health: 20_000 };

const MESSAGES = {
  name_required: '名称不能为空。',
  not_found: '实例不存在，可能已被删除；刷新列表再看看。',
  child_failed: '启动失败，具体原因记在日志目录里。',
  invalid_json: '请求格式不对，重试一次；还不行就看一眼服务日志。',
  method_not_allowed: '这个操作服务不支持，刷新页面再试。',
};

const FALLBACK = {
  http: '服务内部错误，看一眼服务窗口的日志。',
  network: '连不上服务，确认 python -m benv serve 还在运行。',
  timeout: '请求超时，服务可能正忙；稍后再试。',
  parse: '服务返回的内容看不懂，可能版本不匹配；刷新页面再试。',
};

export class ApiError extends Error {
  constructor(code, kind = 'http') {
    super(MESSAGES[code] || FALLBACK[kind] || FALLBACK.http);
    this.name = 'ApiError';
    this.code = code || null;
    this.kind = kind;
  }
}

async function readBody(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return { __unparsed: true };
  }
}

async function request(path, { method = 'GET', body, timeout = TIMEOUTS.mutate } = {}) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeout);

  try {
    const response = await fetch(path, {
      method,
      signal: controller.signal,
      cache: 'no-store',
      headers: body === undefined ? undefined : { 'content-type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await readBody(response);
    if (!response.ok) {
      const code = data && typeof data.error === 'string' ? data.error : null;
      throw new ApiError(code, 'http');
    }
    if (data && data.__unparsed) throw new ApiError(null, 'parse');
    return data;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (timedOut) throw new ApiError(null, 'timeout');
    throw new ApiError(null, 'network');
  } finally {
    clearTimeout(timer);
  }
}

export function listInstances() {
  return request('/api/instances', { timeout: TIMEOUTS.list });
}

export function getHealth() {
  return request('/api/health', { timeout: TIMEOUTS.health });
}

export function createInstance({ name, note }) {
  return request('/api/instances', { method: 'POST', body: { name, note } });
}

export function updateInstance(id, patch) {
  return request(`/api/instances/${encodeURIComponent(id)}`, { method: 'PATCH', body: patch });
}

export function deleteInstance(id) {
  return request(`/api/instances/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export function startInstance(id) {
  return request(`/api/instances/${encodeURIComponent(id)}/start`, {
    method: 'POST',
    timeout: TIMEOUTS.run,
  });
}

export function stopInstance(id) {
  return request(`/api/instances/${encodeURIComponent(id)}/stop`, {
    method: 'POST',
    timeout: TIMEOUTS.run,
  });
}
