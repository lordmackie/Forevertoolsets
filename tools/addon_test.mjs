// Check the addon's generated rankings and build-code export against the site's own JavaScript.
//   node tools/addon_test.mjs          (needs a standalone `lua` on PATH)
// 1. every spec x level 10-60 x faction: the addon's top-10 lists == site/gear/rank.js
// 2. capped stats: R.Score with a row's room == rank.js's score on every item with hit or expertise (some crossing a cap)
// 3. the FTS1 code the addon writes decodes with the Build Calculator's own decoder (site/calc/index.html b64d)
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const GearRank = createRequire(import.meta.url)(path.join(ROOT, 'site/gear/rank.js'));
const D = JSON.parse(readFileSync(path.join(ROOT, 'site/gear/data.json'), 'utf8'));
const lua = process.env.LUA || 'lua';
const out = execFileSync(lua, [path.join(ROOT, 'tools/addon_test.lua'), path.join(ROOT, 'addon/ForeverToolset')],
  { encoding: 'utf8', maxBuffer: 1 << 28 }).trim().split(/\r?\n/);   // Lua on Windows writes \r\n

const MODE = { n: 'normal', d: 'dual', t: 'twohand' };
let checked = 0;
const cache = new Map();
for (const line of out.filter(l => l.startsWith('R|'))) {
  const [, spec, L, fac, mode, row, ids] = line.split('|');
  const k = `${spec}|${L}|${fac}`;
  if (!cache.has(k)) cache.set(k, GearRank.rankRows(D, spec, +L, +fac, false));
  const R = cache.get(k);
  assert.equal(MODE[mode] ?? mode, R.ohMode, k);
  const want = (row === 'Off Hand' && R.ohMode !== 'normal') ? [] : R.rows[row].slice(0, 10).map(x => x[1][GearRank.F.id]);
  assert.deepEqual(ids ? ids.split(',').map(Number) : [], want, `${k} ${row}`);
  checked++;
}
assert.equal(checked, Object.keys(D.specs).length * 2 * 51 * GearRank.ROWS.length);
console.log(`rankings: ${checked} lists identical to the site`);

// capped stats: Ranking.lua's R.Score with a row's room == rank.js's score, exactly, on items with hit or expertise
const byId = new Map([...D.items].sort((a, b) => a[GearRank.F.id] - b[GearRank.F.id]).map(it => [it[GearRank.F.id], it]));
let scored = 0, crossing = 0;
const roomCache = new Map();
for (const line of out.filter(l => l.startsWith('S|'))) {
  const [, spec, L, row, id, s] = line.split('|');
  const k = `${spec}|${L}`;
  if (!roomCache.has(k)) roomCache.set(k, [GearRank.weightsAt(D.specs[spec], +L), GearRank.roomAt(D.specs[spec], +L)]);
  const [W, rooms] = roomCache.get(k), room = rooms[row], it = byId.get(+id);
  assert.equal(Number(s), GearRank.score(it, W, room), `R.Score ${k} ${row} item ${id}`);
  const st = it[GearRank.F.stats];
  if (Object.keys(room).some(c => st[c] > 0 && room[c] > 0 && room[c] < st[c])) crossing++;   // part below, part above
  scored++;
}
assert.ok(scored > 0, 'no R.Score cases: no spec has rooms');
assert.ok(crossing > 0, 'no R.Score case crosses a cap');
console.log(`scores: ${scored} R.Score values identical to rank.js (${crossing} cross a cap)`);

// the site's decoder, copied from site/calc/index.html (b64d + loadcode's checks)
const html = readFileSync(path.join(ROOT, 'site/calc/index.html'), 'utf8');
const b64dSrc = html.match(/const b64d=([^\r\n]*?);\r?\nfunction buildCode/)[1];
const b64d = eval(b64dSrc);
const code = out.find(l => l.startsWith('E|')).slice(2);
assert.ok(code.startsWith('FTS1.'));
const d = JSON.parse(b64d(code.slice(5)));
assert.deepEqual(d.c, 'warrior');
assert.deepEqual(d.r, 'dps');
assert.deepEqual(d.t, { Cruelty: 5, 'Unbridled Wrath': 5 });
assert.deepEqual(d.g, { Head: 10763, 'Main Hand': 999999, 'Finger 1': 2246 });
assert.equal(d.x.spec, 'fury-warrior');
console.log('export: decodes with the site decoder:', JSON.stringify(d));
const b64e = str => Buffer.from(str, 'utf8').toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const u = out.find(l => l.startsWith('U|')).split('|').slice(1);
assert.deepEqual(u, ['a', 'ab', 'abc', '€ café'].map(b64e));
console.log('base64url: matches');
for (const l of out.filter(l => l.startsWith('W|') || l.startsWith('K|'))) console.log(l);
