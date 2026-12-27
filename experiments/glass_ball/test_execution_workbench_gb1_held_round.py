"""Exact upstream synthetic holds and bounded fixture transport only."""
import copy
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_gb1_held_work import start_held_work,complete_held_work
from execution_workbench_cli import dispatch
import test_execution_workbench_gb1_held_work as fixture
from test_execution_workbench_gb1_held_work import raw,AT
from test_execution_workbench_round import notes,OPTIONS
from test_execution_workbench_queries import Search
from test_execution_workbench_sources import Reader,A,B

class HeldRound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.HeldWork.setUpClass()
        cls.cases=fixture.HeldWork.cases;cls.packet=fixture.HeldWork.packet

    def start(self,label,ids,directives,*,waves=(),search=None,reader=None,options=None):
        return start_held_work(*raw(self.cases[label]),*raw(self.packet),origin="FIXTURE",as_of=AT,
            check_ids=ids,waves=list(waves),directives=directives,options=OPTIONS if options is None else options,
            search_reader=search,source_reader=reader)

    def done(self,label,r):
        return complete_held_work(*raw(self.cases[label]),*raw(self.packet),r,notes(r["round"]),
            expected_fingerprint=r["held_round_fingerprint"],recheck_by="2027-01-01T00:00:00Z")

    def test_matched_shared_source_reuse_and_original_proofs_retained(self):
        for label in ("scoped","no_references","changed_objective","changed_event","unbounded"):
            with self.subTest(label=label):
                search=Search();reader=Reader({A:"Synthetic published context, not actual receipts"})
                ids=["bounded_contract","capacity","eligible_cohort","capture_and_payout"]
                r=self.start(label,ids,[{"check_id":k,"urls":[A]} for k in ids[:2]],search=search,reader=reader)
                self.assertEqual(search.calls,[]);self.assertEqual(reader.reads,[A])
                self.assertEqual(len(r["round"]["collection"]["review_items"]),2)
                self.assertEqual(set(r["unanchored_public_checks"]),{"eligible_cohort"})
                done=self.done(label,r)
                self.assertEqual(len(done["context_by_check"]["bounded_contract"]["reviewed"]),1)
                self.assertEqual(len(done["context_by_check"]["capacity"]["reviewed"]),1)
                self.assertEqual(len(done["context_by_check"]["eligible_cohort"]["reviewed"]),0)
                self.assertEqual(done["contract"],self.cases[label])
                self.assertEqual(len(done["context_by_check"]),10)
                self.assertTrue(all(not x["verified"] and x["original_proof_required"] for x in done["context_by_check"].values()))
                self.assertFalse(done["execution_authorized"])
                # New, explicitly selected association can reuse the same body:
                again=self.start(label,ids,[{"check_id":"eligible_cohort","urls":[A]}],
                                 waves=done["waves"],search=search,reader=reader)
                self.assertEqual(reader.reads,[A]);self.assertEqual(search.calls,[])
                self.assertEqual(again["round"]["collection"]["metrics"]["retained_page_reuses"],1)
                finish=self.done(label,again)
                self.assertEqual(len(finish["context_by_check"]["eligible_cohort"]["reviewed"]),1)
                self.assertFalse(finish["evidence_verified"])

    def test_invalid_private_unselected_and_changed_scope_fail_closed(self):
        search=Search();reader=Reader({A:"Fixture"})
        for label,ids,bad in (("unscoped",["capacity"],"capacity"),("invalid_reference",["capacity"],"capacity"),
                              ("scoped",["capacity","capture_and_payout"],"capture_and_payout"),
                              ("scoped",["capacity"],"eligible_cohort"),("scoped",["capacity"],"not-a-check")):
            with self.subTest(label=label,bad=bad):
                with self.assertRaises(ValueError):
                    self.start(label,ids,[{"check_id":bad,"urls":[A]}],search=search,reader=reader)
        self.assertEqual(search.calls,[]);self.assertEqual(reader.reads,[])
        r=self.start("scoped",["capacity"],[{"check_id":"capacity","urls":[A]}],search=search,reader=reader)
        with self.assertRaises(ValueError):self.done("changed_objective",r)
        altered=copy.deepcopy(r);altered["prepared"]["contract"]["evidence_verified"]=True
        altered["held_round_fingerprint"]=_fingerprint({k:v for k,v in altered.items() if k!="held_round_fingerprint"})
        with self.assertRaises(ValueError):self.done("scoped",altered)
        done=self.done("scoped",r)
        other=self.start("changed_objective",["capacity"],[{"check_id":"capacity","urls":[A]}],
                         waves=done["waves"],reader=reader)
        self.assertEqual(reader.reads,[A,A])
        self.assertFalse(other["execution_authorized"])

    def test_no_selected_anchor_no_search_selective_anchor(self):
        search=Search([{"kind":"web","url":A}]);reader=Reader({A:"Fixture"})
        r=self.start("scoped",["capacity"],[],search=search,reader=reader)
        self.assertEqual(search.calls,[]);self.assertEqual(reader.reads,[])
        self.assertIsNone(r["round"]["collection"])
        opts=dict(OPTIONS,anchors=[{"check_id":"capacity","scope_anchor":"freight brokerage","intent":"published provider capacity"}])
        r=self.start("scoped",["capacity"],[],search=search,reader=reader,options=opts)
        self.assertEqual(len(search.calls),1);self.assertEqual(reader.reads,[A])
        self.assertEqual(len(r["round"]["collection"]["review_items"]),1)

    def test_snapshot_and_completion_exact_cli(self):
        b,d=raw(self.cases["scoped"]);p,h=raw(self.packet)
        common=dict(contract_json=b.decode(),contract_sha256=d,candidate_packet_json=p.decode(),candidate_packet_sha256=h)
        env=dict(operation="gb1_held_work_round_snapshot",**common,origin="FIXTURE",as_of=AT,check_ids=["capacity"],
                 waves=[],directives=[{"check_id":"capacity","urls":[A]}],options=OPTIONS,
                 search_snapshots={},source_snapshots={A:"Fixture"})
        r=dispatch(env)
        result=dispatch(dict(operation="complete_gb1_held_work_round",**common,held_round=r,notes=notes(r["round"]),
            expected_fingerprint=r["held_round_fingerprint"],recheck_by="2027-01-01T00:00:00Z"))
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(len(result["context_by_check"]["capacity"]["reviewed"]),1)
        with self.assertRaises(ValueError):dispatch(dict(env,source_snapshots={A:"Fixture",B:"unused"}))

    def test_competent_manual_generic_round_baseline_matches_transport(self):
        from datetime import datetime
        from unittest.mock import patch
        from execution_workbench_gb1_held_work import prepare_held_work
        from execution_workbench import build
        from execution_workbench_round import start
        import execution_workbench_queries as queries
        import execution_workbench_sources as sources
        class Frozen(datetime):
            @classmethod
            def now(cls,tz=None):return cls(2026,12,26,22,0,tzinfo=tz)
        with patch.object(queries,"datetime",Frozen),patch.object(sources,"datetime",Frozen):
            for label in ("scoped","no_references","changed_objective","changed_event","unbounded"):
                for mode in ("direct","anchor"):
                    with self.subTest(label=label,mode=mode):
                        c=self.cases[label];ids=["capacity","bounded_contract","capture_and_payout"]
                        prepared=prepare_held_work(*raw(c),*raw(self.packet),origin="FIXTURE",as_of=AT,check_ids=ids)
                        req=prepared["request"];work=build(req)
                        task=next(t for t in work["tasks"] if t.get("key")=="held-work-capacity")
                        tid=task["task_id"]
                        permitted=(tid,None)
                        defer=[dict(task_id=t["task_id"],alternative=a) for t in work["next_tasks"]
                               for a in t["alternatives"] or [None] if (t["task_id"],a)!=permitted]
                        sr=Search([{"kind":"web","url":A}]);rd=Reader({A:"Synthetic matched context"})
                        mapped_direct=[dict(task_id=tid,alternative=None,urls=[A])] if mode=="direct" else []
                        mapped_anchor=[dict(task_id=tid,alternative=None,scope_anchor=req["scope"]["business"],
                                            alternative_anchor=None,intent="published provider capacity")] if mode=="anchor" else []
                        baseline=start(req,[],mapped_direct,**dict(OPTIONS,anchors=mapped_anchor),
                                       defer_associations=defer,search_reader=sr,source_reader=rd)
                        search=Search([{"kind":"web","url":A}]);reader=Reader({A:"Synthetic matched context"})
                        dirs=[dict(check_id="capacity",urls=[A])] if mode=="direct" else []
                        anchors=[dict(check_id="capacity",scope_anchor=req["scope"]["business"],
                                      intent="published provider capacity")] if mode=="anchor" else []
                        got=self.start(label,ids,dirs,options=dict(OPTIONS,anchors=anchors),search=search,reader=reader)
                        self.assertEqual(got["round"],baseline)
                        self.assertEqual(search.calls,sr.calls);self.assertEqual(reader.reads,rd.reads)
