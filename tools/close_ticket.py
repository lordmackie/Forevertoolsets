"""Close a ticket after its pull request merged: the bookkeeping in .scratch/ (ticket agent-review/23).

    py tools/close_ticket.py <folder>/<NN> --pr <N>              # the usual close, once the pull request shows merged
    py tools/close_ticket.py <folder>/<NN> --pr <N> --real "..." # required when the review had findings
    py tools/close_ticket.py <folder>/<NN> --pr <N> --missed "..."   # when the owner named something the review missed
    py tools/close_ticket.py <folder>/<NN> --no-pr "<reason>"     # a ticket closed without a pull request (rare)
    py tools/close_ticket.py ... --dry-run                       # print what it would change; writes nothing, no sync
    py tools/close_ticket.py --self-test                         # made-up .scratch/ in a temp folder; verify runs it

In order:
  1. `gh pr view <N>` must say MERGED; the merge date (local) comes from it. Otherwise it stops.
  2. Runs tools/sync.py (fetch, fast-forward main, delete merged branches). If that fails it stops.
  3. Works out every edit, then writes them together:
     - the ticket's `Status:` becomes `done (PR #N, merged <date>)` (`done (no PR, <reason>; <date>)` with --no-pr);
     - its row leaves .scratch/PRIORITY.md;
     - its row in .scratch/agent-review/review-log.md (written by review.py) gets Real and Missed. Real is `0 of 0`
       when the review had one round and no findings; otherwise --real is required (which findings were real is a
       judgement). Missed is `none named (owner merged PR #N, <date>)` unless --missed is given. With --no-pr the row
       is filled only if one exists;
     - a line under `## Comments`: `- <date>: merged as PR #N. Review: <rounds>, <findings>; row in ...`.
     A batch ticket (a `Batch:` line) closes every member and the batch ticket with the same pull request; the one
     review-log row is the batch's.
  4. Runs ticket_check on .scratch/. If it fails, every file is put back as it was and the script exits 1.
"""
import argparse
import datetime
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ticket_check as tc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_REL = 'agent-review/review-log.md'           # under .scratch/


class Refused(Exception):
    """The close cannot go ahead; nothing was written."""


# ---------- outside the script: gh and sync (stand-ins in the self-test) ----------
def gh_pr(n):
    """(state, merge date as local YYYY-MM-DD or None) of pull request n."""
    try:
        p = subprocess.run(['gh', 'pr', 'view', str(n), '--json', 'state,mergedAt'], cwd=ROOT, capture_output=True,
                           text=True, encoding='utf-8')
    except OSError as e:
        raise Refused(f'gh not found ({e})')
    if p.returncode != 0:
        raise Refused(f'gh pr view {n} failed: {(p.stderr or p.stdout).strip()[:300]}')
    d = json.loads(p.stdout)
    when = d.get('mergedAt')
    date = datetime.datetime.fromisoformat(when.replace('Z', '+00:00')).astimezone().date().isoformat() if when else None
    return d.get('state'), date


def run_sync():
    """tools/sync.py's exit code; its output goes straight to the console."""
    return subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'sync.py')], cwd=ROOT).returncode


# ---------- text helpers ----------
def read(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def write_like(path, text, old):
    """Write text (\\n endings) with the line endings old had."""
    if old is not None and '\r\n' in old:
        text = text.replace('\n', '\r\n')
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def lf(text):
    return text.replace('\r\n', '\n')


def set_status(text, value):
    lines = text.split('\n')
    for i, line in enumerate(lines):
        if line.startswith('## '):
            break
        if line.startswith('Status:'):
            lines[i] = f'Status: {value}'
            return '\n'.join(lines)
    raise Refused('the ticket has no `Status:` line')


def add_comment(text, line):
    """text with line added at the end of its `## Comments` section (made if missing)."""
    lines = text.rstrip('\n').split('\n')
    start = max((i for i, l in enumerate(lines) if l.strip() == '## Comments'), default=None)
    if start is None:
        return '\n'.join(lines + ['', '## Comments', '', line]) + '\n'
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith('## ')), len(lines))
    body = lines[start + 1:end]
    while body and not body[-1].strip():
        body.pop()
    body = (body or ['']) + [line]
    tail = lines[end:]
    return '\n'.join(lines[:start + 1] + body + ([''] + tail if tail else [])) + '\n'


def drop_row(text, rel):
    """(PRIORITY.md text without the row naming rel, whether a row went)."""
    lines = text.split('\n')
    keep = [l for l in lines if not (l.startswith('|') and f'`{rel}`' in [c.strip() for c in l.strip().strip('|').split('|')])]
    return '\n'.join(keep), len(keep) != len(lines)


def log_cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def find_log_row(text, ref):
    for i, l in enumerate(text.split('\n')):
        if l.startswith('|') and log_cells(l)[0] == ref:
            return i, log_cells(l)
    return None, None


def plural(n, word):
    return f'{n} {word}' + ('' if n == 1 else 's')


# ---------- planning ----------
def ticket_file(scratch, ref):
    m = tc.REF.match(ref or '')
    if not m:
        raise Refused(f'`{ref}` is not a ref like `agent-review/23`')
    path = tc.member_path(scratch, *m.groups())
    if not path:
        raise Refused(f'no ticket file for `{ref}` under {scratch}')
    return path


def review_facts(scratch, ref):
    """(rounds, findings) from the review report of ref, or (None, None) when there is none."""
    folder, nn = tc.REF.match(ref).groups()
    path = os.path.join(scratch, folder, 'reports', f'{nn}-review.json')
    try:
        rep = json.load(open(path, encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None, None
    rounds = sum(1 for h in rep.get('history') or [] if h.get('reviewed')) if rep.get('ticket') == ref else 0
    return rounds, len(rep.get('findings') or [])


def plan(scratch, ref, pr=None, no_pr=None, date=None, real=None, missed=None):
    """{path: new text} for every file the close changes, and the notes to print. Raises Refused."""
    path = ticket_file(scratch, ref)
    members = tc.batch_member_paths(path)
    for mref, mp in members:
        if not mp:
            raise Refused(f'batch member `{mref}` names no ticket')
    tickets = [(mref, mp) for mref, mp in members] + [(ref, path)]
    for r, p in tickets:
        label = ((tc.field(lf(read(p)), 'Status') or '').split() or [''])[0]
        if label in tc.CLOSED:
            raise Refused(f'`{r}` is already {label}')

    ppath = os.path.join(scratch, 'PRIORITY.md')
    lpath = os.path.join(scratch, *LOG_REL.split('/'))
    old_p = lf(read(ppath)) if os.path.isfile(ppath) else ''
    old_l = lf(read(lpath)) if os.path.isfile(lpath) else None
    out, notes = {}, []

    # the review log row (the batch's for a batch)
    rounds, nfind = review_facts(scratch, ref)
    idx, cells = find_log_row(old_l, ref) if old_l is not None else (None, None)
    if idx is None and no_pr is None:
        raise Refused(f'no row for `{ref}` in .scratch/{LOG_REL} (tools/review.py writes it)')
    if idx is not None:
        clean = rounds == 1 and nfind == 0 and cells[4:7] == ['0', '0', '0']
        if real is None and not clean:
            why = 'no review report found' if rounds is None else (
                f'{plural(rounds, "review round")}, {plural(nfind, "finding")} in the last')
            raise Refused(f'`{ref}` had a review with findings or more than one round ({why}): say which were real '
                          f'with --real "<text>", for example --real "1 of 2 (F1 real, fixed; F2 disproven)"')
        when = f'owner merged PR #{pr}, {date}' if no_pr is None else f'closed without a PR, {date}'
        cells = cells + ['?'] * (9 - len(cells))
        cells[7] = real if real is not None else '0 of 0'
        cells[8] = missed if missed is not None else f'none named ({when})'
        lines = old_l.split('\n')
        lines[idx] = '| ' + ' | '.join(cells) + ' |'
        out[lpath] = '\n'.join(lines)

    # each ticket: status, Comments line, PRIORITY.md row
    if rounds is None:
        review = 'no review report'
    elif rounds <= 1:
        review = f'{plural(rounds, "round")}, {plural(nfind, "finding")}'
    else:
        review = f'{plural(rounds, "round")}, {plural(nfind, "finding")} in the last'
    pri = old_p
    for r, p in tickets:
        text = lf(read(p))
        if no_pr is None:
            text = set_status(text, f'done (PR #{pr}, merged {date})')
            via = f' (batch `{ref}`)' if r != ref else ''
            line = (f'- {date}: merged as PR #{pr}{via}. Review: {review}; row `{ref}` in `.scratch/{LOG_REL}`.')
        else:
            text = set_status(text, f'done (no PR, {no_pr}; {date})')
            line = f'- {date}: closed without a PR ({no_pr}).'
        out[p] = add_comment(text, line)
        rel = os.path.relpath(p, scratch).replace(os.sep, '/')
        pri, gone = drop_row(pri, rel)
        if not gone:
            notes.append(f'`{rel}` had no row in PRIORITY.md')
    if pri != old_p:
        out[ppath] = pri
    return out, notes


# ---------- writing, with the check and the way back ----------
def disk_check(scratch, statuses, spec_keys):
    return tc.check(*tc.read_scratch(scratch), statuses, spec_keys)


def apply(changes, check):
    """Write every change, run check(); on errors (or a failed write) put every file back. Returns the errors."""
    before = {p: (read(p) if os.path.isfile(p) else None) for p in changes}
    try:
        for p, text in changes.items():
            write_like(p, text, before[p])
        errors = check()
    except Exception:
        restore(before)
        raise
    if errors:
        restore(before)
    return errors


def restore(before):
    for p, text in before.items():
        if text is None:
            if os.path.exists(p):
                os.remove(p)
        else:
            with open(p, 'w', encoding='utf-8', newline='') as f:
                f.write(text)


def close(scratch, ref, pr=None, no_pr=None, real=None, missed=None, dry_run=False, gh=gh_pr, sync=run_sync,
          check=None, today=None, out=print):
    """The whole close. Returns the exit code."""
    try:
        if (pr is None) == (no_pr is None):
            raise Refused('give one of --pr <N> or --no-pr "<reason>"')
        if no_pr is not None and not no_pr.strip():
            raise Refused('--no-pr needs a reason')
        if pr is not None:
            state, date = gh(pr)
            if state != 'MERGED' or not date:
                raise Refused(f'pull request #{pr} is {state or "unknown"}, not merged; close it once it shows merged')
        else:
            date = today or datetime.date.today().isoformat()
        changes, notes = plan(scratch, ref, pr, no_pr, date, real, missed)
    except Refused as e:
        out(f'close_ticket: {e}. Nothing was changed.')
        return 1
    for n in notes:
        out(f'close_ticket: note: {n}')
    if dry_run:
        for p, text in changes.items():
            out(f'--- would write {os.path.relpath(p, scratch)}')
            old = lf(read(p)) if os.path.isfile(p) else ''
            for line in difflib.unified_diff(old.split('\n'), text.split('\n'), lineterm='', n=0):
                if not line.startswith(('---', '+++', '@@')):
                    out(line[0] + ' ' + line[1:])
        return 0
    if pr is not None:
        code = sync()
        if code != 0:
            out(f'close_ticket: tools/sync.py failed (exit {code}); fix that and run close_ticket.py again. '
                'Nothing was changed.')
            return 1
    if check is None:
        statuses, spec_keys = tc.load_statuses(), tc.load_spec_keys()
        check = lambda: disk_check(scratch, statuses, spec_keys)   # noqa: E731
    errors = apply(changes, check)
    if errors:
        out('close_ticket: ticket_check failed after the edits, so every file was put back as it was:')
        for e in errors:
            out(f'  {e}')
        return 1
    for p in changes:
        out(f'close_ticket: wrote {os.path.relpath(p, scratch)}')
    out(f'close_ticket: `{ref}` closed; ticket_check passes.')
    return 0


# ---------- self-test ----------
TICKET = """# {nn}: {title}

Status: ready-for-agent
Grilled: 2026-12-09
Depends on: none
{extra}
## Decisions (grilling, 2026-12-09)

1. Something.

## Expected changes

```expected
files: tools/x.py
golden: none
charts: none
gear: none
pages: none
```

## Comments
"""
BATCH = "# 05: Batch\n\nStatus: ready-for-agent\nBatch: x/03, x/04\nDepends on: none\n\n## Notes\n\nTwo members.\n"
NOPR = "# 06: Global files\n\nStatus: ready-for-agent\nGrilled: 2026-12-09\nDepends on: none\n\n## Decisions\n\n1. X.\n\n## Expected changes\n\n```expected\nfiles: none\n```\n"
PRIORITY = """# Ticket priority

## The list

| Ticket | Summary | Status | Depends on | Parallel |
|---|---|---|---|---|
| `x/issues/01-one.md` | one | ready-for-agent | none | No |
| `x/issues/02-two.md` | two | ready-for-agent | none | No |
| `x/issues/03-three.md` | three | ready-for-agent | none | batch with x/04 |
| `x/issues/04-four.md` | four | ready-for-agent | none | batch with x/03 |
| `x/issues/05-batch.md` | batch | ready-for-agent | none | No |
| `x/issues/06-global.md` | global | ready-for-agent | none | No |
"""
LOG = """# Agent review: review log

| Ticket | Date | Commit | Lenses | Confirmed | Disproven | Unsettled | Real | Missed |
|---|---|---|---|---|---|---|---|---|
| x/01 | 2026-12-09 | aaaaaaa | scope | 0 | 0 | 0 | ? | ? |
| x/02 | 2026-12-09 | bbbbbbb | scope | 1 | 0 | 0 | ? | ? |
| x/05 | 2026-12-09 | ccccccc | scope, port | 0 | 0 | 0 | ? | ? |
"""


def make_scratch(root):
    s = os.path.join(root, '.scratch')
    os.makedirs(os.path.join(s, 'x', 'issues'))
    os.makedirs(os.path.join(s, 'x', 'reports'))
    os.makedirs(os.path.join(s, 'agent-review'))
    files = {'x/issues/01-one.md': TICKET.format(nn='01', title='One', extra=''),
             'x/issues/02-two.md': TICKET.format(nn='02', title='Two', extra=''),
             'x/issues/03-three.md': TICKET.format(nn='03', title='Three', extra='').replace('\r\n', '\n'),
             'x/issues/04-four.md': TICKET.format(nn='04', title='Four', extra='').replace('\n', '\r\n'),
             'x/issues/05-batch.md': BATCH, 'x/issues/06-global.md': NOPR,
             'PRIORITY.md': PRIORITY, LOG_REL: LOG}
    reps = {'01': ('x/01', 1, 0), '02': ('x/02', 2, 1), '05': ('x/05', 1, 0)}
    for nn, (ref, rounds, nfind) in reps.items():
        files[f'x/reports/{nn}-review.json'] = json.dumps(dict(
            ticket=ref, findings=[{'id': f'F{i + 1}'} for i in range(nfind)],
            history=[{'reviewed': True}] * rounds + [{'reviewed': False}]))
    for rel, text in files.items():
        with open(os.path.join(s, *rel.split('/')), 'w', encoding='utf-8', newline='') as f:
            f.write(text)
    return s


def snapshot(s):
    out = {}
    for d, _, names in os.walk(s):
        for n in names:
            p = os.path.join(d, n)
            out[os.path.relpath(p, s)] = open(p, 'rb').read()
    return out


def self_test():
    statuses = {'needs-triage', 'needs-info', 'ready-for-agent', 'ready-for-human', 'wontfix', 'done'}
    spec_keys = set()
    results = []

    def check(name, ok, got=''):
        results.append(ok)
        if not ok:
            print(f'FAIL {name}: {got}')

    def run(s, ref, gh_state=('MERGED', '2026-12-10'), sync_code=0, check_fn=None, **kw):
        lines, synced = [], []
        def sync():
            synced.append(1)
            return sync_code
        code = close(s, ref, gh=lambda n: gh_state, sync=sync, out=lines.append, today='2026-12-11',
                     check=check_fn or (lambda: disk_check(s, statuses, spec_keys)), **kw)
        return code, '\n'.join(lines), bool(synced)

    def t(s, rel):
        return lf(open(os.path.join(s, *rel.split('/')), encoding='utf-8', newline='').read())

    tmp = tempfile.mkdtemp(prefix='close_ticket_')
    try:
        # a merged close with a clean review
        s = make_scratch(os.path.join(tmp, 'a'))
        check('good tree passes ticket_check', disk_check(s, statuses, spec_keys) == [],
              disk_check(s, statuses, spec_keys))
        code, msg, synced = run(s, 'x/01', pr=12)
        tx = t(s, 'x/issues/01-one.md')
        check('merged close exits 0', code == 0 and synced, msg)
        check('status line', 'Status: done (PR #12, merged 2026-12-10)\n' in tx, tx)
        check('comments line', tx.rstrip().endswith('- 2026-12-10: merged as PR #12. Review: 1 round, 0 findings; '
                                                     'row `x/01` in `.scratch/agent-review/review-log.md`.'), tx)
        check('row removed', 'x/issues/01-one.md' not in t(s, 'PRIORITY.md') and 'x/issues/02' in t(s, 'PRIORITY.md'))
        check('log row filled', '| x/01 | 2026-12-09 | aaaaaaa | scope | 0 | 0 | 0 | 0 of 0 | none named (owner merged '
                                'PR #12, 2026-12-10) |' in t(s, LOG_REL), t(s, LOG_REL))
        check('other log rows untouched', '| x/02 | 2026-12-09 | bbbbbbb | scope | 1 | 0 | 0 | ? | ? |' in t(s, LOG_REL))
        check('ticket_check passes after', disk_check(s, statuses, spec_keys) == [], disk_check(s, statuses, spec_keys))
        code, msg, _ = run(s, 'x/01', pr=12)
        check('closing twice refused', code == 1 and 'already done' in msg, msg)

        # refusals change nothing
        s = make_scratch(os.path.join(tmp, 'b'))
        snap = snapshot(s)
        code, msg, synced = run(s, 'x/01', gh_state=('OPEN', None), pr=12)
        check('not merged refused', code == 1 and 'not merged' in msg and not synced and snapshot(s) == snap, msg)
        code, msg, _ = run(s, 'x/02', pr=13)
        check('findings without --real refused', code == 1 and '--real' in msg and snapshot(s) == snap, msg)
        code, msg, _ = run(s, 'x/01', pr=12, sync_code=1)
        check('failed sync stops', code == 1 and 'sync.py failed' in msg and snapshot(s) == snap, msg)
        code, msg, _ = run(s, 'x/06', pr=14)
        check('no log row refused', code == 1 and 'no row for `x/06`' in msg and snapshot(s) == snap, msg)
        code, msg, _ = run(s, 'x/01')
        check('neither --pr nor --no-pr refused', code == 1 and 'one of --pr' in msg, msg)
        code, msg, _ = run(s, 'x/01', pr=12, dry_run=True)
        check('dry run writes nothing', code == 0 and snapshot(s) == snap and '+ Status: done (PR #12' in msg, msg)

        # --real and --missed
        code, msg, _ = run(s, 'x/02', pr=13, real='1 of 1 (F1 real, fixed)', missed='F2 missed (owner)')
        check('--real and --missed', code == 0 and '| 1 of 1 (F1 real, fixed) | F2 missed (owner) |' in t(s, LOG_REL)
              and 'Review: 2 rounds, 1 finding in the last' in t(s, 'x/issues/02-two.md'), msg + t(s, LOG_REL))

        # a failing ticket_check puts every file back
        s = make_scratch(os.path.join(tmp, 'c'))
        snap = snapshot(s)
        code, msg, _ = run(s, 'x/01', pr=12, check_fn=lambda: ['made-up error'])
        check('failing check restores', code == 1 and 'put back' in msg and snapshot(s) == snap, msg)
        with open(os.path.join(s, 'x', 'issues', '02-two.md'), 'w', encoding='utf-8') as f:
            f.write('# 02: Two\n\nno status\n')
        snap = snapshot(s)
        code, msg, _ = run(s, 'x/01', pr=12)
        check('a broken ticket elsewhere restores', code == 1 and 'no `Status:` line' in msg and snapshot(s) == snap, msg)

        # --no-pr
        s = make_scratch(os.path.join(tmp, 'd'))
        code, msg, synced = run(s, 'x/06', no_pr='global files only')
        tx = t(s, 'x/issues/06-global.md')
        check('--no-pr', code == 0 and not synced and 'Status: done (no PR, global files only; 2026-12-11)\n' in tx
              and tx.rstrip().endswith('- 2026-12-11: closed without a PR (global files only).')
              and '06-global' not in t(s, 'PRIORITY.md') and 'x/06' not in t(s, LOG_REL), msg + tx)
        check('--no-pr adds a Comments section', tx.count('## Comments') == 1, tx)

        # a batch: every member and the batch, one log row, CRLF kept
        before4 = open(os.path.join(s, 'x', 'issues', '04-four.md'), 'rb').read()
        code, msg, _ = run(s, 'x/05', pr=15)
        pri = t(s, 'PRIORITY.md')
        ok = code == 0 and all(f'x/issues/0{n}' not in pri for n in '345') and 'x/issues/02' in pri
        for n in ('03-three', '04-four', '05-batch'):
            tx = t(s, f'x/issues/{n}.md')
            ok = ok and 'Status: done (PR #15, merged 2026-12-10)' in tx
            ok = ok and ('(batch `x/05`)' in tx) == (n != '05-batch')
        check('batch closes every member', ok, msg + pri)
        check('batch log row', '| x/05 | 2026-12-09 | ccccccc | scope, port | 0 | 0 | 0 | 0 of 0 |' in t(s, LOG_REL))
        after4 = open(os.path.join(s, 'x', 'issues', '04-four.md'), 'rb').read()
        check('CRLF kept', b'\r\n' in before4 and after4.count(b'\n') == after4.count(b'\r\n'), after4[:80])
        check('ticket_check passes after the batch', disk_check(s, statuses, spec_keys) == [],
              disk_check(s, statuses, spec_keys))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'close_ticket self-test: {sum(results)} of {len(results)} passed')
    return 0 if all(results) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('ref', nargs='?', help='the ticket, <folder>/<NN> (a batch ticket closes its members too)')
    ap.add_argument('--pr', type=int, help='the merged pull request number')
    ap.add_argument('--no-pr', metavar='REASON', help='close a ticket that had no pull request, with the reason')
    ap.add_argument('--real', help='the review log\'s Real cell; required when the review had findings')
    ap.add_argument('--missed', help='the review log\'s Missed cell, when the owner named something')
    ap.add_argument('--dry-run', action='store_true', help='print what would change; write nothing, no sync')
    ap.add_argument('--self-test', action='store_true', help='run on a made-up .scratch/ in a temp folder')
    args = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if args.self_test:
        return self_test()
    if not args.ref:
        ap.error('give the ticket ref, or --self-test')
    return close(os.path.join(ROOT, '.scratch'), args.ref, pr=args.pr, no_pr=args.no_pr, real=args.real,
                 missed=args.missed, dry_run=args.dry_run)


if __name__ == '__main__':
    sys.exit(main())
