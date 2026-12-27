"""Controlled fixtures: never assertions of actual charges or superiority."""
import copy
import unittest
from execution_workbench import build
from execution_workbench_numeric import compare, extract_numeric_observations
from execution_workbench_priority_value import prioritize
from execution_workbench_scope_adjudication import prepare_scope_adjudication
from execution_workbench_sources import collect
from execution_workbench_retention import merge_context
from test_execution_workbench_pending_decisions import baseline, SCOPES, C
from test_execution_workbench_sources import Reader

FIXTURES = (*SCOPES, ("Fixture distributed collection", "Site managers", "Scheduled pickup"))
REASON = "UNMAPPED_COMPETING_NUMERIC_CONTEXT"


def scenario(scope, quote="17.50 USD per eligible unit per month", *, alternative="Owned",
             same_task=True, expire=False):
    args, policy = baseline(scope)
    req, waves, tid = args[:3]
    current = merge_context(req, waves)["next_request"]
    buyer = next(t["task_id"] for t in build(current)["tasks"] if t["lever"] == "buyer")
    text = "Fixture stated charge: " + quote + "."
    other = "Fixture buyer decision requires access."
    ds = [dict(task_id=buyer, alternative=None, urls=[C])]
    if same_task:
        ds.insert(0, dict(task_id=tid, alternative=alternative, urls=[C]))
    reader = Reader({C: text + " " + other})
    collection = collect(current, ds, reader=reader)
    notes = [dict(review_id=i["review_id"], quote=text if i["task_id"] == tid else
                  other if same_task else text, classification="SUPPORTS_CONTEXT",
                  claim="Synthetic retained context", decision_effect="Check applicability")
             for i in collection["review_items"]]
    waves.append(dict(request=current, directives=ds, collection=collection, notes=notes,
                      expected_fingerprint=collection["collection_fingerprint"],
                      recheck_by="2026-12-25T14:00:00Z" if expire else "2027-01-01T00:00:00Z"))
    if expire:args[0]=dict(req,as_of="2026-12-26T00:00:00Z")
    return args, policy, reader.reads


def charge(packet):
    return next(m for m in packet["comparisons"] if m["criterion"] == "charge")


class CompetingUnmappedNumericTests(unittest.TestCase):
    def test_four_mechanisms_match_competent_explicit_mapping_hold(self):
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                args, policy, reads = scenario(scope)
                r = charge(compare(*args))
                self.assertEqual(reads, [C])
                self.assertEqual(r["differences"], [])
                self.assertEqual(r["status"], "UNRESOLVED")
                self.assertIsNone(r["cells"][0]["local_quote_value_for_triage"])
                self.assertEqual(r["cells"][1]["local_quote_value_for_triage"], "9.25")
                self.assertIn(REASON, r["cells"][0]["reasons"])
                candidates = r["cells"][0]["competing_parent_candidates"]
                self.assertEqual(len(candidates), 1)
                cand = candidates[0]
                self.assertEqual(cand["literal_values"], ["17.50"])
                self.assertEqual(cand["note"]["url"], C)
                self.assertFalse(cand["admitted_as_support"])
                p = prioritize(*args, policy)
                owned = next(r for r in p["queue"] if r["criterion"]["key"] == "charge" and r["alternative"] == "Owned")
                self.assertEqual(owned["route"], "REVIEW_COMPETING_PARENT_NUMERIC_CONTEXT")
                self.assertEqual(owned["constraint_tests"][0]["status"], "UNKNOWN")
                self.assertEqual(owned["competing_parent_candidates"], candidates)
                manual = copy.deepcopy(args)
                manual[4][0]["review_ids"].append(cand["review_id"])
                manual[-1].append(dict(manual[-1][0], review_id=cand["review_id"], value="17.50"))
                baseline_result = charge(compare(*manual))
                self.assertIn("CONFLICTING_VALUES", baseline_result["cells"][0]["reasons"])
                self.assertEqual(baseline_result["differences"], r["differences"])
                self.assertIsNone(baseline_result["cells"][0]["local_quote_value_for_triage"])

    def test_exact_disposition_and_scope_worksheet(self):
        args, _, _ = scenario(FIXTURES[0])
        initial = prepare_scope_adjudication(*args[:5], [])
        assessments = [dict(assessment_id=e["assessment_id"], scope_match="MATCHED_CONTEXT",
                            reason="Fixture explicit scope") for c in initial["cells"] for e in c["scope_records"]]
        work = prepare_scope_adjudication(*args[:5], assessments, numeric_measures=args[5])
        cand = charge(compare(*args))["cells"][0]["competing_parent_candidates"][0]
        charge_cell = next(c for c in work["cells"] if c["criterion"]["key"] == "charge" and c["alternative"] == "Owned")
        self.assertEqual(charge_cell["route"], "EXACT_PARENT_CANDIDATE_MAPPING_REVIEW")
        self.assertEqual(charge_cell["parent_candidate_mapping_required"], [cand["candidate_id"]])
        self.assertIn(cand["candidate_id"], [c["candidate_id"] for c in work["parent_candidate_worklist"]])
        exclusion = dict(candidate_id=cand["candidate_id"], disposition="NOT_RELEVANT",
                         reason="Synthetic explicit non-relevance finding")
        self.assertEqual(charge(compare(*args, parent_candidate_reviews=[exclusion]))["status"], "CONDITIONAL_ARITHMETIC")
        for d in ("UNRESOLVED", "MAP_FOR_REVIEW"):
            self.assertEqual(charge(compare(*args, parent_candidate_reviews=[dict(exclusion, disposition=d)]))["status"], "UNRESOLVED")
            self.assertEqual(charge(compare(*args, parent_candidate_reviews=[exclusion, dict(exclusion, disposition=d)]))["status"], "UNRESOLVED")
        changed, _, _ = scenario(FIXTURES[0], "18.50 USD per eligible unit per month")
        self.assertEqual(charge(compare(*changed, parent_candidate_reviews=[exclusion]))["status"], "UNRESOLVED")
        changed, _, _ = scenario(FIXTURES[1])
        self.assertEqual(charge(compare(*changed, parent_candidate_reviews=[exclusion]))["status"], "UNRESOLVED")

    def test_not_a_hold_for_other_basis_same_value_expired_or_other_lever(self):
        for kwargs in (dict(quote="12.500 USD per eligible unit per month"),
                       dict(quote="17.50 USD per completed unit per month"),
                       dict(quote="17.50 EUR per eligible unit per month"),
                       dict(quote="17.50 USD per eligible unit per year"),
                       dict(same_task=False), dict(expire=True)):
            with self.subTest(kwargs=kwargs):
                args, _, _ = scenario(FIXTURES[0], **kwargs)
                r = charge(compare(*args))
                self.assertEqual(r["status"], "CONDITIONAL_ARITHMETIC")
                self.assertNotIn("competing_parent_candidates", r["cells"][0])
        args, _, _ = scenario(FIXTURES[0], alternative="Authorized brokerage")
        r = charge(compare(*args))
        self.assertEqual(r["cells"][0]["local_quote_value_for_triage"], "12.50")
        self.assertIsNone(r["cells"][1]["local_quote_value_for_triage"])

    def test_extract_and_cli(self):
        from execution_workbench_cli import dispatch
        args, _, _ = scenario(FIXTURES[0])
        e = extract_numeric_observations(*args[:-1])
        self.assertEqual(charge(e["comparison"])["status"], "UNRESOLVED")
        cell = charge(e["comparison"])["cells"][0]
        self.assertIn(cell["cell_id"], e["unresolved_cells"])
        env = dict(zip(("request","waves","task_id","criteria","mappings","measures","observations"),args))
        self.assertEqual(dispatch(dict(operation="compare_numeric", **env)), compare(*args))
        candidate = cell["competing_parent_candidates"][0]
        exclusion = dict(candidate_id=candidate["candidate_id"], disposition="NOT_RELEVANT", reason="Fixture")
        self.assertEqual(charge(dispatch(dict(operation="compare_numeric", parent_candidate_reviews=[exclusion], **env)))["status"], "CONDITIONAL_ARITHMETIC")

    def test_priority_preparation_holds_scope_without_fetch_and_resumes_exact_disposition(self):
        from execution_workbench_priority_round import prepare_priority, prepare_literal_priority
        from execution_workbench_scope_adjudication import prepare_scope_research_round
        from test_execution_workbench_scope_research_round import OPTIONS
        args, policy, _ = scenario(FIXTURES[0])
        r = charge(compare(*args))
        cand = r["cells"][0]["competing_parent_candidates"][0]
        exclusion = dict(candidate_id=cand["candidate_id"], disposition="NOT_RELEVANT", reason="Fixture exact review")
        p = prepare_priority(*args, policy)
        owned = next(row for row in p["priority"]["queue"] if row["criterion"]["key"]=="charge" and row["alternative"]=="Owned")
        self.assertEqual(owned["route"], "REVIEW_COMPETING_PARENT_NUMERIC_CONTEXT")
        self.assertNotIn("charge", p["criterion_links"])
        p2 = prepare_priority(*args, policy, parent_candidate_reviews=[exclusion])
        self.assertEqual(charge(p2["priority"]["numeric_comparison"])["status"], "CONDITIONAL_ARITHMETIC")
        literal = prepare_literal_priority(*args[:-1], policy, parent_candidate_reviews=[exclusion])
        self.assertEqual(charge(literal["preparation"]["priority"]["numeric_comparison"])["status"], "CONDITIONAL_ARITHMETIC")
        initial = prepare_scope_adjudication(*args[:5], [])
        assessments = [dict(assessment_id=e["assessment_id"], scope_match="MATCHED_CONTEXT",
                            reason="Fixture explicit scope") for c in initial["cells"] for e in c["scope_records"]]
        selected = r["cells"][0]["cell_id"]
        opts = dict(OPTIONS, directives=[], anchors=[], cell_ids=[selected], numeric_measures=args[5])
        scope_round = prepare_scope_research_round(*args[:5], assessments, **opts)
        self.assertIsNone(scope_round["round_preview"])
        self.assertIn(cand["candidate_id"], [c["candidate_id"] for c in scope_round["scope_worksheet"]["parent_candidate_worklist"]])
