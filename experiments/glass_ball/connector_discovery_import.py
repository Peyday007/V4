"""Bound previous public-connector metadata to the native selected research task.

No search, source read, claims, inferred buyer, approval or paid authority.
Input URLs and labels are caller-supplied prior result records, not proof.
"""
import copy
import hashlib
import json
import re
from urllib.parse import urlsplit

import public_discovery as discovery
import runtime

PROTOCOL='gb2_targeted_public_connector_v1'
AUTHORITY='UNVERIFIED_DISCOVERY_METADATA_ONLY'
PROVIDER='public_connector'
TITLE_AUTHORITIES={'PROVIDER_TITLE_AS_RECORDED','CHECKPOINT_DESCRIPTION_NOT_PROVIDER_TITLE'}
CHECKPOINT=re.compile(r'https://github\.com/Peyday007/V4/issues/2#issuecomment-[0-9]+\Z')
REF=re.compile(r'turn[0-9]+(?:search|view)[0-9]+\Z')
SHA=re.compile(r'[0-9a-f]{64}\Z')


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _source_key(url):
    return hashlib.sha256(json.dumps(runtime.source_identity(url)).encode()).hexdigest()


def _normal(url):
    return urlsplit(url)._replace(fragment='').geturl()


def _meta_valid(entry, question, groups):
    url,title,query = (entry.get(k) for k in ('url','title','connector_query'))
    if not (discovery.public_url(url) and discovery.public_url(_normal(url))
            and isinstance(title,str) and 0<len(title)<=240
            and isinstance(query,str) and 0<len(query)<=500
            and entry.get('title_authority') in TITLE_AUTHORITIES
            and entry.get('connector_command') in {'search','find'}
            and isinstance(entry.get('connector_ref'),str) and REF.fullmatch(entry['connector_ref'])
            and not discovery.reference_trivia(url)
            and not runtime.excluded_affiliate(url,title,query,question)
            and discovery.lead_matches_scope(url,title,groups)
            and discovery.matches_topic(query,groups)):
        return False
    overlap=discovery.words(query)&discovery.words(title+' '+urlsplit(url).path)
    return len(overlap)>=(2 if entry['connector_command']=='search' else 1)


def _native_record(record, entry, rid):
    req=record['request']
    return {'row':{'url':entry['transport_url'],'business_model':req['model'],'mechanism':req['facet'],'question':req['question']},
            'title':entry['title'],'title_authority':entry['title_authority'],'query':req['query'],
            'query_authority':'GB2_NATIVE_REQUEST_NOT_CONNECTOR_QUERY','provider':PROVIDER,'authority':AUTHORITY,
            'connector_receipt_id':rid,'connector_ref':entry['connector_ref'],'original_url':entry['url']}


def connector_lead_valid(state, lead, groups):
    """Verify immutable connector provenance, not commercial source authenticity."""
    if not isinstance(lead,dict) or lead.get('provider')!=PROVIDER:
        return False
    rid=lead.get('connector_receipt_id')
    if not isinstance(rid,str) or not SHA.fullmatch(rid):
        return False
    try:
        rec=state.get('native_source_receipt_history',{}).get(rid,{})
        request=rec['request']
        if (fingerprint(rec)!=rid or rec.get('protocol')!=PROTOCOL
                or not CHECKPOINT.fullmatch(rec['checkpoint_url'])
                or not SHA.fullmatch(rec['starting_ledger_sha256'])
                or not SHA.fullmatch(rec['catalog_sha256'])
                or rec['request_fingerprint']!=fingerprint(request)
                or rec['task']['model']!=request['model'] or rec['task']['facet']!=request['facet']
                or rec['task']['question']!=request['question'] or rec['task']['kind']!='source_search'
                or rec['task']['variant']!='decisive'
                or tuple(map(tuple,request['topic_groups']))!=tuple(map(tuple,groups))):
            return False
        entries=[e for e in rec['entries'] if e.get('disposition')=='UNVERIFIED_LEAD_RETAINED'
                 and e.get('connector_ref')==lead.get('connector_ref') and e.get('url')==lead.get('original_url')]
        if len(entries)!=1:
            return False
        entry=entries[0]
        return (entry['transport_url']==_normal(entry['url'])
                and not urlsplit(entry['transport_url']).path.casefold().endswith('.pdf')
                and entry['lead_id']==_source_key(entry['transport_url'])
                and _meta_valid(entry,request['question'],groups)
                and lead==_native_record(rec,entry,rid))
    except (KeyError,TypeError,ValueError,AttributeError):
        return False


def import_targeted_connector_leads(ledger_bytes,catalog_bytes,envelope):
    """Return a separate ledger copy and audit summary from exact original bytes."""
    if (not isinstance(envelope,dict) or envelope.get('protocol')!=PROTOCOL
            or envelope.get('ledger_sha256')!=_digest(ledger_bytes)
            or envelope.get('catalog_sha256')!=_digest(catalog_bytes)
            or not isinstance(envelope.get('checkpoint_url'),str) or not CHECKPOINT.fullmatch(envelope['checkpoint_url'])):
        raise ValueError('connector envelope is not bound to exact retained inputs/checkpoint')
    state=json.loads(ledger_bytes); catalog=json.loads(catalog_bytes)['sources']
    _,frontier=runtime.mechanism_frontier(state,catalog,autonomous=True)
    selected={t['decision_id']:t for t in frontier['selected'] if t.get('kind')=='source_search' and t.get('variant')=='decisive'}
    entries=envelope.get('entries')
    if not isinstance(entries,list) or not 1<=len(entries)<=12 or any(not isinstance(e,dict) for e in entries):
        raise ValueError('invalid bounded connector entries')
    needed={'task_id','model','facet','question','native_query','connector_command','connector_query',
            'connector_ref','url','title','title_authority'}
    buckets={}
    refs=set()
    for e in entries:
        if set(e)!=needed or not isinstance(e.get('task_id'),str) or e['task_id'] not in selected:
            raise ValueError('connector result is not an exact selected native source task')
        if not isinstance(e['connector_ref'],str) or e['connector_ref'] in refs:
            raise ValueError('duplicate connector result reference')
        refs.add(e['connector_ref'])
        buckets.setdefault(e['task_id'],[]).append(e)
    out=copy.deepcopy(state); added=[]; receipt_ids=[]; dispositions=[]
    # Even known URLs outside the current catalog remain known.
    existing=[r.get('url') for r in catalog]+[v.get('url') for v in state.get('claims',{}).values()]
    existing += [r.get('row',{}).get('url') for r in state.get('public_discovery_leads',{}).values()]
    for c in state.get('cycles',[]):
        existing.extend([c.get('source_url'),c.get('attempted_url'),(c.get('discovery_receipt') or {}).get('selected_url')])
    known={runtime.source_identity(u) for u in existing}-{None}
    for task_id, group in buckets.items():
        task=selected[task_id]
        request=runtime.decisive_source_request(state,task['model'],catalog)
        if request['question']!=task['question'] or request['facet']!=task['facet']:
            raise ValueError('native decisive request changed')
        groups=request['topic_groups']
        search_key=runtime.decisive_search_key(task['model'],request['question'])
        previous=copy.deepcopy(state.get('search_receipts',{}).get(search_key))
        if previous is not None and any(previous.get(k)!=v for k,v in {'model':task['model'],'facet':request['facet'],
                    'question':request['question'],'query':request['query'],'variant':'decisive','authority':AUTHORITY}.items()):
            raise ValueError('prior native search receipt conflicts')
        record={'protocol':PROTOCOL,'checkpoint_url':envelope['checkpoint_url'],
                'starting_ledger_sha256':envelope['ledger_sha256'],'catalog_sha256':envelope['catalog_sha256'],
                'task':copy.deepcopy(task),'request':copy.deepcopy(request),'request_fingerprint':fingerprint(request),
                'previous_search_receipt':previous,'entries':[]}
        for entry in group:
            if (entry['model']!=request['model'] or entry['facet']!=request['facet'] or entry['question']!=request['question']
                    or entry['native_query']!=request['query'] or not _meta_valid(entry,request['question'],groups)):
                raise ValueError('connector result has wrong native scope or weak public metadata')
            e=copy.deepcopy(entry); url=_normal(e['url']); key=_source_key(url)
            e.update(transport_url=url,lead_id=key)
            ident=runtime.source_identity(url)
            if ident in known or key in out.get('public_discovery_leads',{}):
                e['disposition']='ALREADY_KNOWN_URL'
            elif urlsplit(url).path.casefold().endswith('.pdf'):
                e['disposition']='UNSUPPORTED_PDF_FORMAT_HOLD'
            else:
                e['disposition']='UNVERIFIED_LEAD_RETAINED'
                known.add(ident)
            record['entries'].append(e)
        rid=fingerprint(record)
        out.setdefault('native_source_receipt_history',{})[rid]=record
        receipt_ids.append(rid)
        leads=[]
        for e in record['entries']:
            dispositions.append({'task_id':task_id,'url':e['url'],'disposition':e['disposition'],'receipt_id':rid})
            if e['disposition']!='UNVERIFIED_LEAD_RETAINED':
                continue
            row=_native_record(record,e,rid)
            if not connector_lead_valid(out,row,groups):
                raise ValueError('invalid immutable connector record')
            out.setdefault('public_discovery_leads',{})[e['lead_id']]=row
            leads.append(e['lead_id'])
        added.extend(leads)
        if leads:
            receipt=copy.deepcopy(previous) if previous is not None else {
                'model':task['model'],'facet':request['facet'],'variant':'decisive','question':request['question'],
                'attempts':0,'decision_index':len(state.get('research_decisions',[])),
                'query':request['query'],'lead_ids':[],'provider_errors':[],'authority':AUTHORITY}
            receipt['lead_ids']=list(dict.fromkeys(receipt.get('lead_ids',[])+leads))
            receipt['connector_receipt_ids']=list(dict.fromkeys(receipt.get('connector_receipt_ids',[])+[rid]))
            out.setdefault('search_receipts',{})[search_key]=receipt
    return out,{'protocol':PROTOCOL,'authority':'UNVERIFIED_METADATA_NOT_SOURCE_OR_PAID_AUTHORITY',
                'ledger_sha256':envelope['ledger_sha256'],'catalog_sha256':envelope['catalog_sha256'],
                'receipt_ids':receipt_ids,'new_lead_ids':added,'dispositions':dispositions}


def main():
    import argparse
    import os
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('ledger','catalog','envelope','output-ledger','receipt'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    targets=(a.output_ledger,a.receipt)
    if targets[0].resolve()==targets[1].resolve() or any(v.exists() for v in targets):
        raise SystemExit('separate, unused output paths required; refusing overwrite')
    out,receipt=import_targeted_connector_leads(a.ledger.read_bytes(),a.catalog.read_bytes(),json.loads(a.envelope.read_bytes()))
    raw=(json.dumps(out,indent=2,ensure_ascii=False)+'\n').encode()
    receipt['copied_ledger_sha256']=_digest(raw)
    receipt['canonical_ledger_unchanged']=_digest(a.ledger.read_bytes())==receipt['ledger_sha256']
    if not receipt['canonical_ledger_unchanged']:
        raise SystemExit('input ledger changed during preparation')
    # Exclusive creation, owner-readable/writable only. No canonical writes.
    for path,body in ((targets[0],raw),(targets[1],(json.dumps(receipt,indent=2,ensure_ascii=False)+'\n').encode())):
        with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
            f.write(body)
    print(json.dumps({'authority':receipt['authority'],'new_leads':len(receipt['new_lead_ids']),
                      'receipts':len(receipt['receipt_ids']),'copied_ledger_sha256':receipt['copied_ledger_sha256']}))


if __name__=='__main__':
    main()
