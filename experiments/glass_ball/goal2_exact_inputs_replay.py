"""Replay actual immutable unqualified ledger holds + controlled raw input aliases.

Parent proof pinned; ordinary valid inputs are compared to prior exact result
receipts instead of rerunning an unchanged parent suite. No real review calls.
"""
import argparse, hashlib, json, subprocess, sys, tempfile
from pathlib import Path
from goal2_complex_terminal_replay import blob
PARENT={'runtime.py':'fdabe4b5beba999253fc2b0c267a9d36db9ff35e',
        'plan_integration.py':'308feedaf9960ee4338b3d2b3dde8b0b344dca5c',
        'whole_plan_originals.py':'6b894a58d90ca2845ecd755d4a9dbbb46805f0ba'}
PRIOR_RECEIPT='0aa73ca696e08ac078537311b012c5a78677fa00bef219a174c2c797910f637b'
D9='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
def sha(raw):return hashlib.sha256(raw).hexdigest()

def worker(source,ledgers,patched):
    sys.path.insert(0,str(source.resolve()))
    from test_whole_plan_originals import fixture
    from test_gb1_exact_inputs import changed_input,duplicate,float_alias,raw_original_alias
    from test_whole_plan_recovery import case
    from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
    import plan_integration as p
    f,run,m,o,q,response,claim,rec=fixture()
    opts=dict(whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)
    good=run(m,**opts);assert good['whole_review_original_binding']['all_original_bytes_match']
    rows=[]
    for label,name,mutate,original in [('goal_duplicate_target','goal.json',duplicate('target',1),f[2]),
        ('proposal_duplicate_price','proposal.json',duplicate('price',1),[f[1]]),
        ('proposal_precision_alias','proposal.json',float_alias,[f[1]]),
        ('goal_duplicate_deadline','goal.json',duplicate('deadline_days',1),f[2])]:
        raw=mutate(json.dumps(original));r=dict(case=label,raw_sha256=sha(raw.encode()),
            default_decode_equals_clean=json.loads(raw)==original)
        assert r['default_decode_equals_clean']
        try:
            out=changed_input(run,m,name,mutate,**opts)
            assert not patched and out==good
            r.update(accepted=True,current_request_sha256=out['whole_review_request']['fingerprint'],
                     complete_current_result_sha256=p.fingerprint(out['current_result']),
                     controlled_original_bytes_matched=out['whole_review_original_binding']['all_original_bytes_match'],
                     commercial_authority=False)
        except ValueError as exc:
            assert patched and str(exc).startswith('invalid or ambiguous GB1')
            r.update(accepted=False,error=str(exc),commercial_authority=False)
        rows.append(r)
    bound=raw_original_alias(f,run,m,o,q,response,rec)
    task=next(x for x in bound['receipts'] if x['id']=='whole-task')
    assert task['exact_bytes_match'] and task['content_matches_current_document'] is (not patched)
    assert bound['all_original_bytes_match'] is (not patched) and bound['execution_authorized'] is False
    result=dict(controlled_current_snapshot=p.fingerprint(o),controlled_complete_envelope=p.fingerprint(good),
        controlled_original_count=good['whole_review_original_binding']['matched_count'],raw_aliases=rows,
        rehashed_task_precision_alias=dict(raw_sha256=task['sha256'],exact_bytes_match=task['exact_bytes_match'],
            content_matches_current_document=task['content_matches_current_document'],status=bound['status'],execution_authorized=False),actual=[])
    d9=next(path for path in ledgers if sha(path.read_bytes())==D9)
    raw=d9.read_bytes();pos=raw.index(b'{')+1;mutated=raw[:pos]+b'"claims":{},'+raw[pos:]
    assert json.loads(mutated)==json.loads(raw)
    with tempfile.TemporaryDirectory() as d:
        bad=Path(d)/'mutated.json';bad.write_bytes(mutated)
        r=dict(immutable_ledger_sha256=D9,controlled_mutation_sha256=sha(mutated),default_decode_equals_clean=True)
        try:
            out=run(m,bad,whole_request=True);assert not patched and out['whole_review_request'] is None
            i=out['current_result']['gb2_integration'];assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None
            r.update(accepted=True,qualified=0,execution_authorized=False)
        except ValueError as exc:
            assert patched and str(exc)=='invalid or ambiguous GB1 ledger JSON'
            r.update(accepted=False,error=str(exc),execution_authorized=False)
        result['actual_duplicate_member_negative']=r
    if patched:
        for path in ledgers:
            digest=sha(path.read_bytes())
            neg=run(m,path,whole_request=True);i=neg['current_result']['gb2_integration']
            assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not neg['execution_authorized']
            assert neg['whole_review_request'] is None
            result['actual'].append(dict(ledger_sha256=digest,current_result_sha256=p.fingerprint(neg['current_result']),
                qualified=0,selected=None,whole_review_request=None,execution_authorized=False))
        neg,man=case(f,ACTUAL_AGGREGATE,all_receipts=True);a=neg(man,whole_request=True)
        assert a['whole_review_request'] is None
        result['actual_aggregate_sha256']=p.fingerprint(a['current_result'])
    return result

def main(parent,ledgers):
    assert all(blob(parent/name)==h for name,h in PARENT.items())
    receipt=parent/'goal2_whole_originals_replay_receipt.json';assert sha(receipt.read_bytes())==PRIOR_RECEIPT
    prior=json.loads(receipt.read_text())['after'];here=Path(__file__).resolve().parent
    def run(src,changed):return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(changed),str(src),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent,0),run(here,1)
    for k in ['controlled_current_snapshot','controlled_complete_envelope','controlled_original_count']:assert before[k]==after[k]
    for k in ['controlled_current_snapshot','actual','actual_aggregate_sha256']:assert prior[k]==after[k],k
    return dict(protocol='goal2_exact_input_alias_replay_v1',classification='Controlled ambiguous input mutations and same-decoded original task are negative diagnostics. Immutable real historical unqualified ledgers and actual aggregate retain exact prior result hashes, no independent qualification or authority. Prospective Run23 reconstruction is not a live admitted ledger.',parent=PARENT,prior_receipt_sha256=PRIOR_RECEIPT,before=before,after=after)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',type=int,choices=(0,1));p.add_argument('source',type=Path);p.add_argument('ledgers',type=Path,nargs='+');a=p.parse_args()
    print(json.dumps(worker(a.source,a.ledgers,bool(a.worker)) if a.worker is not None else main(a.source,a.ledgers),sort_keys=True,indent=2))
