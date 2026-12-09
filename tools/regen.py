"""Regenerate every generated output from the model and data, in order, with the parity checks as gates.

usage:
  python tools/regen.py [STAGE ...] [--from STAGE] [--refactor] [--skip-lua]   run stages (default: all, in order)
  python tools/regen.py --check [--deep]          exit 1 if any stage is stale (its inputs or outputs changed)
  python tools/regen.py stamp [STAGE ...]         record the current files as up to date, without running anything
  python tools/regen.py baseline                  before a refactor: charts, Gear Finder and one-round weights snapshots
                                                  (the golden outputs' baseline is committed: tools/golden/baseline/)

Stages, in this order (each reads the files listed in STAGES below and writes its outputs):
  model    no outputs. Gate: the Lua port equals the Python model (golden.py write from the current Python, then
           run_golden.lua, and gear_cap_check.py for the Gear Finder's caps). With --refactor: golden.py check against the committed golden baseline
           (tools/golden/baseline/, must be 0 different), then run_golden.lua against that baseline.
  weights  site/gear/data.json's stat weights and simulated weapon picks. It always starts from the committed
           weights and picks of the merge-base with main (HEAD's when there is none, or when the branch committed
           another item list; the items stay the working tree's), so two runs from the same inputs give
           byte-identical output, also after a branch commits regen output. One round = stat_weights.py --write,
           gear_weapons.py (the start's #1 pick
           stays unless beaten by more than 0.5%), wsim_tools.py write; rounds repeat until the picks and the
           weights are both unchanged from the previous round (settled). If they repeat an earlier round (a circle)
           or 5 rounds pass, one more stat_weights.py pass on the final picks. What circled or did not settle is
           printed; it does not fail the stage. With --refactor: writes nothing; one round from the start runs on a copy
           of data.json and must equal the `baseline` snapshot (the whole stage takes about 6 minutes).
  addon    addon/ForeverToolset/Data/*.lua (gen_addon_data.mjs). Gate: addon_test.mjs.
  charts   the DPS Charts arrays in site/charts/index.html (run_charts.py --write). With --refactor: the output must
           equal the `baseline` snapshot.
Before any stage runs, the cheap parity checks run as a gate: classes_check, item_fields_check, gear_rank_check.
The first failing gate stops the run; nothing after it is written. A stage's entry in the stamp
(tools/data/regen_stamp.json, committed) is updated only after the stage and its gate passed.

--check compares sha256 hashes (line endings ignored) of every stage's inputs and outputs with the stamp, and names
each stale stage; it also runs golden.py check against the committed golden baseline (about 20 s), so any change to
the model's output fails it until it is fixed, or promoted on purpose (golden.py promote, in the same commit).
--check --deep also reruns the stages whose output is deterministic (addon, charts) and compares,
leaving the files as they were. Item refreshes (tools/item_refresh.py apply) change data.json, so --check then names
`weights` and `addon`: run `regen.py --from weights`.
Tools: Python children use this interpreter (use 3.12, as the site's Pyodide). Node: PATH, then C:\\Program Files\\nodejs.
Lua 5.1: $LUA, then C:\\Program Files (x86)\\Lua\\5.1\\lua.exe, then lua5.1 / luajit / lua on PATH. --skip-lua skips the
Lua gates (run_golden.lua, addon_test.mjs) and says so; a stage whose gate was skipped is not stamped.
"""
import glob, hashlib, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STAMP = os.path.join(HERE, 'data', 'regen_stamp.json')
REF = os.path.join(HERE, 'golden', 'ref')                       # git-ignored scratch; `baseline` writes its snapshots here
CHART_PAGE = 'site/charts/index.html'
CHART_LINES = ('  const D=', '  const HD=', '  const TD=')

MODEL = ['site/calc/py/*']
STAGES = {                                                       # stage: (inputs, outputs), paths and globs from ROOT
    'model': (MODEL + ['addon/ForeverToolset/Model/*.lua', 'tools/gear_cap_check.py', 'tools/gear_cap_check.lua'], []),
    'weights': (MODEL + ['site/gear/stat_weights_sim.txt', 'site/calc/talents.json', 'tools/data/classes.json',
                         'tools/data/item_fields.json', 'tools/data/talents9.json', 'tools/stat_weights.py',
                         'tools/gear_rank.py', 'tools/classes.py', 'tools/items.py', 'tools/calc_model.py',
                         'tools/chart_builds.py', 'tools/gear_weapons.py', 'tools/wsim_tools.py'],
                ['site/gear/data.json']),
    'addon': (['site/gear/data.json', 'site/gear/rank.js', 'site/calc/talents.json', 'site/calc/py/*.json',
               'tools/gen_addon_data.mjs'],
              ['addon/ForeverToolset/Data/*.lua']),
    'charts': (MODEL + ['site/calc/talents.json', 'tools/data/chart_gear60.json', 'tools/data/classes.json',
                        'tools/data/talents9.json', 'tools/chart_builds.py', 'tools/calc_model.py', 'tools/classes.py',
                        'tools/run_charts.py'],
               [CHART_PAGE + '#arrays']),                         # only the three array lines, not the whole page
}
ORDER = list(STAGES)
MAX_ROUNDS = 5


class GateFailed(Exception):
    pass


NODE_DIR = r'C:\Program Files\nodejs'
if not shutil.which('node') and os.path.exists(os.path.join(NODE_DIR, 'node.exe')):
    os.environ['PATH'] = NODE_DIR + os.pathsep + os.environ.get('PATH', '')   # for the tools that call `node`


# ---------- tools ----------
def node():
    for c in (shutil.which('node'), r'C:\Program Files\nodejs\node.exe'):
        if c and os.path.exists(c): return c
    raise GateFailed('Node.js not found (PATH or C:\\Program Files\\nodejs)')


def lua():
    for c in (os.environ.get('LUA'), r'C:\Program Files (x86)\Lua\5.1\lua.exe',
              shutil.which('lua5.1'), shutil.which('luajit'), shutil.which('lua')):
        if c and os.path.exists(c): return c
    raise GateFailed('Lua 5.1 not found ($LUA, C:\\Program Files (x86)\\Lua\\5.1\\lua.exe, or PATH); --skip-lua to skip its gates')


def run(cmd, what, cwd=ROOT, env=None, capture=False):
    """Run one step; a non-zero exit is a failed gate."""
    print(f'  $ {what}', flush=True)
    r = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE if capture else None, text=capture or None,
                       encoding='utf-8' if capture else None)
    if r.returncode:
        if capture and r.stdout: print('\n'.join(r.stdout.rstrip().split('\n')[-15:]))
        raise GateFailed(f'{what}: exit {r.returncode}')
    return r.stdout


py = lambda *a: [sys.executable] + list(a)
tool = lambda name: os.path.join(HERE, name)


def lua_env():
    env = dict(os.environ); env['LUA'] = lua()
    return env


# ---------- hashes and the stamp ----------
def files(patterns):
    out = []
    for p in patterns:
        if p.endswith('#arrays'): out.append(p); continue
        hits = sorted(os.path.relpath(f, ROOT).replace(os.sep, '/') for f in glob.glob(os.path.join(ROOT, p)))
        out += hits if hits else [p]                             # a missing file hashes as missing
    return out


def chart_lines(text):
    return '\n'.join(l for l in text.replace('\r\n', '\n').split('\n') if l.startswith(CHART_LINES))


def digest(rel):
    if rel.endswith('#arrays'):
        path = os.path.join(ROOT, rel[:-len('#arrays')])
        if not os.path.exists(path): return None
        return hashlib.sha256(chart_lines(open(path, encoding='utf-8').read()).encode()).hexdigest()
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path): return None
    return hashlib.sha256(open(path, 'rb').read().replace(b'\r\n', b'\n')).hexdigest()   # line endings ignored


def snapshot(stage):
    ins, outs = STAGES[stage]
    return dict(inputs={f: digest(f) for f in files(ins)}, outputs={f: digest(f) for f in files(outs)})


def load_stamp():
    return json.load(open(STAMP, encoding='utf-8')) if os.path.exists(STAMP) else {}


def save_stamp(stages):
    st = load_stamp()
    for s in stages: st[s] = snapshot(s)
    st = {s: st[s] for s in ORDER if s in st}
    open(STAMP, 'w', encoding='utf-8', newline='\n').write(json.dumps(st, indent=1, sort_keys=False) + '\n')


def stale(stage, st):
    """The files of a stage that differ from the stamp (empty = up to date)."""
    if stage not in st: return ['(never stamped)']
    now, old = snapshot(stage), st[stage]
    diff = []
    for kind in ('inputs', 'outputs'):
        for f in sorted(set(now[kind]) | set(old.get(kind, {}))):
            if now[kind].get(f) != old.get(kind, {}).get(f): diff.append(f'{kind[:-1]} {f}')
    return diff


# ---------- gates ----------
def pre_gate():
    print('gate: class tables, item fields, ranking parity')
    run([node(), tool('classes_check.mjs')], 'node tools/classes_check.mjs')
    run([node(), tool('item_fields_check.mjs')], 'node tools/item_fields_check.mjs')
    run(py(tool('gear_rank_check.py')), 'python tools/gear_rank_check.py  (about 80 s)')


def golden_lua(opts):
    if opts['skip_lua']:
        print('  SKIPPED: run_golden.lua (--skip-lua): the Lua port was not checked against the Python')
        return False
    run([lua(), 'tools/golden/run_golden.lua'], 'lua tools/golden/run_golden.lua')
    run(py(tool('gear_cap_check.py')), 'python tools/gear_cap_check.py  (the Gear Finder caps: Lua == Python)', env=lua_env())
    return True


# ---------- stages ----------
def stage_model(opts):
    if opts['refactor']:                                         # unpacks the committed baseline into ref/ for the Lua gate
        run(py('tools/golden/golden.py', 'check'), 'python tools/golden/golden.py check  (against the committed baseline)')
    else:
        run(py('tools/golden/golden.py', 'write'), 'python tools/golden/golden.py write  (reference from the current Python)')
    return golden_lua(opts)


def picks(data_path):
    """Every spec-level's #1 simulated weapon combination, as item signatures."""
    sys.path.insert(0, HERE)
    import items as IT
    D = json.load(open(data_path, encoding='utf-8'))
    sig = lambda i: None if i is None else json.dumps(IT.sig_of(D['items'][i]))
    return {(k, L): (sig(rows[0][0]), sig(rows[0][1])) if rows else None
            for k, lv in D['wsim'].items() for L, rows in lv.items()}


DATA = os.path.join(ROOT, 'site', 'gear', 'data.json')
WEIGHTS_BEFORE = os.path.join(REF, 'weights_before.json')


def weights_round(data, work, rnd, current, pick=True):
    """One round of the weights stage on the data.json at `data` (rewritten in place); scratch files go to `work`.
    `current` is the data.json whose #1 picks hold unless beaten by more than 0.5%. Every #1 pick of the run's
    earlier rounds (work/seen.json) is simulated too (decision 12). pick=False: weights only.
    Returns (stat_weights.py's output, wsim_tools.py's output)."""
    sw = run(py(tool('stat_weights.py'), data, '--write'), 'python tools/stat_weights.py --write  (about a minute)', cwd=work, capture=True)
    if not pick: return sw, ''
    out, seen = os.path.join(work, f'wsim{rnd}.json'), os.path.join(work, 'seen.json')
    if not os.path.exists(seen): open(seen, 'w', encoding='utf-8').write('{}')
    run(py(tool('gear_weapons.py'), out, '--data', data, '--current', current, '--seen', seen), 'python tools/gear_weapons.py  (about 20 s)', cwd=work, capture=True)
    S = json.load(open(seen, encoding='utf-8'))                  # every #1 pick of this run so far stays a candidate
    for k, lv in json.load(open(out, encoding='utf-8')).items():
        for L, rows in lv.items():
            got = S.setdefault(k, {}).setdefault(L, [])
            if rows and [rows[0][1], rows[0][2]] not in got: got.append([rows[0][1], rows[0][2]])
    open(seen, 'w', encoding='utf-8').write(json.dumps(S))
    return sw, run(py(tool('wsim_tools.py'), 'write', data, out, data), 'python tools/wsim_tools.py write', cwd=work, capture=True).strip()


def start_rev():
    """Where the weights stage starts (ticket agent-review/12): the newest merge-base of HEAD with origin/main or main,
    so a branch that committed regen output and regenerates again starts where main does. HEAD when there is none."""
    def mb(ref):
        r = subprocess.run(['git', 'merge-base', 'HEAD', ref], cwd=ROOT, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ''
    bases = [b for b in (mb('origin/main'), mb('main')) if b]
    for a in bases:
        if all(subprocess.run(['git', 'merge-base', '--is-ancestor', b, a], cwd=ROOT).returncode == 0 for b in bases):
            return a
    return bases[0] if bases else 'HEAD'


def start_from_head(data, work):
    """The stage always starts from the committed weights and picks (the merge-base's data.json, see start_rev),
    never from what an earlier run left in the working tree. The items stay the working tree's (an item refresh keeps
    their order). Returns the path of a copy of that start (its #1 picks are the current picks)."""
    D = json.load(open(data, encoding='utf-8'))
    for rev in dict.fromkeys((start_rev(), 'HEAD')):            # HEAD when the branch committed another item list
        head = subprocess.run(['git', 'show', f'{rev}:site/gear/data.json'], cwd=ROOT, capture_output=True)
        if head.returncode: raise GateFailed(f'git show {rev[:12]}:site/gear/data.json failed')
        H = json.loads(head.stdout)
        if len(H['items']) == len(D['items']): break
    else:
        raise GateFailed('data.json has another item list than HEAD (its wsim indexes would not match); commit the items first')
    D['specs'], D['wsim'] = H['specs'], H['wsim']
    text = json.dumps(D, ensure_ascii=True, separators=(',', ':'))   # the format stat_weights.py and wsim_tools.py write
    start = os.path.join(work, 'start.json')
    for f in (data, start): open(f, 'w', encoding='utf-8').write(text)
    return start


def state(data_path):
    """The stage's whole state: every weight set and every weapon pick row."""
    D = json.load(open(data_path, encoding='utf-8'))
    return {'specs': D['specs'], 'wsim': D['wsim']}


def inner_odd(sw_out):
    """The spec-levels stat_weights.py did not settle the usual way, split into circles and 'not settled'."""
    line = next((l for l in sw_out.splitlines() if l.startswith('Not settled the usual way:')), '')
    items = [x.strip() for x in line.split(':', 1)[1].split('),')] if line else []
    circ = [x.split(' (')[0] for x in items if 'circle' in x]
    loose = [x.split(' (')[0] for x in items if 'not settled' in x]
    return circ, loose


def weights_stage(data, work):
    """The whole weights stage on the data.json at `data`, from the merge-base's weights and picks. Rounds repeat until the
    picks and the weights are both unchanged from the previous round (settled). If the state repeats an earlier
    round (a circle) or MAX_ROUNDS pass, one more stat_weights pass on the final picks makes the weights describe
    the published picks. Prints what circled or did not settle; never fails for that."""
    start = start_from_head(data, work)
    hist, pk = [state(data)], [picks(data)]
    how, moved, wmoved, sw = None, [], [], ''
    for rnd in range(1, MAX_ROUNDS + 1):
        print(f'  round {rnd}')
        sw, msg = weights_round(data, work, rnd, start)
        print('   ', msg)
        now, new = state(data), picks(data)
        moved = sorted(k for k in new if new[k] != pk[-1].get(k))
        wmoved = [f'{k} {L}' for k, sp in now['specs'].items() for L, w in sp['wl'].items() if w != hist[-1]['specs'][k]['wl'].get(L)]
        print(f'    #1 weapon picks changed: {len(moved)} of {len(new)}; weight sets changed: {len(wmoved)}')
        if now == hist[-1]:
            how = f'settled after {rnd} round(s)'; break
        if now in hist[:-1]:
            how = f'circle after {rnd} rounds'; break
        hist.append(now); pk.append(new)
    else:
        how = f'stopped at {MAX_ROUNDS} rounds'
    if not how.startswith('settled'):
        print('  one more weights pass on the final picks')
        sw, _ = weights_round(data, work, 'final', start, pick=False)
    print(f'  {how}' + (('; #1 picks still moving: ' + ', '.join(f'{k} {L}' for k, L in moved)) if moved and not how.startswith('settled') else ''))
    if wmoved and not how.startswith('settled'): print('  weight sets still moving in the last round: ' + ', '.join(wmoved))
    circ, loose = inner_odd(sw)
    print(f'  weights that circled (their circle\'s mean is published): {len(circ)}' + (': ' + ', '.join(circ) if circ else ''))
    print(f'  weights not settled (mean of their last 4 rounds): {len(loose)}' + (': ' + ', '.join(loose) if loose else ''))


def weights_one_round():
    """site/gear/data.json after one weights round from the merge-base's weights and picks, run on a temp copy (the real file
    is not touched). `baseline` records it and --refactor compares it: the whole stage (5 rounds and a last pass,
    about 6 minutes) is too slow for that, and one round already runs every step of it."""
    work = tempfile.mkdtemp(prefix='fts-regen-')
    try:
        data = os.path.join(work, 'data.json')
        shutil.copy(DATA, data)
        weights_round(data, work, 1, start_from_head(data, work))
        return open(data, 'rb').read().replace(b'\r\n', b'\n').decode('utf-8')
    finally:
        shutil.rmtree(work, ignore_errors=True)


def stage_weights(opts):
    if opts['refactor']:                                         # compare only: a refactor writes no new weights
        if not os.path.exists(WEIGHTS_BEFORE): raise GateFailed('--refactor: no weights snapshot; run `regen.py baseline` before the edit')
        print('  one round from the merge-base (weights and picks) on a copy of data.json; the whole stage is too slow here')
        if weights_one_round() != open(WEIGHTS_BEFORE, encoding='utf-8').read():
            raise GateFailed('--refactor: one weights round gives other stat weights or picks than the baseline')
        return
    work = tempfile.mkdtemp(prefix='fts-regen-')                 # stat_weights.py and the search write scratch files
    try:
        weights_stage(DATA, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def stage_addon(opts):
    run([node(), tool('gen_addon_data.mjs')], 'node tools/gen_addon_data.mjs')
    if opts['skip_lua']:
        print('  SKIPPED: addon_test.mjs (--skip-lua): the addon lists were not checked against the site')
        return False
    run([node(), tool('addon_test.mjs')], 'node tools/addon_test.mjs', env=lua_env())
    return True


def stage_charts(opts):
    if opts['refactor']:                                         # compare first: a failing refactor writes nothing
        before = os.path.join(REF, 'charts_before.json')
        if not os.path.exists(before): raise GateFailed('--refactor: no charts snapshot; run `regen.py baseline` before the edit')
        now = run(py(tool('run_charts.py')), 'python tools/run_charts.py  (compare with the baseline)', capture=True)
        if now != open(before, encoding='utf-8').read(): raise GateFailed('--refactor: the charts output differs from the baseline')
    run(py(tool('run_charts.py'), '--write'), 'python tools/run_charts.py --write')


RUN = dict(model=stage_model, weights=stage_weights, addon=stage_addon, charts=stage_charts)


# ---------- commands ----------
def check(deep):
    st, bad = load_stamp(), 0
    for s in ORDER:
        diff = stale(s, st)
        if diff:
            bad += 1
            print(f'STALE {s}: ' + '; '.join(diff[:6]) + (f'; and {len(diff) - 6} more' if len(diff) > 6 else ''))
        else:
            print(f'ok    {s}')
    bad += golden_check()
    if deep:
        bad += deep_addon() + deep_charts()
    if bad: print(f'{bad} stale. Rerun the stale stages: python tools/regen.py --from <first stale stage>')
    return 1 if bad else 0


def golden_check():
    """golden.py check against the committed baseline (tools/golden/baseline/): the model's outputs are unchanged."""
    r = subprocess.run(py(tool('golden/golden.py'), 'check'), cwd=ROOT, capture_output=True, encoding='utf-8')
    last = ((r.stdout or '').strip() or (r.stderr or '').strip() or 'no output').splitlines()[-1]   # the summary, or why it stopped
    if r.returncode:
        diffs = [l for l in (r.stdout or '').splitlines() if l.startswith('DIFF')][:3]
        print('STALE golden: ' + '; '.join(diffs + [last]) + '. Fix it, or promote on purpose: python tools/golden/golden.py promote')
        return 1
    print(f'ok    golden ({last})')
    return 0


def deep_addon():
    outs = files(STAGES['addon'][1])
    keep = {f: open(os.path.join(ROOT, f), 'rb').read() for f in outs if os.path.isfile(os.path.join(ROOT, f))}
    try:
        subprocess.run([node(), tool('gen_addon_data.mjs')], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        now = files(STAGES['addon'][1])
        diff = [f for f in sorted(set(now) | set(keep)) if not os.path.isfile(os.path.join(ROOT, f))
                or f not in keep or open(os.path.join(ROOT, f), 'rb').read().replace(b'\r\n', b'\n') != keep[f].replace(b'\r\n', b'\n')]
    finally:
        for f in files(STAGES['addon'][1]):
            if f not in keep: os.remove(os.path.join(ROOT, f))
        for f, b in keep.items(): open(os.path.join(ROOT, f), 'wb').write(b)
    print(('DEEP STALE addon: regenerating changes ' + ', '.join(diff)) if diff else 'deep  addon: regenerated output identical')
    return 1 if diff else 0


def deep_charts():
    out = json.loads(subprocess.run(py(tool('run_charts.py')), cwd=ROOT, check=True, capture_output=True, encoding='utf-8').stdout)
    want = '\n'.join(p + json.dumps(out[p.strip()[6:-1]], separators=(',', ':'), ensure_ascii=False) + ';' for p in CHART_LINES)
    have = chart_lines(open(os.path.join(ROOT, CHART_PAGE), encoding='utf-8').read())
    print('DEEP STALE charts: the model gives other numbers than the page' if want != have else 'deep  charts: rerun output identical')
    return 1 if want != have else 0


def baseline():
    os.makedirs(REF, exist_ok=True)                              # the golden outputs' baseline is committed, not written here
    open(os.path.join(REF, 'charts_before.json'), 'w', encoding='utf-8').write(
        run(py(tool('run_charts.py')), 'python tools/run_charts.py > tools/golden/ref/charts_before.json', capture=True))
    open(os.path.join(REF, 'gear_before.json'), 'w', encoding='utf-8').write(
        run([node(), tool('gear_snapshot.mjs')], 'node tools/gear_snapshot.mjs > tools/golden/ref/gear_before.json', capture=True))
    print('  $ one weights round on a copy of data.json > tools/golden/ref/weights_before.json  (about 1.5 min)', flush=True)
    open(WEIGHTS_BEFORE, 'w', encoding='utf-8', newline='\n').write(weights_one_round())
    print('baseline written to tools/golden/ref/ (golden outputs: the committed tools/golden/baseline/). '
          'After the edit: python tools/regen.py --refactor')


def gear_same(when):
    before = os.path.join(REF, 'gear_before.json')
    if not os.path.exists(before): raise GateFailed('--refactor: no Gear Finder snapshot; run `regen.py baseline` before the edit')
    if run([node(), tool('gear_snapshot.mjs')], f'node tools/gear_snapshot.mjs  (compare with the baseline, {when})', capture=True) != open(before, encoding='utf-8').read():
        raise GateFailed(f'--refactor: the Gear Finder snapshot differs from the baseline ({when})')


def main(argv):
    flags = {a for a in argv if a.startswith('--')}
    known = {'--check', '--deep', '--from', '--refactor', '--skip-lua'}
    if flags - known: sys.exit(__doc__ + f'\nunknown option(s): {", ".join(sorted(flags - known))}')
    words = [a for i, a in enumerate(argv) if not a.startswith('--') and (i == 0 or argv[i - 1] != '--from')]
    if sys.version_info[:2] != (3, 12):
        print(f'warning: Python {sys.version.split()[0]}; the site runs 3.12 and other versions can differ in the last bits', file=sys.stderr)
    if '--check' in flags: return check('--deep' in flags)
    if words[:1] == ['stamp']:
        stages = words[1:] or ORDER
        bad = [s for s in stages if s not in STAGES]
        if bad: sys.exit(f'unknown stage(s): {", ".join(bad)}')
        save_stamp(stages); print('stamped:', ', '.join(stages)); return 0
    if words[:1] == ['baseline']:
        baseline(); return 0
    if '--from' in argv:
        i = argv.index('--from')
        start = argv[i + 1] if i + 1 < len(argv) else None
        if start not in STAGES: sys.exit(f'--from: one of {", ".join(ORDER)}')
        words += ORDER[ORDER.index(start):]
    bad = [s for s in words if s not in STAGES]
    if bad: sys.exit(__doc__ + f'\nunknown stage(s): {", ".join(bad)}')
    stages = [s for s in ORDER if s in words] if words else ORDER
    opts = dict(refactor='--refactor' in flags, skip_lua='--skip-lua' in flags)
    try:
        pre_gate()
        if opts['refactor']: gear_same('before the stages')     # a refactor also leaves the Gear Finder page identical
        for s in stages:
            print(f'stage: {s}')
            if RUN[s](opts) is False:                            # a gate was skipped: not stamped as checked
                print(f'  done, NOT stamped {s} (a gate was skipped)')
                continue
            save_stamp([s])
            print(f'  ok, stamped {s}')
        if opts['refactor']: gear_same('after the stages')      # ...and no stage changed it
    except GateFailed as e:
        print(f'FAILED: {e}. Stopped; later stages were not run.', file=sys.stderr)
        return 1
    if 'charts' in stages:
        print('Check the DPS Charts page\'s "How these numbers were made" section if its numbers changed (see above).')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
