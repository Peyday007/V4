"""Paired real metadata + explicitly controlled transport-mask replay.

Missing public review URL is NOT evidence of read failure. Private actual raw
source results/search cache were not exported. The second half injects a
missing-URL failure mask and one fictional fallback to exercise the actual
collector; it does not prove a new real source or recover the old review.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from goal4_review_scope_replay import load_module, sha

def replay(root, before_path, after_path):
    root=Path(root)
    f=root/'focus.json'; r=root/'request.json'; p=root/'preflight-summary.json'
    focus=json.loads(f.read_text()); req=json.loads(r.read_text()); prep=json.loads(p.read_text())
    assert req['context']['GITHUB_RUN_ID']=='51802283696'
    assert focus['ledger_fingerprint']==req['ledger_fingerprint']==prep['ledger_fingerprint']
    scope=focus['focus']; items=[x for b in req['batches'] for x in b if not x['id'].startswith('control-')]
    actual=defaultdict(set)
    before=load_module(before_path,'recovery_before'); after=load_module(after_path,'recovery_after')
    for x in items:
        q=scope[x['candidate']]['question']
        assert (q['kind'],q['phrase'],q['decision_target'])==(x['kind'],x['phrase'],x['decision_target'])
        assert x['id']==before.fingerprint([x[k] for k in ('candidate','kind','phrase','decision_target','url','text_sha256')])
        actual[x['candidate']].add(x['url'])
    direct={n:{s['url'] for s in e['sources']} for n,e in scope.items()}
    missing={n:sorted(v-actual[n]) for n,v in direct.items() if v-actual[n]}
    no_direct=[n for n,v in direct.items() if not v&actual[n]]
    no_items=[n for n in scope if not actual[n]]
    assert (len(scope),len(items),sum(len(v) for v in direct.values()),sum(map(len,missing.values())))==(36,84,70,17)
    assert (len(no_direct),no_items)==(5,['wholesale_product_distribution'])
    # Reconstruct the candidate/question URL associations, not actual raw
    # transport results. All recorded request URLs are marked readable,
    # absent direct URLs fail by injection. No unobserved search hits are
    # presumed except one expressly fictional reserve for the blocked case.
    reserve='https://example.com/controlled-fallback'
    queries=[]; candidates=[]; search={}
    def hit(u):return {'kind':'web','url':u,'title':'','snippet':''}
    for n,e in scope.items():
        q=e['question']; candidates.append(dict(name=n,queries=[q],focus_question=q,focus_sources=e['sources']))
        queries.append(dict(q,candidates=[n]))
        hits=sorted(actual[n]-direct[n])
        # Reserve after an explicitly controlled third failed lead so that
        # it is outside the original three-page selection.
        if n in no_items:
            third='https://example.com/controlled-failed-third'
            hits.extend([third,reserve])
        search[q['phrase']]=[hit(u) for u in hits]
    assert len(search)==len(queries)
    class Offline:
        def __init__(self):
            self.errors=[];self.reads=[]
        def search(self,q):return search[q['phrase']]
        def read(self,h,parse):
            u=h['url']; self.reads.append(u)
            if u==reserve or any(u in urls for urls in actual.values()):
                # Deliberately not actual source text and never a quote.
                return 'Controlled transport-only placeholder body. '*30
            raise ValueError('controlled missing URL mask')
    plan=dict(candidates=candidates,queries=queries,ledger_fingerprint=focus['ledger_fingerprint'])
    def run(module):
        adapter=Offline(); result=module.collect(plan,adapter,str)
        pairs={(n,u) for n,urls in result['candidate_pages'].items() for u in urls}
        expected={(n,u) for n,urls in actual.items() for u in urls}
        assert expected<=pairs, 'captured coverage lost'
        assert result['decision_evidence_readiness']=='NOT_VERIFIED'
        return dict(read_calls=len(adapter.reads),covered_candidates=result['prepared_candidate_count'],
                    captured_associations_covered=len(expected&pairs),extra_associations=sorted(pairs-expected),
                    controlled_recovery_reads=result.get('recovery_read_count',0),
                    controlled_failures=len(result['retrieval_errors']))
    old,new=run(before),run(after)
    assert old['covered_candidates']==35 and not old['extra_associations']
    assert new['covered_candidates']==36 and new['extra_associations']==[(no_items[0],reserve)]
    assert old['captured_associations_covered']==new['captured_associations_covered']==84
    assert new['read_calls']==old['read_calls']+1
    return {'authority':'ACTUAL_PUBLIC_METADATA_AND_CONTROLLED_TRANSPORT_MASK_NOT_REAL_RECOVERY_OR_QUALIFICATION',
      'run':'51802283696','focus_sha256':sha(f),'request_sha256':sha(r),'preflight_summary_sha256':sha(p),
      'before_source_sha256':sha(before_path),'after_source_sha256':sha(after_path),
      'actual':{'manifest_candidates':36,'public_source_question_items':84,'distinct_review_urls':len(set(x['url'] for x in items)),
        'direct_lead_associations':70,'review_contains_direct_associations':53,'missing_direct_associations':17,
        'additional_review_associations':31,'candidates_with_missing_direct_association':len(missing),
        'no_direct_association_in_request':no_direct,'no_review_item':no_items,'missing_direct_urls':missing,
        'summary_reported_retrieval_errors':prep['retrieval_error_count'],'per_url_failure_cause_known':False},
      'controlled':{'mask':'omitted direct URLs fail; captured URLs return fictional body; one fictional third failed lead and one fictional reserve added',
                    'before':old,'after':new},
      'actual_new_ready_candidates':0,'actual_paid_savings':None,'actual_qualified_candidates':0}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('root','before','after'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();print(json.dumps(replay(a.root,a.before,a.after),indent=2))
