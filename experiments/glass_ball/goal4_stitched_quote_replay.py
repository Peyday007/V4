"""Reproduce actual captured quote-stitch retries without fetching or inference.

The input is the recorded model-readable excerpt, not a new/full source body.
Only literal advisory text changes; replay the identical historical answers.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import sys
from goal4_tier_proxy_replay import load

def replay(root,before,after):
    path=root/'calls.jsonl'
    counts=collections.Counter()
    routes=[]; firsts={}
    for i,line in enumerate(path.read_bytes().splitlines(),1):
        row=json.loads(line)
        data=row['input']
        if not isinstance(data,dict) or 'page' not in data or 'Read one page for the needs' not in row['instruction']:
            continue
        counts['actual_read_attempts']+=1
        page=data['page'];body=page['text']
        try:
            findings=json.loads(row['content'])['findings']
            if not isinstance(findings,list):raise ValueError('not findings')
        except (TypeError,ValueError,KeyError):
            counts['malformed']+=1;continue
        old=before.admit(findings,page,body);new=after.admit(findings,page,body)
        assert old==new,(i,old,new)
        counts['unchanged_admission_attempts']+=1
        counts['original_admitted_findings']+=len(old[0])
        identity=json.dumps({k:v for k,v in data.items() if k!='refused_quotes'},sort_keys=True)
        if data.get('refused_quotes'):
            counts['explicit_quote_retries']+=1
            assert identity in firsts, 'no exact matching initial packet'
            j,initial,initial_admission=firsts[identity]
            class Source:
                def read(self,p,parse):return body
            outputs=[]
            for module in (before,after):
                captured=[]
                answers=iter([json.loads(initial['content']),json.loads(row['content'])])
                def ask(step,instruction,packet,tokens):
                    captured.append((instruction,packet,tokens));return next(answers)
                result=module.read_page(ask,Source(),None,page,data['business'],data['needs'])
                outputs.append((result,captured))
            assert outputs[0][0]==outputs[1][0],(i,'changed identical-response result')
            assert len(outputs[0][1])==len(outputs[1][1])==2,(i,'new or missing call')
            b,a=outputs[0][1][1],outputs[1][1][1]
            assert b[1]['refused_quotes']==data['refused_quotes'],(i,'historical refusal mismatch')
            assert b[1]['page']==data['page'] and b[1]['needs']==data['needs'] and b[1]['business']==data['business'],(i,'historical retry packet mismatch')
            if b!=a:
                hints=a[1]['literal_repair_spans']
                assert all(span in after.flat(body) for hint in hints for span in hint['spans'])
                assert initial_admission[0]==[] and old[0]==[]
                routes.append({'initial_line':j,'retry_line':i,'initial_seconds':initial['seconds'],
                               'retry_seconds':row['seconds'],'literal_spans':hints,
                               'initial_admitted':len(initial_admission[0]),'retry_admitted':len(old[0]),
                               'unchanged_historical_response_outcome':True,
                               'added_packet_bytes':len(json.dumps(a[1],ensure_ascii=False).encode())-len(json.dumps(b[1],ensure_ascii=False).encode())})
                counts['changed_retry_packets']+=1
        else:
            firsts[identity]=(i,row,old)
    return {'calls_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'counts':dict(counts),'changed_retry_packets':routes,
            'authority':'EXACT CAPTURED EXCERPT AND HISTORICAL MODEL OUTPUTS ONLY; NO NEW FINDING, LIVE TIME SAVING OR QUALIFICATION PROVEN'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--projected',type=Path,required=True);p.add_argument('captures',type=Path,nargs='+')
    a=p.parse_args();sys.path.insert(0,str(a.baseline.parent.resolve()))
    b=load(a.baseline,'old');n=load(a.projected,'new')
    print(json.dumps([replay(c,b,n) for c in a.captures],indent=2))
