"""Regenerate controlled G2 hold cases from the exact recorded upstream checkout."""
import copy
import hashlib
import json
import lzma
from pathlib import Path
import sys

UPSTREAM = "3e4ef7c9b19ce44e4f1f5dcca295116e9c910abd"
BLOBS = {
    "brain_handoff.py": "35044762f8c786df950ba316f3a7aae7de9642a7",
    "acquisition_cohort.py": "2843e53a7ee7280158511ec41e3eaa6b15d0baa8",
    "baseline.py": "6e3ba6db9d814472736336c5b44af9480c474f22",
    "candidate_quality.py": "b76de99fbc041e50e02995d4c9faf69a232371d0",
    "commercial_exam.py": "7895c64c56816b566d77076ad82602da7661bc40",
    "gpu_session.py": "b1ffb4d04665de437cfc3e5b6f60a9903d96769c",
    "plan_integration.py": "f4b7cdf70f31555c4f6d91fa77cb4ba5e3adcbee",
    "planning.py": "12ea7259b02303e99f2c07c3955fda701590a957",
    "market_sources.py": "db1b5a684dfe327f2f527ec611087028f0a3beae",
    "investigation.py": "0c3a6feaa58785ad4b71fd38791f37733bdad985",
    "public_discovery.py": "6e8deea6b359d34910f4c54534a42ba75d18fb1b",
    "qualification.py": "e9088996e3db688890ddbb2cb6796ad22a763d10",
    "research_policy.py": "d22c8c98c5ba9d8deec0ace06798d4b6e59254ae",
    "research_preflight.py": "4cbf8df57b5693fa78dc1c899559ee4bfe023868",
    "test_candidate_review_bridge.py": "dcce5a0112461e42f9ea50a440646ed4fa7129af",
    "test_dated_work_exposure.py": "a865484f8adb6f466e408a4dd2e732ca02886e0b",
    "self_hosted.py": "5283c698ed52e50de8ad5000f9d2857d6a2a7c61",
    "test_investigation.py": "3ee1cc9644b5266d703f6b1d847cdea7b3510fc7",
    "runtime.py": "95e70526d2912414fc257dc5e81425688e922dc8",
    "test_local_term_refs.py": "669e389e33c4472da2ebff3f7a7ee66a0eed2b80",
    "test_objective_fit_packet.py": "6942d35844e3e012823b2c8dde02c0bbffb8f074",
    "test_plan_integration.py": "87786590a817946230fdc5480cc75e6af37c1a1f",
    "test_planning.py": "7b0ee2a735f56ec799f746bad86827551643a364",
    "test_plan_review_response.py": "ef88da253d99a4207c943d75e3a9be1f9fea6bd4",
    "test_work_at_risk_fit_bridge.py": "e1a6541f4b44b9f368bac0eb3509d5aeae20e127",
    "test_preflight_qualification.py": "d152c0326e4daa332a3f288452f546ef0b2b9e1b",
    "test_protected_plan_review_bridge.py": "53f94d934feab1c9364b20f2192fde0418fa9c09",
    "test_structural.py": "3c4b7383cff855374a6ca2caef37c600317ff89a",
    "test_preproof_work_exposure.py": "a91947a4e89188ec0161e3fa91ef267d336029a5",
    "test_work_deadline_proof.py": "dc18c5a573f46ea5a39edda03499619a0c9921d2",
    "unit_economics.py": "988c25b23d86aadccbd8e06de904ba47cc8d8565",
    "work_at_risk_timeline.py": "6a06dcec95177b1d70351f11796d7e103be49221",
    "test_work_evidence_contract.py": "9aef8cfcaaf120a9eafd24aea98aba6d3b8443d5"
}

def generate(root):
    root = Path(root).resolve()
    for name, expected in BLOBS.items():
        body = (root / name).read_bytes()
        actual = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
        if actual != expected:
            raise ValueError(f"wrong upstream bytes: {name}")
    sys.path.insert(0, str(root))
    import test_work_evidence_contract as t
    s, packet, p, g = t.case()
    q = copy.deepcopy(p)
    q["local_scope"] = {"currency":"USD","geography":"Detroit, Michigan","as_of":"2026-12-22"}
    gg = dict(g, objective_scope=dict(q["local_scope"], evidence_not_before="2026-12-01"))
    variants = [("unscoped",p,g),("scoped",q,gg)]
    r = copy.deepcopy(q)
    r["gb2_binding"]["local_term_refs"]["preproof_work_contract.draft_cost_per_attempt"][0]["scope"]["buyer"]="Other"
    variants.append(("invalid_reference",r,gg))
    r = copy.deepcopy(q)
    r["gb2_binding"].pop("local_term_refs")
    variants.append(("no_references",r,gg))
    variants.append(("changed_objective",q,dict(gg,target=2501)))
    r = copy.deepcopy(q)
    r["dated_work_contract"]["events"][2]["owner_minutes"]=1
    variants.append(("changed_event",r,gg))
    r=copy.deepcopy(q)
    r["dated_work_contract"]["events"]=[]
    variants.append(("unbounded",r,gg))
    cases=[{"label":name,"contract":t.held(s,proposal,goal)} for name,proposal,goal in variants]
    imported={Path(m.__file__).name for m in list(sys.modules.values())
              if getattr(m,"__file__",None) and Path(m.__file__).parent==root}
    if not imported <= BLOBS.keys():
        raise ValueError(f"unverified fixture dependencies: {sorted(imported-BLOBS.keys())}")
    return {"classification":"CONTROLLED_SYNTHETIC_ONLY","upstream":UPSTREAM,
            "source_blobs":BLOBS,"packet":packet,"cases":cases}

if __name__=="__main__":
    payload=json.dumps(generate(sys.argv[1]),sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    Path(sys.argv[2]).write_bytes(lzma.compress(payload))
