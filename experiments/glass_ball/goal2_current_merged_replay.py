"""Read-only actual ledger negative replay against exact G1 source modules."""
import argparse
import ast
import collections
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import qualification
import runtime
from goal2_g1_review_replay import git_blob, load
from test_candidate_review_bridge import fixture
from test_protected_plan_review_bridge import invoke

PINNED={
    'commercial_screen':'eba34152bc8b89de4d00a8dceca7784f5d00442e',
    'investigation':'8ea5e5e3c4f32af9c97ed15494dce8cb85b2fbd3',
    'ledger':'bfa43243415c17f2b521db9590de0a64b8ee5e80',
    'qualification':'6a657681cb401424fbe70f67a2f75f4db7484254',
    'reviewed_source_priority':'5e6289da29ecdabafbfb28348ebad7b837b97c44',
    'runtime':'d1211743f298ba32414542bf34c8a9d19cded40e',
    'unit_economics':'988c25b23d86aadccbd8e06de904ba47cc8d8565'}


def run(paths):
    hashes={k:git_blob(v) for k,v in paths.items()}
    assert hashes==PINNED, (hashes,PINNED)
    p=paths['ledger'];s=json.loads(p.read_bytes());book=s['investigations']
    latest={k:v[-1] for k,v in book['dossiers'].items() if v}
    models=ast.literal_eval(next(n.value for n in ast.parse(paths['runtime'].read_text()).body
        if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ESTABLISHED_MODELS' for t in n.targets)))
    q=load(paths['qualification'],'g1_exact_qualification')
    with patch.dict(sys.modules,{'commercial_screen':load(paths['commercial_screen'],'commercial_screen'),
                                  'reviewed_source_priority':load(paths['reviewed_source_priority'],'reviewed_source_priority')}):
        q.inv=load(paths['investigation'],'g1_exact_investigation')
        with patch.object(runtime,'ESTABLISHED_MODELS',models):
            packets=q.review_packets(s)
            _,packet,proposal,goal=fixture()
            with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review calls'),create=True) as gate,patch.object(qualification,'review_packets',q.review_packets):
                out=invoke(p,proposal,goal,[packet['fingerprint']+':42'],['a'*64+':43'])
                gate.assert_not_called()
    b=out['gb2_integration']
    assert not packets and b['authenticated_qualified_count']==0 and b['selected_plan'] is None and not out['execution_authorized']
    return {'authority':'ACTUAL_CURRENT_G1_MERGED_LEDGER_NEGATIVE_CONTROL_NO_NEW_QUALIFICATION',
        'source_commit':'58e7bbe7a81121a13f4133a727e4b3241e285d61','exact_git_blobs':hashes,
        'ledger_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'candidates':len(book['candidates']),
        'investigated':len(latest),'dossiers':sum(map(len,book['dossiers'].values())),'cycles':len(s['cycles']),
        'latest_stored_verdicts':dict(collections.Counter(d.get('verdict') for d in latest.values())),
        'exact_g1_review_packet_count':len(packets),'g2_authenticated_qualified_count':b['authenticated_qualified_count'],
        'g2_selected_plan':b['selected_plan'],'g2_candidate_review_status':b['candidate_review_receipts'][0]['status'],
        'g2_plan_review_status':b['plan_review_receipts'][0]['status'],'protected_review_reads':0,
        'execution_authorized':out['execution_authorized']}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for name in PINNED:cli.add_argument('--'+name.replace('_','-'),required=True,type=Path)
    print(json.dumps(run(vars(cli.parse_args())),indent=2))
