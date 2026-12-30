"""Controlled exact native source → private projected files → joint G3 review.

Two separately captured synthetic native SQLite reader fixtures; never imply
that their independently generated rows are actual joined commercial receipts.
No production DB, provider, credential, business case or external action.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from unittest.mock import patch
from time import perf_counter_ns

import execution_workbench_g3 as g3mod
from execution_intelligence import _fingerprint
from execution_workbench_g3_native_journey_benchmark import PINS as JOURNEY_PINS,replay,tables,case_scope,CAPTURE
from execution_workbench_g3_native_ledger_benchmark import PINS as MONEY_PINS,native_replay,inputs_for,oracle,COST_KINDS
from execution_workbench_g3_owner_intake import review_owner_projection_receipts
from test_execution_workbench_g3 import setup
from test_execution_workbench_cohort import fixture

CLI=Path(__file__).resolve().parent/"execution_workbench_g3_owner_cli.py"


def _private_file(path,value):
    raw=json.dumps(value,separators=(",",":"),allow_nan=False).encode()
    path.write_bytes(raw);path.chmod(0o600)
    return raw,sha256(raw).hexdigest()


def evaluate(sources,*,owner_total=False,owner_manifest=False,owner_append=False,owner_money_append=False,owner_project_append=False,owner_base_append=False):
    if (owner_append or owner_money_append) and not owner_manifest:raise ValueError("owner append benchmark requires staged manifest")
    if owner_base_append and not owner_append:raise ValueError("base append benchmark requires prior staged event benchmark")
    if owner_project_append and not owner_money_append:raise ValueError("project context append requires money append benchmark")
    if owner_money_append and not owner_total:raise ValueError("money append benchmark requires owner aggregate capture")
    p,e,_,d,g3=setup();_,_,_,rows=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    results=[]
    for revision,(journey_dir,money_path) in sources.items():
        for geometry,money_case in (("shared",None),("single","COST"),("separate","PROJECT_ONLY_COST")):
            scope=dict(case_scope(g3,revision,geometry),reference_identity_projection=g3mod.REFERENCE_IDENTITY_PROJECTION)
            plan=g3mod.prepare_g3_cohort_review(p,e,d,scope);coverage=g3mod._project_cost_owner_coverage(plan)
            moneyq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
            inputs=inputs_for(money_case,e["closes_at"])
            extra_moneyq=[q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["request_id"]!=moneyq["request_id"]]
            if owner_money_append:
                inputs["additionalScoped"]=[q["args"][0] for q in extra_moneyq]
                if any(q["args"][0]["opportunityId"]=="opp-two" for q in extra_moneyq):
                    inputs["writes"].append(dict(next(r for r in inputs["writes"] if r["kind"]=="COST"),
                        opportunityId="opp-two",amountCents=123,idempotencyKey="second-fixture-cost",verifiedReference="fixture-second-cost"))
            m=native_replay(money_path,revision,inputs)
            expected,keys=oracle(inputs)
            assert expected==m["totals"] and keys==sorted(row["idempotencyKey"] for row in m["rows"])
            extra_money_caps=[]
            if owner_money_append:
                for q,raw in zip(extra_moneyq,m["additionalRows"],strict=True):
                    totals_oracle,keys_oracle=oracle(dict(inputs,scoped=q["args"][0]))
                    assert totals_oracle==m["totals"] and keys_oracle==sorted(r["idempotencyKey"] for r in raw)
                    extra_money_caps.append(dict(request_id=q["request_id"],native_rows=raw,captured_at=CAPTURE,claimed_complete_history=True))
            project=coverage["bounded_row_context"];total=coverage["project_total_request"]
            money_caps=[dict(request_id=moneyq["request_id"],native_rows=m["rows"],captured_at=CAPTURE,claimed_complete_history=True)]
            pc=dict(request_id=project["request_id"],native_rows=m["projectRows"],captured_at=CAPTURE,
                    selected_cost_ids=[r["id"] for r in m["projectRows"] if r["kind"] in COST_KINDS])
            totals=dict(request_id=total["request_id"],source_revision=total["revision"],source_blob=total["blob"],
                project_id=total["project_id"],currency=total["currency"],cutoff=total["cutoff"],captured_at=CAPTURE,
                claimed_complete_as_of=True,totals_by_kind=m["totals"])
            totals=dict(totals,export_fingerprint=_fingerprint(totals))
            requests=[q for q in plan["source_requests"] if q["function"]!="entriesOfKinds"]
            j=replay(journey_dir,revision,dict(tables=tables(),requests=requests,cutoff=plan["cutoff"]))
            mapped={b["opportunity_id"] for b in scope["bindings"]}
            journey_caps=[]
            for q in requests:
                raw=j["exports"][q["request_id"]]
                extra={} if q["function"]!="listCommitments" else dict(project_commitment_ids=[
                    r["id"] for r in raw if r["currency"]=="USD" and
                    (r["opportunityId"] in mapped or r["id"] in ("unattributed","hold-3"))])
                journey_caps.append(dict(request_id=q["request_id"],native_rows=raw,captured_at=CAPTURE,claimed_complete_history=True,**extra))
            dep=[dict(fulfillment_id=fid,native_rows=raw,captured_at=CAPTURE,claimed_complete_history=True)
                 for fid,raw in j["events"].items()]
            manifest_result={}
            with tempfile.TemporaryDirectory(prefix="goal5-owner-intake-fixture-") as directory:
                root=Path(directory)
                common=dict(packet=p,experiment=e,design=d,g3_scope=scope)
                total_capture=dict(request_id=total["request_id"],captured_at=CAPTURE,
                    claimed_complete_as_of=True,native_totals_by_kind=m["totals"])
                producer_options={"project_total_capture":total_capture} if owner_total else {}
                review_options={} if owner_total else {"project_total_export":totals}
                mraw,mpin=_private_file(root/"money-in.json",dict(common,operation="project_owner_money_exports",
                    captures=money_caps,project_cost_capture=pc,**producer_options))
                jraw,jpin=_private_file(root/"journey-in.json",dict(common,operation="project_owner_journey_exports",
                    captures=journey_caps,dependent_captures=dep))
                rraw,rpin=_private_file(root/"review-in.json",dict(common,operation="review_owner_projection_receipts",
                    allocations=[],records=records,include_paired_diagnostics=True,**review_options))
                def run(in_name,pin,out_name,extra=()):
                    args=[sys.executable,str(CLI),"--input",str(root/in_name),"--sha256",pin,"--output",str(root/out_name),*extra]
                    proc=subprocess.run(args,capture_output=True,timeout=20,check=True)
                    assert not proc.stdout and not proc.stderr
                    target=root/out_name;body=target.read_bytes()
                    assert stat.S_IMODE(target.stat().st_mode)==0o600 and b"PRIVATE-" not in body
                    return body,sha256(body).hexdigest()
                mb,msha=run("money-in.json",mpin,"money.json");jb,jsha=run("journey-in.json",jpin,"journey.json")
                mm=json.loads(mb)["result"];jj=json.loads(jb)["result"]
                if owner_total:assert mm["project_total_export"]==totals
                baseline=g3mod.review_g3_cohort_evidence(p,e,d,scope,mm["money_exports"],[],jj["base_exports"],jj["event_exports"],
                    records,project_total_export=totals,project_row_export=mm.get("project_row_export"),
                    project_commitment_export=jj.get("project_commitment_export"),include_paired_diagnostics=True)
                with patch.object(g3mod,"prepare_g3_cohort_review",wraps=g3mod.prepare_g3_cohort_review) as prep:
                    expected=review_owner_projection_receipts(p,e,d,scope,[],records,money_receipt=(mb,msha),journey_receipt=(jb,jsha),
                        include_paired_diagnostics=True,**review_options)
                    assert prep.call_count==1
                start=perf_counter_ns()
                rb,_=run("review-in.json",rpin,"review.json",("--money-projection",str(root/"money.json"),"--money-sha256",msha,
                    "--journey-projection",str(root/"journey.json"),"--journey-sha256",jsha))
                elapsed=perf_counter_ns()-start
                actual=json.loads(rb)["result"]
                assert actual==expected and actual["review"]==baseline
                assert not actual["actual_receipts_authenticated"] and not actual["execution_authorized"]
                assert (root/"money-in.json").read_bytes()==mraw and (root/"journey-in.json").read_bytes()==jraw and (root/"review-in.json").read_bytes()==rraw
                assert (root/"money.json").read_bytes()==mb and (root/"journey.json").read_bytes()==jb
                if owner_manifest:
                    from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
                    initial=prepare_owner_capture_requests(p,e,d,scope)
                    assert [x["request"] for x in initial["scoped_requests"]]==plan["source_requests"]
                    assert initial["project_context"]["aggregate"]["request"]==total
                    assert initial["project_context"]["bounded_rows"]["request"]==project
                    assert initial["project_context"]["commitments"]["projection"]==coverage["commitment_owner_projection"]
                    _,base_input_pin=_private_file(root/"journey-base-in.json",dict(common,operation="project_owner_journey_exports",
                        captures=journey_caps,dependent_captures=[]))
                    braw,bpin=run("journey-base-in.json",base_input_pin,"journey-base.json")
                    jbase=json.loads(braw)["result"]
                    staged=prepare_owner_capture_requests(p,e,d,scope,money_receipt=(mb,msha),journey_receipt=(braw,bpin))
                    final=prepare_owner_capture_requests(p,e,d,scope,money_receipt=(mb,msha),journey_receipt=(jb,jsha))
                    for manifest,base,ev in ((staged,jbase["base_exports"],[]),(final,jj["base_exports"],jj["event_exports"])):
                        manual_m=g3mod.review_g3_money_exports(p,e,d,scope,mm["money_exports"],[])
                        manual_j=g3mod.review_g3_journey_exports(p,e,d,scope,base,ev)
                        sources={x["request_id"]:x for x in (*manual_m["source_reviews"],*manual_j["source_reviews"])}
                        expected=plan["source_requests"]+manual_j["dependent_event_requests"]
                        assert [x["request"] for x in manifest["scoped_requests"]]==expected
                        assert {x["request"]["request_id"]:x["source"] for x in manifest["scoped_requests"]}==sources
                        assert set(manifest["new_scoped_capture_request_ids"])=={r for r,v in sources.items() if v["source_status"]=="EXPORT_MISSING"}
                        assert not manifest["execution_authorized"] and not manifest["native_read_executed"]
                    assert set(staged["new_scoped_capture_request_ids"])-set(final["new_scoped_capture_request_ids"])=={q["request_id"] for q in jj["event_exports"]}
                    _,request_pin=_private_file(root/"manifest-input.json",dict(common,operation="prepare_owner_capture_requests"))
                    result,_=run("manifest-input.json",request_pin,"manifest.json",("--money-projection",str(root/"money.json"),"--money-sha256",msha,
                        "--journey-projection",str(root/"journey.json"),"--journey-sha256",jsha))
                    assert json.loads(result)["result"]==final
                    manifest_result=dict(owner_manifest_exact_manual_routing=True,
                        initial_scoped_requests=len(initial["scoped_requests"]),
                        staged_scoped_requests=len(staged["scoped_requests"]),
                        staged_retained_contexts=len(staged["retained_scoped_capture_request_ids"]),
                        staged_missing_requests=len(staged["new_scoped_capture_request_ids"]),
                        final_retained_contexts=len(final["retained_scoped_capture_request_ids"]),
                        final_missing_requests=len(final["new_scoped_capture_request_ids"]),
                        dependent_event_reads=len(jj["event_exports"]),automatic_reads=0)
                    if owner_append:
                        append_input,append_pin=_private_file(root/"append-input.json",dict(common,operation="append_owner_journey_events",
                            dependent_captures=dep))
                        ab,asha=run("append-input.json",append_pin,"appended.json",("--journey-projection",str(root/"journey-base.json"),"--journey-sha256",bpin))
                        appended=json.loads(ab)["result"]
                        assert {k:v for k,v in appended.items() if k not in ("append_history","batch_projection_fingerprint")}=={k:v for k,v in jj.items() if k!="batch_projection_fingerprint"}
                        assert appended["append_history"][0]["prior_file_sha256"]==bpin
                        assert (root/"journey-base.json").read_bytes()==braw
                        assert (root/"append-input.json").read_bytes()==append_input
                        staged_result=review_owner_projection_receipts(p,e,d,scope,[],records,money_receipt=(mb,msha),journey_receipt=(ab,asha),
                            include_paired_diagnostics=True,**review_options)
                        assert staged_result["review"]==baseline
                        final_append=prepare_owner_capture_requests(p,e,d,scope,money_receipt=(mb,msha),journey_receipt=(ab,asha))
                        assert final_append["new_scoped_capture_request_ids"]==final["new_scoped_capture_request_ids"]
                        manifest_result.update(owner_event_append_exact_manual_parity=True,
                            raw_parent_rows_not_resupplied=jbase["native_rows_supplied"],
                            new_native_event_rows=sum(len(x["native_rows"]) for x in dep),
                            previous_all_at_once_native_rows=jj["native_rows_supplied"])
                    if owner_money_append:
                        from execution_workbench_g3_owner_exports import project_owner_money_exports
                        full_money=project_owner_money_exports(p,e,d,scope,money_caps+extra_money_caps,project_cost_capture=pc,project_total_capture=total_capture)
                        if extra_money_caps:
                            raw_new,pin_new=_private_file(root/"money-append-input.json",dict(common,
                                operation="append_owner_money_captures",captures=extra_money_caps))
                            mab,mapin=run("money-append-input.json",pin_new,"money-appended.json",("--money-projection",str(root/"money.json"),"--money-sha256",msha))
                            ma=json.loads(mab)["result"]
                            assert {k:v for k,v in ma.items() if k not in ("append_history","batch_projection_fingerprint")}=={k:v for k,v in full_money.items() if k!="batch_projection_fingerprint"}
                            assert ma["append_history"][0]["prior_file_sha256"]==msha
                            assert (root/"money.json").read_bytes()==mb and (root/"money-append-input.json").read_bytes()==raw_new
                        else:
                            mab,mapin,ma=mb,msha,mm
                            assert ma==full_money
                        direct_new=g3mod.review_g3_cohort_evidence(p,e,d,scope,full_money["money_exports"],[],jj["base_exports"],jj["event_exports"],
                            records,project_row_export=full_money["project_row_export"],project_total_export=full_money["project_total_export"],
                            project_commitment_export=jj.get("project_commitment_export"),include_paired_diagnostics=True)
                        staged_money=review_owner_projection_receipts(p,e,d,scope,[],records,money_receipt=(mab,mapin),
                            journey_receipt=(jb,jsha),include_paired_diagnostics=True)
                        assert staged_money["review"]==direct_new
                        last=prepare_owner_capture_requests(p,e,d,scope,money_receipt=(mab,mapin),journey_receipt=(jb,jsha))
                        assert set(final["new_scoped_capture_request_ids"])-set(last["new_scoped_capture_request_ids"])=={c["request_id"] for c in extra_money_caps}
                        assert not last["new_scoped_capture_request_ids"]
                        manifest_result.update(owner_money_append_exact_manual_parity=True,missing_money_scopes_supplied=len(extra_money_caps),
                            new_native_money_rows=sum(len(c["native_rows"]) for c in extra_money_caps),
                            previously_supplied_raw_money_and_project_rows_not_resupplied=mm["native_rows_supplied"] if extra_money_caps else 0,
                            appended_final_missing_scoped_requests=len(last["new_scoped_capture_request_ids"]),
                            bound_empty_new_scopes=sum(not c["native_rows"] for c in extra_money_caps))
                        if owner_project_append:
                            _,scope_pin=_private_file(root/"project-scoped-only-in.json",dict(common,
                                operation="project_owner_money_exports",captures=money_caps,project_cost_capture=None))
                            prior_bytes,prior_pin=run("project-scoped-only-in.json",scope_pin,"project-scoped-only.json")
                            prior_name="project-scoped-only.json"; stages=0; avoided_rows=0
                            stage_inputs=[dict(captures=[],project_cost_capture=pc),
                                          dict(captures=[],project_total_capture=total_capture)]
                            if extra_money_caps:stage_inputs.append(dict(captures=extra_money_caps))
                            for stage in stage_inputs:
                                before=json.loads(prior_bytes)["result"]
                                avoided_rows+=before["native_rows_supplied"]
                                stages+=1;in_name=f"project-stage-{stages}-in.json";out_name=f"project-stage-{stages}.json"
                                _,input_pin=_private_file(root/in_name,dict(common,operation="append_owner_money_captures",**stage))
                                new_bytes,new_pin=run(in_name,input_pin,out_name,("--money-projection",str(root/prior_name),"--money-sha256",prior_pin))
                                current=json.loads(new_bytes)["result"]
                                assert current["append_history"][-1]["prior_file_sha256"]==prior_pin
                                assert (root/prior_name).read_bytes()==prior_bytes
                                prior_name,prior_bytes,prior_pin=out_name,new_bytes,new_pin
                            assert {k:v for k,v in current.items() if k not in ("append_history","batch_projection_fingerprint")}=={k:v for k,v in full_money.items() if k!="batch_projection_fingerprint"}
                            reviewed=review_owner_projection_receipts(p,e,d,scope,[],records,money_receipt=(prior_bytes,prior_pin),
                                journey_receipt=(jb,jsha),include_paired_diagnostics=True)
                            assert reviewed["review"]==direct_new
                            next_manifest=prepare_owner_capture_requests(p,e,d,scope,money_receipt=(prior_bytes,prior_pin),journey_receipt=(jb,jsha))
                            assert next_manifest["new_scoped_capture_request_ids"]==last["new_scoped_capture_request_ids"]
                            assert not next_manifest["execution_authorized"] and not next_manifest["native_read_executed"]
                            manifest_result.update(owner_project_append_exact_manual_parity=True,project_append_stages=stages,
                                cumulative_prior_raw_rows_not_resupplied=avoided_rows,
                                new_project_sample_raw_rows=len(pc["native_rows"]),new_project_aggregate_raw_rows=0)
                    if owner_base_append:
                        assert requests[-1]["function"]=="listCommitments" and dep
                        _,first_pin=_private_file(root/"base-first-in.json",dict(common,operation="project_owner_journey_exports",
                            captures=journey_caps[:1],dependent_captures=[]))
                        prior_bytes,prior_pin=run("base-first-in.json",first_pin,"base-first.json")
                        prior_name="base-first.json";stages=0;avoided_rows=0;new_rows=0
                        for new_b,new_e in ((journey_caps[1:-1],dep[:1]),(journey_caps[-1:],dep[1:])):
                            before=json.loads(prior_bytes)["result"];avoided_rows+=before["native_rows_supplied"]
                            new_rows+=sum(len(x["native_rows"]) for x in new_b+new_e)
                            stages+=1;in_name=f"base-stage-{stages}-in.json";out_name=f"base-stage-{stages}.json"
                            _,input_pin=_private_file(root/in_name,dict(common,operation="append_owner_journey_events",
                                base_captures=new_b,dependent_captures=new_e))
                            new_bytes,new_pin=run(in_name,input_pin,out_name,("--journey-projection",str(root/prior_name),"--journey-sha256",prior_pin))
                            current=json.loads(new_bytes)["result"]
                            assert current["append_history"][-1]["prior_file_sha256"]==prior_pin
                            assert (root/prior_name).read_bytes()==prior_bytes
                            prior_name,prior_bytes,prior_pin=out_name,new_bytes,new_pin
                        assert {k:v for k,v in current.items() if k not in ("append_history","batch_projection_fingerprint")}=={k:v for k,v in jj.items() if k!="batch_projection_fingerprint"}
                        reviewed=review_owner_projection_receipts(p,e,d,scope,[],records,money_receipt=(mb,msha),
                            journey_receipt=(prior_bytes,prior_pin),include_paired_diagnostics=True,**review_options)
                        assert reviewed["review"]==baseline
                        manifest=prepare_owner_capture_requests(p,e,d,scope,money_receipt=(mb,msha),journey_receipt=(prior_bytes,prior_pin))
                        assert manifest["new_scoped_capture_request_ids"]==final["new_scoped_capture_request_ids"]
                        assert not manifest["native_read_executed"] and not manifest["execution_authorized"]
                        manifest_result.update(owner_journey_base_append_exact_manual_parity=True,journey_base_append_stages=stages,
                            journey_prior_raw_rows_not_resupplied=avoided_rows,journey_new_native_rows=new_rows)
            results.append(dict(revision=revision,geometry=geometry,money_case=money_case,exact_manual_join_and_file_parity=True,
                canonical_review_preparations=1,native_money_rows=len(m["rows"]),native_project_money_rows=len(m["projectRows"]),
                native_journey_rows=jj["native_rows_supplied"],native_money_sql_reads=m["sqlReadCount"],native_money_synthetic_writes=m["sqlWriteCount"],
                native_journey_sql_reads=j["sqlReads"],minimized_money_file_bytes=len(mb),minimized_journey_file_bytes=len(jb),
                complete_review_receipt_bytes=len(rb),local_review_subprocess_ns=elapsed,
                comparison_held=actual["review"]["conditional_comparison"] is None,actual_receipts_authenticated=False,**manifest_result))
    return dict(protocol="goal5_native_owner_intake_fixture_v1",results=results,
        **({"owner_native_aggregate_capture":True,"exact_manual_aggregate_exports_matched":len(results)} if owner_total else {}),
        **({"owner_capture_manifest":True,"exact_manual_manifest_cases":len(results)} if owner_manifest else {}),
        **({"owner_dependent_append":True,"exact_manual_append_cases":len(results)} if owner_append else {}),
        **({"owner_money_append":True,"exact_manual_money_append_cases":len(results)} if owner_money_append else {}),
        **({"owner_project_append":True,"exact_manual_project_append_cases":len(results)} if owner_project_append else {}),
        **({"owner_base_append":True,"exact_manual_base_append_cases":len(results)} if owner_base_append else {}),
        actual_receipts_authenticated=False,production_database_tested=False,real_world_improvement_proven=False,
        actual_provider_calls=0,execution_authorized=False,
        limitation="Two separate synthetic source fixtures; exact automated versus competent manual minimized-export join, not actual jointly observed cohort or measured real-world research savings.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-journey-dir",required=True);parser.add_argument("--new-journey-dir",required=True)
    parser.add_argument("--old-money",required=True);parser.add_argument("--new-money",required=True)
    parser.add_argument("--owner-total",action="store_true")
    parser.add_argument("--owner-manifest",action="store_true")
    parser.add_argument("--owner-append",action="store_true")
    parser.add_argument("--owner-money-append",action="store_true")
    parser.add_argument("--owner-project-append",action="store_true")
    parser.add_argument("--owner-base-append",action="store_true")
    args=parser.parse_args()
    assert set(JOURNEY_PINS)==set(MONEY_PINS)
    print(json.dumps(evaluate(dict(zip(JOURNEY_PINS,[(args.old_journey_dir,args.old_money),(args.new_journey_dir,args.new_money)])),owner_total=args.owner_total,owner_manifest=args.owner_manifest,owner_append=args.owner_append,owner_money_append=args.owner_money_append,owner_project_append=args.owner_project_append,owner_base_append=args.owner_base_append),indent=2))
