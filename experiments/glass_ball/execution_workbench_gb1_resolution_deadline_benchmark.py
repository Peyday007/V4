"""Four scope variants of two existing synthetic protected resolution fixtures.
Competent manual baseline uses exact original captured data and manually
separates cutoff and notes. No actual source/provider, protected review,
financial or commercial outcome claim.
"""
from datetime import datetime,timezone
import json
from statistics import median
from time import process_time_ns
from unittest.mock import patch
import execution_workbench_sources as sources
from execution_workbench_gb1_resolution import start_resolution_checks
from execution_workbench_archive import pack
from execution_workbench_cache import collect_reusing
from execution_workbench_retention import merge_context
from execution_intelligence import _fingerprint
from test_execution_workbench_gb1_resolution_deadlines import fixture,finish,side,index,SHORT,LONG,OPTIONS
from test_execution_workbench_sources import A,B,Reader
from test_execution_workbench_round import notes

CASES=(("complete_declarations_unresolved",("local:price","local:fee_rate","local:buyer")),
       ("complete_declarations_unresolved",("source:acquisition","source:fulfillment","source:payment")),
       ("shared_counter_and_support",("local:buyer","local:fee_rate","source:price")),
       ("shared_counter_and_support",("source:acquisition","source:obligations","source:payment")))
class FixtureClock(datetime):
    @classmethod
    def now(cls,tz=None):return datetime(2026,12,25,23,0,tzinfo=timezone.utc)

def assoc(i):return i["task_id"],i["alternative"],i["url"],i["text_sha256"]

def replay(case,ids,mode):
    t=process_time_ns();args,first,root,r,reader=fixture(case_name=case,ids=list(ids));rnd=r["round"];ns=notes(rnd)
    active=rnd["active_request"];prior=root["completed_context"]["waves"]
    if mode=="manual":
        src=Reader({B:"Fixture B"});stages=[]
        originals={assoc(i):i["review_id"] for i in rnd["collection"]["review_items"]};selected={n["review_id"]:n for n in ns}
        for url,cutoff in ((A,SHORT),(B,LONG)):
            ds=[dict(d,urls=[url]) for d in rnd["directives"] if url in d["urls"]]
            c=collect_reusing(active,ds,prior,reader=src)
            mapped=[dict(selected[originals[assoc(i)]],review_id=i["review_id"]) for i in c["review_items"]]
            stages.append(dict(request=active,directives=ds,collection=c,notes=mapped,expected_fingerprint=c["collection_fingerprint"],recheck_by=cutoff))
        assert src.reads==[B] # captured synthetic snapshot replay only
        records=[*prior,*stages];merged=merge_context(active,records)
        # Competent manually linked review associations, one row per derived wave.
        per_wave=[[n for h in merged["history"] if h["wave_fingerprint"]==_fingerprint(w) for n in h["review"]["reviewed"]] for w in stages]
    else:
        done=finish(args,r,ns,recheck_by=LONG if mode=="grouped" else SHORT,separate_deadlines=mode=="grouped")
        records=done["completed_context"]["waves"]
        archive=pack(records,rounds=[first["round"],r["round"]]);idx=index(args,archive,[side(args,root),side(args,done)])
        assert not idx["execution_authorized"] and not idx["plan_approved"] and idx["missing_lineage_wave_fingerprints"]==[]
        per_wave=[row["check_review_queue"][ids[1]]["new_reviewed_context"] for row in idx["waves"][1:]]
    assert reader.reads==[B]
    later=Reader({B:"Fixture B"});tail=start_resolution_checks(*args,origin="FIXTURE",as_of="2027-01-02T00:00:00Z",focus={},
        check_ids=list(ids),waves=records,directives=[dict(check_id=ids[2],urls=[B])],options=OPTIONS,source_reader=later)
    tailout=finish(args,tail,notes(tail["round"]),recheck_by=LONG)
    counts=dict(first_source_callbacks=len(reader.reads),later_source_callbacks=len(later.reads),
        reviewed_group_associations=sum(len(x) for x in per_wave),
        reviewed_later_associations=len(tailout["check_review_queue"][ids[2]]["new_reviewed_context"]))
    return counts,records,per_wave,tailout,(process_time_ns()-t)/1e6

def evaluate(repeats=3):
    rows=[]
    with patch.object(sources,"datetime",FixtureClock):
        for label,ids in CASES:
            times={m:[] for m in ("manual","grouped","mixed")}
            for i in range(repeats):
                results={}
                for m in (("manual","grouped","mixed") if i%2==0 else ("mixed","grouped","manual")):
                    *result,duration=replay(label,ids,m);results[m]=result;times[m].append(duration)
                assert results["manual"]==results["grouped"]
                for m in results:
                    assert results[m][0]==dict(first_source_callbacks=1,later_source_callbacks=int(m=="mixed"),
                        reviewed_group_associations=2,reviewed_later_associations=1)
            rows.append(dict(case_variant=label,selected_checks=ids,manual=results["manual"][0],grouped=results["grouped"][0],
                previous_mixed=results["mixed"][0],exact_manual_waves_per_wave_review_and_later_completion=True,
                local_median_cpu_ms={m:median(t) for m,t in times.items()}))
    return dict(protocol="goal5_resolution_deadline_variants_fixture_v1",repeats=repeats,results=rows,
                distinct_independent_mechanisms=False,local_cpu_scope="manual per-wave review links vs automated full scoped index",
                actual_provider_calls=0,actual_human_minutes=None,actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
