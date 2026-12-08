"""Check tools/sync.py on throwaway repositories (ticket agent-review/07). verify.py runs it as a gate.

    py tools/sync_check.py

Each case builds a bare "origin", a clone that plays the shared clone, and a second clone that plays GitHub's merges,
then runs sync.py on the shared clone with a stubbed gh and checks which branches it kept and deleted and where main
went. Nothing outside the temp folder is touched; gh and the network are never used.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SYNC = os.path.join(HERE, 'sync.py')

GH_STUB = r'''
import json, os, sys
cfg = json.load(open(os.environ['SYNC_CHECK_GH'], encoding='utf-8'))
a = sys.argv[1:]
if cfg.get('fail'):
    sys.exit(1)
if a[:2] == ['pr', 'list'] and '--state' in a:
    state = a[a.index('--state') + 1]
    if state == 'open':
        print(json.dumps([{'headRefName': h} for h in cfg.get('open', [])]))
        sys.exit(0)
    if state == 'merged':
        head = a[a.index('--head') + 1]
        print(json.dumps(cfg.get('merged', {}).get(head, [])))
        sys.exit(0)
sys.exit(2)
'''

ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t',
           GIT_COMMITTER_EMAIL='t@t', GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0')
GITCFG = ['-c', 'init.defaultBranch=main', '-c', 'commit.gpgsign=false', '-c', 'core.autocrlf=false',
          '-c', 'core.hooksPath=']
failures = []


def git(cwd, *args):
    r = subprocess.run(['git', *GITCFG, *args], cwd=cwd, env=ENV, capture_output=True, encoding='utf-8',
                       errors='replace')
    if r.returncode:
        raise SystemExit(f'sync_check: git {" ".join(args)} in {cwd} failed: {r.stderr.strip()}')
    return r.stdout.strip()


def commit(cwd, name, text=None):
    with open(os.path.join(cwd, name), 'w', encoding='utf-8') as f:
        f.write(text or name + '\n')
    git(cwd, 'add', name)
    git(cwd, 'commit', '-q', '-m', name)
    return git(cwd, 'rev-parse', 'HEAD')


def branches(cwd):
    return set(git(cwd, 'for-each-ref', '--format=%(refname:short)', 'refs/heads').splitlines())


class World:
    """origin (bare), clone (the shared clone sync.py runs on) and gh (plays GitHub's side)."""

    def __init__(self, tmp):
        self.tmp = tmp
        self.origin = os.path.join(tmp, 'origin.git')
        git(tmp, 'init', '-q', '--bare', self.origin)
        self.hub = os.path.join(tmp, 'hub')
        git(tmp, 'clone', '-q', self.origin, self.hub)
        commit(self.hub, 'base.txt')
        git(self.hub, 'push', '-q', 'origin', 'main')
        self.clone = os.path.join(tmp, 'clone')
        git(tmp, 'clone', '-q', self.origin, self.clone)
        self.cfg = os.path.join(tmp, 'gh.json')
        self.stub = os.path.join(tmp, 'gh_stub.py')
        open(self.stub, 'w', encoding='utf-8').write(GH_STUB)
        self.gh({})

    def gh(self, cfg):
        json.dump(cfg, open(self.cfg, 'w', encoding='utf-8'))

    def branch(self, name, pushed=True, base='main'):
        """A local branch in the clone with one commit; pushed with upstream if asked. Leaves the clone on main."""
        git(self.clone, 'checkout', '-q', '-b', name, base)
        tip = commit(self.clone, name.replace('/', '_') + '.txt')
        if pushed:
            git(self.clone, 'push', '-q', '-u', 'origin', name)
        git(self.clone, 'checkout', '-q', 'main')
        return tip

    def hub_merge(self, name, squash=False, delete=True):
        """GitHub merges the branch into main (merge commit or squash), and deletes the head branch if asked."""
        git(self.hub, 'fetch', '-q', 'origin')
        git(self.hub, 'checkout', '-q', 'main')
        git(self.hub, 'merge', '-q', '--ff-only', 'origin/main')
        if squash:
            git(self.hub, 'merge', '-q', '--squash', f'origin/{name}')
            git(self.hub, 'commit', '-q', '-m', f'squash {name}')
        else:
            git(self.hub, 'merge', '-q', '--no-ff', '-m', f'merge {name}', f'origin/{name}')
        git(self.hub, 'push', '-q', 'origin', 'main')
        if delete:
            git(self.hub, 'push', '-q', 'origin', '--delete', name)

    def hub_advance(self, n=1):
        git(self.hub, 'fetch', '-q', 'origin')
        git(self.hub, 'checkout', '-q', 'main')
        git(self.hub, 'merge', '-q', '--ff-only', 'origin/main')
        for i in range(n):
            commit(self.hub, f'hub{i}_{len(os.listdir(self.hub))}.txt')
        git(self.hub, 'push', '-q', 'origin', 'main')
        return git(self.hub, 'rev-parse', 'HEAD')

    def sync(self, *args):
        env = dict(ENV, SYNC_CHECK_GH=self.cfg)
        r = subprocess.run([sys.executable, SYNC, '-C', self.clone, '--gh', json.dumps([sys.executable, self.stub]),
                            *args], env=env, capture_output=True, encoding='utf-8', errors='replace')
        return r.returncode, r.stdout + r.stderr


def expect(case, cond, msg, out=''):
    if not cond:
        failures.append(f'{case}: {msg}' + (f'\n    sync.py said:\n      ' + out.replace('\n', '\n      ') if out else ''))


def case_branches(tmp):
    """Which branches are kept and deleted, with the clone on a feature branch."""
    w = World(tmp)
    w.branch('merged')                                       # merge commit on GitHub, head branch deleted
    w.hub_merge('merged')
    w.branch('merged-live')                                  # merged, remote branch still there, no open PR
    w.hub_merge('merged-live', delete=False)
    w.branch('merged-open')                                  # merged, remote branch there, an open PR from it
    w.hub_merge('merged-open', delete=False)
    w.branch('local-only', pushed=False)                     # never pushed; merged by hand below
    sq_tip = w.branch('squashed')                            # squash merged, head branch deleted, gh confirms
    w.hub_merge('squashed', squash=True)
    w.branch('gone-unconfirmed')                             # remote deleted, not merged, gh knows no merged PR
    git(w.hub, 'push', '-q', 'origin', '--delete', 'gone-unconfirmed')
    old_tip = w.branch('reused')                             # squash merged, then new local commits on the same name
    w.hub_merge('reused', squash=True)
    git(w.clone, 'checkout', '-q', 'reused')
    commit(w.clone, 'reused_more.txt')
    w.branch('unmerged')                                     # commits not in main, remote branch there
    w.branch('in-worktree')                                  # merged, but checked out in another worktree
    w.hub_merge('in-worktree')
    git(w.clone, 'worktree', 'add', '-q', os.path.join(tmp, 'wt'), 'in-worktree')
    w.branch('current')                                      # merged, but the clone is on it
    w.hub_merge('current')
    w.gh({'open': ['merged-open'],
          'merged': {'squashed': [{'number': 7, 'headRefOid': sq_tip}],
                     'reused': [{'number': 8, 'headRefOid': old_tip}]}})
    # local-only is merged into main by fast-forwarding origin's main to it through the hub
    git(w.hub, 'fetch', '-q', 'origin')
    git(w.hub, 'checkout', '-q', 'main')
    git(w.hub, 'merge', '-q', '--ff-only', 'origin/main')
    git(w.clone, 'push', '-q', w.hub, 'local-only:incoming')
    git(w.hub, 'merge', '-q', '--no-ff', '-m', 'merge local-only', 'incoming')
    git(w.hub, 'push', '-q', 'origin', 'main')
    git(w.clone, 'checkout', '-q', 'current')
    before = branches(w.clone)

    code, out = w.sync('--dry-run')
    expect('dry run', branches(w.clone) == before, 'deleted branches', out)
    expect('dry run', code == 0, f'exit {code}', out)

    code, out = w.sync()
    left = branches(w.clone)
    expect('branches', code == 0, f'exit {code}', out)
    for b in ('merged', 'merged-live', 'local-only', 'squashed'):
        expect('branches', b not in left, f'{b} should be deleted', out)
    for b in ('main', 'merged-open', 'gone-unconfirmed', 'reused', 'unmerged', 'in-worktree', 'current'):
        expect('branches', b in left, f'{b} should be kept', out)
    origin_main = git(w.clone, 'rev-parse', 'origin/main')
    expect('main off main', git(w.clone, 'rev-parse', 'main') == origin_main,
           'main was not fast-forwarded while on another branch', out)
    expect('main off main', git(w.clone, 'symbolic-ref', '--short', 'HEAD') == 'current', 'switched branches', out)


def case_gh_fails(tmp):
    """gh missing or failing: squash-merged and merged-with-remote branches are listed, never deleted."""
    w = World(tmp)
    w.branch('squashed')
    w.hub_merge('squashed', squash=True)
    w.branch('merged-live')
    w.hub_merge('merged-live', delete=False)
    w.branch('merged')
    w.hub_merge('merged')
    w.gh({'fail': True})
    code, out = w.sync()
    left = branches(w.clone)
    expect('gh fails', 'squashed' in left, 'squashed was deleted without gh', out)
    expect('gh fails', 'merged-live' in left, 'merged-live was deleted without checking for an open PR', out)
    expect('gh fails', 'merged' not in left, 'merged (remote gone) should still be deleted', out)
    expect('gh fails', code == 0, f'exit {code}', out)


def case_on_main(tmp):
    """On main: clean fast-forwards; tracked changes stop it (exit 1, cleanup still runs)."""
    w = World(tmp)
    git(w.clone, 'branch', 'done')                           # already in local main: cleanup deletes it
    new = w.hub_advance()
    with open(os.path.join(w.clone, 'base.txt'), 'w', encoding='utf-8') as f:
        f.write('local edit\n')
    old = git(w.clone, 'rev-parse', 'main')
    code, out = w.sync()
    expect('main dirty', code == 1, f'exit {code}, wanted 1', out)
    expect('main dirty', git(w.clone, 'rev-parse', 'main') == old, 'main moved over uncommitted changes', out)
    expect('main dirty', 'done' not in branches(w.clone), 'cleanup did not run', out)
    git(w.clone, 'checkout', '-q', '--', 'base.txt')
    code, out = w.sync()
    expect('main clean', code == 0, f'exit {code}', out)
    expect('main clean', git(w.clone, 'rev-parse', 'main') == new, 'main was not fast-forwarded', out)


def case_split(tmp):
    """Local main has a commit origin does not: no fast-forward, no merge commit, exit 1."""
    w = World(tmp)
    commit(w.clone, 'local.txt')
    local = git(w.clone, 'rev-parse', 'main')
    w.hub_advance()
    git(w.clone, 'checkout', '-q', '-b', 'side')
    code, out = w.sync()
    expect('split, off main', code == 1, f'exit {code}, wanted 1', out)
    expect('split, off main', git(w.clone, 'rev-parse', 'main') == local, 'main moved', out)
    git(w.clone, 'checkout', '-q', 'main')
    code, out = w.sync()
    expect('split, on main', code == 1, f'exit {code}, wanted 1', out)
    expect('split, on main', git(w.clone, 'rev-parse', 'main') == local, 'main moved or got a merge commit', out)


def main():
    for case in (case_branches, case_gh_fails, case_on_main, case_split):
        with tempfile.TemporaryDirectory(prefix='sync_check_', ignore_cleanup_errors=True) as tmp:
            case(tmp)
    if failures:
        print('sync_check: FAIL')
        for f in failures:
            print('  ' + f)
        return 1
    print('sync_check: ok (4 cases: branches kept and deleted, gh failing, main on and off, split main)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
