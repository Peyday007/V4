"""Actual captured patch merge comparison; no inference, source changes, or payments."""
import argparse, collections, hashlib, json, sys
from pathlib import Path
from goal4_tier_proxy_replay import load

def outcome(module,packet,delta):
    try:return 'MERGED',module.apply_model_patch(packet['previous_model'],delta)
    except (ValueError,TypeError,KeyError,AttributeError) as exc:return 'REFUSED',str(exc)

def replay(path,before,after):
    counts=collections.Counter(); changed=[]
    for i,line in enumerate(path.read_bytes().splitlines(),1):
        r=json.loads(line); x=r.get('input')
        if not isinstance(x,dict) or 'previous_model' not in x or 'economic_profile' not in x:continue
        counts['captured_patch_attempts']+=1
        try:delta=json.loads(r['content'])
        except (ValueError,TypeError):counts['invalid_json']+=1;continue
        old,new=outcome(before,x,delta),outcome(after,x,delta)
        counts[old[0]+'->'+new[0]]+=1
        if old==new:continue
        assert old[0]=='MERGED' and new[0]=='REFUSED' and 'stale percentage' in new[1],(i,old[0],new)
        name=new[1].split(':',1)[0]
        original=next(a for a in x['previous_model']['inputs'] if a['name']==name)
        updated=next(a for a in old[1]['inputs'] if a['name']==name)
        f={a['id']:a for k in ('new_findings','retained_cited_findings','other_retained_evidence') for a in x.get(k,[])}
        changed.append({'line':i,'seconds':r['seconds'],'name':name,'business':x['business'],
            'prior':original,'merged':updated,'prior_cited_evidence':[f.get(a) for a in original['finding_ids']],
            'new_cited_evidence':[f.get(a) for a in updated['finding_ids']],
            'unchanged_prior_support':x['previous_model'].get('support'),'merged_support':old[1].get('support'),
            'error':new[1]})
    return {'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'counts':dict(counts),'changed':changed,
            'authority':'Historical patch merge only; no simulated replacement answer, qualification, or measured speed benefit.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--projected',type=Path,required=True);p.add_argument('captures',type=Path,nargs='+')
    a=p.parse_args();sys.path.insert(0,str(a.baseline.parent))
    b,n=load(a.baseline,'old'),load(a.projected,'new')
    print(json.dumps([replay(path,b,n) for path in a.captures],indent=2))
