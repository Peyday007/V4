"""Synthetic exact reviewed bound lines; never real terms or recommendations."""
import unittest
from copy import deepcopy
from test_execution_workbench_sources import inputs,Reader,A,B
from execution_workbench_sources import collect
from test_execution_workbench_numeric import BASIS
from execution_workbench_priority_value import prioritize

BASIS_TIME={"unit":"minutes","currency":None,"denominator":"per eligible unit","period":"per month"}
BASIS_DAYS={"unit":"days","currency":None,"denominator":"per service unit","period":"per contract"}


def terms(basis):
    return " ".join((basis["currency"] if basis["unit"]=="currency" else basis["unit"],basis["denominator"],basis["period"]))


def case(a,b,basis=BASIS,operator="AT_MOST",threshold="10",*,raw_bodies=None,classification="SUPPORTS_CONTEXT"):
    req,ds=inputs();ds=ds[:2]
    body=raw_bodies or {A:a,B:b}
    col=collect(req,ds,reader=Reader(body))
    notes=[dict(review_id=x["review_id"],quote=a if x["url"]==A else b,
                classification=classification if x["url"]==A else "SUPPORTS_CONTEXT",
                claim="Synthetic exact bound fixture",decision_effect="Independently verify matched stated term")
           for x in col["review_items"]]
    waves=[dict(request=req,directives=ds,collection=col,notes=notes,
                expected_fingerprint=col["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z")]
    criteria=[dict(key="term",question="Compare fixture stated terms",matched_basis="Exact supplied unit and term",
                   decision_consequence="Check declared necessary limit")]
    mappings=[dict(criterion="term",alternative=x["alternative"],review_ids=[x["review_id"]],scope_match="MATCHED_CONTEXT") for x in col["review_items"]]
    measures=[dict(criterion="term",basis=basis,baseline="Owned")]
    policy=dict(objective=req["scope"]["objective"],constraints=[dict(criterion="term",basis=basis,operator=operator,threshold=threshold)])
    return [req,waves,ds[0]["task_id"],criteria,mappings,measures,[],policy]


def by_alt(report):
    return {x["alternative"]:x for x in report["bound_cells"]}


class BoundConstraintTests(unittest.TestCase):
    def test_concrete_new_decision_coverage_and_no_scalar_promotion(self):
        from execution_workbench_bound_constraints import diagnose
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            suffix=terms(basis)
            for op,left,right,left_expected,right_expected in (
                ("AT_MOST","at most 10","at least 11","CONDITIONAL_BOUND_SATISFACTION","CONDITIONAL_BOUND_BREACH"),
                ("AT_LEAST","at least 10","at most 9","CONDITIONAL_BOUND_SATISFACTION","CONDITIONAL_BOUND_BREACH"),
                ("AT_MOST","at least 10","at most 12","UNKNOWN","UNKNOWN"),
                ("AT_LEAST","at most 10","at least 8","UNKNOWN","UNKNOWN")):
                args=case(left+" "+suffix,right+" "+suffix,basis,op)
                old=prioritize(*args);out=diagnose(*args)
                rows=by_alt(out)
                self.assertEqual(out["scalar_priority"],old)
                self.assertEqual(rows["Owned"]["constraint_tests"][0]["status"],left_expected)
                self.assertEqual(rows["Authorized brokerage"]["constraint_tests"][0]["status"],right_expected)
                self.assertTrue(all(x["local_quote_value_for_triage"] is None for x in old["numeric_comparison"]["comparisons"][0]["cells"]))
                self.assertFalse(out["execution_authorized"])
                self.assertFalse(out["best_proven"])
                self.assertIsNone(out["selected_alternative"])

    def test_clipped_negation_compound_and_estimate_held(self):
        from execution_workbench_bound_constraints import diagnose
        suffix=terms(BASIS)
        a="at most 5 "+suffix;b="at least 11 "+suffix
        for fragment,body in ((a,"not "+a),(a,"if approved, "+a),(a,a+" or more"),
            (a,a+"\nnot "+a),(a,"not\n"+a+" or less"),
            (a,"not\n"+a),(a,"not\r\n"+a),(a,"estimated\n"+a),
            (a,"not\n\n"+a),(a,"subject to\n"+a),
            (a,"if approved:\n"+a),(a,"unless waived,\r\n"+a),
            (a,"if approved, subject to final review:\n"+a),(a,"if approved, otherwise restricted:\n"+a),
            (a,"General terms, if approved:\n"+a),(a,"10–\n"+a),(a,a+"\n/year"),
            (a,a+"\n or more"),(a,a+"\r\n or less"),(a,a+"\n unless approved"),
            ("approximately 5 "+suffix,"approximately 5 "+suffix),
            ("at most 5 "+suffix+" or 6 "+suffix,"at most 5 "+suffix+" or 6 "+suffix),
            ("up to 5 "+suffix,"up to 5 "+suffix),
            ("at most 5 EUR per eligible unit per month","at most 5 EUR per eligible unit per month")):
            with self.subTest(body=body):
                out=diagnose(*case(fragment,b,raw_bodies={A:body,B:b}))
                row=by_alt(out)["Owned"]
                self.assertEqual(row["constraint_tests"][0]["status"],"UNKNOWN")
                self.assertFalse(row["quoted_bounds_admitted_for_conditional_triage"])

    def test_stale_scope_and_counterevidence_held_current_unchanged(self):
        from execution_workbench_bound_constraints import diagnose
        suffix=terms(BASIS)
        for mode in ("stale","scope","contrary"):
            args=case("at most 5 "+suffix,"at least 11 "+suffix,classification="CONTRADICTS" if mode=="contrary" else "SUPPORTS_CONTEXT")
            if mode=="stale":args[0]=dict(args[0],as_of="2027-02-01T00:00:00Z")
            if mode=="scope":args[4][0]["scope_match"]="MISMATCH"
            out=diagnose(*args);self.assertEqual(by_alt(out)["Owned"]["constraint_tests"][0]["status"],"UNKNOWN")
            self.assertFalse(out["execution_authorized"])

    def test_unmapped_competing_parent_and_contradictory_interval_never_clear(self):
        from execution_workbench_bound_constraints import diagnose
        suffix=terms(BASIS);newurl="https://third.example/terms"
        args=case("at most 5 "+suffix,"at least 11 "+suffix)
        req,waves,tid=args[:3]
        directives=[dict(task_id=tid,alternative="Owned",urls=[newurl])]
        quote="at least 7 "+suffix
        col=collect(req,directives,reader=Reader({newurl:quote}))
        rid=col["review_items"][0]["review_id"]
        waves.append(dict(request=req,directives=directives,collection=col,
            notes=[dict(review_id=rid,quote=quote,classification="SUPPORTS_CONTEXT",
                        claim="Separate synthetic bound",decision_effect="Review exact matched basis")],
            expected_fingerprint=col["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z"))
        row=by_alt(diagnose(*args))["Owned"]
        self.assertFalse(row["quoted_bounds_admitted_for_conditional_triage"])
        self.assertIn("UNMAPPED_COMPETING_PARENT_BOUND_CONTEXT",row["holds"])
        c=row["competing_parent_candidates"][0]
        disposition=dict(candidate_id=c["candidate_id"],disposition="NOT_RELEVANT",reason="Synthetic explicit scope disposition")
        cleared=by_alt(diagnose(*args,parent_candidate_reviews=[disposition]))["Owned"]
        self.assertEqual(cleared["constraint_tests"][0]["status"],"CONDITIONAL_BOUND_SATISFACTION")
        args[4][0]["review_ids"].append(rid)
        mapped=by_alt(diagnose(*args))["Owned"]
        self.assertIn("CONFLICTING_QUOTED_BOUNDS",mapped["holds"])
        self.assertEqual(mapped["constraint_tests"][0]["status"],"UNKNOWN")
        self.assertEqual(len(mapped["quoted_bounds"]),2)

    def test_cli(self):
        from execution_workbench_bound_constraints import diagnose
        from execution_workbench_cli import dispatch
        args=case("no more than 8 "+terms(BASIS),"no less than 11 "+terms(BASIS))
        fields=("request","waves","task_id","criteria","mappings","measures","observations","policy")
        self.assertEqual(diagnose(*args),dispatch(dict(operation="diagnose_quoted_bound_constraints",**dict(zip(fields,args)))))


if __name__=="__main__":unittest.main()


def priority_fixture(basis=BASIS,*,left=None,right=None,raw_bodies=None,classification="SUPPORTS_CONTEXT"):
    left=left or "at least 11 "+terms(basis)
    right=right or "at most 10 "+terms(basis)
    args=case(left,right,basis,raw_bodies=raw_bodies,classification=classification)
    args[3].append(dict(key="second",question="Check second necessary scope",matched_basis="Exact additional time basis",
                        decision_consequence="Check declared necessary time"))
    second_basis=BASIS_DAYS if basis==BASIS_TIME else BASIS_TIME
    args[5].append(dict(criterion="second",basis=second_basis,baseline="Owned"))
    args[7]["constraints"].append(dict(criterion="second",basis=second_basis,operator="AT_MOST",threshold="5"))
    return args


class BoundNativePriorityTests(unittest.TestCase):
    def rows(self,out):return {(r["criterion"]["key"],r["alternative"]):r for r in out["queue"]}

    def test_real_focused_callbacks_retained_tasks_and_same_checked_replay(self):
        from execution_workbench_priority_round import start_priority,prepare_priority,start_literal_priority
        from execution_workbench_cli import dispatch
        from test_execution_workbench_queries import Search
        from unittest.mock import patch
        import execution_workbench_priority_round as pr
        from execution_workbench_bound_constraints import diagnose
        from execution_intelligence import _fingerprint
        url="https://fixture.example/time"
        opts=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[],dispatch_scope="EXACT_PRIORITY_CRITERIA")
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            args=priority_fixture(basis)
            second_body="3 "+terms(args[5][1]["basis"])
            def call(flag):
                search=Search([dict(kind="web",url=url)]);reader=Reader({url:second_body})
                out=start_priority(*args,directives=[],options=opts,search_reader=search,source_reader=reader,include_bound_priority=flag)
                return out,search.calls,reader.reads
            old,oldqueries,oldreads=call(False)
            with patch.object(pr,"_challenge",wraps=pr._challenge) as c,patch.object(pr,"_compare",wraps=pr._compare) as compare:
                out,queries,reads=call(True)
            self.assertEqual((c.call_count,compare.call_count),(1,1))
            self.assertEqual((len(oldqueries),len(queries),len(oldreads),len(reads)),(2,1,1,1))
            self.assertEqual(len(old["round"]["directives"]),2)
            self.assertEqual(len(out["round"]["directives"]),1)
            self.assertEqual(out["round"]["directives"][0]["alternative"],"Authorized brokerage")
            def canonical_links(x):
                return {k:dict(v,source_cell_ids=sorted(v["source_cell_ids"])) for k,v in x.items()}
            self.assertEqual(canonical_links(out["criterion_links"]),canonical_links(old["criterion_links"]))
            self.assertEqual(out["priority"]["numeric_comparison"],old["priority"]["numeric_comparison"])
            rows=self.rows(out["priority"]);base=self.rows(old["priority"])
            self.assertEqual(set(rows),set(base))
            self.assertEqual(rows["term","Owned"]["route"],"VERIFY_CONDITIONAL_BOUND_BREACH")
            self.assertEqual(rows["term","Authorized brokerage"]["route"],"REVIEW_CONDITIONAL_BOUND_SATISFACTION")
            self.assertEqual(rows["second","Owned"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
            self.assertEqual(rows["second","Owned"]["conditional_bound_blocker_cell_ids"],[rows["term","Owned"]["cell_id"]])
            self.assertEqual(rows["second","Authorized brokerage"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
            expected={r["cell_id"]:r for r in diagnose(*args)["bound_cells"]}
            for key,row in rows.items():
                self.assertEqual(row["cell_id"],base[key]["cell_id"])
                self.assertEqual(row["constraint_tests"],base[key]["constraint_tests"])
                self.assertEqual(row["quoted_bound_context"],expected[row["cell_id"]])
                self.assertTrue(row["independent_review_required"]);self.assertFalse(row["resolved"])
            self.assertFalse(out["execution_authorized"]);self.assertFalse(out["priority"]["opportunity_rejected"])
            self.assertEqual(prioritize(*args,include_bound_priority=True),out["priority"])
            self.assertEqual(prioritize(*args),old["priority"])
            fields=("request","waves","task_id","criteria","mappings","measures","observations","policy")
            env=dict(zip(fields,args))
            self.assertEqual(dispatch(dict(operation="prepare_priority_round",**env,include_bound_priority=True)),
                             prepare_priority(*args,include_bound_priority=True))
            self.assertEqual(dispatch(dict(operation="prioritize_decision",**env,include_bound_priority=True)),out["priority"])
            # Imported snapshot path uses precisely the actual focused query.
            by_phrase={q["phrase"]:[dict(kind="web",url=url)] for q in queries}
            captured=dispatch(dict(operation="priority_round_snapshot",**env,include_bound_priority=True,
                directives=[],options=opts,search_snapshots=by_phrase,source_snapshots={url:second_body}))
            self.assertEqual(captured["priority"],out["priority"])
            self.assertEqual(captured["round"]["directives"],out["round"]["directives"])
            literal=start_literal_priority(*args[:6],args[7],directives=[],options=opts,search_reader=Search([dict(kind="web",url=url)]),
                source_reader=Reader({url:second_body}),include_bound_priority=True)
            self.assertEqual(literal["literal_priority"]["preparation"]["priority"],out["priority"])
            self.assertEqual(literal["dispatch"]["round"]["directives"],out["round"]["directives"])
            # A new annotation consumer must not mutate the numeric evidence.
            original=deepcopy(out["priority"]["numeric_comparison"])
            rows["term","Owned"]["quoted_bound_context"]["quoted_bounds"][0]["basis"]["period"]="changed"
            self.assertEqual(out["priority"]["numeric_comparison"],original)

    def test_unknown_or_protected_context_never_creates_bound_deferral(self):
        from execution_workbench_priority_round import prepare_priority
        suffix=terms(BASIS)
        cases=(
            priority_fixture(left="at least 10 "+suffix),
            priority_fixture(left="at most 12 "+suffix),
            priority_fixture(left="at least 11 EUR per eligible unit per month"),
            priority_fixture(raw_bodies={A:"if approved:\n"+"at least 11 "+suffix,B:"at most 10 "+suffix}),
            priority_fixture(classification="CONTRADICTS"),
        )
        for args in cases:
            rows=self.rows(prepare_priority(*args,include_bound_priority=True)["priority"])
            self.assertIn(rows["second","Owned"]["route"],("RETRIEVE_DECISIVE_CONTEXT","MAP_RETAINED_PARENT_COUNTEREVIDENCE"))
            self.assertFalse(rows["second","Owned"]["conditionally_nondecisive"])
        same=priority_fixture(BASIS_TIME)
        same[5][1]["basis"]=same[7]["constraints"][1]["basis"]=BASIS_TIME
        rows=self.rows(prepare_priority(*same,include_bound_priority=True)["priority"])
        self.assertEqual(rows["second","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        self.assertIn("UNMAPPED_COMPETING_PARENT_BOUND_CONTEXT",rows["second","Owned"]["quoted_bound_context"]["holds"])
        args=priority_fixture();args[7]["nondeferrable_criteria"]=["second"]
        rows=self.rows(prepare_priority(*args,include_bound_priority=True)["priority"])
        self.assertEqual(rows["term","Owned"]["route"],"VERIFY_CONDITIONAL_BOUND_BREACH")
        self.assertEqual(rows["second","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        args=priority_fixture();args[0]=dict(args[0],as_of="2027-02-01T00:00:00Z")
        rows=self.rows(prepare_priority(*args,include_bound_priority=True)["priority"])
        self.assertEqual(rows["second","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        args=priority_fixture();args[4][0]["scope_match"]="MISMATCH"
        self.assertEqual(self.rows(prepare_priority(*args,include_bound_priority=True)["priority"])["second","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        for bad in (None,1,"true",[]):
            with self.assertRaises(ValueError):prepare_priority(*priority_fixture(),include_bound_priority=bad)

    def test_competing_parent_bound_and_mixed_scalar_remain_held(self):
        from execution_workbench_priority_round import prepare_priority
        from execution_workbench_bound_constraints import diagnose
        args=priority_fixture();req,waves,tid=args[:3]
        url="https://third.example/competing"
        directives=[dict(task_id=tid,alternative="Owned",urls=[url])]
        quote="at most 9 "+terms(BASIS)
        col=collect(req,directives,reader=Reader({url:quote}));rid=col["review_items"][0]["review_id"]
        waves.append(dict(request=req,directives=directives,collection=col,
            notes=[dict(review_id=rid,quote=quote,classification="SUPPORTS_CONTEXT",
                claim="Competing synthetic term",decision_effect="Check scope")],
            expected_fingerprint=col["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z"))
        priority=prepare_priority(*args,include_bound_priority=True)["priority"];rows=self.rows(priority)
        self.assertEqual(rows["second","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        self.assertIn("UNMAPPED_COMPETING_PARENT_BOUND_CONTEXT",rows["term","Owned"]["quoted_bound_context"]["holds"])
        candidate=rows["term","Owned"]["quoted_bound_context"]["competing_parent_candidates"][0]
        excluded=dict(candidate_id=candidate["candidate_id"],disposition="NOT_RELEVANT",reason="Explicit fixture scope assessment")
        rows=self.rows(prepare_priority(*args,include_bound_priority=True,parent_candidate_reviews=[excluded])["priority"])
        self.assertEqual(rows["second","Owned"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
        args[4][0]["review_ids"].append(rid)
        rows=self.rows(prepare_priority(*args,include_bound_priority=True)["priority"])
        self.assertIn("CONFLICTING_QUOTED_BOUNDS",rows["term","Owned"]["quoted_bound_context"]["holds"])
        self.assertEqual(rows["second","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")

    def test_reproducible_native_and_competent_manual_callback_baselines(self):
        from execution_workbench_bound_constraint_benchmark import run_native_priority
        r=run_native_priority(repeats=1)
        self.assertEqual(r["exact_manual_dispatch_matches"],9)
        self.assertEqual(r["totals"],dict(native_search_callbacks=18,manual_search_callbacks=15,integrated_search_callbacks=15,
            native_source_callbacks=9,manual_source_callbacks=9,integrated_source_callbacks=9,
            native_source_associations=18,integrated_source_associations=15,retained_priority_cells=36))
        self.assertEqual(r["comparison_calls"],dict(native=9,manual=18,integrated=9))
        self.assertEqual(r["actual_provider_calls"],0)
