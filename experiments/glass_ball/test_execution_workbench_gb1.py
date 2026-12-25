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
