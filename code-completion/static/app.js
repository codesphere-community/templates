'use strict';

const byId = id => document.getElementById(id);
const editor = byId('code');
const sample = byId('sample');
const feedback = byId('feedback');
const examples = {
  area: ['def area(width, height):\n    return ', '\n\nassert area(3, 4) == 12'],
  temp: ['def celsius_to_fahrenheit(c):\n    return ', '\n\nassert celsius_to_fahrenheit(0) == 32'],
  double: ['function double(n) {\n  return ', ';\n}\n\nconsole.log(double(7));'],
  blank: ['', '']
};

let original = '';
let selected = 'area';
let proposal = null;
let previous = null;
let active = null;

function gap() {
  const start = editor.selectionStart;
  const end = editor.selectionEnd;
  return { start, end, prefix: editor.value.slice(0, start), suffix: editor.value.slice(end) };
}

function same(a, b) {
  return a.start === b.start && a.end === b.end && a.prefix === b.prefix && a.suffix === b.suffix;
}

function preview(message) {
  const { prefix, suffix, start, end } = gap();
  const left = prefix.split('\n');
  byId('cursor').textContent = 'Line ' + left.length + ', column ' + (left.at(-1).length + 1)
    + (end > start ? ' · ' + (end - start) + ' selected' : '');
  byId('before').textContent = left.slice(-2).join('\n').slice(-240);
  byId('after').textContent = suffix.split('\n').slice(0, 3).join('\n').slice(0, 240);
  byId('middle').textContent = proposal ? proposal.text : (active ? '…' : '▏');
  byId('speed').textContent = proposal ? (proposal.ms / 1000).toFixed(2) + ' s' : '';
  byId('insert').hidden = !proposal;
  byId('insert').textContent = end > start ? 'Replace selection' : 'Insert code';
  byId('discard').hidden = !proposal && !active;
  byId('discard').textContent = active ? 'Cancel' : 'Discard';
  byId('suggest').hidden = !!proposal || !!active;
  byId('options').hidden = !!proposal;
  byId('limit').disabled = !!active;
  byId('undo').disabled = !previous;
  feedback.textContent = message || (end > start
    ? 'Only the selected text will be replaced.'
    : 'The gold marker shows where the suggestion will go.');
}

function discard(message) {
  active?.abort();
  active = null;
  proposal = null;
  preview(message);
}

function refreshEditor() {
  const lineCount = editor.value.split('\n').length;
  byId('lines').textContent = Array.from({ length: lineCount }, (_, n) => n + 1).join('\n');
  byId('lines').scrollTop = editor.scrollTop;
  discard();
}

function loadExample() {
  if (editor.value !== original && !window.confirm('Replace the current code with this example?')) {
    sample.value = selected;
    return;
  }
  selected = sample.value;
  const [left, right] = examples[selected];
  original = left + right;
  editor.value = original;
  previous = null;
  editor.setSelectionRange(left.length, left.length);
  refreshEditor();
}

async function suggest() {
  if (active || proposal) return;
  const target = gap();
  if (!(target.prefix + target.suffix).trim()) {
    preview('Add code on either side of the cursor first.');
    return;
  }
  const request = new AbortController();
  active = request;
  preview('Generating in your workspace…');
  const timeout = setTimeout(() => request.abort(), 90000);
  try {
    const response = await fetch('/complete', {
      method: 'POST', signal: request.signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prefix: target.prefix, suffix: target.suffix, limit: Number(byId('limit').value) })
    });
    const data = await response.json();
    if (active !== request) return;
    active = null;
    if (!same(target, gap())) return discard('The cursor moved. Request a fresh suggestion.');
    if (!response.ok) return preview(data.error || 'Check the model and try again.');
    if (!data.text?.trim()) return preview('No insertion suggested. Try more context or a different cursor position.');
    proposal = { ...target, text: data.text, ms: data.ms };
    preview('Review the highlighted code. Nothing has been run.');
    byId('insert').focus({ preventScroll: true });
  } catch {
    if (active === request) discard('The model did not respond. Check the workspace and retry.');
  } finally {
    clearTimeout(timeout);
  }
}

function insert() {
  if (!proposal) return;
  if (!same(proposal, gap())) return discard('The cursor moved. Request a fresh suggestion.');
  previous = { value: editor.value, start: proposal.start, end: proposal.end };
  editor.setRangeText(proposal.text, proposal.start, proposal.end, 'end');
  refreshEditor();
  editor.focus({ preventScroll: true });
  feedback.textContent = 'Inserted. Use Undo insert to restore the previous code.';
}

byId('undo').onclick = () => {
  if (!previous) return;
  editor.value = previous.value;
  editor.setSelectionRange(previous.start, previous.end);
  previous = null;
  refreshEditor();
  editor.focus({ preventScroll: true });
};
byId('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(editor.value);
    feedback.textContent = 'Code copied.';
  } catch {
    feedback.textContent = 'Clipboard unavailable. Select the code and copy it manually.';
  }
};
byId('suggest').onclick = suggest;
byId('insert').onclick = insert;
byId('discard').onclick = () => discard('Suggestion discarded.');
sample.onchange = loadExample;
editor.oninput = () => { previous = null; refreshEditor(); };
editor.onscroll = () => { byId('lines').scrollTop = editor.scrollTop; };
function moved() {
  if (proposal && !same(proposal, gap())) discard('The cursor moved. Request a fresh suggestion.');
  else if (!proposal && !active) preview();
}
for (const event of ['click', 'keyup', 'select', 'selectionchange']) editor.addEventListener(event, moved);
document.addEventListener('keydown', event => {
  if (event.isComposing || event.repeat) return;
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
    event.preventDefault();
    proposal ? insert() : suggest();
  } else if (event.key === 'Escape' && (proposal || active)) {
    discard('Suggestion discarded.');
  }
});
loadExample();
fetch('/health').then(response => response.json()).then(data => {
  byId('health').textContent = data.model.split('/').pop() + ' online';
  byId('health').parentNode.classList.add('ready');
}).catch(() => { byId('health').textContent = 'Model unavailable'; });
