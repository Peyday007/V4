"""Actual local open-weight construction diagnostic. No hosted model requests.
Use the identical comparison inputs, preserving inference errors and final outputs.
"""
import argparse
import json
from pathlib import Path
from urllib.request import Request,urlopen
from unittest.mock import patch
import runtime
from compare_construction import compare

def local_reasoning(args,instruction,data,*,claim_array=False,single_object_array=False,max_tokens=320):
    endpoint='http://127.0.0.1:8788/v1/chat/completions'
    if args.local_chat_url!=endpoint:raise ValueError('only pinned loopback inference is allowed')
    body={'model':args.model,'messages':[{'role':'system','content':instruction},{'role':'user','content':json.dumps(data,ensure_ascii=False)}],
          'temperature':0,'max_tokens':max(3000,max_tokens+2100),'reasoning_effort':'high',
          'chat_template_kwargs':{'reasoning_effort':'high'}}
    request=Request(endpoint,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urlopen(request,timeout=420) as response:
        if response.geturl()!=endpoint:raise ValueError('unexpected inference redirect')
        result=json.load(response)
    if result.get('model')!=args.model:raise ValueError('unexpected local model identity')
    choice=result['choices'][0]
    if choice.get('finish_reason')=='length':raise ValueError('local reasoning output truncated')
    # Only final model content is parsed and retained, not reasoning traces.
    return runtime.parse_output(choice['message']['content'],claim_array=claim_array,single_object_array=single_object_array)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--model',required=True);p.add_argument('--state',type=Path,required=True)
    p.add_argument('--sources',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    with patch.object(runtime,'ask',local_reasoning):
        compare(a.model,a.state,a.sources,a.output,infer=local_reasoning)
