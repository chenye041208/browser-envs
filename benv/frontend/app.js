// 临时脚本：M3 会按 blockfirst-ui 重做
const listBody = document.querySelector('#list tbody');
const meta = document.querySelector('#meta');

async function refresh() {
  const res = await fetch('/api/instances');
  const data = await res.json();
  listBody.innerHTML = '';
  for (const inst of data.instances) {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${escapeHtml(inst.name)}<br><small>${escapeHtml(inst.note || '')}</small></td>
      <td><code>${inst.id}</code></td>
      <td class="${inst.running ? 'on' : 'off'}">${inst.running ? '运行中' : '已停止'}</td>
      <td><code>${inst.url}</code></td>
      <td><button data-id="${inst.id}" data-act="delete">删除</button></td>`;
    listBody.appendChild(tr);
  }
  meta.textContent = `${data.instances.length} 个实例`;
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

document.querySelector('#create').addEventListener('submit', async (event) => {
  event.preventDefault();
  const name = document.querySelector('#name').value;
  const note = document.querySelector('#note').value;
  await fetch('/api/instances', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ name, note }),
  });
  document.querySelector('#name').value = '';
  document.querySelector('#note').value = '';
  await refresh();
});

listBody.addEventListener('click', async (event) => {
  const button = event.target.closest('button[data-act="delete"]');
  if (!button) return;
  await fetch(`/api/instances/${button.dataset.id}`, { method: 'DELETE' });
  await refresh();
});

refresh();
