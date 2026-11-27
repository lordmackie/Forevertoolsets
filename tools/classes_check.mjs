// Check every inline copy of the class and spec tables against tools/data/classes.json, their one hand-written source.
//   node tools/classes_check.mjs
// The Python tools read the JSON itself (tools/classes.py), so they can't drift. The copies checked here stay inline
// because each tool folder is published on its own:
// - site/gear/rank.js: CLASS_BIT, MELEE, RANGED_OK, RELIC, SHIELD, DUAL, PAIR_OR_2H, DUAL_SPECS, TWOHAND_SPECS, and the
//   ARMOR, and the armor rules that read it (armorTiers, armorOK at levels 39 and 40);
// - site/calc/index.html: ROLES, CLASS_BIT, MELEE, RANGED_OK, RELIC, SHIELD, DUAL (lower-case class names), and its
//   armorOK at levels 39 and 40;
// - addon/ForeverToolset/Ranking.lua: CLASS_BIT;
// - site/gear/data.json: each spec's cls and role (the Gear Finder role), and the same 28 specs.
// Run it after changing any of them. Exits non-zero on any mismatch.
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = p => readFileSync(path.join(ROOT, p), 'utf8');
const { classes: C, specs: S } = JSON.parse(read('tools/data/classes.json'));
const CLS = Object.keys(C);
const problems = [];

// canonical form: plain objects, sets as sorted arrays; lists keep their order
const canon = v => v instanceof Set ? [...v].sort() : v;
const same = (where, got, want) => {
  const g = JSON.stringify(canon(got)), w = JSON.stringify(canon(want));
  if (g !== w) problems.push(`${where} differs from tools/data/classes.json:\n   has  ${g}\n   want ${w}`);
};
const byClass = (f, keyOf = c => c) => Object.fromEntries(CLS.filter(c => f(C[c]) !== undefined).map(c => [keyOf(c), f(C[c])]));
const classesWhere = (f, keyOf = c => c) => new Set(CLS.filter(c => f(C[c])).map(keyOf));
const want = keyOf => ({
  CLASS_BIT: byClass(c => c.bit, keyOf),
  MELEE: byClass(c => ({ oneHand: c.oneHand, twoHand: c.twoHand }), keyOf),
  RANGED_OK: byClass(c => c.ranged.length ? c.ranged : undefined, keyOf),
  RELIC: byClass(c => c.relic ?? undefined, keyOf),
  SHIELD: classesWhere(c => c.shield, keyOf),
  DUAL: classesWhere(c => c.dual, keyOf),
});

// site/gear/rank.js
const GR = createRequire(import.meta.url)(path.join(ROOT, 'site/gear/rank.js'));
const W = want(c => c);
for (const k of Object.keys(W)) same(`rank.js ${k}`, GR[k], W[k]);
same('rank.js PAIR_OR_2H', GR.PAIR_OR_2H, classesWhere(c => c.pairOr2h));
same('rank.js DUAL_SPECS', GR.DUAL_SPECS, new Set(Object.keys(S).filter(k => S[k].hands === 'dual')));
same('rank.js TWOHAND_SPECS', GR.TWOHAND_SPECS, new Set(Object.keys(S).filter(k => S[k].hands === 'two')));
same('rank.js ARMOR', GR.ARMOR, byClass(c => c.armor));
for (const c of CLS) for (const [L, tiers] of [[39, C[c].armor.below40], [40, C[c].armor.from40]]) {
  same(`rank.js armorTiers(${c}, ${L})`, GR.armorTiers(c, L), tiers);
  for (const t of ['Leather', 'Mail', 'Plate', 'Cloth', 'Miscellaneous', ''])
    same(`rank.js armorOK(${c}, '${t}', ${L})`, GR.armorOK(c, t, L), !['Leather', 'Mail', 'Plate'].includes(t) || tiers.includes(t));
}

// site/calc/index.html (lower-case class names)
const calc = read('site/calc/index.html');
// the tables are one block of top-level consts, from "const ROLES=" to the line that declares DUAL
const block = calc.match(/^const ROLES=[\s\S]*?\bDUAL=[^\n]*;$/m);
const WL = want(c => c.toLowerCase());
let consts = null;
if (!block) problems.push('site/calc/index.html: no block of consts from "const ROLES=" to "DUAL=" found');
else try { consts = Function(`${block[0]}\nreturn {ROLES, ${Object.keys(WL).join(', ')}};`)(); }
  catch (e) { problems.push(`site/calc/index.html: the class tables block does not evaluate (${e.message})`); }
if (consts) {
  for (const k of Object.keys(WL)) same(`calc/index.html ${k}`, consts[k], WL[k]);
  same('calc/index.html ROLES', consts.ROLES, byClass(c => c.calcRoles, c => c.toLowerCase()));
}
const armorFn = calc.match(/^function armorOK\(c,type,L\)\{[\s\S]*?\r?\n\}/m);
if (!armorFn) problems.push('site/calc/index.html: no "function armorOK(c,type,L){...}" found');
else {
  const ok = Function(`${armorFn[0]}\nreturn armorOK;`)();
  for (const c of CLS) for (const [L, tiers] of [[39, C[c].armor.below40], [40, C[c].armor.from40]])
    for (const t of ['Leather', 'Mail', 'Plate', 'Cloth', 'Miscellaneous', ''])
      same(`calc/index.html armorOK(${c.toLowerCase()}, '${t}', ${L})`, ok(c.toLowerCase(), t, L), !['Leather', 'Mail', 'Plate'].includes(t) || tiers.includes(t));
}

// addon/ForeverToolset/Ranking.lua
const lua = read('addon/ForeverToolset/Ranking.lua').match(/^local CLASS_BIT = \{([^}]*)\}/m);
if (!lua) problems.push('addon/ForeverToolset/Ranking.lua: no "local CLASS_BIT = {...}" found');
else same('Ranking.lua CLASS_BIT', Object.fromEntries([...lua[1].matchAll(/(\w+)\s*=\s*(\d+)/g)].map(m => [m[1], +m[2]])), W.CLASS_BIT);

// site/gear/data.json specs
const DS = JSON.parse(read('site/gear/data.json')).specs;
same('data.json spec keys', Object.keys(DS).sort(), Object.keys(S).sort());
for (const k of Object.keys(S)) if (DS[k]) same(`data.json specs.${k} cls/role`, [DS[k].cls, DS[k].role], [S[k].cls, S[k].role]);
for (const k of Object.keys(S)) if (!C[S[k].cls]) problems.push(`classes.json: spec ${k} has unknown class ${S[k].cls}`);

if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
console.log(`classes: rank.js, calc/index.html, Ranking.lua and data.json's ${Object.keys(S).length} specs match tools/data/classes.json (${CLS.length} classes)`);
