"""Actual source-negative replay and separately controlled joint cash/labor envelopes."""
import json,sys
from pathlib import Path
from goal2_payer_fixed_pilot_replay import main as prior
from plan_integration import FRAME_FIELDS
from test_payer_adverse_owner import mixed,obj,adverse,ADVANCE,DIRECT,BORNE,fixed
from test_plan_integration import invoke

def main(ledger,scope):
    real=prior(ledger,scope);state=json.loads(Path(ledger).read_bytes())
    probes=real["actual_probes"];proposals=[]
    for row in probes:
        d=state["investigations"]["dossiers"][row["candidate"]][-1]
        p=mixed(DIRECT,price=None,cost_per_sale=None)
        for k,f in FRAME_FIELDS.items():p[k]=d["frame"][f]
        p["payer_route_contract"]["vendor_amount_per_sale"]=row["declared_vendor_amount_diagnostic_only"]
        p["gb2_binding"]={"candidate":row["candidate"],"packet_fingerprint":row["dossier_fingerprint"],
                          "transaction_unit":(d.get("model") or {}).get("unit") or "unknown"}
        proposals.append(p)
    ret=invoke(Path(ledger),proposals,obj())
    actual=[]
    for row,a in zip(probes,ret["proposals"]):
        assert a["verdict"]=="MISSING_INPUTS" and a["gb2_binding"]["status"]=="PACKET_NOT_CURRENT"
        assert not a["execution_authorized"]
        actual.append({"candidate":row["candidate"],"dossier_fingerprint":row["dossier_fingerprint"],
                       "source_scope":row["source_scope"],"missing":a["missing"],"binding":a["gb2_binding"],"verdict":a["verdict"],
                       "owner_and_adverse_terms_controlled_not_sourced":True})
    controls={route:fixed(mixed(route),obj()) for route in (DIRECT,BORNE,ADVANCE)}
    assert controls[ADVANCE]["owner_time"]["total_minutes"]==363
    assert controls[ADVANCE]["joined_threshold_path"]["owner_time"]["total_minutes"]==723
    daily=[200]*21;daily[5]=189
    bad={name:fixed(p,g) for name,p,g in (
         ("daily",mixed(),obj(available_minutes_by_day=daily)),
         ("total",mixed(),obj(total_remaining_minutes=362)),
         ("weekly",mixed(),obj(weekly_windows=[{"start_day":0,"end_day":6,"remaining_minutes":362},
           {"start_day":7,"end_day":13,"remaining_minutes":1000},{"start_day":14,"end_day":20,"remaining_minutes":1000}])),
         ("joined_total",mixed(),obj(total_remaining_minutes=363)),
         ("late_rejection",mixed(payer_adverse_contract=adverse(rejection_resolution_days_after_acceptance_due=22)),obj()))}
    assert all(not v["fits"] and not v["stop_go"]["execution_authorized"] for v in bad.values())
    assert ret["gb2_integration"]["authenticated_qualified_count"]==0 and ret["gb2_integration"]["selected_plan"] is None
    return {"authority":"Actual retained source negative probes plus controlled mutually exclusive owner-work and cash exposure. No actual labor, adverse observations or business authority.",
            "ledger_sha256":real["ledger_sha256"],"source_scope_receipt_sha256":real["source_scope_receipt_sha256"],"actual_probes":actual,
            "controlled_routes":controls,"controlled_failures":bad,"authenticated_qualified_count":0,"selected_plan":None,"execution_authorized":False}
if __name__=="__main__":print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
