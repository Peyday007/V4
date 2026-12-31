"""Held-out controlled fixture transport: no external source research."""
import copy
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from test_execution_workbench import request,run
from test_execution_workbench_scope_adjudication import CASES
from test_execution_workbench_sources import A,B,Reader
from test_execution_intake import raw,sha
import execution_workbench_sources as sources
import execution_workbench_source_population as p

CAPTURED="2026-12-25T12:30:00Z"
BODY="Synthetic terms. A separate question must determine scope."


def fixture():
    cases=[]
    for index,(name,buyer,offer,_) in enumerate(CASES):
        req=request(name,buyer,offer)
        tasks=run(req)["next_tasks"]
        ds=[{"task_id":t["task_id"],"alternative":None,"urls":[A] if j==0 else [A,B]}
            for j,t in enumerate(tasks[:2])]
        cases.append(dict(case_id=f"fixture-{index}",request=req,directives=ds))
    return cases


def captures(plan,reader):
    rows=[]
    for group in plan["groups"]:
        try:
            body=reader.read({"kind":"web","url":group["url"]},None)
            row=dict(text=body,text_sha256=sources._page_digest(body),error=None)
        except ValueError as exc:
            row=dict(text=None,text_sha256=None,error=str(exc))
        rows.append(dict(group_id=group["group_id"],**row))
    return rows


def ingest(cases,plan,rows):
    return p.import_source_population_snapshots(cases,plan,rows,expected_plan_fingerprint=plan["plan_fingerprint"],
                                                captured_at=CAPTURED)


class SourcePopulation(unittest.TestCase):
    def test_exact_ordinary_collection_parity_and_measured_reader_reduction(self):
        cases=fixture()
        for values in ({A:BODY,B:"Synthetic alternative terms."},{A:BODY,B:None}):
            baseline_reader=Reader(values);baseline=[]
            with patch.object(sources,"datetime") as stamp:
                stamp.now.return_value=datetime.fromisoformat(CAPTURED.replace("Z","+00:00"))
                for c in cases:
                    baseline.append(sources.collect(c["request"],c["directives"],reader=baseline_reader,
                                      capture_origin="IMPORTED_EXPLICIT_SNAPSHOT"))
            plan=p.prepare_source_population(cases)
            reader=Reader(values)
            rows=captures(plan,reader)
            output=ingest(cases,plan,rows)
            self.assertEqual([r["collection"] for r in output["cases"]],baseline)
            self.assertEqual(len(baseline_reader.reads),8);self.assertEqual(len(reader.reads),2)
            self.assertEqual(plan["separate_case_url_count"],8)
            self.assertEqual(plan["shared_group_count"],2)
            self.assertEqual(plan["avoided_duplicate_context_captures"],6)
            self.assertEqual(sum(len(g["consumers"]) for g in plan["groups"]),12)
            self.assertEqual(output["source_reads"],0)
            self.assertFalse(output["execution_authorized"])
            self.assertFalse(output["source_context_authenticated"])
            self.assertEqual(output["missing_group_count"],int(values[B] is None))
            for c,row in zip(cases,output["cases"],strict=True):
                collection=row["collection"]
                verified=sources.review(c["request"],c["directives"],collection,[],
                                        expected_fingerprint=collection["collection_fingerprint"])
                self.assertEqual(len(verified["unreviewed"])+len(verified["missing_reads"]),3)
                self.assertEqual(verified["findings"],[])
            saved=copy.deepcopy(output["cases"][1]);output["cases"][0]["collection"]["pages"][0]["text"]="Changed"
            self.assertEqual(output["cases"][1],saved)

    def test_boundary_isolation_and_invalid_case_retained(self):
        cases=fixture()
        cases[1]["request"]["as_of"]="2026-12-25T14:00:00Z"
        cases[2]["request"]["origin"]="OWNER_SUPPLIED"  # synthetic interface assertion only
        for directive,task in zip(cases[2]["directives"],run(cases[2]["request"])["next_tasks"][:2],strict=True):
            directive["task_id"]=task["task_id"]
        cases[3]["directives"][0]["urls"]=["https://private.internal/terms"]
        plan=p.prepare_source_population(cases)
        self.assertEqual(plan["intake_error_count"],1)
        self.assertEqual(len(plan["groups"]),6)
        self.assertEqual([r["case_id"] for r in plan["cases"]],[c["case_id"] for c in cases])
        self.assertEqual(plan["cases"][3]["status"],"INTAKE_ERROR")
        self.assertEqual(len({(g["origin"],g["as_of"],g["url"]) for g in plan["groups"]}),6)
        out=ingest(cases,plan,captures(plan,Reader({A:BODY,B:"Other terms"})))
        self.assertEqual(out["intake_error_count"],1)
        self.assertIsNone(out["cases"][3]["collection"])
        self.assertEqual(out["cases"][3]["error"],plan["cases"][3]["error"])
        self.assertEqual(out["status"],"PARTIAL_INTAKE")
        self.assertEqual(out["source_reads"],0)

    def test_snapshot_exact_binding_and_missing_never_silent(self):
        cases=fixture();plan=p.prepare_source_population(cases)
        rows=captures(plan,Reader({A:BODY,B:None}))
        bad=copy.deepcopy(rows);bad[0]["text"]="Altered"
        for data in (rows[:-1],rows+[rows[0]],bad,[dict(rows[0],group_id="0"*64),rows[1]],
                     [dict(rows[0],error="Ambiguous"),rows[1]]):
            with self.assertRaises(ValueError):ingest(cases,plan,data)
        forged=copy.deepcopy(plan);forged["groups"][0]["consumers"].clear()
        forged["plan_fingerprint"]=p._fingerprint({k:v for k,v in forged.items() if k!="plan_fingerprint"})
        with self.assertRaises(ValueError):ingest(cases,forged,rows)
        with self.assertRaises(ValueError):
            p.import_source_population_snapshots(cases,plan,rows,expected_plan_fingerprint="0"*64,captured_at=CAPTURED)
        with self.assertRaises(ValueError):
            p.import_source_population_snapshots(cases,plan,rows,expected_plan_fingerprint=plan["plan_fingerprint"],
                                                 captured_at="2026-12-26T00:00:00Z")
        with self.assertRaises(ValueError):p.prepare_source_population([cases[0],cases[0]])
        with self.assertRaises(ValueError):p.prepare_source_population([])

    def test_offline_cli_exact_pins_and_atomic_private_no_clobber(self):
        from execution_workbench_cli import dispatch
        cases=fixture()
        envelope={"operation":"prepare_source_population","cases":cases}
        plan=dispatch(envelope)
        rows=captures(plan,Reader({A:BODY,B:None}))
        import_envelope=dict(operation="import_source_population_snapshots",cases=cases,plan=plan,
                             snapshots=rows,expected_plan_fingerprint=plan["plan_fingerprint"],captured_at=CAPTURED)
        self.assertEqual(dispatch(import_envelope),ingest(cases,plan,rows))
        from execution_workbench_cli import __file__ as cli
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);ip=root/"in.json";op=root/"out.json"
            ip.write_bytes(raw(import_envelope))
            args=[sys.executable,cli,"--input",str(ip),"--output",str(op),"--sha256",sha(ip.read_bytes())]
            result=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(result.returncode,1,result.stderr)
            receipt=json.loads(op.read_bytes())
            self.assertEqual(receipt["result"],ingest(cases,plan,rows))
            self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
            saved=op.read_bytes()
            self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
            self.assertEqual(op.read_bytes(),saved)

class CommonCapturePopulation(unittest.TestCase):
    def mixed_cutoffs(self):
        cases=fixture()
        for c,cutoff in zip(cases,("2026-12-25T12:31:00Z","2026-12-25T14:17:00Z",
                "2026-12-26T03:00:00Z","2026-12-27T20:45:00Z"),strict=True):
            c["request"]["as_of"]=cutoff
        return cases

    def test_common_capture_deduplicates_only_exact_page_context_not_review(self):
        from test_execution_workbench_source_population_review import note_for,apply
        for missing in (False,True):
            for invalid in (False,True):
                with self.subTest(missing=missing,invalid=invalid):
                    cases=self.mixed_cutoffs()
                    if invalid:cases[-1]["directives"][0]["urls"]=["https://private.internal/terms"]
                    values={A:BODY,B:None if missing else "Synthetic alternative terms."}
                    baseline=p.prepare_source_population(cases)
                    plan=p.prepare_source_population(cases,common_captured_at=CAPTURED)
                    self.assertEqual(len(baseline["groups"]),6 if invalid else 8)
                    self.assertEqual(len(plan["groups"]),2)
                    self.assertEqual(plan["common_captured_at"],CAPTURED)
                    self.assertEqual([r["packet"] for r in plan["cases"]],[r["packet"] for r in baseline["cases"]])
                    self.assertEqual({g["url"] for g in plan["groups"]},{A,B})
                    valid=cases[:-1] if invalid else cases
                    expected={c["case_id"]:c["request"]["as_of"] for c in valid}
                    for g in plan["groups"]:
                        self.assertEqual(set(g["assessment_cutoffs"]),set(expected.values()))
                        self.assertEqual({r["case_id"]:r["as_of"] for r in g["consumers"]},expected)
                        self.assertEqual(g["common_captured_at"],CAPTURED)
                    br=Reader(values);nr=Reader(values)
                    raw_old=captures(baseline,br);raw_new=captures(plan,nr)
                    old=ingest(cases,baseline,raw_old);new=ingest(cases,plan,raw_new)
                    self.assertEqual(len(nr.reads),2)
                    self.assertEqual(new["cases"],old["cases"])
                    self.assertEqual(new["missing_group_count"],int(missing))
                    self.assertEqual(old["missing_group_count"],(3 if invalid else 4)*int(missing))
                    ow=p.prepare_source_population_review(cases,baseline,old,expected_population_fingerprint=old["population_fingerprint"])
                    nw=p.prepare_source_population_review(cases,plan,new,expected_population_fingerprint=new["population_fingerprint"])
                    self.assertEqual((ow["shared_page_count"],nw["shared_page_count"]),((3 if invalid else 4)*(2-int(missing)),2-int(missing)))
                    self.assertEqual(nw["cases"],ow["cases"])
                    def ordered(ws,common=False):
                        rows=[]
                        for g in ws["groups"]:
                            for r in g["obligations"]:
                                row=dict(r)
                                if common:self.assertEqual(row.pop("as_of"),expected[row["case_id"]])
                                rows.append(row)
                        return sorted(rows,key=lambda r:(r["case_id"],r.get("review_id",""),r["work_id"],r["url"]))
                    self.assertEqual(ordered(nw,True),ordered(ow))
                    for k in ("review_obligation_count","missing_obligation_count","unassigned_pending_task_count"):
                        self.assertEqual(nw[k],ow[k])
                    self.assertLess(nw["shared_page_body_bytes"],ow["shared_page_body_bytes"])
                    subs=[dict(case_id=r["case_id"],notes=[note_for(r,c)],recheck_by="2027-01-01T00:00:00Z")
                          for r,c in zip(new["cases"],["SUPPORTS_CONTEXT","CONTRADICTS","PARTIAL","UNKNOWN"],strict=True)
                          if r["status"]=="CONTEXT_ONLY"]
                    ai=apply(cases,baseline,old,ow,subs);bi=apply(cases,plan,new,nw,subs)
                    self.assertEqual(ai["cases"],bi["cases"])
                    self.assertFalse(bi["execution_authorized"])
                    self.assertFalse(bi["independent_review_authenticated"])

    def test_exact_common_timestamp_origin_and_cli_envelope(self):
        from execution_workbench_cli import dispatch
        cases=self.mixed_cutoffs()
        cases[2]["request"]["origin"]="OWNER_SUPPLIED"  # fixture assertion only
        for d,t in zip(cases[2]["directives"],run(cases[2]["request"])["next_tasks"][:2],strict=True):d["task_id"]=t["task_id"]
        base=p.prepare_source_population(cases)
        plan=p.prepare_source_population(cases,common_captured_at=CAPTURED)
        self.assertEqual(len(plan["groups"]),4)
        self.assertEqual(len({(g["origin"],g["url"]) for g in plan["groups"]}),4)
        self.assertEqual(base,p.prepare_source_population(cases))
        self.assertEqual(plan,dispatch(dict(operation="prepare_source_population",cases=cases,common_captured_at=CAPTURED)))
        rows=captures(plan,Reader({A:BODY,B:"Synthetic terms."}))
        good=ingest(cases,plan,rows)
        envelope=dict(operation="import_source_population_snapshots",cases=cases,plan=plan,snapshots=rows,
                      expected_plan_fingerprint=plan["plan_fingerprint"],captured_at=CAPTURED)
        self.assertEqual(dispatch(envelope),good)
        for bad in (None,False,"not-a-date","2026-12-25T12:32:00Z"):
            with self.assertRaises(ValueError):p.prepare_source_population(cases,common_captured_at=bad)
        for bad in ("2026-12-25T12:29:00Z","2026-12-25T12:31:00Z"):
            with self.assertRaises(ValueError):dispatch(dict(envelope,captured_at=bad))
        cutoff,group_cutoffs,scope=copy.deepcopy(plan),copy.deepcopy(plan),copy.deepcopy(plan)
        cutoff["groups"][0]["consumers"][0]["as_of"]="2026-12-25T12:30:00Z"
        group_cutoffs["groups"][0]["assessment_cutoffs"].pop()
        scope["groups"][0]["consumers"][0]["scope_fingerprint"]="0"*64
        for mutated in (dict(plan,common_captured_at="2026-12-25T12:29:00Z"),cutoff,group_cutoffs,scope):
            mutated["plan_fingerprint"]=p._fingerprint({k:v for k,v in mutated.items() if k!="plan_fingerprint"})
            with self.assertRaises(ValueError):ingest(cases,mutated,rows)
        for bad in (rows[:-1],rows+[rows[0]], [dict(rows[0],text="changed"),*rows[1:]]):
            with self.assertRaises(ValueError):ingest(cases,plan,bad)
