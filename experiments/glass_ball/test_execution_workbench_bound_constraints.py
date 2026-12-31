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


def case(a,b,basis=BASIS,operator="AT_MOST",threshold="10",*,raw_bodies=None,classification="SUPPORTS_CONTEXT",fixture_scope=None):
    req,ds=inputs();ds=ds[:2]
    if fixture_scope is not None:
        from execution_workbench import build
        req["scope"]=fixture_scope
        tid=next(t["task_id"] for t in build(req)["next_tasks"] if t["lever"]=="permissions")
        ds=[dict(d,task_id=tid) for d in ds]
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
    def test_exact_interval_envelopes_conditional_only(self):
        from execution_workbench_bound_constraints import diagnose
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            suffix=terms(basis)
            for op,threshold,limits,expected in (
                ("AT_MOST","10",(("5","7"),("11","14")),("CONDITIONAL_BOUND_SATISFACTION","CONDITIONAL_BOUND_BREACH")),
                ("AT_LEAST","10",(("5","7"),("11","14")),("CONDITIONAL_BOUND_BREACH","CONDITIONAL_BOUND_SATISFACTION")),
                ("AT_MOST","10",(("9","11"),("5","10")),("UNKNOWN","CONDITIONAL_BOUND_SATISFACTION")),
                ("AT_LEAST","-2.1",(("-5.5","-2.1"),("-2.1","0")),("UNKNOWN","CONDITIONAL_BOUND_SATISFACTION")),
            ):
                with self.subTest(basis=basis,operator=op,limits=limits):
                    quotes=["between "+lo+" and "+hi+" "+suffix for lo,hi in limits]
                    args=case(*quotes,basis,op,threshold)
                    before=prioritize(*args);out=diagnose(*args);rows=by_alt(out)
                    self.assertEqual(out["scalar_priority"],before)
                    self.assertFalse(out["execution_authorized"])
                    self.assertFalse(out["best_proven"])
                    self.assertIsNone(out["selected_alternative"])
                    for alt,ends,quote,status in zip(("Owned","Authorized brokerage"),limits,quotes,expected):
                        row=rows[alt];test=row["constraint_tests"][0]
                        self.assertEqual((test["lower_inclusive"],test["upper_inclusive"],test["status"]),(*ends,status))
                        self.assertTrue(row["quoted_bounds_admitted_for_conditional_triage"])
                        self.assertTrue(row["independent_review_required"])
                        self.assertFalse(row["resolved"])
                        bounds=row["quoted_bounds"]
                        self.assertEqual([(b["relation"],b["value"]) for b in bounds],
                                         [("LOWER_INCLUSIVE",ends[0]),("UPPER_INCLUSIVE",ends[1])])
                        for b in bounds:
                            self.assertEqual((b["quote"],b["basis"],b["exact_line_occurrences"]),(quote,basis,1))
                            self.assertEqual(b["derivation"],"CONSERVATIVE_INTERVAL_ENVELOPE")
                        for k in ("review_id","url","text_sha256","note_fingerprint"):
                            self.assertEqual(bounds[0][k],bounds[1][k])
                        self.assertIsNot(bounds[0]["basis"],bounds[1]["basis"])
                    self.assertTrue(all(r["local_quote_value_for_triage"] is None
                                        for r in before["numeric_comparison"]["comparisons"][0]["cells"]))

    def test_interval_invalid_qualified_mixed_or_reversed_remain_held(self):
        from execution_workbench_bound_constraints import diagnose
        suffix=terms(BASIS);a="between 5 and 7 "+suffix;b="between 11 and 14 "+suffix
        for quote,body in (
            (a,"not "+a),(a,"estimated\n"+a),(a,"if approved:\n"+a),
            (a,a+"\n"+a+" or more"),(a,a+"\n unless approved"),
            (a,a+"\nnot "+a),(a,a+" or more"),
            ("between 7 and 5 "+suffix,"between 7 and 5 "+suffix),
            ("between 5 and 5 "+suffix,"between 5 and 5 "+suffix),
            ("between 5 USD and 7 "+suffix,"between 5 USD and 7 "+suffix),
            ("between 5 and 7 EUR per eligible unit per month","between 5 and 7 EUR per eligible unit per month"),
            ("between about 5 and 7 "+suffix,"between about 5 and 7 "+suffix),
            ("between 5 and 7 "+suffix+" or 8","between 5 and 7 "+suffix+" or 8"),
            ("between 5 and 7 "+suffix+" + tax","between 5 and 7 "+suffix+" + tax"),
        ):
            with self.subTest(body=body):
                row=by_alt(diagnose(*case(quote,b,raw_bodies={A:body,B:b})))["Owned"]
                self.assertEqual(row["constraint_tests"][0]["status"],"UNKNOWN")
                self.assertFalse(row["quoted_bounds_admitted_for_conditional_triage"])
        for mode in ("stale","scope","contrary"):
            args=case(a,b,classification="CONTRADICTS" if mode=="contrary" else "SUPPORTS_CONTEXT")
            if mode=="stale":args[0]=dict(args[0],as_of="2027-02-01T00:00:00Z")
            if mode=="scope":args[4][0]["scope_match"]="MISMATCH"
            row=by_alt(diagnose(*args))["Owned"]
            self.assertEqual(row["constraint_tests"][0]["status"],"UNKNOWN")
            self.assertFalse(row["quoted_bounds_admitted_for_conditional_triage"])

    def test_interval_competing_parent_and_conflicting_mapped_bound(self):
        from execution_workbench_bound_constraints import diagnose
        suffix=terms(BASIS);url="https://third.example/interval"
        args=case("between 5 and 7 "+suffix,"between 11 and 14 "+suffix)
        req,waves,tid=args[:3]
        directives=[dict(task_id=tid,alternative="Owned",urls=[url])]
        quote="between 8 and 9 "+suffix
        col=collect(req,directives,reader=Reader({url:quote}));rid=col["review_items"][0]["review_id"]
        waves.append(dict(request=req,directives=directives,collection=col,
            notes=[dict(review_id=rid,quote=quote,classification="SUPPORTS_CONTEXT",
                        claim="Separate synthetic interval",decision_effect="Review exact matched basis")],
            expected_fingerprint=col["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z"))
        row=by_alt(diagnose(*args))["Owned"]
        self.assertIn("UNMAPPED_COMPETING_PARENT_BOUND_CONTEXT",row["holds"])
        self.assertEqual(row["constraint_tests"][0]["status"],"UNKNOWN")
        disposition=dict(candidate_id=row["competing_parent_candidates"][0]["candidate_id"],
                         disposition="NOT_RELEVANT",reason="Synthetic explicit scope disposition")
        cleared=by_alt(diagnose(*args,parent_candidate_reviews=[disposition]))["Owned"]
        self.assertEqual(cleared["constraint_tests"][0]["status"],"CONDITIONAL_BOUND_SATISFACTION")
        args[4][0]["review_ids"].append(rid)
        mapped=by_alt(diagnose(*args))["Owned"]
        self.assertIn("CONFLICTING_QUOTED_BOUNDS",mapped["holds"])
        self.assertEqual(mapped["constraint_tests"][0]["status"],"UNKNOWN")
        self.assertEqual(len(mapped["quoted_bounds"]),4)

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


def priority_fixture(basis=BASIS,*,left=None,right=None,raw_bodies=None,classification="SUPPORTS_CONTEXT",fixture_scope=None):
    left=left or "at least 11 "+terms(basis)
    right=right or "at most 10 "+terms(basis)
    args=case(left,right,basis,raw_bodies=raw_bodies,classification=classification,fixture_scope=fixture_scope)
    args[3].append(dict(key="second",question="Check second necessary scope",matched_basis="Exact additional time basis",
                        decision_consequence="Check declared necessary time"))
    second_basis=BASIS_DAYS if basis==BASIS_TIME else BASIS_TIME
    args[5].append(dict(criterion="second",basis=second_basis,baseline="Owned"))
    args[7]["constraints"].append(dict(criterion="second",basis=second_basis,operator="AT_MOST",threshold="5"))
    return args


class BoundNativePriorityTests(unittest.TestCase):
    def rows(self,out):return {(r["criterion"]["key"],r["alternative"]):r for r in out["queue"]}

    def test_exact_interval_native_priority_routes_only_remaining_questions(self):
        from execution_workbench_priority_round import start_priority
        from execution_workbench_bound_constraints import diagnose
        from test_execution_workbench_queries import Search
        url="https://fixture.example/interval-second"
        opts=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[],dispatch_scope="EXACT_PRIORITY_CRITERIA")
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            suffix=terms(basis)
            args=priority_fixture(basis,left="between 11 and 14 "+suffix,right="between 5 and 7 "+suffix)
            def call(flag):
                search=Search([dict(kind="web",url=url)])
                reader=Reader({url:"3 "+terms(args[5][1]["basis"])})
                out=start_priority(*args,directives=[],options=opts,search_reader=search,
                                   source_reader=reader,include_bound_priority=flag)
                return out,len(search.calls),len(reader.reads)
            base,bq,br=call(False);updated,uq,ur=call(True)
            self.assertEqual((bq,br,uq,ur),(2,1,1,1))
            old=self.rows(base["priority"]);new=self.rows(updated["priority"])
            self.assertEqual(set(old),set(new))
            self.assertEqual(base["priority"]["numeric_comparison"],updated["priority"]["numeric_comparison"])
            self.assertEqual(new["term","Owned"]["route"],"VERIFY_CONDITIONAL_BOUND_BREACH")
            self.assertEqual(new["term","Authorized brokerage"]["route"],"REVIEW_CONDITIONAL_BOUND_SATISFACTION")
            self.assertEqual(new["second","Owned"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
            self.assertEqual(new["second","Authorized brokerage"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
            self.assertEqual(updated["priority"],prioritize(*args,include_bound_priority=True))
            bound_by_id={r["cell_id"]:r for r in diagnose(*args)["bound_cells"]}
            for row in new.values():
                self.assertEqual(row["quoted_bound_context"],bound_by_id[row["cell_id"]])
                self.assertFalse(row["resolved"])
                self.assertTrue(row["independent_review_required"])
            self.assertFalse(updated["execution_authorized"])
            self.assertFalse(updated["priority"]["opportunity_rejected"])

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


def continuation_fixture(basis=BASIS):
    """Two distinct retained leads; both produced before exact bound opt-in."""
    from execution_workbench_priority_round import start_priority
    from test_execution_workbench import scope
    synthetic_scope=(scope("Fixture recurring license","Fixture license buyers","Recurring usage right") if basis==BASIS else
        scope("Fixture staffed support","Fixture support buyers","Reserved staff time") if basis==BASIS_TIME else
        scope("Fixture matched delivery","Fixture shipment buyers","Scheduled delivery commitment"))
    args=priority_fixture(basis,fixture_scope=synthetic_scope)
    urls={"Owned":"https://fixture.example/owned","Authorized brokerage":"https://fixture.example/other"}
    class DistinctSearch:
        def __init__(self):self.calls=[]
        def search(self,item):
            self.calls.append(item)
            alt="Owned" if " Owned " in item["phrase"] else "Authorized brokerage"
            return [dict(kind="web",url=urls[alt])]
    search=DistinctSearch()
    options=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=2,anchors=[],
                 dispatch_scope="EXACT_PRIORITY_CRITERIA",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0)
    first=start_priority(*args,directives=[],options=options,search_reader=search)
    return args,first,urls,len(search.calls)


class BoundPriorityContinuationTests(unittest.TestCase):
    opts=dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
    zero=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],
              dispatch_scope="EXACT_PRIORITY_CRITERIA",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0)

    def test_offline_native_matches_competent_manual_retains_both_leads(self):
        from execution_workbench_priority_round import start_priority,prepare_bound_priority_continuation,start_bound_priority_continuation
        from execution_workbench_continuation import prepare_multi_continuation_round,start_multi_continuation_round
        from execution_workbench_cli import dispatch
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            args,first,urls,searches=continuation_fixture(basis);origins=[first["round"]]
            self.assertEqual(searches,2)
            old=prepare_multi_continuation_round(first["request"],args[1],origins,**self.opts)
            self.assertEqual(set(old["round_preview"]["fresh_source_urls"]),set(urls.values()))
            hold=start_priority(*args,include_bound_priority=True,directives=[],options=self.zero)
            expected=prepare_multi_continuation_round(hold["request"],args[1],[*origins,hold["round"]],**self.opts)
            p=prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts)
            # Ephemeral origin is deliberately tagged/re-fingerprinted;
            # every semantic manual selection and original trace is the same.
            for k in ("directives","leads","active_request","next_round_options","allocation_metrics"):
                self.assertEqual(p["continuation_manifest"]["continuation"][k],expected["continuation"][k])
            self.assertEqual(p["continuation_manifest"]["round_preview"],expected["round_preview"])
            self.assertEqual({k:v for k,v in p["priority_hold_round"].items() if k not in ("round_fingerprint","priority_continuation_ephemeral_hold")},
                             {k:v for k,v in hold["round"].items() if k!="round_fingerprint"})
            self.assertTrue(p["priority_hold_round"]["priority_continuation_ephemeral_hold"])
            self.assertEqual(p["continuation_manifest"]["round_preview"]["fresh_source_urls"],[urls["Authorized brokerage"]])
            self.assertEqual(len(p["continuation_manifest"]["continuation"]["leads"]),2)
            self.assertEqual({r["alternative"]:r["status"] for r in expected["continuation"]["leads"]},
                             {"Owned":"EXPLICIT_DEFERRAL_RETAINED","Authorized brokerage":"SELECTED_FOR_NEXT_REVIEW_WAVE"})
            pages={u:"Synthetic term from preexisting exact lead" for u in urls.values()}
            oldreader=Reader(pages)
            start_multi_continuation_round(first["request"],args[1],origins,**self.opts,
                                           expected_fingerprint=old["manifest_fingerprint"],source_reader=oldreader)
            reader=Reader(pages)
            outcome=start_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts,
                expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
            self.assertCountEqual(oldreader.reads,list(urls.values()))
            self.assertEqual(reader.reads,[urls["Authorized brokerage"]])
            self.assertEqual(outcome["round"]["continuation_manifest_fingerprint"],p["continuation_manifest"]["manifest_fingerprint"])
            self.assertEqual(outcome["round"]["prior_waves"],args[1])
            self.assertIsNone(outcome["round"]["search_result"])
            self.assertFalse(outcome["execution_authorized"])
            env=dict(zip(("request","waves","task_id","criteria","mappings","measures","observations","policy"),args))
            env.update(operation="prepare_bound_priority_continuation",prior_rounds=origins,continuation_options=self.opts)
            self.assertEqual(dispatch(env),p)
            env.update(operation="bound_priority_continuation_snapshot",expected_fingerprint=p["manifest_fingerprint"],
                       source_snapshots={urls["Authorized brokerage"]:pages[urls["Authorized brokerage"]]})
            self.assertEqual(dispatch(env)["round"]["directives"],outcome["round"]["directives"])

    def test_new_current_evidence_reopens_without_stale_hold_and_binds_receipt(self):
        from execution_workbench_priority_round import prepare_bound_priority_continuation,start_bound_priority_continuation
        args,first,urls,_=continuation_fixture();origins=[first["round"]]
        p=prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts)
        changes=[]
        equal=deepcopy(args);equal[7]["constraints"][0]["threshold"]="11";changes.append(equal)
        protected=deepcopy(args);protected[7]["nondeferrable_criteria"]=["second"];changes.append(protected)
        stale=deepcopy(args);stale[0]=dict(stale[0],as_of="2027-02-01T00:00:00Z");changes.append(stale)
        mismatch=deepcopy(args);mismatch[4][0]["scope_match"]="MISMATCH";changes.append(mismatch)
        for updated in changes:
            new=prepare_bound_priority_continuation(*updated,prior_rounds=origins,continuation_options=self.opts)
            self.assertNotEqual(p["manifest_fingerprint"],new["manifest_fingerprint"])
            self.assertEqual(set(new["continuation_manifest"]["round_preview"]["fresh_source_urls"]),set(urls.values()))
            reader=Reader({})
            with self.assertRaises(ValueError):start_bound_priority_continuation(*updated,prior_rounds=origins,
                continuation_options=self.opts,expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
            self.assertEqual(reader.reads,[])

    def test_hold_cannot_be_bypassed_and_original_explicit_origin_stays_held(self):
        from execution_workbench_priority_round import prepare_bound_priority_continuation
        from execution_workbench_round import start
        from execution_workbench_archive import pack
        args,first,urls,_=continuation_fixture();origins=[first["round"]]
        p=prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts)
        hold=p["priority_hold_round"]
        blocked=next(x for x in p["continuation_manifest"]["continuation"]["leads"] if x["alternative"]=="Owned")
        assoc={k:blocked[k] for k in ("task_id","alternative")}
        resume=dict(assoc,origin_round_fingerprint=hold["round_fingerprint"])
        with self.assertRaises(ValueError):prepare_bound_priority_continuation(*args,prior_rounds=origins,
            continuation_options=dict(self.opts,resume_origins=[resume]))
        with self.assertRaises(ValueError):prepare_bound_priority_continuation(*args,prior_rounds=[*origins,hold],
            continuation_options=self.opts)
        other=next(x for x in p["continuation_manifest"]["continuation"]["leads"] if x["alternative"]!="Owned")
        other_assoc={k:other[k] for k in ("task_id","alternative")}
        original_hold=start(first["request"],args[1],[dict(other_assoc,urls=[other["url"]])],
            **{k:v for k,v in self.zero.items() if k!="dispatch_scope"},defer_associations=[other_assoc])
        held=prepare_bound_priority_continuation(*args,prior_rounds=[*origins,original_hold],continuation_options=self.opts)
        self.assertFalse(held["continuation_manifest"]["round_preview"]["fresh_source_urls"])
        resumed=prepare_bound_priority_continuation(*args,prior_rounds=[*origins,original_hold],continuation_options=dict(
            self.opts,resume_origins=[dict(other_assoc,origin_round_fingerprint=original_hold["round_fingerprint"])]))
        self.assertEqual(resumed["continuation_manifest"]["round_preview"]["fresh_source_urls"],[other["url"]])
        expired=list(args);expired[0]=dict(args[0],as_of="2027-02-01T00:00:00Z")
        with self.assertRaises(ValueError):prepare_bound_priority_continuation(*expired,prior_rounds=[*origins,hold],
            continuation_options=self.opts)
        trapped=pack(args[1],rounds=[*origins,hold]);archived_expired=list(expired);archived_expired[1]=trapped
        with self.assertRaises(ValueError):prepare_bound_priority_continuation(*archived_expired,
            prior_rounds=dict(archive_fingerprint=trapped["archive_fingerprint"],round_fingerprints=trapped["round_order"]),
            continuation_options=self.opts)
        with self.assertRaises(ValueError):prepare_bound_priority_continuation(*args,prior_rounds=origins*16,
            continuation_options=self.opts)
        archive=pack(args[1],rounds=origins)
        archived=list(args);archived[1]=archive
        selector=dict(archive_fingerprint=archive["archive_fingerprint"],round_fingerprints=[origins[0]["round_fingerprint"]])
        native=prepare_bound_priority_continuation(*archived,prior_rounds=selector,continuation_options=self.opts)
        self.assertEqual(native,p)

    def test_committed_unreviewed_body_routes_existing_exact_pending_recovery(self):
        from execution_workbench_priority_round import prepare_bound_priority_continuation,start_bound_priority_continuation
        from execution_workbench_round import complete,start_retained_review_round
        args,first,urls,_=continuation_fixture();origins=[first["round"]]
        p=prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts)
        rr=start_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts,
            expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({urls["Authorized brokerage"]:"Unreviewed fixture body"}))["round"]
        done=complete(rr,[],recheck_by="2027-01-01T00:00:00Z")
        current=[done["next_request"],done["waves"],*args[2:]]
        later=prepare_bound_priority_continuation(*current,prior_rounds=origins,continuation_options=self.opts)
        self.assertEqual(later["next_action"],"REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT")
        self.assertEqual(later["continuation_manifest"]["round_preview"]["fresh_source_urls"],[])
        receipt=later["priority_preparation"]["pending_recovery"]["receipt"]
        worksheet=receipt["worksheet"]
        self.assertEqual(len(worksheet["batches"]),1)
        b=worksheet["batches"][0]
        local=start_retained_review_round(current[0],current[1],worksheet,b["batch_fingerprint"])
        self.assertEqual(local["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual(local["directives"][0]["urls"],[urls["Authorized brokerage"]])
        self.assertFalse(local["execution_authorized"])
        # A completed continuation has no new discovered leads. Inherited
        # temporary deferrals may otherwise survive expiry via the descendant.
        expired=[dict(current[0],as_of="2027-02-01T00:00:00Z"),*current[1:]]
        reopened=prepare_bound_priority_continuation(*expired,prior_rounds=origins,continuation_options=self.opts)
        self.assertIn(urls["Owned"],reopened["continuation_manifest"]["round_preview"]["fresh_source_urls"])
        with self.assertRaises(ValueError):prepare_bound_priority_continuation(*expired,prior_rounds=[*origins,rr],
            continuation_options=self.opts)
        from execution_workbench_archive import pack
        arch=pack(current[1],rounds=[*origins,rr])
        with self.assertRaises(ValueError):prepare_bound_priority_continuation(expired[0],arch,*expired[2:],prior_rounds=dict(
            archive_fingerprint=arch["archive_fingerprint"],round_fingerprints=arch["round_order"]),continuation_options=self.opts)

    def test_appended_counterevidence_preserved_and_not_reopened_as_generic_lead(self):
        from execution_workbench_priority_round import prepare_bound_priority_continuation
        args,first,urls,_=continuation_fixture();origins=[first["round"]]
        req,waves,tid=args[:3]
        url="https://fixture.example/contrary"
        quote="at most 9 "+terms(BASIS)
        ds=[dict(task_id=tid,alternative="Owned",urls=[url])]
        col=collect(req,ds,reader=Reader({url:quote}))
        rid=col["review_items"][0]["review_id"]
        waves.append(dict(request=req,directives=ds,collection=col,
            notes=[dict(review_id=rid,quote=quote,classification="CONTRADICTS",
                claim="Fixture counterevidence",decision_effect="Review before another lead")],
            expected_fingerprint=col["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z"))
        p=prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts)
        row=next(r for r in p["priority_preparation"]["priority"]["queue"] if r["criterion"]["key"]=="second" and r["alternative"]=="Owned")
        self.assertFalse(row["conditionally_nondecisive"])
        self.assertEqual(row["route"],"MAP_RETAINED_PARENT_COUNTEREVIDENCE")
        self.assertEqual(p["continuation_manifest"]["round_preview"]["fresh_source_urls"],[urls["Authorized brokerage"]])
        self.assertEqual(len(p["continuation_manifest"]["continuation"]["leads"]),2)

    def test_reproducible_continuation_baseline_callbacks(self):
        from execution_workbench_bound_constraint_benchmark import run_priority_continuation
        r=run_priority_continuation(repeats=1)
        self.assertEqual(r["exact_manual_selection_matches"],9)
        self.assertEqual(r["totals"],dict(retained_leads=18,original_search_callbacks=18,
            continuation_search_callbacks=0,native_source_callbacks=18,manual_source_callbacks=15,integrated_source_callbacks=15))
        self.assertEqual(r["top_level_history_validations"],dict(native=18,manual=36,integrated=18))
        self.assertEqual(r["actual_provider_calls"],0)

    def test_parent_only_request_restores_exact_child_and_uses_pending_recovery(self):
        from execution_workbench_priority_round import prepare_bound_priority_continuation,start_bound_priority_continuation
        from execution_workbench_round import complete,start_retained_review_round
        args,first,urls,_=continuation_fixture();origins=[first["round"]]
        p=prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts)
        rr=start_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts,
            expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({urls["Authorized brokerage"]:"Unreviewed fixture body"}))["round"]
        done=complete(rr,[],recheck_by="2027-01-01T00:00:00Z")
        current=[args[0],done["waves"],*args[2:]]
        later=prepare_bound_priority_continuation(*current,prior_rounds=origins,continuation_options=self.opts)
        self.assertEqual(later["next_action"],"REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT")
        self.assertFalse(later["continuation_manifest"]["round_preview"]["fresh_source_urls"])
        worksheet=later["priority_preparation"]["pending_recovery"]["receipt"]["worksheet"]
        b=worksheet["batches"][0]
        restored=worksheet["active_request"]
        self.assertTrue(restored["supplemental"]);self.assertNotIn("supplemental",args[0])
        result=start_retained_review_round(restored,current[1],worksheet,b["batch_fingerprint"])
        self.assertEqual(result["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual(result["directives"][0]["urls"],[urls["Authorized brokerage"]])


class RetainedCriterionRestorationTests(unittest.TestCase):
    def child(self,args,classification,cutoff="2027-01-01T00:00:00Z"):
        from execution_workbench import build
        from execution_workbench_decisions import criterion_task
        req,waves,tid,criteria=args[:4]
        spec=criterion_task(next(t for t in build(req)["tasks"] if t["task_id"]==tid),criteria[0])
        expanded={**req,"supplemental":[spec]}
        child=next(t["task_id"] for t in build(expanded)["tasks"] if t.get("key")==spec["key"])
        url="https://fixture.example/retained-child"
        quote="at most 9 "+terms(args[5][0]["basis"])
        ds=[dict(task_id=child,alternative="Owned",urls=[url])]
        col=collect(expanded,ds,reader=Reader({url:None if classification=="MISSING" else quote}))
        notes=[] if classification in ("MISSING","UNREVIEWED") else [dict(review_id=col["review_items"][0]["review_id"],
            quote=quote,classification=classification,claim="Synthetic exact child context",decision_effect="Review exact criterion")]
        waves.append(dict(request=expanded,directives=ds,collection=col,notes=notes,
            expected_fingerprint=col["collection_fingerprint"],recheck_by=cutoff))
        return expanded,child

    def test_six_retained_states_no_silent_omission(self):
        from execution_workbench_priority_round import prepare_priority,start_priority
        from test_execution_workbench_queries import Search
        for classification in ("MISSING","UNREVIEWED","UNKNOWN","SUPPORTS_CONTEXT","OUT_OF_SCOPE","CONTRADICTS"):
            a=priority_fixture();expanded,child=self.child(a,classification)
            explicit=[expanded,*a[1:]]
            for flag in (False,True):
                original=prioritize(*a,include_bound_priority=flag)
                self.assertEqual(original,prioritize(*explicit,include_bound_priority=flag))
                row=next(r for r in original["queue"] if r["criterion"]["key"]=="term" and r["alternative"]=="Owned")
                self.assertEqual(row["route"],"RECOVER_PENDING_SOURCE_CONTEXT" if classification in ("MISSING","UNREVIEWED") else "MAP_RETAINED_CRITERION_CONTEXT")
                other=next(r for r in original["queue"] if r["criterion"]["key"]=="second" and r["alternative"]=="Owned")
                self.assertFalse(other["conditionally_nondecisive"])
            prepared=prepare_priority(*a,include_bound_priority=True)
            self.assertEqual(prepared,prepare_priority(*explicit,include_bound_priority=True))
            self.assertIn(child,{r["task_id"] for r in prepared["workbench"]["tasks"]})
            self.assertNotIn("supplemental",a[0])
            search=Search([dict(kind="web",url="https://fixture.example/second")])
            result=start_priority(*a,include_bound_priority=True,directives=[],options=dict(max_queries=2,max_urls_per_association=1,
                max_unique_urls=1,anchors=[],dispatch_scope="EXACT_PRIORITY_CRITERIA"),search_reader=search,
                source_reader=Reader({"https://fixture.example/second":"Fixture terms"}))
            self.assertEqual(len(search.calls),2)
            self.assertFalse(result["execution_authorized"])

    def test_expired_child_not_automatically_restored_and_changed_explicit_rejected(self):
        a=priority_fixture();expanded,child=self.child(a,"CONTRADICTS",cutoff="2026-12-26T00:00:00Z")
        a[0]=dict(a[0],as_of="2026-12-27T00:00:00Z")
        out=prioritize(*a,include_bound_priority=True)
        self.assertNotIn(child,{t["task_id"] for t in out["all_execution_tasks"]})
        self.assertEqual(next(r for r in out["queue"] if r["criterion"]["key"]=="second" and r["alternative"]=="Owned")["route"],"DEFER_PENDING_BLOCKER_REVIEW")
        bad=deepcopy(expanded);bad["supplemental"][0]["question"]="Changed declared criterion"
        with self.assertRaises(ValueError):prioritize(bad,*a[1:],include_bound_priority=True)

    def test_tool_choice_observed_nonpublic_child_recovery_preserves_actual_gate(self):
        from test_execution_workbench_tools import inputs as tool_inputs
        from execution_workbench_tools import prepare_tool_choice
        from execution_workbench_decisions import criterion_task
        from execution_workbench import build
        req,profile,impls=tool_inputs()
        pre=prepare_tool_choice(req,[],profile,impls,[])
        parent=next(t for t in pre["workbench"]["tasks"] if t["task_id"]==pre["parent_task_id"])
        criterion=next(c for c in pre["criteria"] if c["key"]=="actual_permission")
        spec=criterion_task(parent,criterion)
        expanded={**pre["request"],"supplemental":[*pre["request"]["supplemental"],spec]}
        tid=next(t["task_id"] for t in build(expanded)["tasks"] if t.get("key")==spec["key"])
        url="https://fixture.example/retained-permission"
        ds=[dict(task_id=tid,alternative="Provider X",urls=[url])]
        col=collect(expanded,ds,reader=Reader({url:"Unreviewed synthetic permission context"}))
        waves=[dict(request=expanded,directives=ds,collection=col,notes=[],
            expected_fingerprint=col["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z")]
        result=prepare_tool_choice(req,waves,profile,impls,[])
        explicit=prepare_tool_choice(expanded,waves,profile,impls,[])
        self.assertEqual(result["request"],explicit["request"])
        self.assertEqual(result["pending_recovery"],explicit["pending_recovery"])
        self.assertEqual(len(result["pending_recovery"]["receipt"]["worksheet"]["batches"]),1)
        self.assertNotIn("actual_permission",{x["criterion"] for x in result["public_associations"]})
        self.assertFalse(result["execution_authorized"])

class RemainingDecisiveBoundRetrieval(unittest.TestCase):
    opts=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[],dispatch_scope="EXACT_PRIORITY_CRITERIA")
    url="https://fixture.example/complement"

    def test_single_missing_endpoint_dispatch_and_mapped_native_satisfaction(self):
        from execution_workbench_priority_round import start_priority,prepare_priority
        from execution_workbench_round import start,complete
        from execution_workbench_decisions import criterion_task
        from execution_workbench import build
        from test_execution_workbench_round import notes
        from test_execution_workbench_queries import Search
        from test_execution_workbench import request
        from test_execution_workbench_scope_adjudication import CASES
        for basis,spec in zip((BASIS,BASIS_TIME,BASIS_DAYS),CASES,strict=False):
            scope=request(*spec[:3])["scope"]
            for op,left,complement,relation in (
                ("AT_MOST","at least 5","at most 8","UPPER_INCLUSIVE"),
                ("AT_LEAST","at most 12","at least 11","LOWER_INCLUSIVE")):
                with self.subTest(basis=basis,operator=op):
                    suffix=terms(basis);quote=complement+" "+suffix
                    args=case(left+" "+suffix,quote,basis,op,"10",fixture_scope=scope)
                    req,waves,tid,criteria,mappings,measures,_,policy=args
                    old=prioritize(*args)
                    self.assertEqual(next(r for r in old["queue"] if r["alternative"]=="Owned")["route"],"RESOLVE_DECISIVE_EVIDENCE")
                    search=Search([dict(kind="web",url=self.url)]);reader=Reader({self.url:quote})
                    result=start_priority(*args,directives=[],options=self.opts,search_reader=search,source_reader=reader,include_bound_priority=True)
                    row=next(r for r in result["priority"]["queue"] if r["alternative"]=="Owned")
                    self.assertEqual(row["route"],"RETRIEVE_REMAINING_DECISIVE_BOUND")
                    self.assertEqual([r["required_relation"] for r in row["remaining_decisive_bounds"]],[relation])
                    self.assertEqual(row["quoted_bound_context"]["constraint_tests"][0]["status"],"UNKNOWN")
                    self.assertEqual((len(search.calls),len(reader.reads)),(1,1))
                    child=result["criterion_links"]["term"]["task_id"]
                    self.assertEqual(result["focused_dispatch"]["allowed_associations"],[dict(task_id=child,alternative="Owned")])
                    auto=result["round"]
                    self.assertEqual([(r["task_id"],r["alternative"]) for r in auto["collection"]["review_items"]],[(child,"Owned")])
                    # Competent explicit native baseline: exact same child,
                    # one bounded retrieval, all other associations deferred.
                    parent=next(t for t in build(req)["tasks"] if t["task_id"]==tid)
                    child_spec=criterion_task(parent,criteria[0])
                    expanded=dict(req,supplemental=[child_spec])
                    manual_work=build(expanded)
                    manual_child=next(t["task_id"] for t in manual_work["tasks"] if t.get("key")==child_spec["key"])
                    other=[dict(task_id=t["task_id"],alternative=a) for t in manual_work["tasks"] for a in t["alternatives"] or [None]
                           if (t["task_id"],a)!=(manual_child,"Owned")]
                    ms=Search([dict(kind="web",url=self.url)]);mr=Reader({self.url:quote})
                    manual=start(expanded,waves,[],max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                        defer_associations=other,search_reader=ms,source_reader=mr)
                    self.assertEqual((search.calls,reader.reads),(ms.calls,mr.reads))
                    self.assertEqual(auto["collection"]["review_items"],manual["collection"]["review_items"])
                    for capture in (auto,manual):
                        ns=notes(capture)
                        done=complete(capture,ns,recheck_by="2027-01-01T00:00:00Z")
                        m=deepcopy(mappings)
                        next_args=[done["next_request"],done["waves"],tid,criteria,m,measures,[],policy]
                        # Unmapped new note is never admitted as a bound.
                        unmap=prepare_priority(*next_args,include_bound_priority=True)
                        self.assertEqual(next(r for r in unmap["priority"]["queue"] if r["alternative"]=="Owned")["route"],"MAP_RETAINED_CRITERION_CONTEXT")
                        next(r for r in m if r["alternative"]=="Owned")["review_ids"].append(ns[0]["review_id"])
                        checked=prepare_priority(*next_args,include_bound_priority=True)
                        r=next(r for r in checked["priority"]["queue"] if r["alternative"]=="Owned")
                        self.assertEqual(r["route"],"REVIEW_CONDITIONAL_BOUND_SATISFACTION")
                        self.assertFalse(r["resolved"])
                        self.assertFalse(checked["execution_authorized"])

    def test_no_automatic_requery_after_mapped_child_or_straddling_or_held_bound(self):
        from execution_workbench_priority_round import start_priority
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        from test_execution_workbench_queries import Search
        suffix=terms(BASIS)
        for left,body,classification in (
            ("between 9 and 11 "+suffix,None,"SUPPORTS_CONTEXT"),
            ("at least 5 "+suffix,"if approved:\n"+"at least 5 "+suffix,"SUPPORTS_CONTEXT"),
            ("at least 5 "+suffix,None,"CONTRADICTS"),
        ):
            args=case(left,"at most 8 "+suffix,raw_bodies=None if body is None else {A:body,B:"at most 8 "+suffix},classification=classification)
            search=Search([dict(kind="web",url=self.url)]);reader=Reader({self.url:"at most 8 "+suffix})
            result=start_priority(*args,directives=[],options=self.opts,search_reader=search,source_reader=reader,include_bound_priority=True)
            self.assertNotEqual(next(r for r in result["priority"]["queue"] if r["alternative"]=="Owned")["route"],"RETRIEVE_REMAINING_DECISIVE_BOUND")
            self.assertEqual(search.calls,[])
        args=case("at least 5 "+suffix,"at most 8 "+suffix)
        out=start_priority(*args,directives=[],options=self.opts,search_reader=Search([dict(kind="web",url=self.url)]),
                           source_reader=Reader({self.url:"at least 6 "+suffix}),include_bound_priority=True)
        n=notes(out["round"]);done=complete(out["round"],n,recheck_by="2027-01-01T00:00:00Z")
        m=deepcopy(args[4]);next(r for r in m if r["alternative"]=="Owned")["review_ids"].append(n[0]["review_id"])
        search=Search([dict(kind="web",url=self.url)]);reader=Reader({self.url:"at most 8 "+suffix})
        rerun=start_priority(done["next_request"],done["waves"],args[2],args[3],m,args[5],[],args[7],
                            directives=[],options=self.opts,search_reader=search,source_reader=reader,include_bound_priority=True)
        row=next(r for r in rerun["priority"]["queue"] if r["alternative"]=="Owned")
        self.assertEqual(row["remaining_bound_retrieval_status"],"EXPLICIT_RECHECK_REQUIRED")
        self.assertEqual(row["quoted_bound_context"]["constraint_tests"][0]["status"],"UNKNOWN")
        self.assertEqual(search.calls,[]);self.assertEqual(reader.reads,[])

class PunctuatedExactIntervalTests(unittest.TestCase):
    def test_reviewed_interval_envelopes_against_independent_oracle_and_legacy_between(self):
        from decimal import Decimal
        from execution_workbench_bound_constraints import diagnose
        from test_execution_workbench import request
        from test_execution_workbench_scope_adjudication import CASES
        decisive=unknown=0
        for basis,spec in zip((BASIS,BASIS_TIME,BASIS_DAYS),CASES,strict=False):
            suffix=terms(basis);scope=request(*spec[:3])["scope"]
            for op,t,limits in (
                ("AT_MOST","10",(("5","7"),("11","14"))),
                ("AT_LEAST","10",(("5","7"),("11","14"))),
                ("AT_MOST","10.5",(("9.5","11.25"),("0","10.5"))),
                ("AT_LEAST","10",(("9","10"),("5","8"))),
            ):
                expected=[]
                for lo,hi in limits:
                    a,b,x=map(Decimal,(lo,hi,t))
                    expected.append("CONDITIONAL_BOUND_BREACH" if (a>x if op=="AT_MOST" else b<x) else
                                    "CONDITIONAL_BOUND_SATISFACTION" if (b<=x if op=="AT_MOST" else a>=x) else "UNKNOWN")
                prior=by_alt(diagnose(*case(*["between "+l+" and "+u+" "+suffix for l,u in limits],
                                            basis,op,t,fixture_scope=scope)))
                for form in ("EN_DASH","LABELED_ASCII"):
                    quotes=[(lo+"–"+hi if form=="EN_DASH" else "range: "+lo+" - "+hi)+" "+suffix for lo,hi in limits]
                    args=case(*quotes,basis,op,t,fixture_scope=scope)
                    rep=diagnose(*args);rs=by_alt(rep)
                    self.assertIn("nonnegative en-dash",rep["limitation"])
                    self.assertIn("explicitly range-labelled ASCII hyphen",rep["limitation"])
                    for alt,ends,quote,status in zip(("Owned","Authorized brokerage"),limits,quotes,expected,strict=True):
                        row=rs[alt];test=row["constraint_tests"][0]
                        self.assertTrue(row["quoted_bounds_admitted_for_conditional_triage"])
                        self.assertEqual(test["status"],status)
                        self.assertEqual(test,prior[alt]["constraint_tests"][0])
                        self.assertEqual([(x["relation"],x["value"]) for x in row["quoted_bounds"]],
                                         [("LOWER_INCLUSIVE",ends[0]),("UPPER_INCLUSIVE",ends[1])])
                        self.assertTrue(all(x["quote"]==quote and x["basis"]==basis and x["exact_line_occurrences"]==1 for x in row["quoted_bounds"]))
                        self.assertFalse(row["resolved"]);self.assertTrue(row["independent_review_required"])
                        decisive+=status!="UNKNOWN";unknown+=status=="UNKNOWN"
                    self.assertEqual(rep["scalar_priority"],prioritize(*args))
                    self.assertTrue(all(r["local_quote_value_for_triage"] is None for r in rep["scalar_priority"]["numeric_comparison"]["comparisons"][0]["cells"]))
                    self.assertFalse(rep["execution_authorized"]);self.assertFalse(rep["best_proven"])
        self.assertEqual((decisive,unknown),(36,12))

    def test_ambiguous_arithmetic_and_qualified_or_mixed_punctuation_remain_held(self):
        from execution_workbench_bound_constraints import diagnose
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            suffix=terms(basis);right="at most 8 "+suffix
            clean="5–7 "+suffix
            invalid=[
                ("5-7 "+suffix,None),("-5–-2 "+suffix,None),("range 5--7 "+suffix,None),
                ("5—7 "+suffix,None),("5−7 "+suffix,None),("5/7 "+suffix,None),
                ("range 7-5 "+suffix,None),("7–7 "+suffix,None),("range 5-7 "+suffix+" + tax",None),
                ("5–7 other "+suffix,None),("5 "+suffix+"–7 "+suffix,None),
                ("approximately "+clean,None),(clean,"if approved:\n"+clean),(clean,"not "+clean),
                (clean,clean+"\n unless approved"),(clean,clean+"\nnot "+clean),
                (clean,clean+"\n"+clean+" or more"),
            ]
            for quote,body in invalid:
                with self.subTest(basis=basis,quote=quote,body=body):
                    args=case(quote,right,basis,raw_bodies=None if body is None else {A:body,B:right})
                    row=by_alt(diagnose(*args))["Owned"]
                    self.assertFalse(row["quoted_bounds_admitted_for_conditional_triage"])
                    self.assertEqual(row["constraint_tests"][0]["status"],"UNKNOWN")
            for quote in ("5 – 7 "+suffix,"range 5–7 "+suffix,"range 5-7 "+suffix):
                self.assertTrue(by_alt(diagnose(*case(quote,right,basis)))["Owned"]["quoted_bounds_admitted_for_conditional_triage"])

    def test_punctuated_range_rejects_directly_wrapped_qualified_range_heading(self):
        from execution_workbench_bound_constraints import diagnose
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            suffix=terms(basis);right="at most 8 "+suffix
            for quote in ("11–14 "+suffix,"range: 11-14 "+suffix):
                for heading in ("estimated range:","indicative range:","projected range:",
                                "approximate range:","typical range:","assumed range:",
                                "not a guaranteed range:"):
                    with self.subTest(basis=basis,quote=quote,heading=heading):
                        args=case(quote,right,basis,raw_bodies={A:heading+"\n"+quote,B:right})
                        row=by_alt(diagnose(*args))["Owned"]
                        self.assertFalse(row["quoted_bounds_admitted_for_conditional_triage"])
                        self.assertEqual(row["constraint_tests"][0]["status"],"UNKNOWN")
                args=case(quote,right,basis,raw_bodies={A:"ordinary fixture range:\n"+quote,B:right})
                self.assertTrue(by_alt(diagnose(*args))["Owned"]["quoted_bounds_admitted_for_conditional_triage"])

    def test_native_dispatch_matches_existing_explicit_interval_semantics(self):
        from execution_workbench_priority_round import start_priority
        from test_execution_workbench_queries import Search
        opts=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[],dispatch_scope="EXACT_PRIORITY_CRITERIA")
        url="https://fixture.example/interval-second"
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            suffix=terms(basis)
            def invoke(left,right):
                args=priority_fixture(basis,left=left+" "+suffix,right=right+" "+suffix)
                search=Search([dict(kind="web",url=url)]);reader=Reader({url:"3 "+terms(args[5][1]["basis"])})
                out=start_priority(*args,directives=[],options=opts,search_reader=search,source_reader=reader,include_bound_priority=True)
                return out,(search.calls,reader.reads)
            b,calls=invoke("between 11 and 14","between 5 and 7")
            for left,right in (("11–14","5–7"),("range 11-14","range: 5 - 7")):
                r,new_calls=invoke(left,right)
                self.assertEqual(calls,new_calls)
                self.assertEqual(r["focused_dispatch"]["allowed_associations"],b["focused_dispatch"]["allowed_associations"])
                routes=lambda v:{(x["criterion"]["key"],x["alternative"]):x["route"] for x in v["priority"]["queue"]}
                self.assertEqual(routes(r),routes(b))
                self.assertEqual(routes(r)["second","Owned"],"DEFER_PENDING_BLOCKER_REVIEW")
                self.assertFalse(r["execution_authorized"])
