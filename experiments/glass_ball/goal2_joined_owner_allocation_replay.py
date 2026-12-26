"""Same actual ledger negatives, separately controlled owner-constrained scheduling."""
import json,sys
from goal2_payer_adverse_owner_replay import main as prior
from test_payer_adverse_owner import mixed,obj
from test_payer_adverse import fixed
from test_payer_owner_time import proposal,objective

def main(ledger,scope):
    original=prior(ledger,scope)
    daily=[200]*21;daily[8]=0
    partial=[200]*21;partial[8]=24
    week=[{"start_day":0,"end_day":6,"remaining_minutes":1000},
          {"start_day":7,"end_day":13,"remaining_minutes":0},
          {"start_day":14,"end_day":20,"remaining_minutes":1000}]
    ordinary=[200]*21;ordinary[10]=0
    controls={name:fixed(p,g) for name,p,g in (
        ("zero_day",mixed(),obj(available_minutes_by_day=daily)),
        ("partial_day",mixed(),obj(available_minutes_by_day=partial)),
        ("zero_week",mixed(),obj(weekly_windows=week)),
        ("ordinary_zero_day",proposal(),objective(available_minutes_by_day=ordinary)),
        ("only_pilot_total",mixed(),obj(total_remaining_minutes=363)),
        ("one_extra_contact_total",mixed(),obj(total_remaining_minutes=399)))}
    for name,a in controls.items():
        j=a["joined_threshold_path"]
        assert j["owner_time"]["fits"] and j["owner_capacity_allocation"]["final_envelope_matches_incremental_reservation"]
        assert not j["execution_authorized"] and not j["proof_released"]
        assert a["fits"]==(name not in ("only_pilot_total","one_extra_contact_total"))
    return {"authority":"Actual immutable retained payer negative probes, distinct controlled schedule/owner windows, not observations, commercial proof or global optimality.",
            "ledger_sha256":original["ledger_sha256"],"source_scope_receipt_sha256":original["source_scope_receipt_sha256"],
            "actual_probes":original["actual_probes"],"controlled_schedules":controls,
            "authenticated_qualified_count":0,"selected_plan":None,"execution_authorized":False}
if __name__=="__main__":print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
