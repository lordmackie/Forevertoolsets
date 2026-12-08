// Page snapshots (ticket agent-review/05): the site's pages in headless Chromium, through Playwright.
//
//   node tools/page_snapshot.mjs                          # this tree's site/ only: content hashes and integration checks
//   node tools/page_snapshot.mjs --base <rev> --out DIR   # also <rev>'s site/ (a temporary git worktree): what changed
//   options: --json FILE (the result; default stdout), --python EXE (for payloads.py; default py on Windows, else python3)
//
// Three parts, all on one machine and one Chromium:
//   content      Each view's text, hashed. Build Calculator: one FTS1 build code per case of the golden payload builder
//                (tools/golden/payloads.py: fill talents, best gear) at levels 20, 40 and 60, loaded through the build
//                code box, Calculate pressed, the Results panel hashed; plus calc/import, a code pasted into the import
//                box by hand. DPS Charts: every list on the DPS, TPS and HPS tabs, hashed as drawn.
//   integration  The combined site/index.html: each tab loads its tool, no console errors, no failed requests,
//                switching tabs keeps each tool's selections, and a #build-calculator style link opens that tab.
//                Checked on this tree only. Any failure fails the run (exit 1).
//   pixels       (with --base) Screenshots of a fixed list of views at 1280 and 390 wide, on both sides, compared
//                pixel for pixel with no tolerance. DIR/index.html shows only the views that differ, before and after.
//                Pixel changes never fail the run; verify.py lists them.
//
// The pages are served from disk through Playwright's request routing (no server, no port). Google Fonts are blocked
// on every run, so every run uses the same fallback font; that blocked request is not a failed request. Any other
// request outside the site is blocked and counts as failed.
// Exit codes: 0 ran and integration passed, 1 integration failed, 2 could not run (Playwright or Chromium missing,
// git or Python failed).
// The view names are what a ticket's `pages:` line matches (docs/agents/issue-tracker.md). A ticket that adds a page
// view or control adds its view here, in the same ticket (CLAUDE.md).
import { readFileSync, writeFileSync, existsSync, statSync, mkdirSync, rmSync, mkdtempSync, copyFileSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const ORIGIN = 'http://snapshot.test';
const INSTALL = 'cd tools && npm ci && npx playwright install chromium';
const FONT_HOSTS = ['fonts.googleapis.com', 'fonts.gstatic.com'];
const WIDTHS = [1280, 390];
const HEIGHT = { 1280: 900, 390: 844 };
const LEVELS = [20, 40, 60];
// The three calculator builds screenshotted: one damage, one healer, one tank.
const PIXEL_BUILDS = ['calc/fury-warrior/L60', 'calc/holy-priest/L40', 'calc/feral-tank-druid/L20'];
// Gear Finder states screenshotted besides its default: [name, localStorage, tick "keep my best armor type"].
const GEAR_STATES = [
  ['gear/beast-mastery-hunter-L25-horde', { 'wf-cls': 'Hunter', 'wf-spec': 'beast-mastery-hunter', 'wf-lvl': '25', 'wf-fac': '2' }, false],
  ['gear/holy-priest-L50-keep-armor', { 'wf-cls': 'Priest', 'wf-spec': 'holy-priest', 'wf-lvl': '50', 'wf-fac': '0' }, true],
];
const CHART_LISTS = { dps: ['st', 'aoe', 'saoe'], tps: ['tst', 'taoe'], hps: ['hps', 'oom'] };
const CHART_NAMES = { st: 'st', aoe: 'aoe', saoe: 'saoe', tst: 'st', taoe: 'aoe', hps: 'hps', oom: 'oom' };
const TIMEOUT = 180000;

// ---------- arguments ----------
const args = { base: null, out: null, json: null,
  python: process.env.PYTHON || (process.platform === 'win32' ? 'py' : 'python3') };
for (let i = 2; i < process.argv.length; i++) {
  const a = process.argv[i];
  if (['--base', '--out', '--json', '--python'].includes(a)) args[a.slice(2)] = process.argv[++i];
  else { console.error(`page_snapshot: unknown argument ${a}`); process.exit(2); }
}
const fail = msg => { console.error(`page_snapshot: ${msg}`); process.exit(2); };

let chromium;
try { ({ chromium } = await import('playwright')); }
catch (e) { fail(`Playwright is not installed. Install it with: ${INSTALL}`); }

// ---------- the build codes ----------
// One FTS1 code per payloads.py case (class, role, primary tree) and level: its fill talents and its best gear,
// named calc/<spec key>/L<level> (verify.py's GOLDEN_SPEC; the Shaman tank is enhancement-shaman-tank).
const PY = `
import json, sys
sys.path.insert(0, 'tools'); sys.path.insert(0, 'tools/golden')
import payloads as P
from verify import GOLDEN_SPEC
P.gear_entry = lambda it, C, slot: {'slot': slot, 'id': it[C.id]}
out = []
for cls, role, tr, tr2, arch, two in P.CASES:
    c = cls.lower()
    spec = GOLDEN_SPEC[(cls, role, tr)] + ('-tank' if (cls, role) == ('Shaman', 'tank') else '')
    for L in json.loads(sys.argv[1]):
        g = {}
        for e in P.pick_gear(c, L, arch, two):
            s = e['slot']
            if s in ('Finger', 'Trinket'):
                s = s + (' 1' if s + ' 1' not in g else ' 2')
            g[s] = e['id']
        out.append(['calc/%s/L%d' % (spec, L), dict(c=c, r=role, t=P.talents_fill(c, [tr, tr2], L - 9), g=g)])
print(json.dumps(out))
`;
function buildCodes(levels) {
  const r = spawnSync(args.python, ['-c', PY, JSON.stringify(levels)], { cwd: ROOT, encoding: 'utf8', maxBuffer: 64 << 20 });
  if (r.error || r.status) fail(`could not build the calculator codes with ${args.python}: ${r.error || r.stderr.trim().split('\n').slice(-3).join(' ')}`);
  return JSON.parse(r.stdout).map(([name, d]) => [name, 'FTS1.' + Buffer.from(JSON.stringify(d), 'utf8').toString('base64url')]);
}

// ---------- serving a site/ folder ----------
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.wasm': 'application/wasm', '.txt': 'text/plain; charset=utf-8',
  '.jpg': 'image/jpeg', '.png': 'image/png', '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.zip': 'application/zip' };

async function newContext(browser, site, width, log, storage) {
  const ctx = await browser.newContext({ viewport: { width, height: HEIGHT[width] }, deviceScaleFactor: 1,
    reducedMotion: 'reduce', locale: 'en-US', timezoneId: 'UTC', colorScheme: 'dark' });
  await ctx.route('**/*', async route => {
    const u = new URL(route.request().url());
    if (u.origin !== ORIGIN) {
      if (!FONT_HOSTS.includes(u.hostname)) log.outside.push(u.href);
      return route.abort('blockedbyclient');
    }
    let p = path.normalize(path.join(site, decodeURIComponent(u.pathname)));
    if (!p.startsWith(site)) return route.fulfill({ status: 403, body: '' });
    if (existsSync(p) && statSync(p).isDirectory()) p = path.join(p, 'index.html');
    if (!existsSync(p)) return route.fulfill({ status: 404, body: 'not found' });
    return route.fulfill({ status: 200, body: readFileSync(p),
      headers: { 'content-type': MIME[path.extname(p).toLowerCase()] || 'application/octet-stream', 'cache-control': 'no-store' } });
  });
  await ctx.addInitScript(() => { window.addEventListener('error', () => { window.__snapshotError = 1; }); });
  if (storage) await ctx.addInitScript(s => { for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v); }, storage);
  return ctx;
}

function watch(page, log) {
  page.on('console', m => {
    const where = m.location().url || '';
    if (m.type() !== 'error' || FONT_HOSTS.some(h => where.startsWith(`https://${h}/`))) return;   // the blocked fonts
    log.console.push(`${m.text()} (${where || 'page'})`);
  });
  page.on('pageerror', e => log.console.push(`uncaught: ${e.message}`));
  page.on('requestfailed', r => {
    const u = new URL(r.url());
    if (u.origin === ORIGIN) log.failed.push(`${r.url()} (${r.failure()?.errorText})`);
  });
  page.on('response', r => { if (r.status() >= 400) log.failed.push(`${r.url()} (HTTP ${r.status()})`); });
}

const newLog = () => ({ console: [], failed: [], outside: [] });
const sha = s => createHash('sha256').update(s).digest('hex').slice(0, 16);

// ---------- pages ----------
async function calcReady(frame) {
  // done when the engine says ready or failed, or at once when the page's own script threw (it would never say)
  await frame.waitForFunction(() => window.__snapshotError || /load (ok|err)/.test(document.getElementById('load')?.className || ''),
    null, { timeout: TIMEOUT });
  return frame.evaluate(() => !window.__snapshotError && document.getElementById('load').className.includes('ok'));
}

// Load a code through the build code box, press Calculate, wait for the Results panel. Returns its text.
async function calcRun(page, code) {
  return page.evaluate(async code => {
    const $ = id => document.getElementById(id);
    $('paste').value = code; $('loadcode').click();
    if ($('loadmsg').textContent !== 'Build loaded') return `(code not loaded: ${$('loadmsg').textContent})`;
    $('out').textContent = '\u0000';
    $('calc').click();
    const t0 = Date.now();
    while ($('out').textContent === '\u0000' || $('calc').textContent !== 'Calculate') {
      if (Date.now() - t0 > 120000) return '(timed out)';
      await new Promise(r => setTimeout(r, 10));
    }
    $('loadmsg').textContent = ''; window.scrollTo(0, 0);
    return $('out').innerText;
  }, code);
}

async function shot(page, file) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: file, fullPage: true, animations: 'disabled', caret: 'hide' });
}

// One side: content hashes (1280 wide) and, when shotDir is set, the screenshots at every width.
async function side(browser, site, codes, shotDir) {
  const views = {}, texts = {}, errors = [], log = newLog();
  const keep = (name, text) => { views[name] = sha(text); texts[name] = text; };
  const snap = async (name, width, page) => { if (shotDir) await shot(page, path.join(shotDir, `${name.replace(/\//g, '~')}@${width}.png`)); };
  // A view that cannot be read (say a control this side does not have) gets a text that says so, not a crash: the
  // merge-base may lack what the branch adds, and the other way round.
  const failed = e => `(view failed: ${String(e && e.message || e).split('\n')[0]})`;
  const guard = async (what, fn) => { try { await fn(); } catch (e) { errors.push(`${what}: ${failed(e)}`); } };
  for (const width of shotDir ? WIDTHS : [WIDTHS[0]]) {
    const content = width === WIDTHS[0];
    // Build Calculator
    let ctx = await newContext(browser, site, width, log), page = await ctx.newPage();
    watch(page, log);
    page.setDefaultTimeout(15000);
    await guard('calc', async () => {
      await page.goto(`${ORIGIN}/calc/index.html`);
      const ok = await calcReady(page).catch(e => (errors.push(`calc: ${e.message.split('\n')[0]}`), false));
      if (!ok) errors.push(`calc: the calculator engine did not load (${await page.locator('#load').innerText().catch(() => '?')})`);
      await snap('calc/default', width, page);
      for (const [name, code] of codes) {
        if (!content && !PIXEL_BUILDS.includes(name)) continue;
        const text = ok ? await calcRun(page, code).catch(failed) : '(engine not loaded)';
        if (content) keep(name, text);
        if (PIXEL_BUILDS.includes(name)) await snap(name, width, page);
      }
      if (content) {                        // calc/import: by hand, as a player would, through the visible import box
        const [, code] = codes.find(([n]) => n === PIXEL_BUILDS[0]);
        keep('calc/import', await (async () => {
          await page.locator('#dbg > summary').click();
          await page.locator('#paste').fill(code);
          await page.locator('#loadcode').click();
          const msg = await page.locator('#loadmsg').innerText();
          const back = await page.locator('#code').inputValue();
          return `${msg}\n${back === code ? 'same code' : 'code changed: ' + back}\n${ok ? await calcRun(page, code) : ''}`;
        })().catch(failed));
      }
    });
    await ctx.close();
    // DPS Charts
    ctx = await newContext(browser, site, width, log); page = await ctx.newPage();
    watch(page, log);
    page.setDefaultTimeout(15000);
    await guard('charts', async () => {
      await page.goto(`${ORIGIN}/charts/index.html`);
      await page.waitForLoadState('load');
      for (const [tab, lists] of Object.entries(CHART_LISTS)) {
        const clicked = await page.locator(`#t-${tab}`).click().then(() => true, failed);
        if (content) for (const id of lists)
          keep(`charts/${tab}/${CHART_NAMES[id]}`, clicked === true ? await page.locator(`#${id}`).innerText().catch(failed) : clicked);
        await snap(`charts/${tab}`, width, page);
      }
    });
    await ctx.close();
    // Gear Finder (pixels only; tools/gear_snapshot.mjs hashes its content)
    if (shotDir) {
      for (const [name, storage, keep] of [['gear/default', null, false], ...GEAR_STATES]) {
        ctx = await newContext(browser, site, width, log, storage); page = await ctx.newPage();
        watch(page, log);
        page.setDefaultTimeout(15000);
        await guard(name, async () => {
          await page.goto(`${ORIGIN}/gear/index.html`);
          await page.waitForFunction(() => !document.querySelector('#out .empty') || document.getElementById('summary')?.textContent, null, { timeout: TIMEOUT });
          if (keep) await page.locator('#keeparmor').check();
          await snap(name, width, page);
        });
        await ctx.close();
      }
    }
  }
  return { views, texts, errors, log };
}

// The first line that differs, before and after, for the report.
function firstDiff(a = '', b = '') {
  const x = a.split('\n'), y = b.split('\n');
  let i = 0;
  while (i < x.length && i < y.length && x[i] === y[i]) i++;
  const cut = s => (s === undefined ? '(none)' : s.trim().slice(0, 160));
  return { line: i + 1, before: cut(x[i]), after: cut(y[i]) };
}

// ---------- integration: the combined site ----------
async function integration(browser, site) {
  const errors = [], log = newLog();
  const check = (ok, msg) => { if (!ok) errors.push(msg); };
  let ctx = await newContext(browser, site, 1280, log), page = await ctx.newPage();
  watch(page, log);
  page.setDefaultTimeout(15000);
  const frame = id => page.frame({ url: u => u.href.startsWith(`${ORIGIN}/${{ 'gear-finder': 'gear', 'build-calculator': 'calc', 'dps-charts': 'charts' }[id]}/`) });
  const open = async id => {
    await page.locator(`#t-${id}`).click();
    await page.waitForFunction(i => { const f = document.getElementById('p-' + i); return f && !f.hidden; }, id, { timeout: 10000 })
      .catch(() => errors.push(`site: the ${id} tab did not show its tool`));
    let f = null;
    for (let i = 0; i < 100 && !f; i++) { f = frame(id); if (!f) await page.waitForTimeout(100); }
    if (!f) { errors.push(`site: the ${id} tab has no frame`); return null; }
    await f.waitForLoadState('load');
    return f;
  };
  await page.goto(`${ORIGIN}/index.html`);
  // each tab loads its tool
  const gear = await open('gear-finder');
  if (gear) {
    await gear.waitForFunction(() => document.getElementById('summary').textContent.trim(), null, { timeout: TIMEOUT })
      .catch(() => errors.push('site: the Gear Finder showed no results'));
    await gear.evaluate(() => { window.__snapshot = 1; });
    await gear.locator('#cls').selectOption('Mage');
    await gear.locator('#lvlNum').fill('42');
    await gear.locator('#lvlNum').dispatchEvent('change');
  }
  const calc = await open('build-calculator');
  let trees = null;
  if (calc) {
    check(await calcReady(calc).catch(() => false), 'site: the Build Calculator engine did not load');
    await calc.evaluate(() => { window.__snapshot = 1; });
    await calc.locator('.cbtn[data-c="druid"]').click();
    trees = await calc.locator('#trees').innerHTML();
  }
  const charts = await open('dps-charts');
  if (charts) {
    check((await charts.locator('#st').innerText()).trim(), 'site: the DPS Charts drew no single-target list');
    await charts.evaluate(() => { window.__snapshot = 1; });
    await charts.locator('#t-tps').click();
  }
  // switching tabs keeps each tool's selections (and does not reload it)
  const back = await open('gear-finder');
  if (back) {
    check(await back.evaluate(() => window.__snapshot === 1), 'site: the Gear Finder reloaded when its tab was opened again');
    check(await back.locator('#cls').inputValue() === 'Mage', 'site: the Gear Finder lost its class after switching tabs');
    check(await back.locator('#lvlNum').inputValue() === '42', 'site: the Gear Finder lost its level after switching tabs');
  }
  const calc2 = await open('build-calculator');
  if (calc2 && trees !== null) {
    check(await calc2.evaluate(() => window.__snapshot === 1), 'site: the Build Calculator reloaded when its tab was opened again');
    check(await calc2.locator('.cbtn[data-c="druid"]').getAttribute('aria-pressed') === 'true', 'site: the Build Calculator lost its class after switching tabs');
    check(await calc2.locator('#trees').innerHTML() === trees, 'site: the Build Calculator talent trees changed after switching tabs');
  }
  const charts2 = await open('dps-charts');
  if (charts2) {
    check(await charts2.evaluate(() => window.__snapshot === 1), 'site: the DPS Charts reloaded when their tab was opened again');
    check(await charts2.locator('#t-tps').getAttribute('aria-selected') === 'true', 'site: the DPS Charts lost their tab after switching tabs');
  }
  await ctx.close();
  // a link to a tab opens that tab (fresh visitor, nothing stored)
  for (const id of ['build-calculator', 'dps-charts', 'gear-finder']) {
    ctx = await newContext(browser, site, 1280, log); page = await ctx.newPage();
    watch(page, log);
    page.setDefaultTimeout(15000);
    await page.goto(`${ORIGIN}/index.html#${id}`);
    await page.waitForLoadState('load');
    const got = await page.evaluate(() => ({ sel: document.querySelector('[role=tab][aria-selected=true]')?.id,
      shown: [...document.querySelectorAll('#panes iframe')].filter(f => !f.hidden).map(f => f.id) }));
    check(got.sel === `t-${id}` && got.shown.join() === `p-${id}`, `site: the link #${id} opened ${got.sel || 'no tab'} (${got.shown.join() || 'no tool'})`);
    if (id === 'build-calculator') {
      const f = frame(id);
      if (f) await calcReady(f).catch(() => {});
    }
    await ctx.close();
  }
  return { errors, log };
}

// ---------- pixels ----------
async function samePixels(browser, a, b) {
  if (a.equals(b)) return 0;
  const page = await (await browser.newContext()).newPage();
  const n = await page.evaluate(async ([a, b]) => {
    const load = async s => { const im = await createImageBitmap(await (await fetch('data:image/png;base64,' + s)).blob());
      const c = new OffscreenCanvas(im.width, im.height), g = c.getContext('2d'); g.drawImage(im, 0, 0);
      return g.getImageData(0, 0, im.width, im.height); };
    const [x, y] = [await load(a), await load(b)];
    if (x.width !== y.width || x.height !== y.height) return `size ${x.width}x${x.height} to ${y.width}x${y.height}`;
    let n = 0;
    for (let i = 0; i < x.data.length; i += 4)
      if (x.data[i] !== y.data[i] || x.data[i + 1] !== y.data[i + 1] || x.data[i + 2] !== y.data[i + 2] || x.data[i + 3] !== y.data[i + 3]) n++;
    return n;
  }, [a.toString('base64'), b.toString('base64')]);
  await page.context().close();
  return n;
}

function contactSheet(out, changed) {
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const rows = changed.map(c => `<section><h2>${esc(c.view)} at ${c.width} wide <small>${esc(c.diff)}</small></h2>
<div class="pair"><figure><figcaption>Before (merge-base)</figcaption><img src="before/${esc(c.file)}" alt=""></figure>
<figure><figcaption>After (this branch)</figcaption><img src="after/${esc(c.file)}" alt=""></figure></div></section>`).join('\n');
  writeFileSync(path.join(out, 'index.html'), `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Changed views</title>
<style>body{font:15px/1.4 system-ui,sans-serif;margin:20px;background:#f4f4f4}h2{font-size:16px}small{font-weight:400;color:#555}
.pair{display:flex;gap:16px;align-items:flex-start}figure{margin:0;flex:1}img{max-width:100%;border:1px solid #999}</style></head>
<body><h1>Changed views (${changed.length})</h1>
${changed.length ? rows : '<p>No view changed.</p>'}
</body></html>\n`);
}

// ---------- main ----------
const t0 = Date.now();
const site = path.join(ROOT, 'site') + path.sep;
const codes = buildCodes(LEVELS);
let browser;
try { browser = await chromium.launch(); }
catch (e) { fail(`Chromium for Playwright is not installed (${e.message.split('\n')[0]}). Install it with: ${INSTALL}`); }

const result = { base: args.base, views: {}, before: null, changed: [], integration: [], pixels: null, seconds: 0 };
let worktree = null, tmp = null;
try {
  tmp = args.base ? mkdtempSync(path.join(os.tmpdir(), 'page-snapshot-')) : null;
  const shots = tmp ? path.join(tmp, 'after') : null;
  if (shots) mkdirSync(shots);
  const after = await side(browser, site, codes, shots);
  result.views = after.views;
  if (args.base) {
    worktree = path.join(tmp, 'base');
    const g = spawnSync('git', ['worktree', 'add', '--detach', '--quiet', worktree, args.base], { cwd: ROOT, encoding: 'utf8' });
    if (g.status) { worktree = null; throw new Error(`git worktree add failed: ${g.stderr.trim()}`); }
    const bshots = path.join(tmp, 'before');
    mkdirSync(bshots);
    const before = await side(browser, path.join(worktree, 'site') + path.sep, codes, bshots);
    result.before = before.views;
    // Problems on the merge-base side never fail the run, but explain changes: listed in the report as notes.
    result.base_notes = [...before.errors, ...new Set([...before.log.console.map(m => `console error: ${m}`),
      ...before.log.failed.map(m => `failed request: ${m}`)])];
    const names = [...new Set([...Object.keys(before.views), ...Object.keys(after.views)])].sort();
    result.changed = names.filter(n => before.views[n] !== after.views[n])
      .map(view => ({ view, ...firstDiff(before.texts[view], after.texts[view]) }));
    // pixels
    const changed = [];
    for (const f of [...new Set([...readdirSorted(shots), ...readdirSorted(bshots)])].sort()) {
      const a = path.join(bshots, f), b = path.join(shots, f);
      const diff = !existsSync(a) ? 'new view' : !existsSync(b) ? 'view gone'
        : await samePixels(browser, readFileSync(a), readFileSync(b));
      if (diff !== 0) {
        const [view, width] = f.replace(/\.png$/, '').split('@');
        changed.push({ view: view.replace(/~/g, '/'), width: +width, file: f,
          diff: typeof diff === 'number' ? `${diff} pixels differ` : diff });
      }
    }
    result.pixels = { views: readdirSorted(shots).length, changed: changed.map(({ file, ...c }) => c), sheet: null };
    if (args.out) {
      rmSync(args.out, { recursive: true, force: true });
      for (const d of ['before', 'after']) mkdirSync(path.join(args.out, d), { recursive: true });
      for (const c of changed) {
        if (existsSync(path.join(bshots, c.file))) copyFileSync(path.join(bshots, c.file), path.join(args.out, 'before', c.file));
        if (existsSync(path.join(shots, c.file))) copyFileSync(path.join(shots, c.file), path.join(args.out, 'after', c.file));
      }
      contactSheet(args.out, changed);
      result.pixels.sheet = path.join(args.out, 'index.html');
    }
  }
  // The combined site last, so a broken page there still leaves the comparison above in the result.
  const integ = await integration(browser, site).catch(e => ({ errors: [`site: ${e.message.split('\n')[0]}`], log: newLog() }));
  const logs = [after.log, integ.log];
  result.integration = [...after.errors, ...integ.errors,
    ...[...new Set(logs.flatMap(l => l.console))].map(m => `console error: ${m}`),
    ...[...new Set(logs.flatMap(l => l.failed))].map(m => `failed request: ${m}`),
    ...[...new Set(logs.flatMap(l => l.outside))].map(m => `request outside the site: ${m}`)];
} catch (e) {
  result.integration.push(`page_snapshot could not finish: ${e.message.split('\n')[0]}`);
  result.crashed = true;
} finally {
  await browser.close();
  if (worktree) spawnSync('git', ['worktree', 'remove', '--force', worktree], { cwd: ROOT });
  if (tmp) rmSync(tmp, { recursive: true, force: true });
}
result.seconds = Math.round((Date.now() - t0) / 1000);
const text = JSON.stringify(result, null, 1);
if (args.json) { mkdirSync(path.dirname(path.resolve(args.json)), { recursive: true }); writeFileSync(args.json, text); } else process.stdout.write(text + '\n');
console.error(`page_snapshot: ${Object.keys(result.views).length} content views, ${result.changed.length} changed, `
  + (result.pixels ? `${result.pixels.changed.length} of ${result.pixels.views} screenshots differ, ` : '')
  + `${result.integration.length} integration errors, ${result.seconds} s`);
for (const e of result.integration) console.error(`  ${e}`);
process.exit(result.crashed ? 2 : result.integration.length ? 1 : 0);

function readdirSorted(d) {
  return existsSync(d) ? readdirSync(d).filter(f => f.endsWith('.png')).sort() : [];
}
