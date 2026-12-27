"""Verify and project the exact 122-path proposed delta from the prior 204-file
assembly. First reconstruct that assembly using the previous immutable release
manifests/replay. No live actions, model calls, or branch writes.
"""
import argparse,json
from pathlib import Path
from goal2_candidate_coverage_release_replay import check,sha,blob,require

HERE=Path(__file__).resolve().parent

def project(prior,owned,emit=None):
    names=('goal2_exact_release_delta_manifest.json','goal2_current_full_assembly_manifest.json',
           'goal2_candidate_coverage_release_addendum.json','goal2_semantic_original_binding_release_addendum.json')
    raw=[(HERE/n).read_bytes() for n in names]
    d,f,c,a=map(json.loads,raw)
    require(a['protocol']==c['protocol']=='gb1_exact_release_delta_addendum_v1'
        and a['prior_delta_sha256']==c['prior_delta_sha256']==sha(raw[0])
        and a['prior_full_manifest_sha256']==c['prior_full_manifest_sha256']==sha(raw[1])
        and a['prior_candidate_coverage_addendum_sha256']==sha(raw[2])
        and a['g1_base']==c['g1_base']==d['exact_g1_base']==f['g1_head'],'wrong base/addendum')
    delta={n:r['new_blob'] for n,r in d['changes'].items()}
    delta.update({n:r['new_blob'] for n,r in c['changes_to_prior_assembled_delta'].items()})
    pins=dict(f['g1'],**delta)
    check(prior,pins)
    names=set(a['changes_to_prior_assembled_delta'])
    require(names=={'acquisition_cohort.py','plan_integration.py','whole_plan_review.py','test_whole_plan_response.py',
                    'test_whole_plan_originals.py','test_whole_held_comparison.py','test_whole_semantic_original_binding.py'},'wrong changes')
    for n,r in a['changes_to_prior_assembled_delta'].items():
        require(pins.get(n)==r['prior_assembled_blob'] and blob((owned/n).read_bytes())==r['new_blob'],'wrong exact replacement: '+n)
        pins[n]=delta[n]=r['new_blob']
    require(len(pins)==a['total_minimal_source_data_files'] and len(delta)==a['total_release_paths'],'wrong file counts')
    if emit is not None:
        emit.mkdir(parents=True,exist_ok=False)
        for n in delta:(emit/n).write_bytes(((owned if n in names else prior)/n).read_bytes())
        check(emit,delta)
    return {'addendum_sha256':sha(raw[3]),'release_paths':len(delta),'source_data_files':len(pins)}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prior',type=Path,required=True);p.add_argument('--owned',type=Path,required=True)
    p.add_argument('--emit',type=Path)
    a=p.parse_args();print(json.dumps(project(a.prior,a.owned,a.emit),sort_keys=True))
