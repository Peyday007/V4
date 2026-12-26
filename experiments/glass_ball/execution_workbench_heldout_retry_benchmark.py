"""Controlled retry benchmark across the four predeclared synthetic mechanisms.

A competent indexed checklist retries only the unreviewed, failed, or partial
association; a successful review is not a substitute for another alternative.
All source data here are manufactured fixtures, not commercial findings.
"""
import json
from execution_workbench import build
from execution_workbench_round import start, complete, preview
from execution_workbench_heldout_context_benchmark import ORACLE, req, url, ts, OPTS

# Predetermined challenge matrix: distinct failure classes; last case
# deliberately preserves a genuine partial-evidence hold after new support.
SCENARIOS = (
    dict(failure="MISSING",shared=False,retry_reads=1,ready=True),
    dict(failure="UNREVIEWED",shared=False,retry_reads=0,ready=True),
    dict(failure="UNREVIEWED",shared=True,retry_reads=0,ready=True),
    dict(failure="PARTIAL",shared=False,retry_reads=0,ready=False),
)

class FixtureReader:
    def __init__(self,pages):self.pages=pages;self.calls=[]
    def read(self,item,parse):
        u=item["url"];self.calls.append(u)
        b=self.pages[u]
        if b is None:raise ValueError("Controlled source unavailable")
        return b


def _notes(r,labels):
    c=r["collection"]
    return [dict(review_id=x["review_id"],quote=next(p["text"] for p in c["pages"] if p["url"]==x["url"]),
        classification=labels[x["alternative"]],claim="Controlled exact quote",decision_effect="Independent review required")
        for x in c["review_items"] if x["alternative"] in labels]


def evaluate():
    cases=json.loads(ORACLE.read_text())["cases"];out=[]
    for case,scenario in zip(cases,SCENARIOS,strict=True):
        q=req(case,case["w1"]);q["as_of"]=ts("09:00")
        tid=next(t["task_id"] for t in build(q)["tasks"] if t["lever"]=="permissions")
        a,b=url(case,"retry-a"),url(case,"retry-a" if scenario["shared"] else "retry-b")
        directives=[dict(task_id=tid,alternative="A",urls=[a]),dict(task_id=tid,alternative="B",urls=[b])]
        pages={a:"Controlled exact original A"}
        if b!=a:pages[b]=None if scenario["failure"]=="MISSING" else "Controlled exact original B"
        reader=FixtureReader(pages);r=start(q,[],directives,**OPTS,source_reader=reader)
        labels={"A":"SUPPORTS_CONTEXT"}
        if scenario["failure"]=="PARTIAL":labels["B"]="PARTIAL"
        first=complete(r,_notes(r,labels),recheck_by=ts("12:00"))
        q={**first["next_request"],"as_of":ts("10:00")}
        proposed=preview(q,first["waves"],directives,**OPTS)
        retry_reader=FixtureReader({b:"Controlled recovered B"})
        retry=start(q,first["waves"],directives,**OPTS,source_reader=retry_reader)
        assert retry["collection"] is not None
        # Both labels are intentionally available; repeated A constitutes extra work,
        # not a change in semantic outcome.
        completed=complete(retry,_notes(retry,{"A":"SUPPORTS_CONTEXT","B":"SUPPORTS_CONTEXT"}),recheck_by=ts("12:00"))
        task=next(t for t in completed["workbench"]["tasks"] if t["task_id"]==tid)
        got=dict(retry_reads=len(retry_reader.calls),retry_reviews=len(retry["collection"]["review_items"]),
                 retry_alternatives=sorted(x["alternative"] for x in retry["collection"]["review_items"]),
                 ready=task["route"]=="INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW")
        # Independent simple baseline uses the predeclared pending-work list;
        # no production workbench function is used to construct expectations.
        baseline=dict(retry_reads=scenario["retry_reads"],retry_reviews=1,retry_alternatives=["B"],ready=scenario["ready"])
        assert proposed["fresh_source_urls"]==retry_reader.calls
        assert completed["waves"][:1]==first["waves"] and len(completed["waves"])==2
        assert not completed["execution_authorized"] and not completed["independent_review_authenticated"]
        out.append(dict(case=case["id"],failure=scenario["failure"],shared_body=scenario["shared"],
                        baseline=baseline,workbench=got,exact=got==baseline,original_waves_retained=2))
    return dict(protocol="goal5_controlled_pending_retry_benchmark_v1",cases=out,
        baseline_reviews=sum(c["baseline"]["retry_reviews"] for c in out),
        workbench_reviews=sum(c["workbench"]["retry_reviews"] for c in out),
        baseline_fresh_reads=sum(c["baseline"]["retry_reads"] for c in out),
        workbench_fresh_reads=sum(c["workbench"]["retry_reads"] for c in out),
        matched_cases=sum(c["exact"] for c in out),actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2,sort_keys=True))
