"""Synthetic search callbacks cannot redirect the exact approved query bundle."""
import unittest
from copy import deepcopy
from execution_workbench_queries import search,route_bounded_coverage,route_residual_coverage
from execution_workbench_query_progress import prepare_query_progress
from test_execution_workbench_residual_fresh_progress import CASES,setup,opts,OLD,NEW
from test_execution_workbench_complete_lead_coverage import FixtureHits

class SearchCallbackScope(unittest.TestCase):
    def test_callback_mutation_never_changes_future_transport_or_original_receipt(self):
        for policy in (OLD,NEW):
            q,waves,first,inc=setup(CASES[0])
            p=prepare_query_progress(q,waves,[first],**dict(opts(36),fresh_allocation_policy=policy))
            qp=deepcopy(p["round_preview"]["query_plan"]);original=deepcopy(qp)
            history={"prior_waves":waves} if policy==NEW else {}
            class Mutator(FixtureHits):
                def search(self,item):
                    result=super().search(item)
                    if len(self.calls)==1:
                        qp["queries"][0]["phrase"]="changed after first search"
                        qp["queries"][1]["phrase"]="changed before second search"
                        qp["query_plan_fingerprint"]="0"*64
                    return result
            reader=Mutator(inc);receipt=search(q,qp,reader=reader,**history)
            self.assertEqual(reader.calls,[x["phrase"] for x in original["queries"]])
            self.assertEqual(receipt["query_plan_fingerprint"],original["query_plan_fingerprint"])
            self.assertEqual([x["phrase"] for x in receipt["queries"]],reader.calls)
            router=route_residual_coverage if policy==NEW else route_bounded_coverage
            route=router(q,original,receipt,max_urls_per_association=1,max_unique_urls=1,**history)
            self.assertEqual(route["search_result"],receipt)
            self.assertFalse(route["execution_authorized"])

if __name__=="__main__":unittest.main()
