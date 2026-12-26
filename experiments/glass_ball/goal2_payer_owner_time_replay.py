"""Actual retained payer-role negatives plus separately labelled owner-time controls."""
import json, sys
from goal2_payer_fixed_pilot_replay import main as prior
from test_payer_owner_time import proposal, objective, fixed, DIRECT, BORNE, ADVANCE

def main(ledger, scope):
    real=prior(ledger,scope)
    controls={}
    for route in (DIRECT,BORNE,ADVANCE):
        a=fixed(proposal(route),objective())
        assert a['owner_time']['fits'] and not a['stop_go']['execution_authorized']
        controls[route]=a
    daily=[200]*21;daily[5]=59
    failures={name:fixed(proposal(),objective(**kw)) for name,kw in
              [('daily',{'available_minutes_by_day':daily}),('total',{'total_remaining_minutes':232}),
               ('scale_total',{'total_remaining_minutes':233}),
               ('weekly',{'weekly_windows':[{'start_day':0,'end_day':6,'remaining_minutes':232},
                  {'start_day':7,'end_day':13,'remaining_minutes':1000},{'start_day':14,'end_day':20,'remaining_minutes':1000}]})]}
    assert all(not a['fits'] and not a['stop_go']['execution_authorized'] for a in failures.values())
    return {'authority':'Actual unqualified payer dossier probes; owner workload is an explicitly controlled hypothetical, not a work or outcome receipt',
            'ledger_sha256':real['ledger_sha256'],'source_scope_receipt_sha256':real['source_scope_receipt_sha256'],
            'actual_probes':real['actual_probes'],'controlled_owner_routes':controls,'controlled_owner_failures':failures,
            'authenticated_qualified_count':0,'selected_plan':None,'execution_authorized':False}
if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
