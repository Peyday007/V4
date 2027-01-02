"""Run read-only on a PR checkout. The workflow loads this checker from the base."""
import ast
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
    before, after = (state.get('investigations', {}) for state in (old,new))
    require(set(before.get('candidates',{})) <= set(after.get('candidates',{})),
            'lost existing candidate identity')
    def preserve(rows, updated, name):
        require(isinstance(updated,list) and updated[:len(rows)] == rows, 'lost or rewrote '+name)
    preserve(old.get('research_decisions',[]),new.get('research_decisions',[]),'research decisions')
    preserve(before.get('decisions',[]),after.get('decisions',[]),'investigation decisions')
    for name, rows in before.get('dossiers',{}).items():
        preserve(rows, after.get('dossiers',{}).get(name,[]),'dossier history for '+name)
    result = subprocess.check_output([sys.executable, 'runtime.py', 'gb2', '--status',
                                      '--state', STATE.name, '--sources-file', 'research-tick.json'], cwd=APP)
    require(json.loads(result) == json.loads(STATUS.read_bytes()), 'saved status does not match ledger')
    print('Verified data-only publication. No implementation edits.')


# Only isolated text helpers. Pricing, evidence admission, persistence, network
# access, scheduling, workflow and interface changes need the full contract.
QUICK = {
    'market_sources.py': {'words'},
    'public_discovery.py': {'words', 'filing_query'},
    'commercial_screen.py': {'_text'},
    'research_preflight.py': {'_tokens'},
    'runtime.py': {'topic_words'},
}


def small_fix(base, head, paths):
    if len(paths) != 2:
        return None
    source = next((APP / f for f in QUICK if str(APP / f) in paths), None)
    test = next((Path(f) for f in paths if Path(f).parent == APP
                 and re.fullmatch(r'test_quick_[a-z0-9_]+[.]py', Path(f).name)), None)
    if not source or not test or git('ls-tree',base,'--',str(test)):
        return None
    if not all(p.is_file() and not p.is_symlink() for p in (source,test)):
        return None
    if git('diff','--summary',base,head,'--',str(source)):
        return None
    stats = git('diff','--numstat',base,head,'--',str(source)).split()
    if sum(map(int,stats[:2])) > 8:
        return None
    old,new = [ast.parse(git('show',f'{ref}:{source}')) for ref in (base,head)]
    if len(old.body) != len(new.body):
        return None
    changes = [(a,b) for a,b in zip(old.body,new.body) if ast.dump(a) != ast.dump(b)]
    if len(changes) != 1:
        return None
    a,b = changes[0]
    if not (isinstance(a,ast.FunctionDef) and isinstance(b,ast.FunctionDef)
            and a.name in QUICK[source.name]):
        return None
    # A short edit can still introduce I/O or mutate shared state.
    text_calls = {'str','len','stem','lower','upper','casefold','split','join','strip',
                  'lstrip','rstrip','replace','startswith','endswith','findall','sub'}
    for node in ast.walk(b):
        if isinstance(node, (ast.Import,ast.ImportFrom,ast.Global,ast.Nonlocal,ast.Delete)):
            return None
        if isinstance(node, ast.Call):
            target = node.func
            if getattr(target,'id',getattr(target,'attr',None)) not in text_calls:
                return None
        if isinstance(node, (ast.Attribute,ast.Subscript)) and isinstance(node.ctx,ast.Store):
            return None
    # After removing the body difference the entire definition must match.
    a.body = b.body
    return test if ast.dump(a) == ast.dump(b) else None


# Compare the exact named cases in BOTH runs. A different, missing, skipped,
# errored, or already-passing requirement cannot stand in for the promised fix.
RUN = """
import json, sys, unittest, warnings
warnings.filterwarnings('error', message='.*return a value.*|.*return.*not None.*', category=DeprecationWarning)
from pathlib import Path
module, output, *required = sys.argv[1:]
loader = unittest.defaultTestLoader
suite = loader.loadTestsFromNames(required) if required else loader.loadTestsFromName(module)
def ids(s):
    for t in s:
        if isinstance(t, unittest.TestSuite):
            yield from ids(t)
        else:
            yield t.id().removeprefix(module + '.')
cases = list(ids(suite))
r = unittest.TextTestRunner(verbosity=2).run(suite)
if (not cases or len(cases) != len(set(cases)) or len(cases) != r.testsRun
        or r.errors or r.skipped or r.expectedFailures or r.unexpectedSuccesses):
    sys.exit(2)
def parent(test):
    candidate = getattr(test, 'test_case', None)
    return candidate if isinstance(candidate, unittest.TestCase) else test
failed = sorted({parent(t).id().removeprefix(module + '.') for t,_ in r.failures})
Path(output).write_text(json.dumps([cases,failed]))
"""


def verify(base, test, plan=None):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        parts = [str(APP)]
        if git('ls-tree',base,'--','.github'):
            parts.append('.github')
        subprocess.run(['tar','-xf','-','-C',d], input=git('archive',base,'--',*parts),check=True)
        (root/test).write_bytes(test.read_bytes())
        def run(folder, label):
            result = root / (label+'.json')
            r = subprocess.run([sys.executable,'-B','-c',RUN,test.stem,str(result)],
                               cwd=folder,capture_output=True,text=True)
            if r.returncode or not result.exists():
                print(r.stderr[-1500:])
                require(False, label+' test missing, skipped or broken')
            cases, failures = json.loads(result.read_text())
            if label == 'proposed' and failures:
                print(r.stderr[-1500:])
                require(False, 'planned outcome failed on proposed merge')
            return set(cases), set(failures)

        cases, failed = run(root/APP, 'baseline')
        if plan is None:
            require(len(failed)==1 and failed <= cases, 'small fix needs one reproducing regression')
        else:
            fixes, keep = plan.get('checks'), plan.get('preserve',{})
            require(isinstance(fixes,dict) and fixes and isinstance(keep,dict)
                    and not set(fixes) & set(keep)
                    and all(isinstance(v,str) and v.strip() for v in [*fixes.values(),*keep.values()]),
                    'map test names to required outcomes in checks and optional preserve')
            require(cases == set(fixes) | set(keep), 'planned checks differ from executed tests')
            require(failed == set(fixes), 'each fix must fail and every preserved behavior must pass on base')
        after,_ = run(APP,'proposed')
        require(after == cases, 'test inventory changed on proposed merge')
        print('Verified fixes:', sorted(failed), 'Preserved:', sorted(cases-failed))


def contract(base, head, paths):
    commits = git('rev-list','--reverse','--parents',base+'..'+head).decode().splitlines()
    if len(commits) == 1:
        test = small_fix(base,head,paths)
        if test:
            return verify(base,test)
    require(len(commits) >= 2, 'commit the plan and test before implementation')
    parent = base
    for row in commits:
        commit, *parents = row.split()
        require(parents == [parent], 'use a linear plan-first branch on the current base')
        parent = commit
    first = commits[0].split()[0]
    require(str(PLAN) in changed(base,first), 'missing plan in first commit')
    plan = json.loads(git('show',f'{first}:{PLAN}'), object_pairs_hook=unique)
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
    verify(base,test,plan)


OBJECTIVES = '.github/brain-objectives.json'


def unique(items):
    require(len(items) == len(dict(items)), 'duplicate objective or plan key')
    return dict(items)


def required_tests(base, paths):
    # Read independently of the implementation plan. A PR may add obligations
    # but cannot remove, replace or edit a previously required test.
    require(git('ls-tree',base,'--',OBJECTIVES), 'missing base objectives')
    original = json.loads(git('show',f'{base}:{OBJECTIVES}'), object_pairs_hook=unique)
    require(isinstance(original,dict) and original, 'empty base objectives')
    policy = Path(OBJECTIVES)
    require(policy.is_file() and not policy.is_symlink(), 'missing objectives')
    active = json.loads(policy.read_bytes(), object_pairs_hook=unique)
    require(isinstance(active,dict) and original.items() <= active.items(),
            'cannot weaken base objectives')
    for name, case in active.items():
        require(name.strip() and isinstance(case,str) and
                re.fullmatch(r'test_\w+\.\w+\.test_\w+',case), 'invalid objective')
        path = APP / (case.split('.')[0]+'.py')
        require(path.is_file() and not path.is_symlink(), 'missing objective test')
        if name in original:
            require(str(path) not in paths and
                    git('show',f'{base}:{path}') == path.read_bytes(),
                    'changed base objective test: '+str(path))
    require(len(set(active.values())) == len(active), 'duplicate objective test')
    return sorted(active.values())


def verify_required(cases):
    with tempfile.TemporaryDirectory() as d:
        output = Path(d)/'results.json'
        result = subprocess.run([sys.executable,'-B','-c',RUN,'',str(output),*cases],cwd=APP)
        require(result.returncode == 0 and output.is_file(), 'required test missing or incomplete')
        ran, failed = json.loads(output.read_bytes())
        require(sorted(ran) == cases and not failed, 'independent objective failed')
        print('Independent outcomes verified:',len(cases))


def main(base,head):
    paths = changed(base,head)
    require(git('merge-base',base,head).decode().strip() == base,
            'refresh the branch on the current base before verification')
    cases = required_tests(base, paths)
    if paths and paths <= DATA:
        publication(base)
    else:
        contract(base,head,paths)
    verify_required(cases)


if __name__ == '__main__':
    main(*sys.argv[1:])
