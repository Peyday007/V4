"""Replay actual captured page outputs on exact G1 base and projected sources.

No source access or model calls. Captured excerpts are not full remote pages.
Usage: python goal4_warranty_word_replay.py calls.jsonl BASE.py PROJECTION.py
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

def digest(data):
    return hashlib.sha256(data).hexdigest()

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def main(calls_path,base_path,projected_path):
    calls_path,base_path,projected_path=map(Path,(calls_path,base_path,projected_path))
    sys.path.insert(0,str(projected_path.resolve().parent))
    old,new=load('exact_g1',base_path),load('projected_g1',projected_path)
    calls=[json.loads(line) for line in calls_path.read_text().splitlines()]
    parsed=0; malformed=[]; matching=[]; legacy=0
    for n,c in enumerate(calls,1):
        packet=c['input']
        if not isinstance(packet,dict) or 'page' not in packet:continue
        page=packet['page']
        if not isinstance(page,dict) or 'text' not in page:
            legacy+=1;continue
        try:
            rows=json.loads(c['content'])['findings']
        except (ValueError,TypeError,KeyError):
            malformed.append(n);continue
        text=page['text']
        a,b=old.admit(rows,page,text),new.admit(rows,page,text)
        assert a==b,n
        parsed+=1
        if not b[0] and b[1] and 'refused_quotes' not in packet:
            _,receipt=new.recover_literal_warranty(rows,b[1],page,text,text)
            if receipt:matching.append(n)
    assert matching==[106],matching
    class Source:
        def __init__(self,text):self.text=text
        def read(self,*args):return self.text
    def pair(first,retry,module):
        c=calls[first-1];p=c['input'];responses=[c,calls[retry-1]]
        observed=[]
        def ask(*args):
            assert len(observed)<len(responses)
            x=responses[len(observed)];observed.append(first if not observed else retry)
            return json.loads(x['content'])
        page=p['page']
        note,kept,refused=module.read_page(ask,Source(page['text']),None,page,p['business'],p['needs'])
        return dict(calls=observed,kept=kept,refused=refused,note=note,
                    aggregate_recorded_seconds=sum(calls[i-1]['seconds'] for i in observed))
    a,b=pair(106,107,old),pair(106,107,new)
    assert a['calls']==[106,107] and b['calls']==[106]
    assert a['kept']==b['kept']==[] and a['refused']==b['refused']
    assert b['note']['literal_warranty_recovery']['pending_source_context']['admitted'] is False
    t,u=pair(143,151,old),pair(143,151,new)
    assert t==u and t['calls']==[143] and len(t['kept'])==3
    return {'evidence_kind':'captured model outputs and model-visible excerpts; offline replay only',
            'calls_sha256':digest(calls_path.read_bytes()),
            'base_sha256':digest(base_path.read_bytes()),'projected_sha256':digest(projected_path.read_bytes()),
            'call_count':len(calls),'unchanged_admission_outputs':parsed,'malformed_page_outputs':malformed,
            'legacy_page_inputs':legacy,'matching_initial_warranty_calls':matching,
            'warranty_pair':{'before':a,'after':b,'retry_recorded_aggregate_seconds':calls[106]['seconds'],
                             'net_historical_findings_lost':0},
            'existing_g1_tariff_control':{'before_and_after':t,'not_a_new_goal4_repair':True},
            'new_qualified_candidates':0,'actual_live_seconds_saved':None,'actual_cost_saved':None}

if __name__=='__main__':
    print(json.dumps(main(*sys.argv[1:]),indent=2,sort_keys=True))
