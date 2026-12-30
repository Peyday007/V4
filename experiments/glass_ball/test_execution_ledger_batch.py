"""Explicit multi-case historical/synthetic research-only intake controls."""
import copy
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import execution_intelligence as e
from test_execution_intake import audit, ledger, raw, sha


def fixture():
    state=ledger()
    book=state["investigations"]
    for name in ("second","broken"):
        book["candidates"][name]={}
        copy_dossiers=copy.deepcopy(book["dossiers"]["venue"])
        for d in copy_dossiers:
            d["candidate"]["name"]=name
            d["frame"]["business"]="Explicit synthetic "+name
        book["dossiers"][name]=copy_dossiers
    del book["dossiers"]["broken"][-1]["findings"][0]["scope"]
    return raw(state)


class LedgerBatch(unittest.TestCase):
    def test_exact_public_single_parity_one_ledger_and_gb1_parse(self):
        b=fixture(); a=raw(audit(b))
        kwargs=dict(expected_ledger_sha256=sha(b),gb1_result_bytes=a,expected_gb1_sha256=sha(a))
        ids=["second","venue"]
        expected=[e.ledger_research_intake(b,c,**kwargs) for c in ids]
        with patch.object(e,"_exact_json",wraps=e._exact_json) as parser:
            out=e.ledger_research_intake_batch(b,ids,**kwargs)
        self.assertEqual(parser.call_count,2)
        self.assertEqual([r["result"] for r in out["cases"]],expected)
        self.assertEqual([r["candidate"] for r in out["cases"]],ids)
        self.assertEqual(out["context_count"],2)
        self.assertEqual(out["intake_error_count"],0)
        self.assertEqual(out["status"],"CONTEXT_ONLY")
        self.assertIsNone(out["selection"])
        self.assertFalse(out["qualification_authenticated"])
        self.assertFalse(out["execution_authorized"])
        self.assertEqual(out["batch_fingerprint"],e._fingerprint({k:v for k,v in out.items() if k!="batch_fingerprint"}))
        # No shared GB1 objective or mutable frame/reference between output rows.
        out["cases"][0]["result"]["gb1_context"]["objective_contract"]["target"]="changed"
        out["cases"][0]["result"]["original_frame"]["business"]="changed"
        out["cases"][0]["result"]["source_references"][0]["scope"]="changed"
        self.assertEqual(out["cases"][1]["result"],expected[1])

    def test_invalid_individual_cases_visible_in_order_not_rejection(self):
        b=fixture(); ids=["broken","second","not-supplied","venue"]
        with patch.object(e,"_exact_json",wraps=e._exact_json) as parser:
            out=e.ledger_research_intake_batch(b,ids,expected_ledger_sha256=sha(b))
        self.assertEqual(parser.call_count,1)
        self.assertEqual(out["status"],"PARTIAL_INTAKE")
        self.assertEqual(out["case_count"],4)
        self.assertEqual(out["context_count"],2)
        self.assertEqual(out["intake_error_count"],2)
        self.assertEqual([r["candidate"] for r in out["cases"]],ids)
        self.assertEqual([r["status"] for r in out["cases"]],
                         ["INTAKE_ERROR","CONTEXT_ONLY","INTAKE_ERROR","CONTEXT_ONLY"])
        for r in out["cases"]:
            if r["status"]=="INTAKE_ERROR":
                self.assertIsNone(r["result"])
                with self.assertRaises(ValueError) as ex:
                    e.ledger_research_intake(b,r["candidate"],expected_ledger_sha256=sha(b))
                self.assertEqual(r["error"],str(ex.exception))
        self.assertFalse(out["execution_authorized"])
        self.assertIsNone(out["selection"])
        failed=e.ledger_research_intake_batch(b,["missing"],expected_ledger_sha256=sha(b))
        self.assertEqual(failed["status"],"NO_CASE_CONTEXT")

    def test_missing_verdict_one_case_does_not_abort_other_explicit_cases(self):
        state=json.loads(fixture())
        del state["investigations"]["dossiers"]["broken"][-1]["verdict"]
        b=raw(state)
        out=e.ledger_research_intake_batch(b,["second","broken","venue"],expected_ledger_sha256=sha(b))
        self.assertEqual([r["status"] for r in out["cases"]],
                         ["CONTEXT_ONLY","INTAKE_ERROR","CONTEXT_ONLY"])
        with self.assertRaises(ValueError) as ex:
            e.ledger_research_intake(b,"broken",expected_ledger_sha256=sha(b))
        self.assertEqual(out["cases"][1]["error"],str(ex.exception))

    def test_global_bad_or_duplicate_input_refused_no_substitution(self):
        b=fixture()
        for ids in ([],["venue","venue"],["bad name"],"venue",[str(i) for i in range(129)]):
            with self.subTest(ids=str(ids)[:35]),self.assertRaises(ValueError):
                e.ledger_research_intake_batch(b,ids,expected_ledger_sha256=sha(b))
        with self.assertRaises(ValueError):
            e.ledger_research_intake_batch(b+b" ",["venue"],expected_ledger_sha256=sha(b))
        for corrupt in (b'{"investigations":{},"investigations":{}}',b'{"investigations":{}}'):
            with self.assertRaises(ValueError):
                e.ledger_research_intake_batch(corrupt,["venue"],expected_ledger_sha256=sha(corrupt))

    def test_gb1_global_authority_mismatch_fails_even_with_valid_cases(self):
        b=fixture(); a=audit(b)
        for key,val in (("ledger_sha256","0"*64),("selected_plan",{"id":"fake"}),
                        ("authenticated_qualified_count",1)):
            altered=copy.deepcopy(a);altered["gb2_integration"][key]=val
            data=raw(altered)
            with self.subTest(key=key),self.assertRaises(ValueError):
                e.ledger_research_intake_batch(b,["venue","second"],expected_ledger_sha256=sha(b),
                    gb1_result_bytes=data,expected_gb1_sha256=sha(data))

    def test_cli_private_full_and_partial_and_input_alias_refused(self):
        b=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); lp=root/"ledger.json";lp.write_bytes(b)
            manifest=root/"cases.json"; manifest.write_bytes(raw({"candidates":["second","venue"]}))
            dest=root/"result.json"
            args=[sys.executable,e.__file__,"--ledger",str(lp),"--ledger-sha256",sha(b),
                  "--batch-candidates",str(manifest),"--output",str(dest)]
            cmd=args+["--batch-candidates-sha256",sha(manifest.read_bytes())]
            for refused in (args,args+["--batch-candidates-sha256","0"*64],cmd+["--candidate","venue"]):
                run=subprocess.run(refused,capture_output=True,text=True)
                self.assertNotEqual(run.returncode,0)
                self.assertFalse(dest.exists())
            run=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)
            saved=json.loads(dest.read_bytes())
            self.assertEqual(saved,e.ledger_research_intake_batch(b,["second","venue"],expected_ledger_sha256=sha(b)))
            self.assertEqual(stat.S_IMODE(dest.stat().st_mode),0o600)
            self.assertNotIn("second",run.stdout)
            self.assertNotIn("venue",run.stdout)
            dest.unlink()
            manifest.write_bytes(raw({"candidates":["missing","venue"]}))
            new=args+["--batch-candidates-sha256",sha(manifest.read_bytes())]
            run=subprocess.run(new,capture_output=True,text=True)
            self.assertEqual(run.returncode,1,run.stderr)
            self.assertEqual(json.loads(dest.read_bytes())["status"],"PARTIAL_INTAKE")
            dest.unlink();dest.hardlink_to(manifest)
            run=subprocess.run(new,capture_output=True,text=True)
            self.assertNotEqual(run.returncode,0)
            self.assertEqual(dest.read_bytes(),manifest.read_bytes())
            self.assertEqual(lp.read_bytes(),b)


class LedgerBatchMeasurement(unittest.TestCase):
    def test_matched_error_and_success_exact_output_count(self):
        from execution_workbench_ledger_batch_benchmark import measure_explicit_ledger_batch
        b=fixture()
        out=measure_explicit_ledger_batch(b,["venue","second","broken","missing"],
                                         expected_ledger_sha256=sha(b),
                                         fixture_origin="SYNTHETIC_FIXTURE")
        self.assertEqual(out["assigned_count"],4)
        self.assertEqual(out["exact_output_count"],4)
        self.assertEqual(out["baseline"]["exact_json_calls"],4)
        self.assertEqual(out["batch"]["exact_json_calls"],1)
        self.assertEqual(out["baseline"]["intake_error_count"],2)
        self.assertEqual(out["batch"]["intake_error_count"],2)
        self.assertEqual(out["batch"]["research_levers"],38)
        self.assertFalse(out["real_research_time_measured"])
        self.assertFalse(out["commercial_superiority_proven"])
        self.assertEqual(out["external_source_reads"],0)

    def test_requires_explicit_label_and_exact_bytes(self):
        from execution_workbench_ledger_batch_benchmark import measure_explicit_ledger_batch
        b=fixture()
        for label,digest in (("LIVE",sha(b)),("SYNTHETIC_FIXTURE","0"*64)):
            with self.assertRaises(ValueError):
                measure_explicit_ledger_batch(b,["venue"],expected_ledger_sha256=digest,
                                             fixture_origin=label)


if __name__=="__main__":
    unittest.main()
