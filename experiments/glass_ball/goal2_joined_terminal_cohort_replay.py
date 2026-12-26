"""Exact actual captured payer negatives plus controlled discrete terminal count replay."""
import hashlib,json,sys
import qualification
from pathlib import Path
from goal2_payer_fixed_pilot_replay import main as prior
from plan_integration import FRAME_FIELDS,fingerprint
from test_payer_adverse_owner import mixed,obj
from test_payer_adverse import o,fixed,DIRECT
from test_plan_integration import invoke

def main(ledger,scope,operating_ledger):
    earlier=prior(ledger,scope);state=json.loads(Path(ledger).read_bytes())
    real=earlier["actual_probes"];ps=[]
    for row in real:
        d=state["investigations"]["dossiers"][row["candidate"]][-1]
        p=mixed(DIRECT,price=None,cost_per_sale=None)
        for k,f in FRAME_FIELDS.items():p[k]=d["frame"][f]
        p["payer_route_contract"]["vendor_amount_per_sale"]=row["declared_vendor_amount_diagnostic_only"]
        p["gb2_binding"]={"candidate":row["candidate"],"packet_fingerprint":row["dossier_fingerprint"],
            "transaction_unit":(d.get("model") or {}).get("unit") or "unknown"}
        ps.append(p)
    r=invoke(Path(ledger),ps,obj())
    actual=[]
    for row,a in zip(real,r["proposals"]):
        assert a["verdict"]=="MISSING_INPUTS" and a["gb2_binding"]["status"]=="PACKET_NOT_CURRENT"
        assert not a["execution_authorized"]
        actual.append({"candidate":row["candidate"],"dossier_fingerprint":row["dossier_fingerprint"],
                       "source_scope":row["source_scope"],"missing":a["missing"],"binding":a["gb2_binding"],"verdict":a["verdict"],
                       "owner_and_adverse_terms_controlled_not_sourced":True})
    # The most recent native operating ledger is not a new paid run. Probe
    # its exact latest dossiers without filling missing scoped terms.
    raw=Path(operating_ledger).read_bytes()
    native_sha=hashlib.sha256(raw).hexdigest()
    assert native_sha=="c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc"
    native=json.loads(raw);assert not qualification.review_packets(native)
    dossiers=native["investigations"]["dossiers"]
    native_proposals=[];native_rows=[]
    for old in real+[{"candidate":"prepaid_event_access"}]:
        name=old["candidate"];d=dossiers[name][-1]
        p=mixed(DIRECT,price=None,cost_per_sale=None) if "source_scope" in old else {"price":None,"cost_per_sale":None}
        for k,f in FRAME_FIELDS.items():p[k]=d["frame"][f]
        if "source_scope" in old:
            p["payer_route_contract"]["vendor_amount_per_sale"]=old["declared_vendor_amount_diagnostic_only"]
        p["gb2_binding"]={"candidate":name,"packet_fingerprint":fingerprint(d),
                          "transaction_unit":(d.get("model") or {}).get("unit") or "unknown"}
        native_rows.append({"candidate":name,"dossier_fingerprint":fingerprint(d),
                            "dossier_verdict":d.get("verdict"),"actual_frame":d["frame"],
                            "owner_and_adverse_terms_controlled_not_sourced":"source_scope" in old})
        native_proposals.append(p)
    nr=invoke(Path(operating_ledger),native_proposals,obj())
    for row,a in zip(native_rows,nr["proposals"]):
        assert a["verdict"]=="MISSING_INPUTS" and a["gb2_binding"]["status"]=="PACKET_NOT_CURRENT"
        assert not a["execution_authorized"]
        row.update(verdict=a["verdict"],missing=a["missing"],binding=a["gb2_binding"])
    assert nr["gb2_integration"]["authenticated_qualified_count"]==0 and nr["gb2_integration"]["selected_plan"] is None
    assert "last_mile_delivery_services" in native["research_frontier"]["candidates"]
    assert not dossiers.get("last_mile_delivery_services")
    daily=[200]*15;daily[8]=24
    constrained=o(target=163,deadline_days=14,owner_time_budget=dict(obj()["owner_time_budget"],available_minutes_by_day=daily))
    controls={"exact_deadline_net_target":fixed(mixed(),constrained),
              "ordinary_net_target":fixed(mixed(),obj()),
              "collected_target":fixed(mixed(),o(target=185,target_kind="collected_cash",owner_time_budget=obj()["owner_time_budget"])),
              "genuinely_needs_ten":fixed(mixed(),o(target=178,owner_time_budget=obj()["owner_time_budget"]))}
    for name,a in controls.items():
        j=a["joined_threshold_path"];assert a["fits"] and j["owner_time"]["fits"] and not j["execution_authorized"]
        assert j["scale_contacts"]==(10 if name=="genuinely_needs_ten" else 7)
    assert r["gb2_integration"]["authenticated_qualified_count"]==0 and r["gb2_integration"]["selected_plan"] is None
    return {"authority":"Exact historical real payer source-negative probes with controlled owner and adverse declarations; separate conditional terminal schedules, no evidence of actual conversion or executable commercial approval.",
        "ledger_sha256":earlier["ledger_sha256"],"source_scope_receipt_sha256":earlier["source_scope_receipt_sha256"],"actual_probes":actual,
        "native_operating_ledger_sha256":native_sha,"native_operating_head":"8f06d62bb15c09ad7eb3f2c299a160a77f8a7e7f",
        "native_actual_probes":native_rows,"native_unframed_candidate":{"candidate":"last_mile_delivery_services","dossier_present":False,"current_review_packet":False},
        "controlled_schedules":controls,"authenticated_qualified_count":0,"selected_plan":None,"execution_authorized":False}
if __name__=="__main__":print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
