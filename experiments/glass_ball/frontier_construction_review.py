"""Isolated real cross-model screen of explicitly supplied frontier model proposals.
Only generation is replayed; the actual existing challenger is called. No live writes.
"""
import argparse,hashlib,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import runtime

def review(model,state,sources,proposals,output):
    output.mkdir(parents=True,exist_ok=True)
    original=state.read_bytes();catalog=sources.read_bytes()
    raw=json.loads(proposals.read_bytes());source_rows=json.loads(catalog)['sources']
    if raw.get('source_ledger_sha256')!=hashlib.sha256(original).hexdigest() or raw.get('catalog_sha256')!=hashlib.sha256(catalog).hexdigest():
        raise ValueError('proposal input fingerprint changed; regenerate from actual current memory')
    if raw.get('authority')!='CURRENT_CHATGPT_ASSISTANT_ACTUAL_CONSTRUCTION_NONBLIND_COMPARISON_ONLY':
        raise ValueError('unrecognized proposal provenance')
    snapshot=output/'isolated-state.json';snapshot.write_bytes(original)
    before=runtime.state_at(snapshot)
    context,_,method,_=runtime.discovery_inputs(before,source_rows)
    if raw.get('context_ids')!=[x['id'] for x in context] or raw.get('method')!=method:
        raise ValueError('proposal context no longer matches production discovery inputs')
    args=SimpleNamespace(state=str(snapshot),model=model,local_chat_url='http://127.0.0.1:8788/v1/chat/completions',inference_timeout=180)
    ask=runtime.ask;calls=[]
    def replay_then_real_challenge(args,instruction,data,**kw):
        calls.append({'instruction':instruction,'input':data})
        if len(calls)==1:
            return {'hypotheses':raw['hypotheses']}
        return ask(args,instruction,data,**kw)
    with patch.object(runtime,'ask',replay_then_real_challenge):
        runtime.generate_hypotheses(args,source_rows)
    after=runtime.state_at(snapshot)
    assert after['claims']==before['claims'] and after['cycles']==before['cycles']
    assert state.read_bytes()==original and sources.read_bytes()==catalog
    receipt={'authority':'REAL_CROSS_MODEL_SCREEN_OF_NONBLIND_FRONTIER_PROPOSALS_NOT_COMMERCIAL_QUALIFICATION',
             'proposer':raw['proposer'],'reviewer':model,'reviewer_actual_calls':max(0,len(calls)-1),
             'ledger_sha256':raw['source_ledger_sha256'],'source_catalog_sha256':raw['catalog_sha256'],
             'result':after['discovery_batches'][-1],'commercial_qualification':False}
    (output/'frontier-review.json').write_text(json.dumps(receipt,indent=2)+'\n')
    snapshot.unlink()
    print(json.dumps(receipt,indent=2))
    return receipt

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--model',required=True);p.add_argument('--state',type=Path,required=True)
    p.add_argument('--sources',type=Path,required=True);p.add_argument('--proposals',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    review(a.model,a.state,a.sources,a.proposals,a.output)
