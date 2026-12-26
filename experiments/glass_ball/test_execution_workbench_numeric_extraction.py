"""Literal extraction from controlled scoped quotes; no actual costs or market outcomes."""
import unittest
import json
from test_execution_workbench_numeric import case,BASIS
from test_execution_workbench_pending_decisions import baseline,mutation,SCOPES,capture
from test_execution_workbench_sources import A,B,inputs


class NumericExtractionTests(unittest.TestCase):
    def test_exact_literal_parity_without_value_transcription(self):
        from execution_workbench_numeric import extract_numeric_observations,compare
        from execution_workbench_cli import dispatch
        for scope in SCOPES:
            args,_=baseline(scope)
            result=extract_numeric_observations(*args[:6])
            self.assertEqual(result["observations"],args[6])
            self.assertEqual(result["comparison"],compare(*args))
            self.assertFalse(result["execution_authorized"])
            self.assertFalse(result["semantic_scope_verified"])
            self.assertEqual(dispatch(dict(operation="extract_numeric_observations",
                **dict(zip(("request","waves","task_id","criteria","mappings","measures"),args[:6])))),result)
            self.assertEqual(len(result["unresolved_cells"]),2)

    def test_no_substring_currency_period_or_format_inference(self):
        from execution_workbench_numeric import extract_numeric_observations
        for text,expected in [
            ("112.50 USD per eligible unit per month",["112.50"]),
            ("-12.50 USD per eligible unit per month",["-12.50"]),
            ("+12.50 USD per eligible unit per month",[]),
            ("−12.50 USD per eligible unit per month",[]),
            ("1,012.50 USD per eligible unit per month",[]),
            ("12.50 EUR per eligible unit per month",[]),
            ("12.50 USD per eligible unit per year",[]),
            ("12.50 USD per completed unit per month",[])]:
            with self.subTest(text=text):
                args=case(a=text)
                out=extract_numeric_observations(*args[:6])
                own=[x["value"] for x in out["observations"] if x["alternative"]=="Owned"]
                self.assertEqual(own,expected)
                if not expected:self.assertEqual(out["comparison"]["comparisons"][0]["differences"],[])

    def test_conflicts_all_lexemes_and_pending_context_preserved(self):
        from execution_workbench_numeric import extract_numeric_observations
        args=case(a="12.50 USD per eligible unit per month or 8.50 USD per eligible unit per month or 12.500 USD per eligible unit per month")
        out=extract_numeric_observations(*args[:6])
        self.assertEqual([x["value"] for x in out["observations"] if x["alternative"]=="Owned"],["12.50","8.50","12.500"])
        self.assertIn("CONFLICTING_VALUES",out["comparison"]["comparisons"][0]["cells"][0]["reasons"])
        self.assertEqual(out["comparison"]["comparisons"][0]["differences"],[])
        for mode in ("failed_parent","unreviewed_child","unmapped_child"):
            args,_=mutation(SCOPES[0],mode)
            out=extract_numeric_observations(*args[:6])
            cell=next(x for x in out["cells"] if x["criterion"]=="charge" and x["alternative"]=="Owned")
            self.assertEqual([x["value"] for x in cell["literal_candidates"]],["12.50"])
            self.assertFalse(any(x["alternative"]=="Owned" for x in out["observations"]))
            self.assertIn(cell["cell_id"],out["unresolved_cells"])
            self.assertEqual(out["comparison"]["comparisons"][0]["differences"],[])

    def test_bounded_observation_capacity_never_slices_to_false_comparison(self):
        from execution_workbench_numeric import extract_numeric_observations
        req,ds=inputs();tid=ds[0]["task_id"];urls=[f"https://terms{i}.example/quoted" for i in range(7)]
        bodies={u:"; ".join(f"{i*80+j} USD per eligible unit per month" for j in range(80)) for i,u in enumerate(urls)}
        waves=[capture(req,[dict(ds[0],urls=[u])],{u:bodies[u]}) for u in urls]
        criteria=[dict(key="charge",question="Check stated charge",matched_basis="Same eligible unit and month",decision_consequence="Check cost ceiling")]
        mappings=[dict(criterion="charge",alternative="Owned",review_ids=[x["review_id"] for wave in waves for x in wave["collection"]["review_items"]],
                       scope_match="MATCHED_CONTEXT")]
        result=extract_numeric_observations(req,waves,tid,criteria,mappings,[dict(criterion="charge",basis=BASIS,baseline="Owned")])
        self.assertEqual(result["status"],"OBSERVATION_CAPACITY_DEFERRED")
        self.assertEqual(result["candidate_observation_count"],560)
        self.assertEqual(result["observations"],[])
        self.assertIsNone(result["comparison"])
        self.assertEqual(sum(len(c["literal_candidates"]) for c in result["cells"]),560)
        self.assertFalse(result["execution_authorized"])

def replay():
    from datetime import datetime,timezone
    from unittest.mock import patch
    from execution_workbench_numeric import extract_numeric_observations,compare
    from execution_intelligence import _fingerprint
    import execution_workbench_sources as sources
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return cls(2026,12,25,13,tzinfo=tz or timezone.utc)
    results=[]
    variants=(("clean",["12.50","9.25"]),("conflicting",["12.50","8.50","12.500","9.25"]),("unmatched",["9.25"]))
    with patch.object(sources,"datetime",Clock):
        for i,scope in enumerate(SCOPES):
            for name,values in variants:
                args,_=baseline(scope)
                req,waves,tid,criteria,mappings,measures,_=args
                bodies={A:"12.50 USD per eligible unit per month",B:"9.25 USD per eligible unit per month"}
                if name=="conflicting":bodies[A]+=" or 8.50 USD per eligible unit per month or 12.500 USD per eligible unit per month"
                if name=="unmatched":bodies[A]="12.50 EUR per eligible unit per year"
                wave=capture(req,waves[0]["directives"],bodies);waves[:]=[wave]
                items={x["url"]:x for x in wave["collection"]["review_items"]}
                for m,u in zip(mappings,(A,B)):m["review_ids"]=[items[u]["review_id"]]
                observations=[]
                for j,value in enumerate(values):
                    u=B if j==len(values)-1 else A
                    x=items[u]
                    observations.append(dict(criterion="charge",alternative=x["alternative"],review_id=x["review_id"],basis=BASIS,value=value))
                expected=compare(*args[:6],observations)
                actual=extract_numeric_observations(*args[:6])
                assert actual["comparison"]==expected and actual["observations"]==observations
                assert not actual["execution_authorized"]
                results.append(dict(fixture=i,mode=name,manual_observations=len(observations),auto_transcribed_observations=0,
                    literal_values=values,explicit_basis_count=len(measures),comparison_digest=_fingerprint(expected),
                    auto_comparison_digest=_fingerprint(actual["comparison"]),observation_digest=_fingerprint(observations),
                    auto_observation_digest=_fingerprint(actual["observations"]),
                    unresolved_cell_ids=actual["unresolved_cells"],execution_authorized=False))
    return dict(protocol="goal5_matched_literal_extraction_replay_v1",cases=results,exact_comparisons=len(results),
                manual_literal_value_rows_before=sum(c["manual_observations"] for c in results),manual_literal_value_rows_after=0,
                explicit_bases_unchanged=True,actual_retrievals_in_extraction=0,actual_market_superiority_proven=False,
                real_time_reduction_measured=False,execution_authorized=False)

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
