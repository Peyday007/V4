"""Explicit local synthetic batch replay; zero external work or proof."""
import copy
import json
import unittest
from unittest.mock import patch
import execution_evidence as e
from test_execution_intake import raw,sha
from test_execution_alternative_resume_intake import CASES,AS_OF,NOW,REVIEWED,results_fixture,prepare,apply


def shared_cases():
    state={"investigations":{"candidates":{},"dossiers":{}}}
    fixtures=[]
    for i,case in enumerate(CASES):
        old,req,journal,resume,results=results_fixture(case)
        cid="fixture-"+str(i);dossiers=json.loads(old)["investigations"]["dossiers"]["venue"]
        for d in dossiers:d["candidate"]["name"]=cid
        state["investigations"]["candidates"][cid]={}
        state["investigations"]["dossiers"][cid]=dossiers
        fixtures.append((cid,req,journal,results))
    b=raw(state);prepared=[];submitted=[]
    for cid,old,journal,results in fixtures:
        req=e.prepare_review(b,cid,expected_ledger_sha256=sha(b),
                            alternatives=old["alternatives"],questions=old["questions"])
        refs={a["reference_key"]:z["reference_key"] for a,z in zip(old["sources"],req["sources"],strict=True)}
        journal["request_fingerprint"]=req["request_fingerprint"]
        for rd in journal["rounds"]:
            rd["request_fingerprint"]=req["request_fingerprint"]
            for row in rd["decisions"]:row["reference_key"]=refs[row["reference_key"]]
        for row in results:row["decision"]["reference_key"]=refs[row["decision"]["reference_key"]]
        resume=prepare(b,req,journal)
        case=dict(case_id=cid,request=req,review=journal)
        prepared.append(case)
        submitted.append(dict(case,resume=resume,results=results,expected_resume_fingerprint=resume["resume_fingerprint"],
                              reviewed_at=REVIEWED))
    return b,prepared,submitted


class ExplicitAssociationResumeBatch(unittest.TestCase):
    def test_prepare_and_apply_exact_single_case_parity_one_parse(self):
        b,prepared,submitted=shared_cases()
        for cases,runner,at,baseline in (
            (prepared,e.prepare_association_review_resume_batch,AS_OF,
             [prepare(b,c["request"],c["review"]) for c in prepared]),
            (submitted,e.apply_association_review_resume_batch,NOW,
             [apply(b,c["request"],c["review"],c["resume"],c["results"]) for c in submitted])):
            with patch.object(e.json,"loads",wraps=e.json.loads) as parser:
                out=runner(b,cases,expected_ledger_sha256=sha(b),as_of=at)
            self.assertEqual(sum(c.args[0] is b for c in parser.call_args_list),1)
            self.assertEqual([r["case_id"] for r in out["cases"]],[c["case_id"] for c in cases])
            self.assertEqual([r["result"] for r in out["cases"]],baseline)
            self.assertEqual(out["context_count"],4)
            self.assertEqual(out["intake_error_count"],0)
            self.assertEqual(out["case_count"],4)
            self.assertIsNone(out["selection"])
            self.assertFalse(out["execution_authorized"])
            self.assertFalse(out["source_admission_authenticated"])
            self.assertEqual(out["source_reads"],0)
            saved=copy.deepcopy(out["cases"][1]);out["cases"][0]["result"]["routing"]["questions"].clear()
            self.assertEqual(out["cases"][1],saved)

    def test_per_case_failure_kept_order_and_no_discovery_or_duplicate_scope(self):
        b,prepared,submitted=shared_cases()
        broken=copy.deepcopy(prepared)
        broken[1]["request"]["questions"][0]["claim"]="modified"
        broken[2]["review"]["request_fingerprint"]="0"*64
        out=e.prepare_association_review_resume_batch(b,broken,expected_ledger_sha256=sha(b),as_of=AS_OF)
        self.assertEqual([r["status"] for r in out["cases"]],["CONTEXT_ONLY","INTAKE_ERROR","INTAKE_ERROR","CONTEXT_ONLY"])
        self.assertEqual(out["status"],"PARTIAL_INTAKE")
        self.assertTrue(all(r["result"] is None for r in out["cases"][1:3]))
        self.assertEqual(out["cases"][0]["result"],prepare(b,prepared[0]["request"],prepared[0]["review"]))
        bad=copy.deepcopy(submitted);bad[0]["expected_resume_fingerprint"]="0"*64
        bad[2]["results"]=[]
        out=e.apply_association_review_resume_batch(b,bad,expected_ledger_sha256=sha(b),as_of=NOW)
        self.assertEqual([r["status"] for r in out["cases"]],["INTAKE_ERROR","CONTEXT_ONLY","INTAKE_ERROR","CONTEXT_ONLY"])
        self.assertEqual(out["cases"][1]["result"],apply(b,submitted[1]["request"],submitted[1]["review"],
                         submitted[1]["resume"],submitted[1]["results"]))
        for cases in ([],[prepared[0],prepared[0]], [prepared[0],dict(prepared[0],case_id="different")]):
            with self.assertRaises(ValueError):
                e.prepare_association_review_resume_batch(b,cases,expected_ledger_sha256=sha(b),as_of=AS_OF)
        with self.assertRaises(ValueError):
            e.prepare_association_review_resume_batch(b+b" ",prepared,expected_ledger_sha256=sha(b),as_of=AS_OF)

    def test_bad_individual_shape_and_source_free_explicit(self):
        from test_execution_source_free_review import empty_fixture,definitions
        b=empty_fixture();alts,qs=definitions()
        req=e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=qs)
        review=dict(protocol=e.ASSOCIATION_REVIEW_V2,request_fingerprint=req["request_fingerprint"],
                    reviewed_at="2026-12-25T23:00:00Z",decisions=[])
        good=dict(case_id="empty",request=req,review=review)
        out=e.prepare_association_review_resume_batch(b,[dict(case_id="malformed"),good],
            expected_ledger_sha256=sha(b),as_of=AS_OF)
        self.assertEqual(out["cases"][0]["status"],"INTAKE_ERROR")
        self.assertEqual(out["cases"][1]["result"]["pending_association_count"],0)
        self.assertEqual(len(out["cases"][1]["result"]["question_tasks"]),len(qs))
        self.assertEqual(out["cases"][1]["result"]["questions_without_candidate_occurrences"],[q["id"] for q in qs])
        self.assertFalse(out["cases"][1]["result"]["execution_authorized"])

    def test_batch_cli_private_pinned_receipts_and_explicit_population(self):
        import stat,subprocess,sys,tempfile
        from pathlib import Path
        b,prepared,submitted=shared_cases()
        submitted[1]["expected_resume_fingerprint"]="0"*64
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lp=root/"ledger.json";lp.write_bytes(b)
            for mode,cases,runner,at in (
                ("--association-resume-batch",prepared,e.prepare_association_review_resume_batch,AS_OF),
                ("--association-resume-intake-batch",submitted,e.apply_association_review_resume_batch,NOW)):
                expected=runner(b,cases,expected_ledger_sha256=sha(b),as_of=at)
                cp=root/(mode[2:]+"-input.json");cp.write_bytes(raw({"cases":cases}))
                op=root/(mode[2:]+"-output.json")
                argv=[e.__file__,"--ledger",str(lp),"--ledger-sha256",sha(b),"--case",str(cp),
                      "--as-of",at,mode,"--output",str(op)]
                pinned=argv+["--case-sha256",sha(cp.read_bytes())]
                for bad in (argv,argv+["--case-sha256","0"*64],
                            pinned+["--candidate","fixture-0"],pinned+["--workbench-handoff"],
                            [v for i,v in enumerate(pinned) if i not in (pinned.index("--as-of"),pinned.index("--as-of")+1)]):
                    self.assertNotEqual(subprocess.run([sys.executable,*bad],capture_output=True).returncode,0)
                    self.assertFalse(op.exists())
                good=subprocess.run([sys.executable,*pinned],capture_output=True,text=True)
                self.assertEqual(good.returncode,int(bool(expected["intake_error_count"])),good.stderr)
                self.assertEqual(json.loads(op.read_bytes()),expected)
                self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
                self.assertEqual(json.loads(good.stdout),{k:expected[k] for k in
                    ("case_count","context_count","intake_error_count","execution_authorized")})
                saved=op.read_bytes()
                self.assertNotEqual(subprocess.run([sys.executable,*pinned],capture_output=True).returncode,0)
                self.assertEqual(op.read_bytes(),saved)
                op.unlink()
                with patch.object(sys,"argv",pinned),patch.object(e.json,"loads",wraps=e.json.loads) as parser,patch("builtins.print"):
                    if expected["intake_error_count"]:
                        with self.assertRaises(SystemExit) as failure:e.main()
                        self.assertEqual(failure.exception.code,1)
                    else:e.main()
                self.assertEqual(sum(c.args[0]==b for c in parser.call_args_list),1)
                self.assertEqual(json.loads(op.read_bytes()),expected)
                self.assertEqual(cp.read_bytes(),raw({"cases":cases}))
                self.assertEqual(lp.read_bytes(),b)

    def test_nonbatch_candidate_remains_required_and_batch_rejects_extra_fields(self):
        import subprocess,sys,tempfile
        from pathlib import Path
        b,prepared,_=shared_cases()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lp=root/"ledger.json";lp.write_bytes(b)
            cp=root/"case.json";op=root/"output.json"
            cp.write_bytes(raw({"cases":prepared,"select":"fixture-0"}))
            args=[sys.executable,e.__file__,"--ledger",str(lp),"--ledger-sha256",sha(b),
                  "--case",str(cp),"--case-sha256",sha(cp.read_bytes()),"--as-of",AS_OF,"--output",str(op)]
            self.assertNotEqual(subprocess.run(args+["--association-resume-batch"],capture_output=True).returncode,0)
            self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
            self.assertFalse(op.exists())

    def test_batch_cli_all_errors_publish_receipt_and_signal_failure(self):
        import subprocess,sys,tempfile
        from pathlib import Path
        b,_,submitted=shared_cases()
        for case in submitted:case["expected_resume_fingerprint"]="0"*64
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lp=root/"ledger.json";lp.write_bytes(b)
            cp=root/"cases.json";cp.write_bytes(raw({"cases":submitted}))
            op=root/"output.json"
            args=[sys.executable,e.__file__,"--ledger",str(lp),"--ledger-sha256",sha(b),
                  "--case",str(cp),"--case-sha256",sha(cp.read_bytes()),"--as-of",NOW,
                  "--association-resume-intake-batch","--output",str(op)]
            result=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(result.returncode,1,result.stderr)
            receipt=json.loads(op.read_bytes())
            self.assertEqual(receipt["status"],"NO_CASE_CONTEXT")
            self.assertEqual(receipt["intake_error_count"],len(submitted))
            self.assertEqual([r["case_id"] for r in receipt["cases"]],[c["case_id"] for c in submitted])
            self.assertFalse(receipt["execution_authorized"])
