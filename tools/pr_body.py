"""Write the pull request body to a file, from the branch's ticket and its reports (ticket agent-review/14).

    py tools/pr_body.py                       # writes .scratch/<folder>/reports/<NN>-pr-body.md and prints its path
    py tools/pr_body.py --footer FOOTER.md    # the same, with FOOTER.md appended at the very end
    py tools/pr_body.py --self-test           # made-up tickets and reports; never reads .scratch/

It only writes the file and never runs gh: the agent passes it with `gh pr create --body-file <file>` (or
`gh pr edit <n> --body-file <file>` after a new commit), so the verify hook still gates the command.

The agent writes one words file, .scratch/<folder>/reports/<NN>-pr-words.md: any leading lines (such as an attribution
comment), then `## Summary` and `## What changes on the live site` ("No site change" is fine). Both headings must be
there, each with some text under it. Nothing about attribution is hard-coded.

The body, in order: the words file; `## Expected changes` with the ticket's ```expected fence (for a batch, the
combined block, computed the same way verify does); the verify report (<NN>-verify.md) unchanged, with its
`Reviewers:` line; the review report's `## Agent review` section (review.pr_section); the footer.

It refuses, naming each reason, when anything is uncommitted, when the verify report is not a full-mode pass for the
current commit's tree, when the review report is not for the current commit or still blocks the pull request, or when
the body would not hold exactly one ```expected fence equal to the ticket's block (the hook's own check).
"""
import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ticket_check  # noqa: E402
import verify  # noqa: E402
import review  # noqa: E402

HEADINGS = ('Summary', 'What changes on the live site')


# ---------- pure parts (the self-test drives them) ----------
def words_problems(words):
    """What is wrong with the words file: a missing heading, or one with nothing under it."""
    out = []
    for h in HEADINGS:
        lines = ticket_check.section(words, h)
        if lines is None:
            out.append(f'the words file has no `## {h}` heading')
        elif not any(l.strip() for l in lines):
            out.append(f'the words file\'s `## {h}` section is empty')
    return out


def ticket_fence(text, block):
    """The fence for the body: the ticket's own ```expected fence as written, or for a batch (whose ticket holds no
    fence of its own) the combined block rendered the same way verify renders it."""
    lines = ticket_check.section(text, 'Expected changes') or []
    starts = [i for i, l in enumerate(lines) if l.strip() == '```expected']
    if ticket_check.field(text, 'Batch') is None and len(starts) == 1:
        end = next((j for j in range(starts[0] + 1, len(lines)) if lines[j].strip().startswith('```')), None)
        if end is not None:
            return '\n'.join(l.strip() for l in lines[starts[0]:end + 1])
    return ticket_check.render_block(block)


def report_problems(ref, vrep, rrep, head, head_tree, dirty):
    out = []
    if dirty:
        out.append('there are uncommitted changes: commit them, then run verify and the review again')
    if not vrep:
        out.append('there is no verify report: run `py tools/verify.py --full`')
    else:
        if vrep.get('ticket') != ref:
            out.append(f'the verify report is for {vrep.get("ticket")}, not {ref}')
        if not vrep.get('pass') or vrep.get('mode') != 'full':
            out.append(f'the verify report is not a full-mode pass ({"PASS" if vrep.get("pass") else "FAIL"}, '
                       f'{vrep.get("mode")} mode): run `py tools/verify.py --full`')
        if vrep.get('commit') != head and vrep.get('tree') != head_tree:
            out.append(f'the verify report is for commit {str(vrep.get("commit"))[:12]}, not the current one '
                       f'({head[:12]}): run `py tools/verify.py --full`')
    if not rrep:
        out.append('there is no agent review report: run `py tools/review.py`')
    elif rrep.get('commit') != head:
        out.append(f'the agent review report is for commit {str(rrep.get("commit"))[:12]}, not the current one '
                   f'({head[:12]}): run `py tools/review.py`')
    else:
        out += [f'the agent review blocks the pull request: {r}' for r in review.blocks(rrep)]
    return out


def build(words, fence, verify_md, review_section, footer=None):
    parts = [words.strip(), '## Expected changes\n\n' + fence, verify_md.strip(), review_section.strip()]
    if footer and footer.strip():
        parts.append(footer.strip())
    return '\n\n'.join(parts) + '\n'


def make(ref, ticket_text, block, spec_keys, words, vrep, verify_md, rrep, review_link, head, head_tree, dirty,
         footer=None):
    """(body, problems). The body is None when there is any problem."""
    problems = words_problems(words) + report_problems(ref, vrep, rrep, head, head_tree, dirty)
    if problems:
        return None, problems
    body = build(words, ticket_fence(ticket_text, block), verify_md, review.pr_section(rrep, review_link), footer)
    problem = verify.body_problem(body, block, spec_keys)
    return (None, [problem]) if problem else (body, [])


# ---------- the real run ----------
def read(path):
    try:
        return open(path, encoding='utf-8').read()
    except OSError:
        return None


def read_json(path):
    try:
        return json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError):
        return None


def main_run(footer_path):
    b = verify.branch()
    ref = verify.ticket_ref(b)
    tpath = verify.ticket_path(ref)
    if not tpath:
        print(f'pr_body: no ticket set for branch {b or "(detached HEAD)"}. Set it once with: '
              f'py tools/verify.py --set-ticket <folder>/<NN>', file=sys.stderr)
        return 1
    folder, nn = ticket_check.REF.match(ref).groups()
    reports = os.path.join(ROOT, '.scratch', folder, 'reports')
    words_path = os.path.join(reports, f'{nn}-pr-words.md')
    rel = lambda p: os.path.relpath(p, ROOT).replace(os.sep, '/')   # noqa: E731
    words = read(words_path)
    if words is None:
        print(f'pr_body: write the words file first: {rel(words_path)} (`## Summary` and '
              f'`## What changes on the live site`)', file=sys.stderr)
        return 1
    footer = None
    if footer_path:
        footer = read(footer_path)
        if footer is None:
            print(f'pr_body: cannot read the footer file {footer_path}', file=sys.stderr)
            return 1
    spec_keys = ticket_check.load_spec_keys()
    try:
        block = ticket_check.read_expected(tpath, spec_keys)
    except ValueError as e:
        print(f'pr_body: the ticket has no valid Expected changes block: {e}', file=sys.stderr)
        return 1
    head = verify.git('rev-parse', 'HEAD').strip()
    head_tree = verify.git('rev-parse', 'HEAD^{tree}').strip()
    dirty = bool(verify.git('status', '--porcelain').strip())
    review_md = os.path.join(reports, f'{nn}-review.md')
    body, problems = make(ref, open(tpath, encoding='utf-8').read(), block, spec_keys, words,
                          read_json(os.path.join(reports, f'{nn}-verify.json')),
                          read(os.path.join(reports, f'{nn}-verify.md')) or '',
                          read_json(os.path.join(reports, f'{nn}-review.json')), rel(review_md),
                          head, head_tree, dirty, footer)
    if problems:
        print('pr_body: not written:', file=sys.stderr)
        for p in problems:
            print(f'  {p}', file=sys.stderr)
        return 1
    out = os.path.join(reports, f'{nn}-pr-body.md')
    open(out, 'w', encoding='utf-8', newline='\n').write(body)
    print(f'pr_body: wrote {rel(out)}. Pass it with --body-file.')
    return 0


# ---------- self-test ----------
def self_test():
    specs = ticket_check.load_spec_keys()
    failed = total = 0

    def check(name, ok, got=''):
        nonlocal failed, total
        total += 1
        if not ok:
            failed += 1
            print(f'FAIL {name}: {got}')

    fence = ('```expected\nfiles: tools/x.py, docs/*.md\ngolden: beast-mastery-hunter 40-60\ncharts: none\n'
             'gear: none\npages: none\n```')
    ticket = f'# 05: x\n\nStatus: ready-for-agent\n\n## Expected changes\n\n{fence}\n\n## Comments\n'
    block, errs = ticket_check.parse_expected(ticket, specs)
    assert not errs, errs
    words = ('<!-- attribution -->\n\n## Summary\n\nDoes a thing.\n\n## What changes on the live site\n\n'
             'No site change.\n')
    head, tree = 'a' * 40, 't' * 40
    vrep = dict(ticket='f/05', pass_=True, mode='full', commit=head, tree=tree)
    vrep['pass'] = vrep.pop('pass_')
    vmd = '## Verify report: f/05\n\n- Result: **PASS**\n\nReviewers: Ticket and scope\n'
    okruns = [dict(lens='scope', status='ok'), dict(lens='verify', status='ok')]
    rrep = dict(commit=head, failed=None, runs=okruns, findings=[], lenses=['scope'], dropped=[])
    con = dict(id='F1', lenses=['scope'], claim='out of scope', verdict='confirmed', severity='high', evidence=[])

    def run(**kw):
        a = dict(ref='f/05', ticket_text=ticket, block=block, spec_keys=specs, words=words, vrep=vrep, verify_md=vmd,
                 rrep=rrep, review_link='r.md', head=head, head_tree=tree, dirty=False, footer=None)
        a.update(kw)
        return make(**a)

    body, probs = run(footer='footer line')
    check('good body', body and not probs and body.startswith('<!-- attribution -->') and body.rstrip().endswith(
        'footer line') and fence in body and 'Reviewers: Ticket and scope' in body and '## Agent review' in body
        and body.index('## Summary') < body.index('## Expected changes') < body.index('## Verify report')
        < body.index('## Agent review') < body.index('footer line'), probs or body)
    check('good body passes the hook check', body and verify.body_problem(body, block, specs) is None)
    cases = [  # name, overrides, wanted problem substring
        ('no summary heading', dict(words=words.replace('## Summary', '## Sum')), 'no `## Summary` heading'),
        ('empty live-site section', dict(words=words.replace('No site change.', '  ')),
         '`## What changes on the live site` section is empty'),
        ('uncommitted', dict(dirty=True), 'uncommitted'),
        ('no verify report', dict(vrep=None), 'no verify report'),
        ('verify report for another commit', dict(vrep=dict(vrep, commit='b' * 40, tree='u' * 40)),
         'verify report is for commit bbbbbbbbbbbb'),
        ('verify report quick mode', dict(vrep=dict(vrep, mode='quick')), 'not a full-mode pass'),
        ('verify report failed', dict(vrep=dict(vrep, **{'pass': False})), 'not a full-mode pass'),
        ('verify report for another ticket', dict(vrep=dict(vrep, ticket='f/06')), 'is for f/06'),
        ('no review report', dict(rrep=None), 'no agent review report'),
        ('review report for another commit', dict(rrep=dict(rrep, commit='b' * 40)),
         'review report is for commit bbbbbbbbbbbb'),
        ('review blocks', dict(rrep=dict(rrep, findings=[con])), 'blocks the pull request: confirmed F1'),
        ('review failed', dict(rrep=dict(rrep, failed='not signed in', runs=[])), 'not signed in'),
        ('two fences', dict(words=words + '\n' + fence + '\n'), 'found 2'),
    ]
    for name, kw, want in cases:
        body, probs = run(**kw)
        check(name, body is None and any(want in p for p in probs), probs or 'no problem reported')
    body, probs = run(vrep=dict(vrep, commit='c' * 40))
    check('verify report for an amended commit with the same tree', body and not probs, probs)
    body, probs = run(rrep=dict(rrep, findings=[dict(con, waiver=dict(reason='ok', when='2026-12-09'))]))
    check('waived finding passes', body and not probs and 'Waived by the owner' in body, probs)
    body, probs = run(rrep=dict(rrep, findings=[dict(con, verdict='unsettled')]))
    check('unsettled finding passes and is listed', body and 'Unsettled, for the owner' in body, probs)

    # a batch: its ticket has no fence; the body carries the members' combined block, as verify computes it
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, 'b', 'issues'))
        member = ('# {n}: m\n\nStatus: ready-for-agent\n\n## Expected changes\n\n```expected\nfiles: {f}\n'
                  'golden: {s}\ncharts: none\ngear: none\n```\n')
        for n, f, s in (('05', 'site/calc/py/a.py', 'beast-mastery-hunter'), ('06', 'site/calc/py/b.py', 'arms-warrior')):
            open(os.path.join(tmp, 'b', 'issues', f'{n}-m.md'), 'w', encoding='utf-8').write(
                member.format(n=n, f=f, s=s))
        bpath = os.path.join(tmp, 'b', 'issues', '07-batch.md')
        btext = '# 07: batch\n\nStatus: ready-for-agent\nBatch: b/05, b/06\n\n## Expected changes\n\nThe union.\n'
        open(bpath, 'w', encoding='utf-8').write(btext)
        bblock = ticket_check.read_expected(bpath, specs)
        body, probs = run(ticket_text=btext, block=bblock, ref='b/07', vrep=dict(vrep, ticket='b/07'))
        check('batch body carries the combined block', body and not probs
              and ticket_check.render_block(bblock) in body and 'arms-warrior' in body
              and 'beast-mastery-hunter' in body, probs or body)

    # the hook's body check (verify.body_file and verify.body_problem)
    good = build(words, fence, vmd, '## Agent review\n\nx')
    hook_cases = [  # name, command, body, wanted substring (None = passes)
        ('match', 'gh pr create --title t --body-file b.md', good, None),
        ('match with -F and quotes', 'gh pr edit 3 -F "my body.md"', good, None),
        ('mismatch', 'gh pr create --body-file b.md', good.replace('beast-mastery-hunter 40-60', 'beast-mastery-hunter'),
         'differs from the ticket'),
        ('widened files', 'gh pr create --body-file b.md', good.replace('docs/*.md', 'docs/*.md, site/**'),
         'differs from the ticket'),
        ('--body', 'gh pr create --title t --body "text"', good, 'given with --body'),
        ('-b on edit', 'gh pr edit 3 -b text', good, 'given with --body'),
        ('no body file', 'gh pr create --title t --fill', good, 'there is no --body-file'),
        ('body from stdin', 'gh pr create --body-file -', good, 'must name one file'),
        ('no fence in the file', 'gh pr create --body-file b.md', words, 'found 0'),
    ]
    for name, cmd, body, want in hook_cases:
        path, why = verify.body_file(cmd)
        got = why or verify.body_problem(body, block, specs)
        check(f'hook {name}', (want is None) == (got is None) and (want is None or want in got), got)
    check('hook file name with spaces', verify.body_file('gh pr edit 3 -F "my body.md"')[0] == 'my body.md')
    check('hook --body-file= form', verify.body_file("gh pr create --body-file='x.md'")[0] == 'x.md')
    print(f'pr_body self-test: {total - failed} of {total} passed')
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--footer', metavar='FILE', help='a file appended at the very end of the body')
    ap.add_argument('--self-test', action='store_true', help='run on made-up tickets and reports')
    args = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, 'reconfigure'):
            s.reconfigure(encoding='utf-8', errors='replace')
    if args.self_test:
        return self_test()
    return main_run(args.footer)


if __name__ == '__main__':
    sys.exit(main())
