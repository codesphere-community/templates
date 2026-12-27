// npm install --no-save --package-lock=false --ignore-scripts jsdom@26.1.0
// node --test test_ui.cjs
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { JSDOM } = require('jsdom');

const read = name => fs.readFileSync(__dirname + '/static/' + name, 'utf8');

function fixture(t, complete) {
  const { window } = new JSDOM(read('index.html'), { runScripts: 'outside-only' });
  t.after(async () => {
    // Let textarea selection events posted by setSelectionRange finish.
    await new Promise(resolve => setTimeout(resolve, 0));
    window.close();
  });
  window.fetch = async (path, options) => ({
    ok: true,
    json: async () => path === '/health' ? { model: 'test/fixture' } : complete(JSON.parse(options.body))
  });
  window.eval(read('app.js'));
  const get = id => window.document.getElementById(id);
  return { get, window, editor: get('code') };
}

test('preview sends both sides of the cursor, then inserts and undoes', async t => {
  let request;
  const { get, editor } = fixture(t, body => {
    request = body;
    return { text: 'width * height', ms: 100 };
  });
  const original = editor.value;
  await get('suggest').onclick();
  assert.equal(request.prefix, 'def area(width, height):\n    return ');
  assert.equal(request.suffix, '\n\nassert area(3, 4) == 12');
  assert.equal(editor.value, original);
  assert.equal(get('middle').textContent, 'width * height');
  get('insert').click();
  assert.equal(editor.value, request.prefix + 'width * height' + request.suffix);
  get('undo').click();
  assert.equal(editor.value, original);
});

test('replacement treats output as plain text and restores the selected range', async t => {
  const { get, editor } = fixture(t, () => ({ text: '<b>sample</b>', ms: 0 }));
  editor.setSelectionRange(4, 8);
  const old = editor.value;
  await get('suggest').onclick();
  assert.equal(get('middle').childElementCount, 0);
  get('insert').click();
  assert.equal(editor.value, old.slice(0, 4) + '<b>sample</b>' + old.slice(8));
  get('undo').click();
  assert.deepEqual([editor.selectionStart, editor.selectionEnd], [4, 8]);
});

test('moving the cursor prevents a stale insert', async t => {
  const { get, editor } = fixture(t, () => ({ text: 'ignore', ms: 0 }));
  const original = editor.value;
  await get('suggest').onclick();
  editor.setSelectionRange(0, 0);
  get('insert').click();
  assert.equal(editor.value, original);
  assert.equal(get('insert').hidden, true);
});

test('editing during a request invalidates even a late response', async t => {
  const { get, window, editor } = fixture(t, () => ({ text: 'stale', ms: 0 }));
  const pending = get('suggest').onclick();
  editor.value = 'different';
  editor.dispatchEvent(new window.Event('input'));
  await pending;
  assert.equal(get('insert').hidden, true);
  assert.equal(editor.value, 'different');
});
