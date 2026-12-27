"""Held-out bounded query allocation on explicit synthetic decision scopes.

Reference is exhaustive enumeration of supplied phrase groups, scored by
distinct task coverage then alternative depth within each priority tier.
No real sources, search transport, or commercial evidence.
"""
from itertools import combinations
from pathlib import Path
import json
from statistics import median
from time import perf_counter_ns, process_time_ns
from execution_workbench import build
from execution_workbench_queries import plan,search,route_bounded_coverage

CASES=(
    ("Fixture maintenance membership","Maintenance team","Repair access",("permissions","payment","fulfillment","trust","buyer","price")),
    ("Fixture stock exchange","Fabricators","Material coordination",("fulfillment","price","permissions","onboarding","buyer","payment")),
    ("Fixture reporting service","Office team","Recurring reports",("permissions","tooling","trust","price","payment","buyer")),
    ("Fixture inspection coordination","Inspection team","Scheduling","buyer competitors permissions fulfillment payment trust".split()),
)
TIERS=("BLOCKING","MATERIAL","LATER")
def fixture(case,priority="BLOCKING"):
    business,buyer,offer,levers=case
    q=dict(origin="FIXTURE",as_of="2026-12-25T18:00:00Z",focus={},findings=[],
           scope=dict(plan_id=business,business=business,buyer=buyer,offer=offer,geography="Fixture",
                      channel="Fixture",fulfillment="Fixture",payment="Fixture",objective="Controlled exact task coverage"))
    # A reaches four questions; B and C together reach all six. Extra
    # alternative D is preserved as a deliberately deferred unknown.
    alternatives=[["A1","B1"],["A1","B1"],["A1","C1"],["A1","C1"],["B1","D1"],["C1","D1"]]
    q["supplemental"]=[dict(key=f"check_{i}",lever=lever,priority=priority,depends_on=[],
         question=f"Verify terms for distinct fixture requirement {i}",alternatives=alts,
         decision=f"Retain alternative-specific unknown {i}",evidence_needed="Exact primary terms")
         for i,(lever,alts) in enumerate(zip(levers,alternatives))]
    tasks=build(q)["next_tasks"]
    scope=q["scope"]["business"]
    anchors=[dict(task_id=t["task_id"],alternative=a,scope_anchor=scope,alternative_anchor=a,intent="Verify terms")
             for t in tasks if t.get("key","").startswith("check_") for a in t["alternatives"] if a!="D1"]
    skip=[dict(task_id=t["task_id"],alternative=a) for t in tasks
          for a in t["alternatives"] or [None] if not t.get("key","").startswith("check_") or a=="D1"]
    return q,anchors,skip

def score(groups,priorities):
    by_tier=[set() for _ in TIERS];depth=[0]*3
    for group in groups:
        for a in group["associations"]:
            tier=TIERS.index(priorities[a["task_id"]])
            by_tier[tier].add(a["task_id"]);depth[tier]+=1
    return tuple(v for i in range(3) for v in (len(by_tier[i]),depth[i]))

class Transport:
    def __init__(self):self.calls=[]
    def search(self,item):
        self.calls.append(item["phrase"])
        return [dict(kind="web",url="https://fixture.example/"+item["phrase"].split()[-3])]

def evaluate(repeats=3):
    cases=[]
    for case in CASES:
        q,anchors,skip=fixture(case)
        tasks=build(q)["next_tasks"]
        all_pairs={(t["task_id"],a) for t in tasks for a in t["alternatives"] or [None]}
        priorities={t["task_id"]:t.get("priority","MATERIAL") for t in tasks}
        full=plan(q,max_queries=36,anchors=anchors,skip_associations=skip)
        options=list(combinations(full["queries"],2))
        expected=max(score(group,priorities) for group in options)
        arms=("PRIORITY_TASK_COVERAGE","BOUNDED_PRIORITY_TASK_COVERAGE")
        samples={a:[] for a in arms};rows={}
        for i in range(repeats):
            for arm in arms if i%2==0 else arms[::-1]:
                start=perf_counter_ns();cpu=process_time_ns()
                packet=plan(q,max_queries=2,anchors=anchors,skip_associations=skip,query_policy=arm)
                reader=Transport();receipt=search(q,packet,reader=reader)
                routed=route_bounded_coverage(q,packet,receipt,max_urls_per_association=1,max_unique_urls=2)
                samples[arm].append((process_time_ns()-cpu,perf_counter_ns()-start))
                chosen={(a["task_id"],a["alternative"]) for p in packet["queries"] for a in p["associations"]}
                deferred={(a["task_id"],a["alternative"]) for a in packet["deferred_associations"]}
                assert not chosen&deferred and chosen|deferred==all_pairs
                assert {(d["task_id"],d["alternative"]) for d in routed["directives"]}==chosen
                assert not packet["execution_authorized"] and not routed["execution_authorized"]
                rows[arm]=dict(score=score(packet["queries"],priorities),distinct_tasks=len({t for t,_ in chosen}),
                    queries=len(reader.calls),associations=len(chosen),deferred=len(deferred),all_associations=len(all_pairs),
                    covered_matches_reference=score(packet["queries"],priorities)==expected)
        for arm in arms:
            rows[arm].update(median_cpu_ns=int(median(x[0] for x in samples[arm])),
                             median_elapsed_ns=int(median(x[1] for x in samples[arm])))
        cases.append(dict(fixture=case[0],reference_score=expected,reference_subsets=len(options),arms=rows))
    return dict(protocol="goal5_bounded_query_coverage_fixture_v1",cases=cases,repeats=repeats,
        external_calls=0,actual_superiority_proven=False,execution_authorized=False,
        limitation="Offline exact transport allocation; distinct task coverage is not semantic accuracy, commercial proof, or actual human time.")

if __name__=="__main__": print(json.dumps(evaluate(),indent=2,sort_keys=True))
