"""Replay all transaction-specific previous-model calls against exact owner preview pair.

No model call, source retrieval, admission or qualification. Run from preview's
glass_ball directory so unchanged dependencies resolve from the exact preview.
"""
import copy, hashlib, importlib.util, json, sys
from pathlib import Path

CAPTURE="0b1b6a6545664f92fe72ab0798c5d5ca59b74f201680e6f428b90ffecaf7048c"

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def sha(blob):
    return hashlib.sha1(b"blob "+str(len(blob)).encode()+b"\0"+blob).hexdigest()

def main(calls,before,after):
    calls=Path(calls);raw=calls.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==CAPTURE
    before,after=Path(before),Path(after)
    assert sha(before.read_bytes())=="72a460fc25a2605e53a7f46940365cca4ddb0a5a"
    modules=[load("preview_before",before),load("preview_after",after)]
    changed=[];unchanged=[];count=0
    def outcome(mod,m,held):
        try: return {"result":mod.compute(copy.deepcopy(m),copy.deepcopy(held))}
        except (ValueError,TypeError,KeyError,AttributeError,SyntaxError) as e:return {"error":type(e).__name__+": "+str(e)}
    for i,line in enumerate(raw.splitlines(),1):
        row=json.loads(line);packet=row.get("input") or {}
        if not isinstance(packet,dict) or not packet.get("previous_model") or packet.get("economic_profile")!="transaction_specific":continue
        count+=1;m=packet["previous_model"]
        held={}
        for field in ("new_findings","retained_cited_findings","other_retained_evidence"):
            for f in packet.get(field,[]):
                if isinstance(f,dict) and f.get("id"):held[f["id"]]=f
        held=list(held.values())
        old,new=[outcome(mod,m,held) for mod in modules]
        if old==new:
            unchanged.append(i);continue
        cov=[mod.uncovered_general(copy.deepcopy(m),copy.deepcopy(held)) for mod in modules]
        startup=[mod.startup_of(copy.deepcopy(m),copy.deepcopy(held),None) for mod in modules]
        assert cov[0]==cov[1] and startup[0]==startup[1]
        assert "error" in old and "result" in new
        assert new["result"].get("middle") is None and new["result"]["worst"] is None
        changed.append({"call":i,"seconds":row["seconds"],"old":old,"new":new,
                        "coverage_unchanged":cov[0],"startup_unchanged":startup[0],
                        "source_held_count":len(held)})
    assert count==36 and [r["call"] for r in changed]==[41,46]
    return {"owner_preview":"ef6ba7e399f58518c4ed8d2e256ebfdde55c6229",
            "before_investigation_blob":sha(before.read_bytes()),"after_investigation_blob":sha(after.read_bytes()),
            "run":51836815409,"calls_sha256":CAPTURE,"count":count,"unchanged_calls":unchanged,
            "changed":changed,"candidate_avoidable_role_only_call_seconds":29.01,
            "boundary":"Exact arithmetic replay on owner preview. Not live saved time, bill, evidence admission, or qualification. Both actual cases retain unresolved commercial inputs."}
if __name__=="__main__":print(json.dumps(main(*sys.argv[1:]),indent=2,sort_keys=True))
