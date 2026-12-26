"""CPU-only preparation. Search results and raw pages are untrusted leads,
never claims, qualification receipts, or paid-model tasks. Reuse the exact
ledger and retrieval functions that the GPU session uses."""
import argparse
import hashlib
import json
import os
import stat
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import commercial_screen
import investigation as inv
import market_sources
from paid_workload import MAX_FOCUS


def fingerprint(ledger):
    return hashlib.sha256(json.dumps(ledger, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate_explicit_focus_scope(name, supplied, candidate, dossiers):
    """A different operator/payer/transaction needs its own scoped hypothesis.

    Prior dossiers are deliberately reused by investigation; replacing only
    the prepared frame would misbind the protected review. Hold before any
    preparation instead of discarding the submitted alternative or history.
    """
    if supplied is None:
        return
    def label(frame, key):
        value=frame.get(key)
        return ' '.join(value.split()) if isinstance(value,str) else ''
    if (not isinstance(supplied,dict) or not all(label(supplied,k) for k in ('customer','job'))
        or ('business' in supplied and not label(supplied,'business'))):
        raise ValueError('INVALID_FOCUS_RESEARCH_FRAME: '+name)
    compatible=inv.compatible_dossiers(candidate,dossiers)
    migration=inv.profile_migration_origin(dossiers)
    if dossiers and dossiers[-1].get('automatic_cost_profile_migration') and migration is None:
        raise ValueError('FOCUS_PRIOR_SCOPE_INVALID: '+name+'; repair exact originating dossier before source review')
    if not compatible and migration is None:
        return
    latest=compatible[-1].get('frame') if compatible else None
    # Investigation can reuse an earlier complete frame when the latest
    # compatible dossier has no frame; test both actual routing contexts.
    previous=(inv.profile_frame(migration.get('frame')) if migration is not None else
              next((d['frame'] for d in reversed(compatible)
                    if isinstance(d.get('frame'),dict) and d['frame'].get('business') and d['frame'].get('job')),None))
    conflicts={k for f in (latest,previous) if isinstance(f,dict)
               for k in ('business','customer','job')
               if label(supplied,k) and label(f,k) and label(supplied,k)!=label(f,k)}
    if conflicts:
        raise ValueError('FOCUS_ALTERNATE_SCOPE_UNBOUND: '+name+' ('+', '.join(sorted(conflicts))+'); preserve both scopes; stage a distinct G1 hypothesis before source review')


def focus_entries(state, focus):
    if focus is None: return {}
    if (not isinstance(focus,dict) or focus.get('protocol')!='gb2_codex_focus_v1'
        or focus.get('ledger_fingerprint')!=fingerprint(state)):
        raise ValueError('focus receipt not bound to this exact starting ledger')
    rows=focus.get('focus')
    names=state.get('investigations',{}).get('candidates',{})
    if not isinstance(rows,dict) or not 1<=len(rows)<=MAX_FOCUS or not set(rows)<=set(names):
        raise ValueError('invalid bounded focus candidate set')
    for name,row in rows.items():
        if not isinstance(row,dict):raise ValueError('invalid focus entry')
        q=row.get('question') or {}
        if (q.get('kind')!='web' or not isinstance(q.get('phrase'),str) or not 3<=len(q['phrase'])<=80
            or q.get('decision_target') not in {'dimension_'+k for k in commercial_screen.KEYS}
            or not isinstance(q.get('to_learn'),str) or not q['to_learn'].strip()
            or len(' '.join(q['to_learn'].split()))>500):
            raise ValueError('invalid material decision question')
        sources=row.get('sources')
        if not isinstance(sources,list) or not 1<=len(sources)<=4:raise ValueError('focus requires bounded source leads')
        for source in sources:
            url=urlsplit(source.get('url','') if isinstance(source,dict) else '')
            if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment:
                raise ValueError('focus leads must be ordinary public HTTPS source URLs')
        validate_explicit_focus_scope(name,row.get('research_frame'),names[name],state['investigations'].get('dossiers',{}).get(name,[]))
    return rows


def prepend_native_decisive_queries(state, candidates, screening, catalog, *, native_only=False):
    """Route existing GB2-selected source work into the free CPU budget.

    No new chooser or hand-picked candidate. Unframed tasks can acquire
    untrusted bodies, but cannot become scoped review questions. Existing
    dossier scope is hypothesis context, not verified price/cost.
    """
    import runtime
    _, frontier=runtime.mechanism_frontier(state,catalog,autonomous=True)
    book=state['investigations']; by={c['name']:c for c in candidates}
    rows=[]; front=[]
    for task in frontier['selected']:
        from native_direct_preflight import retained_direct_task
        direct=retained_direct_task(state,task,catalog,constraint_context=native_only)
        if direct is None and (task.get('kind')!='source_search' or task.get('variant')!='decisive'):continue
        name=task['model']
        if name not in book.get('candidates',{}):continue
        request=runtime.decisive_source_request(state,name,catalog)
        if request['question']!=task['question'] or request['facet']!=task['facet']:raise ValueError('native source selection changed')
        phrase=' '.join(request['query'].split())
        if not 3<=len(phrase)<=80:
            rows.append({'candidate':name,'task_id':task['decision_id'],'status':'NATIVE_QUERY_LENGTH_HOLD'})
            continue
        candidate=book['candidates'][name];prior=book.get('dossiers',{}).get(name,[])
        valid=inv.compatible_dossiers(candidate,prior)
        latest=valid[-1] if valid else {}
        frame=latest.get('frame') or None
        c=by.get(name)
        if c is None:
            # A separate native mechanism view cannot reopen a settled or
            # ineligible investigation and override the existing gate.
            if valid or prior:
                rows.append({'candidate':name,'task_id':task['decision_id'],'status':'EXISTING_INVESTIGATION_GATE_HOLD'})
                continue
            c={'name':name,'commercial_screen':commercial_screen.compact(screening[name]),'verdict':'UNINVESTIGATED',
               'frame':None,'price_page':None,'price_page_title':None,'price_catalogue_lead':None,
               'source_recovery_due':False,'integrity_recheck':None,'retained_findings':[],
               'decisive_gap':request['question'],'queries':[],
               'stored_economics_for_scheduling_only':{k:None for k in ('middle','worst','unknown','assumed','turns_on')}}
        scoped=bool(isinstance(frame,dict) and all(isinstance(frame.get(k),str) and frame[k].strip() for k in ('customer','job','business')))
        q={'kind':'web','phrase':phrase,'to_learn':request['question']+
           (' Treat every price and cost in the historical frame as an unverified hypothesis; verify the same buyer, transaction, operator role and unit or explicitly contradict the assumption.' if scoped else
            ' No exact buyer or transaction frame is established. Collect untrusted source context only; do not admit a commercial finding.'),
           'decision_target':'dimension_unit_margin' if scoped else None}
        if direct:
            q=direct['query']
            scoped=direct['scope_status']=='EXACT_RETAINED_FRAME_HYPOTHESIS'
            if direct.get('working_frame_receipt_id'):
                # Exact source-bound working hypothesis; never a dossier or fact.
                c=dict(c,frame=direct['frame'])
        if not direct and ('web',phrase.lower()) in inv.completed_search_keys(prior):
            rows.append({'candidate':name,'task_id':task['decision_id'],'status':'ALREADY_RESEARCHED_HOLD'})
            continue
        c=dict(c,queries=[q]+[a for a in c['queries'] if (a.get('kind'),a.get('phrase','').lower())!=(q['kind'],phrase.lower())],
               native_decisive_task={'task_id':task['decision_id'],'request':request,'scope_status':direct['scope_status'] if direct else ('EXACT_RETAINED_FRAME_HYPOTHESIS' if scoped else 'UNSCOPED_SOURCE_TRANSPORT_ONLY'),
                                     **({'direct_source':direct['direct_source'],'lead_id':direct['lead_id']} if direct else {}),
                                     **({'working_frame_receipt_id':direct['working_frame_receipt_id']} if direct and direct.get('working_frame_receipt_id') else {})})
        front.append(c)
        rows.append({'candidate':name,'task_id':task['decision_id'],'status':'RETAINED_DIRECT_TRANSPORT' if direct else ('SCOPED_QUESTION_TRANSPORT' if scoped else 'UNSCOPED_SOURCE_TRANSPORT_ONLY')})
    # Native v1 bundles and review consumers are candidate-keyed, not
    # task-keyed. A second selected task for the same candidate otherwise
    # overwrites the first in collect(), then fails the exact denominator
    # after source reads. Keep the first transportable task (or first hold)
    # in the existing slot and retain every overflow task as explicit,
    # unsolved scheduling metadata. Never mark it searched or qualified.
    slot_holds=[]
    if native_only:
        if len({r['task_id'] for r in rows})!=len(rows):
            raise ValueError('duplicate exact native task ID')
        chosen={}
        for c in front:
            chosen.setdefault(c['name'],c['native_decisive_task']['task_id'])
        for row in rows:
            chosen.setdefault(row['candidate'],row['task_id'])
        unique=[]
        for row in rows:
            if row['task_id']==chosen[row['candidate']]:
                unique.append(row)
            else:
                slot_holds.append({**row,'prior_status':row['status'],
                                   'status':'NATIVE_CANDIDATE_SLOT_HOLD'})
        rows=unique
        front=[c for c in front if c['native_decisive_task']['task_id']==chosen[c['name']]]
    return front+[c for c in candidates if c['name'] not in {r['name'] for r in front}], rows, slot_holds


def prepare_plan(state, facts=None, focus=None, *, native_catalog=None, native_only=False):
    if native_only and (native_catalog is None or focus is not None):
        raise ValueError('native-only preparation requires the exact native catalog and no external focus')
    book=state.get('investigations', {})
    candidates=[]
    focused=focus_entries(state,focus)
    screening = commercial_screen.inventory(book)
    facts=facts or {}
    for name,candidate in book.get('candidates',{}).items():
        if focused and name not in focused: continue
        entry=focused.get(name)
        prior=book.get('dossiers',{}).get(name,[])
        valid=inv.compatible_dossiers(candidate,prior)
        if not entry and not inv.priced(dict(candidate,name=name),prior):
            continue
        latest=valid[-1] if valid else {}
        verdict=latest.get('verdict')
        reopen=inv.reopen_reason(candidate,valid,book.get('standing'),source_history=prior)
        done=inv.completed_search_keys(prior)
        decisive=inv.prior_decision_query(dict(candidate,name=name),valid,allow_reopen=bool(reopen),done=done,source_history=prior)
        if not reopen and (verdict in ('ABANDONED','READY_TO_COMPARE') or verdict=='PARKED' and not decisive and not entry) and inv.current(valid):
            continue
        if not entry and not reopen and latest and len(inv.current(valid)) >= (3 if (latest.get('result') or {}).get('middle',0) and (latest['result']['middle'] or 0)>0 else 2) and not (decisive or inv.useful_continuation(valid)):
            continue
        opened={p.get('url') for d in prior for r in d.get('rounds',[]) for p in r.get('pages',[]) if not (p.get('unread') or p.get('extraction_error'))}
        # Do not claim old incompatible economic verdicts; retain exact source quotes.
        found={f['id']:inv.brief(f) for d in prior for f in d.get('findings',[]) if isinstance(f,dict) and f.get('id') and f.get('quote')}
        model=latest.get('model') or {}
        q=inv.decision_queries(decisive,lambda seen:inv.prior_decision_query(dict(candidate,name=name),valid,allow_reopen=bool(reopen),done=seen,dimension_probe=False,source_history=prior),done) if decisive else inv.tidy_searches(model.get('next_searches'),set(done),5)
        if entry:
            # Explicit Codex focus remains evidence-collection only. Collect
            # only the question the bounded GPU run actually uses.
            first=entry['question']
            if (first['kind'],first['phrase'].lower()) in done:
                raise ValueError('focus question already searched; refresh focus instead of repeating: '+name)
            q=[first]
        price=candidate.get('price_page')
        anchor=price if price and price not in opened and not decisive else None
        if not q and not anchor and not found:
            continue
        # Share the chooser's exact scope guard: historical unsupported
        # buyer margins must not buy more CPU research priority either.
        shown=inv.summary(name,candidate,valid,source_history=prior)
        r=shown.get('computed') or {}
        candidates.append({'name':name,'commercial_screen':commercial_screen.compact(screening[name]),'verdict':verdict or 'UNINVESTIGATED','frame':latest.get('frame') or (entry or {}).get('research_frame'),
                           'price_page':anchor,'price_page_title':candidate.get('price_page_title'),
                           'price_catalogue_lead':facts.get(price),'source_recovery_due':inv.source_recovery_due(valid),'integrity_recheck':reopen,'retained_findings':list(found.values()),
                           'decisive_gap':q[0]['to_learn'] if entry else decisive['to_learn'] if decisive else model.get('decisive_gap'),'queries':q,
                           **({'focus_question':entry['question'],'focus_sources':entry['sources'],'focus_research_frame':entry.get('research_frame')} if entry else {}),
                           **({'buyer_price_hold':True} if shown.get('buyer_price_hold') else {}),
                           **({'automatic_cost_profile_hold':shown['automatic_cost_profile_hold']} if shown.get('automatic_cost_profile_hold') else {}),
                           'stored_economics_for_scheduling_only':{k:r.get(k) for k in ('middle','worst','unknown','assumed','turns_on')}})
    # Evidence-rich candidates first; a lower-end supported contribution and
    # the existence of a question matter, not an optimistic uncosted ceiling.
    def priority(c):
        r=c['stored_economics_for_scheduling_only']
        return (not c.get('source_recovery_due'),not bool(r['worst'] is not None and r['worst']>0 and not r['unknown']),
                not any(q.get('decision_target') for q in c['queries']),
                not bool(r['middle'] is not None and r['middle']>0 and not r['unknown']),
                not bool(c['queries']),-min(len(c['retained_findings']),20),c['name'])
    candidates.sort(key=priority)
    # Preserve existing recovery priority and a mixed evidence budget instead
    # of flooding the first bounded CPU batch with every lexical risk cue.
    # One in three first-pass slots is reserved for an actionable dimension;
    # remaining slots retain the established evidence/economics ordering.
    recovery=[c for c in candidates if c.get('source_recovery_due')]
    def dimension(c):
        return next((q['decision_target'] for q in c['queries'][:1] if q.get('decision_target','').startswith('dimension_')),None)
    dimensions=[c for c in candidates if not c.get('source_recovery_due') and dimension(c)]
    ordinary=[c for c in candidates if not c.get('source_recovery_due') and not dimension(c)]
    fatal={'dimension_platform_permissions','dimension_supplier_access','dimension_legality','dimension_platform_reliability','dimension_dependency_concentration'}
    # Hard dependencies precede ordinary non-financial questions, otherwise
    # retain evidence priority and avoid a speculative numerical risk score.
    dimensions.sort(key=lambda c:(dimension(c) not in fatal,
                                  dimension(c) != 'dimension_platform_permissions',priority(c)))
    candidates=recovery[:]
    while dimensions or ordinary:
        if dimensions: candidates.append(dimensions.pop(0))
        for _ in range(2):
            if ordinary: candidates.append(ordinary.pop(0))
    if focused:
        by={c['name']:c for c in candidates}
        if set(by)!=set(focused):
            raise ValueError('a focused candidate is settled or ineligible; refresh the exact focus receipt')
        candidates=[by[n] for n in focused]
    native_rows=[];native_slot_holds=[]
    if native_catalog is not None and not focused:
        candidates,native_rows,native_slot_holds=prepend_native_decisive_queries(state,candidates,screening,native_catalog,native_only=native_only)
    if native_only:
        # A decisive-only run must not silently spend its remaining budget on
        # generic searches or unmatched guide anchors. Preserve the complete
        # screening inventory and held native tasks; restrict transport only.
        candidates=[dict(c,queries=c['queries'][:1],price_page=None,price_page_title=None)
                    for c in candidates if c.get('native_decisive_task')]
    queries={}
    # Round-robin across candidates so one uncertain candidate does not consume
    # all of the bounded source collection budget.
    for i in range(max((len(c['queries']) for c in candidates),default=0)):
        for c in candidates:
            if i>=len(c['queries']):continue
            q=c['queries'][i]; key=(q['kind'],q['phrase'].lower())
            row=queries.setdefault(key,dict(q,candidates=[]))
            if c['name'] not in row['candidates']:row['candidates'].append(c['name'])
    return {'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':fingerprint(state),
            'commercial_dimension_policy':commercial_screen.policy_packet(), 'commercial_screening':screening,
            **({'native_only':True} if native_only else {}),
            **({'native_candidate_slot_holds':native_slot_holds} if native_slot_holds else {}),
            **({'focus':{'manifest_fingerprint':fingerprint(focus),'names':list(focused)}} if focused else {}),
            **({'native_decisive_source_tasks':native_rows,'native_catalog_fingerprint':fingerprint(native_catalog)} if native_catalog is not None and not focused else {}),
            'candidates':candidates,'queries':list(queries.values()),'query_count':len(queries),
            'prepared_candidate_count':0,'transport_ready_candidate_count':0,
            'question_screened_candidate_count':0,'question_screened_packet_count':0,
            'decision_evidence_ready_candidate_count':None,'decision_evidence_readiness':'NOT_VERIFIED',
            'question_screen_authority':SCREEN_AUTHORITY,'authority':'RETAINED_QUOTES_AND_UNTRUSTED_PUBLIC_LEADS_NOT_QUALIFICATION'}


# Lexical overlap is an attention-allocation hint only. It cannot identify the
# correct buyer, unit, quote or semantic fact. Retain all retrieved texts.
SCREEN_AUTHORITY='LEXICAL_SCREEN_ONLY, not evidence or qualification; NO_MATCH is not commercial rejection'
_COMMON = {'service','services','business','company','independent','operator','operators','job',
           'one','work','general','actual','contract','contracts','transaction','transactions',
           'price','cost','rate','fees','fee','buyer','buyers','paid','payment','revenue','total'}
def _tokens(value):
    ws = re.findall(r'[a-z]{3,}',str(value or '').lower())
    def stem(w):
        return w[:-3]+'y' if len(w)>5 and w.endswith('ies') else w[:-1] if len(w)>4 and w.endswith('s') and not w.endswith('ss') else w
    return {stem(w) for w in ws if w not in inv.EMPTY_WORDS}

def screen_question(name, query, body):
    """Require body-window co-occurrence of candidate and query terms, without
    asserting that a match is a relevant quotation or a new finding."""
    topic = _tokens(name) - _COMMON
    query_terms = _tokens(query.get('phrase')) - {'average','typical','find'}
    if not topic or len(query_terms)<2:
        return {'status':'NOT_SCREENABLE','topic_terms':sorted(topic),'query_terms':sorted(query_terms)}
    words = re.findall(r'\S+',body)
    threshold = min(3,len(query_terms))
    best = (0,0,[],[])
    for start in range(0,len(words),50):
        window = _tokens(' '.join(words[start:start+100]))
        t, q = sorted(topic & window), sorted(query_terms & window)
        score=(bool(t),len(q),t,q)
        if score>best:
            best=score
        if t and len(q)>=threshold:
            return {'status':'LEXICAL_MATCH_ONLY','topic_terms_matched':t,
                    'query_terms_matched':q,'window_start_word':start}
    return {'status':'NO_LEXICAL_MATCH','topic_terms_matched':best[2],'query_terms_matched':best[3]}


def check_counts(bundle,min_prepared=0,min_screened=0):
    """Distinct gates. Old min_prepared is strictly a transport check; a new
    optional screen rejects empty/unrelated bodies, but never proves evidence.
    Goal 1 owns independent semantic admission and any rental readiness decision.
    """
    if bundle.get('transport_ready_candidate_count',bundle.get('prepared_candidate_count',0))<min_prepared:
        raise ValueError('insufficient retrieved source texts; do not rent the GPU')
    if bundle.get('question_screened_candidate_count',0)<min_screened:
        raise ValueError('insufficient question-screened source packets; do not rent the GPU')


def validate_decision_readiness(bundle,response):
    """Exact target and text binding, independent semantic decision supplied
    by the protected reviewer, never by a lexical screen or a model claim."""
    if not isinstance(response,dict) or response.get('protocol')!='gb2_decision_preflight_review_v1' or response.get('bundle_fingerprint')!=fingerprint(bundle):
        raise ValueError('review does not bind this exact CPU preparation bundle')
    pages={}
    for page in bundle.get('pages',[]):
        body=page.get('text')
        if isinstance(body,str) and hashlib.sha256(body.encode()).hexdigest()==page.get('text_sha256'):
            pages[(page['url'],page['text_sha256'])]=body
    questions={(r['candidate'],r['kind'],r['phrase'],r.get('decision_target'),r['url'],r['text_sha256'])
               for r in bundle.get('question_screen_receipts',[]) if r.get('own_question') and r.get('decision_target')}
    entries=response.get('decisions')
    if not isinstance(entries,list):raise ValueError('missing reviewed decisions')
    accepted={}
    for r in entries:
        if not isinstance(r,dict):raise ValueError('malformed reviewed decision')
        key=tuple(r.get(k) for k in ('candidate','kind','phrase','decision_target','url','text_sha256'))
        quote=r.get('quote')
        if key not in questions or not isinstance(quote,str) or len(quote.split())<4 or inv.flat(quote) not in inv.flat(pages.get(key[-2:],'') or ''):
            raise ValueError('review quote or candidate/question/source identity does not match')
        if key[0] not in bundle.get('candidate_pages',{}) or key[-2] not in bundle['candidate_pages'][key[0]]:
            raise ValueError('source was not collected for this candidate')
        if r.get('decision') not in ('ANSWERS_QUESTION','CONTRADICTS_ASSUMPTION','INSUFFICIENT') or not isinstance(r.get('reason'),str) or len(r['reason'].split())<4:
            raise ValueError('review lacks a source-bound independent semantic decision')
        if r['decision']!='INSUFFICIENT':accepted[key]=r
    return len({k[0] for k in accepted})


def require_decision_readiness(bundle,minimum,response=None):
    if response is None:
        raise ValueError('DECISION_READINESS_NOT_VERIFIED: export CPU-only packet and authenticate independent semantic review before rental')
    count=validate_decision_readiness(bundle,response)
    if count<minimum:raise ValueError('insufficient independently reviewed decision-ready candidates; do not rent the GPU')
    return count


def collect(plan,sources,parse,max_queries=36,pages_per_query=3,max_anchors=12):
    selected=plan['queries'][:max_queries]
    rows=[];pages={};candidate_pages={};failures=[];screen_receipts=[]
    by_candidate={c['name']:c for c in plan['candidates']}
    query_attempts=[]; outcomes={}; recovery_receipts=[]; native_receipts=[]; direct_receipts=[]
    def key(h):return h.get('kind'),h.get('url')
    def associate(container,h,q):
        k=key(h)
        row=container.setdefault(k,{'page':h,'candidates':set(),'questions':{}})
        row['candidates'].update(q['candidates'])
        for name in q['candidates']:
            # Search deduplication must preserve each candidate's own question.
            own=next((x for x in by_candidate.get(name,{}).get('queries',[])
                      if (x.get('kind'),str(x.get('phrase','')).lower()) ==
                         (q['kind'],q['phrase'].lower())),None)
            selected_question=own or q
            row['questions'][(name,q['kind'],q['phrase'].lower())]=dict(
                candidate=name,kind=q['kind'],phrase=q['phrase'],
                to_learn=selected_question.get('to_learn'),
                decision_target=selected_question.get('decision_target'),
                own_question=own is not None)
        return k
    def find(q):
        try:
            native=[by_candidate[n]['native_decisive_task'] for n in q['candidates']
                    if n in by_candidate and by_candidate[n].get('native_decisive_task') and
                    by_candidate[n]['queries'][0]['phrase'].lower()==q['phrase'].lower() and by_candidate[n]['queries'][0]['kind']==q['kind']]
            if native:
                import runtime
                receipts=[]
                for task in native:
                    if task.get('direct_source'):
                        h=dict(task['direct_source'],snippet='Exact retained native lead; independently read and verify')
                        receipts.append((task['task_id'],task['request']['model'],[h],[],fingerprint(task['request']),None))
                        continue
                    found=runtime.retrieve_decisive_sources(task['request'],fetcher=getattr(sources,'fetch',None))
                    hits=[{'kind':'filing' if h['provider']=='sec_full_text' else 'web','url':h['url'],
                           'title':h['title'],'snippet':'Native source lead; independently read and verify'} for h in found['leads']]
                    receipts.append((task['task_id'],task['request']['model'],hits,found['provider_errors'],
                                     fingerprint(task['request']),[{k:h[k] for k in ('url','title','provider')} for h in found['leads']]))
                ordinary=[n for n in q['candidates'] if n not in {r[1] for r in receipts}]
                generic=sources.search(q) if ordinary else []
                return q,generic,None,receipts
            return q,sources.search(q),None,[]
        except (OSError,ValueError,TypeError,KeyError) as e:return q,[],str(e)[:180],[]
    with ThreadPoolExecutor(6) as pool:
        results=[]
        for q,hits,error,natives in pool.map(find,selected):
            if natives:
                handled={r[1] for r in natives}
                for task_id,name,leads,errors,request_fingerprint,metadata in natives:
                    if metadata is not None:
                        native_receipts.append({'task_id':task_id,'candidate':name,'query':q['phrase'],'lead_count':len(leads),
                                            'provider_errors':errors,'request_fingerprint':request_fingerprint,
                                            'leads':metadata,'authority':'UNVERIFIED_NATIVE_DISCOVERY_METADATA_ONLY'})
                    else:
                        direct_receipts.append({'task_id':task_id,'candidate':name,'query':q['phrase'],
                            'request_fingerprint':request_fingerprint,'url':leads[0]['url'],
                            'lead_id':by_candidate[name]['native_decisive_task']['lead_id'],
                            'authority':'UNVERIFIED_NATIVE_DIRECT_TRANSPORT_ONLY'})
                    failures.extend(dict(e,task_id=task_id,candidate=name,query=q['phrase']) for e in errors)
                    results.append((dict(q,candidates=[name]),leads,None))
                ordinary=[n for n in q['candidates'] if n not in handled]
                if ordinary:results.append((dict(q,candidates=ordinary),hits,error))
            else:results.append((q,hits,error))
        for q,hits,error in results:
            if error:failures.append({'query':q['phrase'],'error':error})
            # Preserve all lead choices for the model, fetch a small bounded
            # subset now. Model may still choose another page later.
            direct=[]
            for name in q['candidates']:
                c=by_candidate.get(name,{})
                fq=c.get('focus_question') or {}
                if (fq.get('kind'),fq.get('phrase','').lower())==(q['kind'],q['phrase'].lower()):
                    direct.extend({'kind':'web','url':r['url'],'title':'Codex identified public source','snippet':'Source lead; independently read and verify'} for r in c.get('focus_sources',[]))
                native=c.get('native_decisive_task') or {}
                if (native.get('direct_source') and (c['queries'][0]['kind'],c['queries'][0]['phrase'].lower())==(q['kind'],q['phrase'].lower())):
                    direct.append(dict(native['direct_source'],snippet='Exact retained native lead; independently read and verify'))
            direct=list({h['url']:h for h in direct}.values())
            direct_urls={p['url'] for p in direct}
            hits=direct+[h for h in hits if h.get('url') not in direct_urls]
            rows.append({'kind':q['kind'],'phrase':q['phrase'],'hits':hits})
            ranked=inv.ranked_pages([h for h in hits if h.get('url') not in direct_urls],[q],sources)
            selected_pages=direct+ranked[:max(0,pages_per_query-len(direct))]
            initial=[associate(pages,h,q) for h in selected_pages if h.get('url')]
            query_attempts.append((q,initial,ranked))

        for c in [c for c in plan['candidates'] if c.get('price_page')][:max_anchors]:
            h={'kind':'guide','url':c['price_page'],'title':c.get('price_page_title') or ''}
            pages.setdefault(('guide',h['url']),{'page':h,'candidates':set(),'questions':{}})['candidates'].add(c['name'])
        def read(row):
            h=row['page']
            try:
                body=sources.read(h,parse)
                if not isinstance(body,str) or not body.strip():raise ValueError('empty source body')
                return row,body,None
            except (OSError,ValueError,TypeError,KeyError) as e:return row,None,str(e)[:180]
        saved={}
        def record(row,body,error,phase):
            h=row['page']; k=key(h)
            outcomes[k]=body
            if error is not None:
                failures.append({'url':h.get('url'),'kind':h.get('kind'),'error':error,
                                 'phase':phase,'candidates':sorted(row['candidates']),
                                 'questions':list(row['questions'].values())})
                return
            digest=hashlib.sha256(body.encode()).hexdigest()
            if k not in saved:
                saved[k]={'kind':h['kind'],'url':h['url'],'text':body,'text_sha256':digest,'retrieved_at':inv.now()}
            for name in row['candidates']:candidate_pages.setdefault(name,set()).add(h['url'])
            for q in row['questions'].values():
                receipt=dict(q,url=h['url'],text_sha256=digest)
                receipt.update(screen_question(q['candidate'],q,body))
                screen_receipts.append(receipt)
        for row,body,error in pool.map(read,pages.values()):
            record(row,body,error,'initial')

        # One alternate already-discovered lead per query with attempted but
        # zero readable question pages. No new search, repeat failed fetch,
        # guide-only readiness, or extra work for successful questions.
        recovery={}; reused={}
        for q,initial,ranked in query_attempts:
            if not initial or any(outcomes.get(k) is not None for k in initial):continue
            receipt={'kind':q['kind'],'phrase':q['phrase'],'candidates':q['candidates'],
                     'initial_attempted_count':len(set(initial)),'status':'NO_UNUSED_SEARCH_LEAD'}
            for h in ranked:
                k=key(h)
                if not h.get('url') or k in initial or (k in outcomes and outcomes[k] is None):continue
                receipt.update(url=h['url'],source_kind=h.get('kind'))
                if k in outcomes:
                    associate(reused,h,q); receipt['status']='REUSE_READABLE_BODY'
                else:
                    associate(recovery,h,q); receipt['status']='RECOVERY_READ_SELECTED'
                break
            recovery_receipts.append(receipt)
        for k,row in reused.items():record(row,outcomes[k],None,'reuse')
        for row,body,error in pool.map(read,recovery.values()):
            record(row,body,error,'recovery')
        for receipt in recovery_receipts:
            if receipt['status']=='RECOVERY_READ_SELECTED':
                receipt['status']='RECOVERY_READABLE' if outcomes[(receipt['source_kind'],receipt['url'])] is not None else 'RECOVERY_FAILED'
    native_transport_outcomes=[]
    if plan.get('native_only') is True:
        for receipt in direct_receipts:
            name=receipt['candidate'];native=by_candidate[name]['native_decisive_task']
            kind=native['direct_source']['kind'];url=receipt['url']
            page=saved.get((kind,url))
            readable=bool(page and url in candidate_pages.get(name,set())
                          and any(r.get('candidate')==name and r.get('url')==url
                                  and r.get('text_sha256')==page['text_sha256']
                                  and r.get('own_question') is True for r in screen_receipts))
            if readable:
                status=('READABLE_SCOPED_PENDING_REVIEW' if native['scope_status']=='EXACT_RETAINED_FRAME_HYPOTHESIS'
                        else 'READABLE_CONSTRAINT_CONTEXT_PENDING_REVIEW' if native['scope_status']=='RETAINED_CONSTRAINT_CONTEXT_HYPOTHESIS'
                        else 'READABLE_UNSCOPED_CONTEXT_ONLY')
            elif any(r.get('url')==url and name in r.get('candidates',[]) for r in failures):
                status='RETRYABLE_TRANSPORT_ERROR'
            else:
                status='NO_READABLE_PACKET_HOLD'
            native_transport_outcomes.append({'task_id':receipt['task_id'],'candidate':name,
                'lead_id':receipt['lead_id'],'request_fingerprint':receipt['request_fingerprint'],
                'url':url,'source_kind':kind,'body_sha256':page['text_sha256'] if readable else None,
                'status':status,'authority':'TRANSPORT_ONLY_NOT_REVIEW_NOT_CANDIDATE_VERDICT'})
    screened={r['candidate'] for r in screen_receipts if r['status']=='LEXICAL_MATCH_ONLY' and r['own_question']}
    packets={(r['candidate'],r['kind'],r['phrase'].lower()) for r in screen_receipts
             if r['status']=='LEXICAL_MATCH_ONLY' and r['own_question']}
    return dict(plan,search_cache=rows,pages=list(saved.values()),
                native_source_search_receipts=native_receipts,native_direct_source_receipts=direct_receipts,
                **({'native_direct_transport_outcomes':native_transport_outcomes} if plan.get('native_only') is True else {}),
                recovery_read_count=len(recovery),recovery_receipts=recovery_receipts,
                candidate_pages={name:sorted(urls) for name,urls in candidate_pages.items()},
                prepared_candidate_count=len(candidate_pages),transport_ready_candidate_count=len(candidate_pages),
                question_screen_receipts=screen_receipts,question_screened_candidate_count=len(screened),
                question_screened_packet_count=len(packets),question_screen_authority=SCREEN_AUTHORITY,
                decision_evidence_ready_candidate_count=None,decision_evidence_readiness='NOT_VERIFIED',
                attempted_queries=len(rows),
                retrieval_errors=failures+list(getattr(sources,'errors',[])),
                authority='UNTRUSTED_PREPARED_SOURCE_TEXT_REQUIRES_EXACT_QUOTE_AND_SCOPE_ADMISSION')


def parse_page(markup):
    import runtime
    parser=runtime.Text();parser.feed(markup)
    everything=' '.join(' '.join(parser.parts).split());body=parser.full()
    return body if len(body)*4>len(everything) else everything


def capture_effective_ledger(state, output):
    """Private exact effective ledger for coordinator's original CPU bundle.
    Only a new owner-only file may be written; never overwrite a canonical
    ledger or existing receipt. The protected coordinator owns authorization.
    """
    output=Path(output)
    parent=output.parent.stat()
    if parent.st_uid!=os.getuid() or parent.st_mode & 0o077 or not stat.S_ISDIR(parent.st_mode):
        raise ValueError('effective ledger capture requires existing owner-only directory')
    data=(json.dumps(state,indent=2,ensure_ascii=False)+'\n').encode()
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return hashlib.sha256(data).hexdigest()


def connector_copy_for_preflight(state, origin_paths, catalog_path, envelope):
    """Attach scoped retained discovery metadata only to exact effective input.

    Metadata is bound to original raw ledger and catalog bytes. A merged/newer
    ledger or merely equal-looking JSON must not silently adopt a stale task.
    The existing importer re-evaluates the selected native frontier; no source
    body, decision fact or authority is admitted by this preparation.
    """
    from connector_discovery_import import import_targeted_connector_leads
    if not isinstance(envelope,dict):
        raise ValueError('explicit connector envelope required')
    wanted=envelope.get('ledger_sha256')
    for path in origin_paths:
        path=Path(path)
        if not path.is_file():
            continue
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=wanted:
            continue
        if json.loads(raw)!=state:
            raise ValueError('connector envelope belongs to a different effective starting ledger')
        return import_targeted_connector_leads(raw,Path(catalog_path).read_bytes(),envelope)
    raise ValueError('no exact original starting ledger bytes for connector envelope')


def main():
    import gpu_session
    p=argparse.ArgumentParser()
    p.add_argument('--state',type=Path,default=gpu_session.LEDGER)
    p.add_argument('--prior');p.add_argument('--output',type=Path,required=True)
    p.add_argument('--effective-ledger-output',type=Path,help='optional new owner-only exact starting ledger capture for private CPU review adapter')
    p.add_argument('--connector-envelope',type=Path,help='explicit exact-ledger prior native metadata, CPU-only default prepare')
    p.add_argument('--native-only',action='store_true',help='restrict private CPU transport to exact native selected questions; never fall back to broad searches')
    p.add_argument('--focus',type=Path,help='exact ledger-bound Codex focus manifest; optional, not qualification')
    p.add_argument('--fetch',action='store_true');p.add_argument('--max-queries',type=int,default=36)
    p.add_argument('--min-prepared',type=int,default=0,help='minimum candidate count; rental requires verified decision-ready packets')
    p.add_argument('--transport-only',action='store_true',help='CPU-only diagnostic; explicitly NOT a rental authorization')
    p.add_argument('--prepared-bundle',type=Path,help='reuse the exact CPU-only bundle; do not fetch again')
    p.add_argument('--review-comment-id',type=int,help='authenticated review receipt in V4')
    p.add_argument('--review-issue',type=int,default=2)
    p.add_argument('--min-screened',type=int,default=0,help='optional diagnostic floor for candidates with matching question text; NOT semantic evidence and not a stand-alone readiness gate')
    args=p.parse_args()
    state,_=gpu_session.starting_ledger(json.loads(args.state.read_text()),args.prior)
    if args.native_only and (not args.transport_only or args.focus or args.prepared_bundle or not args.effective_ledger_output):
        raise ValueError('native-only requires private effective capture in default CPU-only transport preparation')
    if args.connector_envelope:
        if not args.transport_only or args.focus or args.prepared_bundle or not args.effective_ledger_output:
            raise ValueError('connector envelope requires private effective capture in default CPU-only transport preparation')
        paths=[args.state]
        if args.prior:paths.append(Path(args.prior)/gpu_session.LEDGER.name)
        state,connector_receipt=connector_copy_for_preflight(state,paths,gpu_session.CATALOG,
                                                           json.loads(args.connector_envelope.read_bytes()))
        # Count-only diagnostics; no raw source or decision evidence.
        print(json.dumps({'authority':connector_receipt['authority'],
                          'new_retained_connector_leads':len(connector_receipt['new_lead_ids']),
                          'connector_metadata_receipts':len(connector_receipt['receipt_ids'])}))
    if args.effective_ledger_output:
        reserved={args.state.resolve(),args.output.resolve(),(args.output.parent/'native-source-resume.json').resolve()}
        reserved.update(p.resolve() for p in (args.focus,args.prepared_bundle,args.connector_envelope) if p)
        if args.effective_ledger_output.resolve() in reserved:
            raise ValueError('effective ledger output must be separate from all input and output packets')
        capture_effective_ledger(state,args.effective_ledger_output)
    focus=json.loads(args.focus.read_text()) if args.focus else None
    catalog=json.loads(gpu_session.CATALOG.read_text())['sources'] if focus is None else None
    plan_started=time.monotonic()
    plan=prepare_plan(state,market_sources.catalogue(),focus,native_catalog=catalog,native_only=args.native_only)
    plan_seconds=time.monotonic()-plan_started
    if args.prepared_bundle:
        result=json.loads(args.prepared_bundle.read_text())
        if result.get('ledger_fingerprint')!=fingerprint(state):raise SystemExit('reviewed preparation belongs to a different starting ledger')
        if result.get('focus')!=plan.get('focus'):raise SystemExit('prepared source packet belongs to a different focus receipt')
    else:
        if args.fetch:
            source_init_started=time.monotonic()
            source_client=market_sources.Sources()
            source_init_seconds=time.monotonic()-source_init_started
            collect_started=time.monotonic()
            result=collect(plan,source_client,parse_page,max_queries=min(80,max(1,args.max_queries)))
            collect_seconds=time.monotonic()-collect_started
            # Side-channel count/time only, outside exact fingerprinted review
            # packets. Aggregate worker times overlap; do not add them to wall.
            print(json.dumps({'protocol':'gb2_cpu_preflight_transport_timing_v1',
                              'authority':'LOCAL_PHASE_WALL_SECONDS_AND_OVERLAPPING_RULE_ATTEMPTS_NOT_COMMERCIAL_READINESS',
                              'plan_wall_seconds':round(plan_seconds,6),
                              'source_init_wall_seconds':round(source_init_seconds,6),
                              'collect_wall_seconds':round(collect_seconds,6),
                              'generic_index':source_client.index_snapshot_metrics(),
                              'robots':source_client.robots_snapshot_metrics()}))
        else:
            result=plan
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    if args.fetch and not args.prepared_bundle and focus is None and result.get('native_source_search_receipts'):
        import native_source_resume
        import runtime
        restarted=native_source_resume.resume(state,result,catalog)
        target=args.output.parent/'native-source-resume.json'
        if target.resolve() in (args.state.resolve(),args.output.resolve()):
            raise ValueError('native resume requires separate output')
        runtime.persist_state(target,restarted)
    print(json.dumps({k:result.get(k) for k in ('query_count','prepared_candidate_count','transport_ready_candidate_count',
        'question_screened_candidate_count','question_screened_packet_count','question_screen_authority','decision_evidence_ready_candidate_count','decision_evidence_readiness','attempted_queries','authority')}))
    try:
        check_counts(result,args.min_prepared,args.min_screened)
        if args.min_prepared and not args.transport_only:
            response=authority=None
            if args.review_comment_id:
                from review_authority import authenticated_response
                response,authority=authenticated_response(args.review_comment_id,issue_number=args.review_issue)
            count=require_decision_readiness(result,args.min_prepared,response)
            print(json.dumps({'decision_evidence_readiness':'AUTHENTICATED_REVIEW','decision_evidence_ready_candidate_count':count,'review_identity':authority}))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

if __name__=='__main__':main()
