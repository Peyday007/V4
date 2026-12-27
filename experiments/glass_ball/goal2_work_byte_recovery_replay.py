"""Paired real immutable negative ledgers and exact illustrative archive bytes, not actual event evidence."""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'plan_integration.py':'235f0fc1f09fae3896ec1f211d458aad84343899',
        'work_event_receipts.py':'6a9c496b7f8353be009d22ada45a2da98334bd8c',
        'runtime.py':'95e70526d2912414fc257dc5e81425688e922dc8'}
PRIOR='6ce73f592ce8f07cf41ef1687811bb69e47b4be315bf93fbae13d0e8842f3b73'
ARCHIVE='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'

def worker(src,archive,ledgers):
    sys.path.insert(0,str(src.resolve()))
    from goal2_complex_terminal_replay import PINS
    from test_work_event_byte_recovery import run,manifest
    from test_work_event_receipts import scoped_case,get,rows_for
    from test_work_evidence_contract import CID
    from brain_handoff import prepare
    from plan_integration import fingerprint
    raw=archive.read_bytes();assert hashlib.sha256(raw).hexdigest()==ARCHIVE
    nonblank=[i for i,l in enumerate(raw.split(b'\n'),1) if l.strip()]
    doc={'id':'controlled-document','sha256':ARCHIVE,'data_base64':base64.b64encode(raw).decode()}
    out=[]
    for f in ledgers:
        h=hashlib.sha256(f.read_bytes()).hexdigest();assert h==PINS[f.name]
        original=json.loads(f.read_text());s,_,p,g=scoped_case()
        claim=original['claims'][CID]
        s['claims']={CID:claim};s['cycles']=[next(x for x in original['cycles'] if x.get('id')==claim['cycle'])]
        body,a=prepare(s,CID);p['gb2_binding']['local_term_refs']['preproof_work_contract.draft_cost_per_attempt'][0]['source_sha256']=a['sha256']
        m=get(s,p,g);c=rows_for(m,digest=ARCHIVE)
        assert len(nonblank)>=len(c['rows'])
        for r,i in zip(c['rows'],nonblank):r['line_locator']=f'lines:{i}-{i}'
        partial=copy.deepcopy(c);partial['rows']=[r for r in partial['rows'] if r['requirement_id']!='event:7:PROCESSOR_FEE']
        outside=copy.deepcopy(c);outside['rows'][0]['line_locator']='lines:9999-9999'
        excerpt=rows_for(m,digest=a['sha256'])
        conflict=manifest(c,[doc]);conflict['routes'][0]['submitted_claims_sha256']='0'*64
        cases={
            'real_ledger':(f,c,manifest(c,[doc]),g),
            'actual_illustrative_archive_exact_bytes':(s,c,manifest(c,[doc]),g),
            'corrupt_bytes':(s,c,manifest(c,[dict(doc,data_base64=base64.b64encode(raw+b'x').decode())]),g),
            'missing_bytes':(s,c,manifest(c,[]),g),
            'omitted_fee':(s,partial,manifest(partial,[doc]),g),
            'out_of_range':(s,outside,manifest(outside,[doc]),g),
            'stale_claim_address':(s,c,conflict,g),
            'revised_objective':(s,c,manifest(c,[doc]),dict(g,target=2501)),
            'retained_source_miscast':(s,excerpt,manifest(excerpt,[dict(id='controlled-document',sha256=a['sha256'],data_base64=base64.b64encode(body.encode()).decode())]),g),
        }
        rows={}
        for label,(ledger,claims,recovery,goal) in cases.items():
            q=copy.deepcopy(p);q['gb2_binding']['work_event_receipt_claims']=claims
            r=run(ledger,q,goal,recovery);item=r['proposals'][0];link=item['gb2_binding'];i=r['gb2_integration']
            hold=link.get('work_at_risk_hold',{});binding=hold.get('work_event_receipt_byte_binding')
            assert not any(k in link for k in ('objective_fit_review_request','source_to_local_translation_request','protected_plan_review_request'))
            if binding:
                assert not any(binding[k] for k in ('evidence_verified','receipt_authenticated','semantic_scope_verified','independent_lineage_verified','execution_authorized','actual_observations'))
            rows[label]={'binding_status':link['status'],
                'structural_sha256':fingerprint({k:v for k,v in item.items() if k!='gb2_binding'}),
                'old_hold_sha256':fingerprint({k:v for k,v in hold.items() if k!='work_event_receipt_byte_binding'}),
                'claim_status':hold.get('work_evidence_contract',{}).get('work_event_receipt_claim_audit',{}).get('status'),
                'byte_binding':binding,'recovery_set':i.get('work_event_receipt_recovery_set'),
                'qualified':i['authenticated_qualified_count'],'selected_plan':i['selected_plan'],'execution_authorized':r['execution_authorized']}
        assert hashlib.sha256(f.read_bytes()).hexdigest()==h
        out.append({'ledger_sha256':h,'admitted_public_source_sha256':a['sha256'],'cases':rows})
    return out

def main(parent,archive,ledgers):
    from goal2_work_deadline_proof_replay import blob
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT, {n:blob(parent/n) for n in PARENT}
    assert hashlib.sha256((parent/'goal2_work_event_receipts_replay_receipt.json').read_bytes()).hexdigest()==PRIOR
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),*map(str,ledgers)],
                        check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    for old,new in zip(before,after):
        assert old['ledger_sha256']==new['ledger_sha256'] and old['admitted_public_source_sha256']==new['admitted_public_source_sha256']
        for label,a in new['cases'].items():
            b=old['cases'][label]
            assert b['byte_binding'] is None and b['recovery_set'] is None
            assert {k:v for k,v in a.items() if k not in ('byte_binding','recovery_set')}=={k:v for k,v in b.items() if k not in ('byte_binding','recovery_set')},label
        rows=new['cases'];b=rows['actual_illustrative_archive_exact_bytes']['byte_binding']
        assert b['status']=='ALL_CLAIMED_EVENT_BYTES_AND_SPANS_MATCH_ONLY'
        assert b['matched_count']==1 and all(x['status']=='SPAN_MATCH_ONLY' for x in b['receipts'][0]['claim_spans'])
        assert rows['corrupt_bytes']['byte_binding']['receipts'][0]['status']=='RECEIPT_DIGEST_MISMATCH'
        assert rows['missing_bytes']['byte_binding']['missing_count']==1
        assert rows['omitted_fee']['byte_binding']['status']=='HOLD_INCOMPLETE_EVENT_CLAIMS_BYTES_MATCH_ONLY'
        assert rows['out_of_range']['byte_binding']['receipts'][0]['status']=='CLAIM_SPAN_UNRESOLVED'
        for label in ('real_ledger','stale_claim_address','revised_objective','retained_source_miscast'):
            assert rows[label]['recovery_set']['status']=='HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET',label
        assert rows['real_ledger']['binding_status']=='PACKET_NOT_CURRENT'
        assert rows['retained_source_miscast']['claim_status']=='INVALID_EVENT_RECEIPT_CLAIMS'
    # Retain deterministic fingerprints of every detailed receipt and exact
    # dispositions; avoid storing repeated large line maps from identical archive.
    for ledger in after:
        for item in ledger['cases'].values():
            b=item['byte_binding']
            if not b:continue
            item['byte_binding_sha256']=hashlib.sha256(json.dumps(b,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            item['byte_binding']={**{k:v for k,v in b.items() if k!='receipts'},'receipts':[
                {**{k:v for k,v in d.items() if k!='claim_spans'},'claim_span_count':len(d['claim_spans']),
                 'span_statuses':sorted({r['status'] for r in d['claim_spans']}),
                 'span_map_sha256':hashlib.sha256(json.dumps(d['claim_spans'],sort_keys=True,separators=(',',':')).encode()).hexdigest()}
                for d in b.get('receipts',[])]}
    return {'protocol':'goal2_work_event_recovery_replay_v1','classification':__doc__,
            'parent_blobs':PARENT,'result_blobs':{n:blob(here/n) for n in PARENT},
            'retained_prior_receipt_sha256':PRIOR,'actual_illustrative_archive_sha256':ARCHIVE,
            'paired_cases':27,'real_ledger_count':3,'before':before,'after':after}

if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('--archive',type=Path,required=True);p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
