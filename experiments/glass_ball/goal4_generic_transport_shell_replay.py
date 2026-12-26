"""Replay the new generic CPU shell's publication fragment, no external reads.
Uses exact prospective native state and controlled read, real publisher subprocess.
"""
import argparse, copy, hashlib, json, os, pathlib, subprocess, sys, tempfile
from unittest.mock import patch
import yaml
p=argparse.ArgumentParser()
for name in ('preview','workflow','state','out'):p.add_argument('--'+name,type=pathlib.Path,required=True)
a=p.parse_args()
root=a.preview.resolve();sys.path.insert(0,str(root))
import market_sources as sources,research_preflight as pre
from native_selection_clock import at
from reviewed_source_priority import fingerprint
def digest(b):return hashlib.sha256(b).hexdigest()
assert digest(a.state.read_bytes())=='aab813f80cff4ebde2846850290b46b5604de5f1f488f26cf5721385f9b9354c'
state=json.loads(a.state.read_bytes());assert fingerprint(state)=='937f130dac077882b9ecd252d240b39741f57dfdfa9dddb2adbc46239d7783d3'
when='2026-12-26T18:42:16Z'
with at(when):
    plan=pre.prepare_plan(state,sources.catalogue(),native_catalog=json.loads((root/'research-tick.json').read_bytes())['sources'],native_only=True)
assert fingerprint(plan)=='2a7e30ee461f48e0d077a4abd90646c3138ec5259d13e49803df71747b1f0411'
task=plan['candidates'][0]['native_decisive_task'];assert task['task_id']=='9b802b282d8e420e20008e97'
url=task['direct_source']['url']
def fetch(u,**kw):
    if u.endswith('/robots.txt'):raise sources.web.HTTPError(u,429,'CONTROLLED PRIVATE ERROR',None,None)
    raise AssertionError('no actual request')
with patch.object(sources,'web_search',side_effect=AssertionError('no search')),patch.object(pre.inv,'now',return_value=when):
    source=sources.Sources(fetch=fetch);bundle=pre.collect(plan,source,str,max_queries=36,max_anchors=0)
diag=pre.transport_diagnostic_receipt(bundle,source.transport_attempt_metrics())
assert diag['native_tasks'][0]['cause']=='POLICY_HTTP_RATE_LIMIT'
w=yaml.safe_load(a.workflow.read_text())
step=next(s for j in w['jobs'].values() for s in j['steps'] if s.get('id')=='cpu_preflight')['run']
subprocess.run(['bash','-n'],input=step.encode(),check=True)
body='# Only a normally allowlisted native prepare pin'+step.split('# Only a normally allowlisted native prepare pin',1)[1].split('if [ -s "$RUNNER_TEMP/gb2/prepared/preflight.json" ]; then',1)[0]
assert '"${preflight_command[@]}"' in body
docker="""#!/usr/bin/env python3
import os,pathlib,sys,subprocess
args=sys.argv[1:];t=pathlib.Path(os.environ['RUNNER_TEMP'])
if 'research_preflight' in args or 'research_preflight.py' in args:
    clocked=os.environ['CLOCKED']=='1'
    assert ('native_clocked_cli' in args)==clocked
    assert ('--selection-at' in args)==clocked
    if clocked:assert args[args.index('--selection-at')+1]==os.environ['SELECT_AT']
    assert ('--transport-receipt-output' in args)==(os.environ['EXPECT_FLAG']=='1')
    sys.exit(int(os.environ['COLLECTOR_RC']))
assert 'native_transport_diagnostic.py' in args and args[args.index('--network')+1]=='none'
assert str(t/'gb2-native-private-input')+':/native-inputs:ro' in args and str(t/'gb2/prepared')+':/prepared:ro' in args
pathmap={'/native-inputs':t/'gb2-native-private-input','/prepared':t/'gb2/prepared','/publication':t/'gb2-native-transport-publication'}
argv=args[args.index('native_transport_diagnostic.py')+1:]
for i,arg in enumerate(argv):
    for source,dest in pathmap.items():
        if arg.startswith(source+'/'):argv[i]=str(dest/arg[len(source)+1:])
sys.exit(subprocess.call([sys.executable,str(pathlib.Path(os.environ['PREVIEW'])/'native_transport_diagnostic.py'),*argv]))
"""
results=[]
for name,native,module,clocked,collector_rc,mutation,expected_rc,expected_public in [
    ('unmodified_current_generic_pin',True,False,True,0,'none',0,False),
    ('non_native_with_publisher',False,True,False,0,'none',0,False),
    ('legacy_native_with_publisher',True,True,False,0,'none',0,True),
    ('clocked_generic_valid',True,True,True,0,'none',0,True),
    ('clocked_generic_failed_preflight_preserved',True,True,True,7,'none',7,True),
    ('clocked_generic_missing_receipt_hold',True,True,True,0,'missing',1,False),
    ('clocked_generic_failed_missing_preserved',True,True,True,7,'missing',7,False),
    ('clocked_generic_rehashed_omission_hold',True,True,True,0,'rehashed',1,False),
    ('clocked_generic_existing_destination_hold',True,True,True,0,'collision',1,False),
]:
    with tempfile.TemporaryDirectory() as d:
        t=pathlib.Path(d);module_path=t/'v4/experiments/glass_ball';module_path.mkdir(parents=True)
        if module:(module_path/'native_transport_diagnostic.py').touch()
        private=t/'gb2-native-private-input';private.mkdir(mode=0o700);prepared=t/'gb2/prepared';prepared.mkdir(parents=True)
        out=t/'gb2/out';out.mkdir()
        b=copy.deepcopy(bundle);r=copy.deepcopy(diag)
        if mutation=='rehashed':
            b['native_direct_transport_outcomes']=[];r=pre.transport_diagnostic_receipt(b,source.transport_attempt_metrics())
        fixtures={private/'ledger.json':state,prepared/'preflight.json':b,private/'transport-diagnostic.json':r}
        if mutation=='missing':fixtures.pop(private/'transport-diagnostic.json')
        for f,v in fixtures.items():f.write_text(json.dumps(v))
        hashes={f:digest(f.read_bytes()) for f in fixtures}
        target=out/'native-transport-diagnostic.json'
        if mutation=='collision':target.write_text('PREEXISTING')
        binpath=t/'bin';binpath.mkdir();exe=binpath/'docker';exe.write_text(docker);exe.chmod(0o700)
        env=dict(os.environ,PATH=str(binpath)+':'+os.environ['PATH'],RUNNER_TEMP=str(t),PREVIEW=str(root),
                 NATIVE_PREPARE=str(native).lower(),EXPECT_FLAG=str(int(native and module)),COLLECTOR_RC=str(collector_rc),
                 CLOCKED=str(int(clocked)),SELECT_AT=when)
        clock_command='preflight_command=(python3 -m native_clocked_cli --selection-at "$SELECT_AT" research_preflight)' if clocked else 'preflight_command=(python3 research_preflight.py)'
        proc=subprocess.run(['bash','-c','set -euo pipefail\nrc=0; native_args=(); native_mounts=(); ledger_args=(); focus_args=(); min_transport=0\n'+clock_command+'\n'+body+'\nexit "$rc"'],cwd=t,env=env,text=True,capture_output=True)
        assert proc.returncode==expected_rc,(name,proc.returncode,proc.stderr,proc.stdout)
        if mutation=='collision':assert target.read_text()=='PREEXISTING'
        else:assert target.exists()==expected_public,name
        if expected_public:assert json.loads(target.read_bytes())==diag and target.stat().st_mode&0o077==0
        assert all(digest(f.read_bytes())==h for f,h in hashes.items())
        assert all(x not in proc.stdout+proc.stderr for x in (url,'CONTROLLED PRIVATE ERROR'))
        results.append({'case':name,'clocked':clocked,'collector_rc':collector_rc,'final_rc':proc.returncode,'safe_published':expected_public,'originals_unchanged':True})
a.out.write_text(json.dumps({'authority':'LOCAL_SHELL_FRAGMENT_WITH_ACTUAL_PUBLISHER_AND_CONTROLLED_SOURCE_NOT_HOSTED_PROOF',
  'prospective_state_fingerprint':fingerprint(state),'plan_fingerprint':fingerprint(plan),'selected_task_id':task['task_id'],
  'proposed_workflow_sha256':digest(a.workflow.read_bytes()),'historical_cause_unknown':True,'cases':results,
  'external_reads':0,'paid_calls':0,'commercial_qualification':False,'rental_authorized':False},sort_keys=True,indent=2)+'\n')
print(f'{len(results)}/{len(results)} generic and legacy shell boundary controls pass')
