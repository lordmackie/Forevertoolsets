// Render the Gear Finder page script headlessly for every spec x level x faction x source-filter (healers also with
// "keep my best armor type" ticked)
// and hash each result table, so a refactor of site/gear/index.html can be checked to change nothing.
//   node tools/gear_snapshot.mjs > /tmp/before.json     (then diff against a later run)
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const GEAR = path.join(ROOT, 'site/gear');
const html = readFileSync(path.join(GEAR, 'index.html'), 'utf8');
const scripts = [...html.matchAll(/<script(?:\s+src="([^"]+)")?>([\s\S]*?)<\/script>/g)];

const els = {};
const el = id => (els[id] ??= {
  id, value: '', innerHTML: '', textContent: '', checked: false, dataset: {}, listeners: {},
  addEventListener(t, f) { (this.listeners[t] ??= []).push(f); },
  fire(t) { for (const f of this.listeners[t] || []) f({ target: this }); },
});
const data = JSON.parse(readFileSync(path.join(GEAR, 'data.json'), 'utf8'));
let booted;
const ready = new Promise(r => { booted = r; });
const ctx = {
  document: { getElementById: el },
  localStorage: { getItem: () => null, setItem() {} },
  fetch: () => Promise.resolve({ json: () => Promise.resolve(data) }),
  console,
};
ctx.window = ctx;
vm.createContext(ctx);
for (const [, src, body] of scripts) {
  vm.runInContext(src ? readFileSync(path.join(GEAR, src), 'utf8') : body, ctx, { filename: src || 'inline' });
}
setTimeout(booted, 50);
await ready;

const specs = Object.keys(data.specs).sort();
const out = {};
for (const key of specs) {
  el('cls').value = data.specs[key].cls;
  el('cls').fire('change');
  el('spec').value = key;
  for (const fac of ['0', '1', '2']) {
    el('fac').value = fac;
    for (const nosrc of [false, true]) {
      el('nosrc').checked = nosrc;
      // "keep my best armor type" only changes healers, so only they get the ticked render (key suffix |keep)
      for (const keep of data.specs[key].role === 'heal' ? [false, true] : [false]) {
        el('keeparmor').checked = keep;
        for (let L = 10; L <= 60; L++) {
          el('lvlNum').value = String(L);
          el('lvlNum').fire('change');
          out[`${key}|${L}|${fac}|${nosrc ? 1 : 0}${keep ? '|keep' : ''}`] =
            createHash('sha1').update(el('out').innerHTML + '\n' + el('summary').innerHTML + '\n' + el('weights').innerHTML).digest('hex').slice(0, 16);
        }
      }
    }
  }
}
process.stdout.write(JSON.stringify(out, null, 0));
process.stderr.write(`${Object.keys(out).length} renders\n`);
