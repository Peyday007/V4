"""Synthetic G2 request-shape routing; no authentic qualification or plan."""
import copy
import hashlib
import json
import unittest

from execution_intelligence import _fingerprint
from test_execution_workbench_sources import Reader, A, B
from execution_workbench_sources import collect


def upstream(protocol="gb1_objective_fit_review_v8"):
    from execution_workbench_gb1 import _gb1_digest
    packet = {"candidate": "fixture", "frame": {"business": "Equipment rental", "customer": "Contractors",
                                                    "job": "Short-term rental", "reached_by": "Direct email"}}
    packet["fingerprint"] = _fingerprint(packet)
    r = {"protocol": protocol, "candidate": packet["candidate"], "candidate_packet_fingerprint": packet["fingerprint"],
         "ledger_sha256": "a"*64, "objective_proposal_fingerprint": "b"*64, "objective": {"target": 500},
         "proposed_local_inputs": {"mechanism": "Equipment rental", "buyer": "Contractors", "offer": "Short-term rental",
                                    "acquisition": "Direct email", "fulfillment": "Owner delivery", "collection_days": 7},
         "independently_verified": False, "execution_authorized": False,
         "review_response_schema": {"response_protocol": "gb1_plan_review_response_v1", "checks": {
              "local:price": {"term": "price", "item_kind": "local_term", "external_receipt_required_for_resolved_status": True},
              "local:payment": {"term": "payment", "item_kind": "local_term", "external_receipt_required_for_resolved_status": True}}}}
    if protocol == "gb1_objective_fit_review_v8":
        r.update(stage="WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW", review_dossier={"candidate_packet": packet})
    else:
        r.update(status="WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW_AND_TRANSLATION", candidate_packet=packet,
                 translation_verified=False, objective_fit_verified=False)
    r["fingerprint"] = _gb1_digest(r)
    return r


def raw(r):
    b = json.dumps(r).encode()
    return b, hashlib.sha256(b).hexdigest()


def prepared(r):
    from execution_workbench_gb1 import prepare
    b,d = raw(r)
    focus = {"permissions": {"question": "Compare access terms", "alternatives": ["Owned", "Brokerage"],
                              "decision": "Check before deciding"}}
    return prepare(b, d, origin="FIXTURE", as_of="2026-12-25T13:00:00Z", focus=focus)


class GB1ContextTests(unittest.TestCase):
    def test_both_actual_protocol_shapes_keep_all_pending_checks_and_exact_scope(self):
        for protocol in ("gb1_objective_fit_review_v8", "gb1_source_to_local_translation_review_v3"):
            r = upstream(protocol)
            p = prepared(r)
            self.assertEqual(len(p["workbench"]["tasks"]), 19)
            self.assertEqual(p["workbench_request"]["scope"]["buyer"], "Contractors")
            self.assertEqual(p["workbench_request"]["scope"]["plan_id"], r["objective_proposal_fingerprint"])
            self.assertEqual(set(p["check_catalog"]), {"local:price", "local:payment"})
            self.assertFalse(p["execution_authorized"])
            self.assertFalse(p["plan_approved"])

    def test_current_exact_upstream_cash_contracts_all_checks_and_no_authority(self):
        import gzip
        from pathlib import Path
        from execution_workbench_gb1 import prepare,prepare_checks,_gb1_digest
        fixture=json.loads(gzip.decompress(Path(__file__).with_name("goal5_g2_v14_v9_fixture_20261225.json.gz").read_bytes()))
        self.assertEqual(fixture["source_sha"],"4db2f863e17ca45f0f4a74f48c9ab2fbdcdacfcb")
        for name,case in fixture["cases"].items():
            with self.subTest(case=name):
                r=case["request"]
                b=json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
                d=hashlib.sha256(b).hexdigest();self.assertEqual(d,case["exact_bytes_sha256"])
                schema=r["review_response_schema"]
                p=prepare(b,d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})
                self.assertEqual(p["original_gb1_request"],r)
                self.assertEqual(p["check_catalog"],schema["checks"])
                self.assertEqual(p["cash_allocation_contract"],schema["cash_allocation_contract"])
                both=prepare_checks(b,d,p["workbench_request"],[],list(schema["checks"]))
                self.assertEqual(set(both["checks"]),set(schema["checks"]))
                for cid,check in both["checks"].items():
                    self.assertEqual(check["original_check"],schema["checks"][cid])
                    self.assertFalse(check["resolved"])
                    self.assertTrue(check["external_receipt_required"])
                self.assertEqual(both["cash_allocation_contract"],schema["cash_allocation_contract"])
                for section,contract in schema["cash_allocation_contract"].items():
                    if section=="receipt_line_locator_contract":
                        self.assertEqual(contract["syntax"],"lines:<first>-<last>")
                        self.assertEqual(both["cash_allocation_contract"][section],contract)
                        continue
                    if section=="scalar_source":
                        for term in contract["source_amounts"]:
                            self.assertIn("scalar_source",both["checks"]["source:"+term]["cash_allocation_requirements"])
                    else:
                        item=both["checks"][contract["check_id"]]
                        self.assertIn(section,item["cash_allocation_requirements"])
                        self.assertEqual(item["route"],"ACTUAL_RECEIPT_LINE_AND_SCOPE_REVIEW_REQUIRED")
                        self.assertIsNone(item["task_id"])
                self.assertFalse(both["execution_authorized"])
                self.assertFalse(both["plan_approved"])
                for change in ("wrong_version","missing_contract","missing_locator_contract","changed_locator_contract","dangling_allocation_check"):
                    bad=copy.deepcopy(r)
                    if change=="wrong_version":
                        bad["review_response_schema"]["response_protocol"]="gb1_plan_review_response_v1"
                    elif change=="missing_contract":
                        del bad["review_response_schema"]["cash_allocation_contract"]
                    elif change=="missing_locator_contract":
                        del bad["review_response_schema"]["cash_allocation_contract"]["receipt_line_locator_contract"]
                    elif change=="changed_locator_contract":
                        bad["review_response_schema"]["cash_allocation_contract"]["receipt_line_locator_contract"]["overlap"]="Allowed"
                    elif "complex_local" in bad["review_response_schema"]["cash_allocation_contract"]:
                        bad["review_response_schema"]["cash_allocation_contract"]["complex_local"]["check_id"]="translation:fictional"
                    else:
                        bad["review_response_schema"]["cash_allocation_contract"]["scalar_source"]["source_amounts"]["fake"]="1"
                    bad["fingerprint"]=_gb1_digest({k:v for k,v in bad.items() if k!="fingerprint"})
                    x,y=raw(bad)
                    with self.assertRaises(ValueError):prepare(x,y,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})
        # Supplied-current ingestion is tested against labeled synthetic bytes only;
        # the origin field is not approval or provenance.
        for case in fixture["cases"].values():
            b,d=raw(case["request"])
            p=prepare(b,d,origin="GB1_SUPPLIED",as_of="2026-12-25T13:00:00Z",focus={})
            self.assertFalse(p["execution_authorized"])
            self.assertFalse(p["source_context_authenticated"])
        for filename in ("goal5_g2_v11_v6_fixture_20261225.json.gz","goal5_g2_v12_v7_fixture_20261225.json.gz","goal5_g2_v13_v8_fixture_20261225.json.gz"):
            historic=json.loads(gzip.decompress(Path(__file__).with_name(filename).read_bytes()))
            for case in historic["cases"].values():
                b,d=raw(case["request"])
                p=prepare(b,d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})
                self.assertEqual(p["cash_allocation_contract"],case["request"]["review_response_schema"]["cash_allocation_contract"])
                with self.assertRaises(ValueError):
                    prepare(b,d,origin="GB1_SUPPLIED",as_of="2026-12-25T13:00:00Z",focus={})
        old=upstream(); b,d=raw(old)
        with self.assertRaises(ValueError):
            prepare(b,d,origin="GB1_SUPPLIED",as_of="2026-12-25T13:00:00Z",focus={})

    def test_v14_role_constraints_preserved_and_only_collection_context_retrievable(self):
        import gzip
        from pathlib import Path
        from execution_workbench_gb1 import prepare,prepare_checks,start_gb1_checks,_gb1_digest
        from test_execution_workbench_queries import Search
        f=json.loads(gzip.decompress(Path(__file__).with_name("goal5_g2_v14_v9_fixture_20261225.json.gz").read_bytes()))
        for name in ("source_roles_fit","source_roles_translation","source_dimensional_holds"):
            r=f["cases"][name]["request"];b,d=raw(r)
            request=prepare(b,d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})["workbench_request"]
            source_roles={cid:x for cid,x in r["review_response_schema"]["checks"].items() if x.get("source_mapping_basis")}
            q=prepare_checks(b,d,request,[],list(source_roles))
            search=Search([]); reader=Reader({A:"Synthetic source context"})
            opts=dict(max_queries=36,max_urls_per_association=1,max_unique_urls=1,anchors=[],association_key="GB1_CHECK_ID")
            for cid,descriptor in source_roles.items():
                check=q["checks"][cid]
                self.assertEqual(check["original_check"],descriptor)
                self.assertFalse(check["resolved"])
                if descriptor["source_mapping_basis"]=="CUSTOMER_COLLECTION_DURATION":
                    self.assertEqual(check["route"],"RETRIEVE_EXACT_PUBLIC_CONTEXT")
                    task=next(t for t in q["workbench"]["tasks"] if t["task_id"]==check["task_id"])
                    self.assertIn("customer collection duration only",task["evidence_needed"])
                    got=start_gb1_checks(b,d,request,[],[cid],directives=[dict(check_id=cid,urls=[A])],options=opts,search_reader=search,source_reader=reader)
                    self.assertFalse(got["checks"][cid]["resolved"])
                    self.assertEqual(reader.reads,[A])
                else:
                    self.assertEqual(check["route"],"ACTUAL_SOURCE_DIMENSION_AND_SCOPE_REVIEW_REQUIRED")
                    self.assertIsNone(check["task_id"])
                    before=list(reader.reads)
                    with self.assertRaises(ValueError):
                        start_gb1_checks(b,d,request,[],[cid],directives=[dict(check_id=cid,urls=[A])],options=opts,search_reader=search,source_reader=reader)
                    self.assertEqual(reader.reads,before)
                bad=copy.deepcopy(r)
                desc=bad["review_response_schema"]["checks"][cid]
                if descriptor["source_mapping_basis"]=="RATE_OR_QUANTITY_REQUIRES_EXPLICIT_DERIVED_CONTRIBUTION":
                    del desc["forbidden_local_terms"]
                else:desc["allowed_local_terms"]=["price"]
                bad["fingerprint"]=_gb1_digest({k:v for k,v in bad.items() if k!="fingerprint"})
                x,y=raw(bad)
                with self.assertRaises(ValueError):
                    prepare(x,y,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})
            self.assertEqual(search.calls,[])

    def test_current_startup_declarations_preserve_unknown_capital_and_receipt_gate(self):
        import gzip
        from pathlib import Path
        from execution_workbench_gb1 import prepare,prepare_checks,start_gb1_checks,_gb1_digest
        from test_execution_workbench_queries import Search
        fixture=json.loads(gzip.decompress(Path(__file__).with_name("goal5_g2_v13_v8_fixture_20261225.json.gz").read_bytes()))
        r=fixture["cases"]["source_startup_expense_and_unknown_capital"]["request"]
        b,d=raw(r); p=prepare(b,d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})
        req=p["workbench_request"]
        ids=["startup:0","startup:1","local:setup_cost"]
        q=prepare_checks(b,d,req,[],ids)
        declarations=r["source_term_manifest"]["source_startup_declarations"]
        for i,cid in enumerate(ids[:2]):
            check=q["checks"][cid]
            self.assertEqual(check["original_check"]["source_declaration"],declarations[i])
            self.assertEqual(check["route"],"ACTUAL_STARTUP_EXPENSE_AND_CAPITAL_REVIEW_REQUIRED")
            self.assertIsNone(check["task_id"]);self.assertFalse(check["resolved"])
        self.assertIsNone(q["checks"]["startup:1"]["original_check"]["source_declaration"]["low"])
        self.assertIsNone(q["checks"]["startup:1"]["original_check"]["source_declaration"]["high"])
        local=next(t for t in q["workbench"]["tasks"] if t["task_id"]==q["checks"]["local:setup_cost"]["task_id"])
        self.assertIn("Missing startup amounts are not zero",local["evidence_needed"])
        sr=Search([dict(kind="web",url=A)]);rd=Reader({A:"Synthetic source context"})
        opts=dict(max_queries=36,max_urls_per_association=1,max_unique_urls=1,anchors=[],association_key="GB1_CHECK_ID")
        got=start_gb1_checks(b,d,req,[],ids,directives=[],options=opts,search_reader=sr,source_reader=rd)
        self.assertEqual(got["unanchored_public_checks"],["local:setup_cost"])
        for cid in ids[:2]:
            with self.assertRaises(ValueError):
                start_gb1_checks(b,d,req,[],ids,directives=[dict(check_id=cid,urls=[A])],options=opts,search_reader=sr,source_reader=rd)
        self.assertEqual(sr.calls,[]);self.assertEqual(rd.reads,[])
        for mutation in ("omit_check","omit_manifest","change_decl","change_kind","wrong_mapping","drop_mapping","drop_ref","invent_missing_ref","change_digest","duplicate"):
            bad=copy.deepcopy(r); c=bad["review_response_schema"]["checks"]
            if mutation=="omit_check":del c["startup:1"]
            elif mutation=="omit_manifest":bad["source_term_manifest"]["source_startup_declarations"]=[]
            elif mutation=="change_decl":
                c["startup:1"]["source_declaration"]["low"]=0
                c["startup:1"]["source_declaration_sha256"]=_gb1_digest(c["startup:1"]["source_declaration"])
            elif mutation=="change_kind":c["startup:1"]["item_kind"]="local_term"
            elif mutation=="wrong_mapping":c["startup:1"]["allowed_local_terms"]=["price"]
            elif mutation=="drop_mapping":c["startup:1"]["allowed_local_terms"]=[]
            elif mutation=="drop_ref":c["startup:1"]["candidate_finding_ids"]=[]
            elif mutation=="invent_missing_ref":c["startup:1"]["missing_candidate_finding_ids"]=["fake"]
            elif mutation=="change_digest":c["startup:1"]["source_declaration_sha256"]="a"*64
            else:
                c["startup:2"]=copy.deepcopy(c["startup:1"]);c["startup:2"]["term"]="2"
            bad["fingerprint"]=_gb1_digest({k:v for k,v in bad.items() if k!="fingerprint"})
            x,y=raw(bad)
            with self.assertRaises(ValueError):
                prepare(x,y,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})

    def test_selected_gb1_round_only_requests_explicit_scoped_public_context(self):
        import gzip
        from pathlib import Path
        from execution_workbench_gb1 import prepare_checks,start_gb1_checks
        from execution_workbench_cli import dispatch
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        from test_execution_workbench_queries import Search
        f=json.loads(gzip.decompress(Path(__file__).with_name("goal5_g2_v12_v7_fixture_20261225.json.gz").read_bytes()))
        r=f["cases"]["standing_and_fee"]["request"]
        b,d=raw(r);req=prepared(r)["workbench_request"]
        ids=["local:price","translation:costs","translation:cash"]
        p=prepare_checks(b,d,req,[],ids)
        price=p["checks"]["local:price"]["task_id"]
        parent=next(t for t in p["workbench"]["next_tasks"] if t["lever"]=="permissions")
        opts=dict(max_queries=36,max_urls_per_association=1,max_unique_urls=2,anchors=[],
                  query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE")
        sr=Search([{"kind":"web","url":A}]);pr=Reader({A:"Synthetic quote"})
        blank=start_gb1_checks(b,d,req,[],ids,directives=[],options=opts,search_reader=sr,source_reader=pr)
        self.assertEqual(sr.calls,[]);self.assertEqual(pr.reads,[])
        self.assertEqual(set(blank["checks"]),set(p["checks"]))
        self.assertEqual(len(blank["workbench"]["tasks"]),20)
        self.assertEqual(blank["unanchored_public_checks"],["local:price"])
        with self.assertRaises(ValueError):
            start_gb1_checks(b,d,req,[],ids,directives=[dict(task_id=parent["task_id"],alternative=parent["alternatives"][0],urls=[A])],options=opts,search_reader=sr,source_reader=pr)
        with self.assertRaises(ValueError):
            start_gb1_checks(b,d,req,[],ids,directives=[],options=dict(opts,anchors=[dict(task_id=parent["task_id"],alternative=parent["alternatives"][0],scope_anchor=req["scope"]["business"],alternative_anchor=parent["alternatives"][0],intent="Compare access terms")]),search_reader=sr,source_reader=pr)
        anchored=Search([{"kind":"web","url":A}]);anchored_reader=Reader({A:"Synthetic exact query source"})
        actual_anchor=dict(task_id=price,alternative=None,scope_anchor=req["scope"]["business"],alternative_anchor=None,intent="Verify price")
        searched=start_gb1_checks(b,d,req,[],ids,directives=[],options=dict(opts,anchors=[actual_anchor]),
                    search_reader=anchored,source_reader=anchored_reader)
        self.assertEqual(len(anchored.calls),1)
        self.assertEqual(anchored_reader.reads,[A])
        self.assertEqual(searched["round"]["directives"],[dict(task_id=price,alternative=None,urls=[A])])
        direct=[dict(task_id=price,alternative=None,urls=[A])]
        got=start_gb1_checks(b,d,req,[],ids,directives=direct,options=opts,search_reader=sr,source_reader=pr)
        self.assertEqual(got["round"]["directives"],direct)
        self.assertEqual(sr.calls,[]);self.assertEqual(pr.reads,[A])
        self.assertFalse(got["execution_authorized"])
        self.assertTrue(all(not c["resolved"] for c in got["checks"].values()))
        done=complete(got["round"],notes(got["round"]),recheck_by="2027-01-01T00:00:00Z")
        again=start_gb1_checks(b,d,done["next_request"],done["waves"],ids,directives=[],options=opts,search_reader=sr,source_reader=pr)
        self.assertEqual(pr.reads,[A]);self.assertEqual(sr.calls,[])
        self.assertEqual(again["checks"]["local:price"]["route"],"UNTRUSTED_CONTEXT_FOR_REVIEW")
        via=dispatch(dict(operation="gb1_check_round_snapshot",gb1_request_json=b.decode(),gb1_request_sha256=d,
            request=req,waves=[],check_ids=ids,directives=direct,options=opts,search_snapshots={},source_snapshots={A:"Synthetic quote"}))
        self.assertEqual(via["round"]["directives"],direct)
        self.assertFalse(via["execution_authorized"])
        with self.assertRaises(ValueError):
            dispatch(dict(operation="gb1_check_round_snapshot",gb1_request_json=b.decode(),gb1_request_sha256=d,
                request=req,waves=[],check_ids=ids,directives=direct,options=opts,search_snapshots={},source_snapshots={A:"Synthetic quote",B:"Wrong unrelated quote"}))

    def test_check_keyed_scoped_collection_matches_two_call_path(self):
        import gzip
        from datetime import datetime
        from pathlib import Path
        from unittest.mock import patch
        from execution_workbench_gb1 import prepare,prepare_checks,start_gb1_checks
        import execution_workbench_gb1 as gb1
        import execution_workbench_queries as queries
        import execution_workbench_sources as sources
        from execution_workbench_cli import dispatch
        from test_execution_workbench_queries import Search
        class Frozen(datetime):
            @classmethod
            def now(cls,tz=None):return cls(2026,12,25,13,0,tzinfo=tz)
        fixture=json.loads(gzip.decompress(Path(__file__).with_name("goal5_g2_v12_v7_fixture_20261225.json.gz").read_bytes()))
        opts=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                  query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=1)
        with patch.object(queries,"datetime",Frozen),patch.object(sources,"datetime",Frozen):
            for name,case in fixture["cases"].items():
                with self.subTest(case=name):
                    r=case["request"];b,d=raw(r)
                    req=prepare(b,d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})["workbench_request"]
                    receipt="proof:opening_funding" if name=="scalar_opening_funding" else "translation:costs"
                    ids=["local:price",receipt]
                    for mode in ("direct","anchor"):
                        with patch.object(gb1,"prepare_checks",wraps=prepare_checks) as prepares:
                            prev=gb1.prepare_checks(b,d,req,[],ids)
                            task=prev["checks"]["local:price"]["task_id"]
                            old_direct=[dict(task_id=task,alternative=None,urls=[A])] if mode=="direct" else []
                            old_opts=dict(opts,anchors=[] if mode=="direct" else
                                [dict(task_id=task,alternative=None,scope_anchor=req["scope"]["business"],alternative_anchor=None,intent="Verify price")])
                            sr=Search([dict(kind="web",url=A)]);rd=Reader({A:"Synthetic matched context"})
                            old=start_gb1_checks(b,d,req,[],ids,directives=old_direct,options=old_opts,search_reader=sr,source_reader=rd)
                            self.assertEqual(prepares.call_count,2)
                        direct=[dict(check_id="local:price",urls=[A])] if mode=="direct" else []
                        keyed_opts=dict(opts,association_key="GB1_CHECK_ID",anchors=[] if mode=="direct" else
                            [dict(check_id="local:price",scope_anchor=req["scope"]["business"],intent="Verify price")])
                        search=Search([dict(kind="web",url=A)]);read=Reader({A:"Synthetic matched context"})
                        with patch.object(gb1,"prepare_checks",wraps=prepare_checks) as prepares:
                            got=start_gb1_checks(b,d,req,[],ids,directives=direct,options=keyed_opts,search_reader=search,source_reader=read)
                            self.assertEqual(prepares.call_count,1)
                        self.assertEqual(got,old)
                        self.assertEqual(search.calls,sr.calls);self.assertEqual(read.reads,rd.reads)
                        self.assertFalse(got["execution_authorized"])
                        query={x["phrase"]:[dict(kind="web",url=A)] for x in sr.calls}
                        base=dict(operation="gb1_check_round_snapshot",gb1_request_json=b.decode(),gb1_request_sha256=d,
                            request=req,waves=[],check_ids=ids,search_snapshots=query,source_snapshots={A:"Synthetic matched context"})
                        self.assertEqual(dispatch(dict(base,directives=direct,options=keyed_opts)),
                                         dispatch(dict(base,directives=old_direct,options=old_opts)))
                    sr=Search([dict(kind="web",url=A)]);rd=Reader({A:"Synthetic matched context"})
                    for bad in ([dict(check_id=receipt,urls=[A])],[dict(check_id="local:offer",urls=[A])],
                                [dict(check_id="unknown",urls=[A])],[dict(check_id="local:price",urls=[A])]*2,
                                [dict(check_id="local:price",task_id=task,urls=[A])]):
                        with self.assertRaises(ValueError):
                            start_gb1_checks(b,d,req,[],ids,directives=bad,options=dict(opts,association_key="GB1_CHECK_ID"),search_reader=sr,source_reader=rd)
                    with self.assertRaises(ValueError):
                        start_gb1_checks(b,d,req,[],ids,directives=[],options=dict(opts,association_key="GB1_CHECK_ID",anchors=
                            [dict(check_id=receipt,scope_anchor=req["scope"]["business"],intent="Verify price")]),search_reader=sr,source_reader=rd)
                    self.assertEqual(sr.calls,[]);self.assertEqual(rd.reads,[])

    def test_changed_request_or_claimed_approval_refused(self):
        from execution_workbench_gb1 import prepare, _gb1_digest
        r = upstream()
        b,d = raw(r)
        r["objective"]["target"] = 600
        with self.assertRaises(ValueError):
            prepare(raw(r)[0],d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})
        with self.assertRaises(ValueError):
            prepared(r)
        r["execution_authorized"] = True
        r["fingerprint"] = _gb1_digest({k:v for k,v in r.items() if k!="fingerprint"})
        with self.assertRaises(ValueError):
            prepared(r)

    def test_route_exact_replayed_cells_to_check_without_external_receipt(self):
        from execution_workbench_gb1 import route
        from execution_workbench_decisions import challenge
        r = upstream(); b,d = raw(r); p = prepared(r)
        req = p["workbench_request"]
        t = next(t for t in p["workbench"]["next_tasks"] if t["lever"]=="permissions")
        ds = [dict(task_id=t["task_id"], alternative=a, urls=[u]) for a,u in zip(t["alternatives"],[A,B])]
        c = collect(req,ds,reader=Reader({A:"Fixture access A",B:"Fixture access B"}))
        notes = [dict(review_id=x["review_id"], quote="Fixture access "+("A" if x["url"]==A else "B"),
                      classification="SUPPORTS_CONTEXT", claim="Fixture term", decision_effect="Check independently") for x in c["review_items"]]
        waves = [dict(request=req,directives=ds,collection=c,notes=notes,expected_fingerprint=c["collection_fingerprint"],
                      recheck_by="2027-01-01T00:00:00Z")]
        criteria = [dict(key="access",question="Check access",matched_basis="Same fixture contract",decision_consequence="Verify terms")]
        mappings = [dict(criterion="access",alternative=x["alternative"],review_ids=[x["review_id"]],scope_match="MATCHED_CONTEXT") for x in c["review_items"]]
        args = (req,waves,t["task_id"],criteria,mappings)
        cells = challenge(*args)["cells"]
        links = [dict(check_id="local:price",cell_ids=[x["cell_id"] for x in cells])]
        out = route(b,d,*args,links)
        self.assertEqual(len(out["checks"]["local:price"]["context_cells"]),2)
        self.assertEqual(out["checks"]["local:payment"]["context_cells"],[])
        self.assertTrue(all(x["external_receipt_required"] for x in out["checks"].values()))
        self.assertFalse(out["independent_review_authenticated"])
        self.assertFalse(out["execution_authorized"])
        for bad in ([dict(check_id="fake",cell_ids=[cells[0]["cell_id"]])],
                    [dict(check_id="local:price",cell_ids=["bad"])]):
            with self.assertRaises(ValueError):
                route(b,d,*args,bad)
        different = copy.deepcopy(req); different["scope"]["buyer"] = "Different buyer"
        with self.assertRaises(ValueError):
            route(b,d,different,*args[1:],links)

    def test_exact_pending_check_materializes_single_verification_without_invented_alternatives(self):
        from execution_workbench_gb1 import prepare_checks, _gb1_digest
        from execution_workbench_round import start,complete
        from test_execution_workbench_queries import Search
        from test_execution_workbench_round import notes
        r=upstream()
        r["review_response_schema"]["checks"]["proof:adversarial_review"]=dict(term="adversarial_review",item_kind="objective_proof",external_receipt_required_for_resolved_status=True)
        r["fingerprint"]=_gb1_digest({k:v for k,v in r.items() if k!="fingerprint"})
        b,d=raw(r);req=prepared(r)["workbench_request"]
        selected=["local:price","proof:adversarial_review"]
        p=prepare_checks(b,d,req,[],selected)
        check=p["checks"]["local:price"]
        task=next(t for t in p["workbench"]["tasks"] if t["task_id"]==check["task_id"])
        self.assertEqual(task["alternatives"],[])
        self.assertEqual(p["checks"]["local:payment"]["route"],"NOT_SELECTED_RETAINED")
        self.assertEqual(p["checks"]["proof:adversarial_review"]["route"],"INDEPENDENT_AUTHORITY_REQUIRED")
        self.assertFalse(p["execution_authorized"])
        rr=start(p["request"],[],[],max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                 search_reader=Search([{"kind":"web","url":A}]),source_reader=Reader({A:"Fixture quote"}))
        self.assertEqual(rr["directives"],[dict(task_id=task["task_id"],alternative=None,urls=[A])])
        done=complete(rr,notes(rr),recheck_by="2027-01-01T00:00:00Z")
        again=prepare_checks(b,d,done["next_request"],done["waves"],selected)
        self.assertEqual(again["checks"]["local:price"]["task_id"],task["task_id"])
        self.assertEqual(again["checks"]["local:price"]["route"],"UNTRUSTED_CONTEXT_FOR_REVIEW")
        self.assertEqual(len(again["checks"]["local:price"]["active_context"]),1)
        self.assertFalse(any(c["resolved"] for c in again["checks"].values()))
        self.assertFalse(again["execution_authorized"])
        withdrawn=prepare_checks(b,d,again["request"],done["waves"],[])
        self.assertEqual(len(withdrawn["workbench"]["tasks"]),19)
        self.assertEqual(len(withdrawn["retained_wave_history"]),1)
        self.assertEqual(withdrawn["checks"]["local:price"]["route"],"NOT_SELECTED_RETAINED")
        restored=prepare_checks(b,d,withdrawn["request"],done["waves"],selected)
        self.assertEqual(restored["checks"]["local:price"]["task_id"],task["task_id"])
        from execution_workbench_cli import dispatch
        self.assertEqual(dispatch(dict(operation="prepare_gb1_check_tasks",gb1_request_json=b.decode(),
            gb1_request_sha256=d,request=req,waves=[],check_ids=selected))["checks"],p["checks"])
        with self.assertRaises(ValueError):prepare_checks(b,d,req,[],["invalid"])
        changed=copy.deepcopy(again["request"]);changed["supplemental"][0]["question"]="Changed"
        with self.assertRaises(ValueError):prepare_checks(b,d,changed,done["waves"],selected)
