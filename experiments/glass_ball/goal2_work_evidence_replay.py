"""Paired real ledger negatives and retained actual excerpt copied into controlled candidate context; no real qualified plan."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'12ea7259b02303e99f2c07c3955fda701590a957',
        'plan_integration.py':'2e26e71bab152c12e1db3834be9dc4556bbdc159',
        'work_at_risk_timeline.py':'6a06dcec95177b1d70351f11796d7e103be49221'}
PRIOR='5160f85685130dbc11b5c2c86e7e51ecc87ed810f5bad221dc7bfbd61751dd56'

def worker(src,ledgers):
    sys.path.insert(0,str(src.resolve()))
    from goal2_complex_terminal_replay import PINS
    from test_work_evidence_contract import case,CID
    from test_plan_integration import invoke
    from brain_handoff import prepare
    from plan_integration import fingerprint
    import qualification
    from unittest.mock import patch
    out=[]
    t='preproof_work_contract.draft_cost_per_attempt'
    for f in ledgers:
        h=hashlib.sha256(f.read_bytes()).hexdigest();assert h==PINS[f.name]
        original=json.loads(f.read_text())
        s,packet,p,g=case();claim=original['claims'][CID]
        s['claims']={CID:claim};s['cycles']=[next(x for x in original['cycles'] if x.get('id')==claim['cycle'])]
        _,m=prepare(s,CID);p['gb2_binding']['local_term_refs'][t][0]['source_sha256']=m['sha256']
        stale=copy.deepcopy(p);stale['gb2_binding']['local_term_refs'][t][0]['source_sha256']='0'*64
        wrong=copy.deepcopy(p);wrong['gb2_binding']['local_term_refs'][t][0]['scope']['buyer']='other'
        extra=copy.deepcopy(p);extra['setup_cost']=0;extra['gb2_binding']['local_term_refs']['setup_cost']=extra['gb2_binding']['local_term_refs'].pop(t)
        changed=copy.deepcopy(p);changed['dated_work_contract']['events'][2]['owner_minutes']=1
        cases={'real_ledger':(f,p,g),'actual_excerpt_controlled_packet':(s,p,g),'stale_digest':(s,stale,g),
               'wrong_buyer':(s,wrong,g),'unmodeled_cost':(s,extra,g),'revised_objective':(s,p,dict(g,target=2501)),
               'revised_dated_event':(s,changed,g)}
        results={}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as gate:
            for label,(ledger,q,o) in cases.items():
                r=invoke(ledger,[q],o);a=r['proposals'][0];b=a['gb2_binding'];i=r['gb2_integration']
                assert not r['execution_authorized'] and i['selected_plan'] is None and i['authenticated_qualified_count']==0
                assert not any(k in b for k in ('objective_fit_review_request','source_to_local_translation_request','protected_plan_review_request'))
                hold=b.get('work_at_risk_hold',{});c=hold.get('work_evidence_contract')
                row={'binding_status':b['status'],'hold_without_new_contract_sha256':fingerprint({k:v for k,v in hold.items() if k!='work_evidence_contract'}),
                     'structural_sha256':fingerprint({k:v for k,v in a.items() if k!='gb2_binding'}),
                     'contract':None}
                if c:
                    assert not(c['evidence_verified'] or c['independent_lineage_verified'] or c['execution_authorized'])
                    row['contract']={k:c[k] for k in ('fingerprint','reference_status','local_reference_errors','objective_proposal_fingerprint',
                                     'candidate_packet_fingerprint','ledger_sha256','conditional_operating_plan_sha256','cash_allocation_status')}
                    row['contract']['retained_source_ids']=sorted(c['retained_source_context'])
                if label=='real_ledger':
                    assert b['status']=='PACKET_NOT_CURRENT' and not i['review_packets'] and c is None
                results[label]=row
            assert not gate.called
        assert hashlib.sha256(f.read_bytes()).hexdigest()==h
        out.append({'ledger_sha256':h,'actual_admission_sha256':m['sha256'],'cases':results,
                    'qualified':0,'review_reads':0,'selected_plan':None})
    return out

def main(parent,ledgers):
    from goal2_work_deadline_proof_replay import blob
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    assert hashlib.sha256((parent/'goal2_work_operating_replay_receipt.json').read_bytes()).hexdigest()==PRIOR
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),
                *map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    for b,a in zip(before,after):
        assert b['ledger_sha256']==a['ledger_sha256'] and b['actual_admission_sha256']==a['actual_admission_sha256']
        for label,new in a['cases'].items():
            old=b['cases'][label]
            assert {k:v for k,v in new.items() if k!='contract'}=={k:v for k,v in old.items() if k!='contract'}
            assert old['contract'] is None
            if label=='real_ledger':assert new==old;continue
            c=new['contract'];assert c
            assert c['reference_status']==('INVALID_LOCAL_TERM_REFERENCES' if label in ('stale_digest','wrong_buyer','unmodeled_cost') else 'RETAINED_CONTEXT_ONLY')
        baseline=a['cases']['actual_excerpt_controlled_packet']['contract']['fingerprint']
        assert all(a['cases'][k]['contract']['fingerprint']!=baseline for k in ('revised_objective','revised_dated_event','stale_digest'))
    return {'protocol':'goal2_work_evidence_replay_v1','classification':__doc__,'parent_blobs':PARENT,
            'result_blobs':{n:blob(here/n) for n in PARENT},'retained_prior_receipt_sha256':PRIOR,
            'replayed_cases':21,'before':before,'after':after}

if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),list(map(Path,sys.argv[3:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.ledgers),indent=2,sort_keys=True))
