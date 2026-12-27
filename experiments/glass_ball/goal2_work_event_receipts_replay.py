"""Paired exact base replay on 3 immutable actual unqualified ledgers and original illustrative E-2 aggregate archive (not actual payments)."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'12ea7259b02303e99f2c07c3955fda701590a957',
        'plan_integration.py':'f4b7cdf70f31555c4f6d91fa77cb4ba5e3adcbee',
        'work_at_risk_timeline.py':'6a06dcec95177b1d70351f11796d7e103be49221'}
PRIOR='1b3e963c201440332297e260d43c4ae78cd75def21679857660b7b882400b66c'
ARCHIVE='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'

def worker(src, archive, ledgers):
    sys.path.insert(0,str(src.resolve()))
    from goal2_complex_terminal_replay import PINS
    from test_work_event_receipts import scoped_case, rows_for
    from test_work_evidence_contract import CID
    from test_plan_integration import invoke
    from brain_handoff import prepare
    from plan_integration import fingerprint, receipt_span_bytes
    from test_standing_cash import schedule
    import test_dated_work_exposure as d
    import qualification
    from unittest.mock import patch
    raw=archive.read_bytes();assert hashlib.sha256(raw).hexdigest()==ARCHIVE
    line=next(i for i,l in enumerate(raw.splitlines(),1) if l.startswith(b'  customer payments            2,500.00'))
    locator=f'lines:{line}-{line}'
    span=receipt_span_bytes(raw,ARCHIVE,locator);assert not span['receipt_authenticated']
    out=[]
    for f in ledgers:
        h=hashlib.sha256(f.read_bytes()).hexdigest();assert h==PINS[f.name]
        original=json.loads(f.read_text());s,packet,p,g=scoped_case()
        claim=original['claims'][CID]
        s['claims']={CID:claim};s['cycles']=[next(x for x in original['cycles'] if x.get('id')==claim['cycle'])]
        _,admission=prepare(s,CID);p['gb2_binding']['local_term_refs']['preproof_work_contract.draft_cost_per_attempt'][0]['source_sha256']=admission['sha256']
        no_run=copy.deepcopy(p);no_run['dated_work_contract']['events']=[]
        unbounded=copy.deepcopy(p);unbounded['preproof_work_contract']=dict(d.TERMS,revision_scope='UNLIMITED',revision_round_limit=None)
        unpaid=copy.deepcopy(p);unpaid['dated_work_contract']['events']=d.ordered([(0,d.action('FIXED_SPEND',amount=57)),
            (1,d.intake('a','buyer-a')),(2,d.action('WORK_SPEND',order_id='a',amount=110)),(37,d.action('CLOSE',order_id='a'))])
        refunded=copy.deepcopy(p);refunded['dated_work_contract']['events']=d.ordered([(0,d.action('FIXED_SPEND',amount=57)),
            (1,d.intake('a','buyer-a')),(2,d.action('WORK_SPEND',order_id='a',amount=110)),(3,d.action('ACCEPT',order_id='a')),
            (3,d.action('CAPTURE',order_id='a',amount=1250,fee=5)),(5,d.action('REFUND',order_id='a',amount=1250))])
        standing=copy.deepcopy(p);standing['standing_cost_contract']=schedule(('owed',29,300))
        cases={'real_unqualified_ledger':(f,p,g),'bounded':(s,p,g),'unpaid':(s,unpaid,g),'refunded_before_payout':(s,refunded,g),
            'no_run':(s,no_run,g),'archived_unbounded':(s,unbounded,g),'standing':(s,standing,dict(g,preproof_cap=600,starting_cash=600))}
        def read(ledger,q,o):
            result=invoke(ledger,[q],o);a=result['proposals'][0];b=a['gb2_binding'];i=result['gb2_integration']
            assert not result['execution_authorized'] and i['selected_plan'] is None and i['authenticated_qualified_count']==0
            assert not any(k in b for k in ('objective_fit_review_request','source_to_local_translation_request','protected_plan_review_request'))
            hold=b.get('work_at_risk_hold',{});c=hold.get('work_evidence_contract') or {}
            m=c.get('work_event_receipt_contract');v=c.get('work_event_receipt_claim_audit')
            base={k:v for k,v in c.items() if k not in ('work_event_receipt_contract','work_event_receipt_claim_audit','fingerprint')}
            return {'binding_status':b['status'],'structural_sha256':fingerprint({k:v for k,v in a.items() if k!='gb2_binding'}),
                'base_hold_sha256':fingerprint({k:v for k,v in hold.items() if k!='work_evidence_contract'}),
                'base_contract_sha256':fingerprint(base),'manifest':m,'claims':v}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as gate:
            results={label:read(*args) for label,args in cases.items()}
            assert results['real_unqualified_ledger']['binding_status']=='PACKET_NOT_CURRENT'
            base=results['bounded']['manifest'];challenges={}
            if base:
                def trial(label,proposal,obj,submission,expected):
                    q=copy.deepcopy(proposal);q['gb2_binding']['work_event_receipt_claims']=submission
                    row=read(s,q,obj);a=row['claims']
                    assert a['status']==expected,(label,a)
                    assert not(a['actual_observations'] or a['receipt_lines_verified'] or a['evidence_verified'] or a['execution_authorized'])
                    challenges[label]={'status':a['status'],'unresolved_requirements':a['unresolved_requirements'],
                        'reason':a.get('reason'),'claims_sha256':a.get('submitted_claims_sha256'),
                        'structural_sha256':row['structural_sha256']}
                good=rows_for(base)
                trial('controlled_disjoint_shape',p,g,good,'CLAIM_RECONCILIATION_ONLY')
                repeated=rows_for(base,digest=ARCHIVE)
                # Replay actual aggregate bytes/line through the disjoint-role
                # boundary. The archive is explicitly illustrative; no transaction.
                for j,r in enumerate(repeated['rows']):
                    r['receipt']['id']=f'aggregate-alias-{j}';r['line_locator']=locator
                trial('actual_illustrative_aggregate_reused_as_events',p,g,repeated,'INVALID_EVENT_RECEIPT_CLAIMS')
                trial('actual_public_excerpt_miscast_as_receipt',p,g,rows_for(base,digest=admission['sha256']),'INVALID_EVENT_RECEIPT_CLAIMS')
                missing=copy.deepcopy(good);missing['rows']=[r for r in missing['rows'] if r['requirement_id']!='event:7:PROCESSOR_FEE']
                trial('omitted_fee',p,g,missing,'INCOMPLETE_CLAIM_SET')
                trial('revised_objective_stale_claim',p,dict(g,target=2501),good,'INVALID_EVENT_RECEIPT_CLAIMS')
                trial('revised_refund_stale_claim',refunded,g,good,'INVALID_EVENT_RECEIPT_CLAIMS')
                missing=rows_for(results['unpaid']['manifest']);missing['rows']=[r for r in missing['rows'] if r['requirement_id']!='event:2:INTAKE_TERMS']
                trial('omitted_unpaid_attempt',unpaid,g,missing,'INCOMPLETE_CLAIM_SET')
            assert not gate.called
        # Compact exact manifest receipts; keep role/amount/date addresses.
        for a in results.values():
            if a['manifest']:
                m=a['manifest'];a['manifest']={k:m[k] for k in ('fingerprint','status','dated_status','open_intakes_at_final',
                    'retained_expense_commitments_at_final','retained_refund_cash_reserve_at_final')}
                a['manifest']['roles']=[{'id':r['id'],'day':r['event_scope']['day'],'payer':r['event_scope']['payer_id'],
                    'order':r['event_scope']['order_id'],'amount':r['amount'],'owner_minutes':r['owner_minutes']} for r in m['requirements']]
        assert hashlib.sha256(f.read_bytes()).hexdigest()==h
        out.append({'ledger_sha256':h,'actual_admission_sha256':admission['sha256'],'cases':results,'challenges':challenges,
                    'qualified':0,'review_reads':0,'selected_plan':None})
    return {'archive_span':span,'ledgers':out}

def main(parent,archive,ledgers):
    from goal2_work_deadline_proof_replay import blob
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    assert hashlib.sha256((parent/'goal2_work_evidence_replay_receipt.json').read_bytes()).hexdigest()==PRIOR
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),
                *map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    assert before['archive_span']==after['archive_span']
    for b,a in zip(before['ledgers'],after['ledgers']):
        assert b['ledger_sha256']==a['ledger_sha256'] and b['actual_admission_sha256']==a['actual_admission_sha256']
        for label,n in a['cases'].items():
            old=b['cases'][label]
            assert {k:v for k,v in n.items() if k not in ('manifest','claims')}=={k:v for k,v in old.items() if k not in ('manifest','claims')},label
            assert old['manifest'] is None and old['claims'] is None
            if label=='real_unqualified_ledger':assert n==old
            else:
                assert n['manifest'] and n['claims']['status']=='NO_EVENT_RECEIPT_CLAIMS_SUBMITTED'
                assert not n['claims']['execution_authorized']
        assert a['cases']['no_run']['manifest']['status']=='NO_DECLARED_EVENTS'
        assert a['cases']['archived_unbounded']['manifest']['status']=='NO_AUDITED_EVENT_BASIS'
        assert 'overlapping receipt content lines' in a['challenges']['actual_illustrative_aggregate_reused_as_events']['reason']
        assert 'retained public excerpt' in a['challenges']['actual_public_excerpt_miscast_as_receipt']['reason']
        assert len(a['challenges'])==7
    return {'protocol':'goal2_work_event_receipts_replay_v1','classification':__doc__,'parent_blobs':PARENT,
            'result_blobs':{n:blob(here/n) for n in (*PARENT,'work_event_receipts.py')},
            'retained_prior_receipt_sha256':PRIOR,'paired_cases':21,'new_claim_challenges':21,
            'before':before,'after':after}

if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('--archive',type=Path,required=True);p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
