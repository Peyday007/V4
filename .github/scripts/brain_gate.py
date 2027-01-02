"""Run read-only on a PR checkout. The workflow loads this checker from the base."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

APP = Path('experiments/glass_ball')
PLAN = APP / 'integration-plan.json'
STATE = APP / 'public-research-state.json'
STATUS = APP / 'public-research-status.json'
DATA = {str(STATE), str(STATUS)}


def require(condition, reason):
    if not condition:
        raise SystemExit('Brain integration gate: ' + reason)


def git(*args):
    return subprocess.check_output(['git', *args])


def changed(a, b):
    return set(git('diff','--no-renames','--name-only','-z',a,b,'--').decode().split('\0')) - {''}


def publication(base):
    old = json.loads(git('show', f'{base}:{STATE}'))
    new = json.loads(STATE.read_bytes())
    require(new['cycles'][:len(old['cycles'])] == old['cycles'], 'lost prior cycles')
    require(all(new['claims'].get(k) == v for k,v in old['claims'].items()), 'changed prior claims')
    result = subprocess.check_output([sys.executable, 'runtime.py', 'gb2', '--status',
                                      '--state', STATE.name, '--sources-file', 'research-tick.json'], cwd=APP)
    require(json.loads(result) == json.loads(STATUS.read_bytes()), 'saved status does not match ledger')
    print('Verified data-only publication. No implementation edits.')


# Require executed assertions on the old implementation, not import errors,
# skips, an empty suite, or a test that already passed.
RUN = """
import sys, unittest
suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[1])
r = unittest.TextTestRunner(verbosity=2).run(suite)
if not r.testsRun or r.errors or r.skipped or r.expectedFailures or r.unexpectedSuccesses:
    sys.exit(2)
sys.exit(3 if r.failures else 0)
"""


def contract(base, head, paths):
    commits = git('rev-list','--reverse','--parents',base+'..'+head).decode().splitlines()
    require(len(commits) >= 2, 'commit the plan and test before implementation')
    parent = base
    for row in commits:
        commit, *parents = row.split()
        require(parents == [parent], 'use a linear plan-first branch on the current base')
        parent = commit
    first = commits[0].split()[0]
    require(str(PLAN) in changed(base,first), 'missing plan in first commit')
    plan = json.loads(git('show',f'{first}:{PLAN}'))
    fields = [plan.get(k) for k in ('outcome','producer','consumer','failure','proof','rollback')]
    require(all(isinstance(v,str) and len(v.split()) >= 4 for v in fields)
            and len(set(fields)) == len(fields), 'incomplete integration plan')
    name = plan.get('test','')
    require(re.fullmatch(r'test_contract_[a-z0-9_]+\.py',name), 'name a new test_contract_*.py')
    test = APP / name
    frozen = {str(PLAN), str(test)}
    require(changed(base,first) == frozen and not git('ls-tree',base,'--',str(test)),
            'first commit must contain only the plan and a new contract test')
    require(not git('log','-1','--format=%H',first+'..'+head,'--',*sorted(frozen)),
            'contract changed after planning')
    files = plan.get('files')
    require(isinstance(files,list) and files and set(files) == paths-frozen
            and not paths & DATA, 'scope differs from plan or mixes code and publication')
    require(all(p.is_file() and not p.is_symlink() for p in (PLAN,test)), 'invalid contract files')
    cmd = [sys.executable,'-B','-c',RUN,test.stem]
    with tempfile.TemporaryDirectory() as d:
        paths_to_copy = [str(APP)]
        if git('ls-tree',base,'--','.github'):
            paths_to_copy.append('.github')
        subprocess.run(['tar','-xf','-','-C',d],
                       input=git('archive',base,'--',*paths_to_copy), check=True)
        (Path(d)/test).write_bytes(git('show',f'{first}:{test}'))
        before = subprocess.run(cmd, cwd=Path(d)/APP, capture_output=True, text=True)
        if before.returncode != 3:
            print(before.stderr[-1500:])
            require(False, 'contract must reproduce an assertion failure on base')
        print('Confirmed regression on base. Running the same test on proposed merge.', flush=True)
        require(subprocess.run(cmd,cwd=APP).returncode == 0, 'planned outcome failed on proposed merge')


def main(base,head):
    paths = changed(base,head)
    require(git('merge-base',base,head).decode().strip() == base,
            'refresh the branch on the current base before verification')
    if paths and paths <= DATA:
        publication(base)
    else:
        contract(base,head,paths)


if __name__ == '__main__':
    main(*sys.argv[1:])
