"""Paired exact-recovered cohort diagnostic; no new source or commercial authority."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from goal2_complex_terminal_replay import blob

PARENT={'acquisition_cohort.py':'f564886c64cbcd6d77b26a6daf380607e53097a1',
        'plan_integration.py':'c00f760d081fe48f7cb5613c726558a68bb77826'}
PRIOR='7e2b4b8f8b7a8ca7041fcfe0bd110ebab7d8f8096bcd6d8b0309a00bcc332a30'
def sha(b):return hashlib.sha256(b).hexdigest()

def worker(source):
    sys.path.insert(0,str(source.resolve()))
    from test_acquisition_cohort_bytes import fixture,export,ACTUAL_AGGREGATE
    from acquisition_cohort import audit_recovered
    f=fixture(); req=f[4]['current_request']; k=f[5]; descriptor=req['review_response_schema']['checks'][k]
    raw=json.dumps(export(f[4],k),sort_keys=True).encode()
    bad=b'{"cohort_id":"conflicting",'+raw[1:]
    shadow=raw[:-1]+b',"protocol":"unrelated"}'
    unrelated=b'{"protocol":"unrelated","bad":1,"bad":2}'
    def audit(receipts):
        originals={(str(i),sha(b)):b for i,b in enumerate(receipts)}
        refs=[dict(kind='external_receipt',id=a[0],sha256=a[1]) for a in originals]
        checks={k:dict(descriptor=descriptor,claimed_status='SUPPORTED',support_evidence=refs)}
        for term in descriptor['cohort_term_names']:
            checks['local:'+term]=dict(claimed_status='SUPPORTED',support_evidence=refs)
        x=audit_recovered({'checks':checks},originals,set(originals),None)
        assert x['evidence_verified'] is False and x['execution_authorized'] is False
        return dict(status=x['status'],receipt_sha256=[sha(b) for b in receipts],
            output_sha256=sha(json.dumps(x,sort_keys=True,allow_nan=False).encode()),
            invalid_typed_receipt_sha256=x.get('invalid_typed_receipt_sha256',[]),
            counts=x.get('counts'),execution_authorized=False)
    return {label:audit(receipts) for label,receipts in [('clean',[raw]),('actual_aggregate_only',[ACTUAL_AGGREGATE]),
        ('valid_and_actual_aggregate_and_unrelated_invalid',[raw,ACTUAL_AGGREGATE,unrelated]),
        ('duplicate_cohort_id',[raw,bad]),('shadowed_typed_protocol',[raw,shadow]),('malformed_typed_alone',[bad])]}

def main(parent,ledgers):
    assert all(blob(parent/name)==v for name,v in PARENT.items())
    receipt=parent/'goal2_exact_inputs_replay_receipt.json';assert sha(receipt.read_bytes())==PRIOR
    prior=json.loads(receipt.read_text())['after'];here=Path(__file__).resolve().parent
    def run(src):return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    for k in ('clean','actual_aggregate_only','valid_and_actual_aggregate_and_unrelated_invalid'):assert before[k]==after[k],k
    for k in ('duplicate_cohort_id','shadowed_typed_protocol'):
        assert before[k]['status']=='POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY' and before[k]['counts']['eligible']==4
        assert after[k]['status']=='HOLD_INVALID_MATCHED_COHORT' and after[k]['counts'] is None
        assert after[k]['invalid_typed_receipt_sha256']==[after[k]['receipt_sha256'][1]]
    assert before['malformed_typed_alone']['status']=='HOLD_NO_MATCHED_TYPED_COHORT'
    assert after['malformed_typed_alone']['status']=='HOLD_INVALID_MATCHED_COHORT'
    current=json.loads(subprocess.run([sys.executable,str(here/'goal2_exact_inputs_replay.py'),'--worker','1',str(here),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    assert current==prior,'previous exact input replay changed'
    return dict(protocol='goal2_exact_cohort_ambiguity_replay_v1',classification='Controlled cohort ambiguity diagnostics; actual Instantly aggregate only is genuine unqualified observation. Previous actual/replayed/prospective ledger and controlled exact input proof compared unchanged; Run23 prospective reconstruction is not a live ledger.',parent=PARENT,prior_receipt_sha256=PRIOR,before=before,after=after,previous_exact_inputs_after_sha256=sha(json.dumps(current,sort_keys=True).encode()),actual_ledgers=current['actual'],actual_aggregate_sha256=current['actual_aggregate_sha256'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('source',type=Path);p.add_argument('ledgers',type=Path,nargs='*');a=p.parse_args()
    print(json.dumps(worker(a.source) if a.worker else main(a.source,a.ledgers),sort_keys=True,indent=2))
