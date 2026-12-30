"""Controlled whitespace-equivalent scope disagreement, not actual evidence."""
import copy
import unittest
from test_execution_workbench_numeric import case
from test_execution_workbench_sources import Reader,A
from execution_workbench_sources import collect
from execution_workbench_retention import merge_context
from execution_workbench_decisions import challenge
from execution_workbench_numeric import extract_numeric_observations

def scenario(*,field=None,variant=None,classification="OUT_OF_SCOPE",expired=False):
    req,waves,tid,criteria,mappings,measures,obs=case()
    original=waves[0];additional=copy.deepcopy(original)
    additional["directives"]=original["directives"][:1]
    collection=collect(req,additional["directives"],reader=Reader({p["url"]:p["text"] for p in original["collection"]["pages"]}))
    additional["collection"]=collection;additional["expected_fingerprint"]=collection["collection_fingerprint"]
    note=dict(original["notes"][0],review_id=collection["review_items"][0]["review_id"],classification=classification)
    if field is not None:note[field]=variant(note[field]) if callable(variant) else variant
    additional["notes"]=[note]
    if expired:additional["recheck_by"]="2026-12-26T00:00:00Z";req={**req,"as_of":"2026-12-27T00:00:00Z"}
    waves.append(additional)
    assert original["notes"][0]["review_id"]!=note["review_id"]
    return req,waves,tid,criteria,mappings,measures,obs

def check(args):
    req,waves,tid,criteria,mappings,measures,obs=args
    merged=merge_context(req,waves)
    d=challenge(req,waves,tid,criteria,mappings)
    result=extract_numeric_observations(req,waves,tid,criteria,mappings,measures)
    return merged,d,result

class ScopeDisputeCoreTests(unittest.TestCase):
    def test_boundary_only_variants_retained_as_conflict_not_conditional_arithmetic(self):
        for field in ("quote","claim","decision_effect"):
            with self.subTest(field=field):
                args=scenario(field=field,variant=lambda t:"\t "+t+" \n")
                m,d,r=check(args)
                self.assertEqual(d["task_route"],"RESOLVE_CONFLICT")
                self.assertEqual(len(d["active_scope_disputes"]),1)
                dispute=d["active_scope_disputes"][0]
                self.assertEqual(len(dispute["raw_proposition_variants"]),2)
                a,b=[w["notes"][0] for w in args[1]]
                self.assertEqual({n["review_id"] for n in d["active_counterevidence"]},{a["review_id"],b["review_id"]})
                self.assertEqual({n["review_id"]:n[field] for n in d["active_counterevidence"]},{a["review_id"]:a[field],b["review_id"]:b[field]})
                self.assertEqual(dispute["review_ids_by_classification"],{"OUT_OF_SCOPE":[b["review_id"]],"SUPPORTS_CONTEXT":[a["review_id"]]})
                self.assertEqual(r["comparison"]["comparisons"][0]["differences"],[])
                self.assertIsNone(r["comparison"]["comparisons"][0]["cells"][0]["local_quote_value_for_triage"])
                self.assertEqual(d["cells"][0]["status"],"UNMAPPED_ACTIVE_PARENT_COUNTEREVIDENCE")
                self.assertFalse(r["execution_authorized"]);self.assertFalse(d["independent_review_authenticated"])
                self.assertEqual(m["history"][1]["review"]["reviewed"][0][field],b[field])

    def test_exact_old_conflict_preserves_original_shape_and_variant_same_class_not_conflict(self):
        _,d,r=check(scenario())
        self.assertEqual(d["task_route"],"RESOLVE_CONFLICT")
        self.assertNotIn("raw_proposition_variants",d["active_scope_disputes"][0])
        self.assertEqual(r["comparison"]["comparisons"][0]["differences"],[])
        _,d,r=check(scenario(field="quote",variant=lambda t:" "+t+" ",classification="SUPPORTS_CONTEXT"))
        self.assertNotIn("active_scope_disputes",d)
        self.assertEqual(r["comparison"]["comparisons"][0]["status"],"CONDITIONAL_ARITHMETIC")

    def test_distinct_meaning_or_expired_variant_stays_separate(self):
        for args in (scenario(field="claim",variant=lambda t:t+" different"),
                     scenario(field="claim",variant=lambda t:t.replace(" ","  ",1)),
                     scenario(field="decision_effect",variant=lambda t:t+" different"),
                     scenario(field="quote",variant=lambda t:t.removeprefix("Fixture A terms: ")),
                     scenario(field="quote",variant=lambda t:" "+t+" ",expired=True)):
            with self.subTest(field=args[1][1]["notes"][0]):
                _,d,r=check(args)
                self.assertNotIn("active_scope_disputes",d)
                self.assertEqual(r["comparison"]["comparisons"][0]["status"],"CONDITIONAL_ARITHMETIC")

if __name__=="__main__":unittest.main()
