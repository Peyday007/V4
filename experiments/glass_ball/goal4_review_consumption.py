"""Reconcile protected source-review decisions to actual completed dossier reads.
Never make paid-ready or commercial qualification decisions. Unconsumed quotes
remain literal review packets, not admitted commercial numerical findings.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from goal4_reviewed_worklist import review_items, digest, fingerprint
from reviewed_source_priority import DECISIONS, flat

def reconcile(request, comment, summary, dispatch, ledger, calls):
    response=json.loads(comment['body'])
    identity=summary['reviewer_identity']
    if (comment['id']!=identity['id'] or comment['user']['id']!=identity['reviewer_id']
        or comment['created_at']!=identity['created_at']
        or fingerprint(response)!=identity['body_fingerprint']
        or response['request_fingerprint']!=fingerprint(request)
        or response['context']!=request['context'] or summary['run_context']!=request['context']
        or response['bundle_fingerprint']!=summary['bundle_fingerprint']
        or request['bundle_fingerprint']!=summary['bundle_fingerprint']
        or request['ledger_fingerprint']!=summary['ledger_fingerprint']
        or summary['gate_status']!='PASS'
        or summary['authority']!='PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION'
        or summary['reviewed_batches']!=len(request['batches'])):
        raise ValueError('protected review receipt not bound')
    items, decisions=review_items(request,response)
    accepted={}
    for row in summary['accepted']:
        i=row['question_sha256'];q=items[i];r=decisions[i]
        if (i in accepted or row['candidate']!=q['candidate']
            or row['source_sha256']!=q['text_sha256'] or row['decision']!=r['decision']
            or row['decision'] not in DECISIONS or not r['quote'].strip()
            or digest(r['quote'])!=row['quote_sha256']):
            raise ValueError('accepted source changed')
        accepted[i]=row
    if len({r['candidate'] for r in accepted.values()})!=summary['ready_candidate_count']:
        raise ValueError('source ready denominator changed')
    seen={}; counts=Counter()
    dossiers=ledger['investigations']['dossiers']
    for item in dispatch['items']:
        if item['status']!='COMPLETED':continue
        name=item['name']; d=dossiers[name][-1]
        if d['verdict']!=item['verdict'] or len(d['findings'])!=item['findings']:
            raise ValueError('completed dossier changed')
        for rd in d['rounds']:
            for note in rd['pages']:
                if not note.get('review_routing'):continue
                row=note['review_routing'];i=row['question_sha256'];q=items[i];r=decisions[i]
                if (i in seen or row!=accepted[i] or q['candidate']!=name
                    or i not in item['reviewed_question_ids'] or note['sha256']!=row['source_sha256']
                    or note['url']!=q['url'] or flat(q['buyer'])!=flat(d['frame']['customer'])
                    or flat(q['transaction'])!=flat(d['frame']['job'])):
                    raise ValueError('delivered review route changed or duplicate')
                matches=[(n,c) for n,c in enumerate(calls,1) if c['input'].get('business')==d['frame']
                    and c['input'].get('page',{}).get('url')==q['url']
                    and flat(q['question']) in [flat(x) for x in c['input'].get('needs',[])]
                    and r['quote'] in c['input']['page']['text']]
                fs=[f for f in d['findings'] if f['url']==q['url']]
                extra=[f['id'] for f in fs if flat(f['quote']) not in flat(r['quote'])]
                counts['retained_findings']+=len(fs);counts['outside_review_quote']+=len(extra)
                counts['source_pages_with_additional_finding']+=bool(extra)
                counts['source_pages_without_additional_finding']+=not bool(extra)
                counts['same_scope_read_calls']+=len(matches)
                if not matches:counts['unmatched_model_read']+=1
                seen[i]={'candidate':name,'question_id':i,'call_numbers':[n for n,c in matches],
                    'aggregate_read_seconds':round(sum(c['seconds'] for _,c in matches),2),
                    'retained_finding_ids':[f['id'] for f in fs],'outside_review_quote_ids':extra}
    pending=[]
    for i,row in accepted.items():
        if i in seen:continue
        q=items[i];r=decisions[i]
        pending.append({'status':'UNCONSUMED_REVIEWED_SOURCE_NOT_ADMITTED_FINDING',
            'candidate':q['candidate'],'question_id':i,'question':q['question'],'buyer':q['buyer'],
            'transaction':q['transaction'],'source_url':q['url'],'source_sha256':row['source_sha256'],
            'quote':r['quote'],'quote_sha256':row['quote_sha256'],'decision':row['decision'],
            'reason':r['reason'],'paid_ready':False})
    counts.update({'accepted':len(accepted),'delivered_exact_snapshot_notes':len(seen),'unconsumed':len(pending),
                   'raw_page_read_calls':sum('page' in c['input'] for c in calls)})
    return {'authority':'EXACT_SOURCE_REVIEW_CONSUMPTION_ONLY_NOT_QUALIFICATION_OR_RENTAL',
        'counts':dict(counts),'delivered':list(seen.values()),'free_pending_review_packets':pending,
        'limits':'A finding outside the reviewer quote is not automatically correct; dropping it is not proved safe. No full read is suppressed. Pending quotes are not numeric admissions.'}
def challenge(args):
    """Actual inputs with deliberate, labeled tamper controls."""
    controls=[]
    def mutation(name,index,modify):
        x=deepcopy(args);modify(x[index])
        try:reconcile(*x)
        except (ValueError,KeyError,TypeError):controls.append(name)
        else:raise AssertionError(name+' was not refused')
    mutation('reviewer_identity',1,lambda v:v['user'].__setitem__('id',0))
    mutation('accepted_quote_hash',2,lambda v:v['accepted'][0].__setitem__('quote_sha256','0'*64))
    mutation('request_buyer',0,lambda v:v['batches'][0][0].__setitem__('buyer','other buyer'))
    mutation('completed_finding_count',3,lambda v:v['items'][0].__setitem__('findings',999))
    def changed_page(v):
        for ds in v['investigations']['dossiers'].values():
            for rd in ds[-1]['rounds']:
                for n in rd['pages']:
                    if n.get('review_routing'):
                        n['sha256']='0'*64;return
    mutation('changed_page_snapshot',4,changed_page)
    return controls

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--negative-controls',action='store_true');a=p.parse_args();r=a.root
    def j(name):return json.loads((r/name).read_text())
    args=[j('request/request.json'),j('verified-review/comment.json'),
        j('receipts/independent-preflight-summary.json'),j('receipts/focus-dispatch.json'),
        j('receipts/public-research-state.json'),[json.loads(s) for s in (r/'receipts/calls.jsonl').read_text().splitlines()]]
    result=reconcile(*args)
    if a.negative_controls:result['controlled_tamper_refusals']=challenge(args)
    print(json.dumps(result,indent=2))
