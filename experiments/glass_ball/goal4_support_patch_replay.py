"""Paired exact captured patch replay, not a model rerun or market qualification."""
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod


def digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def filehash(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def outcome(mod, previous, delta):
    try:return ('merged',mod.apply_model_patch(previous,delta))
    except (ValueError,TypeError,KeyError,AttributeError) as e:return ('refused',str(e))


def run(calls_path,run_original_path,foreground_original_path,projection_path):
    paths=list(map(Path,(calls_path,run_original_path,foreground_original_path,projection_path)))
    calls_path,run_original_path,foreground_original_path,projection_path=paths
    sys.path.insert(0,str(projection_path.resolve().parent))
    live=load('recorded_run',run_original_path)
    old=load('current_foreground',foreground_original_path)
    new=load('projected_foreground',projection_path)
    calls=[json.loads(v) for v in calls_path.read_text().splitlines()]
    patches=[]; diagnostic_hits=[]; malformed_typed=[]; counts={}
    for no,c in enumerate(calls,1):
        q=c['input']
        if 'previous_model' not in q:continue
        delta=json.loads(c['content'])
        before=copy.deepcopy((q['previous_model'],delta))
        a,b=outcome(old,*before),outcome(new,*before)
        assert a==b,(no,a,b)
        assert before==(q['previous_model'],delta)
        counts[a[0]]=counts.get(a[0],0)+1
        patches.append(no)
        diagnostic=new.rejected_support_diagnostic(delta)
        support=delta.get('support_updates',{}) if isinstance(delta,dict) else {}
        if isinstance(support,dict):
            malformed_typed.extend([{'call':no,'key':k} for k,v in support.items()
                                    if k in new.TOPICS and not isinstance(v,dict)])
        if diagnostic is None:continue
        assert outcome(live,*before)==('refused','support_updates contains an unknown category'),no
        assert a==('refused','support_updates contains an unknown category'),no
        assert diagnostic['rejected_delta']==delta and diagnostic['rejected_delta_sha256']==digest(delta)
        assert 'rejected_support_diagnostic' not in q
        retries=[(i+1,row) for i,row in enumerate(calls) if i+1>no and
                 row['input'].get('business')==q['business'] and
                 row['input'].get('validation_error')=='support_updates contains an unknown category']
        retry=next(iter(retries),None)
        item={'call':no,'candidate_frame_sha256':digest(q['business']),'prior_model_sha256':digest(q['previous_model']),
              'rejected_delta_sha256':diagnostic['rejected_delta_sha256'],
              'invalid_support_keys':diagnostic['invalid_support_keys'],
              'invalid_support_rows':diagnostic['invalid_support_rows'],
              'input_status_before_after':'REFUSED_UNCHANGED','retry_call':None,
              'actual_retry_seconds':None,'exact_rejected_support_value':support}
        if retry:
            idx,r=retry; data=r['input']
            assert 'rejected_support_diagnostic' not in data and 'rejected_patch_diagnostic' not in data
            item.update(retry_call=idx,actual_retry_seconds=r['seconds'],
                        actual_retry_type='patch' if 'previous_model' in data else 'full_reconstruction',
                        actual_retry_has_previous_model='previous_model' in data,
                        actual_retry_has_earlier_model='your_earlier_model' in data,
                        projected_routing_retains_exact_rejected_delta=True)
        diagnostic_hits.append(item)
    assert len(patches)==87
    assert [x['call'] for x in diagnostic_hits]==[54,161,163]
    assert [x['retry_call'] for x in diagnostic_hits]==[77,None,185]
    assert malformed_typed==[{'call':54,'key':'acquisition'},{'call':77,'key':'acquisition'},{'call':159,'key':'cash_timing'}],malformed_typed
    # Verify the actual full model reconstruction lacks the specific earlier note, not claim
    # the counterfactual model would reason correctly just because the input is richer.
    lost=calls[162]['content']; retry=calls[184]['content']
    assert 'reliable network of multiple qualified' in lost and 'reliable network of multiple qualified' not in retry
    return {'authority':'CAPTURED_PATCH_REPLAY_NOT_MARKET_OR_LIVE_SAVINGS','calls_sha256':filehash(calls_path),
            'run_source_sha256':filehash(run_original_path),'foreground_before_sha256':filehash(foreground_original_path),
            'foreground_projection_sha256':filehash(projection_path),'paired_patch_outputs':len(patches),
            'identical_original_and_projected_merge_outcomes':counts,'actual_unknown_category_cases':diagnostic_hits,
            'known_gate_nonobject_values_observed':malformed_typed,
            'recorded_followup_aggregate_seconds':round(sum(x['actual_retry_seconds'] or 0 for x in diagnostic_hits),2),
            'actual_reconstruction_185_lacked_original_supplier_note':True,
            'counterfactual_model_output_replayed':False,'actual_live_seconds_saved':None,'qualified_candidates':0}


if __name__=='__main__':print(json.dumps(run(*sys.argv[1:]),sort_keys=True,indent=2))
