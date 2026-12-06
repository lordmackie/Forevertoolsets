"""Check that tools/gear_rank.py ranks exactly like site/gear/rank.js (the page's and the addon's ranking).

usage: python tools/gear_rank_check.py [data.json] [--levels 10,20,...] [--specs key,key]
Needs Node.js. For every spec, level 10-60, faction (both, Alliance, Horde), "include items with no known source"
setting and "keep my best armor type" setting (healers) it compares, between the two: the weights, the caps and every row's room (capped stats), the number of usable items, the armor type per slot, the weapon
mode and notes, and the full order of every row. Prints the first differences and exits 1 if there are any.
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gear_rank as GR

args = [a for a in sys.argv[1:]]
opt = lambda name: args[args.index(name) + 1] if name in args else None
pos = [a for i, a in enumerate(args) if not a.startswith('--') and (i == 0 or not args[i - 1].startswith('--'))]
DATA = os.path.abspath(pos[0] if pos else os.path.join(ROOT, 'site/gear/data.json'))
LEVELS = [int(x) for x in opt('--levels').split(',')] if opt('--levels') else list(range(10, 61))
D = GR.load(DATA)
SPECS = opt('--specs').split(',') if opt('--specs') else list(D['specs'])
FACS, SRC, KEEP = [0, 1, 2], [False, True], [False, True]

JS = r"""
const fs = require('fs');
const G = require(process.argv[2]);
const D = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const job = JSON.parse(fs.readFileSync(process.argv[4], 'utf8'));
const crypto = require('crypto');
const idx = new Map(D.items.map((it, i) => [it, i]));
const out = [];
for (const key of job.specs) for (const L of job.levels) {
  out.push(['W', key, L, G.weightsAt(D.specs[key], L), G.capAt(D.specs[key], L), G.roomAt(D.specs[key], L)]);
  for (const fac of job.facs) for (const src of job.src) for (const keep of job.keep) {
    const R = G.rankRows(D, key, L, fac, src, keep);
    const s = JSON.stringify([R.ohMode, R.weaponNotes, R.usedType, R.anyArmor, R.usable, G.ROWS.map(r => R.rows[r].map(x => idx.get(x[1])))]);
    out.push(['R', key, L, fac, src, keep, crypto.createHash('sha1').update(s).digest('hex')]);
  }
}
fs.writeFileSync(process.argv[5], JSON.stringify(out));
"""

node = shutil.which('node') or (r'C:\Program Files\nodejs\node.exe' if os.path.exists(r'C:\Program Files\nodejs\node.exe') else None)
if not node: sys.exit('Node.js not found')
tmp = tempfile.mkdtemp(prefix='fts-rankcheck-')
open(os.path.join(tmp, 'run.js'), 'w').write(JS)
json.dump(dict(specs=SPECS, levels=LEVELS, facs=FACS, src=SRC, keep=KEEP),open(os.path.join(tmp, 'job.json'), 'w'))
subprocess.check_call([node, os.path.join(tmp, 'run.js'), os.path.join(ROOT, 'site/gear/rank.js'), DATA,
                       os.path.join(tmp, 'job.json'), os.path.join(tmp, 'out.json')])
js = json.load(open(os.path.join(tmp, 'out.json')))
shutil.rmtree(tmp, ignore_errors=True)

idx = {id(it): i for i, it in enumerate(D['items'])}
bad, n, ncap = [], 0, 0
for rec in js:
    if rec[0] == 'W':
        _, key, L, w, cap, room = rec
        S = D['specs'][key]
        mine = GR.weights_at(S, L)
        if mine != w: bad.append(('weights', key, L, {k: (mine.get(k), w.get(k)) for k in set(mine) | set(w) if mine.get(k) != w.get(k)}))
        if GR.cap_at(S, L) != cap: bad.append(('cap', key, L, GR.cap_at(S, L), cap))
        if GR.room_at(S, L) != room: bad.append(('room', key, L, GR.room_at(S, L), room))
        ncap += bool(cap)
        continue
    _, key, L, fac, src, keep, h = rec
    R = GR.rank_rows(D, key, L, fac, src, keep_armor=keep)
    s = json.dumps([R['ohMode'], R['weaponNotes'], R['usedType'], R['anyArmor'], R['usable'], [[idx[id(x[1])] for x in R['rows'][r]] for r in GR.ROWS]],
                   separators=(',', ':'), ensure_ascii=False)
    n += 1
    if hashlib.sha1(s.encode('utf-8')).hexdigest() != h: bad.append(('rows', key, L, fac, src, keep))
print(f'{n} rankings compared ({len(SPECS)} specs x {len(LEVELS)} levels x 3 factions x 2 source settings x 2 armor settings), '
      f'with caps and rooms at {ncap} spec-levels: {len(bad)} differ')
for b in bad[:15]: print('  ', b)
sys.exit(1 if bad else 0)
