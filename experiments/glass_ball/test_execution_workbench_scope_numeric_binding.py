"""Scope adjudication's optional numeric path uses exact original-body binding."""
import unittest
from unittest.mock import patch
import execution_workbench_scope_adjudication as scope
from test_execution_workbench_numeric import case
from test_execution_workbench_numeric_body_boundary import TERM
from test_execution_workbench_sources import Reader
from execution_workbench_sources import collect
from execution_workbench_scope_adjudication import prepare_scope_adjudication,prepare_scope_research_round,start_scope_research_round
from execution_workbench_cli import dispatch


def competing_case(body="10–"+TERM,quote=TERM):
    args=list(case())
    other=dict(args[1][0]["directives"][0],urls=["https://third.example/terms"])
    c=collect(args[0],[other],reader=Reader({other["urls"][0]:body}))
    item=c["review_items"][0]
    note=dict(review_id=item["review_id"],quote=quote,classification="SUPPORTS_CONTEXT",
              claim="Synthetic competing term",decision_effect="Independent scope review")
    args[1].append(dict(request=args[0],directives=[other],collection=c,notes=[note],
        expected_fingerprint=c["collection_fingerprint"],recheck_by=args[1][0]["recheck_by"]))
    return args


def assessments(worksheet):
    return [dict(assessment_id=e["assessment_id"],scope_match="MATCHED_CONTEXT",
                 reason="Fixture exact matched scope review")
            for c in worksheet["cells"] for e in c["scope_records"]]


class ScopeNumericBinding(unittest.TestCase):
    def test_numeric_measures_direct_and_cli_clean_replay(self):
        args=case()
        p=prepare_scope_adjudication(*args[:5],[],numeric_measures=args[5])
        self.assertEqual(p["competing_parent_numeric_candidates"],{})
        self.assertEqual(p["numeric_measures"],args[5])
        env=dict(operation="prepare_scope_adjudication",**dict(zip(
            ("request","waves","task_id","criteria","mappings"),args[:5])),assessments=[],numeric_measures=args[5])
        self.assertEqual(dispatch(env),p)
        self.assertFalse(p["execution_authorized"])

    def test_cropped_range_or_qualifier_held_as_parent_scope_candidate(self):
        for body in ("10–"+TERM,"up to "+TERM):
            with self.subTest(body=body):
                args=competing_case(body)
                before=prepare_scope_adjudication(*args[:5],[],numeric_measures=args[5])
                p=prepare_scope_adjudication(*args[:5],assessments(before),numeric_measures=args[5])
                row=next(c for c in p["cells"] if c["alternative"]=="Owned")
                self.assertEqual(row["route"],"EXACT_PARENT_CANDIDATE_MAPPING_REVIEW")
                c=p["competing_parent_numeric_candidates"][row["cell_id"]][0]
                self.assertEqual(c["ambiguous_literal_fragments"][0]["reason"],"AMBIGUOUS_ORIGINAL_BODY_BOUNDARY")
                self.assertIn(c["candidate_id"],row["parent_candidate_mapping_required"])
                self.assertFalse(c["admitted_as_support"])
                self.assertFalse(p["execution_authorized"])

    def test_no_scope_expansion_for_exact_same_value_clean_original_body(self):
        args=competing_case("Fee: "+TERM+"; other 15 USD per eligible unit per month")
        before=prepare_scope_adjudication(*args[:5],[],numeric_measures=args[5])
        p=prepare_scope_adjudication(*args[:5],assessments(before),numeric_measures=args[5])
        self.assertEqual(p["competing_parent_numeric_candidates"],{})
        row=next(c for c in p["cells"] if c["alternative"]=="Owned")
        self.assertEqual(row["route"],"CONTEXT_FOR_INDEPENDENT_REVIEW")

    def test_exact_different_parent_number_requires_mapping_review(self):
        term="15 USD per eligible unit per month"
        args=competing_case("Fee: "+term,term)
        before=prepare_scope_adjudication(*args[:5],[],numeric_measures=args[5])
        p=prepare_scope_adjudication(*args[:5],assessments(before),numeric_measures=args[5])
        row=next(c for c in p["cells"] if c["alternative"]=="Owned")
        self.assertEqual(row["route"],"EXACT_PARENT_CANDIDATE_MAPPING_REVIEW")
        c=p["competing_parent_numeric_candidates"][row["cell_id"]][0]
        self.assertEqual(c["literal_values"],["15"])
        self.assertFalse(c["admitted_as_support"])

    def test_history_validated_once_and_non_numeric_route_unchanged(self):
        args=case()
        with patch.object(scope,"_validate_history",wraps=scope._validate_history) as validate:
            prepare_scope_adjudication(*args[:5],[],numeric_measures=args[5])
            self.assertEqual(validate.call_count,1)
        self.assertEqual(prepare_scope_adjudication(*args[:5],[]),
                         prepare_scope_adjudication(*args[:5],[],numeric_measures=None))

    def test_scope_research_round_keeps_ambiguous_candidate_review_only(self):
        args=competing_case()
        p=prepare_scope_adjudication(*args[:5],[],numeric_measures=args[5])
        a=assessments(p)
        row=next(c for c in p["cells"] if c["alternative"]=="Owned")
        opts=dict(directives=[],anchors=[],max_queries=0,max_urls_per_association=1,max_unique_urls=1,
                  cell_ids=[row["cell_id"]],numeric_measures=args[5])
        r=prepare_scope_research_round(*args[:5],a,**opts)
        env=dict(operation="prepare_scope_research_round",**dict(zip(
            ("request","waves","task_id","criteria","mappings"),args[:5])),assessments=a,options=opts)
        self.assertEqual(dispatch(env),r)
        self.assertIsNone(r["round_preview"])
        self.assertEqual(r["criterion_links"],[])
        out=start_scope_research_round(*args[:5],a,expected_fingerprint=r["scope_research_fingerprint"],**opts)
        self.assertIsNone(out["round"])
        self.assertEqual(out["next_action"],"REVIEW_OR_SUPPLY_SCOPE")
        self.assertFalse(out["execution_authorized"])


if __name__=="__main__":unittest.main()
