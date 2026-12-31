"""Explicit residual prior-lead selection in existing bound progress workflow."""
import unittest
from execution_workbench_query_progress import prepare_query_progress,capture_query_progress_search,start_query_progress
from execution_workbench_continuation import start_multi_continuation_round
from execution_workbench_cli import dispatch
from test_execution_workbench_residual_continuation import setup,ready,NEW,EXCHANGE
from test_execution_workbench_complete_lead_coverage import FixtureReader,finish,PREFIX
from test_execution_workbench_query_progress import first,Transport,CASES

OPTIONS=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
NEW_OPTIONS=dict(OPTIONS,continuation_allocation_policy=NEW)

class ResidualProgressTests(unittest.TestCase):
    def test_prior_lead_route_exact_bound_options_and_no_search(self):
        q,tasks,origin,h,sr=setup();cur=h["next_request"];waves=h["waves"]
        old=prepare_query_progress(cur,waves,[origin],**OPTIONS)
        new=prepare_query_progress(cur,waves,[origin],**NEW_OPTIONS)
        self.assertNotIn("continuation_options",old)
        self.assertEqual(old,prepare_query_progress(cur,waves,[origin],**OPTIONS,continuation_allocation_policy="BOUNDED_PRIORITY_COVERAGE"))
        self.assertNotEqual(old["progress_fingerprint"],new["progress_fingerprint"])
        self.assertEqual(new["continuation_allocation_policy"],NEW)
        self.assertEqual(old["round_preview"]["fresh_source_urls"],[PREFIX+"broad"])
        self.assertEqual(new["round_preview"]["fresh_source_urls"],[PREFIX+"close"])
        self.assertEqual(new["continuation"]["continuation"]["allocation_metrics"]["complete_tasks_covered"],2)
        self.assertFalse(new["round_preview"]["search_phrases"])
        self.assertFalse(new["execution_authorized"])
        self.assertEqual(dispatch(dict(operation="prepare_query_progress",request=cur,waves=waves,prior_rounds=[origin],options=NEW_OPTIONS)),new)
        unused=Transport()
        with self.assertRaises(ValueError):start_query_progress(cur,waves,[origin],expected_fingerprint=new["progress_fingerprint"],search_reader=unused,source_reader=unused,**NEW_OPTIONS)
        self.assertEqual((unused.searches,unused.reads),([],[]))
        rd=FixtureReader()
        actual=start_multi_continuation_round(cur,waves,[origin],
            expected_fingerprint=new["continuation"]["manifest_fingerprint"],source_reader=rd,**new["continuation_options"])
        self.assertEqual(rd.calls,[PREFIX+"close"])
        self.assertEqual(ready(finish(actual)),{"a","b"})

    def test_fresh_search_path_unchanged_requires_same_policy_pin(self):
        q,waves,origin,_,_=first(CASES[0])
        old=prepare_query_progress(q,waves,[origin],**OPTIONS)
        new=prepare_query_progress(q,waves,[origin],**NEW_OPTIONS)
        self.assertEqual(new["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
        self.assertEqual(old["round_preview"]["query_plan"],new["round_preview"]["query_plan"])
        self.assertEqual(old["next_round_options"],new["next_round_options"])
        self.assertNotEqual(old["progress_fingerprint"],new["progress_fingerprint"])
        t=Transport()
        with self.assertRaises(ValueError):capture_query_progress_search(q,waves,[origin],expected_fingerprint=old["progress_fingerprint"],search_reader=t,**NEW_OPTIONS)
        self.assertFalse(t.searches)
        cp=capture_query_progress_search(q,waves,[origin],expected_fingerprint=new["progress_fingerprint"],search_reader=t,**NEW_OPTIONS)
        count=len(t.searches)
        self.assertGreater(count,0)
        self.assertFalse(t.reads)
        r=start_query_progress(q,waves,[origin],expected_fingerprint=new["progress_fingerprint"],search_result=cp["search_result"],source_reader=t,**NEW_OPTIONS)
        self.assertEqual(len(t.searches),count)
        self.assertFalse(r["execution_authorized"])
        with self.assertRaises(ValueError):prepare_query_progress(q,waves,[origin],**OPTIONS,continuation_allocation_policy="UNKNOWN")

    def test_exchange_policy_preserves_exact_continuation_and_separate_fresh_policy(self):
        q,tasks,origin,h,sr=setup();cur=h["next_request"];waves=h["waves"]
        opts=dict(OPTIONS,continuation_allocation_policy=EXCHANGE)
        old=prepare_query_progress(cur,waves,[origin],**NEW_OPTIONS)
        new=prepare_query_progress(cur,waves,[origin],**opts)
        self.assertEqual(new["continuation_allocation_policy"],EXCHANGE)
        self.assertEqual(new["continuation_options"]["allocation_policy"],EXCHANGE)
        self.assertEqual(new["round_preview"],old["round_preview"])
        self.assertNotEqual(new["progress_fingerprint"],old["progress_fingerprint"])
        self.assertEqual(dispatch(dict(operation="prepare_query_progress",request=cur,waves=waves,prior_rounds=[origin],options=opts)),new)
        rd=FixtureReader()
        with self.assertRaises(ValueError):
            start_multi_continuation_round(cur,waves,[origin],expected_fingerprint=old["continuation"]["manifest_fingerprint"],
                source_reader=rd,**new["continuation_options"])
        self.assertFalse(rd.calls)
        actual=start_multi_continuation_round(cur,waves,[origin],expected_fingerprint=new["continuation"]["manifest_fingerprint"],
            source_reader=rd,**new["continuation_options"])
        self.assertEqual(rd.calls,[PREFIX+"close"]);self.assertEqual(ready(finish(actual)),{"a","b"})
        q,waves,origin,_,_=first(CASES[0])
        prior=prepare_query_progress(q,waves,[origin],**NEW_OPTIONS)
        exchange=prepare_query_progress(q,waves,[origin],**opts)
        self.assertEqual(prior["round_preview"]["query_plan"],exchange["round_preview"]["query_plan"])
        self.assertEqual(prior["next_round_options"],exchange["next_round_options"])
        t=Transport()
        with self.assertRaises(ValueError):
            capture_query_progress_search(q,waves,[origin],expected_fingerprint=prior["progress_fingerprint"],search_reader=t,**opts)
        self.assertFalse(t.searches)
        capture=capture_query_progress_search(q,waves,[origin],expected_fingerprint=exchange["progress_fingerprint"],search_reader=t,**opts)
        count=len(t.searches);self.assertGreater(count,0)
        r=start_query_progress(q,waves,[origin],expected_fingerprint=exchange["progress_fingerprint"],search_result=capture["search_result"],source_reader=t,**opts)
        self.assertEqual(len(t.searches),count);self.assertFalse(r["execution_authorized"])

if __name__=="__main__":unittest.main()
