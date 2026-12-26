"""Free native framing requests on exact retrieved, unscoped source context.

Frames are testable transaction hypotheses, not source claims, profitability,
qualification, or paid-model authority. The protected coordinator owns actual
reviewer authentication. No external calls; no original ledger mutation.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path

import native_frame_context as context
import native_source_resume as resume
import research_preflight as pre
from reviewed_source_priority import flat, fingerprint, is_hash

REQUEST='gb2_native_framing_request_v1'
RESPONSE='gb2_native_framing_response_v1'
FIELDS=('business','customer','job','biggest_doubt')


def build(state,bundle,catalog):
    if bundle.get('native_only') is not True:
        raise ValueError('explicit decisive-only native transport required')
    if bundle.get('ledger_fingerprint')!=pre.fingerprint(state) or bundle.get('native_catalog_fingerprint')!=pre.fingerprint(catalog):
        raise ValueError('native framing input identity mismatch')
    resumed=resume.resume(state,bundle,catalog) if bundle.get('native_source_search_receipts') else state
    contexts=context.contexts(state,bundle,catalog,resumed)
    tasks=[]
    for name,packet in sorted(contexts.items()):
        # Existing native context derives the exact selected task, source
        # receipt, body SHA and own-question association. Excerpts are capped.
        sources=[{'url':s['url'],'kind':s['kind'],'body_sha256':s['body_sha256'],
                  'excerpt':s['untrusted_excerpt']} for s in packet['sources']]
        item={'candidate':name,'task_id':packet['task_id'],'request_fingerprint':packet['request_fingerprint'],
              'question':packet['question'],'sources':sources}
        tasks.append(dict(item,id=fingerprint(item)))
    return {'protocol':REQUEST,'authority':'FRAMING_HYPOTHESIS_ONLY_NOT_SOURCE_ADMISSION',
            'ledger_fingerprint':pre.fingerprint(state),'catalog_fingerprint':pre.fingerprint(catalog),
            'bundle_fingerprint':pre.fingerprint(bundle),'tasks':tasks,
            'instruction':'Use only these exact source excerpts. Propose one testable independent operator, payer and transaction unit or return INSUFFICIENT. Cite a literal bounded source excerpt for each role/unit; no claim of demand, margin, access, legality or qualification.',
            'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}


PUBLIC_REQUEST='gb2_native_framing_public_request_v1'
PUBLIC_AUTHORITY='PUBLIC_SOURCE_LOCATORS_ONLY_NOT_ADMISSION_OR_RENTAL'


def validate(request,response):
    """Exact private excerpt validator; authentication remains external."""
    if request.get('protocol')!=REQUEST or request.get('authority')!='FRAMING_HYPOTHESIS_ONLY_NOT_SOURCE_ADMISSION':
        raise ValueError('unbound framing request')
    return _validate_response(request,response,fingerprint(request),lambda s,q:
        q['quote'] and flat(q['quote']) in flat(s['excerpt']))


def validate_public(request,response):
    """Recheck opaque exact quote commitments from protected public exporter.

    The caller must authenticate original workflow artifact and reviewer
    response before retaining any hypothesis. No commitment is an admitted fact.
    """
    if (request.get('protocol')!=PUBLIC_REQUEST or request.get('authority')!=PUBLIC_AUTHORITY
            or not is_hash(request.get('private_request_fingerprint'))
            or request.get('commercial_qualification') is not False or request.get('rental_authorized') is not False
            or type(request.get('paid_ready')) is not int or request['paid_ready']!=0):
        raise ValueError('not an exact protected public framing packet')
    def matches(s,q):
        from exclusive_task_preflight import _window, QUOTE_HASH_BYTES, MAX_INDEX
        if set(s)!={'url','kind','body_sha256','quote_window_index'} or not is_hash(s['body_sha256']):
            return False
        try:raw=base64.b64decode(s['quote_window_index'],validate=True)
        except (ValueError,TypeError):return False
        if len(raw)>MAX_INDEX or len(raw)%QUOTE_HASH_BYTES:return False
        needle=_window(q['quote'],s['body_sha256']);pos=raw.find(needle)
        while pos>=0 and pos%QUOTE_HASH_BYTES:pos=raw.find(needle,pos+1)
        return pos>=0
    return _validate_response(request,response,request['private_request_fingerprint'],matches)


def _validate_response(request,response,request_fp,quote_matches):
    if (not isinstance(response,dict) or set(response)!={'protocol','request_fingerprint','decisions'}
            or response['protocol']!=RESPONSE or response['request_fingerprint']!=request_fp
            or not isinstance(response['decisions'],list)):
        raise ValueError('unbound framing response')
    tasks={t['id']:t for t in request['tasks']}
    if len(tasks)!=len(request['tasks']):raise ValueError('duplicate framing task')
    seen=set();result=[]
    for row in response['decisions']:
        if not isinstance(row,dict) or set(row)!={'id','decision','frame','quotes','reason'}:
            raise ValueError('invalid framing response item')
        ident=row['id'];t=tasks.get(ident)
        if not t or ident in seen or not isinstance(row['reason'],str) or not flat(row['reason']):
            raise ValueError('missing or duplicate exact framing task')
        seen.add(ident)
        if row['decision']=='INSUFFICIENT':
            if row['frame'] is not None or row['quotes']!=[]:raise ValueError('insufficient framing cannot invent a scope')
            continue
        if row['decision']!='HYPOTHESIS' or not isinstance(row['frame'],dict) or set(row['frame'])!=set(FIELDS):
            raise ValueError('framing requires a distinct working hypothesis')
        frame=row['frame']
        if not all(isinstance(frame[k],str) and 1<=len(flat(frame[k]))<=320 for k in FIELDS):
            raise ValueError('unbounded or missing hypothesis role or unit')
        quotes=row['quotes']
        if not isinstance(quotes,list) or len(quotes)!=3 or {q.get('field') for q in quotes if isinstance(q,dict)}!={'business','customer','job'}:
            raise ValueError('each exact operator/payer/transaction hypothesis needs a source locator')
        for q in quotes:
            if set(q)!={'field','url','body_sha256','quote'} or not isinstance(q['quote'],str):
                raise ValueError('invalid framing source locator')
            quote=flat(q['quote'])
            if not 4<=len(quote.split())<=25 or not any(s['url']==q['url'] and s['body_sha256']==q['body_sha256']
                                                      and quote_matches(s,q) for s in t['sources']):
                raise ValueError('framing quote does not match exact prepared source excerpt')
        result.append({'candidate':t['candidate'],'task_id':t['task_id'],'source_request_fingerprint':t['request_fingerprint'],
                       'frame':dict(frame,reached_by=None),'quote_commitments':[fingerprint(q) for q in quotes],
                       'framing_request_fingerprint':request_fp,
                       'framing_response_fingerprint':fingerprint(response),
                       'authority':'UNVERIFIED_WORKING_FRAME_ONLY_REQUIRES_PROTECTED_SOURCE_REVIEW',
                       'commercial_qualification':False,'rental_authorized':False,'paid_ready':0})
    if seen!=set(tasks):raise ValueError('incomplete framing response')
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--ledger',type=Path,required=True);p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--catalog',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    request=build(json.loads(args.ledger.read_bytes()),json.loads(args.bundle.read_bytes()),
                  json.loads(args.catalog.read_bytes())['sources'])
    # Private request, never upload directly; protected exporter strips excerpts.
    with args.out.open('x') as f:json.dump(request,f,ensure_ascii=False)
    print(json.dumps({'unscoped_frames':len(request['tasks']),'authority':request['authority']}))


if __name__=='__main__':main()
