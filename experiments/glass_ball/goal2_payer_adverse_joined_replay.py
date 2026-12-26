"""Exact retained payer negative dossiers with new liability declarations, separate controls."""
import json,sys
from pathlib import Path
from goal2_payer_fixed_pilot_replay import main as prior
from plan_integration import FRAME_FIELDS
from test_payer_adverse import q,o,adverse,ADVANCE,DIRECT,BORNE,fixed
from test_plan_integration import invoke

def main(ledger,scope):
    real=prior(ledger,scope);state=json.loads(Path(ledger).read_bytes())
    probes=real["actual_probes"];proposals=[]
    for row in probes:
        d=state["investigations"]["dossiers"][row["candidate"]][-1]
        p=q(DIRECT,price=None,cost_per_sale=None)
        for k,f in FRAME_FIELDS.items():p[k]=d["frame"][f]
        p["payer_route_contract"]["vendor_amount_per_sale"]=row["declared_vendor_amount_diagnostic_only"]
        # The risk cost limits are controlled input only, not from these sources.
        p["gb2_binding"]={"candidate":row["candidate"],"packet_fingerprint":row["dossier_fingerprint"],
                          "transaction_unit":(d.get("model") or {}).get("unit") or "unknown"}
        proposals.append(p)
    ret=invoke(Path(ledger),proposals,o())
    for a in ret["proposals"]:
        assert a["verdict"]=="MISSING_INPUTS" and a["gb2_binding"]["status"]=="PACKET_NOT_CURRENT"
        assert not a["execution_authorized"]
    actual=[{"candidate":row["candidate"],"dossier_fingerprint":row["dossier_fingerprint"],"verdict":a["verdict"],
             "missing":a["missing"],"binding":a["gb2_binding"],"adverse_terms_controlled_not_sourced":True}
            for row,a in zip(probes,ret["proposals"])]
    controls={route:fixed(q(route),o()) for route in (DIRECT,BORNE,ADVANCE)}
    bad={name:fixed(p,g) for name,p,g in (
         ("cash",q(),o(starting_cash="332.49")),("preproof",q(),o(preproof_cap="332.49")),
         ("late_refund",q(payer_adverse_contract=adverse(refund_due_days_after_late_fee_clearance=3)),o()),
         ("late_rejection",q(payer_adverse_contract=adverse(rejection_resolution_days_after_acceptance_due=7)),o()))}
    assert all(v["adverse_liability_audit"]["pilot_exposure_fits"] and v["joined_threshold_path"] is not None for v in controls.values())
    assert controls[ADVANCE]["fits"] and controls[DIRECT]["fits"] and not controls[BORNE]["fits"]
    longer=fixed(q(payer_adverse_contract=adverse(refund_due_days_after_late_fee_clearance=2)),o())
    joined=longer["joined_threshold_path"];assert joined and joined["scale_contact_schedule"]
    assert all(not row["if_adverse_observed"]["new_commitments_authorized"] and row["reconciliation_day"]>=row["adverse_fee_refund_due_day"] for row in joined["scale_contact_schedule"])
    controls["LONGER_REFUND_TAIL"]=longer
    assert all(not v["adverse_liability_audit"]["pilot_exposure_fits"] and not v["stop_go"]["execution_authorized"] for v in bad.values())
    assert ret["gb2_integration"]["authenticated_qualified_count"]==0 and ret["gb2_integration"]["selected_plan"] is None
    return {"authority":"Actual retained source negative probes with expressly controlled liability assumptions; separate controlled cash endpoints, no actual rejection/refund observation or transaction",
            "ledger_sha256":real["ledger_sha256"],"source_scope_receipt_sha256":real["source_scope_receipt_sha256"],"actual_probes":actual,
            "controlled_routes":controls,"controlled_failures":bad,"authenticated_qualified_count":0,"selected_plan":None,"execution_authorized":False}
if __name__=="__main__":print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
