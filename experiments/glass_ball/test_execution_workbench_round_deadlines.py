"""Controlled exact mixed-deadline round closure and continuation, no live reads."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_round import start,complete,ResearchRoundSession
from execution_workbench_continuation import plan_continuation
from execution_workbench_archive import pack,complete_and_archive,recover_rounds
from execution_workbench_cache import plan_reuse
from test_execution_workbench_round import notes,OPTIONS
from test_execution_workbench_cache import fixture
from test_execution_workbench_sources import Reader,A,B

SHORT="2027-01-01T00:00:00Z";LONG="2027-01-03T00:00:00Z"
OPTS=dict(OPTIONS,max_queries=0,max_urls_per_association=4,max_unique_urls=4)
NEXT=dict(max_urls_per_association=4,max_unique_urls=4)

class RoundDeadlineTests(unittest.TestCase):
    def test_no_reread_at_completion_archive_and_exact_continuation(self):
        req,old,ds=fixture();reader=Reader({B:"New fixture B"})
        r=start(req,[old],ds,**OPTS,source_reader=reader)
        self.assertEqual(reader.reads,[B])
        with self.assertRaises(ValueError):complete(r,notes(r),recheck_by=LONG)
        done=complete(r,notes(r),recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(reader.reads,[B])
        self.assertEqual(done["waves"][:1],[old])
        self.assertEqual([w["recheck_by"] for w in done["waves"][1:]],[SHORT,LONG])
        self.assertEqual(sum(len(w["notes"]) for w in done["waves"][1:]),len(notes(r)))
        self.assertEqual(sum(w["collection"]["metrics"]["reader_calls"] for w in done["waves"][1:]),1)
        self.assertEqual(done["round_fingerprint"],r["round_fingerprint"])
        self.assertFalse(done["execution_authorized"])
        q=dict(req,as_of="2027-01-01T12:00:00Z")
        self.assertEqual(plan_reuse(q,[ds[1]],done["waves"])["fresh_urls"],[])
        p=plan_continuation(done["next_request"],done["waves"],r,**NEXT)
        self.assertEqual(p["directives"],[])
        archive=pack([old])
        out=complete_and_archive(archive,r,notes(r),expected_fingerprint=archive["archive_fingerprint"],recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(out["completion"],done)
        self.assertEqual(recover_rounds(out["archive"],[r["round_fingerprint"]],expected_fingerprint=out["archive"]["archive_fingerprint"]),[r])
        sel=dict(archive_fingerprint=out["archive"]["archive_fingerprint"],round_fingerprint=r["round_fingerprint"])
        self.assertEqual(plan_continuation(done["next_request"],out["archive"],sel,**NEXT),p)

    def test_partial_and_missing_kept_and_forged_closure_rejected(self):
        req,old,ds=fixture();r=start(req,[old],ds,**OPTS,source_reader=Reader({B:None}))
        done=complete(r,[],recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(sum(len(w["collection"]["missing_reads"]) for w in done["waves"][1:]),1)
        self.assertEqual(sum(len(w["collection"]["review_items"]) for w in done["waves"][1:]),1)
        p=plan_continuation(done["next_request"],done["waves"],r,**NEXT)
        self.assertTrue(any(x["status"]=="FAILED_READ_EXPLICIT_RETRY_REQUIRED" for x in p["leads"]))
        # Complete only one group, or reorder the exact contiguous groups.
        for bad in (done["waves"][:2],[done["waves"][0],done["waves"][2],done["waves"][1]]):
            with self.assertRaises(ValueError):plan_continuation(done["next_request"],bad,r,**NEXT)
        forged=copy.deepcopy(done["waves"]);forged[-1]["collection"]["retrieval_errors"][0]["error"]="changed error"
        c=forged[-1]["collection"];c["collection_fingerprint"]=_fingerprint({k:v for k,v in c.items() if k!="collection_fingerprint"})
        forged[-1]["expected_fingerprint"]=c["collection_fingerprint"]
        with self.assertRaises(ValueError):plan_continuation(done["next_request"],forged,r,**NEXT)
        with self.assertRaises(ValueError):pack(forged,rounds=[r])

    def test_session_and_cli_same_completion_and_legacy_single_group(self):
        from execution_workbench_cli import dispatch
        req,old,ds=fixture();session=ResearchRoundSession(req,[old],ds,**OPTS)
        r=session.collect(source_reader=Reader({B:"New fixture B"}))
        expected=complete(r,notes(r),recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(session.complete(notes(r),expected_round_fingerprint=r["round_fingerprint"],recheck_by=LONG,separate_deadlines=True),expected)
        self.assertEqual(dispatch(dict(operation="complete_round",round=r,notes=notes(r),recheck_by=LONG,separate_deadlines=True)),expected)
        single=complete(r,notes(r),recheck_by=SHORT,separate_deadlines=True)
        self.assertEqual(single["waves"],complete(r,notes(r),recheck_by=SHORT)["waves"])
        with self.assertRaises(ValueError):complete(r,notes(r),recheck_by=LONG,separate_deadlines=1)

    def test_search_and_equal_utc_cutoff(self):
        from test_execution_workbench_continuation import SearchRows
        req,old,ds=fixture();search=SearchRows([[A,B]])
        read=Reader({B:"Fixture B"})
        r=start(req,[old],[],**dict(OPTS,max_queries=1),search_reader=search,source_reader=read)
        self.assertEqual(len(search.calls),1);self.assertEqual(read.reads,[B])
        self.assertEqual(set(u for d in r["directives"] for u in d["urls"]),{A,B})
        done=complete(r,notes(r),recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(len(search.calls),1);self.assertEqual(read.reads,[B])
        self.assertEqual([w["recheck_by"] for w in done["waves"][1:]],[SHORT,LONG])
        plan_continuation(done["next_request"],done["waves"],r,**NEXT)
        # Same UTC instant is one deadline, even when supplied spellings differ.
        eq=complete(r,notes(r),recheck_by="2027-01-01T00:00:00.000Z",separate_deadlines=True)
        self.assertEqual(len(eq["waves"]),2)
        plan_continuation(eq["next_request"],eq["waves"],r,**NEXT)

    def test_bound_continuation_session_archive_and_recovery(self):
        from execution_workbench_continuation import ContinuationRoundSession
        from test_execution_workbench_continuation import C
        req,old,ds=fixture()
        first=start(req,[old],[dict(ds[1],urls=[C,B]),ds[0]],**dict(OPTS,max_unique_urls=1),source_reader=Reader({C:"Fixture C"}))
        prior=complete(first,[dict(n,classification="PARTIAL") for n in notes(first)],recheck_by=LONG)
        a=pack(prior["waves"],rounds=[first]);sel=dict(archive_fingerprint=a["archive_fingerprint"],round_fingerprint=first["round_fingerprint"])
        session=ContinuationRoundSession(prior["next_request"],a,sel,**NEXT)
        reader=Reader({B:"Fixture B"})
        r=session.collect(expected_fingerprint=session.preview()["manifest_fingerprint"],source_reader=reader)
        self.assertEqual(reader.reads,[B])
        result=session.complete_and_archive(notes(r),expected_round_fingerprint=r["round_fingerprint"],expected_archive_fingerprint=a["archive_fingerprint"],recheck_by=LONG,separate_deadlines=True)
        done=result["completion"]
        self.assertEqual(done,complete(r,notes(r),recheck_by=LONG,separate_deadlines=True))
        self.assertEqual([w["recheck_by"] for w in done["waves"][-2:]],[SHORT,LONG]); self.assertEqual(reader.reads,[B])
        self.assertEqual(recover_rounds(result["archive"],[first["round_fingerprint"],r["round_fingerprint"]],expected_fingerprint=result["archive"]["archive_fingerprint"]),[first,r])
        with self.assertRaises(ValueError):session.complete(notes(r),expected_round_fingerprint=r["round_fingerprint"],recheck_by=LONG,separate_deadlines=True)

    def test_canonical_neutral_note_identifier_compatibility(self):
        req,old,ds=fixture();r=start(req,[old],ds,**OPTS,source_reader=Reader({B:"Fixture B"}))
        ns=notes(r);ns[0].update(review_id=" "+ns[0]["review_id"]+" ",classification="OUT_OF_SCOPE")
        ordinary=complete(r,ns,recheck_by=SHORT)
        one=complete(r,ns,recheck_by=SHORT,separate_deadlines=True)
        self.assertEqual(one["waves"],ordinary["waves"])
        two=complete(r,ns,recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(two["deadline_partition"]["original_notes"],ns)
        self.assertEqual(sum(len(w["notes"]) for w in two["waves"][1:]),len(ns))
        plan_continuation(two["next_request"],two["waves"],r,**NEXT)

    def test_heldout_competent_manual_equivalence(self):
        from execution_workbench_round_deadlines_benchmark import evaluate
        out=evaluate(repeats=1)
        self.assertEqual(len(out["results"]),4)
        self.assertTrue(all(r["exact_manual_waves_and_canonical_review"] for r in out["results"]))
        self.assertFalse(out["actual_superiority_proven"])

    def test_grouping_does_not_accept_padded_semantic_reference(self):
        req,old,ds=fixture();r=start(req,[old],ds,**OPTS,source_reader=Reader({B:"Fixture B"}))
        for cls in ("SUPPORTS_CONTEXT","CONTRADICTS"):
            ns=notes(r);ns[0].update(review_id=" "+ns[0]["review_id"]+" ",classification=cls)
            for cutoff in (SHORT,LONG):
                with self.assertRaises(ValueError):complete(r,ns,recheck_by=cutoff,separate_deadlines=True)

    def test_all_missing_and_repeated_association_without_loss(self):
        req,old,ds=fixture()
        missing=start(req,[],[dict(ds[0],urls=[A,B])],**OPTS,source_reader=Reader({A:None,B:None}))
        done=complete(missing,[],recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(len(done["waves"]),1)
        self.assertEqual(len(done["waves"][0]["collection"]["missing_reads"]),2)
        plan_continuation(done["next_request"],done["waves"],missing,**NEXT)
        # One physical URL can belong to several distinct associations; a
        # single association may also contain both deadline groups.
        multi=start(req,[old],[dict(ds[0],urls=[A,B]),ds[1]],**OPTS,source_reader=Reader({B:"Fixture B"}))
        result=complete(multi,notes(multi),recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(len(multi["collection"]["review_items"]),3)
        self.assertEqual(sum(len(w["collection"]["review_items"]) for w in result["waves"][1:]),3)
        self.assertEqual(sum(w["collection"]["metrics"]["reader_calls"] for w in result["waves"][1:]),1)
        plan_continuation(result["next_request"],result["waves"],multi,**NEXT)
