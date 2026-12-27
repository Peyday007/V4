"""Paired local G2 recovery from generated and competent manual input.

All receipt content, event claims and economics are controlled synthetic fixtures,
not paid demand or evidence of actual commercial superiority.
"""
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import stat
import sys
import tempfile
from goal5_generate_g2_work_event_fixture import UPSTREAM,BLOBS

ROOT=Path(__file__).resolve().parent

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def invoke(cases,docs,*,verify_carrier=False):
    routes=[]
    for hold,packet in cases:
        routes.append(dict(contract_json=canonical(hold).decode(),contract_sha256=digest(hold),
                           candidate_packet_json=canonical(packet).decode(),candidate_packet_sha256=digest(packet)))
    envelope=dict(operation="prepare_gb1_work_event_receipt_recovery_manifest",origin="FIXTURE",as_of="2026-12-26T22:00:00Z",
                  routes=routes,originals=docs)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp);src=path/"input.json";out=path/"output.json"
        src.write_bytes(canonical(envelope))
        subprocess.run([sys.executable,str(ROOT/"execution_workbench_cli.py"),"--input",str(src),
                        "--sha256",digest(envelope),"--output",str(out)],check=True,capture_output=True)
        result=json.loads(out.read_text())["result"]
        assert not result["execution_authorized"] and not result["receipt_authenticated"] and not result["receipt_lines_verified"]
        if verify_carrier:
            from plan_integration import read_recovery_manifest
            dest=path/"direct.json"
            proc=subprocess.run([sys.executable,str(ROOT/"execution_workbench_cli.py"),"--input",str(src),
                        "--sha256",digest(envelope),"--output",str(dest),"--recovery-manifest-only"],capture_output=True)
            if result["manifest"] is None:
                assert proc.returncode!=0 and not dest.exists()
            else:
                assert proc.returncode==0,proc.stderr
                assert read_recovery_manifest(dest)==result["manifest"]
                assert stat.S_IMODE(dest.stat().st_mode)&0o077==0
                assert stat.S_IMODE(out.stat().st_mode)&0o077==0
        return result

def replay(root,*,verify_carrier=False):
    root=Path(root).resolve()
    for name,expected in BLOBS.items():
        body=(root/name).read_bytes()
        if hashlib.sha1(b"blob "+str(len(body)).encode()+b"\0"+body).hexdigest()!=expected:
            raise ValueError(f"wrong upstream bytes: {name}")
    sys.path.insert(0,str(root))
    from test_work_event_byte_recovery import run,manifest
    from test_work_event_receipts import scoped_case,get,rows_for
    from test_dated_work_exposure import ordered,intake,action
    docbytes=b"CONTROLLED SYNTHETIC NON-EVIDENCE\n"*100
    secondary=b"SECOND SYNTHETIC NON-EVIDENCE\n"*100
    docs=[dict(id=name,sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode())
          for name,raw in (("controlled-document",docbytes),("second-document",secondary))]
    def fixture(label):
        s,packet,p,g=scoped_case()
        if label=="unpaid":
            p["dated_work_contract"]["events"]=ordered([(0,action("FIXED_SPEND",amount=57)),(1,intake("a","buyer-a")),(2,action("WORK_SPEND",order_id="a",amount=110)),(37,action("CLOSE",order_id="a"))])
        if label=="refunded":
            p["dated_work_contract"]["events"]=ordered([(0,action("FIXED_SPEND",amount=57)),(1,intake("a","buyer-a")),(2,action("WORK_SPEND",order_id="a",amount=110)),(3,action("ACCEPT",order_id="a")),(3,action("CAPTURE",order_id="a",amount=1250,fee=5)),(4,action("PAYOUT",order_id="a",amount=1245)),(5,action("REFUND",order_id="a",amount=1250))])
        c=rows_for(get(s,p,g),digest=docs[0]["sha256"])
        if label=="omitted_fee":c["rows"]=[r for r in c["rows"] if r["requirement_id"]!="event:7:PROCESSOR_FEE"]
        if label=="bad_span":c["rows"][0]["line_locator"]="lines:999-999"
        if label=="split_documents":
            for i,r in enumerate(c["rows"]):
                if i%2:r["receipt"]=dict(kind="external_receipt",id=docs[1]["id"],sha256=docs[1]["sha256"])
        if label=="invalid":c["rows"][0]["occurrence_id"]=""
        if label!="no_claims":p["gb2_binding"]["work_event_receipt_claims"]=c
        return s,packet,p,g,c
    labels=("complete","unpaid","refunded","omitted_fee","bad_span","split_documents","invalid","no_claims")
    rows=[]
    for selected in [(x,) for x in labels]+[("complete","unpaid","refunded","omitted_fee","split_documents","invalid","no_claims")]:
        fs=[fixture(x) for x in selected];s,_,_,g,_=fs[0];proposals=[f[2] for f in fs]
        before=run(s,proposals,g);holds=[p["gb2_binding"]["work_at_risk_hold"]["work_evidence_contract"] for p in before["proposals"]]
        scoped=list(zip(holds,(f[1] for f in fs)))
        addresses={(d["id"],d["sha256"]) for h in holds for d in h["work_event_receipt_claim_audit"].get("external_receipt_addresses",[])}
        for variant,available in (("all",docs),("first",docs[:1]),("none",[])):
            pool=[d for d in available if (d["id"],d["sha256"]) in addresses]
            # Competent direct G2 packaging: exact claimed address list per current route.
            manual_routes=[]
            for h,fc in zip(holds,fs):
                a=h["work_event_receipt_claim_audit"];ids={(d["id"],d["sha256"]) for d in a.get("external_receipt_addresses",[])}
                if ids:manual_routes+=manifest(fc[4],[d for d in pool if (d["id"],d["sha256"]) in ids])["routes"]
            manual=dict(protocol="gb1_held_work_receipt_recovery_v1",routes=manual_routes) if manual_routes else None
            generated=invoke(scoped,pool,verify_carrier=verify_carrier)
            assert generated["manifest"]==manual,(selected,variant)
            expected=run(s,proposals,g,manual)
            actual=run(s,proposals,g,generated["manifest"])
            assert actual==expected,(selected,variant)
            assert not actual["execution_authorized"] and actual["gb2_integration"]["selected_plan"] is None
            statuses=[p["gb2_binding"]["work_at_risk_hold"].get("work_event_receipt_byte_binding",{}).get("status") for p in actual["proposals"]]
            rows.append(dict(cases=selected,variant=variant,manual_manifest_sha256=digest(manual),
                             full_G2_result_sha256=digest(actual),G2_binding_statuses=statuses,
                             unique_supplied_count=generated["unique_supplied_count"],routed_count=generated["routed_receipt_count"],
                             unique_supplied_bytes=generated["unique_supplied_bytes"],routed_bytes=generated["routed_bytes"],
                             missing_count=generated["missing_count"],unresolved_requirements=generated["unresolved_requirement_count"],
                             execution_authorized=False))
    imported={Path(m.__file__).name for m in list(sys.modules.values()) if getattr(m,"__file__",None) and Path(m.__file__).parent==root}
    if not imported<=BLOBS.keys():raise ValueError(f"unverified dependencies: {sorted(imported-BLOBS.keys())}")
    result=dict(protocol="goal5_g2_work_event_recovery_paired_replay_v1",classification=__doc__,upstream=UPSTREAM,
                pair_count=len(rows),full_manifest_and_G2_result_matches=len(rows),rows=rows)
    if verify_carrier:
        count=sum(row["manual_manifest_sha256"]!=digest(None) for row in rows)
        result["direct_carrier_checks"]=dict(exact_G2_reader_matches=count,absent_route_exports_refused=len(rows)-count,
                                                private_output_matches=count,manual_extraction_steps_removed=count)
    return result

if __name__=="__main__":
    print(json.dumps(replay(sys.argv[1],verify_carrier="--verify-carrier" in sys.argv[2:]),sort_keys=True,indent=2,allow_nan=False))
