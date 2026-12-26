"""Replay stored GB2 startup failures; separate synthetic coverage control."""
import copy, hashlib, json, sys
from pathlib import Path
import investigation as inv
import qualification
import plan_integration as p
from test_startup_source_binding import startup_case
from test_plan_integration import invoke
from test_plan_review_response import shaped, fake_receipt

def replay(path):
    raw=path.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    state=json.loads(raw)
    actual={};cases=("freight_brokerage","junk_removal_coordination","septic_tank_pumping_service")
    for name in cases:
        ds=state["investigations"]["dossiers"][name];d=ds[-1]
        findings={f["id"]:f for old in ds for f in old["findings"]}
        m=d["model"]
        manifest=p.source_term_manifest(m,d.get("result"),list(findings.values()))
        # Historical startup arithmetic is a quoted-amount subtotal only;
        # exact quote inclusion does not establish the type of cash exposure.
        subset=inv.startup_of(m,list(findings.values()),d.get("result"))
        ids={i for row in m["startup"] for i in row.get("finding_ids",[])}
        assert d["verdict"]=="OPEN"
        actual[name]={"verdict":d["verdict"],"reason":d["reason"],
            "source_startup_declarations":manifest["source_startup_declarations"],
            "historical_priced_subset_not_cost_or_capital_proof":subset,
            "retained_quotes":{i:findings[i]["quote"] for i in sorted(ids)}}
    assert actual["freight_brokerage"]["source_startup_declarations"][0]["low"] is None
    assert actual["freight_brokerage"]["historical_priced_subset_not_cost_or_capital_proof"]["low"]==0
    assert actual["junk_removal_coordination"]["historical_priced_subset_not_cost_or_capital_proof"]["high"]==0
    septic=actual["septic_tank_pumping_service"]
    assert septic["historical_priced_subset_not_cost_or_capital_proof"]["low"]==15500
    assert septic["historical_priced_subset_not_cost_or_capital_proof"]["high"]==15850
    assert "bond is $15,000" in septic["retained_quotes"]["f2cdfea8682"]
    actual["septic_tank_pumping_service"]["limitation"]="The retained quote specifies bond amount, not premium, cash collateral, refundability or timing; $15,500–$15,850 is not established actual startup expense or working capital."
    assert not qualification.review_packets(state)
    s,proposal,g,packet=startup_case()
    stale=[dict(proposal,gb2_binding=dict(proposal["gb2_binding"],candidate=name)) for name in cases]
    out=invoke(path,stale,g)
    assert out["gb2_integration"]["authenticated_qualified_count"]==0
    assert out["gb2_integration"]["selected_plan"] is None
    for name,row in zip(cases,out["proposals"]):
        assert row["gb2_binding"]["status"]=="PACKET_NOT_CURRENT"
        actual[name]["binding_status"]=row["gb2_binding"]["status"]
    r=invoke(s,[proposal],g)
    link=r["proposals"][0]["gb2_binding"];assert "objective_fit_review_request" not in link
    req=link["source_to_local_translation_request"];sc=req["review_response_schema"]["checks"]
    assert set(k for k in sc if k.startswith("startup:"))=={"startup:0","startup:1"}
    original=shaped(req)
    cases_out={}
    def check(name,response,expect):
        out=p.validate_plan_review_response(req,response)
        assert out["valid_response"]==expect and not out["execution_authorized"] and not out["evidence_verified"]
        cases_out[name]={"valid_shape":expect,"reason":out.get("reason"),"evidence_verified":False}
    check("unresolved_capital",original,True)
    x=copy.deepcopy(original);del x["checks"]["startup:1"]
    check("missing_capital_check",x,False)
    x=copy.deepcopy(original)
    source={"kind":"packet_finding","id":"license","sha256":req["review_response_schema"]["context_references"]["packet_finding:license"]["sha256"]}
    cash=fake_receipt("local-setup")
    x["checks"]["local:setup_cost"].update(status="SUPPORTED",reason="Controlled setup expense asserted.",decisive_next_check=None,support_evidence=[cash])
    x["checks"]["startup:0"].update(status="SUPPORTED",reason="Controlled matching expense assertion.",decisive_next_check=None,support_evidence=[cash,source],mapped_local_terms=["setup_cost"])
    event=req["review_response_schema"]["cash_allocation_contract"]["complex_local"]["events"]["setup_cost"]
    x["checks"]["startup:0"]["cash_allocations"]=[dict(event_id="setup_cost",amount=event["amount"],receipt=cash,
        line_locator="lines:1-1",event_scope=copy.deepcopy(event["event_scope"]))]
    check("local_expense_identity_claim",x,True)
    x["checks"]["startup:0"]["support_evidence"][0]=fake_receipt("not-local")
    check("unrelated_local_expense_receipt",x,False)
    x=copy.deepcopy(original)
    source={"kind":"packet_finding","id":"obligation_gate","sha256":req["review_response_schema"]["context_references"]["packet_finding:obligation_gate"]["sha256"]}
    cash=fake_receipt("gross-payment")
    x["checks"]["local:price"].update(status="SUPPORTED",reason="Controlled customer payment claim.",decisive_next_check=None,support_evidence=[cash])
    x["checks"]["startup:1"].update(status="SUPPORTED",reason="Controlled wrong debt treatment.",decisive_next_check=None,support_evidence=[cash,source],mapped_local_terms=["price"])
    check("capital_as_customer_revenue",x,False)
    assert not r["execution_authorized"] and not out["execution_authorized"]
    return {"classification":"Actual immutable GB2 failed candidate data and separate synthetic mapping controls; no transaction or qualified plan",
        "ledger_sha256":sha,"actual_failures":actual,"authenticated_qualified_count":0,"selected_plan":None,
        "synthetic":{"review_request_protocol":req["protocol"],"startup_checks":{k:v for k,v in sc.items() if k.startswith("startup:")},
                     "checks":cases_out,"numeric_reconciliation":link["numeric_reconciliation"]},
        "execution_authorized":False}

if __name__=="__main__":
    print(json.dumps(replay(Path(sys.argv[1])),sort_keys=True,indent=2))
