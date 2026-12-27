"""Paired GB1 intake against exact current upstream qualification implementation.

All mixed scope/price fixtures and reviewer identities are controlled. Original
HVAC quote/frame and full ledgers are exact immutable retained research, not
actual purchases. No external read, reviewer or model call.
"""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS,blob

G1_HEAD='62d5bc1772e9917069cd2440c641f6a0c9eed6a3'
G1_BLOBS={'qualification.py':'6a657681cb401424fbe70f67a2f75f4db7484254','review_authority.py':'3fc43d83aaa9ac8ef2c53934fafee8a7e850dec1',
'investigation.py':'feea29fa9504e6998e8e78430554617ad76832f7','commercial_screen.py':'eba34152bc8b89de4d00a8dceca7784f5d00442e',
'unit_economics.py':'988c25b23d86aadccbd8e06de904ba47cc8d8565','goal4_permit_carry.py':'6fa93d2664e030a8dfbcaa38013cb01fed5f0290',
'goal4_bundled_cost.py':'e3b80d497909d6318de1ee9699580bdc80bc118d','goal4_tier_proxy.py':'1cabc80b3144f1afc55d8e3a78aa0dd4f44b218d',
'reviewed_source_priority.py':'49de284ba2fb90171c67ece9ecc9f3dcbdddc7af'}
PARENT={'qualification.py':'e9088996e3db688890ddbb2cb6796ad22a763d10','investigation.py':'0c3a6feaa58785ad4b71fd38791f37733bdad985',
'runtime.py':'83370bc4861089ed26683196d620c6aef370d277','plan_integration.py':'684d45a2a2258e228ba1bf04f1acd4112e8fc51b'}

def worker(src,overlay,ledgers):
    sys.path.insert(0,str(src.resolve()))
    if overlay:sys.path.insert(0,str(overlay.resolve()))
    from unittest.mock import patch
    import qualification as q,investigation as inv
    from test_preflight_qualification import healthy_dossier
    from test_plan_integration import invoke
    from test_whole_plan_response import ready
    from plan_integration import fingerprint
    actual=[]
    for p in ledgers:
        assert hashlib.sha256(p.read_bytes()).hexdigest()==PINS[p.name]
        o=invoke(p);i=o['gb2_integration']
        assert not i['review_packets'] and not i['authenticated_qualified_count'] and i['selected_plan'] is None and not o['execution_authorized']
        actual.append(dict(ledger_sha256=PINS[p.name],result_sha256=fingerprint(o),review_packets=0,qualified=0,selected_plan=None,execution_authorized=False))
    native=next(p for p in ledgers if p.name=='native-current-62d5.json')
    book=json.loads(native.read_bytes())['investigations']['dossiers']['commercial_hvac_filter_replacement']
    d0=next(d for d in book if any(f['id']=='faa51b7cbc7' for f in d['findings']))
    f0=next(f for f in d0['findings'] if f['id']=='faa51b7cbc7')
    s={'claims':{},'cycles':[],**healthy_dossier()};d=s['investigations']['dossiers']['freight'][0];model=d['model']
    d['frame']['customer']=d0['frame']['customer'];d['findings'][0]=f0
    model['inputs'][0].update(low=f0['low'],high=f0['high'],finding_ids=[f0['id']])
    for i in range(1,6):
        r=model['inputs'][i];r.update(low=1,high=1)
        d['findings'][i].update(low=1,high=1,quote=f'The broker pays $1 per completed shipment for {r["name"]}.')
    d['challenge_fingerprint']=inv.decision_fingerprint(model,d['findings'],d['frame'],None)
    assert inv.anothers_price(model,d['findings'],d['frame']['customer'])
    assert inv.compute(model,d['findings'])['worst']==25
    o=invoke(s);i=o['gb2_integration']
    assert not i['authenticated_qualified_count'] and i['selected_plan'] is None and not o['execution_authorized']
    stale=dict(actual_dossier_sha256=fingerprint(d0),actual_finding_sha256=fingerprint(f0),actual_finding_id=f0['id'],
               actual_quote=f0['quote'],actual_customer=d0['frame']['customer'],actual_dossier_verdict=d0['verdict'],
               controlled_dossier_sha256=fingerprint(d),wrong_buyer=True,controlled_worst=25,review_packets=len(i['review_packets']),
               packet_fingerprints=[p['fingerprint'] for p in i['review_packets']],qualified=0,selected_plan=None,execution_authorized=False)
    f,run,m,out,req=ready()
    assert req is not None and not out['execution_authorized'] and out['gb2_integration']['selected_plan'] is None
    positive=dict(controlled_packet_count=len(out['gb2_integration']['review_packets']),
                  controlled_qualified_count=out['gb2_integration']['authenticated_qualified_count'],
                  whole_request_ready=req is not None,actual_independent_review=False,
                  selected_plan=None,execution_authorized=False)
    return dict(actual=actual,wrong_buyer_control=stale,controlled_reachability=positive)

def main(parent,overlay,ledgers):
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    assert {n:blob(overlay/n) for n in G1_BLOBS}==G1_BLOBS
    def run(src,over):
        args=[sys.executable,__file__,'--worker',str(src),str(over) if over else '-',*map(str,ledgers)]
        return json.loads(subprocess.run(args,check=True,capture_output=True,text=True).stdout)
    before,after=run(parent,None),run(here,overlay)
    assert before['actual']==after['actual']
    assert before['wrong_buyer_control']['review_packets']==1
    assert after['wrong_buyer_control']['review_packets']==0
    assert before['controlled_reachability']==after['controlled_reachability']
    return dict(protocol='goal2_current_g1_source_replay_v1',classification=__doc__,g1_head=G1_HEAD,
                source_blobs=G1_BLOBS,parent_blobs=PARENT,paired_cases=5,before=before,after=after)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('parent',type=Path)
    p.add_argument('overlay');p.add_argument('ledgers',type=Path,nargs=3);a=p.parse_args()
    overlay=None if a.overlay=='-' else Path(a.overlay)
    print(json.dumps(worker(a.parent,overlay,a.ledgers) if a.worker else main(a.parent,overlay,a.ledgers),sort_keys=True,indent=2))
