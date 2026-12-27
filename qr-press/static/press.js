const form = document.querySelector('#studio');
const button = document.querySelector('#make');
const statusLine = document.querySelector('#status');
const image = document.querySelector('#print');
const download = document.querySelector('#download');
let objectUrl;

form.addEventListener('input', () => {
  download.hidden = true;
  statusLine.textContent = 'Settings changed. Create a new print to save it.';
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (button.disabled) return;
  const data = Object.fromEntries(new FormData(form));
  data.seed = data.seed === '' ? null : Number(data.seed);
  for (const field of form.elements) field.disabled = true;
  download.hidden = true;
  statusLine.textContent = 'Printing and checking both sizes…';
  try {
    const response = await fetch('/print', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.error || 'Request failed. Please try again.');
    }
    if (response.headers.get('Content-Type') !== 'image/png') throw new Error('Expected a PNG.');
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = URL.createObjectURL(await response.blob());
    image.src = download.href = objectUrl;
    image.alt = 'Verified QR print for ' + data.url;
    const seed = response.headers.get('X-Seed');
    document.querySelector('#edition').textContent = 'Seed ' + seed;
    download.hidden = false;
    statusLine.textContent = 'Decoded at two sizes · ' + response.headers.get('X-Ink') + '% ink';
    if (matchMedia('(max-width:750px)').matches) image.scrollIntoView({block:'center'});
  } catch (e) {
    statusLine.textContent = e.message;
  } finally {
    for (const field of form.elements) field.disabled = false;
  }
});
