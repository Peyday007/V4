"""Offline exact-source native ledger → G5 compatibility probe.

Call with the original, caller-supplied cashLedger.ts files at the two known
source pins. No fetching, actual database, provider, or commercial action.
Node's in-memory SQLite executes the actual owner writer/reader SQL through a
minimal fixture DB shim (not the production migration/driver).
"""
import argparse
import hashlib
import importlib.util
import json
import shutil
import subprocess
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import execution_workbench_g3 as candidate
from execution_intelligence import _fingerprint
from test_execution_workbench_cohort import fixture
from test_execution_workbench_g3 import setup, money_export

PINS = {
    candidate.G3_CURRENT_REVISION: "5f1af0fef7ab3faed80de97c0dd622ecf37e1fbf",
    candidate.G3_ISOLATED_03AF_REVISION: "4e49eef13f0ad2b85ed9a2dc245b6696eb4e3cdd",
}
KINDS=("CAPITAL_IN","CAPITAL_OUT","PIPELINE_AGREED","PIPELINE_RELEASED","CUSTOMER_PAYMENT",
       "SETTLEMENT","REFUND","COST","UNPAID_COMMITMENT","COMMITMENT_PAID",
       "COMMITMENT_RELEASED","RESERVE","RESERVE_RELEASE")
COST_KINDS={"COST","UNPAID_COMMITMENT","COMMITMENT_PAID","COMMITMENT_RELEASED"}
CASES=(None,"COST","CUSTOMER_PAYMENT","SETTLEMENT","REFUND","UNPAID_COMMITMENT","PROJECT_ONLY_COST")
DB = """
import { DatabaseSync } from 'node:sqlite';
export const fixtureDb = new DatabaseSync(':memory:');
export const calls = [];
export function getDb() {
  return {
    all: async (sql, params=[]) => {calls.push('all'); return fixtureDb.prepare(sql).all(...params);},
    run: async (sql, params=[]) => {calls.push('run'); return fixtureDb.prepare(sql).run(...params);}
  };
}
"""
UTIL = """
let n=0;
export function newId(prefix) {return prefix+'-'+(++n);}
export function nowIso() {return '2026-12-26T12:00:01.000Z';}
"""
PROBE = """
import fs from 'node:fs';
import {fixtureDb as db,calls} from './server/db/database.ts';
import {recordMoney,entriesOfKinds,totalsByKind,listMoneyEntries} from './server/repos/cashLedger.ts';
const input=JSON.parse(fs.readFileSync(0,'utf8'));
db.exec('CREATE TABLE cash_money_entries (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, opportunity_id TEXT, commitment_id TEXT, idempotency_key TEXT, payload_fingerprint TEXT, kind TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK(amount_cents>=0), currency TEXT NOT NULL, verified_reference TEXT, funds_available_at TEXT, occurred_at TEXT, note TEXT, recorded_by TEXT, created_at TEXT, UNIQUE(project_id,idempotency_key));');
for (const row of input.writes) {
  const result=await recordMoney(row);
  if(!result.ok || result.entry.amountCents!==row.amountCents)throw new Error('fixture writer did not retain exact amount');
}
const rows=await entriesOfKinds(input.scoped);
const totals=await totalsByKind(input.aggregate);
const projectRows=await listMoneyEntries(input.projectRows);
const extra={};
if(Array.isArray(input.additionalScoped)) {
  extra.additionalRows=[];
  for(const args of input.additionalScoped) extra.additionalRows.push(await entriesOfKinds(args));
}
console.log(JSON.stringify({rows,totals,projectRows,...extra,sqlReadCount:calls.filter(c=>c==='all').length,sqlWriteCount:calls.filter(c=>c==='run').length}));
"""


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()


def native_replay(source,revision,inputs):
    raw=Path(source).read_bytes()
    if blob(raw)!=PINS[revision]:
        raise ValueError("exact caller-supplied inspected native ledger blob required")
    with tempfile.TemporaryDirectory(prefix="g5-native-ledger-fixture-") as directory:
        root=Path(directory)
        (root/"server/repos").mkdir(parents=True)
        (root/"server/db").mkdir()
        (root/"server/repos/cashLedger.ts").write_bytes(raw)
        (root/"server/repos/util.ts").write_text(UTIL)
        (root/"server/db/database.ts").write_text(DB)
        (root/"probe.mjs").write_text(PROBE)
        # Fixed in-memory DB; no credential-bearing environment, user DB or
        # project path is passed to the exact-source child.
        node=shutil.which("node")
        if node is None:raise ValueError("local Node.js with node:sqlite and TypeScript stripping required")
        output=subprocess.run([node,"--no-warnings","probe.mjs"],cwd=root,
            input=json.dumps(inputs),text=True,capture_output=True,check=True,timeout=15,env={})
        return json.loads(output.stdout)


def inputs_for(case,cutoff):
    def write(key,kind,cents,opp="opp-one",project="fixture-project",currency="USD",
              occurred="2026-12-26T07:00:00.123-05:00"):
        return dict(projectId=project,opportunityId=opp,kind=kind,amountCents=cents,currency=currency,
            recordedBy="synthetic fixture",idempotencyKey=key,verifiedReference="fixture-"+key,
            fundsAvailableAt="2026-12-26T12:00:02.000Z" if kind=="SETTLEMENT" else None,occurredAt=occurred)
    writes=[write("all-"+kind,kind,0 if case==kind else 100+i) for i,kind in enumerate(KINDS)]
    writes.extend([write("future-cost","COST",777,occurred="2027-01-02T00:00:00Z"),
                   write("other-cost","COST",222,opp="opp-other"),
                   write("wrong-currency","COST",999,currency="EUR"),
                   write("wrong-project","COST",999,project="other-project")])
    if case=="PROJECT_ONLY_COST":writes.append(write("project-zero","COST",0,opp=None))
    return dict(writes=writes,scoped=dict(projectId="fixture-project",opportunityId="opp-one",
        currency="USD",kinds=list(candidate.KINDS)),aggregate=dict(projectId="fixture-project",currency="USD",asOf=cutoff),
        projectRows=dict(projectId="fixture-project",currency="USD",limit=2000))


def oracle(inputs):
    totals=defaultdict(int);scope=inputs["scoped"]
    boundary=datetime.fromisoformat(inputs["aggregate"]["asOf"].replace("Z","+00:00"))
    expected_scoped=[]
    for row in inputs["writes"]:
        if row["projectId"]!=scope["projectId"] or row["currency"]!=scope["currency"]:continue
        if row["opportunityId"]==scope["opportunityId"] and row["kind"] in scope["kinds"]:
            expected_scoped.append(row["idempotencyKey"])
        if datetime.fromisoformat(row["occurredAt"].replace("Z","+00:00"))<=boundary:
            totals[row["kind"]]+=row["amountCents"]
    return dict(totals),sorted(expected_scoped)


def projection(q,row):
    if q.get("owner_side_reference_identity_projection"):
        return candidate.project_g3_owner_money_row(q,row)
    result={k:row[k] for k in q["minimum_projection_fields"] if k in row}
    for raw,hashed in q["owner_side_sha256_fields"].items():
        value=row[raw]
        result[hashed]=None if value is None else hashlib.sha256(value.encode()).hexdigest()
    return result


def joined(module,p,e,d,scope,records,native,*,opportunity="opp-one",allocations=()):
    plan=module.prepare_g3_cohort_review(p,e,d,scope)
    q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and
           q["args"][0]["opportunityId"]==opportunity)
    empty=module.review_g3_cohort_evidence(p,e,d,scope,[],[],[],[],records)
    coverage=next(t["scope"]["owner_coverage"] for t in empty["review_tasks"]
                  if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
    total=coverage["project_total_request"];project=coverage["bounded_row_context"]
    payload=dict(request_id=total["request_id"],source_revision=total["revision"],source_blob=total["blob"],
        project_id=total["project_id"],currency=total["currency"],cutoff=total["cutoff"],
        captured_at="2027-01-02T12:00:00Z",claimed_complete_as_of=True,totals_by_kind=native["totals"])
    return module.review_g3_cohort_evidence(p,e,d,scope,[money_export(q,[projection(q,r) for r in native["rows"]])],
        list(allocations),[],[],records,project_total_export=dict(payload,export_fingerprint=_fingerprint(payload)),
        project_row_export=money_export(project,[projection(project,r) for r in native["projectRows"] if r["kind"] in COST_KINDS],complete=False))


def evaluate(sources,parent=None):
    p,e,_,d,g3=setup();_,_,_,rows=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    results=[]
    for revision,source in sources.items():
        scope=dict(g3,source_revision=revision)
        for case in CASES:
            inputs=inputs_for(case,e["closes_at"]);expected,keys=oracle(inputs)
            native=native_replay(source,revision,inputs)
            assert expected==native["totals"]
            assert keys==sorted(r["idempotencyKey"] for r in native["rows"])
            report=joined(candidate,p,e,d,scope,records,native)
            assert report["project_cost_total_review"]["supplied_totals_by_kind"]==expected
            assert report["money_review"]["row_count"]==len(keys)
            assert not report["actual_receipts_authenticated"] and not report["execution_authorized"]
            tasks=[t for t in report["review_tasks"] if t["action"]=="RECONCILE_G3_ZERO_AMOUNT_ROW"]
            assert len(tasks)==(0 if case is None else 1)
            if case is not None:
                assert report["conditional_comparison"] is None
            assert all(r["allocated_cents"]==0 for r in report["money_review"]["row_reviews"])
            before=None;parity=None
            if parent is not None:
                try:
                    prior=joined(parent,p,e,d,scope,records,native)
                except ValueError as err:
                    if case is None or str(err)!="positive exact safe integer G3 cents required":raise
                    before=False
                else:
                    before=True;parity=prior==report
            results.append(dict(revision=revision,case=case or "positive_control",oracle_exact=True,
                native_project_kinds=len(expected),native_scoped_rows=len(keys),native_sql_reads=native["sqlReadCount"],
                native_local_fixture_writes=native["sqlWriteCount"],parent_accepted=before,current_accepted=True,
                positive_control_exact=parity,zero_review_tasks=len(tasks),comparison_held=report["conditional_comparison"] is None))
    return dict(protocol="goal5_exact_native_ledger_zero_row_fixture_v1",results=results,
        actual_provider_calls=0,actual_receipts_authenticated=False,execution_authorized=False,
        production_database_tested=False,real_world_improvement_proven=False)


CLEARANCE_CASES=(None,"2026-12-26T07:00:02.123-05:00","2026-12-26T12:00:00",
                 "2026-12-26T12:00:00+24:00","2026-12-26T12:00:00.1234Z",
                 "2026-02-30T12:00:00Z","")


def evaluate_clearance(sources,parent=None):
    """Exact native reader of a malformed optional settlement timestamp."""
    p,e,_,d,g3=setup();_,_,_,rows=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    results=[]
    for revision,source in sources.items():
        scope=dict(g3,source_revision=revision)
        for i,clearance in enumerate(CLEARANCE_CASES):
            inputs=inputs_for(None,e["closes_at"])
            inputs["scoped"]["opportunityId"]="opp-two"
            for row in inputs["writes"]:
                if row["opportunityId"]=="opp-one":row["opportunityId"]="opp-two"
                if row["kind"]=="SETTLEMENT":
                    row["fundsAvailableAt"]=clearance;row["amountCents"]=5000
            expected,keys=oracle(inputs)
            native=native_replay(source,revision,inputs)
            assert expected==native["totals"] and keys==sorted(r["idempotencyKey"] for r in native["rows"])
            settlement=next(r for r in native["rows"] if r["kind"]=="SETTLEMENT")
            cost=next(r for r in native["rows"] if r["idempotencyKey"]=="all-COST")
            assert settlement["fundsAvailableAt"]==clearance
            allocations=[dict(row_id=settlement["id"],unit_id="v1",amount_cents=5000,allocation_receipt_id="fixture-settle"),
                         dict(row_id=cost["id"],unit_id="v1",amount_cents=100,allocation_receipt_id="fixture-cost")]
            def run(module):
                return joined(module,p,e,d,scope,records,native,opportunity="opp-two",allocations=allocations)
            report=run(candidate)
            assert report["project_cost_total_review"]["supplied_totals_by_kind"]==expected
            assert report["money_review"]["row_count"]==len(keys)
            money=report["money_review"];u=next(u for u in money["units"] if u["unit_id"]=="v1")
            assert u["context_allocated_cents"]["COST"]==100
            held=next(r for r in money["row_reviews"] if r["row_id"]==settlement["id"])
            tasks=[t for t in report["review_tasks"] if t["action"]=="RECONCILE_RECEIPT_WINDOW_ATTRIBUTION" and t["scope"]["row_id"]==settlement["id"]]
            invalid=i>=2
            if invalid:
                assert "CLEARANCE_TIME_INVALID" in held["flags"] and held["funds_available_at"]==clearance
                assert u["held_allocated_cents"]["SETTLEMENT"]==5000 and u["context_allocated_cents"]["SETTLEMENT"] is None
                assert len(tasks)==1 and report["conditional_comparison"] is None
            assert not report["actual_receipts_authenticated"] and not report["execution_authorized"]
            before=None;parity=None
            if parent is not None:
                try:prior=run(parent)
                except ValueError as err:
                    if not invalid or not any(x in str(err) for x in ("native money instant","native money offset")):raise
                    before=False
                else:
                    before=True;parity=prior==report
            results.append(dict(revision=revision,case=("missing_control" if i==0 else "valid_offset_control" if i==1 else "invalid_"+str(i)),
                raw_clearance=clearance,oracle_exact=True,native_scoped_rows=len(keys),native_sql_reads=native["sqlReadCount"],
                native_local_fixture_writes=native["sqlWriteCount"],parent_accepted=before,current_accepted=True,
                control_exact=parity,invalid_clearance=invalid,settlement_held=u["held_allocated_cents"]["SETTLEMENT"],
                window_tasks=len(tasks),comparison_held=report["conditional_comparison"] is None))
    return dict(protocol="goal5_exact_native_ledger_invalid_clearance_fixture_v1",results=results,
        actual_provider_calls=0,actual_receipts_authenticated=False,execution_authorized=False,
        production_database_tested=False,real_world_improvement_proven=False)


REFERENCE_CASES=(None,"","fixture-exact-reference")


def evaluate_missing_reference(sources,parent=None):
    """Exact native optional provider references, not authenticated receipts."""
    p,e,_,d,g3=setup();_,_,_,rows=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    results=[]
    for revision,source in sources.items():
        scope=dict(g3,source_revision=revision)
        for kind in ("CUSTOMER_PAYMENT","SETTLEMENT"):
            for reference in REFERENCE_CASES:
                inputs=inputs_for(None,e["closes_at"])
                inputs["scoped"]["opportunityId"]="opp-two"
                for row in inputs["writes"]:
                    if row["opportunityId"]=="opp-one":row["opportunityId"]="opp-two"
                    if row["kind"]==kind:
                        row["verifiedReference"]=reference;row["amountCents"]=5000
                expected,keys=oracle(inputs)
                native=native_replay(source,revision,inputs)
                assert expected==native["totals"] and keys==sorted(r["idempotencyKey"] for r in native["rows"])
                source_row=next(r for r in native["rows"] if r["kind"]==kind)
                assert source_row["verifiedReference"]==reference
                cost=next(r for r in native["rows"] if r["idempotencyKey"]=="all-COST")
                allocations=[dict(row_id=source_row["id"],unit_id="v1",amount_cents=5000,allocation_receipt_id="fixture-receipt"),
                             dict(row_id=cost["id"],unit_id="v1",amount_cents=100,allocation_receipt_id="fixture-cost")]
                def run(module):
                    return joined(module,p,e,d,scope,records,native,opportunity="opp-two",allocations=allocations)
                report=run(candidate)
                assert report["project_cost_total_review"]["supplied_totals_by_kind"]==expected
                assert report["money_review"]["row_count"]==len(keys)
                money=report["money_review"];u=next(u for u in money["units"] if u["unit_id"]=="v1")
                assert u["context_allocated_cents"]["COST"]==100
                r=next(r for r in money["row_reviews"] if r["row_id"]==source_row["id"])
                tasks=[t for t in report["review_tasks"] if t["action"]=="RECONCILE_MONEY_RECEIPT_IDENTITY"
                       and t["scope"]["row_ids"]==[source_row["id"]]]
                missing=reference is None or reference==""
                if missing:
                    flag="VERIFIED_REFERENCE_MISSING" if reference is None else "VERIFIED_REFERENCE_EMPTY"
                    assert flag in r["flags"] and u["held_allocated_cents"][kind]==5000
                    assert u["context_allocated_cents"][kind] is None
                    assert len(tasks)==1 and report["conditional_comparison"] is None
                    assert tasks[0]["scope"]["identity_sha256"]==(None if reference is None else hashlib.sha256(b"").hexdigest())
                    assert tasks[0]["scope"]["rows"][0]["row_fingerprint"]==r["row_fingerprint"]
                else:
                    assert u["context_allocated_cents"][kind]==5000 and not tasks
                assert not report["actual_receipts_authenticated"] and not report["execution_authorized"]
                before=None;parity=None
                if parent is not None:
                    prior=run(parent);before=prior["conditional_comparison"] is None;parity=prior==report
                    if missing:assert not before
                    else:assert parity
                results.append(dict(revision=revision,kind=kind,case="null" if reference is None else "empty" if missing else "valid_control",
                    native_scoped_rows=len(keys),oracle_exact=True,native_sql_reads=native["sqlReadCount"],
                    native_local_fixture_writes=native["sqlWriteCount"],missing_reference=missing,
                    parent_comparison_held=before,current_comparison_held=report["conditional_comparison"] is None,
                    held_cents=u["held_allocated_cents"][kind],identity_tasks=len(tasks),control_exact=parity))
    return dict(protocol="goal5_exact_native_ledger_missing_reference_fixture_v1",results=results,
        actual_provider_calls=0,actual_receipts_authenticated=False,execution_authorized=False,
        production_database_tested=False,real_world_improvement_proven=False)


TRIM_CASES=(
    ("spaces_only","   ",None,None),
    ("unicode_only","\u00a0\ufeff\t",None,None),
    ("native_trim_collision","\tprovider-fixture\t","provider-fixture","provider-fixture"),
    ("single_padded_valid","\u00a0provider-fixture\u2028",None,"provider-fixture"),
    ("distinct_internal_space","provider fixture","providerfixture","provider fixture"),
)


def evaluate_trimmed_reference(sources,parent=None):
    """Real native writer accepts the fixture variants; no original receipts."""
    p,e,_,d,g3=setup();_,_,_,rows=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    results=[]
    for revision,source in sources.items():
        legacy_scope=dict(g3,source_revision=revision)
        scope=dict(legacy_scope,reference_identity_projection=candidate.REFERENCE_IDENTITY_PROJECTION)
        for kind in ("CUSTOMER_PAYMENT","SETTLEMENT"):
            for case,raw,second,canonical in TRIM_CASES:
                inputs=inputs_for(None,e["closes_at"])
                inputs["scoped"]["opportunityId"]="opp-two"
                for row in inputs["writes"]:
                    if row["opportunityId"]=="opp-one":row["opportunityId"]="opp-two"
                    if row["kind"]==kind:
                        row["verifiedReference"]=raw;row["amountCents"]=5000
                if second is not None:
                    base=next(r for r in inputs["writes"] if r["kind"]==kind)
                    inputs["writes"].append(dict(base,verifiedReference=second,idempotencyKey="raw-variant-fixture"))
                expected,keys=oracle(inputs)
                native=native_replay(source,revision,inputs)
                assert expected==native["totals"] and keys==sorted(r["idempotencyKey"] for r in native["rows"])
                row=next(r for r in native["rows"] if r["kind"]==kind and r["verifiedReference"]==raw)
                cost=next(r for r in native["rows"] if r["idempotencyKey"]=="all-COST")
                allocations=[dict(row_id=row["id"],unit_id="v1",amount_cents=5000,allocation_receipt_id="fixture-receipt"),
                             dict(row_id=cost["id"],unit_id="v1",amount_cents=100,allocation_receipt_id="fixture-cost")]
                report=joined(candidate,p,e,d,scope,records,native,opportunity="opp-two",allocations=allocations)
                assert report["project_cost_total_review"]["supplied_totals_by_kind"]==expected
                money=report["money_review"];u=next(u for u in money["units"] if u["unit_id"]=="v1")
                r=next(r for r in money["row_reviews"] if r["row_id"]==row["id"])
                assert r["raw_reference_sha256"]==hashlib.sha256(raw.encode()).hexdigest()
                assert r["reference_identity_sha256"]==(None if canonical is None else hashlib.sha256(canonical.encode()).hexdigest())
                assert u["context_allocated_cents"]["COST"]==100 and money["row_count"]==len(keys)
                tasks=[t for t in report["review_tasks"] if t["action"]=="RECONCILE_MONEY_RECEIPT_IDENTITY"
                       and row["id"] in t["scope"]["row_ids"]]
                hold=canonical is None or case=="native_trim_collision"
                if hold:
                    assert len(tasks)==1 and report["conditional_comparison"] is None
                    assert u["held_allocated_cents"][kind]==5000 and u["context_allocated_cents"][kind] is None
                    assert len(tasks[0]["scope"]["row_ids"])==(2 if case=="native_trim_collision" else 1)
                else:
                    assert not tasks and u["context_allocated_cents"][kind]==5000
                assert not report["actual_receipts_authenticated"] and not report["execution_authorized"]
                prior_held=None;control_comparison_exact=None;old_scope_exact=None
                if parent is not None:
                    prior=joined(parent,p,e,d,legacy_scope,records,native,opportunity="opp-two",allocations=allocations)
                    current_raw=joined(candidate,p,e,d,legacy_scope,records,native,opportunity="opp-two",allocations=allocations)
                    prior_held=prior["conditional_comparison"] is None
                    old_scope_exact=prior==current_raw;assert old_scope_exact
                    if hold:assert not prior_held
                    else:
                        control_comparison_exact=prior["conditional_comparison"]==report["conditional_comparison"]
                        assert control_comparison_exact
                results.append(dict(revision=revision,kind=kind,case=case,oracle_exact=True,native_scoped_rows=len(keys),
                    native_sql_reads=native["sqlReadCount"],native_local_fixture_writes=native["sqlWriteCount"],
                    parent_comparison_held=prior_held,current_comparison_held=report["conditional_comparison"] is None,
                    identity_tasks=len(tasks),held_cents=u["held_allocated_cents"][kind],raw_scope_full_report_exact=old_scope_exact,
                    valid_control_comparison_exact=control_comparison_exact))
    return dict(protocol="goal5_exact_native_ledger_trimmed_reference_fixture_v1",results=results,
        actual_provider_calls=0,actual_receipts_authenticated=False,execution_authorized=False,
        production_database_tested=False,real_world_improvement_proven=False)


def evaluate_owner_money(sources,parent=None):
    """Actual pinned native-reader capture to owner money batch/file parity."""
    from execution_workbench_g3_owner_exports import project_owner_money_exports
    from execution_workbench_g3_owner_cli import project_file
    from unittest.mock import patch
    import execution_workbench_g3_owner_exports as owner
    import stat
    if parent is not None:raise ValueError("owner money benchmark requires current exact adapter only")
    p,e,_,d,g3=setup();_,_,_,rows=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    results=[]
    for revision,source in sources.items():
        scope=dict(g3,source_revision=revision,reference_identity_projection=candidate.REFERENCE_IDENTITY_PROJECTION)
        plan=candidate.prepare_g3_cohort_review(p,e,d,scope)
        q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        coverage=candidate._project_cost_owner_coverage(plan);project=coverage["bounded_row_context"];total=coverage["project_total_request"]
        for case in CASES:
            inputs=inputs_for(case,e["closes_at"]);native=native_replay(source,revision,inputs)
            expected,keys=oracle(inputs)
            assert expected==native["totals"] and keys==sorted(r["idempotencyKey"] for r in native["rows"])
            selected=[r for r in native["projectRows"] if r["kind"] in COST_KINDS]
            captures=[dict(request_id=q["request_id"],native_rows=native["rows"],captured_at="2027-01-02T12:00:00Z",claimed_complete_history=True)]
            pc=dict(request_id=project["request_id"],native_rows=native["projectRows"],captured_at="2027-01-02T12:00:00Z",
                    selected_cost_ids=[r["id"] for r in selected])
            def direct(spec,row):
                hashes=spec["owner_side_sha256_fields"];identity="verifiedReferenceIdentitySha256"
                result={k:row[k] for k in spec["minimum_projection_fields"] if k not in hashes.values() and k!=identity}
                for k,v in hashes.items():
                    result[v]=None if row[k] is None else hashlib.sha256(row[k].encode()).hexdigest()
                norm=None if row["verifiedReference"] is None else row["verifiedReference"].strip(candidate._ECMASCRIPT_TRIM)
                result[identity]=None if not norm else hashlib.sha256(norm.encode()).hexdigest()
                return result
            with patch.object(owner,"prepare_g3_cohort_review",wraps=owner.prepare_g3_cohort_review) as prep:
                out=project_owner_money_exports(p,e,d,scope,captures,project_cost_capture=pc)
                assert prep.call_count==1
            assert out["money_exports"]==[money_export(q,[direct(q,r) for r in native["rows"]])]
            assert out["project_row_export"]==money_export(project,[direct(project,r) for r in selected],complete=False)
            payload=dict(request_id=total["request_id"],source_revision=total["revision"],source_blob=total["blob"],
                project_id=total["project_id"],currency=total["currency"],cutoff=total["cutoff"],
                captured_at="2027-01-02T12:00:00Z",claimed_complete_as_of=True,totals_by_kind=native["totals"])
            report=candidate.review_g3_cohort_evidence(p,e,d,scope,out["money_exports"],[],[],[],records,
                project_total_export=dict(payload,export_fingerprint=_fingerprint(payload)),project_row_export=out["project_row_export"])
            baseline=joined(candidate,p,e,d,scope,records,native)
            assert report==baseline and not report["actual_receipts_authenticated"] and not report["execution_authorized"]
            with tempfile.TemporaryDirectory(prefix="goal5-money-owner-fixture-") as directory:
                root=Path(directory);source_path=root/"owner.json";dest=root/"projection.json"
                body=dict(operation="project_owner_money_exports",packet=p,experiment=e,design=d,g3_scope=scope,
                    captures=captures,project_cost_capture=pc)
                raw=json.dumps(body,separators=(",",":"),allow_nan=False).encode();source_path.write_bytes(raw);source_path.chmod(0o600)
                pin=hashlib.sha256(raw).hexdigest()
                receipt=project_file(source_path,pin,dest)
                assert receipt["result"]==out and json.loads(dest.read_bytes())==receipt
                assert stat.S_IMODE(dest.stat().st_mode)==0o600 and source_path.read_bytes()==raw
            results.append(dict(revision=revision,case=case,oracle_exact=True,scoped_rows=len(native["rows"]),
                project_sample_rows=len(native["projectRows"]),project_selected_cost_rows=len(selected),
                project_unselected_rows=out["project_unselected_rows"],canonical_preparations=1,native_sql_reads=native["sqlReadCount"],
                native_local_fixture_writes=native["sqlWriteCount"],exact_direct_export_full_join_file_parity=True,
                project_history_claimed_complete=False,actual_receipts_authenticated=False))
    return dict(protocol="goal5_exact_native_money_owner_batch_fixture_v1",results=results,
        actual_provider_calls=0,actual_receipts_authenticated=False,execution_authorized=False,
        production_database_tested=False,real_world_improvement_proven=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-native",required=True);parser.add_argument("--new-native",required=True)
    parser.add_argument("--parent-module",help="Optional exact pre-change adapter file")
    parser.add_argument("--mode",choices=("zero","clearance","missing-reference","trimmed-reference","owner-money"),default="zero")
    args=parser.parse_args()
    parent=None
    if args.parent_module:
        if args.mode=="owner-money":raise ValueError("owner money mode uses current exact adapter")
        # Only the inspected immediate parent can be executed here.
        expected_parent={"zero":"4594482bd43dd0ac236477cfed175f297a2d257d",
                         "clearance":"60ae72afba10fca64a128fb580fe2c9ac9d6ee7a",
                         "missing-reference":"33dc2da84f84b86600af4c31635a51009ce0f783",
                         "trimmed-reference":"62b34bb0ab2770946a41e96fbcc6208433d9c8c0"}[args.mode]
        if blob(Path(args.parent_module).read_bytes())!=expected_parent:
            raise ValueError("exact inspected parent adapter required")
        spec=importlib.util.spec_from_file_location("g5_native_parent",args.parent_module)
        parent=importlib.util.module_from_spec(spec);spec.loader.exec_module(parent)
    evaluate_mode={"zero":evaluate,"clearance":evaluate_clearance,"missing-reference":evaluate_missing_reference,"trimmed-reference":evaluate_trimmed_reference,"owner-money":evaluate_owner_money}[args.mode]
    print(json.dumps(evaluate_mode(dict(zip(PINS,[args.old_native,args.new_native])),parent),indent=2))
