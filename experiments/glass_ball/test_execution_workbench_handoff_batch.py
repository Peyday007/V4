"""Explicit synthetic handoff batch; no case discovery or external reads."""
import copy
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import execution_evidence as e
from test_execution_alternative_resume_batch import shared_cases
from test_execution_alternative_resume_intake import AS_OF, NOW
from test_execution_intake import raw, sha


def fixture():
    b,prepared,submitted=shared_cases()
    cases=[]
    for j,c in enumerate(prepared):
        intake=e._ledger_research_intake_from_state(json.loads(b),c["request"]["candidate"],
            expected_ledger_sha256=sha(b))
        scope=dict(intake["packet"]["scope"],objective="Synthetic fixture exact commercial scope")
        review=c["review"]
        if j==0:
            review=review["rounds"][0]  # V2 review, with unresolved scopes
        if j==2:
            review=e.apply_association_review_resume(b,c["request"],review,submitted[j]["resume"],
                submitted[j]["results"],expected_resume_fingerprint=submitted[j]["expected_resume_fingerprint"],
                expected_ledger_sha256=sha(b),reviewed_at=submitted[j]["reviewed_at"],as_of=NOW)["journal"]
        cases.append(dict(c,review=review,scope=scope,origin="FIXTURE"))
    return b,cases


def individual(b,c):
    return e.prepare_workbench_handoff(b,c["request"],c["review"],expected_ledger_sha256=sha(b),
        scope=c["scope"],origin=c["origin"],as_of=NOW)


class HandoffBatch(unittest.TestCase):
    def test_exact_individual_parity_one_ledger_parse_and_all_unknowns(self):
        b,cases=fixture();baseline=[individual(b,c) for c in cases]
        with patch.object(e.json,"loads",wraps=e.json.loads) as parser:
            out=e.prepare_workbench_handoff_batch(b,cases,expected_ledger_sha256=sha(b),as_of=NOW)
        self.assertEqual(sum(c.args[0] is b for c in parser.call_args_list),1)
        self.assertEqual([r["case_id"] for r in out["cases"]],[c["case_id"] for c in cases])
        self.assertEqual([r["result"] for r in out["cases"]],baseline)
        self.assertEqual(out["case_count"],4)
        self.assertEqual(out["context_count"],4)
        self.assertEqual(out["intake_error_count"],0)
        self.assertEqual(out["source_reads"],0)
        self.assertIsNone(out["selection"])
        for key in ("source_admission_authenticated","qualification_authenticated",
                    "independent_review_authenticated","best_proven","execution_authorized"):
            self.assertFalse(out[key])
        for row in out["cases"]:
            result=row["result"]
            self.assertEqual(len(result["question_links"]),5)
            self.assertEqual(result["workbench_request"]["findings"],[])
            self.assertTrue(all(not q["proven"] for q in result["routing"]["questions"]))
        self.assertTrue(any("historical_references" in q for q in out["cases"][2]["result"]["question_links"]))
        saved=copy.deepcopy(out["cases"][1]);out["cases"][0]["result"]["source_review_request"]["alternatives"].clear()
        self.assertEqual(out["cases"][1],saved)
        self.assertEqual(cases[0]["request"],baseline[0]["source_review_request"])

    def test_fail_closed_scope_and_partial_population(self):
        b,cases=fixture();bad=copy.deepcopy(cases)
        bad[0]["scope"]["buyer"]="Unrelated buyer"
        bad[2]["origin"]="AUTOMATIC_DISCOVERY"
        bad[3]={"case_id":bad[3]["case_id"]}
        out=e.prepare_workbench_handoff_batch(b,bad,expected_ledger_sha256=sha(b),as_of=NOW)
        self.assertEqual([r["status"] for r in out["cases"]],["INTAKE_ERROR","CONTEXT_ONLY","INTAKE_ERROR","INTAKE_ERROR"])
        self.assertEqual(out["cases"][1]["result"],individual(b,cases[1]))
        self.assertEqual([r["case_id"] for r in out["cases"]],[c["case_id"] for c in cases])
        for invalid in ([],[cases[0],cases[0]],[cases[0],dict(cases[0],case_id="other")],
                        [dict(cases[0],case_id="")], [dict(cases[0],case_id=str(i)) for i in range(129)]):
            with self.assertRaises(ValueError):
                e.prepare_workbench_handoff_batch(b,invalid,expected_ledger_sha256=sha(b),as_of=NOW)
        with self.assertRaises(ValueError):
            e.prepare_workbench_handoff_batch(b+b" ",cases,expected_ledger_sha256=sha(b),as_of=NOW)

    def test_batch_cli_pinned_private_receipt_parity_and_partial_exit(self):
        b,cases=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); lp=root/"ledger.json"; lp.write_bytes(b)
            for index,case_list in enumerate((cases, [dict(cases[0],scope=dict(cases[0]["scope"],offer="Other")),*cases[1:]])):
                cp=root/f"case{index}.json"; cp.write_bytes(raw({"cases":case_list}))
                op=root/f"out{index}.json"
                expected=e.prepare_workbench_handoff_batch(b,case_list,expected_ledger_sha256=sha(b),as_of=NOW)
                args=[e.__file__,"--ledger",str(lp),"--ledger-sha256",sha(b),"--case",str(cp),
                      "--as-of",NOW,"--output",str(op),"--workbench-handoff-batch"]
                pins=args+["--case-sha256",sha(cp.read_bytes())]
                for bad in (args,args+["--case-sha256","0"*64],pins+["--candidate","fixture-0"],
                            pins+["--association-resume-batch"]):
                    self.assertNotEqual(subprocess.run([sys.executable,*bad],capture_output=True).returncode,0)
                    self.assertFalse(op.exists())
                good=subprocess.run([sys.executable,*pins],capture_output=True,text=True)
                self.assertEqual(good.returncode,index,good.stderr)
                self.assertEqual(json.loads(op.read_bytes()),expected)
                self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
                self.assertEqual(json.loads(good.stdout)["intake_error_count"],index)
                saved=op.read_bytes()
                self.assertNotEqual(subprocess.run([sys.executable,*pins],capture_output=True).returncode,0)
                self.assertEqual(op.read_bytes(),saved)
                self.assertEqual(lp.read_bytes(),b)
                self.assertEqual(cp.read_bytes(),raw({"cases":case_list}))

    def test_same_source_request_distinct_scope_review_and_origin_not_deduplicated(self):
        b,cases=fixture();first=cases[0]
        cases=[first,
               dict(first,case_id="different-objective",scope=dict(first["scope"],objective="Separate fixture objective")),
               dict(first,case_id="different-origin",origin="OWNER_SUPPLIED"),
               dict(first,case_id="different-review",review=dict(first["review"],decisions=[]))]
        # OWNER_SUPPLIED is only a provenance assertion; these are still
        # synthetic inputs testing the interface, no actual owner evidence.
        out=e.prepare_workbench_handoff_batch(b,cases,expected_ledger_sha256=sha(b),as_of=NOW)
        self.assertEqual(out["context_count"],4)
        self.assertEqual([r["result"] for r in out["cases"]],[individual(b,c) for c in cases])
        self.assertEqual(len({r["result"]["handoff_fingerprint"] for r in out["cases"]}),4)
        self.assertTrue(all(not r["result"]["execution_authorized"] for r in out["cases"]))
        normalized_duplicate=dict(first,case_id="whitespace-only",scope=dict(first["scope"],
            objective="   "+first["scope"]["objective"]+"  "))
        with self.assertRaises(ValueError):
            e.prepare_workbench_handoff_batch(b,[first,normalized_duplicate],expected_ledger_sha256=sha(b),as_of=NOW)

    def test_exact_handoff_selection_bridges_source_population_without_copying_scope(self):
        from execution_workbench_source_population import prepare_source_population
        b,cases=fixture()
        handoff=e.prepare_workbench_handoff_batch(b,cases,expected_ledger_sha256=sha(b),as_of=NOW)
        selections=[dict(case_id=row["case_id"],directives=[row["result"]["candidate_directives"][0]])
                    for row in handoff["cases"][:2]]
        out=e.prepare_handoff_source_population(b,cases,handoff,selections,
            expected_ledger_sha256=sha(b),expected_handoff_batch_fingerprint=handoff["batch_fingerprint"],as_of=NOW)
        manual=[dict(case_id=r["case_id"],request=r["result"]["workbench_request"],directives=sub["directives"])
                for r,sub in zip(handoff["cases"][:2],selections,strict=True)]
        self.assertEqual(out["source_cases"],manual)
        self.assertEqual(out["source_plan"],prepare_source_population(manual))
        self.assertEqual([r["status"] for r in out["cases"]],["CONTEXT_ONLY","CONTEXT_ONLY","AWAITING_EXPLICIT_SELECTION","AWAITING_EXPLICIT_SELECTION"])
        self.assertEqual(out["context_count"],2)
        self.assertEqual(out["awaiting_case_count"],2)
        self.assertEqual(sum(len(r["pending_question_ids"]) for r in out["cases"]),20)
        self.assertEqual(sum(len(r["selected_question_ids"]) for r in out["cases"]),2)
        self.assertEqual(out["source_reads"],0)
        self.assertFalse(out["execution_authorized"])
        none=e.prepare_handoff_source_population(b,cases,handoff,[],expected_ledger_sha256=sha(b),
            expected_handoff_batch_fingerprint=handoff["batch_fingerprint"],as_of=NOW)
        self.assertIsNone(none["source_plan"])
        self.assertEqual(none["awaiting_case_count"],4)

    def test_handoff_bridge_invalid_or_forged_selection_stays_out(self):
        b,cases=fixture()
        handoff=e.prepare_workbench_handoff_batch(b,cases,expected_ledger_sha256=sha(b),as_of=NOW)
        rows=handoff["cases"]
        selections=[dict(case_id=rows[0]["case_id"],directives=[dict(rows[0]["result"]["candidate_directives"][0],
                                                                   urls=["https://new-unlinked.example/terms"])]),
                    dict(case_id=rows[1]["case_id"],directives=[dict(task_id=next(q["task_id"] for q in rows[1]["result"]["question_links"]
                        if q["lead_status"]=="PREREQUISITES_DEFERRED"),alternative=None,urls=["https://prior.example/terms"])]),
                    dict(case_id=rows[2]["case_id"],directives=[rows[2]["result"]["candidate_directives"][0]])]
        def run(receipt,sel):
            return e.prepare_handoff_source_population(b,cases,receipt,sel,expected_ledger_sha256=sha(b),
                expected_handoff_batch_fingerprint=receipt["batch_fingerprint"],as_of=NOW)
        out=run(handoff,selections)
        self.assertEqual([r["status"] for r in out["cases"]],["SELECTION_ERROR","SELECTION_ERROR","CONTEXT_ONLY","AWAITING_EXPLICIT_SELECTION"])
        self.assertEqual(out["intake_error_count"],2)
        self.assertEqual(len(out["source_cases"]),1)
        self.assertEqual(sum(len(r["pending_question_ids"]) for r in out["cases"]),20)
        forged=copy.deepcopy(handoff);forged["cases"][0]["result"]["question_links"][0]["candidate_source_urls"].append("https://new-unlinked.example/terms")
        forged["batch_fingerprint"]=e._fingerprint({k:v for k,v in forged.items() if k!="batch_fingerprint"})
        with self.assertRaises(ValueError):run(forged,selections)
        with self.assertRaises(ValueError):run(handoff,[selections[0],selections[0]])

    def test_handoff_bridge_pinned_cli_and_exact_lead_subset(self):
        b,cases=fixture();handoff=e.prepare_workbench_handoff_batch(b,cases,expected_ledger_sha256=sha(b),as_of=NOW)
        row=handoff["cases"][1]
        directive=next(d for d in row["result"]["candidate_directives"] if len(d["urls"])==2)
        selections=[dict(case_id=row["case_id"],directives=[dict(directive,urls=directive["urls"][:1])])]
        expected=e.prepare_handoff_source_population(b,cases,handoff,selections,
            expected_ledger_sha256=sha(b),expected_handoff_batch_fingerprint=handoff["batch_fingerprint"],as_of=NOW)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lp=root/"ledger.json";lp.write_bytes(b)
            cp=root/"case.json";op=root/"out.json"
            cp.write_bytes(raw(dict(cases=cases,handoff=handoff,selections=selections,
                                    expected_handoff_batch_fingerprint=handoff["batch_fingerprint"])))
            args=[sys.executable,e.__file__,"--ledger",str(lp),"--ledger-sha256",sha(b),"--case",str(cp),
                  "--as-of",NOW,"--output",str(op),"--workbench-handoff-source-population"]
            self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
            self.assertFalse(op.exists())
            result=subprocess.run(args+["--case-sha256",sha(cp.read_bytes())],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(op.read_bytes()),expected)
            self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
            self.assertEqual(json.loads(result.stdout)["awaiting_case_count"],3)
