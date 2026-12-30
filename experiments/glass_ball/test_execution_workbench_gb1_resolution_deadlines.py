"""Synthetic protected G2 resolution context; no actual protected review or receipts."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_gb1 import _gb1_digest
from execution_workbench_gb1_resolution import start_resolution_checks,complete_resolution_checks,index_resolution_completions
from execution_workbench_archive import pack,append
from execution_workbench_cli import dispatch
from test_execution_workbench_gb1_resolution import bundle,raw
from test_execution_workbench_sources import Reader,A,B
from test_execution_workbench_round import notes
from test_execution_workbench_round_deadlines import SHORT,LONG

AT="2026-12-25T23:00:00Z";IDS=["local:price","local:fee_rate"]
OPTIONS=dict(max_queries=0,max_urls_per_association=3,max_unique_urls=3,anchors=[])
def fixture(failed=False,case_name="complete_declarations_unresolved",ids=IDS):
    c=bundle()[case_name];args=(raw(c["protected_request"]),c["protected_request_sha256"],raw(c["resolution"]),c["resolution_sha256"])
    kw=dict(origin="FIXTURE",as_of=AT,focus={},check_ids=ids,options=OPTIONS)
    first=start_resolution_checks(*args,**kw,waves=[],directives=[dict(check_id=ids[0],urls=[A])],source_reader=Reader({A:"Fixture A"}))
    root=finish(args,first,notes(first["round"]),recheck_by=SHORT)
    reader=Reader({B:None if failed else "Fixture B"})
    r=start_resolution_checks(*args,**kw,waves=root["completed_context"]["waves"],
        directives=[dict(check_id=ids[1],urls=[A,B])],source_reader=reader)
    return args,first,root,r,reader

def finish(args,r,ns,**kw):
    return complete_resolution_checks(*args,r,ns,expected_resolution_round_fingerprint=r["resolution_round_fingerprint"],**kw)

def side(args,d):
    return dict(protected_request_json=args[0].decode(),resolution_json=args[2].decode(),
                completion=d,expected_completion_fingerprint=d["completion_fingerprint"])

def index(args,a,sidecars):
    return index_resolution_completions(*args,origin="FIXTURE",as_of=AT,focus={},archive=a,
        expected_archive_fingerprint=a["archive_fingerprint"],sidecars=sidecars)

class ResolutionDeadlineTests(unittest.TestCase):
    def test_exact_group_scope_index_and_no_double_count(self):
        args,first,root,r,reader=fixture();ns=notes(r["round"])
        with self.assertRaises(ValueError):finish(args,r,ns,recheck_by=LONG)
        d=finish(args,r,ns,recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(d["protocol"],"goal5_gb1_resolution_completion_v2")
        self.assertEqual(d["collection_fingerprint"],r["round"]["collection"]["collection_fingerprint"])
        self.assertEqual(len(d["check_review_queue"][IDS[1]]["new_reviewed_context"]),2)
        ws=d["completed_context"]["waves"];self.assertEqual(d["wave_fingerprints"],[_fingerprint(w) for w in ws[1:]])
        a=pack(ws,rounds=[first["round"],r["round"]]);idx=index(args,a,[side(args,root),side(args,d)])
        self.assertEqual(idx["protocol"],"goal5_gb1_resolution_completion_index_v2")
        self.assertEqual(idx["missing_lineage_wave_fingerprints"],[])
        self.assertEqual([len(row["check_review_queue"][IDS[1]]["new_reviewed_context"]) for row in idx["waves"]],[0,1,1])
        self.assertEqual([row["completion_group_position"] for row in idx["waves"][1:]],[0,1])
        self.assertEqual([row["check_review_queue"][IDS[1]]["route"] for row in idx["waves"][1:]],[r["checks"][IDS[1]]["route"]]*2)
        self.assertEqual(reader.reads,[B])
        self.assertFalse(d["plan_approved"]);self.assertFalse(idx["execution_authorized"])
        self.assertEqual(idx["current_claims"],d["original_resolution"]["checks"])
        acc=append(a,[ws[-1]],expected_fingerprint=a["archive_fingerprint"])
        idx2=index(args,acc,[side(args,root),side(args,d)])
        self.assertEqual(idx2["waves"][-1]["duplicate_of_position"],2)
        self.assertNotIn("check_review_queue",idx2["waves"][-1])
        with self.assertRaises(ValueError):index(args,pack(ws),[side(args,d)])
        cr,ch,rr,rh=args
        cli=dispatch(dict(operation="complete_gb1_resolution_round",protected_request_json=cr.decode(),protected_request_sha256=ch,
            resolution_json=rr.decode(),resolution_sha256=rh,resolution_round=r,notes=ns,
            expected_resolution_round_fingerprint=r["resolution_round_fingerprint"],recheck_by=LONG,separate_deadlines=True))
        self.assertEqual(cli,d)

    def test_missing_partial_forgery_scope_and_original_binding(self):
        args,first,root,r,reader=fixture(failed=True)
        d=finish(args,r,[],recheck_by=LONG,separate_deadlines=True);ws=d["completed_context"]["waves"]
        a=pack(ws,rounds=[first["round"],r["round"]]);idx=index(args,a,[side(args,d)])
        self.assertEqual(len(idx["waves"][1]["check_review_queue"][IDS[1]]["new_unreviewed_context"]),1)
        self.assertEqual(len(idx["waves"][2]["check_review_queue"][IDS[1]]["new_missing_reads"]),1)
        self.assertEqual(reader.reads,[B])
        for kind in ("waves","original","queue","partition","route"):
            bad=copy.deepcopy(d)
            if kind=="waves":bad["wave_fingerprints"].reverse()
            if kind=="original":bad["collection_fingerprint"]="0"*64
            if kind=="queue":bad["check_review_queue"][IDS[1]]["new_missing_reads"].clear()
            if kind=="partition":
                p=bad["completed_context"]["deadline_partition"];p["review_mappings"].clear()
                p["partition_fingerprint"]=_fingerprint({k:v for k,v in p.items() if k!="partition_fingerprint"})
            if kind=="route":bad["checks"][IDS[1]]["route"]="UNTRUSTED_CONTEXT_FOR_REVIEW"
            bad["completion_fingerprint"]=_gb1_digest({k:v for k,v in bad.items() if k!="completion_fingerprint"})
            with self.subTest(kind=kind),self.assertRaises(ValueError):index(args,a,[side(args,bad)])
        with self.assertRaises(ValueError):index(args,a,[side(args,d),side(args,d)])

    def test_rehashed_invalid_archived_original_not_accepted(self):
        from execution_workbench_archive import recover_rounds
        args,first,root,r,_=fixture()
        d=finish(args,r,notes(r["round"]),recheck_by=LONG,separate_deadlines=True)
        ws=d["completed_context"]["waves"];a=pack(ws,rounds=[first["round"],r["round"]])
        for kind in ("workbench","unresolved","search"):
            forged=copy.deepcopy(a);bad=copy.deepcopy(d);old=r["round"]["round_fingerprint"]
            record=forged["round_records"].pop(old);body=record["body"]
            if kind=="workbench":body["workbench"]["tasks"]=[]
            if kind=="unresolved":body["unresolved"]=[dict(reason="DIRECT_READ_BUDGET_DEFERRED",task_id="foreign",alternative=None,urls=[A])]
            if kind=="search":body["search_result"]={"queries":[]}
            original=dict(body,prior_waves=ws[:record["prior_wave_count"]])
            key=_fingerprint({k:v for k,v in original.items() if k!="round_fingerprint"})
            body["round_fingerprint"]=key;forged["round_records"][key]=record;forged["round_order"][-1]=key
            forged["archive_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="archive_fingerprint"})
            bad["round_fingerprint"]=key;bad["completed_context"]["round_fingerprint"]=key
            bad["completion_fingerprint"]=_gb1_digest({k:v for k,v in bad.items() if k!="completion_fingerprint"})
            with self.subTest(kind=kind):
                with self.assertRaises((ValueError,TypeError)):recover_rounds(forged,[key],expected_fingerprint=forged["archive_fingerprint"])
                with self.assertRaises(ValueError):index(args,forged,[side(args,bad)])

    def test_fixture_variants_competent_manual_equivalence(self):
        from execution_workbench_gb1_resolution_deadline_benchmark import evaluate
        out=evaluate(repeats=1)
        self.assertEqual(len(out["results"]),4)
        self.assertTrue(all(x["exact_manual_waves_per_wave_review_and_later_completion"] for x in out["results"]))
        self.assertFalse(out["actual_superiority_proven"])

    def test_actual_search_round_grouped_index_and_cli(self):
        from test_execution_workbench_continuation import SearchRows
        args,first,root,r,_=fixture();search=SearchRows([[A,B]]);reader=Reader({B:"Fixture B"})
        tid=r["checks"][IDS[1]]["task_id"]
        task=next(t for t in r["round"]["workbench"]["tasks"] if t["task_id"]==tid)
        anchor=dict(check_id=IDS[1],scope_anchor=r["round"]["active_request"]["scope"]["business"],intent=task["question"])
        r2=start_resolution_checks(*args,origin="FIXTURE",as_of=AT,focus={},check_ids=IDS,waves=root["completed_context"]["waves"],
            directives=[],options=dict(OPTIONS,max_queries=1,anchors=[anchor]),source_reader=reader,search_reader=search)
        self.assertEqual(r2["round"]["phase"],"SEARCH_LEADS")
        self.assertEqual(reader.reads,[B]);self.assertEqual(len(search.calls),1)
        d=finish(args,r2,notes(r2["round"]),recheck_by=LONG,separate_deadlines=True)
        a=pack(d["completed_context"]["waves"],rounds=[first["round"],r2["round"]])
        supplied=[side(args,root),side(args,d)];expected=index(args,a,supplied)
        self.assertEqual(expected,index(args,a,list(reversed(supplied))))
        self.assertEqual(expected["missing_lineage_wave_fingerprints"],[])
        self.assertEqual(reader.reads,[B]);self.assertEqual(len(search.calls),1)
        cr,ch,rr,rh=args
        self.assertEqual(dispatch(dict(operation="index_gb1_resolution_completions",protected_request_json=cr.decode(),
            protected_request_sha256=ch,resolution_json=rr.decode(),resolution_sha256=rh,origin="FIXTURE",as_of=AT,
            focus={},archive=a,expected_archive_fingerprint=a["archive_fingerprint"],sidecars=supplied)),expected)
