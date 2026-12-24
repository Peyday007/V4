"""Actual local open-weight construction diagnostic, production first.
Measured CPU throughput determines token and wall-clock budgets. No hosted inference.
"""
import argparse
import hashlib
import json
import math
import os
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request,urlopen
from urllib.error import URLError
from unittest.mock import patch
import candidate_quality
import inference_timing
import runtime

REASONING_BUDGET=2400
TIMEOUT_SECONDS=900
FINAL_BUFFER=256
LOOPBACK='http://127.0.0.1:8788/v1/chat/completions'

def _post_local(path,body,timeout):
    endpoint='http://127.0.0.1:8788'+path
    request=Request(endpoint,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urlopen(request,timeout=timeout) as response:
        if response.geturl()!=endpoint:raise ValueError('unexpected inference redirect')
        return json.load(response)

def _remaining_time():
    raw=os.environ.get('GB2_LOCAL_DEADLINE_EPOCH')
    return float(raw)-time.time() if raw else None

def _prompt_token_count(body):
    try:
        formatted=_post_local('/apply-template',{'messages':body['messages'],'chat_template_kwargs':body['chat_template_kwargs']},15)['prompt']
        tokens=_post_local('/tokenize',{'content':formatted,'add_special':True},15)['tokens']
        if not isinstance(tokens,list) or not tokens:raise ValueError('invalid tokenization')
        return len(tokens),True
    except (ValueError,KeyError,TypeError,OSError):
        # Mark unavailable exact counts. Conservative estimate + measured
        # 1903-token production floor; do not claim exact context validation.
        print(json.dumps({'token_count':'ESTIMATED_FALLBACK'}),flush=True)
        return max(1903,math.ceil(len(json.dumps(body['messages'],ensure_ascii=False).encode())/2)+256),False

def _new_progress(path,offset):
    if not path:return None
    try:
        with Path(path).open('rb') as f:
            f.seek(offset)
            return inference_timing.last_generation_rate(f.read().decode('utf8','replace'))
    except OSError:
        return None

def local_reasoning(args,instruction,data,*,claim_array=False,single_object_array=False,max_tokens=320):
    if args.local_chat_url!=LOOPBACK:raise ValueError('only pinned loopback inference is allowed')
    supported=os.environ.get("GB2_REASONING_BUDGET_SUPPORTED","1")=="1"
    token_budget=(REASONING_BUDGET if supported else 2600)+max_tokens+FINAL_BUFFER
    body={'model':args.model,'messages':[{'role':'system','content':instruction},{'role':'user','content':json.dumps(data,ensure_ascii=False)}],
          'temperature':0,'max_tokens':token_budget,'reasoning_effort':'medium',
          'chat_template_kwargs':{'reasoning_effort':'medium'}}
    count,exact=_prompt_token_count(body)
    plan=inference_timing.plan(count,token_budget,remaining_seconds=_remaining_time(),exact=exact)
    log_path=os.environ.get('GB2_LOCAL_SERVER_LOG')
    started=time.monotonic()
    for attempt in range(2):
        print(json.dumps({'local_call_start':True,'attempt':attempt+1,'model':args.model,'reasoning_budget':REASONING_BUDGET if supported else None,**plan}),flush=True)
        offset=Path(log_path).stat().st_size if log_path and Path(log_path).is_file() else 0
        try:
            result=_post_local('/v1/chat/completions',body,plan['timeout_seconds'])
            break
        except (TimeoutError,URLError) as e:
            if not isinstance(e,TimeoutError) and not isinstance(getattr(e,'reason',None),TimeoutError):raise
            if attempt:raise
            progress=_new_progress(log_path,offset)
            fixed=inference_timing.recovery_plan(plan,progress,remaining_seconds=_remaining_time())
            print(json.dumps({'local_timeout':True,'actual_generation_progress':progress,'recovery':fixed}),flush=True)
            if fixed is None:raise
            plan=fixed
    if result.get('model')!=args.model:raise ValueError('unexpected local model identity')
    choice=result['choices'][0]
    print(json.dumps({'local_call_finished':True,'finish_reason':choice.get('finish_reason'),'elapsed_seconds':round(time.monotonic()-started,2),'usage':result.get('usage',{})}),flush=True)
    if choice.get('finish_reason')=='length':raise ValueError('local reasoning output truncated')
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
             'production_first':True,'reasoning_budget':REASONING_BUDGET if os.environ.get('GB2_REASONING_BUDGET_SUPPORTED','1')=='1' else None,'deadline_policy':'MEASURED_THROUGHPUT_TOKEN_BUDGET_AND_ONE_IF_MEASURED_SLOWDOWN_RETRY','minimum_timeout_seconds':TIMEOUT_SECONDS}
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
