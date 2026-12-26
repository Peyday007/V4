"""Offline exact proposed workflow shell replay on a previously pinned real task plan.
Source results are controlled; docker is a test double, publisher is actual code.
No independent qualification, live reads, new GitHub workflow, or paid execution.
"""
import argparse, copy, hashlib, json, os, pathlib, subprocess, sys, tempfile
from unittest.mock import patch
import yaml

p=argparse.ArgumentParser()
p.add_argument('--preview',type=pathlib.Path,required=True)
p.add_argument('--workflow',type=pathlib.Path,required=True)
p.add_argument('--receipts',type=pathlib.Path,required=True)
p.add_argument('--run22-receipts',type=pathlib.Path,required=True)
p.add_argument('--prior-replay',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
root=a.preview.resolve();sys.path.insert(0,str(root))
import native_replay_input as replay, native_selection_clock as clock, market_sources, research_preflight as pre
from reviewed_source_priority import fingerprint

def digest(b):return hashlib.sha256(b).hexdigest()
paths={'canonical':a.receipts/'native-c8.json','prior':a.receipts/'public-research-state.json','catalog':root/'research-tick.json','envelope':root/'integration_preflight/actual-c8-targeted-connector-leads.json'}
pins={'canonical':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc','prior':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295','catalog':'a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87','envelope':'5f165de5c5981a0afebb4fa33531b45b04a6b9a1dcee1af73c70f97f8a6cb167','merged':'d441e9426ddf3850eae5e028229be906720550a04ba2e8b99e64db54d5a98371'}
effective='8c30ec3573e16aca5205cf7759ca48d0bce9eaab2bc0800151a9cea8ec410228'
with clock.at('2026-12-26T06:36:35Z'):
    data={k:path.read_bytes() for k,path in paths.items()}
    state,_=replay.reconstruct(data,pins,'https://github.com/Peyday007/V4/issues/2#issuecomment-8085062905',effective)
    plan=pre.prepare_plan(state,market_sources.catalogue(),native_catalog=json.loads(data['catalog'])['sources'],native_only=True)
assert fingerprint(plan)=='277a7f86cca390290fcf60f00fcf20b850409cb69699da42f55323b98f4fb4ee'
task={c['native_decisive_task']['task_id']:c['native_decisive_task']['direct_source']['url'] for c in plan['candidates'] if c.get('native_decisive_task')}
failure=task['9b802b282d8e420e20008e97'];success=task['299234c16367a900214b941f']
assert len(task)==2
original=(a.run22_receipts/'preflight-summary.json').read_bytes()
actual=json.loads(original)
assert actual['ledger_fingerprint']==effective and actual['retrieval_error_count']==1 and actual['freshly_retrieved_page_count']==1 and actual['native_selected_task_count']==2
def transport(u,**kw):
    if u.endswith('/robots.txt'):
        if 'flowgile' in u:raise market_sources.web.HTTPError(u,429,'CONTROLLED PRIVATE marker',None,None)
        return b'User-agent: *\nAllow: /'
    if u==success:return ('CONTROLLED event permit information; this is not actual source evidence. '*20).encode()
    raise AssertionError('unexpected controlled source request')
with patch.object(market_sources,'web_search',side_effect=AssertionError('no generic search')),patch.object(pre.inv,'now',return_value='2026-12-26T06:36:35Z'):
    src=market_sources.Sources(fetch=transport);bundle=pre.collect(plan,src,str,max_queries=2,max_anchors=0)
receipt=pre.transport_diagnostic_receipt(bundle,src.transport_attempt_metrics())
prior=json.loads(a.prior_replay.read_bytes())
case=next(x for x in prior['cases'] if x['controlled_fault']=='policy_http')
assert fingerprint(bundle)==case['bundle_fingerprint']
assert receipt['rental_authorized'] is False and all(x not in json.dumps(receipt) for x in (failure,success,'PRIVATE marker'))
w=yaml.safe_load(a.workflow.read_text())
step=next(s for job in w['jobs'].values() for s in job['steps'] if s.get('id')=='cpu_preflight')
subprocess.run(['bash','-n'],input=step['run'].encode(),check=True)
body=step['run'].split('          ' if False else '# Only a normally allowlisted native prepare pin',1)[1]
body='# Only a normally allowlisted native prepare pin'+body.split('if [ -s "$RUNNER_TEMP/gb2/prepared/preflight.json" ]; then',1)[0]
assert 'native_transport_diagnostic.py' in body and '--network none' in body
# Docker is replaced by a deliberately restrictive local test double. It
# does not simulate GitHub permissions, container mounts, or actual network.
docker='''#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys
args=sys.argv[1:]; t=pathlib.Path(os.environ['RUNNER_TEMP'])
if 'research_preflight.py' in args:
    assert ('--transport-receipt-output' in args)==(os.environ['EXPECT_FLAG']=='1')
    sys.exit(int(os.environ['COLLECTOR_RC']))
assert 'native_transport_diagnostic.py' in args
assert '--network' in args and args[args.index('--network')+1]=='none'
assert str(t/'gb2-native-private-input')+':/native-inputs:ro' in args
assert str(t/'gb2/prepared')+':/prepared:ro' in args
assert '--user' in args
pathmap={'/native-inputs':t/'gb2-native-private-input','/prepared':t/'gb2/prepared','/publication':t/'gb2-native-transport-publication'}
argv=args[args.index('native_transport_diagnostic.py')+1:]
for i,arg in enumerate(argv):
    for source,dest in pathmap.items():
        if arg.startswith(source+'/'):argv[i]=str(dest/arg[len(source)+1:])
sys.exit(subprocess.call([sys.executable,str(pathlib.Path(os.environ['PREVIEW'])/'native_transport_diagnostic.py'),*argv]))
'''
results=[]
for name,native,module,collector_rc,mutation,expected_rc,expected_public in [
    ('existing_native_pin_without_module',True,False,0,'none',0,False),
    ('non_native_even_with_module',False,True,0,'none',0,False),
    ('successful_native_diagnostic',True,True,0,'none',0,True),
    ('failed_native_preflight_safe_receipt',True,True,7,'none',7,True),
    ('failed_native_preflight_missing_receipt',True,True,7,'missing',7,False),
    ('success_missing_receipt_fails_closed',True,True,0,'missing',1,False),
    ('raw_field_rejected',True,True,0,'raw',1,False),
    ('failed_preflight_raw_field_original_rc',True,True,7,'raw',7,False),
    ('wrong_bundle_fingerprint_rejected',True,True,0,'stale',1,False),
    ('preexisting_public_output_refused',True,True,0,'collision',1,False),
]:
    with tempfile.TemporaryDirectory() as d:
        t=pathlib.Path(d);v4=t/'v4/experiments/glass_ball';v4.mkdir(parents=True)
        if module:(v4/'native_transport_diagnostic.py').touch()
        private=t/'gb2-native-private-input';private.mkdir(mode=0o700)
        prepared=t/'gb2/prepared';prepared.mkdir(parents=True)
        out=t/'gb2/out';out.mkdir()
        fixtures={private/'ledger.json':state,prepared/'preflight.json':bundle,private/'transport-diagnostic.json':copy.deepcopy(receipt)}
        if mutation=='missing':fixtures.pop(private/'transport-diagnostic.json')
        if mutation=='raw':fixtures[private/'transport-diagnostic.json']['raw']='CONTROLLED PRIVATE marker'
        if mutation=='stale':fixtures[private/'transport-diagnostic.json']['bundle_fingerprint']='0'*64
        for f,v in fixtures.items():f.write_text(json.dumps(v))
        hashes={f:digest(f.read_bytes()) for f in fixtures}
        target=out/'native-transport-diagnostic.json'
        if mutation=='collision':target.write_text('PREEXISTING')
        b=t/'bin';b.mkdir();exe=b/'docker';exe.write_text(docker);exe.chmod(0o700)
        env=dict(os.environ,PATH=str(b)+':'+os.environ['PATH'],RUNNER_TEMP=str(t),PREVIEW=str(root),
                 NATIVE_PREPARE=str(native).lower(),EXPECT_FLAG=str(int(native and module)),COLLECTOR_RC=str(collector_rc))
        process=subprocess.run(['bash','-c','set -euo pipefail\nrc=0; native_args=(); native_mounts=(); ledger_args=(); focus_args=(); min_transport=1\n'+body+'\nexit "$rc"'],cwd=t,env=env,text=True,capture_output=True)
        assert process.returncode==expected_rc,(name,process.returncode,process.stderr,process.stdout)
        if mutation=='collision':assert target.read_text()=='PREEXISTING'
        else:assert target.exists()==expected_public,name
        if expected_public:
            assert json.loads(target.read_bytes())==receipt and target.stat().st_mode&0o077==0
            assert all(x not in target.read_text() for x in (failure,success,'PRIVATE marker'))
        assert all(digest(f.read_bytes())==h for f,h in hashes.items()),name
        assert all(x not in process.stdout+process.stderr for x in (failure,success,'PRIVATE marker'))
        results.append({'case':name,'original_rc':collector_rc,'final_rc':process.returncode,'published_new_safe_receipt':expected_public,'originals_unchanged':True})
a.out.write_text(json.dumps({'authority':'EXACT_PROPOSED_WORKFLOW_SHELL_ON_PRIOR_REAL_PLAN_CONTROLLED_TRANSPORT_NOT_HOSTED_PROOF','actual_run':51910002967,'effective_ledger':effective,'plan_fingerprint':fingerprint(plan),'actual_preflight_summary_sha256':digest(original),'prior_publication_replay_sha256':digest(a.prior_replay.read_bytes()),'proposed_workflow_sha256':digest(a.workflow.read_bytes()),'cases':results,'paid_calls':0,'external_reads':0,'hosted_workflow_executed':False,'historical_failure_cause':'UNKNOWN','qualification_proven':False},indent=2,sort_keys=True)+'\n')
print(f'{len(results)}/{len(results)} exact proposed shell replay controls passed')
