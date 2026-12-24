"""Actual local open-weight construction diagnostic, production first.
Measured CPU throughput determines token and wall-clock budgets. No hosted inference.
"""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request,urlopen
from unittest.mock import patch
import candidate_quality
import runtime

REASONING_BUDGET=1400
TIMEOUT_SECONDS=900
FINAL_BUFFER=256
LOOPBACK='http://127.0.0.1:8788/v1/chat/completions'

def local_reasoning(args,instruction,data,*,claim_array=False,single_object_array=False,max_tokens=320):
    if args.local_chat_url!=LOOPBACK:raise ValueError('only pinned loopback inference is allowed')
    supported=os.environ.get("GB2_REASONING_BUDGET_SUPPORTED","1")=="1"
    token_budget=(REASONING_BUDGET if supported else 2600)+max_tokens+FINAL_BUFFER
    body={'model':args.model,'messages':[{'role':'system','content':instruction},{'role':'user','content':json.dumps(data,ensure_ascii=False)}],
          'temperature':0,'max_tokens':token_budget,'reasoning_effort':'high',
          'chat_template_kwargs':{'reasoning_effort':'high'}}
    print(json.dumps({'local_call_start':True,'model':args.model,'total_token_budget':token_budget,'reasoning_budget':REASONING_BUDGET if supported else None,'timeout_seconds':TIMEOUT_SECONDS}),flush=True)
    started=time.monotonic()
    request=Request(LOOPBACK,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urlopen(request,timeout=TIMEOUT_SECONDS) as response:
        if response.geturl()!=LOOPBACK:raise ValueError('unexpected inference redirect')
        result=json.load(response)
    if result.get('model')!=args.model:raise ValueError('unexpected local model identity')
    choice=result['choices'][0]
    print(json.dumps({'local_call_finished':True,'finish_reason':choice.get('finish_reason'),'elapsed_seconds':round(time.monotonic()-started,2),'usage':result.get('usage',{})}),flush=True)
    if choice.get('finish_reason')=='length':raise ValueError('local reasoning output truncated')
    # Only completed final model output is retained, never reasoning traces.
    parsed=runtime.parse_output(choice['message']['content'],claim_array=claim_array,single_object_array=single_object_array)
    print(json.dumps({'actual_final_output':parsed}),flush=True)
    return parsed

def compare_production_first(model,state,sources,output,infer=local_reasoning):
    output.mkdir(parents=True,exist_ok=True)
    original=state.read_bytes();catalog=sources.read_bytes()
    snapshot=output/'isolated-state.json';snapshot.write_bytes(original)
    args=SimpleNamespace(state=str(snapshot),model=model,local_chat_url=LOOPBACK,inference_timeout=TIMEOUT_SECONDS)
    receipt={'model':model,'ledger_sha256':hashlib.sha256(original).hexdigest(),
             'source_catalog_sha256':hashlib.sha256(catalog).hexdigest(),
             'authority':'LOCAL_MODEL_COMPARISON_DIAGNOSTIC_ONLY','commercial_qualification':False,
             'production_first':True,'reasoning_budget':REASONING_BUDGET if os.environ.get('GB2_REASONING_BUDGET_SUPPORTED','1')=='1' else None,'timeout_seconds':TIMEOUT_SECONDS}
    def save():
        (output/'comparison.json').write_text(json.dumps(receipt,indent=2)+'\n')
    def checkpoint(row):
        receipt['open']=row;save()
    save()
    # Exact existing production generation and screening gates, on a copy only.
    before=runtime.state_at(snapshot)
    with patch.object(runtime,'ask',infer):
        runtime.generate_hypotheses(args,json.loads(catalog)['sources'])
    after=runtime.state_at(snapshot)
    assert after['claims']==before['claims'] and after['cycles']==before['cycles']
    assert state.read_bytes()==original and sources.read_bytes()==catalog
    receipt['production_path']=after['discovery_batches'][-1]
    save()
    print(json.dumps({'production_path_actual':receipt['production_path']}),flush=True)
    # A direct held-out diagnostic is sufficient for initial model selection.
    # Do not spend two additional model calls testing decomposition before the
    # actual production result can be scored.
    receipt['open']=candidate_quality.run_open(args,infer,checkpoint=checkpoint,direct_only=True)
    receipt['selection_authority']='INDEPENDENT_SEMANTIC_REVIEW_AND_REPEATABLE_LIVE_PROOF_REQUIRED'
    save()
    print(json.dumps(receipt,indent=2),flush=True)
    return receipt

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--model',required=True);p.add_argument('--state',type=Path,required=True)
    p.add_argument('--sources',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    compare_production_first(a.model,a.state,a.sources,a.output)
