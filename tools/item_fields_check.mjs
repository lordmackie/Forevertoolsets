// Check the item field names against tools/data/item_fields.json, the one list of both item layouts.
//   node tools/item_fields_check.mjs
// - GearRank.F (site/gear/rank.js) must be the 'gear' layout, IF (site/calc/index.html) the 'calc' layout: same names,
//   same positions. tools/items.py reads the JSON file itself, so it can't drift.
// - Every row of site/gear/data.json and site/calc/items.json must have a length its layout allows (optional fields
//   are trailing: a gear row has every field, or stops before speed).
// Run it after changing a layout, rank.js's F or the calculator's IF. Exits non-zero on any mismatch.
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = p => readFileSync(path.join(ROOT, p), 'utf8');
const L = JSON.parse(read('tools/data/item_fields.json')).layouts;
const problems = [];

function sameAsLayout(where, obj, layout) {
  const want = L[layout].fields;
  const got = Object.entries(obj).sort((a, b) => a[1] - b[1]).map(([k]) => k);
  const posOK = Object.entries(obj).every(([k, v]) => want[v] === k);
  if (!posOK || got.length !== want.length || got.some((k, i) => k !== want[i]))
    problems.push(`${where} is not the '${layout}' layout:\n   has  ${JSON.stringify(obj)}\n   want ${JSON.stringify(Object.fromEntries(want.map((k, i) => [k, i])))}`);
}

// the JS copies
const GearRank = createRequire(import.meta.url)(path.join(ROOT, 'site/gear/rank.js'));
sameAsLayout('GearRank.F (site/gear/rank.js)', GearRank.F, 'gear');
const m = read('site/calc/index.html').match(/^const IF=(\{[^}]*\});/m);
if (!m) problems.push('site/calc/index.html: no "const IF={...};" line found');
else sameAsLayout('IF (site/calc/index.html)', Function(`return ${m[1]}`)(), 'calc');

// the rows on disk
function lengths(file, rows, layout) {
  const { fields, optional } = L[layout];
  for (const [i, f] of optional.entries())
    if (fields.indexOf(f) !== fields.length - optional.length + i) problems.push(`${layout}: optional field ${f} is not trailing`);
  const ok = new Set(Array.from({ length: optional.length + 1 }, (_, k) => fields.length - k));
  const bad = rows.filter(r => !ok.has(r.length));
  if (bad.length) problems.push(`${file}: ${bad.length} rows have a length outside ${[...ok].join('/')}, e.g. ${JSON.stringify(bad[0]).slice(0, 120)}`);
  return rows.length;
}
const nGear = lengths('site/gear/data.json', JSON.parse(read('site/gear/data.json')).items, 'gear');
const nCalc = lengths('site/calc/items.json', JSON.parse(read('site/calc/items.json')), 'calc');

if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
console.log(`item fields: rank.js F and calc IF match tools/data/item_fields.json; ${nGear} gear rows and ${nCalc} calc rows have valid lengths`);
