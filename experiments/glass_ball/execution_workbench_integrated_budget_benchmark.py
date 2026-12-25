"""Integrated synthetic query/read allocation with a competent explicit reference."""
import json
from statistics import median
from time import process_time_ns
from execution_workbench import build
from execution_workbench_queries import plan,search
from execution_workbench_round import ResearchRoundSession
from execution_workbench_sources import collect,review

SHARED="https://fixture.example/common"
class Transport:
    def __init__(self):self.searches=[];self.reads=[]
    def search(self,item):
        self.searches.append(item["phrase"])
        return [{"kind":"web","url":f"https://fixture.example/individual-{len(self.searches)}"},{"kind":"web","url":SHARED}]
    def read(self,item,parse):
        self.reads.append(item["url"])
        return "Synthetic supplied page; relevance independently unreviewed."

def evaluate(repeats=7):
    cases=[]
    for business,buyer,offer in [
        ("Fixture repair membership","Maintenance buyers","Repair access"),
        ("Fixture material exchange","Fabricators","Matched stock"),
        ("Fixture administrative service","Office teams","Document preparation"),
        ("Fixture inspection coordination","Inspection teams","Coordination")]:
        req=dict(origin="FIXTURE",as_of="2026-12-25T18:00:00Z",findings=[],
            scope=dict(plan_id=business,business=business,buyer=buyer,offer=offer,geography="Fixture geography",
                channel="Fixture channel",fulfillment="Fixture fulfillment",payment="Fixture payment",objective="Fixture comparison only"),
            focus=dict(buyer=dict(question="Compare buyer requirements",alternatives=["Buyer A","Buyer B","Buyer C"],decision="Select exact buyer scope")))
        task_count=len(build(req)["tasks"])
        names=("ordered","priority","explicit_reference");times={k:[] for k in names};last={}
        for i in range(repeats):
            for name in names[i%3:]+names[:i%3]:
                t=process_time_ns();reader=Transport()
                if name=="explicit_reference":
                    # Competent explicit task selection and exact shared URL intersection.
                    full=plan(req,max_queries=36)
                    reference_queries=[next(q for q in full["queries"] if q["associations"][0]["lever"]==lever) for lever in ("buyer","competitors")]
                    hits=[{h["url"] for h in reader.search(q)} for q in reference_queries]
                    shared=sorted(set.intersection(*hits))[0]
                    directives=[dict(task_id=q["associations"][0]["task_id"],alternative=q["associations"][0]["alternative"],urls=[shared]) for q in reference_queries]
                    c=collect(req,directives,reader=reader)
                else:
                    opts=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[])
                    if name=="priority":opts.update(query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE")
                    session=ResearchRoundSession(req,[],[],**opts);pre=session.preview()
                    receipt=search(req,pre["query_plan"],reader=reader)
                    session.attach_search_result(receipt);after=session.preview()
                    assert len(after["task_worksheet"])==task_count
                    round_=session.collect(source_reader=reader);directives=round_["directives"];c=round_["collection"]
                notes=review(req,directives,c,[],expected_fingerprint=c["collection_fingerprint"])
                times[name].append(process_time_ns()-t)
                assert len(reader.searches)==2 and len(reader.reads)==1 and not notes["execution_authorized"]
                assert len(notes["unreviewed"])==len(directives)
                last[name]=dict(search_calls=len(reader.searches),fresh_reads=len(reader.reads),
                    distinct_tasks=len({d["task_id"] for d in directives}),unreviewed_associations=len(notes["unreviewed"]),all_task_routes=task_count)
        for name in names:last[name]["median_cpu_ns"]=int(median(times[name]))
        assert last["priority"]["distinct_tasks"]==last["explicit_reference"]["distinct_tasks"]==2 and last["ordered"]["distinct_tasks"]==1
        cases.append(dict(fixture=business,arms=last))
    return dict(protocol="goal5_synthetic_integrated_budget_benchmark_v1",origin="FIXTURE",repeats=repeats,cases=cases,
        aggregate={name:{k:sum(c["arms"][name][k] for c in cases) for k in ("search_calls","fresh_reads","distinct_tasks","unreviewed_associations","all_task_routes")} for name in names},
        real_world_improvement_proven=False,external_provider_calls=0,execution_authorized=False,
        limitation="Controlled transport and task coverage only; no semantic/sales evidence, human time, or demonstrated superiority over competent reference.")

if __name__=="__main__":print(json.dumps(evaluate(),indent=2,sort_keys=True))
