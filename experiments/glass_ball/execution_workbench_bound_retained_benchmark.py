"""Exact retained dispatch versus competent generated-worksheet handoff.

Only caller payload/assembly changes. The original history, options and batch
selector remain required; no real human time, receipt or cash measurement.
"""
import json
from unittest.mock import patch
from execution_workbench_mixed_continuation_benchmark import _case,MODES,ORACLE,FixtureClock

def evaluate():
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[_case(c,m,None,bound_retained=True)
              for c,m in zip(json.loads(ORACLE.read_text())["cases"],MODES,strict=True)]
    fields=("manual_steps","exact_steps","exact_origin_catalog_match","exact_reader_vector_match",
            "manual_fresh_reads","automatic_fresh_reads","manual_semantic_reviews","automatic_semantic_reviews",
            "manual_forwarded_worksheet_payload_bytes","automatic_forwarded_worksheet_payload_bytes",
            "manual_forwarded_worksheets","automatic_forwarded_worksheets","added_manifest_selectors","exact_bound_origin_matches")
    return dict(protocol="goal5_controlled_bound_retained_continuation_v1",cases=rows,
        **{k:sum(r[k] for r in rows) for k in fields},new_searches=0,
        execution_authorized=False,actual_superiority_proven=False,actual_cash=None,actual_human_minutes=None,
        comparison="Canonical UTF-8 worksheet payload alone; original request, history, options, origin receipts and explicit batch selection remain required.")

if __name__=="__main__":print(json.dumps(evaluate(),indent=2,sort_keys=True))
