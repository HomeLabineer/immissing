// Takes the README's screenshots from the panel with made-up people.
// Needs the panel running (`npm run dev` in web/), Chromium, and ffmpeg for the .webp files.
//   node scripts/screenshots.mjs [folder]        CHROMIUM=/path/to/browser to pick one
import { execFileSync, spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const site = 'http://127.0.0.1:5199';
const out = process.argv[2] ?? new URL('../docs/images', import.meta.url).pathname;
const wide = { width: 1280, height: 800 };

const shots = [
  { name: 'users', path: '/users', size: wide },
  { name: 'person', path: '/users/walt', size: { ...wide, height: 900 } },
  { name: 'messages', path: '/messages', size: { ...wide, height: 900 } },
  { name: 'rules', path: '/rules', size: wide },
  { name: 'history', path: '/history', size: wide },
  { name: 'devices', path: '/devices', size: wide },
  { name: 'dark', path: '/users', size: wide, dark: true },
];

const profile = mkdtempSync(join(tmpdir(), 'immissing-shots-'));
const port = 9333;
const browser = spawn(process.env.CHROMIUM ?? 'chromium-browser', ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run', '--hide-scrollbars', 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

try {
  let page;
  for (let i = 0; i < 50 && !page; i++) {
    await sleep(200);
    page = await fetch(`http://127.0.0.1:${port}/json`).then((r) => r.json()).then((l) => l.find((t) => t.type === 'page')).catch(() => undefined);
  }
  if (!page) throw new Error("The browser didn't start");
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((done) => (socket.onopen = done));
  let id = 0;
  const waiting = new Map();
  socket.onmessage = ({ data }) => {
    const answer = JSON.parse(data);
    waiting.get(answer.id)?.(answer);
  };
  const send = (method, params = {}) =>
    new Promise((done, fail) => {
      waiting.set(++id, (a) => (a.error ? fail(new Error(`${method}: ${a.error.message}`)) : done(a.result)));
      socket.send(JSON.stringify({ id, method, params }));
    });
  const run = async (expression) => {
    const { result, exceptionDetails } = await send('Runtime.evaluate', { expression, awaitPromise: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
    return result.value;
  };

  mkdirSync(out, { recursive: true });
  await send('Emulation.setTimezoneOverride', { timezoneId: 'Etc/UTC' });
  for (const { name, path, size, dark } of shots) {
    await send('Emulation.setDeviceMetricsOverride', { mobile: false, ...size, deviceScaleFactor: 2 });
    await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: dark ? 'dark' : 'light' }] });
    await send('Page.navigate', { url: site + path });
    await sleep(500);
    for (let i = 0; i < 60 && !(await run("!!document.querySelector('main h1, h1') && document.fonts.status === 'loaded'")); i++) await sleep(250);
    // The preview's banner isn't there in the real thing
    await run("[...document.querySelectorAll('div.text-center')].filter(d => d.textContent.trim().startsWith('Preview with made-up people')).forEach(d => d.remove())");
    await sleep(500);
    const { data } = await send('Page.captureScreenshot', { format: 'png' });
    const png = join(profile, `${name}.png`);
    writeFileSync(png, Buffer.from(data, 'base64'));
    execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', png, '-c:v', 'libwebp', '-quality', '88', join(out, `${name}.webp`)]);
    console.log(name);
  }
  socket.close();
} finally {
  browser.kill();
  // Its helpers take a moment to let go of the folder
  await sleep(1500);
  rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 300 });
}
