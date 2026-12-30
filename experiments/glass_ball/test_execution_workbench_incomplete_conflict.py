"""Synthetic partial conflict captures: retain exact retry without auto search."""
import hashlib
import unittest
from copy import deepcopy

from execution_workbench import build
from execution_workbench_cli import dispatch
from execution_workbench_queries import _provider_phrase_key
from execution_workbench_query_progress import prepare_query_progress, start_query_progress
from execution_workbench_round import start, complete
from test_execution_workbench import request
from test_execution_workbench_query_progress import Transport, notes, PAGE

OPTS=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)


class Controlled(Transport):
    def __init__(self,mode,identity="original",page=PAGE):
        super().__init__();self.mode=mode;self.identity=identity;self.page=page;self.refreshes=[]
    def search_with_acquisition(self,q):
        self.searches.append(q["phrase"])
        hit=dict(kind="web",url=self.page)
        raw=[hit]+([None] if self.mode=="invalid" else [hit]*64 if self.mode=="overflow" else [])
        return raw,("FIXTURE_PARTIAL_SEARCH" if self.mode=="error" else None),dict(
            id=hashlib.sha256(self.identity.encode()).hexdigest()[:32],mode="ACQUIRED",
            provider_key=dict(kind=q["kind"],phrase=_provider_phrase_key(q["phrase"])))
    def refresh_search_with_acquisition(self,q):
        self.refreshes.append(q["phrase"])
        return self.search_with_acquisition(q)


def original(family,mode,identity="original",lever="buyer"):
    req=request(family,"fixture buyers","fixture offer")
    req["as_of"]="2027-01-04T09:00:00Z";req["conflict_policy"]="FOCUS_NEW_CONFLICT_EVIDENCE"
    req["focus"]={lever:{"question":"Fixture "+lever+" path?", "alternatives":["A1","B1"],"decision":"Fixture choose path"}}
    w=build(req);t=next(x for x in w["next_tasks"] if x["lever"]==lever)
    pair=dict(task_id=t["task_id"],alternative="A1")
    defer=[dict(task_id=x["task_id"],alternative=alt) for x in w["next_tasks"]
           for alt in x["alternatives"] or [None] if dict(task_id=x["task_id"],alternative=alt)!=pair]
    anchors=[dict(pair,scope_anchor=family,alternative_anchor="A1",intent="Fixture "+lever+" path")]
    tr=Controlled(mode,identity)
    round_=start(req,[],[],anchors=anchors,defer_associations=defer,lead_policy="BOUNDED_PRIORITY_COVERAGE",search_reader=tr,source_reader=tr,**OPTS)
    out=complete(round_,notes(round_,label="CONTRADICTS"),recheck_by="2027-01-04T12:00:00Z")
    current=dict(out["next_request"],as_of="2027-01-04T10:00:00Z")
    return current,out["waves"],round_,pair,tr


def prepare(q,h,rs,**kw):return prepare_query_progress(q,h,rs,**OPTS,**kw)


class IncompleteConflictTests(unittest.TestCase):
    def test_partial_exact_conflict_is_not_spent_and_requires_explicit_retry(self):
        for family,lever in (("Fixture rental","buyer"),("Fixture service","competitors"),("Fixture license","permissions")):
            for mode in ("invalid","overflow","error"):
                with self.subTest(family=family,mode=mode):
                    q,h,r,pair,tr=original(family,mode,lever=lever)
                    before=deepcopy([q,h,r])
                    p=prepare(q,h,[r]);retry=prepare(q,h,[r],retry_failed_searches=True)
                    self.assertEqual(p["next_action"],"RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY")
                    self.assertFalse(p.get("temporary_conflict_query_holds"))
                    hold=p["temporary_incomplete_conflict_query_holds"][0]
                    self.assertEqual({k:hold[k] for k in pair},pair)
                    self.assertEqual(hold["attempts"][0]["search_fingerprint"],r["search_result"]["search_fingerprint"])
                    self.assertEqual(p["round_preview"]["search_phrases"],[])
                    self.assertEqual(retry["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
                    self.assertEqual(retry["round_preview"]["search_phrases"],[r["query_plan"]["queries"][0]["phrase"]])
                    self.assertEqual(retry["explicit_search_refresh_query_ids"],[retry["round_preview"]["query_plan"]["queries"][0]["query_id"]])
                    self.assertEqual(retry,dispatch(dict(operation="prepare_query_progress",request=q,waves=h,prior_rounds=[r],options=dict(OPTS,retry_failed_searches=True))))
                    self.assertEqual([q,h,r],before)
                    self.assertEqual(len(tr.searches),1);self.assertEqual(len(tr.reads),1)
                    self.assertFalse(retry["execution_authorized"])

    def test_clean_conflict_hold_remains_and_repeated_capture_not_authentication(self):
        q,h,r,pair,tr=original("Fixture clean","clean")
        for flag in (False,True):
            p=prepare(q,h,[r],retry_failed_searches=flag)
            self.assertEqual(p["next_action"],"SUPPLY_NEW_EXACT_CONFLICT_QUERY_OR_SOURCE")
            self.assertEqual(p["temporary_conflict_query_holds"],[pair])
            self.assertFalse(p.get("temporary_incomplete_conflict_query_holds"))
            self.assertFalse(p.get("explicit_search_refresh_query_ids"))
        self.assertEqual(len(tr.searches),1)

    def test_exact_refresh_requires_new_acquisition_and_preserves_old_conflicting_body(self):
        q,h,r,pair,tr=original("Fixture refresh","error")
        p=prepare(q,h,[r],retry_failed_searches=True)
        # Same old acquisition cannot be admitted as fresh, even supplied via exact receipt.
        with self.assertRaisesRegex(ValueError,"distinct route invocation"):
            start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
                retry_failed_searches=True,search_result=r["search_result"],**OPTS)
        reader=Controlled("clean","new","https://fixture.example/independent-terms")
        second=start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
            retry_failed_searches=True,search_reader=reader,source_reader=reader,**OPTS)
        self.assertEqual(reader.refreshes,tr.searches)
        self.assertEqual(len(reader.searches),1)
        self.assertFalse(second["execution_authorized"])
        self.assertEqual(second["search_result"]["queries"][0]["hits"][0]["url"],reader.page)
        reviewed=complete(second,notes(second,label="CONTRADICTS"),recheck_by="2027-01-04T12:00:00Z")
        after=prepare(dict(reviewed["next_request"],as_of="2027-01-04T11:00:00Z"),reviewed["waves"],[r,second])
        self.assertEqual(after["temporary_conflict_query_holds"],[pair])
        self.assertFalse(after.get("temporary_incomplete_conflict_query_holds"))
        self.assertEqual(after["next_action"],"SUPPLY_NEW_EXACT_CONFLICT_QUERY_OR_SOURCE")
        q2=dict(reviewed["next_request"],as_of="2027-01-04T11:00:00Z");h2=reviewed["waves"]
        defer=[dict(task_id=x["task_id"],alternative=alt) for x in build(q2)["next_tasks"]
              for alt in x["alternatives"] or [None] if dict(task_id=x["task_id"],alternative=alt)!=pair]
        class Cached(Controlled):
            def search_with_acquisition(self,q):
                hits,error,meta=super().search_with_acquisition(q)
                meta["mode"]="CACHE_REPLAY"
                return hits,error,meta
        for tr3,hold in ((Cached("error","original"),False),(Controlled("error","fourth"),True)):
            with self.subTest(new_acquisition=hold):
                third=start(q2,h2,[],anchors=r["query_plan"]["anchors"],defer_associations=defer,
                    lead_policy="BOUNDED_PRIORITY_COVERAGE",search_reader=tr3,source_reader=tr3,**OPTS)
                o=complete(third,notes(third,label="CONTRADICTS"),recheck_by="2027-01-04T12:00:00Z")
                now=dict(o["next_request"],as_of="2027-01-04T11:30:00Z")
                res=prepare(now,o["waves"],[r,second,third])
                self.assertEqual(bool(res.get("temporary_incomplete_conflict_query_holds")),hold)
                self.assertEqual(res.get("temporary_conflict_query_holds",[]),[] if hold else [pair])

    def test_global_acquisition_collision_cannot_clear_incomplete_conflict(self):
        family="Synthetic cross identity"
        q,h,r,pair,tr=original(family,"error")
        p=prepare(q,h,[r],retry_failed_searches=True)
        reader=Controlled("clean","new","https://fixture.example/independent-terms")
        second=start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
            retry_failed_searches=True,search_reader=reader,source_reader=reader,**OPTS)
        reviewed=complete(second,notes(second,label="CONTRADICTS"),recheck_by="2027-01-04T12:00:00Z")
        q2=dict(reviewed["next_request"],as_of="2027-01-04T11:00:00Z");h2=reviewed["waves"]
        other=dict(pair,alternative="B1")
        defer=[dict(task_id=x["task_id"],alternative=alt) for x in build(q2)["next_tasks"]
              for alt in x["alternatives"] or [None] if dict(task_id=x["task_id"],alternative=alt) not in [pair,other]]
        anchors=[dict(a,scope_anchor=family,alternative_anchor=a["alternative"],intent="Fixture buyer path") for a in [pair,other]]
        class Collision(Controlled):
            def search_with_acquisition(self,q):
                self.page="https://fixture.example/independent-terms" if " A1 " in q["phrase"] else "https://fixture.example/other-terms"
                return super().search_with_acquisition(q)
        tr3=Collision("clean","new")
        third=start(q2,h2,[],anchors=anchors,defer_associations=defer,
            lead_policy="BOUNDED_PRIORITY_COVERAGE",search_reader=tr3,source_reader=tr3,
            **dict(OPTS,max_queries=2,max_unique_urls=2,max_fresh_reads=2))
        o=complete(third,notes(third,label="CONTRADICTS"),recheck_by="2027-01-04T12:00:00Z")
        now=dict(o["next_request"],as_of="2027-01-04T11:30:00Z")
        res=prepare(now,o["waves"],[r,second,third])
        incomplete=res["temporary_incomplete_conflict_query_holds"]
        self.assertTrue(any({k:x[k] for k in pair}==pair for x in incomplete))
        self.assertNotIn(pair,res.get("temporary_conflict_query_holds",[]))
        self.assertFalse(any({k:x[k] for k in other}==other for x in incomplete))
        self.assertFalse(res["execution_authorized"])

if __name__=="__main__":unittest.main()
