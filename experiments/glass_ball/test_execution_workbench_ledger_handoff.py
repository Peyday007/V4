"""Explicit synthetic retained-ledger review handoff; never commercial selection."""
import copy
import unittest
from unittest.mock import patch
from execution_intelligence import _fingerprint
from execution_workbench import build
from execution_workbench_sources import prepare,collect
from execution_evidence import prepare_review,route_review
import execution_evidence as evidence
from test_execution_intake import ledger,raw,sha
from test_execution_evidence import alternative,question
from test_execution_workbench_sources import Reader
from test_execution_workbench_scope_adjudication import CASES

AS_OF="2026-12-26T13:00:00Z"


def fixture(case):
    business,buyer,offer,lever=case
    x=ledger()
    dossiers=x["investigations"]["dossiers"]["venue"]
    for d in dossiers:
        d["frame"].update(business=business,customer=buyer,job=offer)
    # Distinct retained occurrences sharing an exact URL with different claims.
    first=dossiers[0]["findings"][0]
    contrary=copy.deepcopy(first);contrary["quote"]="Synthetic opposite term"
    dossiers[0]["findings"].append(contrary)
    b=raw(x)
    alts=[dict(alternative("old","prior.example"),buyer=buyer,offer=offer),
          dict(alternative("new","new.example"),buyer=buyer,offer=offer)]
    # Dependency listed earlier in the input than its prerequisite to prove
    # deterministic ordering rather than requiring caller re-entry.
    questions=[question("old_downstream","old","payment",["old_root"]),
               question("old_root","old",lever),question("new_root","new",lever),
               question("new_unmapped","new","trust")]
    req=prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=questions)
    a,a2,c=req["sources"]
    def row(s,alt,ids,relation):
        return dict(reference_key=s["reference_key"],scope_status="ALTERNATIVE_CONTEXT",
            alternative_id=alt,reason="Synthetic scope disposition",recheck_at=None,
            links=[dict(question_id=q,relation=relation,evidence_kind="ADVERTISED_TERMS",reason="Synthetic exact linkage") for q in ids])
    review=dict(request_fingerprint=req["request_fingerprint"],reviewed_at="2026-12-25T23:00:00Z",
                decisions=[row(a,"old",["old_root","old_downstream"],"SUPPORTS"),
                           row(a2,"old",["old_root"],"CONTRADICTS"),
                           row(c,"new",["new_root"],"PARTIAL")])
    scope=dict(plan_id="explicit-fixture",business=business,buyer=buyer,offer=offer,geography="Synthetic region",
               channel="Synthetic channel",fulfillment="Unverified",payment="Unverified",objective="Verify explicit terms")
    return b,req,review,scope


class LedgerHandoffTests(unittest.TestCase):
    def test_all_questions_exact_original_links_and_no_promotion(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                b,req,review,scope=fixture(case)
                with patch.object(evidence.json,"loads",wraps=evidence.json.loads) as intake:
                    out=evidence.prepare_workbench_handoff(b,req,review,expected_ledger_sha256=sha(b),
                        scope=scope,origin="FIXTURE",as_of=AS_OF)
                self.assertEqual(sum(call.args[0] is b for call in intake.call_args_list),1)
                routed=route_review(b,req,review,expected_ledger_sha256=sha(b),as_of=AS_OF)
                self.assertEqual(out["routing"],routed)
                self.assertEqual(out["workbench"],build(out["workbench_request"]))
                self.assertEqual(out["workbench_request"]["scope"],scope)
                self.assertEqual(out["workbench_request"]["findings"],[])
                self.assertEqual(len(out["workbench"]["tasks"]),23)
                links={q["question_id"]:q for q in out["question_links"]}
                self.assertEqual(set(links),{"old_root","old_downstream","new_root","new_unmapped"})
                self.assertEqual([x["question_id"] for x in out["question_links"]],["old_root","new_root","new_unmapped","old_downstream"])
                tasks={t["task_id"]:t for t in out["workbench"]["tasks"]}
                self.assertEqual(tasks[links["old_downstream"]["task_id"]]["route"],"DEFER_PREREQUISITES")
                self.assertEqual(len(links["old_root"]["retained_references"]),2)
                self.assertEqual({r["relation"] for r in links["old_root"]["retained_references"]},{"SUPPORTS","CONTRADICTS"})
                self.assertEqual(links["old_root"]["status"],"CONFLICTING_CONTEXT")
                self.assertEqual(links["old_downstream"]["lead_status"],"PREREQUISITES_DEFERRED")
                self.assertEqual(links["new_unmapped"]["lead_status"],"NO_REVIEWED_LINKED_LEADS")
                ds=out["candidate_directives"]
                self.assertEqual(ds,[dict(task_id=links["old_root"]["task_id"],alternative=None,urls=["https://prior.example/terms"]),
                                     dict(task_id=links["new_root"]["task_id"],alternative=None,urls=["https://new.example/terms"])])
                # Explicit caller may subsequently consume proposed directives
                # via the existing source gate. Preparation invokes no reader.
                packet=prepare(out["workbench_request"],ds)
                self.assertEqual(packet["work_items"][0]["urls"],ds[0]["urls"])
                rd=Reader({u:"Synthetic terms" for d in ds for u in d["urls"]})
                collected=collect(out["workbench_request"],ds,reader=rd)
                self.assertEqual(len(collected["review_items"]),2)
                self.assertEqual(len(rd.reads),2)
                self.assertFalse(out["source_admission_authenticated"])
                self.assertFalse(out["execution_authorized"])
                self.assertFalse(out["qualification_authenticated"])
                self.assertEqual(out["handoff_fingerprint"],_fingerprint({k:v for k,v in out.items() if k!="handoff_fingerprint"}))

    def test_shared_url_dedup_and_mutable_view_isolation(self):
        b,req,review,scope=fixture(CASES[0])
        qs=copy.deepcopy(req["questions"]);qs.append(question("old_peer","old","price"))
        req2=prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=req["alternatives"],questions=qs)
        review2=copy.deepcopy(review);review2["request_fingerprint"]=req2["request_fingerprint"]
        review2["decisions"][0]["links"].append(dict(question_id="old_peer",relation="PARTIAL",
            evidence_kind="ADVERTISED_TERMS",reason="Separate question shares exact source"))
        out=evidence.prepare_workbench_handoff(b,req2,review2,expected_ledger_sha256=sha(b),
            scope=scope,origin="FIXTURE",as_of=AS_OF)
        ds=out["candidate_directives"];self.assertEqual(len(ds),3)
        rd=Reader({u:"Synthetic terms" for d in ds for u in d["urls"]})
        collected=collect(out["workbench_request"],ds,reader=rd)
        self.assertEqual(len(collected["review_items"]),3)
        self.assertEqual(len(rd.reads),2)
        saved=copy.deepcopy(out["routing"])
        out["question_links"][0]["retained_references"][0]["relation"]="PARTIAL"
        out["source_review_request"]["alternatives"][0]["buyer"]="Changed"
        self.assertEqual(out["routing"],saved)
        self.assertEqual(req2["alternatives"][0]["buyer"],scope["buyer"])

    def test_over_budget_and_unsafe_links_are_not_silently_discarded(self):
        b,req,review,scope=fixture(CASES[0]);x=__import__("json").loads(b)
        d=x["investigations"]["dossiers"]["venue"][0]
        urls=[f"https://source{i}.example/terms" for i in range(4)]+["https://source5.example/terms?private=fixture"]
        for i,u in enumerate(urls):
            f=copy.deepcopy(d["findings"][0]);f.update(id=f"extra-{i}",url=u)
            d["findings"].append(f)
        b=raw(x);alts=copy.deepcopy(req["alternatives"]);alts[0]["source_urls"].extend(urls)
        req=prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=req["questions"])
        review["request_fingerprint"]=req["request_fingerprint"]
        old_rows=[]
        for src in req["sources"]:
            if src["reference"]["url"]=="https://new.example/terms":continue
            row=copy.deepcopy(review["decisions"][0]);row["reference_key"]=src["reference_key"];old_rows.append(row)
        review["decisions"]=old_rows
        out=evidence.prepare_workbench_handoff(b,req,review,expected_ledger_sha256=sha(b),
            scope=scope,origin="FIXTURE",as_of=AS_OF)
        root=next(q for q in out["question_links"] if q["question_id"]=="old_root")
        self.assertEqual(root["lead_status"],"EXPLICIT_BOUNDED_SELECTION_REQUIRED")
        self.assertEqual(len(root["candidate_source_urls"]),5)
        self.assertEqual(root["held_source_urls"],[urls[-1]])
        self.assertEqual(len(root["retained_references"]),7)
        self.assertFalse(out["candidate_directives"])
        self.assertFalse(out["execution_authorized"])

    def test_forgery_and_unmatched_scope_rejected(self):
        b,req,review,scope=fixture(CASES[0])
        for bad in (dict(scope,business="Different opportunity"),dict(scope,buyer="Different buyer"),dict(scope,offer="Different delivery")):
            with self.assertRaises(ValueError):
                evidence.prepare_workbench_handoff(b,req,review,expected_ledger_sha256=sha(b),scope=bad,origin="FIXTURE",as_of=AS_OF)
        bad=copy.deepcopy(req);bad["sources"][0]["quote"]="Invented value"
        bad["request_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="request_fingerprint"})
        with self.assertRaises(ValueError):
            evidence.prepare_workbench_handoff(b,bad,dict(review,request_fingerprint=bad["request_fingerprint"]),
                expected_ledger_sha256=sha(b),scope=scope,origin="FIXTURE",as_of=AS_OF)
        with self.assertRaises(ValueError):
            evidence.prepare_workbench_handoff(b,req,review,expected_ledger_sha256=sha(b),scope=scope,origin="UNSOLICITED",as_of=AS_OF)

    def test_cli_exact_bytes_private_output(self):
        import json,stat,subprocess,sys,tempfile
        from pathlib import Path
        b,req,review,scope=fixture(CASES[0])
        case=dict(alternatives=req["alternatives"],questions=req["questions"],review=review,scope=scope,origin="FIXTURE")
        expected=evidence.prepare_workbench_handoff(b,req,review,expected_ledger_sha256=sha(b),scope=scope,origin="FIXTURE",as_of=AS_OF)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lp=root/"ledger.json";cp=root/"case.json";op=root/"result.json"
            lp.write_bytes(b);cp.write_bytes(raw(case))
            argv=[sys.executable,evidence.__file__,"--ledger",str(lp),"--ledger-sha256",sha(b),
                "--candidate","venue","--case",str(cp),"--as-of",AS_OF,"--workbench-handoff","--output",str(op)]
            bad=subprocess.run(argv+["--case-sha256","0"*64],capture_output=True,text=True)
            self.assertNotEqual(bad.returncode,0);self.assertFalse(op.exists())
            missing=subprocess.run(argv,capture_output=True,text=True)
            self.assertNotEqual(missing.returncode,0);self.assertFalse(op.exists())
            good=subprocess.run(argv+["--case-sha256",sha(cp.read_bytes())],capture_output=True,text=True)
            self.assertEqual(good.returncode,0,good.stderr)
            self.assertEqual(json.loads(op.read_bytes()),expected)
            self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
            self.assertEqual(lp.read_bytes(),b)
            self.assertEqual(cp.read_bytes(),raw(case))
            # Measure the actual CLI main path in-process: its just-built
            # exact request must not cause a second ledger replay.
            fresh=root/"in-process.json"
            in_process=argv[1:]+["--case-sha256",sha(cp.read_bytes())]
            in_process[in_process.index(str(op))]=str(fresh)
            with patch.object(sys,"argv",in_process),patch.object(evidence.json,"loads",wraps=evidence.json.loads) as count:
                with patch("builtins.print"):evidence.main()
            self.assertEqual(sum(call.args[0]==b for call in count.call_args_list),1)
            self.assertEqual(json.loads(fresh.read_bytes()),expected)

if __name__=="__main__":unittest.main()
