"""Offline file-level current G1+GB1 assembly, with zero release side effects.
Base source exact to G1 ownership; six new owned modules, one owned replacement
and the scoped runtime projection only. No fallback imports from owned source.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from goal2_current_runtime_projection import blob, G1_HEAD, G1_RUNTIME, G2_RUNTIME, PATCH, ARCHIVE_SHA
from goal2_complex_terminal_replay import PINS

G1_PINS = {
    "baseline.py":"6e3ba6db9d814472736336c5b44af9480c474f22",
    "brain_handoff.py":"35044762f8c786df950ba316f3a7aae7de9642a7",
    "candidate_quality.py":"b76de99fbc041e50e02995d4c9faf69a232371d0",
    "commercial_exam.py":"7895c64c56816b566d77076ad82602da7661bc40",
    "commercial_screen.py":"eba34152bc8b89de4d00a8dceca7784f5d00442e",
    "compare_construction.py":"fc2e83eb3b9d111012b735d9156b5a9b63d87e60",
    "compare_local_reasoning.py":"43f282f8bb2b0a288a04fc842948b85d12841db5",
    "discover.py":"f9453a3a3a558d50247b79925b5f5d006aed8af0",
    "frontier_construction_review.py":"6ac79dac739d95d0baa042973bc80b0b1edcd470",
    "goal4_bundled_cost.py":"e3b80d497909d6318de1ee9699580bdc80bc118d",
    "goal4_focus_dispatch.py":"1e21c8b859207137ce6dece8dd009d08215f6c04",
    "goal4_payroll_replay.py":"48d2631117e1e4309c33af24f93c766daa00e762",
    "goal4_permit_carry.py":"6fa93d2664e030a8dfbcaa38013cb01fed5f0290",
    "goal4_readiness_replay.py":"87c189c2523687a54c645a31549cc93bc208c701",
    "goal4_replay.py":"cca7af81bfd55ab1281c2f987769557ee46b6086",
    "goal4_tier_proxy.py":"1cabc80b3144f1afc55d8e3a78aa0dd4f44b218d",
    "gpu_session.py":"8ae9eb48169e2bedcf286882619a8f14eac384b8",
    "inference_timing.py":"010691260e3403d16e1e33cb25903f047ee4e923",
    "intake.py":"3ed5c4e55d884669d2bc46553d4c7b709ce212b0",
    "investigation.py":"feea29fa9504e6998e8e78430554617ad76832f7",
    "market_sources.py":"1567d5dc8a0f201f81a7f7c12d219123acfd38ce",
    "paid_workload.py":"e7c72746d90f5d86b1b3d36ae6ecab840b2b99d2",
    "planning.py":"b050a0d86ca671db6861bc2e1ac1cb2bca0b7c60",
    "pre_rental_replay.py":"c641f8d3729a6770fe08dc5bf61e1c1ba0e9fc39",
    "public_discovery.py":"6e8deea6b359d34910f4c54534a42ba75d18fb1b",
    "qualification.py":"6a657681cb401424fbe70f67a2f75f4db7484254",
    "qualify_model.py":"9cb515e5644ec3549e8b7e9016fd172a46f7ae30",
    "research_policy.py":"d22c8c98c5ba9d8deec0ace06798d4b6e59254ae",
    "research_preflight.py":"4ebea1182b8b05c25d6a375f0e16fd5c866e2a1b",
    "review_authority.py":"3fc43d83aaa9ac8ef2c53934fafee8a7e850dec1",
    "reviewed_source_priority.py":"1b61f3dec7fea1d8ba93f64c81b71b8d9f9bf7ea",
    "runtime.py":"d1211743f298ba32414542bf34c8a9d19cded40e",
    "self_hosted.py":"5283c698ed52e50de8ad5000f9d2857d6a2a7c61",
    "surge_qualification.py":"31423459b58630ab6e703dc00e52796180daea9d",
    "unit_economics.py":"988c25b23d86aadccbd8e06de904ba47cc8d8565",
}
G2_PINS = {
    'acquisition_cohort.py':'2843e53a7ee7280158511ec41e3eaa6b15d0baa8',
    'plan_integration.py':'ae0bbe1f72ff5a4c4655cc5947e4e6bfb5e1d783',
    'planning.py':'12ea7259b02303e99f2c07c3955fda701590a957',
    'whole_plan_originals.py':'251ab3f229a98f97e8efd9e66d73f201298bb4f8',
    'whole_plan_review.py':'49460935cd4a06191a5197ea025c9b9657809e8b',
    'work_at_risk_timeline.py':'6a06dcec95177b1d70351f11796d7e103be49221',
    'work_event_receipts.py':'f1923ff1106a1a610a6cc492256c4523b228314a',
}
PATCH_BLOB='584dd0a282eaa83c8e6b408536593dd291c764e8'
PROJECTED_RUNTIME='1c2d396dc6a8cd7be9dc225452adc2d66ad7a731'
PRIOR_RECEIPT='6c1d2d7544b1e8dcb33609c20067b3c5e2983a0b'
MODULES=['test_whole_plan_ready','test_whole_plan_response','test_whole_plan_originals',
         'test_whole_plan_lineage_handoff','test_whole_no_action_comparator','test_whole_held_comparison']


def run(overlay,root,archive,ledgers):
    assert {x.name for x in ledgers}==set(PINS) and len(ledgers)==len(PINS)
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==ARCHIVE_SHA
    assert blob((root/'runtime.py').read_bytes())==G2_RUNTIME
    assert blob((root/PATCH).read_bytes())==PATCH_BLOB
    prior=root/'goal2_current_runtime_projection_receipt.json'
    assert blob(prior.read_bytes())==PRIOR_RECEIPT
    prior={r['ledger_sha256']:r for r in json.loads(prior.read_bytes())['actual_ledger_negative_pairs']}
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);src=d/'experiments/glass_ball';src.mkdir(parents=True)
        for name,expected in G1_PINS.items():
            candidate=overlay/name
            if not candidate.exists():candidate=root/name
            raw=candidate.read_bytes();assert blob(raw)==expected,(name,blob(raw),expected)
            (src/name).write_bytes(raw)
        assert {x.name:blob(x.read_bytes()) for x in src.glob('*.py')}==G1_PINS
        # Test the exact new runtime patch in isolation against the exact G1
        # source file set, without relying on the G2 directory on PYTHONPATH.
        subprocess.run(['patch','--batch','-p1','-i',str((root/PATCH).resolve())],cwd=d,capture_output=True,check=True)
        assert blob((src/'runtime.py').read_bytes())==PROJECTED_RUNTIME
        env=dict(os.environ,PYTHONPATH=str(src))
        goal=d/'goal.json';goal.write_text(json.dumps({'objective':'CONTROLLED runtime projection negative','target':1000,'cap':300,'deadline_days':30,'starting_cash':300,'preproof_cap':50,'target_kind':'net_cash'}))
        proposals=d/'proposals.json';proposals.write_text('[]')
        recovery=d/'recovery.json';recovery.write_text('{"protocol":"gb1_plan_receipt_recovery_v1","routes":[]}')
        args=['gb1','--goal',str(goal),'--proposals',str(proposals),'--gb1-candidate-review','a'*64+':42','--gb1-plan-review','b'*64+':43','--gb1-receipt-recovery',str(recovery),'--gb1-whole-review-request','--gb1-whole-review-task']
        def cli(ledger):return subprocess.run([sys.executable,str(src/'runtime.py'),*args,'--state',str(ledger.resolve())],cwd=d,env=env,capture_output=True,text=True)
        red=cli(ledgers[-1]);assert red.returncode and "ModuleNotFoundError: No module named 'plan_integration'" in red.stderr,red.stderr
        for name,expected in G2_PINS.items():
            raw=(root/name).read_bytes();assert blob(raw)==expected
            (src/name).write_bytes(raw)
        expected={**G1_PINS,**G2_PINS,'runtime.py':PROJECTED_RUNTIME}
        assert {x.name:blob(x.read_bytes()) for x in src.glob('*.py')}==expected
        results=[]
        for ledger in ledgers:
            digest=hashlib.sha256(ledger.read_bytes()).hexdigest();assert digest==PINS[ledger.name]
            green=cli(ledger);assert green.returncode==0,green.stderr
            o=json.loads(green.stdout);h=hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            assert h==prior[digest]['result_sha256'], 'assembly differs from verified source projection'
            i=o['current_result']['gb2_integration']
            assert not i['authenticated_qualified_count'] and not i['review_packets'] and not o['execution_authorized'] and o['whole_review_task'] is None and i['selected_plan'] is None
            results.append(prior[digest])
        # No owned-runtime fallback: only six controlled test modules and
        # their test helpers are available separately; all production imports
        # must resolve in the assembled source path or Python stdlib.
        tests=d/'tests';tests.mkdir()
        for p in root.glob('test_*.py'):shutil.copyfile(p,tests/p.name)
        shutil.copyfile(root/'goal2_captured_dossiers.py',tests/'goal2_captured_dossiers.py')
        test_env=dict(env,PYTHONPATH=os.pathsep.join((str(src),str(tests))),GOAL2_REAL_LEDGER=str(ledgers[0].resolve()),GOAL2_WORK_ARCHIVE=str(archive.resolve()))
        script="""import sys,unittest,runtime
from pathlib import Path
assert Path(runtime.__file__).parent.resolve()==Path(sys.argv[1]).resolve()
suite=unittest.defaultTestLoader.loadTestsFromNames(sys.argv[2:])
r=unittest.TextTestRunner(verbosity=1).run(suite)
assert r.wasSuccessful() and not r.skipped
print(r.testsRun)
"""
        r=subprocess.run([sys.executable,'-c',script,str(src),*MODULES],cwd=d,env=test_env,text=True,capture_output=True)
        if r.returncode:raise RuntimeError(r.stdout+'\n'+r.stderr)
        count=int(r.stdout.strip().splitlines()[-1])
        return {'protocol':'goal2_current_assembly_replay_v1','g1_head':G1_HEAD,
            'g1_exact_source_files':G1_PINS,'owned_seven_sources':G2_PINS,
            'runtime_projection_git_blob':PROJECTED_RUNTIME,'runtime_patch_git_blob':PATCH_BLOB,
            'patch_only_actual_native_failure':{'returncode':red.returncode,'error':red.stderr.splitlines()[-1]},
            'preserved_g1_source_count':len(G1_PINS)-len(set(G1_PINS)&set(G2_PINS))-1,
            'assembled_source_count':len(expected),'exact_eight_file_change_set':sorted([*G2_PINS,'runtime.py']),
            'actual_ledger_negative_pairs':results,'whole_review_focused_tests':count,
            'whole_review_test_modules':MODULES,'archive_sha256':ARCHIVE_SHA,
            'authority':'OFFLINE ASSEMBLED SOURCE TEST ONLY; NO PROTECTED INTEGRATION, AUTHENTIC REVIEW OR EXECUTION'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('g1_overlay',type=Path);p.add_argument('archive',type=Path);p.add_argument('ledgers',type=Path,nargs=3)
    a=p.parse_args()
    print(json.dumps(run(a.g1_overlay,Path(__file__).resolve().parent,a.archive,a.ledgers),sort_keys=True,indent=2))
