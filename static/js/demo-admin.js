const form = document.querySelector('#demo-controls');
const summary = document.querySelector('#demo-summary');
const cap = document.querySelector('#demo-cap');
const paused = document.querySelector('#demo-paused');
const save = document.querySelector('#demo-save');
const statusLine = document.querySelector('#demo-admin-status');
const recent = document.querySelector('#demo-attempts');
function timestamp(iso) { return new Date(iso.includes('Z') || /[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`).toLocaleString(); }
async function request(options = {}) {
  const r = await fetch('/api/admin/demo', {cache: 'no-store', ...options});
  if (!r.ok) throw new Error('Could not access the controls. Sign in as an admin and retry.');
  return r.json();
}
async function refresh() {
  try {
    const data = await request();
    summary.textContent = `${data.used} / ${data.cap} reserved today (${data.day} UTC). ${data.paused ? 'Paused' : 'Open to requests within the cap'}.`;
    cap.value = data.cap; cap.max = data.hard_cap; paused.checked = data.paused;
    cap.disabled = paused.disabled = save.disabled = false;
    document.querySelector('#demo-last-error').textContent = data.last_error ?
      `Last error: ${data.last_error.status.replaceAll('_', ' ')} · ${timestamp(data.last_error.created_at)}` : 'No recent errors.';
    recent.replaceChildren();
    for (const item of data.recent) {
      const li = document.createElement('li');
      li.textContent = `${timestamp(item.created_at)} · ${item.status.replaceAll('_', ' ')}`;
      recent.append(li);
    }
  } catch (error) { statusLine.textContent = error.message; }
}
form.addEventListener('submit', async (event) => {
  event.preventDefault(); save.disabled = true;
  try {
    await request({method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({cap: Number(cap.value), paused: paused.checked})});
    statusLine.textContent = 'Controls saved.'; await refresh();
  } catch (error) { statusLine.textContent = error.message; }
  finally { save.disabled = false; }
});
document.querySelector('#demo-refresh').addEventListener('click', refresh);
refresh();
