"""Run every gate, work out what moved since main, check it against the ticket's Expected changes, and write a report.

    py tools/verify.py --set-ticket agent-review/03   # once per branch: the ticket this branch works on (local git setting)
    py tools/verify.py                                # quick mode: a fast check while working
    py tools/verify.py --full                         # full mode: the same with regen.py --check --deep (before a PR)
    py tools/verify.py --self-test                    # the scope check on made-up diffs and tickets; never reads .scratch/
    python tools/verify.py --ci                       # CI (.github/workflows/verify.yml): full mode, block from the PR body

CI mode (ticket agent-review/04) reads the Expected changes block from the pull request body in $PR_BODY (one
```expected fence, the ticket's block copied as is) instead of the ticket, since .scratch/ is not on GitHub. It always
runs full mode, never uses the cache, skips ticket_check.py, always runs the page snapshots, and writes the report,
with the block it used at the top, to $VERIFY_REPORT_DIR (default: a verify-report folder in the temp folder), with
the page snapshots' contact sheet in its pages/ folder. A body with no valid block fails.

The pull request hook (.claude/settings.json, .claude/hooks/verify_gate.sh) runs `--hook` before every `gh pr create`
(full mode), and blocks the command when verify fails or anything is uncommitted. Agents never bypass it. Commits are
not gated (ticket agent-review/12): local commits on a ticket branch are free checkpoints. The hook also needs a tools/review.py report (ticket agent-review/06) for the current commit, and blocks while that report has
a confirmed finding or a failed or incomplete review the owner has not waived (ticket agent-review/17).
The hook also requires the body as a file (`--body-file`, ticket agent-review/14) holding exactly one ```expected fence
equal to the ticket's block (the combined block for a batch); `--body` or no body file is blocked. A `gh pr edit` that
sets the body gets that fence check only, not a full verify: CI reruns on the push. Other `gh pr edit` calls pass.

Gates, in order (all run; any failure fails verify):
  py tools/ticket_check.py, regen.py --check (--deep in full mode), golden.py check, sync_check.py (tools/sync.py on
  throwaway repositories, ticket agent-review/07), pr_body.py --self-test (agent-review/14), close_ticket.py --self-test
  (the after-merge close-out on a made-up .scratch/, agent-review/23), talents_check.py (every talent
  the models and chart builds name is in site/calc/talents.json, class-tuning-dec-2026/02), run_golden.lua (Lua port against
  the golden baseline), node classes_check.mjs, item_fields_check.mjs and addon_test.mjs, gear_rank_check.py
  when rank.js, gear_rank.py or data.json changed, and node page_snapshot.mjs (ticket agent-review/05): always on
  CI, locally only when site/ or the snapshot tool's inputs changed (PAGE_INPUTS). Its exit code is the integration
  check of the combined site; it also reports what moved on the pages.

What moved, against the merge-base with main (nothing is rerun for it):
  golden  cases of tools/golden/baseline/outputs.jsonl.gz that differ, by class, spec and level
  charts  rows of the DPS Charts arrays (D, HD, TD in site/charts/index.html), by spec key (level 60)
  gear    site/gear/data.json's stat weights ("specs") and weapon picks ("wsim"), by spec and level
  files   every file that differs from the merge-base: committed, staged, unstaged, or untracked and not ignored
  pages   page views whose text changed (page_snapshot.mjs renders the merge-base's site/ and this tree's), and the
          screenshots that differ pixel for pixel, shown on a contact sheet next to the report. Pixel changes are
          listed, never failed.
  sizes   how much each moved (agent-review/22): per spec, one line per moved golden result (DPS, TPS, HPS, time to
          out of mana) with its range of percent change and largest move, each changed chart value old and new, and
          the largest stat weight change and changed #1 weapon picks. Per-case detail only in the .json. Information
          only: it never fails verify.

Scope: each move must be allowed by the ticket's `golden`, `charts`, `gear` or `pages` line. Each changed file must match a
`files` glob, or be a generated file carrying an allowed move: the golden baseline (golden), the charts page's arrays
(charts), data.json's specs and wsim (gear), addon Data/*.lua (follows the addon stage's inputs), and
tools/data/regen_stamp.json (follows any generated file). Anything else fails, and the report names it.

The ticket comes from the local git setting branch.<name>.ticket (never committed). The report goes to
.scratch/<folder>/reports/<NN>-verify.md, with a .json copy, and the page snapshots' contact sheet to <NN>-pages/. A pass is cached in .git/ against the exact file contents
and mode, so the same tree is not checked twice; a full pass also covers quick.
"""
import argparse
import glob
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ticket_check  # noqa: E402  (read_expected, load_spec_keys, MAX_LEVEL; the fast-lane test and GUARD_RAILS)

MAX_LEVEL = ticket_check.MAX_LEVEL
GOLDEN_GZ = 'tools/golden/baseline/outputs.jsonl.gz'
GOLDEN_FILES = {GOLDEN_GZ, 'tools/golden/baseline/meta.json'}
CHART_PAGE = 'site/charts/index.html'
CHART_ARRAYS = ('  const D=', '  const HD=', '  const TD=')
GEAR_DATA = 'site/gear/data.json'
GEAR_KEYS = ('specs', 'wsim')                     # the parts of data.json the weights stage writes
ADDON_DATA = 'addon/ForeverToolset/Data/*.lua'
STAMP = 'tools/data/regen_stamp.json'
RANK_INPUTS = ('site/gear/rank.js', 'tools/gear_rank.py', GEAR_DATA)
# A local verify runs the page snapshots only when one of these changed (CI always runs them): the site, with the
# model and the generated data it shows, and what decides the snapshot views.
PAGE_INPUTS = ('site/**', 'tools/page_snapshot.mjs', 'tools/package.json', 'tools/package-lock.json',
               'tools/golden/payloads.py', 'tools/items.py', 'tools/classes.py', 'tools/data/*.json')
PAGE_INSTALL = 'cd tools && npm ci && npx playwright install chromium'

# golden case ids are <Class>/<role>/<primary tree>/L<level>/...; chart-row ids are spec keys (level 60).
# Shaman/tank is the Enhancement tree with a shield: it counts as enhancement-shaman.
GOLDEN_SPEC = {
    ('Warrior', 'dps', 0): 'arms-warrior', ('Warrior', 'dps', 1): 'fury-warrior', ('Warrior', 'tank', 2): 'protection-warrior',
    ('Paladin', 'heal', 0): 'holy-paladin', ('Paladin', 'tank', 1): 'protection-paladin', ('Paladin', 'dps', 2): 'retribution-paladin',
    ('Hunter', 'dps', 0): 'beast-mastery-hunter', ('Hunter', 'dps', 1): 'marksmanship-hunter', ('Hunter', 'dps', 2): 'survival-hunter',
    ('Rogue', 'dps', 0): 'assassination-rogue', ('Rogue', 'dps', 1): 'combat-rogue', ('Rogue', 'dps', 2): 'subtlety-rogue',
    ('Priest', 'heal', 0): 'discipline-priest', ('Priest', 'heal', 1): 'holy-priest', ('Priest', 'dps', 2): 'shadow-priest',
    ('Shaman', 'dps', 0): 'elemental-shaman', ('Shaman', 'dps', 1): 'enhancement-shaman', ('Shaman', 'tank', 1): 'enhancement-shaman',
    ('Shaman', 'heal', 2): 'restoration-shaman',
    ('Mage', 'dps', 0): 'arcane-mage', ('Mage', 'dps', 1): 'fire-mage', ('Mage', 'dps', 2): 'frost-mage',
    ('Warlock', 'dps', 0): 'affliction-warlock', ('Warlock', 'dps', 1): 'demonology-warlock', ('Warlock', 'dps', 2): 'destruction-warlock',
    ('Druid', 'dps', 0): 'balance-druid', ('Druid', 'dps', 1): 'feral-dps-druid', ('Druid', 'tank', 1): 'feral-tank-druid',
    ('Druid', 'heal', 2): 'restoration-druid',
}
CHART_LABELS = {'Enhancement Shaman (Rockbiter)': 'enhancement-shaman'}   # tank chart rows not named by their label

# Reviewer lenses (tools/review.py runs them, ticket agent-review/06), picked by the changed paths; the highest tier
# wins. The implementing agent cannot pick a lighter set.
LENS_NAMES = {'scope': 'Ticket and scope', 'port': 'Python and Lua port', 'modeling': 'Modeling rules and regressions'}
REVIEWERS = [
    (('site/calc/py/*', 'addon/ForeverToolset/Model/*.lua', 'tools/stat_weights.py', 'tools/chart_builds.py',
      'tools/calc_model.py', 'tools/wsim_tools.py', 'tools/gear_weapons.py', 'site/gear/stat_weights_sim.txt'),
     ('scope', 'port', 'modeling')),
    (('site/*/index.html', 'site/index.html', 'site/gear/rank.js', 'tools/gear_rank.py'), ('scope', 'modeling')),
]
REVIEWERS_DEFAULT = ('scope',)


# ---------- git ----------
def git(*args, binary=False, check=True, cwd=None):
    r = subprocess.run(['git', *args], cwd=cwd or ROOT, capture_output=True)
    if check and r.returncode:
        raise SystemExit(f'verify: git {" ".join(args)} failed: {r.stderr.decode(errors="replace").strip()}')
    return r.stdout if binary else r.stdout.decode('utf-8', errors='replace')


def branch():
    b = git('symbolic-ref', '--quiet', '--short', 'HEAD', check=False).strip()
    return b or None


def merge_base():
    """The newest merge-base with origin/main or main (either can lag the other)."""
    bases = [b for b in (git('merge-base', 'HEAD', ref, check=False).strip() for ref in ('origin/main', 'main')) if b]
    if not bases:
        raise SystemExit('verify: no merge-base with origin/main or main')
    for a in bases:
        if all(subprocess.run(['git', 'merge-base', '--is-ancestor', b, a], cwd=ROOT).returncode == 0 for b in bases):
            return a
    return bases[0]


def show(rev, path):
    """A file's bytes at rev, or None if it is not there."""
    r = subprocess.run(['git', 'show', f'{rev}:{path}'], cwd=ROOT, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def read_now(path):
    """A file's bytes on disk, or None. On Windows they carry CRLF, so never compare them raw with show()'s output."""
    p = os.path.join(ROOT, path)
    return open(p, 'rb').read() if os.path.isfile(p) else None


def changed_files(mb):
    """Every path that differs from the merge-base: committed, staged, unstaged, and untracked files not ignored."""
    tracked = git('diff', '--name-only', '--no-renames', '-z', mb).split('\0')
    untracked = git('ls-files', '--others', '--exclude-standard', '-z').split('\0')
    return sorted({p for p in tracked + untracked if p})


# ---------- what moved ----------
def golden_cases(raw):
    if raw is None:
        return None
    out = {}
    for line in gzip.decompress(raw).decode('utf-8').splitlines():
        if line.strip():
            d = json.loads(line)
            out[(d['id'], d['mode'])] = d['out']
    return out


def golden_spec(case_id, mode):
    """(spec key or None, level) of a golden case."""
    if mode == 'chart-row':
        return case_id, MAX_LEVEL
    parts = case_id.split('/')
    try:
        cls, role, tree, lvl = parts[0], parts[1], int(parts[2]), int(parts[3].lstrip('L'))
    except (IndexError, ValueError):
        return None, None
    return GOLDEN_SPEC.get((cls, role, tree)), lvl


def golden_moves(old_raw, new_raw):
    """[(spec, level, case label)] for every golden case added, removed or changed."""
    old, new = golden_cases(old_raw), golden_cases(new_raw)
    if old == new:
        return []
    old, new = old or {}, new or {}
    out = []
    for key in sorted(set(old) | set(new)):
        if old.get(key) != new.get(key):
            spec, lvl = golden_spec(*key)
            out.append((spec, lvl, key[0] if key[0] != spec else f'{spec} chart-row'))
    return out


def chart_rows(text):
    """{(array, label): row} from the charts page's three array lines."""
    out = {}
    for line in (text or '').replace('\r\n', '\n').split('\n'):
        for p in CHART_ARRAYS:
            if line.startswith(p):
                for row in json.loads(line[len(p):].rstrip().rstrip(';')):
                    out[(p.strip()[6:-1], row[0])] = row
    return out


def chart_hand_text(text):
    """The charts page without its generated array lines: a change here is a hand edit."""
    return '\n'.join(l for l in (text or '').replace('\r\n', '\n').split('\n') if not l.startswith(CHART_ARRAYS))


def label_specs(spec_table):
    m = {v['label']: k for k, v in spec_table.items()}
    m.update(CHART_LABELS)
    return m


def chart_moves(old_text, new_text, labels):
    old, new = chart_rows(old_text), chart_rows(new_text)
    out = []
    for key in sorted(set(old) | set(new)):
        if old.get(key) != new.get(key):
            arr, label = key
            out.append((labels.get(label) or labels.get(re.sub(r'\s*\(.*\)$', '', label)), MAX_LEVEL, f'{arr}: {label}'))
    return out


def _levels(d):
    return isinstance(d, dict) and d and all(re.fullmatch(r'\d+', k) for k in d)


def gear_moves(old, new):
    """[(spec, level or None, what)] for data.json's stat weights and weapon picks; level None = every level."""
    out = []
    for part in GEAR_KEYS:
        a, b = (old or {}).get(part) or {}, (new or {}).get(part) or {}
        for spec in sorted(set(a) | set(b)):
            sa, sb = a.get(spec), b.get(spec)
            if sa == sb:
                continue
            if part == 'wsim':
                fields = {'picks': (sa, sb)}
            elif isinstance(sa, dict) and isinstance(sb, dict):
                fields = {f: (sa.get(f), sb.get(f)) for f in sorted(set(sa) | set(sb)) if sa.get(f) != sb.get(f)}
            else:
                out.append((spec, None, f'{part}: whole spec'))
                continue
            for f, (fa, fb) in fields.items():
                if (_levels(fa) or fa in (None, {})) and (_levels(fb) or fb in (None, {})) and (fa or fb):
                    fa, fb = fa or {}, fb or {}
                    for lvl in sorted({*fa, *fb}, key=int):
                        if fa.get(lvl) != fb.get(lvl):
                            out.append((spec, int(lvl), f'{"weapon picks" if part == "wsim" else f}'))
                else:
                    out.append((spec, None, f'{part}.{f}'))
    return out


# ---------- how much each number moved (agent-review/22): information only, never a gate ----------
# A golden case's named results; chart-row cases hold each as {'value': x}, and their HPS as hps.value.
GOLDEN_NUMBERS = (('dps', 'st', 'single-target DPS'), ('dps', 'aoe', 'burst AoE DPS'),
                  ('dps', 'aoe_sus', 'sustained AoE DPS'), ('tps', 'st', 'single-target TPS'), ('tps', 'aoe', 'AoE TPS'),
                  ('hps', 'hps', 'HPS'), ('hps', 'oom_s', 'time to out of mana'))
CHART_COLUMNS = {'D': ('single target', 'burst AoE', 'sustained AoE'), 'HD': ('HPS', 'time to out of mana'),
                 'TD': ('single target', 'AoE')}       # the value columns after [label, class]
LARGE = 20                                             # a move of this many percent or more gets the word "(large)"


def golden_numbers(out):
    """{result name: value} for the named results a golden case's output has."""
    try:
        o = json.loads(out) if isinstance(out, str) else out
    except ValueError:
        return {}
    res = {}
    for part, field, name in GOLDEN_NUMBERS:
        p = o.get(part) if isinstance(o, dict) else None
        if not isinstance(p, dict):
            continue
        v = p.get('value') if (part, field) == ('hps', 'hps') and 'hps' not in p else p.get(field)
        if isinstance(v, dict):
            v = v.get('value')
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            res[name] = v
    return res


def pct(a, b):
    """Percent change from a to b; None for a move from 0."""
    return None if not a else (b - a) / abs(a) * 100


def fmt_pct(p):
    return f'{"-" if p < 0 else "+"}<0.1%' if 0 < abs(p) < 0.05 else f'{p:+.1f}%'


def fmt_num(x):
    return f'{x:.1f}' if isinstance(x, float) else str(x)


def pct_range(vals):
    """'-2.1% to -5.0%': smallest move first when all go one way, else lowest to highest."""
    if all(v <= 0 for v in vals) or all(v >= 0 for v in vals):
        lo, hi = min(vals, key=abs), max(vals, key=abs)
    else:
        lo, hi = min(vals), max(vals)
    return fmt_pct(lo) if fmt_pct(lo) == fmt_pct(hi) else f'{fmt_pct(lo)} to {fmt_pct(hi)}'


def size_line(name, rows, unit='case'):
    """One line for one moved number: count, levels, range of percent, the largest move. rows: [(label, level, a, b)]."""
    n, lv = len(rows), [r[1] for r in rows]
    s = f'{name}: {n} {unit}{"s" if n != 1 else ""}, level{"s" if len(set(lv)) > 1 else ""} {ranges(lv)}'
    pc = [(pct(a, b), label, a, b) for label, _, a, b in rows if pct(a, b) is not None]
    if pc:
        s += ', ' + pct_range([p for p, *_ in pc])
    if len(pc) < n:
        s += f', {n - len(pc)} from 0'
    if pc:
        p, label, a, b = max(pc, key=lambda x: abs(x[0]))
        s += f'; largest {label} {fmt_num(a)} → {fmt_num(b)} ({fmt_pct(p)})' + (' (large)' if abs(p) >= LARGE else '')
    else:
        label, _, a, b = rows[0]
        s += f'; for example {label} {fmt_num(a)} → {fmt_num(b)} (from 0)'
    return s


def golden_sizes(old_raw, new_raw):
    """({spec: [line]}, {spec: {result: [case detail]}}) for the golden cases that moved."""
    old, new = golden_cases(old_raw) or {}, golden_cases(new_raw) or {}
    per = {}
    for key in sorted(set(old) | set(new)):
        a, b = old.get(key), new.get(key)
        if a == b:
            continue
        spec, lvl = golden_spec(*key)
        s = per.setdefault(spec or 'unknown spec', dict(numbers={}, other=0, new=0, removed=0))
        if a is None or b is None:
            s['new' if a is None else 'removed'] += 1
            continue
        na, nb = golden_numbers(a), golden_numbers(b)
        label = key[0] if key[0] != spec else f'{spec} chart-row'
        hit = False
        for *_, name in GOLDEN_NUMBERS:
            if (name in na or name in nb) and na.get(name, 0) != nb.get(name, 0):
                s['numbers'].setdefault(name, []).append((label, lvl, na.get(name, 0), nb.get(name, 0)))
                hit = True
        s['other'] += not hit
    lines, detail = {}, {}
    for spec, s in sorted(per.items()):
        L = [size_line(name, s['numbers'][name]) for *_, name in GOLDEN_NUMBERS if name in s['numbers']]
        if s['other']:
            L.append(f'{s["other"]} case{"s" if s["other"] != 1 else ""} moved only in rotation or breakdown')
        if s['new'] or s['removed']:
            L.append(f'{s["new"]} new, {s["removed"]} removed')
        lines[spec] = L
        detail[spec] = {name: [dict(case=c, level=l, before=a, after=b, pct=pct(a, b)) for c, l, a, b in rows]
                        for name, rows in s['numbers'].items()}
    return lines, detail


def chart_sizes(old_text, new_text, labels):
    """{spec: [line]}: one line per changed chart row value, old and new."""
    old, new = chart_rows(old_text), chart_rows(new_text)
    lines = {}
    for key in sorted(set(old) | set(new)):
        a, b = old.get(key), new.get(key)
        if a == b:
            continue
        arr, label = key
        spec = labels.get(label) or labels.get(re.sub(r'\s*\(.*\)$', '', label)) or 'unknown spec'
        L = lines.setdefault(spec, [])
        if a is None or b is None:
            L.append(f'{arr}: {label}, {"new" if a is None else "removed"} row')
            continue
        cols = CHART_COLUMNS.get(arr, ())
        for i in range(2, max(len(a), len(b))):
            x, y = (a[i] if i < len(a) else None), (b[i] if i < len(b) else None)
            if x == y:
                continue
            col = cols[i - 2] if i - 2 < len(cols) else f'column {i + 1}'
            if not all(isinstance(v, (int, float)) for v in (x, y)):
                L.append(f'{arr}: {label}, {col} {x} → {y}')
                continue
            p = pct(x, y)
            L.append(f'{arr}: {label}, {col} {fmt_num(x)} → {fmt_num(y)} '
                     + ('(from 0)' if p is None else f'({fmt_pct(p)})' + (' (large)' if abs(p) >= LARGE else '')))
        if a[:2] != b[:2]:
            L.append(f'{arr}: {label}, class column {a[1]} → {b[1]}')
    return lines


def gear_sizes(old, new):
    """({spec: [line]}, {spec: [weight detail]}) for data.json's stat weights and weapon picks."""
    from items import G
    old, new = old or {}, new or {}
    names = {}
    for data in (old, new):
        for it in data.get('items') or []:
            names.setdefault(it[G.id], it[G.name])
    pick = lambda e: 'none' if not e else ' + '.join(names.get(i, f'item {i}') for i in e if i is not None)
    oa, ob, wa, wb = (old.get('specs') or {}, new.get('specs') or {}, old.get('wsim') or {}, new.get('wsim') or {})
    lines, detail = {}, {}
    for spec in sorted(set(oa) | set(ob) | set(wa) | set(wb)):
        L = []
        sa, sb = oa.get(spec), ob.get(spec)
        if sa != sb:
            if sa is None or sb is None:
                L.append('new spec' if sa is None else 'removed spec')
            else:
                la, lb = sa.get('wl') or {}, sb.get('wl') or {}
                lvls = sorted({l for l in {*la, *lb} if la.get(l) != lb.get(l)}, key=int)
                ch = []
                for l in lvls:
                    x, y = la.get(l) or {}, lb.get(l) or {}
                    ch += [(st, int(l), x.get(st, 0), y.get(st, 0)) for st in sorted({*x, *y}) if x.get(st, 0) != y.get(st, 0)]
                if lvls:
                    s = f'weights changed at {len(lvls)} level{"s" if len(lvls) != 1 else ""}'
                    pc = [(pct(a, b), st, l, a, b) for st, l, a, b in ch if pct(a, b) is not None]
                    if pc:
                        p, st, l, a, b = max(pc, key=lambda x: abs(x[0]))
                        s += f'; largest {st} at L{l} {a:g} → {b:g} ({fmt_pct(p)})' + (' (large)' if abs(p) >= LARGE else '')
                    elif ch:
                        st, l, a, b = ch[0]
                        s += f'; for example {st} at L{l} {a:g} → {b:g} (from 0)'
                    L.append(s)
                    detail[spec] = [dict(stat=st, level=l, before=a, after=b, pct=pct(a, b)) for st, l, a, b in ch]
                other = sorted(f for f in {*sa, *sb} if f != 'wl' and sa.get(f) != sb.get(f))
                if other:
                    L.append('also changed: ' + ', '.join(other))
        pa, pb = wa.get(spec) or {}, wb.get(spec) or {}
        if pa != pb:
            firsts, rest = [], 0
            for l in sorted({*pa, *pb}, key=int):
                x, y = pa.get(l) or [], pb.get(l) or []
                if x == y:
                    continue
                if (x[:1] or [None]) != (y[:1] or [None]):
                    firsts.append((int(l), pick(x[0] if x else None), pick(y[0] if y else None)))
                else:
                    rest += 1
            i = 0
            while i < len(firsts):                              # same old → new on following levels: one line
                j = i
                while j + 1 < len(firsts) and firsts[j + 1][0] == firsts[j][0] + 1 and firsts[j + 1][1:] == firsts[i][1:]:
                    j += 1
                lv = f'L{firsts[i][0]}' if i == j else f'L{firsts[i][0]}-{firsts[j][0]}'
                L.append(f'#1 weapon at {lv}: {firsts[i][1]} → {firsts[i][2]}')
                i = j + 1
            if rest:
                L.append(f'weapon places 2 and 3 changed at {rest} level{"s" if rest != 1 else ""}')
        if L:
            lines[spec] = L
    return lines, detail


def move_sizes(old_golden, new_golden, old_chart, new_chart, old_gear, new_gear, labels):
    """{'lines': {key: {spec: [line]}}, 'detail': {...}}. Information only: an error here is reported, never failed."""
    try:
        g, gd = golden_sizes(old_golden, new_golden)
        r, rd = gear_sizes(old_gear, new_gear)
        return dict(lines=dict(golden=g, charts=chart_sizes(old_chart, new_chart, labels), gear=r),
                    detail=dict(golden=gd, gear=rd))
    except Exception as e:                                  # noqa: BLE001  (never let the sizes fail verify)
        return dict(lines={}, detail={}, error=f'{type(e).__name__}: {e}')


def gear_hand_part(data):
    return {k: v for k, v in (data or {}).items() if k not in GEAR_KEYS}


def load_json(raw):
    return json.loads(raw.decode('utf-8')) if raw is not None else None


def what_moved(mb, labels):
    """moves {golden, charts, gear: [(spec, level, what)]}, facts about hand edits inside generated files, and how
    much each number moved (move_sizes)."""
    old_chart, new_chart = show(mb, CHART_PAGE), read_now(CHART_PAGE)
    old_chart = old_chart.decode('utf-8') if old_chart is not None else None
    new_chart = new_chart.decode('utf-8') if new_chart is not None else None
    old_gear, new_gear = load_json(show(mb, GEAR_DATA)), load_json(read_now(GEAR_DATA))
    old_golden, new_golden = show(mb, GOLDEN_GZ), read_now(GOLDEN_GZ)
    moves = dict(golden=golden_moves(old_golden, new_golden),
                 charts=chart_moves(old_chart, new_chart, labels),
                 gear=gear_moves(old_gear, new_gear))
    facts = dict(chart_hand=chart_hand_text(old_chart) != chart_hand_text(new_chart),
                 gear_hand=gear_hand_part(old_gear) != gear_hand_part(new_gear))
    sizes = (move_sizes(old_golden, new_golden, old_chart, new_chart, old_gear, new_gear, labels)
             if any(moves.values()) else dict(lines={}, detail={}))
    return moves, facts, sizes


# ---------- the scope check (pure: --self-test drives it) ----------
def glob_re(g):
    """A path glob: `*` and `?` stay inside one folder, `**` crosses folders."""
    out, i = '', 0
    while i < len(g):
        if g.startswith('**', i):
            out, i = out + '.*', i + 2
        elif g[i] in '*?':
            out, i = out + ('[^/]*' if g[i] == '*' else '[^/]'), i + 1
        else:
            out, i = out + re.escape(g[i]), i + 1
    return re.compile(out + r'\Z')


def match(path, globs):
    return any(glob_re(g).match(path) for g in globs)


def page_match(view, globs):
    """A `pages:` glob against a view name: `*` may cross `/`, and a name without `*` also covers the views under it
    (`charts/dps` covers `charts/dps/st`)."""
    for g in globs:
        if '*' in g:
            if re.fullmatch('.*'.join(re.escape(p) for p in g.split('*')), view):
                return True
        elif view == g or view.startswith(g.rstrip('/') + '/'):
            return True
    return False


def allowed(rule, spec, lvl):
    if rule == 'all':
        return True
    if spec is None:
        return False
    for s, lo, hi in rule:
        if s == spec and (lo <= lvl <= hi if lvl is not None else (lo, hi) == (1, MAX_LEVEL)):
            return True
    return False


def scope_check(block, changed, moves, facts, addon_inputs=(), pages=()):
    """Errors for every move or changed file the Expected changes block does not allow. pages: the page views whose
    text changed."""
    errors = []
    for key in ('golden', 'charts', 'gear'):
        bad = [(s, l, w) for s, l, w in moves.get(key, []) if not allowed(block[key], s, l)]
        for s, l, w in bad[:20]:
            errors.append(f'{key}: {w} moved ({s or "unknown spec"}{"" if l is None else f" level {l}"}), '
                          f'not allowed by `{key}:`')
        if len(bad) > 20:
            errors.append(f'{key}: and {len(bad) - 20} more moves outside `{key}:`')
    rule = block.get('pages') or []
    bad = [v for v in pages if rule != 'all' and not page_match(v, rule)]
    errors += [f'pages: {v} changed, not allowed by `pages:`' for v in bad[:20]]
    if len(bad) > 20:
        errors.append(f'pages: and {len(bad) - 20} more views outside `pages:`')
    files_ok = lambda p: match(p, block['files'])
    generated = []
    for p in changed:
        if files_ok(p):
            if p in GOLDEN_FILES or p in (CHART_PAGE, GEAR_DATA) or match(p, [ADDON_DATA]):
                generated.append(p)                             # a listed generated file still implies the stamp
            continue
        why = None
        if p in GOLDEN_FILES:
            why = None if moves.get('golden') else 'changed, but no golden case moved'
        elif p == CHART_PAGE:
            why = ('hand edits outside the chart arrays' if facts.get('chart_hand')
                   else None if moves.get('charts') else 'changed, but no chart row moved')
        elif p == GEAR_DATA:
            why = ('changes outside the stat weights and weapon picks' if facts.get('gear_hand')
                   else None if moves.get('gear') else 'changed, but no weight or pick moved')
        elif match(p, [ADDON_DATA]):
            ins = [c for c in changed if match(c, addon_inputs)]
            why = None if ins else 'generated addon data changed, but none of its inputs did'
        elif p == STAMP:
            continue                                            # judged below, once the generated files are known
        else:
            why = 'not in `files:`'
        if why:
            errors.append(f'out of scope: {p}: {why}')
        else:
            generated.append(p)
    if STAMP in changed and not files_ok(STAMP) and not generated:
        errors.append(f'out of scope: {STAMP}: changed, but no generated file moved')
    return errors


# ---------- summaries ----------
def ranges(levels):
    lv = sorted({l for l in levels if l is not None})
    out, i = [], 0
    while i < len(lv):
        j = i
        while j + 1 < len(lv) and lv[j + 1] == lv[j] + 1:
            j += 1
        out.append(str(lv[i]) if i == j else f'{lv[i]}-{lv[j]}')
        i = j + 1
    if None in levels:
        out.insert(0, 'every level')
    return ', '.join(out)


def summary(moves):
    """{key: [line]} grouped by spec."""
    out = {}
    for key, ms in moves.items():
        by = {}
        for s, l, _ in ms:
            by.setdefault(s or 'unknown spec', []).append(l)
        out[key] = [f'{s}: {len(ls)} {"case" if key == "golden" else "row" if key == "charts" else "change"}'
                    f'{"s" if len(ls) != 1 else ""} (level{"s" if len(set(ls)) > 1 else ""} {ranges(ls)})'
                    for s, ls in sorted(by.items())]
    return out


def lenses(changed):
    """The reviewer lens ids for these changed paths."""
    for globs, ids in REVIEWERS:
        if any(match(p, globs) for p in changed):
            return list(ids)
    return list(REVIEWERS_DEFAULT)


def reviewers(changed):
    return ', '.join(LENS_NAMES[i] for i in lenses(changed))


# ---------- gates ----------
def gate_commands(full, changed, ci=False, pages=None):
    import regen                                                # PATH for node; its node() and lua() finders
    py = sys.executable
    env = dict(os.environ)
    cmds = [] if ci else [('python tools/ticket_check.py', [py, 'tools/ticket_check.py'], None)]   # needs .scratch/
    cmds += [('python tools/regen.py --check' + (' --deep' if full else ''),
              [py, 'tools/regen.py', '--check'] + (['--deep'] if full else []), None),
             ('python tools/golden/golden.py check', [py, 'tools/golden/golden.py', 'check'], None),
             ('python tools/sync_check.py', [py, 'tools/sync_check.py'], None),           # agent-review/07
             ('python tools/pr_body.py --self-test', [py, 'tools/pr_body.py', '--self-test'], None),   # agent-review/14
             ('python tools/close_ticket.py --self-test', [py, 'tools/close_ticket.py', '--self-test'], None),  # A23
             ('python tools/talents_check.py', [py, 'tools/talents_check.py'], None)]   # class-tuning-dec-2026/02
    try:
        lua = regen.lua()
        env['LUA'] = lua
        cmds.append(('lua tools/golden/run_golden.lua', [lua, 'tools/golden/run_golden.lua'], None))
    except regen.GateFailed as e:
        cmds.append(('lua tools/golden/run_golden.lua', None, str(e)))
    try:
        node = regen.node()
    except regen.GateFailed:
        node = None
    for name in ('classes_check.mjs', 'item_fields_check.mjs', 'addon_test.mjs'):
        cmds.append((f'node tools/{name}', [node, f'tools/{name}'] if node else None, None if node else 'Node not found'))
    if any(p in RANK_INPUTS for p in changed):
        cmds.append(('python tools/gear_rank_check.py', [py, 'tools/gear_rank_check.py'], None))
    if pages:
        name = 'node tools/page_snapshot.mjs --base <merge-base>'
        if not node:
            cmds.append((name, None, f'Node not found (page snapshots need Node and Playwright: {PAGE_INSTALL})'))
        else:
            cmds.append((name, [node, 'tools/page_snapshot.mjs', '--base', pages['base'], '--out', pages['out'],
                                '--json', pages['json'], '--python', py], None))
    return cmds, env


def page_paths(ref, ci):
    """Where the page snapshot puts its contact sheet (a folder) and its result (JSON), next to the report."""
    if ci:
        out = os.path.join(ci_report_dir(), 'pages')
    else:
        folder, nn = ticket_check.REF.match(ref).groups()
        out = os.path.join(ROOT, '.scratch', folder, 'reports', f'{nn}-pages')
    return out, out + '.json'


def read_pages(path):
    try:
        return json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError):
        return None


def run_gates(full, changed, quiet, ci=False, pages=None):
    results = []
    cmds, env = gate_commands(full, changed, ci, pages)
    for name, argv, err in cmds:
        if not quiet:
            print(f'  $ {name}', flush=True)
        t = time.time()
        if argv is None:
            results.append(dict(command=name, exit=127, seconds=0, tail=err))
            continue
        r = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, encoding='utf-8', errors='replace')
        tail = '\n'.join(((r.stdout or '') + (r.stderr or '')).rstrip().splitlines()[-12:])
        results.append(dict(command=name, exit=r.returncode, seconds=round(time.time() - t, 1),
                            tail=tail if r.returncode else ''))
        if not quiet:
            print(f'    exit {r.returncode} ({results[-1]["seconds"]} s)', flush=True)
    return results


# ---------- CI: the Expected changes block from the pull request body ----------
def expected_from_body(body, spec_keys):
    """(block, fence text) from a PR body holding exactly one ```expected fence. Raises ValueError otherwise."""
    lines = (body or '').replace('\r\n', '\n').replace('\r', '\n').split('\n')
    starts = [i for i, l in enumerate(lines) if l.strip() == '```expected']
    if len(starts) != 1:
        raise ValueError(f'the pull request body needs one ```expected fence (the ticket\'s Expected changes block), '
                         f'found {len(starts)}')
    end = next((j for j in range(starts[0] + 1, len(lines)) if lines[j].strip().startswith('```')), None)
    if end is None:
        raise ValueError('the ```expected fence in the pull request body is not closed')
    fence = '\n'.join(l.strip() for l in lines[starts[0]:end + 1])
    block, errors = ticket_check.parse_expected('## Expected changes\n\n' + fence + '\n', spec_keys)
    if errors:
        raise ValueError('the pull request body\'s expected block: ' + '; '.join(errors))
    return block, fence


# ---------- ticket, cache, report ----------
def ticket_ref(b):
    return git('config', '--get', f'branch.{b}.ticket', check=False).strip() if b else ''


def ticket_path(ref):
    m = ticket_check.REF.match(ref or '')
    if not m:
        return None
    hits = glob.glob(os.path.join(ROOT, '.scratch', m.group(1), 'issues', f'{m.group(2)}-*.md'))
    return hits[0] if len(hits) == 1 else None


def set_ticket(ref):
    b = branch()
    if not b:
        raise SystemExit('verify: HEAD is detached; check out a branch first')
    if not ticket_path(ref):
        raise SystemExit(f'verify: no ticket `{ref}`: expected one file .scratch/<folder>/issues/<NN>-*.md')
    git('config', f'branch.{b}.ticket', ref)
    print(f'verify: branch {b} works on ticket {ref}')
    return 0


def tree_key(mode, mb, ref, tpath):
    """Hash of everything verify looks at: HEAD's tree, every dirty or untracked file's contents, the ticket."""
    h = hashlib.sha256()
    for part in (mode, sys.version, mb, git('rev-parse', 'HEAD^{tree}').strip(), ref):
        h.update(part.encode() + b'\0')
    h.update(open(tpath, 'rb').read() if tpath else b'')
    scratch = os.path.join(ROOT, '.scratch')                    # ticket_check reads every ticket (git-ignored)
    for p in sorted(glob.glob(os.path.join(scratch, '*', 'issues', '*.md')) + [os.path.join(scratch, 'PRIORITY.md')]):
        h.update(p.encode() + b'\0' + (open(p, 'rb').read() if os.path.isfile(p) else b'<gone>') + b'\0')
    status = git('status', '--porcelain', '-z', '-uall', '--no-renames')
    for entry in sorted(e for e in status.split('\0') if e):
        p = entry[3:]
        h.update(entry.encode() + b'\0' + (read_now(p) or b'<gone>') + b'\0')
    return h.hexdigest()


def cache_path():
    p = git('rev-parse', '--git-path', 'verify-cache.json').strip()
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


def cache_load():
    try:
        return json.load(open(cache_path(), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def cache_save(keys):
    c = cache_load()
    for k in keys:
        c[k] = time.strftime('%Y-%m-%d %H:%M:%S')
    c = dict(sorted(c.items(), key=lambda kv: kv[1])[-50:])
    json.dump(c, open(cache_path(), 'w', encoding='utf-8'), indent=0)


def page_report(pages, result):
    """The page snapshot's part of the report: None when it did not run."""
    if not pages:
        return None
    if not result:
        return dict(ran=False)
    pix = result.get('pixels') or {}
    sheet = pix.get('sheet')
    if sheet:   # from the report's own folder, so the report's link opens it (on CI: inside the verify-report artifact)
        sheet = os.path.relpath(sheet, os.path.dirname(pages['out']))
    return dict(ran=True, views=len(result.get('views') or {}), changed=result.get('changed') or [],
                screenshots=pix.get('views', 0), pixels=pix.get('changed') or [],
                sheet=sheet.replace(os.sep, '/') if sheet else None, integration=result.get('integration') or [],
                base_notes=result.get('base_notes') or [],
                seconds=result.get('seconds'))


def ci_report_dir():
    return os.environ.get('VERIFY_REPORT_DIR') or os.path.join(tempfile.gettempdir(), 'verify-report')


def write_report(ref, rep):
    if rep.get('ci'):
        out, name = ci_report_dir(), 'verify'
    else:
        folder, nn = ticket_check.REF.match(ref).groups()
        out, name = os.path.join(ROOT, '.scratch', folder, 'reports'), f'{nn}-verify'
    os.makedirs(out, exist_ok=True)
    base = os.path.join(out, name)
    json.dump(rep, open(base + '.json', 'w', encoding='utf-8', newline='\n'), indent=1)
    L = [f'## Verify report: {ref}', '']
    if rep.get('ci'):
        L += ['Expected changes, from the pull request body:', '', '~~~', rep['expected'] or '(no valid block)', '~~~', '']
    elif rep.get('batch'):
        L += [f'Batch of {", ".join(rep["batch"])}. Its combined Expected changes, which tools/pr_body.py puts in the pull request body:',
              '', '~~~', rep['expected'], '~~~', '']
    L += [
         f'- Result: **{"PASS" if rep["pass"] else "FAIL"}** ({rep["mode"]} mode, {rep["when"]})',
         f'- Commit: `{rep["commit"]}`, tree `{rep["tree"]}`, branch `{rep["branch"]}`, merge-base `{rep["merge_base"][:12]}`',
         f'- Python {rep["python"]}', '', '| Command | Exit | Seconds |', '|---|---|---|']
    L += [f'| `{r["command"]}` | {r["exit"]} | {r["seconds"]} |' for r in rep['commands']]
    L += ['', '### What moved', '']
    sizes = rep.get('sizes') or {}
    for key in ('golden', 'charts', 'gear'):
        lines = rep['moved'][key]
        L.append(f'- {key}: ' + ('none' if not lines else ''))
        for s in lines:                                     # each spec's line, then how much its numbers moved
            L.append(f'  - {s}')
            L += [f'    - {x}' for x in (sizes.get('lines') or {}).get(key, {}).get(s.split(':')[0], [])]
    if sizes.get('error'):
        L.append(f'- sizes: not worked out ({sizes["error"]}); the counts above stand')
    elif any(rep['moved'].values()):
        L.append('- The per-case sizes (before, after, percent) are in the `.json` copy of this report, under `sizes`. '
                 f'"(large)": a move of {LARGE}% or more; it never fails verify.')
    pg = rep.get('pages')
    if not pg:
        L.append('- pages: not run (nothing in site/ or the snapshot tool changed)')
    elif not pg['ran']:
        L.append('- pages: no result (the page snapshot failed; see Failed commands)')
    else:
        L.append(f'- pages: {len(pg["changed"]) or "none"} of {pg["views"]} views changed')
        L += [f'  - {c["view"]}: line {c["line"]} `{c["before"]}` → `{c["after"]}`' for c in pg['changed'][:40]]
        if len(pg['changed']) > 40:
            L.append(f'  - and {len(pg["changed"]) - 40} more')
    L.append(f'- files ({len(rep["changed"])}): ' + (', '.join(f'`{p}`' for p in rep['changed']) or 'none'))
    if pg and pg['ran']:
        L += ['', '### Changed screenshots (listed, never failed)', '']
        L += [f'- {c["view"]} at {c["width"]} wide: {c["diff"]}' for c in pg['pixels']] or [
            f'- none of {pg["screenshots"]} screenshots differ']
        if pg['pixels'] and pg['sheet']:
            L.append(f'- Before and after, side by side: [{pg["sheet"]}]({pg["sheet"]}) (next to this report)')
        L += ['', '### Combined site checks', '']
        L += [f'- {e}' for e in pg['integration']] or [
            '- pass: each tab loads its tool, no console errors, no failed requests, tabs keep their selections, '
            'links to a tab open it']
        if pg['base_notes']:
            L += ['', 'Problems on the merge-base side (never failed; they may explain a change above):', '']
            L += [f'- {e}' for e in pg['base_notes'][:20]]
    L += ['', '### Out of scope', '']
    L += [f'- {e}' for e in rep['scope_errors']] or ['- none']
    fails = [r for r in rep['commands'] if r['exit']]
    if fails:
        L += ['', '### Failed commands', '']
        for r in fails:
            L += [f'`{r["command"]}` (exit {r["exit"]}):', '', '```', r['tail'], '```', '']
    L += ['', f'Reviewers: {rep["reviewers"]}', '']
    open(base + '.md', 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    if rep.get('ci'):
        return base.replace(os.sep, '/') + '.md'
    return os.path.relpath(base + '.md', ROOT).replace(os.sep, '/')


def verify(full, quiet=False, use_cache=True, ci_body=None):
    """(ok, message). Runs the gates and the scope check, writes the report. ci_body (CI mode): the PR body."""
    if sys.version_info[:2] < (3, 12):
        return False, f'verify needs Python 3.12 or newer (this is {sys.version.split()[0]}); use `py` or `python3`'
    ci = ci_body is not None
    spec_table = json.load(open(os.path.join(ROOT, 'tools', 'data', 'classes.json'), encoding='utf-8'))['specs']
    block, block_err, fence = None, None, None
    if ci:
        full, key = True, None                                  # CI: always full, never cached
        b = os.environ.get('GITHUB_HEAD_REF') or branch() or '(detached HEAD)'
        ref = f'pull request #{os.environ.get("PR_NUMBER") or "?"} (CI)'
        mb = merge_base()
        try:
            block, fence = expected_from_body(ci_body, set(spec_table))
        except ValueError as e:
            block_err = str(e)
    else:
        b = branch()
        ref = ticket_ref(b)
        if not ref:
            return False, (f'no ticket set for branch {b or "(detached HEAD)"}. Set it once with: '
                           f'py tools/verify.py --set-ticket <folder>/<NN>  (for example agent-review/03)')
        tpath = ticket_path(ref)
        if not tpath:
            return False, f'ticket `{ref}` (git config branch.{b}.ticket) is not one file .scratch/<folder>/issues/<NN>-*.md'
        mb = merge_base()
        key = {m: tree_key(m, mb, ref, tpath) for m in ('quick', 'full')}
        cache = cache_load() if use_cache else {}
        mode = 'full' if full else 'quick'
        if key[mode] in cache or (mode == 'quick' and key['full'] in cache):
            return True, f'verify: this exact tree already passed ({mode} mode); not rerun'
        try:
            block = ticket_check.read_expected(tpath, set(spec_table))
        except ValueError as e:
            block_err = str(e)
    mode = 'full' if full else 'quick'
    changed = changed_files(mb)
    moves, facts, sizes = what_moved(mb, label_specs(spec_table))
    import regen
    addon_inputs = regen.STAGES['addon'][0]
    pages = None
    out, pjson = page_paths(ref, ci)
    if os.path.exists(pjson):
        os.remove(pjson)                                        # never read or show an older run's result
    if ci or any(match(p, PAGE_INPUTS) for p in changed):
        pages = dict(base=mb, out=out, json=pjson, ci=ci)
    elif os.path.isdir(out):
        shutil.rmtree(out)
    results = run_gates(full, changed, quiet, ci, pages)
    page_result = read_pages(pages['json']) if pages else None
    page_moves = [c['view'] for c in (page_result or {}).get('changed', [])]
    scope = (scope_check(block, changed, moves, facts, addon_inputs, page_moves) if block
             else [block_err if ci else f'the ticket has no valid Expected changes block: {block_err}'])
    ok = not scope and not any(r['exit'] for r in results)
    rep = dict(ticket=ref, pass_=ok, mode=mode, when=time.strftime('%Y-%m-%d %H:%M'),
               commit=git('rev-parse', 'HEAD').strip(), tree=git('write-tree').strip(), branch=b, merge_base=mb,
               python=sys.version.split()[0], commands=results, moved=summary(moves),
               moves={k: [list(m) for m in v] for k, v in moves.items()}, sizes=sizes, changed=changed,
               scope_errors=scope, reviewers=reviewers(changed), pages=page_report(pages, page_result))
    rep['pass'] = rep.pop('pass_')
    if ci:
        rep.update(ci=True, expected=fence)
    elif block and ticket_check.batch_member_paths(tpath):     # a batch (agent-review/11): the union for the PR body
        rep.update(batch=[r for r, _ in ticket_check.batch_member_paths(tpath)],
                   expected=ticket_check.render_block(block))
    path = write_report(ref, rep)
    if ok:
        if not ci:
            cache_save([key[mode]])
        return True, f'verify: PASS ({mode}). Report: {path}\nReviewers: {rep["reviewers"]}'
    lines = [f'verify: FAIL ({mode}). Report: {path}']
    lines += [f'  failed: {r["command"]} (exit {r["exit"]})' for r in results if r['exit']]
    lines += [f'  {e}' for e in scope]
    if scope and not ci and block and block.get('lane') == 'fast':
        lines.append('  Fast lane: you may add files outside site/, addon/ and the guard rails to `files:` yourself, with a '
                     'dated line under ## Comments; anything else, stop and ask the owner (docs/agents/issue-tracker.md).')
    elif scope and not ci:
        lines.append('  If more must move than the ticket allows, stop and ask the owner (docs/agents/issue-tracker.md).')
    return False, '\n'.join(lines)


# ---------- the hook ----------
# Loose on purpose: any `gh ... pr create` on one line counts, whatever options or quoting sit between, so a commit
# message that mentions it trips the gate too (put messages in a file: git commit -F). A false match only runs verify
# (cached when the tree already passed). Commits are not gated (ticket agent-review/12).
PR_CREATE = re.compile(r'\bgh(?:\.exe)?\b.*?\bpr\s+create\b', re.I)

# agent-review/14: a `gh pr edit` that sets the body (--body-file, -F, --body, -b) gets the fence check only. The flags
# are matched case-sensitively: `gh pr create -f` is --fill.
PR_EDIT = re.compile(r'\bgh(?:\.exe)?\b.*?\bpr\s+edit\b', re.I)
BODY_FLAG = re.compile(r'(?:^|\s)(?:--body(?:-file)?|-[bF])(?=[\s=]|$)')
BODY_FILE = re.compile(r'(?:^|\s)(?:--body-file|-F)(?:=|\s+)(?:"([^"]*)"|\'([^\']*)\'|(\S+))')
BODY_TEXT = re.compile(r'(?:^|\s)(?:--body|-b)(?=[\s=]|$)')


def hook_mode(command):
    """'full' for gh pr create, 'body' for a gh pr edit that sets the body, None for anything else."""
    if PR_CREATE.search(command or ''):
        return 'full'
    m = PR_EDIT.search(command or '')
    if m and BODY_FLAG.search(command[m.end():]):
        return 'body'
    return None


def body_file(command):
    """(path, None) for the command's --body-file, or (None, why the command is blocked)."""
    if BODY_TEXT.search(command):
        return None, ('the body is given with --body. Write it with `py tools/pr_body.py` and pass the file with '
                      '--body-file')
    files = [next(g for g in m.groups() if g is not None) for m in BODY_FILE.finditer(command)]
    if not files:
        return None, 'there is no --body-file. Write the body with `py tools/pr_body.py` and pass it with --body-file'
    if len(files) > 1 or files[0] in ('', '-') or '$' in files[0]:
        return None, f'--body-file must name one file by its path (got {", ".join(files) or "nothing"})'
    return files[0], None


def body_problem(body, block, spec_keys):
    """Why this pull request body does not carry the ticket's block (one ```expected fence, equal to it), or None."""
    try:
        got, _ = expected_from_body(body, spec_keys)
    except ValueError as e:
        return str(e)
    if got != block:
        return ('the body\'s ```expected fence differs from the ticket\'s block. The ticket has:\n'
                + ticket_check.render_block(block) + '\nthe body has:\n' + ticket_check.render_block(got))
    return None


def body_check(command, cwd):
    """The hook's body check (agent-review/14): the message that blocks the command, or None."""
    path, why = body_file(command)
    if why:
        return f'verify hook: {why}.'
    full = path if os.path.isabs(path) else os.path.join(cwd, path)
    try:
        body = open(full, encoding='utf-8').read()
    except OSError as e:
        return f'verify hook: cannot read the body file {path}: {e.strerror}.'
    b = branch()
    tpath = ticket_path(ticket_ref(b))
    if not tpath:
        return f'verify hook: no ticket is set for branch {b or "(detached HEAD)"}, so the body cannot be checked.'
    spec_keys = ticket_check.load_spec_keys()
    try:
        block = ticket_check.read_expected(tpath, spec_keys)
    except ValueError as e:
        return f'verify hook: the ticket has no valid Expected changes block: {e}'
    problem = body_problem(body, block, spec_keys)
    return f'verify hook: {path}: {problem}' if problem else None


def hook():
    """PreToolUse hook on Bash and PowerShell: exit 2 (block, reason on stderr) when verify fails."""
    try:
        data = json.load(sys.stdin)
    except ValueError:
        print('verify hook: could not read the tool call, so the command is blocked', file=sys.stderr)
        return 2
    command = (data.get('tool_input') or {}).get('command') or ''
    mode = hook_mode(command)
    if not mode:
        return 0
    cwd = data.get('cwd') or ROOT
    top = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=cwd, capture_output=True, text=True).stdout.strip()
    if top and not os.environ.get('VERIFY_HOOK_DELEGATED') and not os.path.samefile(top, ROOT):
        other = os.path.join(top, 'tools', 'verify.py')       # another clone or worktree: its own verify decides
        if not os.path.isfile(other):
            return 0                                            # another repository: not gated
        env = dict(os.environ, VERIFY_HOOK_DELEGATED='1')
        rc = subprocess.run([sys.executable, other, '--hook'], input=json.dumps(data), text=True, env=env).returncode
        return 0 if rc == 0 else 2
    problem = body_check(command, cwd)
    if problem:
        print(problem, file=sys.stderr)
        return 2
    if mode == 'body':
        print('verify hook: the body file carries the ticket\'s Expected changes block')
        return 0
    if mode == 'full' and subprocess.run(['git', 'diff', '--quiet', 'HEAD'], cwd=ROOT).returncode:
        print('verify hook: there are uncommitted changes. Commit or stash them before opening a pull request.',
              file=sys.stderr)
        return 2
    print(f'verify hook: running verify ({mode} mode) before `{command.strip()[:60]}`', file=sys.stderr)
    ok, msg = verify(mode == 'full', quiet=True)
    if not ok:
        print(msg, file=sys.stderr)
        return 2
    if mode == 'full':
        missing = review_missing()
        if missing:
            print(msg, file=sys.stderr)
            print(missing, file=sys.stderr)
            return 2
    print(msg)
    return 0


def review_path(ref):
    folder, nn = ticket_check.REF.match(ref).groups()
    return os.path.join(ROOT, '.scratch', folder, 'reports', f'{nn}-review.json')


def review_missing():
    """Why the pull request is blocked by the agent review (tickets agent-review/06 and 17), or None. It needs a
    tools/review.py report for the current commit that does not block: no confirmed finding the owner has not waived
    (from a lens not in review.SHADOW_LENSES), and no failed or incomplete review the owner has not waived."""
    ref = ticket_ref(branch())
    head = git('rev-parse', 'HEAD').strip()
    try:
        rep = json.load(open(review_path(ref), encoding='utf-8'))
    except (OSError, ValueError, AttributeError, TypeError):
        rep = None
    return review_problem(rep, head)


def review_problem(rep, head, shadow=None):
    """The hook's message for this review report (a dict, or None when there is none), or None when it passes."""
    if not rep or rep.get('commit') != head:
        why = ('there is no agent review report' if not rep
               else f'the agent review report is for commit {str(rep.get("commit"))[:12]}')
        return (f'verify hook: {why}, and a pull request needs one for this commit ({head[:12]}). Run '
                f'`py tools/review.py`, then open the pull request again.')
    import review                                   # here, not at the top: review.py imports this module
    reasons = review.blocks(rep, shadow)
    if not reasons:
        return None
    return '\n'.join([f'verify hook: the agent review report for this commit ({head[:12]}) blocks the pull request:']
                     + [f'  {r}' for r in reasons] + [f'verify hook: {review.CLEAR_HELP}'])


# ---------- self-test ----------
def self_test():
    specs = ticket_check.load_spec_keys()
    tpl = ('```expected\nfiles: {files}\ngolden: {golden}\ncharts: {charts}\ngear: {gear}\n```')

    def blk(files='tools/x.py, docs/*.md', golden='none', charts='none', gear='none'):
        b, errs = ticket_check.parse_expected('## Expected changes\n\n' + tpl.format(
            files=files, golden=golden, charts=charts, gear=gear) + '\n', specs)
        assert not errs, errs
        return b

    no_moves = dict(golden=[], charts=[], gear=[])
    hunter = [('beast-mastery-hunter', 60, 'Hunter/dps/0/L60/fill/best')]
    addon_in = ['site/gear/data.json', 'site/gear/rank.js', 'site/calc/talents.json', 'site/calc/py/*.json']
    F = dict(chart_hand=False, gear_hand=False)
    cases = [  # name, block, changed, moves, facts, wanted error substring (None = passes)
        ('listed files pass', blk(), ['tools/x.py', 'docs/a.md'], no_moves, F, None),
        ('unlisted file fails', blk(), ['tools/x.py', 'site/gear/rank.js'], no_moves, F, 'out of scope: site/gear/rank.js'),
        ('glob is one folder deep', blk(), ['docs/agents/a.md'], no_moves, F, 'out of scope: docs/agents/a.md'),
        ('golden move outside none', blk(), [GOLDEN_GZ], dict(no_moves, golden=hunter), F, 'golden: Hunter/dps/0/L60'),
        ('golden move inside range', blk(golden='beast-mastery-hunter 40-60'), [GOLDEN_GZ, STAMP],
         dict(no_moves, golden=hunter), F, None),
        ('golden move below range', blk(golden='beast-mastery-hunter 40-60'), [GOLDEN_GZ],
         dict(no_moves, golden=[('beast-mastery-hunter', 30, 'x')]), F, 'level 30'),
        ('golden all', blk(golden='all'), [GOLDEN_GZ], dict(no_moves, golden=hunter + [(None, None, 'y')]), F, None),
        ('unknown spec needs all', blk(golden='arms-warrior'), [GOLDEN_GZ], dict(no_moves, golden=[(None, 9, 'odd/id')]),
         F, 'unknown spec'),
        ('baseline changed, nothing moved', blk(), [GOLDEN_GZ], no_moves, F, 'no golden case moved'),
        ('stamp alone', blk(), [STAMP], no_moves, F, f'out of scope: {STAMP}'),
        ('stamp follows a listed generated file', blk(files='site/gear/rank.js, site/gear/data.json'),
         ['site/gear/rank.js', GEAR_DATA, STAMP], no_moves, dict(F, gear_hand=True), None),
        ('stamp listed in files',blk(files=STAMP), [STAMP], no_moves, F, None),
        ('chart rows allowed', blk(charts='fury-warrior'), [CHART_PAGE, STAMP],
         dict(no_moves, charts=[('fury-warrior', 60, 'D: Fury Warrior')]), F, None),
        ('chart page hand edit', blk(charts='fury-warrior'), [CHART_PAGE],
         dict(no_moves, charts=[('fury-warrior', 60, 'D: Fury Warrior')]), dict(F, chart_hand=True), 'hand edits'),
        ('chart page hand edit listed', blk(files='site/charts/index.html'), [CHART_PAGE], no_moves,
         dict(F, chart_hand=True), None),
        ('gear spec-wide move needs full range', blk(gear='arms-warrior 10-60'), [GEAR_DATA],
         dict(no_moves, gear=[('arms-warrior', None, 'specs.cls')]), F, 'gear: specs.cls'),
        ('gear spec-wide move, whole spec', blk(gear='arms-warrior'), [GEAR_DATA],
         dict(no_moves, gear=[('arms-warrior', None, 'specs.cls')]), F, None),
        ('data.json item edit', blk(gear='all'), [GEAR_DATA], dict(no_moves, gear=[('arms-warrior', 20, 'wl')]),
         dict(F, gear_hand=True), 'outside the stat weights'),
        ('addon data follows rank.js', blk(files='site/gear/rank.js'),
         ['site/gear/rank.js', 'addon/ForeverToolset/Data/Ranking.lua', STAMP], no_moves, F, None),
        ('addon data with no input', blk(), ['addon/ForeverToolset/Data/Ranking.lua'], no_moves, F,
         'none of its inputs'),
    ]
    failed = 0
    for name, b, changed, moves, facts, want in cases:
        errs = scope_check(b, changed, moves, facts, addon_in)
        if want is None and errs:
            failed += 1
            print(f'FAIL {name}: expected a pass, got {errs}')
        elif want is not None and not any(want in e for e in errs):
            failed += 1
            print(f'FAIL {name}: no error containing "{want}"; got {errs}')
        elif want is not None and len(errs) != 1:
            failed += 1
            print(f'FAIL {name}: expected one error, got {errs}')
    checks = 0
    # pages: views whose text changed, against the `pages:` line
    def pblk(pages):
        b, errs = ticket_check.parse_expected('## Expected changes\n\n' + tpl.format(
            files='site/x.html', golden='none', charts='none', gear='none').replace('\n```', f'\npages: {pages}\n```') + '\n',
            specs)
        assert not errs, errs
        return b
    page_cases = [  # name, block, changed views, wanted error substring (None = passes)
        ('pages none, nothing moved', blk(files='site/x.html'), [], None),
        ('pages missing key fails a move', blk(files='site/x.html'), ['calc/import'], 'pages: calc/import changed'),
        ('pages glob crosses folders', pblk('calc/*'), ['calc/arms-warrior/L20', 'calc/import'], None),
        ('pages folder covers its views', pblk('charts/dps'), ['charts/dps/st', 'charts/dps/aoe'], None),
        ('pages folder is not a prefix of a word', pblk('charts/dps'), ['charts/dpsx/st'], 'charts/dpsx/st'),
        ('pages outside the list', pblk('charts/dps'), ['charts/tps/st'], 'not allowed by `pages:`'),
        ('pages all', pblk('all'), ['calc/import', 'charts/hps/oom'], None),
        ('pages level glob', pblk('calc/*/L60'), ['calc/holy-priest/L40'], 'calc/holy-priest/L40'),
    ]
    for name, b, views, want in page_cases:
        checks += 1
        errs = scope_check(b, ['site/x.html'], no_moves, F, addon_in, views)
        if want is None and errs:
            failed += 1
            print(f'FAIL {name}: expected a pass, got {errs}')
        elif want is not None and (len(errs) != 1 or want not in errs[0]):
            failed += 1
            print(f'FAIL {name}: expected one error containing "{want}"; got {errs}')
    checks += 1
    if hook_mode('x') is not None or not match('site/calc/py/engine.py', PAGE_INPUTS) or match('docs/regen.md', PAGE_INPUTS):
        failed += 1
        print('FAIL PAGE_INPUTS')
    hooks = [('git commit -m "x"', None), ('git -C ../repo commit --amend', None),
             ('git add a && git commit -F msg.txt', None), ('gh pr create --title t', 'full'),
             ('git -c user.name=x commit', None), ('git commit-tree abc', None),
             ('git -c user.name="A B" commit', None), ('git -C "path with space" commit -m x', None),
             ('git --git-dir .git commit', None), ('git.exe commit -m x', None), ('git push -u origin b', None),
             ('& "C:\\Program Files\\Git\\cmd\\git.exe" commit -m x', None), ('gh -R owner/repo pr create', 'full'),
             ('gh.exe pr create --fill', 'full'), ('git log -5', None), ('gh pr view 3', None),
             ('git status', None), ('git commit && gh pr create', 'full'),
             ('gh pr edit 3 --add-assignee me', None), ('gh pr edit 3 --body-file b.md', 'body'),
             ('gh pr edit 3 -F b.md', 'body'), ('gh pr edit 3 --body x', 'body'), ('gh pr edit 3 -b x', 'body'),
             ('gh pr edit 3 --title t', None), ('gh pr edit 3 --add-reviewer x -F=b.md', 'body'),
             ('gh pr edit 3 --title "a -b c"', 'body')]
    for cmd, want in hooks:
        checks += 1
        if hook_mode(cmd) != want:
            failed += 1
            print(f'FAIL hook_mode({cmd!r}) = {hook_mode(cmd)!r}, expected {want!r}')
    # every golden case id in the committed baseline maps to a known spec
    checks += 1
    raw = read_now(GOLDEN_GZ)
    bad = sorted({cid for cid, mode in (golden_cases(raw) or {}) if golden_spec(cid, mode)[0] not in specs})
    if bad:
        failed += 1
        print(f'FAIL golden ids without a spec key: {bad[:5]}')
    # every chart row label maps to a spec key
    checks += 1
    labels = label_specs(json.load(open(os.path.join(ROOT, 'tools', 'data', 'classes.json'), encoding='utf-8'))['specs'])
    rows = chart_moves('', (read_now(CHART_PAGE) or b'').decode('utf-8'), labels)
    if not rows or any(s is None for s, _, _ in rows):
        failed += 1
        print(f'FAIL chart rows without a spec key: {[w for s, _, w in rows if s is None][:5] or "no rows"}')
    # gear moves by level
    checks += 1
    old = {'specs': {'a': {'cls': 'X', 'wl': {'10': {'s': 1}, '20': {'s': 1}}}}, 'wsim': {'a': {'10': [[1, None]]}}}
    new = json.loads(json.dumps(old))
    new['specs']['a']['wl']['20'] = {'s': 2}
    new['wsim']['a']['10'] = [[2, None]]
    got = gear_moves(old, new)
    if got != [('a', 20, 'wl'), ('a', 10, 'weapon picks')]:
        failed += 1
        print(f'FAIL gear_moves gave {got}')
    # how much each number moved (agent-review/22), on made-up before and after files
    def gz(cases):
        return gzip.compress('\n'.join(json.dumps(dict(id=i, mode='elite', out=json.dumps(o))) for i, o in cases).encode())
    dps = lambda st, aoe=50.0, rot='A': dict(dps=dict(st=st, aoe=aoe, aoe_sus=aoe, rotation=rot))
    before = [('Hunter/dps/0/L60/x', dps(100.0)), ('Hunter/dps/0/L59/x', dps(80.0)), ('Hunter/dps/0/L42/x', dps(1.0)),
              ('Warrior/dps/0/L40/x', dps(10.0, 200.0)), ('Mage/dps/0/L10/x', dps(0.0)), ('Mage/dps/0/L20/x', dps(100.0)),
              ('Paladin/heal/0/L30/x', dict(hps=dict(hps=50.0, oom_s=60.0)))]
    after = [('Hunter/dps/0/L60/x', dps(95.0)), ('Hunter/dps/0/L59/x', dps(80.0, rot='B')), ('Hunter/dps/0/L41/x', dps(1.0)),
             ('Warrior/dps/0/L40/x', dps(10.0, 210.0)), ('Mage/dps/0/L10/x', dps(12.0)), ('Mage/dps/0/L20/x', dps(130.0)),
             ('Paladin/heal/0/L30/x', dict(hps=dict(hps=50.0, oom_s=45.0)))]
    lines, detail = golden_sizes(gz(before), gz(after))
    chart = lambda v: f'  const D=[["Arms Warrior","warrior",{v},720,720]];'
    clines = chart_sizes(chart(624), chart(593), labels)
    item = lambda i, n: [{'name': n, 'id': i}.get(f) for f in ('name', 'equip', 'type', 'ilvl', 'req', 'source', 'statsText',
                                                                'quality', 'faction', 'mask', 'id')]
    g_old = {'items': [item(1, 'Old Axe'), item(2, 'New Sword'), item(3, 'Third Mace')],
             'specs': {'a': {'cls': 'X', 'wl': {'40': {'hit': 2.74, 'agility': 1.0}, '50': {'hit': 2.0}}}},
             'wsim': {'a': {'20': [[1, None], [2, None]], '21': [[1, None], [2, None]], '22': [[1, None], [2, None]]}}}
    g_new = json.loads(json.dumps(g_old))
    g_new['specs']['a']['wl']['40']['hit'] = 2.5
    g_new['wsim']['a'].update({'20': [[2, None], [1, None]], '21': [[2, None], [1, None]], '22': [[1, None], [3, None]]})
    glines, _ = gear_sizes(g_old, g_new)
    size_checks = [  # name, lines, wanted substring
        ('dps -5%', lines.get('beast-mastery-hunter'),
         'single-target DPS: 1 case, level 60, -5.0%; largest Hunter/dps/0/L60/x 100.0 → 95.0 (-5.0%)'),
        ('rotation only', lines.get('beast-mastery-hunter'), '1 case moved only in rotation or breakdown'),
        ('new and removed', lines.get('beast-mastery-hunter'), '1 new, 1 removed'),
        ('aoe-only move', lines.get('arms-warrior'), 'burst AoE DPS: 1 case, level 40, +5.0%'),
        ('aoe-only has no st line', [' '.join(lines.get('arms-warrior') or [])], 'sustained AoE DPS: 1 case'),
        ('from 0 and large', lines.get('arcane-mage'),
         'single-target DPS: 2 cases, levels 10, 20, +30.0%, 1 from 0; largest Mage/dps/0/L20/x 100.0 → 130.0 (+30.0%) (large)'),
        ('heal oom', lines.get('holy-paladin'), 'time to out of mana: 1 case, level 30, -25.0%'),
        ('chart row', clines.get('arms-warrior'), 'D: Arms Warrior, single target 624 → 593 (-5.0%)'),
        ('weight change', glines.get('a'), 'weights changed at 1 level; largest hit at L40 2.74 → 2.5 (-8.8%)'),
        ('#1 pick by name', glines.get('a'), '#1 weapon at L20-21: Old Axe → New Sword'),
        ('places 2 and 3 counted', glines.get('a'), 'weapon places 2 and 3 changed at 1 level'),
    ]
    for name, got, want in size_checks:
        checks += 1
        if not any(want in g for g in got or []):
            failed += 1
            print(f'FAIL sizes, {name}: no line containing "{want}"; got {got}')
    checks += 1
    if any('single-target' in l for l in lines.get('arms-warrior') or []) or detail['arcane-mage']['single-target DPS'][0]['pct'] is not None:
        failed += 1
        print(f'FAIL sizes: an unmoved number got a line, or a move from 0 got a percent: {lines.get("arms-warrior")}')
    checks += 1
    if 'error' not in move_sizes(b'not gzip', b'', None, None, None, None, labels):
        failed += 1
        print('FAIL sizes: a broken input should be reported, not raised')
    # CI: the expected block from a pull request body
    fence = tpl.format(files='tools/x.py', golden='beast-mastery-hunter 40-60', charts='none', gear='none')
    bodies = [  # name, body, wanted error substring (None = parses)
        ('body with one block', f'## Summary\r\n\r\nText.\r\n\r\n## Expected changes\r\n\r\n{fence}\r\n\r\n## Tests\r\n', None),
        ('body block without its heading', f'Some text\n\n{fence}\n', None),
        ('body with no block', '## Summary\n\nNo block here.\n', 'found 0'),
        ('empty body', '', 'found 0'),
        ('body with two blocks', f'{fence}\n\n{fence}\n', 'found 2'),
        ('body block not closed', '```expected\nfiles: tools/x.py\n', 'not closed'),
        ('body block with a bad spec', fence.replace('beast-mastery-hunter', 'no-such-spec'), 'unknown spec key'),
    ]
    for name, body, want in bodies:
        checks += 1
        try:
            b, _ = expected_from_body(body, specs)
            err = None
        except ValueError as e:
            b, err = None, str(e)
        if want is None and (err or b['files'] != ['tools/x.py'] or b['golden'] != [('beast-mastery-hunter', 40, 60)]):
            failed += 1
            print(f'FAIL {name}: expected the block, got {err or b}')
        elif want is not None and (err is None or want not in err):
            failed += 1
            print(f'FAIL {name}: no error containing "{want}"; got {err or b}')
    # the fast lane (agent-review/10): a `lane: fast` block that breaks the test fails, locally and in CI
    lane_bodies = [  # name, files, extra lines, wanted error substring (None = parses)
        ('fast lane body', 'tools/x.py, docs/*.md', '', None),
        ('fast lane body with a site file', 'tools/x.py, site/gear/rank.js', '', 'reaches the site or the addon'),
        ('fast lane body with a guard rail', 'tools/verify.py', '', 'reaches a guard rail'),
        ('fast lane body with a page', 'docs/*.md', 'pages: calc/*\n', 'needs `pages: none`'),
        ('fast lane body with gear', 'docs/*.md', '', 'needs `gear: none`'),
    ]
    for name, files, extra, want in lane_bodies:
        checks += 1
        body = tpl.format(files=files, golden='none', charts='none',
                          gear='arms-warrior' if 'gear' in name else 'none').replace('\n```', f'\nlane: fast\n{extra}```')
        try:
            b, _ = expected_from_body(body, specs)
            err = None
        except ValueError as e:
            b, err = None, str(e)
        if (want is None) != (err is None) or (want is not None and want not in err) or (b and b['lane'] != 'fast'):
            failed += 1
            print(f'FAIL {name}: wanted {want!r}, got {err or b}')
    checks += 1
    if not {'tools/verify.py', 'tools/review.py', '.github/**'} <= set(ticket_check.GUARD_RAILS):
        failed += 1
        print('FAIL GUARD_RAILS does not list tools/verify.py')
    # the pull-request hook's review check (agent-review/17, decision 10)
    head = 'a' * 40
    okruns = [dict(lens='scope', status='ok'), dict(lens='verify', status='ok')]
    con = dict(id='F1', lenses=['scope'], claim='out of scope', verdict='confirmed')
    w = dict(reason='intended', when='2026-12-09 10:00')
    rep = dict(commit=head, failed=None, runs=okruns, findings=[])
    review_cases = [  # name, report, shadow lenses, wanted substring of the message (None = passes)
        ('no report', None, None, 'there is no agent review report'),
        ('report for another commit', dict(rep, commit='b' * 40), None, 'is for commit bbbbbbbbbbbb'),
        ('clean report', rep, None, None),
        ('confirmed blocks', dict(rep, findings=[con]), None, 'confirmed F1 (scope): out of scope'),
        ('waived passes', dict(rep, findings=[dict(con, waiver=w)]), None, None),
        ('shadow-lens confirmed passes', dict(rep, findings=[con]), ('scope',), None),
        ('failed blocks', dict(rep, failed='not signed in', runs=[]), None, 'the review failed: not signed in'),
        ('incomplete lens blocks', dict(rep, runs=[dict(lens='port', status='incomplete'), okruns[1]]), None,
         'incomplete'),
        ('failed and waived passes', dict(rep, failed='not signed in', runs=[], failed_waiver=w), None, None),
        ('unsettled passes', dict(rep, findings=[dict(con, verdict='unsettled')]), None, None),
    ]
    for name, r, shadow, want in review_cases:
        checks += 1
        got = review_problem(r, head, shadow)
        if (want is None) != (got is None) or (want is not None and want not in got):
            failed += 1
            print(f'FAIL review hook, {name}: wanted {want!r}, got {got!r}')
    checks += 1
    if ranges([9, 10, 11, 15, 60, 58, 59]) != '9-11, 15, 58-60':
        failed += 1
        print(f'FAIL ranges gave {ranges([9, 10, 11, 15, 60, 58, 59])}')
    total = len(cases) + checks
    print(f'verify self-test: {total - failed} of {total} passed')
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--full', action='store_true', help='full mode: regen.py --check --deep (before a pull request)')
    ap.add_argument('--set-ticket', metavar='FOLDER/NN', help='store the ticket for the current branch')
    ap.add_argument('--self-test', action='store_true', help='run the scope check on made-up diffs and tickets')
    ap.add_argument('--hook', action='store_true', help='PreToolUse hook mode (reads the tool call on stdin)')
    ap.add_argument('--no-cache', action='store_true', help='rerun even if this exact tree already passed')
    ap.add_argument('--ci', action='store_true',
                    help='CI mode: full, uncached, the expected block from the pull request body in $PR_BODY')
    args = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, 'reconfigure'):
            s.reconfigure(encoding='utf-8', errors='replace')
    if args.self_test:
        return self_test()
    if args.set_ticket:
        return set_ticket(args.set_ticket)
    if args.hook:
        return hook()
    if args.ci:
        ok, msg = verify(True, ci_body=os.environ.get('PR_BODY') or '')
    else:
        ok, msg = verify(args.full, use_cache=not args.no_cache)
    print(msg)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
