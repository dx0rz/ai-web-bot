const form = document.querySelector('#demo-form');
const input = document.querySelector('#demo-input');
const button = document.querySelector('#demo-send');
const counter = document.querySelector('#demo-count');
const transcript = document.querySelector('#demo-transcript');
const statusLine = document.querySelector('#demo-status');
let used = Number(counter.dataset.used);
const limit = Number(counter.dataset.limit);
function updateCount() {
  counter.textContent = `${used} / ${limit} demo messages used`;
  if (used >= limit) {
    statusLine.textContent = "You've used your three demo messages.";
    input.disabled = button.disabled = true;
  }
}
function message(role, text) {
  const node = document.createElement('article');
  node.className = `demo-message ${role}`;
  const label = document.createElement('span');
  label.textContent = role === 'guest' ? 'You' : 'AI Web Bot';
  const content = document.createElement('div');
  content.dir = 'auto'; content.textContent = text;
  node.append(label, content); transcript.append(node);
  return content;
}
updateCount();
form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || button.disabled) return;
  button.disabled = input.disabled = true;
  statusLine.textContent = 'Sending…';
  try {
    const response = await fetch('/demo/stream', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({message: text})});
    if (!response.ok || !response.body) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : 'The demo is unavailable right now.');
    }
    document.querySelector('.demo-empty')?.remove();
    message('guest', text);
    const answer = message('assistant', '');
    input.value = '';
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '', complete = false;
    while (true) {
      const part = await reader.read();
      if (part.done) break;
      buffer += decoder.decode(part.value, {stream: true});
      const lines = buffer.split('\n\n');
      buffer = lines.pop();
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const item = JSON.parse(line.slice(6));
        if (item.type === 'meta') { used = item.used; counter.textContent = `${used} / ${limit} demo messages used`; }
        if (item.type === 'token') answer.textContent += item.value;
        if (item.type === 'error') { answer.textContent = item.message; complete = true; }
        if (item.type === 'done') complete = true;
      }
    }
    statusLine.textContent = complete ? '' : 'The reply was interrupted.';
  } catch (error) {
    statusLine.textContent = error instanceof TypeError ? 'Could not connect. Please try again.' : error.message;
  } finally {
    button.disabled = input.disabled = used >= limit;
    updateCount();
    if (!input.disabled) input.focus();
  }
});
