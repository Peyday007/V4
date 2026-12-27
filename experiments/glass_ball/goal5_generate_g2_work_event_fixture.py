"""Exact controlled G2-held event contracts and recovery; no actual payment proof."""
import base64
import copy
import hashlib
import json
import lzma
from pathlib import Path
import sys

UPSTREAM="7ef2814a0d520a39d23e05650bdf5ec3d498ca4a"
BLOBS={
  "acquisition_cohort.py": "2843e53a7ee7280158511ec41e3eaa6b15d0baa8",
  "baseline.py": "6e3ba6db9d814472736336c5b44af9480c474f22",
  "brain_handoff.py": "35044762f8c786df950ba316f3a7aae7de9642a7",
  "candidate_quality.py": "b76de99fbc041e50e02995d4c9faf69a232371d0",
  "commercial_exam.py": "7895c64c56816b566d77076ad82602da7661bc40",
  "goal2_captured_dossiers.py": "b6b6594d9a516a554033224378dee256962766d4",
  "gpu_session.py": "b1ffb4d04665de437cfc3e5b6f60a9903d96769c",
  "investigation.py": "0c3a6feaa58785ad4b71fd38791f37733bdad985",
  "market_sources.py": "db1b5a684dfe327f2f527ec611087028f0a3beae",
  "plan_integration.py": "c23ee41c9f61dd565edfe8fffcb020909ce7f8fa",
  "planning.py": "12ea7259b02303e99f2c07c3955fda701590a957",
  "public_discovery.py": "6e8deea6b359d34910f4c54534a42ba75d18fb1b",
  "qualification.py": "e9088996e3db688890ddbb2cb6796ad22a763d10",
  "research_policy.py": "d22c8c98c5ba9d8deec0ace06798d4b6e59254ae",
  "research_preflight.py": "4cbf8df57b5693fa78dc1c899559ee4bfe023868",
  "runtime.py": "c8d34e52810e13be75e4f73580bfe24e22a5f6e4",
  "self_hosted.py": "5283c698ed52e50de8ad5000f9d2857d6a2a7c61",
  "test_acquisition_cash.py": "a11f15de5007c6be01b10709ce8d71c829bc4b19",
  "test_batch_cash.py": "f3ba42e2718b22080ddd2fc19ec56ea5f8584e72",
  "test_candidate_review_bridge.py": "dcce5a0112461e42f9ea50a440646ed4fa7129af",
  "test_dated_work_exposure.py": "a865484f8adb6f466e408a4dd2e732ca02886e0b",
  "test_fit_admission_prerequisites.py": "29b49db2ad9a200258506f88ffaedbedcb851b6a",
  "test_fixed_pilot_design.py": "774328e7bf201ca961255552bc27b56a6975591b",
  "test_investigation.py": "3ee1cc9644b5266d703f6b1d847cdea7b3510fc7",
  "test_local_term_refs.py": "669e389e33c4472da2ebff3f7a7ee66a0eed2b80",
  "test_objective_fit_packet.py": "6942d35844e3e012823b2c8dde02c0bbffb8f074",
  "test_objective_funding.py": "e681102486200642fe2758d013e5972f51ecf0bb",
  "test_objective_scope.py": "0299533022a5b9a70177bac07c06565fee64f947",
  "test_payer_fixed_pilot.py": "1a18d1b71e576ac657f59cb3e04bbb69e45a49e9",
  "test_payer_receipt_binding.py": "dd3d43c50f774e381485bab4e116e160ec99b6a5",
  "test_payer_route.py": "4e3e35a773789164d785a3f14e2b984512e911f0",
  "test_plan_integration.py": "87786590a817946230fdc5480cc75e6af37c1a1f",
  "test_plan_review_response.py": "ef88da253d99a4207c943d75e3a9be1f9fea6bd4",
  "test_planning.py": "7b0ee2a735f56ec799f746bad86827551643a364",
  "test_preflight_qualification.py": "d152c0326e4daa332a3f288452f546ef0b2b9e1b",
  "test_preproof_work_exposure.py": "a91947a4e89188ec0161e3fa91ef267d336029a5",
  "test_protected_plan_review_bridge.py": "53f94d934feab1c9364b20f2192fde0418fa9c09",
  "test_recurring_cash.py": "efe6d1c7aeaa40500def5f2472785b2f80424264",
  "test_scalar_delivery.py": "7cdaeb701186302b6e80066da45186e13167e3e0",
  "test_structural.py": "3c4b7383cff855374a6ca2caef37c600317ff89a",
  "test_work_at_risk_fit_bridge.py": "e1a6541f4b44b9f368bac0eb3509d5aeae20e127",
  "test_work_deadline_proof.py": "dc18c5a573f46ea5a39edda03499619a0c9921d2",
  "test_work_event_byte_recovery.py": "7f95bb2ed9112f725de34646a6936309f8317d11",
  "test_work_event_receipts.py": "ade0e4312cad3a8b90d7553e662858d036025302",
  "test_work_evidence_contract.py": "9aef8cfcaaf120a9eafd24aea98aba6d3b8443d5",
  "unit_economics.py": "988c25b23d86aadccbd8e06de904ba47cc8d8565",
  "work_at_risk_timeline.py": "6a06dcec95177b1d70351f11796d7e103be49221",
  "work_event_receipts.py": "94ba11beff1cff13c13f3998fd419a2b0a72a158"
}
def generate(root,*,partial_only=False):
    root=Path(root).resolve()
    for name,expected in BLOBS.items():
        body=(root/name).read_bytes()
        if hashlib.sha1(b"blob "+str(len(body)).encode()+b"\0"+body).hexdigest()!=expected:
            raise ValueError(f"wrong upstream bytes: {name}")
    sys.path.insert(0,str(root))
    from test_work_event_byte_recovery import run, manifest, binding
    from test_work_event_receipts import scoped_case, get, rows_for
    from test_work_evidence_contract import case
    from test_dated_work_exposure import ordered, action, intake
    from plan_integration import fingerprint
    raw=b"CONTROLLED SYNTHETIC NON-EVIDENCE\n"*100
    doc={"id":"controlled-document","sha256":hashlib.sha256(raw).hexdigest(),"data_base64":base64.b64encode(raw).decode()}
    raw2=b"SECOND CONTROLLED SYNTHETIC NON-EVIDENCE\n"*100
    doc2={"id":"second-document","sha256":hashlib.sha256(raw2).hexdigest(),"data_base64":base64.b64encode(raw2).decode()}
    cases=[]
    for label in (("partial_claim",) if partial_only else ("complete","omitted_fee","unscoped","no_claims","bad_claims","empty","unpaid","refunded","split_documents","changed_objective","bad_span")):
        s,packet,p,g=case() if label=="unscoped" else scoped_case()
        if label=="empty":p["dated_work_contract"]["events"]=[]
        if label=="unpaid":
            p["dated_work_contract"]["events"]=ordered([(0,action("FIXED_SPEND",amount=57)),(1,intake("a","buyer-a")),(2,action("WORK_SPEND",order_id="a",amount=110)),(37,action("CLOSE",order_id="a"))])
        if label=="refunded":
            p["dated_work_contract"]["events"]=ordered([(0,action("FIXED_SPEND",amount=57)),(1,intake("a","buyer-a")),(2,action("WORK_SPEND",order_id="a",amount=110)),(3,action("ACCEPT",order_id="a")),(3,action("CAPTURE",order_id="a",amount=1250,fee=5)),(4,action("PAYOUT",order_id="a",amount=1245)),(5,action("REFUND",order_id="a",amount=1250))])
        if label=="changed_objective":g["target"]=2501
        c=rows_for(get(s,p,g),digest=doc["sha256"])
        if label=="omitted_fee":c["rows"]=[r for r in c["rows"] if r["requirement_id"]!="event:7:PROCESSOR_FEE"]
        if label=="partial_claim":
            next(r for r in c["rows"] if r["requirement_id"]=="event:3:WORK_EXPENSE")["amount"]="15"
        if label=="bad_claims":c["rows"][0]["occurrence_id"]=""
        if label=="bad_span":c["rows"][0]["line_locator"]="lines:999-999"
        if label=="split_documents":
            for i,r in enumerate(c["rows"]):
                if i%2:r["receipt"]=dict(kind="external_receipt",id=doc2["id"],sha256=doc2["sha256"])
        if label!="no_claims":p["gb2_binding"]["work_event_receipt_claims"]=c
        held=run(s,p,g)["proposals"][0]["gb2_binding"]["work_at_risk_hold"]["work_evidence_contract"]
        a=held["work_event_receipt_claim_audit"]
        docs=[d for d in (doc,doc2) if any(d["id"]==x["id"] and d["sha256"]==x["sha256"] for x in a.get("external_receipt_addresses",[]))]
        manual=manifest(c,docs) if docs else None
        recovery=binding(run(s,p,g,manual)) if manual else None
        missing=binding(run(s,p,g,manifest(c,[]))) if manual else None
        cases.append(dict(label=label,contract=held,packet=packet,manual=manual,byte_binding=recovery,missing_binding=missing))
    imported={Path(m.__file__).name for m in list(sys.modules.values()) if getattr(m,"__file__",None) and Path(m.__file__).parent==root}
    if not imported<=BLOBS.keys():raise ValueError(f"unverified dependencies: {sorted(imported-BLOBS.keys())}")
    return {"classification":"CONTROLLED_SYNTHETIC_ONLY","upstream":UPSTREAM,"source_blobs":BLOBS,"cases":cases}

if __name__=="__main__":
    payload=json.dumps(generate(sys.argv[1],partial_only="--partial-only" in sys.argv[3:]),sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    Path(sys.argv[2]).write_bytes(lzma.compress(payload))
