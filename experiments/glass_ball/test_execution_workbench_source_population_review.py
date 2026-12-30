"""Controlled source worksheet and scoped provisional ingest, not proof."""
import copy
import unittest
from unittest.mock import patch

import execution_workbench_source_population as p
import execution_workbench_sources as s
from test_execution_workbench_source_population import fixture,captures,ingest,Reader,A,B,BODY

RECHECK="2026-12-26T12:00:00Z"


def prepared(*,failure=False):
    cases=fixture();plan=p.prepare_source_population(cases)
    pop=ingest(cases,plan,captures(plan,Reader({A:BODY,B:None if failure else "Synthetic other terms."})))
    worksheet=p.prepare_source_population_review(cases,plan,pop,expected_population_fingerprint=pop["population_fingerprint"])
    return cases,plan,pop,worksheet


def note_for(row,classification):
    item=next(x for x in row["collection"]["review_items"] if x["url"]==A)
    return dict(review_id=item["review_id"],quote="Synthetic terms.",classification=classification,
                claim="Fixture deliberately varied judgment",decision_effect="Retain scope uncertainty")


def apply(cases,plan,pop,worksheet,submissions):
    return p.apply_source_population_review(cases,plan,pop,worksheet,submissions,
        expected_population_fingerprint=pop["population_fingerprint"],
        expected_worksheet_fingerprint=worksheet["worksheet_fingerprint"])


class PopulationReview(unittest.TestCase):
    def test_shared_body_worksheet_preserves_all_scoped_obligations(self):
        for failure in (False,True):
            cases,plan,pop,worksheet=prepared(failure=failure)
            self.assertEqual(len(worksheet["groups"]),2)
            self.assertEqual(worksheet["shared_page_count"],2-int(failure))
            self.assertEqual(worksheet["separate_case_page_count"],8-4*int(failure))
            self.assertEqual(worksheet["review_obligation_count"],12-4*int(failure))
            self.assertEqual(worksheet["missing_obligation_count"],4*int(failure))
            self.assertEqual(worksheet["unassigned_pending_task_count"],4)
            expected={(r["case_id"],x["review_id"]) for r in pop["cases"] for x in r["collection"]["review_items"]}
            actual={(item["case_id"],item["review_id"]) for group in worksheet["groups"]
                    for item in group["obligations"] if item["status"]=="UNREVIEWED"}
            self.assertEqual(actual,expected)
            self.assertTrue(all("question" in x and "decision" in x and "evidence_needed" in x
                                for g in worksheet["groups"] for x in g["obligations"]))
            for row,original in zip(worksheet["cases"],pop["cases"],strict=True):
                self.assertEqual(row["unassigned_pending_tasks"],original["collection"]["unassigned_pending_tasks"])
            self.assertFalse(worksheet["independent_review_authenticated"])
            self.assertFalse(worksheet["execution_authorized"])

    def test_different_classifications_exact_per_case_ingest_and_unknowns(self):
        for failure in (False,True):
            cases,plan,pop,worksheet=prepared(failure=failure)
            submissions=[dict(case_id=r["case_id"],notes=[note_for(r,c)],recheck_by=RECHECK)
                         for r,c in zip(pop["cases"],["SUPPORTS_CONTEXT","CONTRADICTS","PARTIAL","UNKNOWN"],strict=True)]
            out=apply(cases,plan,pop,worksheet,submissions)
            expected=[s.ingest_context(c["request"],c["directives"],r["collection"],sub["notes"],
                expected_fingerprint=r["collection"]["collection_fingerprint"],recheck_by=RECHECK)
                for c,r,sub in zip(cases,pop["cases"],submissions,strict=True)]
            self.assertEqual([r["result"] for r in out["cases"]],expected)
            self.assertEqual(out["provisional_case_count"],4)
            self.assertEqual(out["review_error_count"],0)
            for row,result in zip(out["cases"],expected,strict=True):
                self.assertEqual(row["prior_obligations"]["review_obligation_count"],3-int(failure))
                self.assertEqual(row["pending"]["review_obligation_count"],len(result["source_review"]["unreviewed"]))
                self.assertEqual(row["pending"]["missing_obligation_count"],len(result["source_review"]["missing_reads"]))
            self.assertTrue(any(f["status"]=="CONFLICT" for f in expected[1]["findings"]))
            self.assertTrue(all(not r["result"]["execution_authorized"] for r in out["cases"]))
            self.assertFalse(out["independent_review_authenticated"])
            self.assertEqual(out["source_reads"],0)
            # Every submitted support is still provisional; unanswered source
            # or unassigned task cannot vanish because the body was shared.
            self.assertTrue(all(x["unresolved"] for x in expected))
            self.assertEqual(sum(len(x["source_review"]["unreviewed"]) for x in expected),8-4*int(failure))
            self.assertEqual(sum(len(x["source_review"]["missing_reads"]) for x in expected),4*int(failure))

    def test_partial_inputs_and_wrong_scope_no_cross_case_admission(self):
        cases,plan,pop,worksheet=prepared()
        submissions=[dict(case_id=cases[0]["case_id"],notes=[note_for(pop["cases"][0],"PARTIAL")],recheck_by=RECHECK),
                     dict(case_id=cases[1]["case_id"],notes=[note_for(pop["cases"][0],"SUPPORTS_CONTEXT")],recheck_by=RECHECK)]
        out=apply(cases,plan,pop,worksheet,submissions)
        self.assertEqual([r["status"] for r in out["cases"]],["PROVISIONAL_CONTEXT","REVIEW_ERROR","AWAITING_REVIEW","AWAITING_REVIEW"])
        self.assertEqual(out["review_error_count"],1)
        self.assertEqual(out["awaiting_case_count"],2)
        self.assertIsNone(out["cases"][1]["result"])
        self.assertEqual(out["cases"][1]["pending"]["review_obligation_count"],3)
        self.assertEqual(out["cases"][2]["pending"]["review_obligation_count"],3)
        for invalid in ([submissions[0],submissions[0]],[dict(submissions[0],case_id="not-assigned")]):
            with self.assertRaises(ValueError):apply(cases,plan,pop,worksheet,invalid)
        forged=copy.deepcopy(worksheet);forged["groups"][0]["obligations"].pop()
        forged["worksheet_fingerprint"]=p._fingerprint({k:v for k,v in forged.items() if k!="worksheet_fingerprint"})
        with self.assertRaises(ValueError):apply(cases,plan,pop,forged,submissions)
        changed=copy.deepcopy(pop);changed["cases"][0]["collection"]["pages"][0]["text"]="Fake"
        changed["population_fingerprint"]=p._fingerprint({k:v for k,v in changed.items() if k!="population_fingerprint"})
        with self.assertRaises(ValueError):
            p.prepare_source_population_review(cases,plan,changed,expected_population_fingerprint=changed["population_fingerprint"])

    def test_cli_dispatch_and_explicit_recheck(self):
        from execution_workbench_cli import dispatch
        cases,plan,pop,worksheet=prepared()
        e=dict(operation="prepare_source_population_review",cases=cases,plan=plan,population=pop,
               expected_population_fingerprint=pop["population_fingerprint"])
        self.assertEqual(dispatch(e),worksheet)
        subs=[dict(case_id=cases[0]["case_id"],notes=[],recheck_by="2026-12-25T00:00:00Z")]
        envelope=dict(e,operation="apply_source_population_review",worksheet=worksheet,submissions=subs,
                      expected_worksheet_fingerprint=worksheet["worksheet_fingerprint"])
        actual=dispatch(envelope)
        self.assertEqual(actual,apply(cases,plan,pop,worksheet,subs))
        self.assertEqual(actual["cases"][0]["status"],"REVIEW_ERROR")
        self.assertEqual(actual["awaiting_case_count"],3)

    def test_real_offline_cli_failure_receipt_and_no_clobber(self):
        import json,stat,subprocess,sys,tempfile
        from pathlib import Path
        from execution_workbench_cli import __file__ as cli
        from test_execution_intake import raw,sha
        cases,plan,pop,worksheet=prepared()
        submissions=[dict(case_id=cases[0]["case_id"],notes=[note_for(pop["cases"][1],"PARTIAL")],
                          recheck_by=RECHECK)]
        envelope=dict(operation="apply_source_population_review",cases=cases,plan=plan,population=pop,
            expected_population_fingerprint=pop["population_fingerprint"],worksheet=worksheet,
            submissions=submissions,expected_worksheet_fingerprint=worksheet["worksheet_fingerprint"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);ip=root/"input.json";op=root/"receipt.json"
            ip.write_bytes(raw(envelope))
            args=[sys.executable,cli,"--input",str(ip),"--output",str(op),"--sha256",sha(ip.read_bytes())]
            got=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(got.returncode,1,got.stderr)
            expected=apply(cases,plan,pop,worksheet,submissions)
            self.assertEqual(json.loads(op.read_bytes())["result"],expected)
            self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
            saved=op.read_bytes()
            self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
            self.assertEqual(op.read_bytes(),saved)
