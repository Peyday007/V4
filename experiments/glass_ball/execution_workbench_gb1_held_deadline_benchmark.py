"""Exact G2 held-work replay: four owner-generated variants, not four independent mechanisms.
Manual baseline uses same byte-bound contract and manually separates immutable
source snapshots and original review notes. Strictly synthetic, no owner
receipt access, real opportunity, vendor contact or action.
"""
from datetime import datetime,timezone
from statistics import median
from time import process_time_ns
from unittest.mock import patch
import json
import execution_workbench_sources as sources
from execution_workbench_cache import collect_reusing
from execution_workbench_gb1_held_work import start_held_work
from execution_workbench_retention import merge_context
from execution_intelligence import _fingerprint
from test_execution_workbench_gb1_held_deadlines import fixture,finish,IDS,OPTIONS,SHORT,LONG
from test_execution_workbench_sources import A,B,Reader
from test_execution_workbench_round import notes

class FixtureClock(datetime):
    @classmethod
    def now(cls,tz=None):return datetime(2026,12,26,22,0,tzinfo=timezone.utc)

def assoc(i):return i["task_id"],i["alternative"],i["url"],i["text_sha256"]

def replay(label,mode):
    t=process_time_ns();args,root,r,reader=fixture(label);rnd=r["round"];ns=notes(rnd)
    active=rnd["active_request"]
    if mode=="manual":
        source=Reader({B:"Fixture B"});prior=root["waves"];stages=[]
        originals={assoc(i):i["review_id"] for i in rnd["collection"]["review_items"]}
        selected={n["review_id"]:n for n in ns}
        for url,deadline in ((A,SHORT),(B,LONG)):
            ds=[dict(d,urls=[url]) for d in rnd["directives"] if url in d["urls"]]
            c=collect_reusing(active,ds,prior,reader=source)
            remapped=[dict(selected[originals[assoc(i)]],review_id=i["review_id"]) for i in c["review_items"]]
            stages.append(dict(request=active,directives=ds,collection=c,notes=remapped,
                expected_fingerprint=c["collection_fingerprint"],recheck_by=deadline))
        assert source.reads==[B] # local captured synthetic snapshot replay only
        records=[*prior,*stages];merged=merge_context(active,records)
        allowed={row["task_id"]:cid for cid,row in r["checks"].items() if row["task_id"]}
        queue={cid:{**row,"reviewed":[],"unreviewed":[],"missing_reads":[]} for cid,row in r["prepared"]["routes"].items()}
        ids={_fingerprint(w) for w in stages}
        for h in merged["history"]:
            if h["wave_fingerprint"] not in ids:continue
            for field in ("reviewed","unreviewed","missing_reads"):
                for item in h["review"][field]:queue[allowed[item["task_id"]]][field].append(item)
    else:
        done=finish(args,r,ns,recheck_by=LONG if mode=="grouped" else SHORT,separate_deadlines=mode=="grouped")
        records=done["waves"];queue=done["context_by_check"]
        assert all(done[k] is False for k in ("execution_authorized","evidence_verified","independent_lineage_verified","review_request_created"))
    assert reader.reads==[B]
    assert queue["capture_and_payout"]["route"]=="ORIGINAL_SETTLEMENT_RECEIPTS_REQUIRED"
    later=Reader({B:"Fixture B"})
    tail=start_held_work(*args,origin="FIXTURE",as_of="2027-01-02T00:00:00Z",check_ids=IDS,waves=records,
        directives=[dict(check_id="eligible_cohort",urls=[B])],options=OPTIONS,source_reader=later)
    tailout=finish(args,tail,notes(tail["round"]),recheck_by=LONG)
    counts=dict(first_source_callbacks=len(reader.reads),later_source_callbacks=len(later.reads),
        reviewed_capacity_associations=len(queue["capacity"]["reviewed"]),
        reviewed_later_associations=len(tailout["context_by_check"]["eligible_cohort"]["reviewed"]),
        exact_original_requirement_count=len(queue))
    return counts,records,queue,tailout,(process_time_ns()-t)/1e6

def evaluate(repeats=3):
    rows=[]
    with patch.object(sources,"datetime",FixtureClock):
        for label in ("scoped","no_references","changed_objective","changed_event"):
            times={m:[] for m in ("manual","grouped","mixed")}
            for i in range(repeats):
                results={}
                for m in (("manual","grouped","mixed") if i%2==0 else ("mixed","grouped","manual")):
                    *result,duration=replay(label,m);results[m]=result;times[m].append(duration)
                assert results["manual"]==results["grouped"]
                for m in results:
                    assert results[m][0]==dict(first_source_callbacks=1,later_source_callbacks=int(m=="mixed"),
                        reviewed_capacity_associations=2,reviewed_later_associations=1,exact_original_requirement_count=10)
            rows.append(dict(case_variant=label,manual=results["manual"][0],grouped=results["grouped"][0],previous_mixed=results["mixed"][0],
                    exact_manual_held_check_queue_waves_and_later_completion=True,
                    local_median_cpu_ms={m:median(t) for m,t in times.items()}))
    return dict(protocol="goal5_held_work_deadline_variants_fixture_v1",repeats=repeats,results=rows,
                distinct_independent_mechanisms=False,actual_provider_calls=0,actual_human_minutes=None,
                actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
