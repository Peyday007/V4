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
