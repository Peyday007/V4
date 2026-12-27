"""Verify exact GB1 integration onto the source-owner's current runtime.
No changes to the operating branch. Replays unqualified real ledgers; positive
reachability uses existing explicitly controlled tests, not authentic review.
"""
import argparse
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

G1_HEAD = '16836a4980668ebac530c6e5f98ae55ac42b8fa8'
G1_RUNTIME = 'd1211743f298ba32414542bf34c8a9d19cded40e'
G2_RUNTIME = '83370bc4861089ed26683196d620c6aef370d277'
PATCH = 'goal2_current_runtime_handoff.patch'
HISTORICAL_PATCH = '008554bd081af30bbfb91efdee3f728f2b6101ab'
ARCHIVE_SHA = '0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'
G1_RESEARCH_OVERLAY = {
    'reviewed_source_priority.py':'1b61f3dec7fea1d8ba93f64c81b71b8d9f9bf7ea',
    'market_sources.py':'1567d5dc8a0f201f81a7f7c12d219123acfd38ce',
    'research_preflight.py':'4ebea1182b8b05c25d6a375f0e16fd5c866e2a1b',
    'paid_workload.py':'e7c72746d90f5d86b1b3d36ae6ecab840b2b99d2',
}


def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def function(text, name):
    tree = ast.parse(text)
    node, = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    lines = text.splitlines(keepends=True)
    return node, ''.join(lines[node.lineno-1:node.end_lineno])


def project(base, owned):
    """Only replace GB1 and insert its eight CLI flags/associated guards.
    In particular preserve the source owner's authenticated GB2 status call."""
    assert blob(base.encode()) == G1_RUNTIME
    assert blob(owned.encode()) == G2_RUNTIME
    _, prior_gb1 = function(base, 'gb1')
    _, new_gb1 = function(owned, 'gb1')
    _, prior_main = function(base, 'main')
    _, own_main = function(owned, 'main')
    old_parser = prior_main.splitlines(keepends=True)[1]
    own_parser = own_main.splitlines(keepends=True)[1]
    flags = re.findall(r";p\.add_argument\('--gb1-[^\n]+?(?=;p\.add_argument|;a=p\.parse_args)", own_parser)
    assert len(flags) == 8
    # The owned legacy snapshot lacks the two G1-only review options.
    # Keep the source-owner parser and append only the eight GB1 options.
    own_without_gb1=own_parser
    for flag in flags:
        own_without_gb1=own_without_gb1.replace(flag,'')
    g1_only=re.findall(r";p\.add_argument\('--review-[^\n]+?(?=;p\.add_argument|;a=p\.parse_args)", old_parser)
    assert len(g1_only)==2
    prior_without_g1=old_parser
    for flag in g1_only:
        prior_without_g1=prior_without_g1.replace(flag,'')
    assert own_without_gb1==prior_without_g1
    new_parser=old_parser.replace(';a=p.parse_args()', ''.join(flags)+';a=p.parse_args()')
    guards = [line for line in own_main.splitlines(keepends=True) if line.startswith('    if ') and 'a.gb1_' in line]
    assert len(guards) == 6
    marker = "    if a.mode=='gb1' and not a.goal:p.error('--goal required')\n"
    assert prior_main.count(marker) == 1
    new_main = prior_main.replace(old_parser, new_parser).replace(marker, ''.join(guards)+marker)
    projected = base.replace(prior_gb1, new_gb1).replace(prior_main, new_main)
    assert projected.replace(new_gb1, prior_gb1).replace(new_main, prior_main) == base
    ast.parse(projected)
    return projected


def patch_text(base, projected):
    return ''.join(difflib.unified_diff(base.splitlines(keepends=True), projected.splitlines(keepends=True),
        fromfile='a/experiments/glass_ball/runtime.py', tofile='b/experiments/glass_ball/runtime.py'))


def run(g1, root, ledgers, archive, historical_patch):
    from goal2_complex_terminal_replay import PINS
    assert {p.name for p in ledgers}==set(PINS) and len(ledgers)==len(PINS)
    assert {n:blob((g1.parent/n).read_bytes()) for n in G1_RESEARCH_OVERLAY}==G1_RESEARCH_OVERLAY
    base = g1.read_text()
    owned = (root/'runtime.py').read_text()
    projected = project(base, owned)
    actual_patch = (root/PATCH).read_text()
    assert actual_patch == patch_text(base, projected), 'stale current runtime handoff'
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        rt = d/'experiments/glass_ball/runtime.py'
        rt.parent.mkdir(parents=True)
        rt.write_text(base)
        subprocess.run(['patch','--batch','-p1','-i',str((root/PATCH).resolve())],cwd=d,check=True,capture_output=True)
        assert rt.read_text() == projected
        env=dict(os.environ,PYTHONPATH=os.pathsep.join((str(rt.parent),str(g1.parent.resolve()),str(root))))
        # Use explicit controlled objective/stale review addresses and existing
        # real unqualified input. No protected comments can match zero packets.
        goal=d/'goal.json'; goal.write_text(json.dumps({'objective':'CONTROLLED runtime projection negative','target':1000,'cap':300,'deadline_days':30,'starting_cash':300,'preproof_cap':50,'target_kind':'net_cash'}))
        proposals=d/'proposals.json'; proposals.write_text('[]')
        recovery=d/'recovery.json'; recovery.write_text('{"protocol":"gb1_plan_receipt_recovery_v1","routes":[]}')
        args=['gb1','--goal',str(goal),'--proposals',str(proposals),'--gb1-candidate-review','a'*64+':42','--gb1-plan-review','b'*64+':43','--gb1-receipt-recovery',str(recovery),'--gb1-whole-review-request','--gb1-whole-review-task']
        assert blob(historical_patch.read_bytes())==HISTORICAL_PATCH
        if historical_patch:
            old=d/'old'; op=old/'experiments/glass_ball/runtime.py'; op.parent.mkdir(parents=True);op.write_text(base)
            subprocess.run(['patch','--batch','-p1','-i',str(historical_patch.resolve())],cwd=old,check=True,capture_output=True)
            old_env=dict(env,PYTHONPATH=os.pathsep.join((str(op.parent),str(g1.parent.resolve()),str(root))))
            red=subprocess.run([sys.executable,str(op),*args,'--state',str(ledgers[-1].resolve())],cwd=d,env=old_env,capture_output=True,text=True)
            assert red.returncode==2 and 'unrecognized arguments' in red.stderr and '--gb1-whole-review-task' in red.stderr
            before={'patch_git_blob':blob(historical_patch.read_bytes()),'returncode':red.returncode,'error':red.stderr.splitlines()[-1].replace(str(recovery),'LOCAL_MANIFEST_JSON')}
        results=[]
        for ledger in ledgers:
            sha=hashlib.sha256(ledger.read_bytes()).hexdigest()
            assert sha==PINS[ledger.name]
            values=[]
            for path in (root/'runtime.py',rt):
                result=subprocess.run([sys.executable,str(path),*args,'--state',str(ledger.resolve())],cwd=d,env=env,capture_output=True,text=True,check=True)
                o=json.loads(result.stdout)
                i=o['current_result']['gb2_integration']
                assert i['authenticated_qualified_count']==0 and not i['review_packets'] and i['selected_plan'] is None
                assert o['whole_review_request'] is None and o['whole_review_task'] is None and not o['execution_authorized']
                values.append(o)
            assert values[0]==values[1], 'projection changed GB1 actual negative'
            results.append({'ledger_sha256':sha,'result_sha256':hashlib.sha256(json.dumps(values[0],sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                'qualified':0,'whole_review_task':None,'selected_plan':None,'execution_authorized':False})
        # Prove retained G1 --status flags reach the exact existing source
        # owner's authenticated status boundary; mock it rather than perform
        # any protected reads or assert a real reviewer/qualification.
        status_probe = """import runtime,sys
from unittest.mock import patch
from pathlib import Path
assert Path(runtime.__file__).resolve()==Path(sys.argv[1]).resolve()
root=Path(sys.argv[2])
catalog=root/'controlled-sources.json'
catalog.write_text('{"sources":[]}')
sys.argv=['runtime.py','gb2','--status','--state',sys.argv[3],'--sources-file',str(catalog),'--review-comment-id','42','--review-comment-id','43','--review-issue','7']
with patch.object(runtime,'status_receipt',return_value={'green_light':False}) as gate:
    runtime.main()
    assert gate.call_count==1
    assert gate.call_args.kwargs=={'review_comment_ids':[42,43],'review_issue':7}
"""
        subprocess.run([sys.executable,'-c',status_probe,str(rt),str(d),str(ledgers[-1].resolve())],
                       cwd=d,env=env,capture_output=True,text=True,check=True)
        # Reuse scoped whole-plan tests against the *projected* runtime, not
        # only the standalone isolated branch; archive is historical only.
        assert hashlib.sha256(archive.read_bytes()).hexdigest()==ARCHIVE_SHA
        modules=['test_whole_plan_ready','test_whole_plan_response','test_whole_plan_originals',
                 'test_whole_plan_lineage_handoff','test_whole_no_action_comparator','test_whole_held_comparison']
        test_env=dict(env,GOAL2_REAL_LEDGER=str(ledgers[0].resolve()),GOAL2_WORK_ARCHIVE=str(archive.resolve()))
        test_runner="""import runtime,sys,unittest
from pathlib import Path
assert Path(runtime.__file__).resolve()==Path(sys.argv[1]).resolve()
suite=unittest.defaultTestLoader.loadTestsFromNames(sys.argv[2:])
r=unittest.TextTestRunner(verbosity=1).run(suite)
assert r.wasSuccessful() and not r.skipped
print(r.testsRun)
"""
        tests=subprocess.run([sys.executable,'-c',test_runner,str(rt),*modules],cwd=d,env=test_env,capture_output=True,text=True)
        if tests.returncode:raise RuntimeError('projected tests failed: '+tests.stdout+'\n'+tests.stderr)
        count=int(tests.stdout.strip().splitlines()[-1])
        return {'protocol':'goal2_current_runtime_projection_v1','g1_head':G1_HEAD,'g1_runtime_git_blob':G1_RUNTIME,'owned_runtime_git_blob':G2_RUNTIME,
            'g1_source_overlay_git_blobs':G1_RESEARCH_OVERLAY,'projected_runtime_git_blob':blob(projected.encode()),'patch_git_blob':blob(actual_patch.encode()),'historical_red':before,
            'only_gb1_and_cli_additions_changed':True,'gb2_status_authentication_preserved':True,'gb2_controlled_status_flags_forwarded':True,'actual_ledger_negative_pairs':results,
            'projected_whole_review_focused_tests':count,'projected_whole_review_test_modules':modules,'archive_sha256':ARCHIVE_SHA,
            'authority':'OFFLINE EXACT SOURCE PROJECTION ONLY; NO PROTECTED INTEGRATION OR COMMERCIAL APPROVAL'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('g1_runtime',type=Path);p.add_argument('--historical-patch',type=Path);p.add_argument('--archive',type=Path)
    p.add_argument('--write-patch',action='store_true');p.add_argument('ledgers',type=Path,nargs='*')
    a=p.parse_args();root=Path(__file__).resolve().parent
    if a.write_patch:
        base=a.g1_runtime.read_text()
        (root/PATCH).write_text(patch_text(base,project(base,(root/'runtime.py').read_text())))
    else:
        assert len(a.ledgers)==3 and a.archive and a.historical_patch,'require all three ledgers, archived control and historical patch'
        print(json.dumps(run(a.g1_runtime,root,a.ledgers,a.archive,a.historical_patch),sort_keys=True,indent=2))
