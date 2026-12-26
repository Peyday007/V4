"""Replay retained actual controls and controlled dated contact-window counterexamples."""
import hashlib,json,sys
from pathlib import Path
from goal2_acquisition_lineage_replay import main as previous
from test_acquisition_dated_pool import dated,fixture,recover,ref,ACTUAL_AGGREGATE

def main(paid,native,current_native):
    prior=Path(__file__).with_name('goal2_acquisition_lineage_replay_receipt.json')
    old=json.loads(prior.read_bytes());now=previous(paid,native,current_native)
    for key in ('actual_aggregate_sha256','current_native_controls','prior_payer_negative_controls','actual_qualified_count','selected_plan','execution_authorized'):
        assert old[key]==now[key],key
    cases=[]
    for fit in (False,True):
        f=fixture(fit=fit)
        doc,src,raw=dated(f,[(0,0)]*8)
        x=recover(f,doc,src,raw)
        d=x['dated_availability']
        assert x['remaining_horizon']['minimum_contact_shortfall']==0 and d['minimum_contact_window']['shortfall']==4
        assert d['lineage']['matched_count']==8 and not d['execution_authorized']
        cases.append(dict(fit=fit,case='controlled_count_sufficient_but_dated_shortfall',result=d))
        doc,src,raw=dated(f,[(0,1)]*4+[(0,0)]*4)
        d=recover(f,doc,src,raw)['dated_availability']
        assert d['minimum_contact_window']['matched_contacts']==8 and not d['dated_availability_verified']
        cases.append(dict(fit=fit,case='controlled_earliest_expiry_preserves_feasible_assignment',result=d))
        source=ref(src['id'],ACTUAL_AGGREGATE)
        for r in doc['occurrence_receipts']+doc['availability_receipts']:r['receipt']=source
        d=recover(f,doc,source,ACTUAL_AGGREGATE)['dated_availability']
        assert d['lineage']['matched_count']==0 and not d['dated_availability_verified']
        cases.append(dict(fit=fit,case='actual_aggregate_misused_as_dated_identity_receipts',result=d))
    return dict(protocol='gb1_acquisition_dated_replay_v1',classification='Retained actual unqualified ledgers and historical aggregate; all prospective individual IDs and availability windows are controlled fixtures, not actual buyers, forecast or authorization.',
                prior_receipt_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),
                actual_aggregate_sha256=now['actual_aggregate_sha256'],
                actual_paid_dossier_count=now['actual_paid_dossier_count'],actual_native_dossier_count=now['actual_native_dossier_count'],
                current_native_controls=now['current_native_controls'],prior_payer_negative_controls=now['prior_payer_negative_controls'],
                actual_qualified_count=0,selected_plan=None,execution_authorized=False,cases=cases)
if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
