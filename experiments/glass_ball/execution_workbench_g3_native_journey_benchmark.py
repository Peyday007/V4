"""Controlled native-reader projection benchmark, using caller-supplied exact sources.

All data are labeled synthetic fixture rows. Actual pinned repo readers and
readScope execute on a local in-memory SQLite shim; no production migration,
writer, database, external provider, credential, or commercial activity.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import stat
import sys
import tempfile
from time import perf_counter_ns

from execution_intelligence import _fingerprint
from execution_workbench_g3 import (
    G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION,prepare_g3_cohort_review,
    review_g3_journey_exports,review_g3_cohort_evidence,_project_cost_owner_coverage,
)
from unittest.mock import patch
import execution_workbench_g3_owner_exports as owner
from execution_workbench_g3_owner_exports import project_owner_journey_export,project_owner_journey_exports
from execution_workbench_g3_native_ledger_benchmark import blob
from test_execution_workbench_g3 import setup,money_export
from test_execution_workbench_cohort import fixture

COMMON={
    "cashActions.ts":"1f29b76ec63ee8e193de04a2361e778e08a8047c",
    "cashJourney.ts":"da25caf3c28411138619257bfedc644d1203893e",
    "cashFulfillment.ts":"9dedd549230443e894baa569b801f89ada33d438",
    "readScope.ts":"66ce648569a2f97e9042c98caf3932878502f9fa",
    "cashLock.ts":"756d0978fcc3f7a59e30ef331749f32af9b85d07",
}
PINS={
    G3_CURRENT_REVISION:dict(COMMON,**{"cashInvoices.ts":"81d8e68ba4ff2a2f7c80f50cc55ee0708673b783",
                                     "cashAuthority.ts":"434a822428d28ac58b268381331508ebc672f309"}),
    G3_ISOLATED_03AF_REVISION:dict(COMMON,**{"cashInvoices.ts":"303552cf7063d678915bfdebf118dadff5b31b8c",
                                           "cashAuthority.ts":"738b89983666beace6fa31ac85ac0c96bc312967"}),
}
AT="2026-12-26T12:00:01Z"
CAPTURE="2027-01-02T12:00:00Z"
PROBE="""
import fs from 'node:fs';
import {fixtureDb as db,calls} from './server/db/database.ts';
import {actionsFor} from './server/repos/cashActions.ts';
import {observationsFor,agreementsFor} from './server/repos/cashJourney.ts';
import {listInvoices} from './server/repos/cashInvoices.ts';
import {fulfillmentsForOpportunity,fulfillmentEvents} from './server/repos/cashFulfillment.ts';
import {listCommitments} from './server/repos/cashAuthority.ts';
import {withReadScope} from './server/repos/readScope.ts';
const input=JSON.parse(fs.readFileSync(0,'utf8'));
let seeded=0;
for (const [name,rows] of Object.entries(input.tables)) {
  const fields=Object.keys(rows[0]);
  const numeric=new Set(['amount_cents','spent_cents','work_attempt']);
  db.exec('CREATE TABLE '+name+' ('+fields.map(k=>k+' '+(numeric.has(k)?'INTEGER':'TEXT')).join(',')+');');
  for (const row of rows) {
    db.prepare('INSERT INTO '+name+' ('+fields.join(',')+') VALUES ('+fields.map(()=>'?').join(',')+')')
      .run(...fields.map(k=>row[k]??null));
    seeded++;
  }
}
const readers={actionsFor,observationsFor,agreementsFor,listInvoices,fulfillmentsForOpportunity,listCommitments};
const exports={},events={};
await withReadScope(async()=>{
  for (const q of input.requests) {
    const rows=await readers[q.function](...q.args);
    exports[q.request_id]=rows;
    if(q.function==='fulfillmentsForOpportunity') {
      for (const row of rows) if(row.createdAt<=input.cutoff) events[row.id]=await fulfillmentEvents(row.id);
    }
  }
});
console.log(JSON.stringify({exports,events,sqlReads:calls.length,syntheticSeededRows:seeded}));
"""
DB="""
import { DatabaseSync } from 'node:sqlite';
export const fixtureDb=new DatabaseSync(':memory:');
export const calls=[];
export function getDb(){return {
 all:async(sql,params=[])=>{if(!/^\\s*SELECT\\b/i.test(sql))throw Error('owner fixture reader only');calls.push(sql);return fixtureDb.prepare(sql).all(...params);},
 get:async(sql,params=[])=>{if(!/^\\s*SELECT\\b/i.test(sql))throw Error('owner fixture reader only');calls.push(sql);return fixtureDb.prepare(sql).get(...params);},
 run:async()=>{throw Error('owner fixture writes forbidden');}
};}
"""
UTIL="""
export function newId(){throw Error('fixture native writer forbidden');}
export function nowIso(){return '2026-12-26T12:00:01Z';}
export function parseJson(s,d){try{return JSON.parse(s)}catch{return d}}
export function toJson(v){return JSON.stringify(v)}
"""


def replay(source_dir,revision,inputs):
    raw={n:(Path(source_dir)/n).read_bytes() for n in PINS[revision]}
    if any(blob(v)!=PINS[revision][n] for n,v in raw.items()):
        raise ValueError("exact caller-supplied native journey source blobs required")
    node=shutil.which("node")
    if not node:raise ValueError("local Node with node:sqlite required")
    with tempfile.TemporaryDirectory(prefix="goal5-native-journey-") as directory:
        root=Path(directory);(root/"server/repos").mkdir(parents=True);(root/"server/db").mkdir()
        for n,v in raw.items():(root/"server/repos"/n).write_bytes(v)
        (root/"server/repos/util.ts").write_text(UTIL)
        (root/"server/db/database.ts").write_text(DB)
        (root/"probe.mjs").write_text(PROBE)
        out=subprocess.run([node,"--no-warnings","--experimental-transform-types","probe.mjs"],cwd=root,input=json.dumps(inputs),
                           text=True,capture_output=True,check=True,timeout=20,env={})
        return json.loads(out.stdout)


def tables():
    out={k:[] for k in ("cash_actions","cash_observations","cash_agreements","cash_invoices","cash_fulfillments",
                        "cash_fulfillment_events","cash_commitments")}
    for i,opp in enumerate(("opp-one","opp-two","opp-three","out-of-scope")):
        common=dict(project_id="fixture-project",opportunity_id=opp,created_at=AT)
        suffix=str(i);ob="ob-"+suffix;ag="ag-"+suffix;ful="ful-"+suffix
        out["cash_actions"].append(dict(common,id="contact-c1" if i==0 else "act-"+suffix,
            authority_id="auth",action="CONTACT_BUYER",performed_by="PERSON",reference="PRIVATE-fixture-ref",
            detail="PRIVATE-fixture-detail",confirmed_by="PRIVATE-fixture-actor",request_key="PRIVATE-action-"+suffix))
        out["cash_observations"].append(dict(common,id=ob,kind="BUYER_ACCEPTED" if i!=1 else "BUYER_REPLIED",
            source="PROVIDER",channel="PRIVATE-fixture-channel",evidence_ref="PRIVATE-fixture-evidence",
            amount_cents=5000 if i!=1 else None,currency="USD" if i!=1 else None,note="PRIVATE-fixture-note",
            observed_at=AT,recorded_by="PRIVATE-actor",request_key="PRIVATE-ob-"+suffix))
        out["cash_agreements"].append(dict(common,id=ag,amount_cents=5000,currency="USD",
            deliverable="PRIVATE-fixture-deliverable",acceptance_condition="PRIVATE-fixture-condition",evidence_kind="PROVIDER_RECORD",
            evidence_ref="PRIVATE-fixture-evidence",observation_id=ob,state="AGREED",released_reason=None,
            released_by=None,released_at=None,request_key="PRIVATE-ag-"+suffix,recorded_by="PRIVATE-actor",updated_at=AT))
        out["cash_invoices"].append(dict(common,id="inv-"+suffix,pipeline_entry_id="pipe-"+suffix,amount_cents=5000,currency="USD",
            customer_name="PRIVATE-fixture-name",customer_email="PRIVATE-fixture-email",tax_treatment="fixture",
            due_date="2027-01-10",description="PRIVATE-fixture-description",provider=None,state="DRAFTED",state_reason=None,
            provider_invoice_id=None,provider_status=None,provider_number=None,hosted_url=None,payment_entry_id=None,
            settlement_entry_id=None,issued_at=None,paid_at=None,settled_at=None,last_read_at=None,requested_by="PRIVATE-actor",updated_at=AT))
        out["cash_fulfillments"].append(dict(common,id=ful,agreement_id=ag,kind="SUPPLIER",performer="PRIVATE-performer",
            repository_remote=None,repository_root=None,base_branch=None,mutation_scope="[]",supplier_name="PRIVATE-supplier",
            work_ref=None,work_created_at=None,work_attempt=0,declared_by="PRIVATE-actor",updated_at=AT))
        for k,kind in enumerate(("DELIVERED","REFUND_AUTHORIZED")):
            out["cash_fulfillment_events"].append(dict(common,id="ev-"+suffix+"-"+str(k),fulfillment_id=ful,kind=kind,
                detail="PRIVATE-event-detail",evidence_ref="PRIVATE-event-evidence",amount_cents=None if k==0 else 100,
                refund_key=None if k==0 else "PRIVATE-refund-key",recorded_by="PRIVATE-actor",request_key="PRIVATE-event-"+suffix+"-"+str(k)))
        out["cash_commitments"].append(dict(common,id="hold-"+suffix,authority_id="auth",amount_cents=100,currency="USD",
            purpose="PRIVATE-purpose",expected_result="PRIVATE-expected",stop_condition="PRIVATE-stop",idempotency_key="PRIVATE-hold-"+suffix,
            state="HELD",spent_cents=None,settled_at=None,released_at=None,release_reason=None,created_by="PRIVATE-actor",updated_at=AT))
    base=out["cash_commitments"][0]
    out["cash_commitments"].extend([dict(base,id="unattributed",opportunity_id=None,idempotency_key="PRIVATE-null"),
        dict(base,id="different-currency",currency="EUR",idempotency_key="PRIVATE-EUR"),
        dict(base,id="foreign-project",project_id="foreign",idempotency_key="PRIVATE-foreign")])
    return out


def reference_projection(q,row):
    """Competent direct projection baseline: exact raw hashes and all minimum fields."""
    reverse={v:k for k,v in q["owner_side_sha256_fields"].items()}
    out={}
    for field in q["minimum_projection_fields"]:
        if field not in reverse:out[field]=row[field]
        else:
            value=row[reverse[field]]
            out[field]=None if value is None else sha256(value.encode()).hexdigest()
    return out


def case_scope(g3,revision,case):
    bindings=[dict(b) for b in g3["bindings"]]
    if case=="single":bindings=bindings[:1]
    if case=="separate":bindings[1]["opportunity_id"]="opp-three";bindings[1]["contact_action_ids"]=[]
    return dict(g3,bindings=bindings,source_revision=revision)


def file_projection(packet,experiment,design,scope,captures,dependent_captures,expected):
    """Exercise the actual owner-local subprocess, with synthetic data only."""
    with tempfile.TemporaryDirectory(prefix="goal5-owner-file-fixture-") as folder:
        root=Path(folder);source=root/"owner-input.json";target=root/"owner-output.json"
        envelope=dict(operation="project_owner_journey_exports",packet=packet,experiment=experiment,design=design,
                      g3_scope=scope,captures=captures,dependent_captures=dependent_captures)
        raw=json.dumps(envelope,separators=(",",":"),allow_nan=False).encode()
        source.write_bytes(raw);source.chmod(0o600)
        pin=sha256(raw).hexdigest()
        cli=Path(__file__).resolve().parent/"execution_workbench_g3_owner_cli.py"
        start=perf_counter_ns()
        proc=subprocess.run([sys.executable,str(cli),"--input",str(source),"--sha256",pin,"--output",str(target)],
                            capture_output=True,timeout=20,check=True)
        elapsed=perf_counter_ns()-start
        output=target.read_bytes();receipt=json.loads(output)
        assert not proc.stdout and not proc.stderr and stat.S_IMODE(target.stat().st_mode)==0o600
        assert source.read_bytes()==raw and b"PRIVATE-" not in output
        assert receipt==dict(protocol="goal5_owner_local_projection_file_v1",operation=envelope["operation"],
                             input_sha256=pin,result=expected)
        return dict(owner_cli_exact_parity=True,owner_cli_input_bytes=len(raw),owner_cli_output_bytes=len(output),
                    owner_cli_local_subprocess_ns=elapsed,owner_cli_private_file=True)


def evaluate(sources,*,owner_cli=False):
    p,e,_,d,g3=setup();_,_,_,rs=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rs]
    results=[]
    for rev,source in sources.items():
        for case in ("shared","single","separate"):
            scope=case_scope(g3,rev,case);plan=prepare_g3_cohort_review(p,e,d,scope)
            requests=[q for q in plan["source_requests"] if q["function"]!="entriesOfKinds"]
            inputs=dict(tables=tables(),requests=requests,cutoff=plan["cutoff"])
            native=replay(source,rev,inputs)
            mapped={b["opportunity_id"] for b in scope["bindings"]}
            base=[];manual=[];peak_raw=0;unique=0;excluded=0;reuse=0;baseline_ns=0;candidate_ns=0
            project=None;project_manual=None;rows_projected=0
            captures=[];dependent_captures=[];single_fingerprints=[]
            single_prepare=0;single_review=0
            for q in requests:
                raw=native["exports"][q["request_id"]];peak_raw+=len(raw)
                commitment=q["function"]=="listCommitments"
                selected=[r["id"] for r in raw if r["currency"]=="USD" and (r["opportunityId"] in mapped or r["id"] in ("unattributed","hold-3"))] if commitment else None
                t=perf_counter_ns()
                scoped=[r for r in raw if not commitment or (r["currency"]=="USD" and r["opportunityId"] in mapped)]
                chosen=[] if selected is None else [r for r in raw if r["id"] in set(selected)]
                cache={r["id"]:reference_projection(q,r) for r in [*scoped,*[r for r in chosen if r not in scoped]]}
                expected=money_export(q,[cache[r["id"]] for r in scoped],complete=True)
                if commitment:
                    c=_project_cost_owner_coverage(plan)["commitment_owner_projection"]
                    fields=dict(request_id=c["existing_request_id"],owner_projection_id=c["owner_projection_id"],
                        source_revision=c["revision"],source_blob=c["blob"],cutoff=c["cutoff"],captured_at=CAPTURE,
                        claimed_complete_history=False,rows=[cache[r["id"]] for r in chosen])
                    project_manual=dict(fields,export_fingerprint=_fingerprint(fields))
                baseline_ns+=perf_counter_ns()-t
                capture=dict(request_id=q["request_id"],native_rows=raw,captured_at=CAPTURE,claimed_complete_history=True,
                             **({"project_commitment_ids":selected} if commitment else {}))
                captures.append(capture)
                with patch.object(owner,"prepare_g3_cohort_review",wraps=owner.prepare_g3_cohort_review) as prep, \
                     patch.object(owner,"_review_journey_exports",wraps=owner._review_journey_exports) as review:
                    t=perf_counter_ns()
                    out=project_owner_journey_export(p,e,d,scope,q["request_id"],raw,CAPTURE,
                        claimed_complete_history=True,**({"project_commitment_ids":selected} if commitment else {}))
                    candidate_ns+=perf_counter_ns()-t
                    single_prepare+=prep.call_count;single_review+=review.call_count
                single_fingerprints.append(out["projection_fingerprint"])
                assert out["export"]==expected and "PRIVATE-" not in repr(out)
                assert out["distinct_rows_projected"]==len(cache)
                base.append(out["export"]);manual.append(expected);unique+=len(cache);excluded+=out["scope_excluded_rows"]
                rows_projected+=len(out["export"]["rows"])
                if commitment:
                    project=out["project_commitment_export"];assert project==project_manual
                    reuse+=len(scoped)+len(chosen)-len(cache);rows_projected+=len(project["rows"])
            prior=review_g3_journey_exports(p,e,d,scope,base,[])
            events=[];manual_events=[]
            for q in prior["dependent_event_requests"]:
                raw=native["events"][q["args"][0]];peak_raw+=len(raw)
                t=perf_counter_ns()
                expected=money_export(q,[reference_projection(q,r) for r in raw],complete=True)
                baseline_ns+=perf_counter_ns()-t
                dependent_captures.append(dict(fulfillment_id=q["args"][0],native_rows=raw,captured_at=CAPTURE,claimed_complete_history=True))
                with patch.object(owner,"prepare_g3_cohort_review",wraps=owner.prepare_g3_cohort_review) as prep, \
                     patch.object(owner,"_review_journey_exports",wraps=owner._review_journey_exports) as review:
                    t=perf_counter_ns()
                    out=project_owner_journey_export(p,e,d,scope,q["request_id"],raw,CAPTURE,
                        claimed_complete_history=True,prior_journey_exports=base)
                    candidate_ns+=perf_counter_ns()-t
                    single_prepare+=prep.call_count;single_review+=review.call_count
                single_fingerprints.append(out["projection_fingerprint"])
                assert out["export"]==expected and "PRIVATE-" not in repr(out)
                events.append(out["export"]);manual_events.append(expected)
                unique+=len(raw);rows_projected+=len(raw)
            with patch.object(owner,"prepare_g3_cohort_review",wraps=owner.prepare_g3_cohort_review) as prep, \
                 patch.object(owner,"_review_journey_exports",wraps=owner._review_journey_exports) as review:
                t=perf_counter_ns()
                batch=project_owner_journey_exports(p,e,d,scope,captures,dependent_captures=dependent_captures)
                batch_ns=perf_counter_ns()-t
                batch_prepare=prep.call_count;batch_review=review.call_count
            assert batch["base_exports"]==base and batch["event_exports"]==events and batch["project_commitment_export"]==project
            assert [r["projection_fingerprint"] for r in batch["capture_receipts"]]==single_fingerprints
            assert batch["native_rows_supplied"]==peak_raw and batch["distinct_rows_projected"]==unique and "PRIVATE-" not in repr(batch)
            assert batch_prepare==1 and batch_review==2 and single_prepare>batch_prepare and single_review>batch_review
            baseline=review_g3_cohort_evidence(p,e,d,scope,[],[],manual,manual_events,records,project_commitment_export=project_manual)
            result=review_g3_cohort_evidence(p,e,d,scope,[],[],base,events,records,project_commitment_export=project)
            assert baseline==result and not result["actual_receipts_authenticated"] and not result["execution_authorized"]
            assert set(native["exports"])=={q["request_id"] for q in requests}
            assert set(native["events"])=={q["args"][0] for q in prior["dependent_event_requests"]}
            file_metrics=file_projection(p,e,d,scope,captures,dependent_captures,batch) if owner_cli else {}
            results.append(dict(revision=rev,case=case,base_requests=len(requests),dependent_event_requests=len(events),
                source_sql_reads=native["sqlReads"],synthetic_seeded_rows=native["syntheticSeededRows"],raw_rows_supplied=peak_raw,
                distinct_rows_projected=unique,projected_row_instances=rows_projected,shared_commitment_projection_reuse=reuse,
                scope_excluded_rows=excluded,exact_export_and_join_parity=True,private_markers_exported=0,
                direct_projection_baseline_ns=baseline_ns,validated_single_callable_ns=candidate_ns,
                validated_batch_callable_ns=batch_ns,standalone_canonical_preparations=single_prepare,
                batch_canonical_preparations=batch_prepare,standalone_journey_validations=single_review,
                batch_journey_validations=batch_review,batch_exact_parity=True,**file_metrics))
    return dict(protocol="goal5_exact_native_journey_projection_fixture_v1",results=results,
        timing_limitation="Direct baseline projection only; timings are local fixture observations, not a comparable real-world labor measure. Single/batch call counts compare equivalent validated outputs.",
        actual_receipts_authenticated=False,production_database_tested=False,real_world_improvement_proven=False,
        actual_provider_calls=0,execution_authorized=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-native-dir",required=True);parser.add_argument("--new-native-dir",required=True)
    parser.add_argument("--owner-cli",action="store_true",help="Also exercise the exact private file-bound CLI on each synthetic native capture")
    args=parser.parse_args()
    print(json.dumps(evaluate(dict(zip(PINS,[args.old_native_dir,args.new_native_dir])),owner_cli=args.owner_cli),indent=2))
