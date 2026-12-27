"""Exact controlled upstream shapes, never actual reviews or receipt bytes."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import unittest

from execution_workbench_gb1 import _gb1_digest

FIXTURE = Path(__file__).with_name("goal5_g2_v14_resolution_fixture_20261225.json.gz")

def bundle():
    return json.loads(gzip.decompress(FIXTURE.read_bytes()))["cases"]

def raw(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()

def prepare(case, selected, *, origin="FIXTURE"):
    from execution_workbench_gb1_resolution import prepare_resolution
    w,r=raw(case["protected_request"]),raw(case["resolution"])
    return prepare_resolution(w,hashlib.sha256(w).hexdigest(),r,hashlib.sha256(r).hexdigest(),
        origin=origin,as_of="2026-12-25T23:00:00Z",focus={},check_ids=selected,waves=[])

class GB1ResolutionTests(unittest.TestCase):
    def test_all_four_upstream_hold_routes_remain_holds(self):
        expected={
            "shared_counter_and_support":"HOLD_CONTRADICTION_REVISE_OR_STOP",
            "claimed_pass_physical_spans":"HOLD_MISSING_DECLARED_PLAN_INPUTS",
            "complete_declarations_claimed_pass":"HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF",
            "complete_declarations_unresolved":"HOLD_DECISIVE_EVIDENCE_REQUIRED",
        }
        for name,case in bundle().items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256(raw(case["protected_request"])).hexdigest(),case["protected_request_sha256"])
                self.assertEqual(hashlib.sha256(raw(case["resolution"])).hexdigest(),case["resolution_sha256"])
                out=prepare(case,[])
                self.assertEqual(out["status"],expected[name])
                self.assertEqual(out["original_protected_request"],case["protected_request"])
                self.assertEqual(out["original_resolution"],case["resolution"])
                self.assertEqual(set(out["checks"]),set(case["resolution"]["checks"]))
                self.assertEqual(out["prepared_selected_checks"]["checks"].keys(),out["checks"].keys())
                for key,row in out["checks"].items():
                    self.assertEqual(row["original_claim"],case["resolution"]["checks"][key])
                    self.assertFalse(row["resolved"])
                    self.assertEqual(row["route"],"NOT_SELECTED_RETAINED")
                for flag in ("plan_approved","source_context_authenticated","independent_review_authenticated","execution_authorized"):
                    self.assertIs(out[flag],False)
                self.assertEqual(out["selected_public_context_check_ids"],[])

    def test_shared_receipt_and_counterclaim_no_public_transport(self):
        case=bundle()["shared_counter_and_support"]
        out=prepare(case,["local:price","startup:1","local:fee_rate"])
        self.assertEqual(out["checks"]["local:price"]["route"],"ACTUAL_RECEIPT_OR_SCOPE_REVIEW_REQUIRED")
        self.assertEqual(out["checks"]["startup:1"]["route"],"CONTRADICTION_INDEPENDENT_REVIEW_REQUIRED")
        self.assertEqual(out["selected_public_context_check_ids"],["local:fee_rate"])
        self.assertEqual(out["checks"]["local:fee_rate"]["route"],"RETRIEVE_EXACT_PUBLIC_CONTEXT")
        self.assertEqual(out["original_resolution"]["external_receipt_requirements"],case["resolution"]["external_receipt_requirements"])
        self.assertEqual(len(out["original_resolution"]["external_receipt_requirements"]),1)
        self.assertEqual({tuple(sorted(x.items())) for x in out["original_resolution"]["external_receipt_requirements"][0]["check_roles"]},
                         {tuple(sorted(x.items())) for x in [{"check_id":"local:price","role":"support_evidence"},{"check_id":"startup:1","role":"counterevidence"}]})
        self.assertIsNone(out["checks"]["local:price"]["task_id"])

    def test_all_claimed_pass_physical_spans_pending_original_bytes(self):
        for name,count in [("claimed_pass_physical_spans",10),("complete_declarations_claimed_pass",7)]:
            case=bundle()[name]
            keys=list(case["resolution"]["checks"])
            out=prepare(case,keys)
            self.assertEqual(out["selected_public_context_check_ids"],[])
            self.assertTrue(all(x["route"]=="CLAIMED_STATUS_PENDING_EXTERNAL_PROOF" for x in out["checks"].values()))
            allocs=[a for r in out["original_resolution"]["external_receipt_requirements"] for a in r.get("unverified_cash_allocations",[])]
            self.assertEqual(len(allocs),count)
            for a in allocs:
                first,last=a["claim"]["line_locator"].split(":")[1].split("-")
                self.assertEqual(a["declared_physical_line_span"],{"first":int(first),"last":int(last)})
                self.assertEqual(a["receipt_byte_resolution_status"],"PENDING_AUTHORIZED_ORIGINAL_BYTES_AND_LINEAGE")
            self.assertFalse(out["execution_authorized"])

    def test_refuse_tampered_identity_and_incomplete_claim_catalog_even_with_new_byte_digest(self):
        case=bundle()["shared_counter_and_support"]
        def mutate(path,value):
            c=copy.deepcopy(case)
            obj=c
            for k in path[:-1]:obj=obj[k]
            obj[path[-1]]=value
            return c
        probes=[
            mutate(["resolution","ledger_sha256"],"b"*64),
            mutate(["resolution","response_fingerprint"],"c"*64),
            mutate(["resolution","evidence_verified"],True),
            mutate(["resolution","status"],"HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF"),
            mutate(["resolution","checks","local:price","verified"],True),
            mutate(["resolution","checks","local:price","reason"],"Changed but rehashed claim."),
            mutate(["resolution","checks","local:price","descriptor","term"],"anything"),
            mutate(["resolution","claim_counts","CONTRADICTED"],0),
            mutate(["resolution","external_receipt_requirements",0,"check_roles"],[{"check_id":"local:price","role":"support_evidence"}]),
            mutate(["resolution","decisive_checks"],[]),
        ]
        dropped=copy.deepcopy(case);del dropped["resolution"]["checks"]["startup:1"];probes.append(dropped)
        w=copy.deepcopy(case);w["protected_request"]["candidate_review_receipt_sha256"]="d"*64;probes.append(w)
        w=copy.deepcopy(case);w["protected_request"]["review_purpose"]="WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY"
        w["protected_request"]["fingerprint"]=_gb1_digest({k:v for k,v in w["protected_request"].items() if k!="fingerprint"})
        w["resolution"]["protected_request_fingerprint"]=w["protected_request"]["fingerprint"];probes.append(w)
        for n,p in enumerate(probes):
            with self.subTest(n=n),self.assertRaises(ValueError):prepare(p,[])
        for selected in (["local:price","local:price"],["unknown"]):
            with self.assertRaises(ValueError):prepare(case,selected)
        # Synthetic comment IDs never qualify as actual supplied-current addresses.
        with self.assertRaises(ValueError):prepare(case,[],origin="GB1_SUPPLIED")

    def test_physical_span_and_allocation_loss_refused(self):
        case=bundle()["claimed_pass_physical_spans"]
        i=next(i for i,x in enumerate(case["resolution"]["external_receipt_requirements"]) if x.get("unverified_cash_allocations"))
        for mutation in ("span","drop","state","outer_receipt"):
            c=copy.deepcopy(case);r=c["resolution"]["external_receipt_requirements"][i]
            if mutation=="span":r["unverified_cash_allocations"][0]["declared_physical_line_span"]["last"]+=1
            elif mutation=="drop":r["unverified_cash_allocations"]=[]
            elif mutation=="state":r["unverified_cash_allocations"][0]["receipt_byte_resolution_status"]="VERIFIED"
            elif mutation=="outer_receipt":r["sha256"]="b"*64
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):prepare(c,[])

    def test_exact_bytes_and_cli_contract(self):
        from execution_workbench_gb1_resolution import prepare_resolution
        from execution_workbench_cli import dispatch
        case=bundle()["shared_counter_and_support"];w,r=raw(case["protected_request"]),raw(case["resolution"])
        opts=dict(origin="FIXTURE",as_of="2026-12-25T23:00:00Z",focus={},check_ids=["local:price"],waves=[])
        with self.assertRaises(ValueError):prepare_resolution(w,"a"*64,r,case["resolution_sha256"],**opts)
        with self.assertRaises(ValueError):prepare_resolution(w,case["protected_request_sha256"],r,"a"*64,**opts)
        envelope=dict(operation="prepare_gb1_resolution",protected_request_json=w.decode(),protected_request_sha256=case["protected_request_sha256"],
                      resolution_json=r.decode(),resolution_sha256=case["resolution_sha256"],**opts)
        self.assertEqual(dispatch(envelope),prepare(case,["local:price"]))
        with self.assertRaises(ValueError):dispatch(dict(envelope,auto_search=True))

class GB1ResolutionRoundTests(unittest.TestCase):
    def start(self,case,ids,*,directives=None,anchors=None,waves=None,search=None,reader=None,**extra):
        from execution_workbench_gb1_resolution import start_resolution_checks
        w,r=raw(case["protected_request"]),raw(case["resolution"])
        options=dict(max_queries=36,max_urls_per_association=1,max_unique_urls=2,anchors=anchors or [],
                     query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=2)
        options.update(extra)
        return start_resolution_checks(w,case["protected_request_sha256"],r,case["resolution_sha256"],
             origin="FIXTURE",as_of="2026-12-25T23:00:00Z",focus={},check_ids=ids,waves=waves or [],
             directives=directives or [],options=options,search_reader=search,source_reader=reader,
             search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")

    def test_explicit_resolution_round_no_duplicate_preparation_or_unselected_transport(self):
        from unittest.mock import patch
        import execution_workbench_gb1_resolution as mod
        from test_execution_workbench_sources import Reader,A
        from test_execution_workbench_queries import Search
        case=bundle()["shared_counter_and_support"]
        ids=["local:price","startup:1","local:fee_rate"]
        sr=Search([dict(kind="web",url=A)]);rd=Reader({A:"Controlled fee information only"})
        with patch.object(mod,"_prepare_checks",wraps=mod._prepare_checks) as calls:
            blank=self.start(case,ids,search=sr,reader=rd)
            self.assertEqual(calls.call_count,1)
        self.assertEqual(blank["unanchored_public_checks"],["local:fee_rate"])
        self.assertFalse(sr.calls);self.assertFalse(rd.reads)
        for cid in ("local:price","startup:1","local:offer","unknown"):
            with self.subTest(cid=cid),self.assertRaises(ValueError):
                self.start(case,ids,directives=[dict(check_id=cid,urls=[A])],search=sr,reader=rd)
        with self.assertRaises(ValueError):
            self.start(case,ids,anchors=[dict(check_id="local:price",scope_anchor="Controlled anchor",intent="Read exact scope")],search=sr,reader=rd)
        with self.assertRaises(ValueError):
            self.start(case,ids,directives=[dict(check_id="local:fee_rate",urls=[A])],search=sr,reader=rd,association_key="WORKBENCH_TASK_ID")
        self.assertFalse(sr.calls);self.assertFalse(rd.reads)
        # Fixtures must use explicitly passed controlled import/reader, never
        # a default live provider merely because the fixture contains a URL.
        with self.assertRaises(ValueError):
            self.start(case,ids,directives=[dict(check_id="local:fee_rate",urls=[A])])
        with patch.object(mod,"_prepare_checks",wraps=mod._prepare_checks) as calls:
            out=self.start(case,ids,directives=[dict(check_id="local:fee_rate",urls=[A])],search=sr,reader=rd)
            self.assertEqual(calls.call_count,1)
        self.assertEqual(rd.reads,[A]);self.assertFalse(sr.calls)
        self.assertEqual(out["round"]["directives"],[dict(task_id=out["checks"]["local:fee_rate"]["task_id"],alternative=None,urls=[A])])
        self.assertEqual(out["original_resolution"],case["resolution"])
        self.assertTrue(all(not c["resolved"] for c in out["checks"].values()))
        self.assertFalse(out["execution_authorized"])

    def test_anchored_scoped_offline_cli_and_exact_snapshots(self):
        from datetime import datetime
        from unittest.mock import patch
        import execution_workbench_queries as queries
        import execution_workbench_sources as sources
        from execution_workbench_cli import dispatch
        from test_execution_workbench_sources import Reader,A,B
        from test_execution_workbench_queries import Search
        class Frozen(datetime):
            @classmethod
            def now(cls,tz=None):return cls(2026,12,25,23,0,tzinfo=tz)
        case=bundle()["shared_counter_and_support"]
        p=prepare(case,["local:fee_rate"]);scope=p["prepared_selected_checks"]["request"]["scope"]
        anchor=dict(check_id="local:fee_rate",scope_anchor=scope["business"],intent="Verify fee rate")
        sr=Search([dict(kind="web",url=A)]);rd=Reader({A:"Controlled fee information only"})
        with patch.object(queries,"datetime",Frozen),patch.object(sources,"datetime",Frozen):
            out=self.start(case,["local:fee_rate"],anchors=[anchor],search=sr,reader=rd)
            self.assertEqual(len(sr.calls),1);self.assertEqual(rd.reads,[A])
            w,r=raw(case["protected_request"]),raw(case["resolution"])
            envelope=dict(operation="gb1_resolution_round_snapshot",protected_request_json=w.decode(),
                protected_request_sha256=case["protected_request_sha256"],resolution_json=r.decode(),
                resolution_sha256=case["resolution_sha256"],origin="FIXTURE",as_of="2026-12-25T23:00:00Z",
                focus={},check_ids=["local:fee_rate"],waves=[],directives=[],
                options=dict(max_queries=36,max_urls_per_association=1,max_unique_urls=2,anchors=[anchor],
                    query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=2),
                search_snapshots={sr.calls[0]["phrase"]:[dict(kind="web",url=A)]},
                source_snapshots={A:"Controlled fee information only"})
            self.assertEqual(dispatch(envelope),out)
            with self.assertRaises(ValueError):dispatch(dict(envelope,source_snapshots={A:"Controlled fee information only",B:"Unused"}))

    def test_retained_context_and_new_claimed_pass_block_repeat_transport(self):
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A
        from test_execution_workbench_queries import Search
        cases=bundle();old=cases["complete_declarations_unresolved"];new=cases["complete_declarations_claimed_pass"]
        self.assertEqual(old["protected_request_sha256"],new["protected_request_sha256"])
        sr=Search([dict(kind="web",url=A)]);rd=Reader({A:"Controlled price information only"})
        got=self.start(old,["local:price"],directives=[dict(check_id="local:price",urls=[A])],search=sr,reader=rd)
        done=complete(got["round"],notes(got["round"]),recheck_by="2027-01-01T00:00:00Z")
        again=self.start(old,["local:price"],waves=done["waves"],search=sr,reader=rd)
        self.assertEqual(again["checks"]["local:price"]["route"],"UNTRUSTED_CONTEXT_FOR_REVIEW")
        held=self.start(new,["local:price"],waves=done["waves"],search=sr,reader=rd)
        self.assertEqual(held["checks"]["local:price"]["route"],"CLAIMED_STATUS_PENDING_EXTERNAL_PROOF")
        self.assertEqual(held["selected_public_context_check_ids"],[])
        self.assertTrue(held["prepared_selected_checks"]["retained_wave_history"])
        with self.assertRaises(ValueError):
            self.start(new,["local:price"],waves=done["waves"],directives=[dict(check_id="local:price",urls=[A])],search=sr,reader=rd)
        self.assertEqual(rd.reads,[A]);self.assertFalse(sr.calls)
        self.assertFalse(held["execution_authorized"])

class GB1ResolutionCompletionTests(unittest.TestCase):
    def start(self,case,ids,waves=None,source_reader=None,directives=None):
        from execution_workbench_gb1_resolution import start_resolution_checks
        w,r=raw(case["protected_request"]),raw(case["resolution"])
        return start_resolution_checks(w,case["protected_request_sha256"],r,case["resolution_sha256"],
             origin="FIXTURE",as_of="2026-12-25T23:00:00Z",focus={},check_ids=ids,waves=waves or [],
             directives=directives or [],options=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,
                 anchors=[],max_fresh_reads=1,lead_policy="BOUNDED_PRIORITY_COVERAGE"),source_reader=source_reader)

    def finish(self,case,round_,notes,expected=None):
        from execution_workbench_gb1_resolution import complete_resolution_checks
        return complete_resolution_checks(raw(case["protected_request"]),case["protected_request_sha256"],
            raw(case["resolution"]),case["resolution_sha256"],round_,notes,
            expected_resolution_round_fingerprint=expected or round_["resolution_round_fingerprint"],
            recheck_by="2027-01-01T00:00:00Z")

    def test_completion_preserves_exact_claim_wave_and_no_authority(self):
        from execution_intelligence import _fingerprint
        from execution_workbench_round import complete
        from execution_workbench_cli import dispatch
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A
        case=bundle()["shared_counter_and_support"]
        got=self.start(case,["local:price","startup:1","local:fee_rate"],source_reader=Reader({A:"Controlled fee context"}),
            directives=[dict(check_id="local:fee_rate",urls=[A])])
        ns=notes(got["round"])
        done=self.finish(case,got,ns)
        self.assertEqual(done["protected_request_sha256"],case["protected_request_sha256"])
        self.assertEqual(done["resolution_sha256"],case["resolution_sha256"])
        self.assertEqual(done["response_fingerprint"],case["resolution"]["response_fingerprint"])
        self.assertEqual(done["resolution_round_fingerprint"],got["resolution_round_fingerprint"])
        old=complete(got["round"],ns,recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(done["completed_context"],old)
        self.assertEqual(done["wave_fingerprint"],_fingerprint(old["waves"][-1]))
        self.assertEqual(done["context_note_check_ids"],["local:fee_rate"])
        self.assertEqual(done["original_hold_status"],case["resolution"]["status"])
        self.assertEqual(done["original_resolution"],case["resolution"])
        self.assertFalse(done["execution_authorized"]);self.assertFalse(done["independent_review_authenticated"])
        envelope=dict(operation="complete_gb1_resolution_round",protected_request_json=raw(case["protected_request"]).decode(),
            protected_request_sha256=case["protected_request_sha256"],resolution_json=raw(case["resolution"]).decode(),
            resolution_sha256=case["resolution_sha256"],resolution_round=got,notes=ns,
            expected_resolution_round_fingerprint=got["resolution_round_fingerprint"],recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(dispatch(envelope),done)

    def test_rehashed_outer_changes_or_other_resolution_cannot_relabel_round(self):
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A
        cases=bundle();case=cases["complete_declarations_unresolved"];other=cases["complete_declarations_claimed_pass"]
        got=self.start(case,["local:price"],source_reader=Reader({A:"Controlled price context"}),
            directives=[dict(check_id="local:price",urls=[A])])
        ns=notes(got["round"])
        with self.assertRaises(ValueError):self.finish(case,got,ns,expected="a"*64)
        with self.assertRaises(ValueError):self.finish(other,got,ns)
        for mutation in ("claim","selection","task","permission"):
            changed=copy.deepcopy(got)
            if mutation=="claim":changed["checks"]["local:price"]["original_claim"]["reason"]="Different supplied claim."
            elif mutation=="selection":changed["selected_check_ids"]=["local:fee_rate"]
            elif mutation=="task":changed["checks"]["local:price"]["task_id"]="wrong-task"
            else:changed["execution_authorized"]=True
            changed["resolution_round_fingerprint"]=_gb1_digest({k:v for k,v in changed.items() if k!="resolution_round_fingerprint"})
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):self.finish(case,changed,ns)
        # A valid generic round collected for a different public check is
        # not transferable merely by rehashing the outer resolution context.
        other_round=self.start(case,["local:fee_rate"],source_reader=Reader({A:"Controlled fee context"}),
            directives=[dict(check_id="local:fee_rate",urls=[A])])
        changed=copy.deepcopy(got);changed["round"]=other_round["round"]
        changed["resolution_round_fingerprint"]=_gb1_digest({k:v for k,v in changed.items() if k!="resolution_round_fingerprint"})
        with self.assertRaises(ValueError):self.finish(case,changed,notes(other_round["round"]))

    def test_reuse_existing_body_for_new_scoped_association_without_reader(self):
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A
        case=bundle()["complete_declarations_unresolved"]
        got=self.start(case,["local:price"],source_reader=Reader({A:"Controlled source context"}),
            directives=[dict(check_id="local:price",urls=[A])])
        done=self.finish(case,got,notes(got["round"]))
        next_=self.start(case,["local:fee_rate"],waves=done["completed_context"]["waves"],
            directives=[dict(check_id="local:fee_rate",urls=[A])])
        self.assertEqual(next_["round"]["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual(next_["round"]["collection"]["metrics"]["retained_page_reuses"],1)
        second=self.finish(case,next_,notes(next_["round"]))
        self.assertEqual(second["context_note_check_ids"],["local:fee_rate"])
        self.assertEqual(len(second["completed_context"]["waves"]),2)

    def test_review_queue_preserves_actual_notes_missing_reads_and_unreviewed_separately(self):
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A,B
        case=bundle()["complete_declarations_unresolved"]
        got=self.start(case,["local:price","local:fee_rate","proof:adversarial_review"],
            source_reader=Reader({A:"Controlled quote",B:"Controlled other context"}),
            directives=[dict(check_id="local:price",urls=[A]),dict(check_id="local:fee_rate",urls=[A])])
        ns=notes(got["round"])
        self.assertEqual(len(ns),2)
        done=self.finish(case,got,ns[:1])
        queue=done["check_review_queue"]
        self.assertEqual(set(queue),{"local:price","local:fee_rate","proof:adversarial_review"})
        reviewed=[(cid,r) for cid,q in queue.items() for r in q["new_reviewed_context"]]
        unreviewed=[(cid,r) for cid,q in queue.items() for r in q["new_unreviewed_context"]]
        self.assertEqual(len(reviewed),1);self.assertEqual(len(unreviewed),1)
        self.assertEqual(done["context_note_check_ids"],[reviewed[0][0]])
        self.assertEqual(reviewed[0][1]["quote"],"Controlled quote")
        self.assertEqual(reviewed[0][1]["url"],A)
        self.assertEqual(reviewed[0][1]["text_sha256"],got["round"]["collection"]["pages"][0]["text_sha256"])
        self.assertEqual(queue["proof:adversarial_review"]["new_reviewed_context"],[])
        self.assertTrue(all(not q["resolved"] and not q["independent_review_authenticated"] for q in queue.values()))
        # A declared missing read must not appear as a reviewed or available body.
        got=self.start(case,["local:price"],source_reader=Reader({}),
            directives=[dict(check_id="local:price",urls=[A])])
        missing=self.finish(case,got,[])
        self.assertEqual(missing["context_note_check_ids"],[])
        self.assertEqual(len(missing["check_review_queue"]["local:price"]["new_missing_reads"]),1)
        self.assertEqual(missing["check_review_queue"]["local:price"]["new_reviewed_context"],[])
