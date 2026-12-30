"""Generic tool choice fixture; no actual tool/provider selection or search."""
import copy
import unittest
from test_execution_workbench import request


def inputs():
    req=request("Fixture document processing","Operations teams","Validated document")
    profile=dict(name="Process assigned document",eligible_unit="One eligible assignment",
        effect_identity="One validated result for the assignment",additional_gates=["content_quality"],
        required_output="Exact required fields and provenance",workload="Supplied matched 20-item fixture workload",
        jurisdiction="Declared fixture jurisdiction only",data_scope="Synthetic nonprivate document fields",
        quality_basis="Correct required fields per assigned eligible unit",
        latency_basis="End-to-end seconds per eligible assignment",
        cost_basis="All cash incurred and committed per assigned eligible unit over same observation window",
        recovery_requirement="No duplicate effect; unresolved result requires reconciliation")
    impls=[dict(name="Manual checklist",kind="MANUAL",identity="Competent indexed checklist"),
           dict(name="Local parser",kind="LOCAL",identity="Supplied deterministic parser revision"),
           dict(name="Provider X",kind="PROVIDER",identity="Explicit supplied fictional documented provider version")]
    return req,profile,impls


class ToolChoiceTests(unittest.TestCase):
    def test_exact_completed_search_replays_native_choice_and_snapshot_variants(self):
        from unittest.mock import patch
        import execution_workbench_queries as queries
        import execution_workbench_sources as sources
        from execution_workbench_tools import prepare_tool_choice,start_tool_choice,start_tool_choice_compact,expand_tool_receipt
        from execution_workbench_round import SearchReceiptPending
        from execution_workbench_cli import dispatch
        from test_execution_workbench_sources import Reader,A
        from test_execution_workbench_queries import Search
        from test_execution_workbench_pending_recovery import Clock,SCOPES
        from test_execution_workbench_numeric import BASIS
        hit=dict(kind="web",url=A);body={A:"Synthetic provider public context"}
        origin=dict(search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
        with patch.object(queries,"datetime",Clock),patch.object(sources,"datetime",Clock):
            for scope in SCOPES:
                req=request(*scope);_,p,impls=inputs()
                choice=prepare_tool_choice(req,[],p,impls,[])
                anchor=dict(task_id=choice["criterion_links"]["capability"],alternative="Provider X",
                            scope_anchor=scope[0],alternative_anchor="Provider X",intent="Supported operations")
                opts=dict(max_queries=3,max_urls_per_association=1,max_unique_urls=1,anchors=[anchor])
                terms=dict(measures=[dict(criterion="quoted_pricing",basis=BASIS,baseline="Manual checklist")],
                           observations=[],policy=dict(objective=req["scope"]["objective"],constraints=[
                               dict(criterion="quoted_pricing",basis=BASIS,operator="AT_MOST",threshold="10")]))
                for op,fn,extra,compact in (
                    ("tool_choice_round_snapshot",start_tool_choice,{},False),
                    ("tool_choice_priority_round_snapshot",start_tool_choice,dict(terms=terms),False),
                    ("tool_choice_priority_compact_round_snapshot",start_tool_choice_compact,dict(terms=terms),True),
                ):
                    with self.subTest(scope=scope,op=op):
                        initial=Search([hit]);bad_reader=Reader(body)
                        bad_source={} if not extra else dict(source_reader=object()) if not compact else dict(source_reader=bad_reader)
                        bad_origin=dict(origin,source_capture_origin="BAD") if compact else origin
                        with self.assertRaises(SearchReceiptPending) as caught:
                            fn(req,[],p,impls,[],directives=[],options=opts,search_reader=initial,**extra,**bad_origin,**bad_source)
                        receipt=caught.exception.capture["search_result"]
                        self.assertEqual(len(initial.calls),1)
                        self.assertEqual(caught.exception.capture["round_preview"]["fresh_source_urls"],[A])
                        self.assertEqual(bad_reader.reads,[])
                        reader=Reader(body)
                        replay=fn(req,[],p,impls,[],directives=[],options=opts,search_result=receipt,
                                  source_reader=reader,**extra,**origin)
                        self.assertEqual(reader.reads,[A]);self.assertEqual(len(initial.calls),1)
                        fresh=Search([hit]);fresh_reader=Reader(body)
                        expected=fn(req,[],p,impls,[],directives=[],options=opts,search_reader=fresh,
                                    source_reader=fresh_reader,**extra,**origin)
                        self.assertEqual((len(fresh.calls),fresh_reader.reads),(1,[A]))
                        self.assertEqual(replay,expected)
                        full=expand_tool_receipt(replay) if compact else replay
                        self.assertEqual(full["round"]["search_result"],receipt)
                        self.assertEqual(full["round"]["directives"],caught.exception.capture["round_preview"]["directives"])
                        self.assertEqual(len(full["choice"]["routes"]),33)
                        self.assertFalse(full["execution_authorized"])
                        env=dict(operation=op,request=req,waves=[],profile=p,implementations=impls,mappings=[],
                                 directives=[],options=opts,search_snapshots={},source_snapshots=body,search_result=receipt,**extra)
                        self.assertEqual(dispatch(env),expected)
                        staged=Search([hit])
                        with patch("execution_workbench_round._collect_ready",side_effect=AssertionError("collection during capture")):
                            capture=fn(req,[],p,impls,[],directives=[],options=opts,search_reader=staged,
                                       capture_search_only=True,**extra,**origin)
                            self.assertEqual(capture,caught.exception.capture)
                            self.assertEqual(len(staged.calls),1)
                            self.assertEqual(fn(req,[],p,impls,[],directives=[],options=opts,search_result=receipt,
                                capture_search_only=True,**extra,**origin),capture)
                            cli_capture=dict(env,source_snapshots={},capture_search_only=True)
                            self.assertEqual(dispatch(cli_capture),capture)
                            fresh_capture={k:v for k,v in cli_capture.items() if k!="search_result"}
                            fresh_capture["search_snapshots"]={initial.calls[0]["phrase"]:[hit]}
                            self.assertEqual(dispatch(fresh_capture),capture)
                            with self.assertRaises(ValueError):
                                dispatch(dict(fresh_capture,search_snapshots={**fresh_capture["search_snapshots"],"unused":[]}))
                            with self.assertRaises(ValueError):
                                dispatch(dict(cli_capture,source_snapshots=body))
                        self.assertEqual(dispatch(dict(env,search_result=capture["search_result"])),expected)
                        fresh_full=dict(fresh_capture,capture_search_only=False)
                        for candidate in (fresh_capture,fresh_full):
                            for wrong_map in ({},{**candidate["search_snapshots"],"unused":[]}):
                                with patch("execution_workbench_queries._read_search_capture",side_effect=AssertionError("unexpected search callback")) as searched:
                                    with self.assertRaises(ValueError) as bad_snapshot:
                                        dispatch(dict(candidate,search_snapshots=wrong_map))
                                    self.assertNotIsInstance(bad_snapshot.exception,SearchReceiptPending)
                                    searched.assert_not_called()

                        for full_input in (env,fresh_full):
                            for wrong in ({},{**body,"https://unused.example/page":"Unused fixture"}):
                                with patch("execution_workbench_cli.SnapshotReader.read",side_effect=AssertionError("unexpected snapshot read")) as attempted:
                                    with self.assertRaises(SearchReceiptPending) as pending:
                                        dispatch(dict(full_input,source_snapshots=wrong))
                                    attempted.assert_not_called()
                                    self.assertEqual(pending.exception.capture,capture)

                        with self.assertRaises(ValueError):dispatch(dict(env,search_snapshots={initial.calls[0]["phrase"]:[hit]}))
                        for changed in (dict(opts,max_queries=0),
                                        dict(opts,anchors=[dict(anchor,intent="Different exact question")])):
                            held=Reader(body)
                            with self.assertRaises(ValueError):
                                fn(req,[],p,impls,[],directives=[],options=changed,search_result=receipt,source_reader=held,**extra)
                            self.assertEqual(held.reads,[])
                        foreign_profile=dict(p,workload="Different explicit fixture workload")
                        foreign=prepare_tool_choice(req,[],foreign_profile,impls,[])
                        foreign_opts=dict(opts,anchors=[dict(anchor,task_id=foreign["criterion_links"]["capability"])])
                        held=Reader(body)
                        with self.assertRaises(ValueError):
                            fn(req,[],foreign_profile,impls,[],directives=[],options=foreign_opts,search_result=receipt,source_reader=held,**extra)
                        self.assertEqual(held.reads,[])
                        held=Reader(body);redundant=Search([hit]);bad=copy.deepcopy(receipt)
                        bad["queries"][0]["phrase"]="Tampered fixture question"
                        for change in (dict(search_result=bad),dict(search_result=receipt,search_reader=redundant)):
                            with self.assertRaises(ValueError):
                                fn(req,[],p,impls,[],directives=[],options=opts,source_reader=held,**extra,**change)
                        self.assertEqual((held.reads,redundant.calls),([],[]))

    def test_exact_material_check_matrix_preserves_all_and_no_automatic_provider_bias(self):
        from execution_workbench_tools import prepare_tool_choice
        req,p,impls=inputs();r=prepare_tool_choice(req,[],p,impls,[])
        self.assertEqual(len(r["workbench"]["tasks"]),25)
        self.assertEqual(len(r["criteria"]),11)
        self.assertEqual(len(r["routes"]),33)
        self.assertEqual(len(r["public_associations"]),5)
        self.assertEqual({x["alternative"] for x in r["public_associations"]},{"Provider X"})
        self.assertEqual({x["criterion"] for x in r["public_associations"]},
            {"capability","provider_terms","quoted_pricing","published_limits","integration_recovery"})
        self.assertTrue(all(x["actual_proof"]=="NOT_ESTABLISHED" and not x["resolved"] for x in r["routes"]))
        self.assertFalse(r["execution_authorized"])
        self.assertEqual(r["automation_action"]["name"],p["name"])
        self.assertEqual(r["rehearsal_requirements"]["eligible_unit"],p["eligible_unit"])
        same=prepare_tool_choice(r["request"],[],p,impls,[])
        self.assertEqual(same["parent_task_id"],r["parent_task_id"])
        self.assertEqual(same["criterion_links"],r["criterion_links"])
        self.assertEqual(same["request"],r["request"])
        changed=prepare_tool_choice(r["request"],[],dict(p,workload="Different assigned population"),impls,[])
        self.assertNotEqual(changed["parent_task_id"],r["parent_task_id"])
        self.assertFalse(changed["execution_authorized"])

    def test_local_only_no_public_tool_search_and_rejects_invented_baselines(self):
        from execution_workbench_tools import prepare_tool_choice
        req,p,impls=inputs()
        r=prepare_tool_choice(req,[],p,impls[:2],[])
        self.assertEqual(r["public_associations"],[])
        self.assertEqual(len(r["routes"]),22)
        self.assertEqual(len(r["workbench"]["tasks"]),20)
        for bad in ([impls[0]], [impls[0],impls[0]], [impls[0],dict(impls[1],kind="UNKNOWN")], [impls[0],dict(impls[0],name="Renamed same path")]):
            with self.assertRaises(ValueError):prepare_tool_choice(req,[],p,bad,[])
        changed=copy.deepcopy(r["request"]);changed["supplemental"][0]["question"]="Different"
        with self.assertRaises(ValueError):prepare_tool_choice(changed,[],p,impls[:2],[])

    def test_cli_and_distinct_scopes_without_business_defaults(self):
        from execution_workbench_tools import prepare_tool_choice
        from execution_workbench_cli import dispatch
        req,p,impls=inputs()
        r=prepare_tool_choice(req,[],p,impls,[])
        self.assertEqual(dispatch(dict(operation="prepare_tool_choice",request=req,waves=[],profile=p,implementations=impls,mappings=[])),r)
        for business,buyer,offer in (("Fixture inventory access","Technicians","Assigned access"),
                ("Fixture digital license","Studio teams","Usage rights")):
            rr=prepare_tool_choice(request(business,buyer,offer),[],p,impls,[])
            self.assertNotEqual(rr["parent_task_id"],r["parent_task_id"])
            self.assertEqual(len(rr["routes"]),33)
            self.assertFalse(rr["execution_authorized"])

    def test_only_explicit_public_matrix_cells_reach_retrieval(self):
        from execution_workbench_tools import prepare_tool_choice,start_tool_choice,map_tool_choice_context
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A
        from test_execution_workbench_queries import Search
        from execution_workbench_cli import dispatch
        req,p,impls=inputs()
        prep=prepare_tool_choice(req,[],p,impls,[])
        tid=prep["criterion_links"]["capability"]
        anchor=dict(task_id=tid,alternative="Provider X",scope_anchor="Fixture document processing",
                    alternative_anchor="Provider X",intent="Supported operations")
        opts=dict(max_queries=3,max_urls_per_association=1,max_unique_urls=1,anchors=[])
        search=Search([{"kind":"web","url":A}]); reader=Reader({A:"Fixture exact operation"})
        def go(directives,options,request_=req,waves=[]):
            return start_tool_choice(request_,waves,p,impls,[],directives=directives,options=options,
                search_reader=search,source_reader=reader)
        blank=go([],opts)
        self.assertEqual(search.calls,[]);self.assertEqual(reader.reads,[])
        self.assertEqual(len(blank["choice"]["routes"]),33)
        self.assertIsNone(blank["round"]["collection"])
        for bad in (dict(anchor,alternative="Manual checklist"),dict(anchor,task_id=prep["parent_task_id"]),
                    dict(anchor,task_id=prep["workbench"]["tasks"][0]["task_id"])):
            with self.assertRaises(ValueError):go([],dict(opts,anchors=[bad]))
            with self.assertRaises(ValueError):go([dict(task_id=bad["task_id"],alternative=bad["alternative"],urls=[A])],opts)
        self.assertEqual(search.calls,[]);self.assertEqual(reader.reads,[])
        focused=go([],dict(opts,anchors=[anchor]))
        self.assertEqual(len(search.calls),1);self.assertEqual(reader.reads,[A])
        self.assertEqual([(r["task_id"],r["alternative"]) for r in focused["round"]["directives"]],[(tid,"Provider X")])
        done=complete(focused["round"],notes(focused["round"]),recheck_by="2027-01-01T00:00:00Z")
        after=prepare_tool_choice(done["next_request"],done["waves"],p,impls,[])
        row=next(r for r in after["routes"] if r["criterion"]=="capability" and r["alternative"]=="Provider X")
        self.assertEqual(row["route"],"MAP_RETAINED_CONTEXT")
        self.assertFalse(row["resolved"])
        receipt=notes(focused["round"])[0]["review_id"]
        mapped=map_tool_choice_context(done["next_request"],done["waves"],p,impls,[],[dict(review_id=receipt,scope_match="MATCHED_CONTEXT")])
        mapped_row=next(r for r in mapped["choice"]["routes"] if r["criterion"]=="capability" and r["alternative"]=="Provider X")
        self.assertEqual(mapped_row["route"],"INDEPENDENT_CONTEXT_REVIEW_REQUIRED")
        self.assertFalse(mapped_row["resolved"])
        self.assertFalse(mapped["matched_scope_authenticated"])
        with self.assertRaises(ValueError):go([],dict(opts,anchors=[anchor]),done["next_request"],done["waves"])
        self.assertEqual(len(search.calls),1)
        env=dict(operation="tool_choice_round_snapshot",request=req,waves=[],profile=p,implementations=impls,mappings=[],
            directives=[dict(task_id=tid,alternative="Provider X",urls=[A])],options=dict(opts,anchors=[anchor]),
            search_snapshots={},source_snapshots={A:"Fixture exact operation"})
        result=dispatch(env)
        self.assertEqual(result["round"]["phase"],"DIRECT_LEADS")
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(result["round"]["collection"]["capture_origin"],"IMPORTED_EXPLICIT_SNAPSHOT")

    def test_exact_child_scope_mapping_preserves_conflicting_and_expired_evidence(self):
        from execution_workbench_tools import prepare_tool_choice,start_tool_choice,map_tool_choice_context
        from execution_workbench_round import complete,start
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A,B
        from execution_workbench_cli import dispatch
        req,p,impls=inputs()
        prep=prepare_tool_choice(req,[],p,impls,[])
        tid=prep["criterion_links"]["capability"]
        options=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=2,anchors=[])
        leads=[dict(task_id=tid,alternative="Provider X",urls=[A,B])]
        rehearsal=start_tool_choice(req,[],p,impls,[],directives=leads,options=options,
                                    source_reader=Reader({A:"Fixture support",B:"Fixture opposing context"}))
        round_=rehearsal["round"]; ns=notes(round_); ns[1]["classification"]="CONTRADICTS"
        result=complete(round_,ns,recheck_by="2027-01-01T00:00:00Z")
        req=result["next_request"]; waves=result["waves"]
        # The exact IDs carry task and alternative identity; the assessment
        # must still be supplied, not guessed from the quote or cell title.
        one=dict(review_id=ns[0]["review_id"],scope_match="MATCHED_CONTEXT")
        two=dict(review_id=ns[1]["review_id"],scope_match="UNKNOWN")
        first=map_tool_choice_context(req,waves,p,impls,[],[one])
        row=next(x for x in first["choice"]["routes"] if x["criterion"]=="capability" and x["alternative"]=="Provider X")
        self.assertEqual(row["route"],"MAP_RETAINED_CONTEXT")
        self.assertEqual(row["unmapped_child_review_ids"],[two["review_id"]])
        self.assertFalse(row["resolved"])
        self.assertEqual(first["mappings"][0]["criterion"],"capability")
        self.assertEqual(first["mappings"][0]["alternative"],"Provider X")
        second=map_tool_choice_context(req,waves,p,impls,first["mappings"],[two])
        final=next(x for x in second["choice"]["routes"] if x["criterion"]=="capability" and x["alternative"]=="Provider X")
        self.assertEqual(final["route"],"RESOLVE_CONTEXT_CONFLICT_OR_SCOPE")
        self.assertEqual(set(second["mappings"][0]["review_ids"]),{one["review_id"],two["review_id"]})
        self.assertEqual(second["mappings"][0]["scope_match"],"UNKNOWN")
        self.assertEqual(len(second["assessment_conflicts"]),1)
        self.assertFalse(second["execution_authorized"])
        # Do not let a fresh conflicting scope assessment overwrite a prior
        # exact ID classification or attach evidence from another profile.
        for bad_req,bad_profile,bad_assess in [(req,p,[one,one]),(req,dict(p,workload="Other workload"),[one]),
                (dict(req,as_of="2027-01-01T00:00:00Z"),p,[one]),(req,p,[dict(one,review_id="invalid")])]:
            with self.assertRaises(ValueError):map_tool_choice_context(bad_req,waves,bad_profile,impls,[],bad_assess)
        env=dict(operation="map_tool_choice_context",request=req,waves=waves,profile=p,implementations=impls,
                 mappings=first["mappings"],assessments=[two])
        self.assertEqual(dispatch(env),second)

    def test_advertised_numeric_triage_never_uses_unmapped_conflicting_quote_or_actual_cost(self):
        from execution_workbench_tools import prepare_tool_choice,start_tool_choice,map_tool_choice_context,compare_tool_terms
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A,B
        from test_execution_workbench_numeric import BASIS
        from test_execution_workbench_priority_value import TIME
        from execution_workbench_cli import dispatch
        req,p,impls=inputs();prep=prepare_tool_choice(req,[],p,impls,[])
        tid=prep["criterion_links"]["quoted_pricing"]
        opts=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=2,anchors=[])
        leads=[dict(task_id=tid,alternative="Provider X",urls=[A,B])]
        out=start_tool_choice(req,[],p,impls,[],directives=leads,options=opts,
                              source_reader=Reader({A:"12.50 USD per eligible unit per month",B:"8.50 USD per eligible unit per month"}))
        rr=out["round"];ns=notes(rr);done=complete(rr,ns,recheck_by="2027-01-01T00:00:00Z")
        ids=[next(n["review_id"] for n in ns if n["quote"].startswith(x)) for x in ("12.50","8.50")]
        req=done["next_request"];waves=done["waves"]
        mapped=map_tool_choice_context(req,waves,p,impls,[],[dict(review_id=ids[0],scope_match="MATCHED_CONTEXT")])
        measures=[dict(criterion="quoted_pricing",basis=BASIS,baseline="Manual checklist"),
                  dict(criterion="published_limits",basis=TIME,baseline="Manual checklist")]
        obs=[dict(criterion="quoted_pricing",alternative="Provider X",review_id=ids[0],basis=BASIS,value="12.50")]
        policy=dict(objective=req["scope"]["objective"],constraints=[
            dict(criterion="quoted_pricing",basis=BASIS,operator="AT_MOST",threshold="10"),
            dict(criterion="published_limits",basis=TIME,operator="AT_LEAST",threshold="5")])
        r=compare_tool_terms(req,waves,p,impls,mapped["mappings"],measures,obs,policy)
        raw={(x["criterion"]["key"],x["alternative"]):x for x in r["numeric_priority"]["queue"]}
        self.assertEqual(raw["quoted_pricing","Provider X"]["route"],"MAP_RETAINED_CRITERION_CONTEXT")
        self.assertFalse(raw["published_limits","Provider X"]["conditionally_nondecisive"])
        self.assertEqual(raw["quoted_pricing","Provider X"]["constraint_tests"][0]["status"],"UNKNOWN")
        # After retaining only the first receipt in a genuinely separate
        # collection, its exact quote can conditionally order *public* work.
        single=start_tool_choice(prep["request"],[],p,impls,[],directives=[dict(leads[0],urls=[A])],
                  options=opts,source_reader=Reader({A:"12.50 USD per eligible unit per month"}))["round"]
        sing=complete(single,notes(single),recheck_by="2027-01-01T00:00:00Z")
        rid=notes(single)[0]["review_id"]
        mapped=map_tool_choice_context(sing["next_request"],sing["waves"],p,impls,[],[dict(review_id=rid,scope_match="MATCHED_CONTEXT")])
        obs=[dict(obs[0],review_id=rid)]
        r=compare_tool_terms(sing["next_request"],sing["waves"],p,impls,mapped["mappings"],measures,obs,policy)
        rows={(x["criterion"],x["alternative"]):x for x in r["routes"]}
        self.assertEqual(rows["quoted_pricing","Provider X"]["numeric_route"],"VERIFY_CONDITIONAL_BLOCKER")
        self.assertEqual(rows["published_limits","Provider X"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
        self.assertEqual(rows["actual_permission","Provider X"]["route"],"ACTUAL_PERMISSION_RECEIPT_REQUIRED")
        self.assertEqual(rows["total_cost","Provider X"]["route"],"ACTUAL_COST_RECEIPTS_REQUIRED")
        self.assertEqual(rows["quoted_pricing","Manual checklist"]["route"],"LOCAL_SPEC_OR_ACTUAL_RECEIPT_REQUIRED")
        self.assertFalse(r["actual_cost_proven"]);self.assertFalse(r["best_proven"])
        for bad in (dict(measures[0],criterion="total_cost"),dict(measures[0],basis=TIME)):
            with self.assertRaises(ValueError):compare_tool_terms(sing["next_request"],sing["waves"],p,impls,
                mapped["mappings"],[bad],obs,policy)
        env=dict(operation="compare_tool_terms",request=sing["next_request"],waves=sing["waves"],profile=p,
            implementations=impls,mappings=mapped["mappings"],measures=measures,observations=obs,policy=policy)
        self.assertEqual(dispatch(env),r)

    def test_two_explicit_provider_quotes_compare_only_same_advertised_basis(self):
        from execution_workbench_tools import prepare_tool_choice,start_tool_choice,map_tool_choice_context,compare_tool_terms
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A,B
        from test_execution_workbench_numeric import BASIS
        req,p,impls=inputs()
        impls=[impls[2],dict(name="Provider Y",kind="HYBRID",identity="Different explicitly supplied fictional version")]
        prep=prepare_tool_choice(req,[],p,impls,[])
        tid=prep["criterion_links"]["quoted_pricing"]
        directives=[dict(task_id=tid,alternative=a["name"],urls=[u]) for a,u in zip(impls,[A,B])]
        opts=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=2,anchors=[])
        body={A:"12.50 USD per eligible unit per month",B:"9.25 USD per eligible unit per month"}
        rr=start_tool_choice(req,[],p,impls,[],directives=directives,options=opts,source_reader=Reader(body))["round"]
        ns=notes(rr);done=complete(rr,ns,recheck_by="2027-01-01T00:00:00Z")
        mapped=map_tool_choice_context(done["next_request"],done["waves"],p,impls,[],
            [dict(review_id=n["review_id"],scope_match="MATCHED_CONTEXT") for n in ns])
        observations=[dict(criterion="quoted_pricing",alternative=x["alternative"],review_id=x["review_id"],basis=BASIS,value=body[x["url"]].split()[0])
                      for x in rr["collection"]["review_items"]]
        measures=[dict(criterion="quoted_pricing",basis=BASIS,baseline="Provider X")]
        policy=dict(objective=req["scope"]["objective"],constraints=[dict(criterion="quoted_pricing",basis=BASIS,operator="AT_MOST",threshold="10")])
        r=compare_tool_terms(done["next_request"],done["waves"],p,impls,mapped["mappings"],measures,observations,policy)
        comp=r["numeric_priority"]["numeric_comparison"]["comparisons"][0]
        self.assertEqual(comp["status"],"CONDITIONAL_ARITHMETIC")
        self.assertEqual(comp["differences"][1]["difference_vs_baseline"],"-3.25")
        self.assertFalse(r["actual_cost_proven"]);self.assertIsNone(r["selected_alternative"])

    def test_scoped_round_consumes_recomputed_conditional_deferrals_and_reopens(self):
        from execution_workbench_tools import prepare_tool_choice,start_tool_choice,map_tool_choice_context
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        from test_execution_workbench_sources import Reader,A,B
        from test_execution_workbench_queries import Search
        from test_execution_workbench_numeric import BASIS
        from test_execution_workbench_priority_value import TIME
        from execution_workbench_cli import dispatch
        req,p,impls=inputs();prep=prepare_tool_choice(req,[],p,impls,[])
        price=prep["criterion_links"]["quoted_pricing"];limit=prep["criterion_links"]["published_limits"]
        opts=dict(max_queries=3,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                  query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=1)
        rr=start_tool_choice(req,[],p,impls,[],directives=[dict(task_id=price,alternative="Provider X",urls=[A])],
                 options=opts,source_reader=Reader({A:"12.50 USD per eligible unit per month"}))["round"]
        ns=notes(rr);done=complete(rr,ns,recheck_by="2027-01-01T00:00:00Z")
        req=done["next_request"];waves=done["waves"];rid=ns[0]["review_id"]
        mappings=map_tool_choice_context(req,waves,p,impls,[],[dict(review_id=rid,scope_match="MATCHED_CONTEXT")])["mappings"]
        terms=dict(measures=[dict(criterion="quoted_pricing",basis=BASIS,baseline="Manual checklist"),
                             dict(criterion="published_limits",basis=TIME,baseline="Manual checklist")],
                   observations=[dict(criterion="quoted_pricing",alternative="Provider X",review_id=rid,basis=BASIS,value="12.50")],
                   policy=dict(objective=req["scope"]["objective"],constraints=[
                      dict(criterion="quoted_pricing",basis=BASIS,operator="AT_MOST",threshold="10"),
                      dict(criterion="published_limits",basis=TIME,operator="AT_LEAST",threshold="5")]))
        anchor=dict(task_id=limit,alternative="Provider X",scope_anchor="Fixture document processing",
                    alternative_anchor="Provider X",intent="Published capacity")
        direct=dict(task_id=limit,alternative="Provider X",urls=[B])
        search=Search([{"kind":"web","url":B}]);read=Reader({B:"Fixture published capacity"})
        def go(terms, req=req, ds=[direct], anchors=[anchor]):
            return start_tool_choice(req,waves,p,impls,mappings,directives=ds,options=dict(opts,anchors=anchors),
                terms=terms,search_reader=search,source_reader=read)
        held=go(terms)
        self.assertEqual(held["deferred_directives"],[direct])
        self.assertEqual(held["deferred_anchors"],[anchor])
        self.assertEqual(search.calls,[]);self.assertEqual(read.reads,[])
        self.assertIsNone(held["round"]["collection"])
        self.assertEqual(len(held["choice"]["routes"]),33)
        legal=prep["criterion_links"]["provider_terms"]
        legal_direct=dict(task_id=legal,alternative="Provider X",urls=[B])
        allowed=go(terms,ds=[direct,legal_direct])
        self.assertEqual(allowed["round"]["directives"],[legal_direct])
        self.assertEqual(read.reads,[B]);self.assertEqual(search.calls,[])
        changed=copy.deepcopy(terms);changed["policy"]["constraints"][0]["threshold"]="13"
        resumed=go(changed)
        self.assertEqual(resumed["deferred_directives"],[])
        self.assertEqual(resumed["round"]["directives"],[direct])
        # The exact formerly allowed search receipt is not permission to
        # collect a newly conditionally deferred cell.
        from execution_workbench_round import SearchReceiptPending
        captured_search=Search([{"kind":"web","url":B}])
        with self.assertRaises(SearchReceiptPending) as captured:
            start_tool_choice(req,waves,p,impls,mappings,directives=[],options=dict(opts,anchors=[anchor]),
                              terms=changed,search_reader=captured_search)
        receipt=captured.exception.capture["search_result"]
        self.assertEqual(len(captured_search.calls),1)
        held_reader=Reader({B:"Fixture capacity"})
        with self.assertRaises(ValueError):
            start_tool_choice(req,waves,p,impls,mappings,directives=[],options=dict(opts,anchors=[anchor]),
                              terms=terms,search_result=receipt,source_reader=held_reader)
        self.assertEqual(held_reader.reads,[])
        replay=start_tool_choice(req,waves,p,impls,mappings,directives=[],options=dict(opts,anchors=[anchor]),
                                 terms=changed,search_result=receipt,source_reader=held_reader)
        self.assertEqual(replay["round"]["search_result"],receipt)
        self.assertEqual(replay["round"]["directives"],[direct])
        self.assertEqual((len(captured_search.calls),held_reader.reads),(1,[B]))
        expired=go(terms,req=dict(req,as_of="2027-01-01T00:00:00Z"))
        self.assertEqual(expired["round"]["directives"],[direct])
        env=dict(operation="tool_choice_priority_round_snapshot",request=req,waves=waves,profile=p,implementations=impls,mappings=mappings,
            directives=[direct],options=dict(opts,anchors=[anchor]),terms=terms,search_snapshots={},source_snapshots={})
        self.assertEqual(dispatch(env)["deferred_directives"],[direct])
        with self.assertRaises(ValueError):dispatch(dict(env,source_snapshots={B:"Unrequested fixture"}))

    def test_budget_policies_are_available_without_relaxing_public_cell_gates(self):
        from execution_workbench_tools import prepare_tool_choice,start_tool_choice
        from execution_workbench_cli import dispatch
        from test_execution_workbench_sources import Reader,A
        from test_execution_workbench_queries import Search
        req,p,impls=inputs()
        prep=prepare_tool_choice(req,[],p,impls,[])
        tid=prep["criterion_links"]["capability"];legal=prep["criterion_links"]["provider_terms"]
        leads=[dict(task_id=t,alternative="Provider X",urls=[A]) for t in (tid,legal)]
        opts=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                  query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=1)
        reader=Reader({A:"Synthetic public documentation"})
        result=start_tool_choice(req,[],p,impls,[],directives=leads,options=opts,source_reader=reader)
        self.assertCountEqual(result["round"]["directives"],leads)
        self.assertEqual(reader.reads,[A])
        self.assertEqual(result["round"]["collection"]["metrics"]["unique_reads"],1)
        zero=start_tool_choice(req,[],p,impls,[],directives=leads,options=dict(opts,max_queries=0,max_fresh_reads=0),source_reader=Reader({}))
        self.assertIsNone(zero["round"]["collection"])
        self.assertTrue(all(any(d["task_id"]==r.get("task_id") and A in r.get("urls",[]) for r in zero["round"]["unresolved"]) for d in leads))
        anchor=dict(task_id=tid,alternative="Provider X",scope_anchor="Fixture document processing",
                    alternative_anchor="Provider X",intent="Supported operations")
        reader=Search([{"kind":"web","url":A}])
        scoped=start_tool_choice(req,[],p,impls,[],directives=[],options=dict(opts,anchors=[anchor]),search_reader=reader,
                                 source_reader=Reader({A:"Synthetic public documentation"}))
        self.assertEqual(len(reader.calls),1)
        self.assertEqual(scoped["round"]["query_plan"]["query_policy"],"PRIORITY_TASK_COVERAGE")
        self.assertEqual(scoped["round"]["directives"],leads[:1])
        with self.assertRaises(ValueError):start_tool_choice(req,[],p,impls,[],directives=[dict(leads[0],alternative="Manual checklist")],options=opts)
        with self.assertRaises(ValueError):start_tool_choice(req,[],p,impls,[],directives=[],options=dict(opts,defer_associations=[]))
        env=dict(operation="tool_choice_round_snapshot",request=req,waves=[],profile=p,implementations=impls,mappings=[],
                 directives=leads,options=opts,search_snapshots={},source_snapshots={A:"Synthetic public documentation"})
        self.assertEqual(dispatch(env)["round"]["directives"],result["round"]["directives"])
