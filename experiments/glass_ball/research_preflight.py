"""CPU-only preparation. Search results and raw pages are untrusted leads,
never claims, qualification receipts, or paid-model tasks. Reuse the exact
ledger and retrieval functions that the GPU session uses."""
import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import commercial_screen
import investigation as inv
import market_sources
from paid_workload import MAX_FOCUS


def fingerprint(ledger):
    return hashlib.sha256(json.dumps(ledger, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def before(ledger, when):
    """A copy without the investigations finished at or after `when`: an evaluation asks a new model the questions an
    earlier one was asked, without that one's answers. Only for a run whose ledger is thrown away."""
    if not isinstance(when,str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00',when):
        raise ValueError('evaluate_before must be a UTC time such as 2026-12-25T19:00:00+00:00')
    copy=json.loads(json.dumps(ledger))
    dossiers=copy.get('investigations',{}).get('dossiers',{})
    for name in list(dossiers):
        dossiers[name]=[d for d in dossiers[name] if d['finished_at']<when]
        if not dossiers[name]:del dossiers[name]
    return copy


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
    return rows


def _free_anchor(name, candidate, done):
    """Ask one scoped question without promoting a proposed price to evidence."""
    native = inv.prior_decision_query(dict(candidate, name=name), [], done=done)
    if native:
        return native
    business = candidate.get('business')
    if candidate.get('origin') != 'proposed' or not isinstance(business, str) or not business.strip() or not candidate.get('price_is_published_in'):
        return None
    topic = ' '.join(re.findall(r'[a-zA-Z0-9-]+', name)[:7])
    phrase = topic + ' customer price per service'
    if not topic or len(phrase) > 80 or ('web', phrase.lower()) in done:
        return None
    return {'kind':'web', 'phrase':phrase, 'decision_target':'dimension_unit_margin',
            'to_learn':'Verify the buyer, service unit and paid price. Exclude pass-through fees. Proposed scope: ' + business[:250]}


def _mapped_questions(state):
    """Recover a question from its own catalog cycle. Never credit a prior price."""
    scopes = {(c.get('source_url'), c.get('research_question')) for c in state.get('cycles', [])
              if isinstance(c,dict) and isinstance(c.get('source_url'),str)
              and isinstance(c.get('research_question'),str)}
    if not scopes:
        return {}
    rows = json.loads(Path(__file__).with_name('research-tick.json').read_text())['sources']
    questions = {}
    for row in rows:
        name = row.get('business_model')
        if (row.get('mechanism') != 'service_unit_economics' or
                state.get('commercial_model_maps',{}).get(name,{}).get('status') != 'RESEARCH_INCOMPLETE' or
                (row.get('url'),row.get('question')) not in scopes):
            continue
        topic = name.replace('_',' ')
        phrase = topic + ' provider fees per transaction'
        if len(phrase) <= 80:
            questions.setdefault(name,dict(kind='web',phrase=phrase,
                to_learn=row['question'],decision_target='dimension_unit_margin'))
    return questions


def prepare_plan(state, facts=None, focus=None):
    book=state.get('investigations', {})
    candidates=[]
    screening = commercial_screen.inventory(book)
    facts=facts or {}
    focused=focus_entries(state,focus)
    deferred={}
    held={}
    mapped=None
    for name,candidate in book.get('candidates',{}).items():
        if focused and name not in focused: continue
        entry=focused.get(name)
        prior=book.get('dossiers',{}).get(name,[])
        valid=inv.compatible_dossiers(candidate,prior)
        free_probe=None
        if not entry and not inv.priced(dict(candidate,name=name),prior):
            if not prior:
                free_probe=_free_anchor(name,candidate,inv.completed_search_keys(prior))
                if not free_probe and candidate.get('origin')=='existing_ledger':
                    if mapped is None:
                        mapped=_mapped_questions(state)
                    free_probe=mapped.get(name)
            if not free_probe:
                deferred[name]=('prior_not_eligible' if prior else 'mapped_scope_review'
                                if name in state.get('commercial_model_maps',{}) else 'missing_transaction_scope')
                continue
        latest=valid[-1] if valid else {}
        verdict=latest.get('verdict')
        reopen=inv.reopen_reason(candidate,valid,book.get('standing'))
        done=inv.completed_search_keys(prior)
        decisive=free_probe or inv.prior_decision_query(dict(candidate,name=name),valid,allow_reopen=bool(reopen),done=done)
        if not reopen and (verdict in ('ABANDONED','READY_TO_COMPARE') or verdict=='PARKED' and not decisive and not entry) and inv.current(valid):
            held[name]=verdict
            continue
        if not entry and not reopen and latest and len(inv.current(valid)) >= (3 if (latest.get('result') or {}).get('middle',0) and (latest['result']['middle'] or 0)>0 else 2) and not (decisive or inv.useful_continuation(valid)):
            held[name]='buyer_scope_unresolved' if 'not what this buyer pays' in str(latest.get('reason','')) else 'bounded_search_exhausted'
            continue
        opened={p.get('url') for d in prior for r in d.get('rounds',[]) for p in r.get('pages',[]) if not (p.get('unread') or p.get('extraction_error'))}
        # Do not claim old incompatible economic verdicts; retain exact source quotes.
        found={f['id']:inv.brief(f) for d in prior for f in d.get('findings',[]) if isinstance(f,dict) and f.get('id') and f.get('quote')}
        model=latest.get('model') or {}
        q=inv.decision_queries(decisive,lambda seen:inv.prior_decision_query(dict(candidate,name=name),valid,allow_reopen=bool(reopen),done=seen,dimension_probe=False),done) if decisive else inv.tidy_searches(model.get('next_searches'),set(done),5)
        if free_probe:
            q=[free_probe]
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
            held[name]='missing_actionable_question'
            continue
        r=inv.without_unknown_costs(dict(latest.get('result') or {}))
        candidates.append({'name':name,'commercial_screen':commercial_screen.compact(screening[name]),'verdict':verdict or 'UNINVESTIGATED','frame':latest.get('frame') or (entry or {}).get('research_frame'),
                           **({'free_anchor_only':True} if free_probe else {}),
                           'price_page':anchor,'price_page_title':candidate.get('price_page_title'),
                           'price_catalogue_lead':facts.get(price),'source_recovery_due':inv.source_recovery_due(valid),'integrity_recheck':reopen,'retained_findings':list(found.values()),
                           'decisive_gap':q[0]['to_learn'] if entry else decisive['to_learn'] if decisive else model.get('decisive_gap'),'queries':q,
                           **({'focus_question':entry['question'],'focus_sources':entry['sources'],'focus_research_frame':entry.get('research_frame')} if entry else {}),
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
    # Space CPU-only probes through the bounded first batch. Preserve recovery
    # and dependency priority, explicit focus order and the relative order of
    # established work. A proposed price source is never a verified anchor.
    anchors=[c for c in candidates if c.get('free_anchor_only')]
    if anchors:
        candidates=[c for c in candidates if not c.get('free_anchor_only')]
        anchors.sort(key=lambda c:dimension(c)=='dimension_unit_margin')
        pos=len(recovery)
        for probe in anchors:
            while pos<len(candidates) and dimension(candidates[pos]) in fatal:
                pos+=1
            candidates.insert(pos,probe)
            pos+=min(5,max(1,36//len(anchors)-1))
    if focused:
        by={c['name']:c for c in candidates}
        if set(by)!=set(focused):
            raise ValueError('a focused candidate is settled or ineligible; refresh the exact focus receipt')
        candidates=[by[n] for n in focused]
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
            **({'focus':{'manifest_fingerprint':fingerprint(focus),'names':list(focused),**({'evaluate_before':focus['evaluate_before']} if focus.get('evaluate_before') else {})}} if focused else {}),
            **({'candidate_holds':held} if held else {}),
            **({'anchor_deferrals':deferred} if deferred else {}),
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
    # Older bundles can bind two award snapshots to the first body at a URL.
    # Require the reviewed snapshot to occur in that question's own results.
    award_hits={(row['phrase'],hit['url'],hashlib.sha256(hit['text'].encode()).hexdigest())
                for row in bundle.get('search_cache',[]) if row.get('kind')=='contracts'
                for hit in row['hits'] if hit.get('kind')=='contracts' and isinstance(hit.get('text'),str)}
    entries=response.get('decisions')
    if not isinstance(entries,list):raise ValueError('missing reviewed decisions')
    accepted={}
    for r in entries:
        if not isinstance(r,dict):raise ValueError('malformed reviewed decision')
        key=tuple(r.get(k) for k in ('candidate','kind','phrase','decision_target','url','text_sha256'))
        quote=r.get('quote')
        if key not in questions or not isinstance(quote,str) or len(quote.split())<4 or inv.flat(quote) not in inv.flat(pages.get(key[-2:],'') or ''):
            raise ValueError('review quote or candidate/question/source identity does not match')
        if key[1]=='contracts' and (key[2],key[4],key[5]) not in award_hits:
            raise ValueError('award snapshot does not match the collected query result')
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
    query_attempts=[];outcomes={};recovery_receipts=[]
    query_outcomes={}
    completed_searches=set()
    prior_source_errors = len(getattr(sources, 'errors', []))
    def key(h):
        k=(h.get('kind'),h.get('url'))
        # Occupations share a table URL. An award can change between queries.
        if h.get('kind') in ('wage','contracts') and isinstance(h.get('text'),str) and h['text']:
            k+=(hashlib.sha256(h['text'].encode()).hexdigest(),)
        return k
    def associate(container,h,q):
        k=key(h)
        row=container.setdefault(k,{'page':h,'candidates':set(),'questions':{}})
        row['candidates'].update(q['candidates'])
        for name in q['candidates']:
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
        try:return q,getattr(sources,'search_preflight',sources.search)(q),None
        except (OSError,ValueError,TypeError,KeyError) as e:return q,[],str(e)[:180]
    with ThreadPoolExecutor(6) as pool:
        for q,hits,error in pool.map(find,selected):
            if error:failures.append({'query':q['phrase'],'error':error})
            # Preserve all lead choices for the model, fetch a small bounded
            # subset now. Model may still choose another page later.
            direct=[]
            for name in q['candidates']:
                c=by_candidate.get(name,{})
                fq=c.get('focus_question') or {}
                if (fq.get('kind'),fq.get('phrase','').lower())!=(q['kind'],q['phrase'].lower()):continue
                direct.extend({'kind':'web','url':r['url'],'title':'Codex identified public source','snippet':'Source lead; independently read and verify'} for r in c.get('focus_sources',[]))
            direct=list({h['url']:h for h in direct}.values())
            hits=direct+[h for h in hits if h.get('url') not in {p['url'] for p in direct}]
            rows.append({'kind':q['kind'],'phrase':q['phrase'],'hits':hits})
            observation=getattr(sources,'web_search_observation',lambda request:None)(q)
            if observation is not None:
                rows[-1]['web_search_receipt']=observation
            record_observation=getattr(sources,'record_search_observation',lambda request:None)(q)
            if record_observation is not None:
                rows[-1]['record_search_receipt']=record_observation
            ranked=inv.ranked_pages([h for h in hits if h.get('url') not in {p['url'] for p in direct}],[q],sources)
            selected_pages=direct+ranked[:max(0,pages_per_query-len(direct))]
            initial=[associate(pages,h,q) for h in selected_pages if h.get('url')]
            search_failed = (error is not None or
                             any(isinstance(item, dict) and item.get('status') == 'INCOMPLETE'
                                 for item in (observation, record_observation)))
            disposition = 'RETRIEVAL_FAILED_UNKNOWN' if search_failed else 'NO_READABLE_SOURCE_UNKNOWN'
            if not search_failed and any(isinstance(item, dict) and item.get('status') == 'COMPLETE'
                                         for item in (observation, record_observation)):
                completed_searches.add(fingerprint(q))
            query_outcomes[fingerprint(q)] = disposition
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
            h=row['page'];k=key(h)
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

        # Restore the bounded unused-lead recovery: one per attempted
        # question with no readable initial body, never another search.
        # Use the full source/body key so a distinct BLS row is not lost.
        recovery={};reused={};pending_receipts=[]
        recovered_keys = {}
        for q,initial,ranked in query_attempts:
            if not initial or any(outcomes.get(k) is not None for k in initial):continue
            receipt={'kind':q['kind'],'phrase':q['phrase'],'candidates':q['candidates'],
                     'initial_attempted_count':len(set(initial)),'status':'NO_UNUSED_SEARCH_LEAD'}
            for h in ranked:
                k=key(h)
                if not h.get('url') or k in initial or (k in outcomes and outcomes[k] is None):continue
                recovered_keys[fingerprint(q)] = k
                receipt.update(url=h['url'],source_kind=h.get('kind'))
                if len(k)==3:receipt['source_body_sha256']=k[2]
                if k in outcomes:
                    associate(reused,h,q);receipt['status']='REUSE_READABLE_BODY'
                else:
                    associate(recovery,h,q);receipt['status']='RECOVERY_READ_SELECTED'
                    pending_receipts.append((receipt,k))
                break
            recovery_receipts.append(receipt)
        for k,row in reused.items():record(row,outcomes[k],None,'reuse')
        for row,body,error in pool.map(read,recovery.values()):
            record(row,body,error,'recovery')
        for receipt,k in pending_receipts:
            receipt['status']='RECOVERY_READABLE' if outcomes[k] is not None else 'RECOVERY_FAILED'
        adapter_failures = {(row.get('kind'), row['phrase'].lower())
                            for row in getattr(sources, 'errors', [])[prior_source_errors:]
                            if isinstance(row.get('phrase'), str)}
        for q, initial, _ in query_attempts:
            question = fingerprint(q)
            recovered = recovered_keys.get(question)
            if any(outcomes.get(key) is not None for key in initial) or outcomes.get(recovered) is not None:
                query_outcomes[question] = 'READABLE_UNVERIFIED'
            elif initial or (question not in completed_searches and
                             (q['kind'], ' '.join(q['phrase'].split())[:80].lower()) in adapter_failures):
                query_outcomes[question] = 'RETRIEVAL_FAILED_UNKNOWN'
    screened={r['candidate'] for r in screen_receipts if r['status']=='LEXICAL_MATCH_ONLY' and r['own_question']}
    packets={(r['candidate'],r['kind'],r['phrase'].lower()) for r in screen_receipts
             if r['status']=='LEXICAL_MATCH_ONLY' and r['own_question']}
    return dict(plan,search_cache=rows,pages=list(saved.values()),
                recovery_read_count=len(recovery),recovery_receipts=recovery_receipts,
                candidate_pages={name:sorted(urls) for name,urls in candidate_pages.items()},
                prepared_candidate_count=len(candidate_pages),transport_ready_candidate_count=len(candidate_pages),
                question_screen_receipts=screen_receipts,question_screened_candidate_count=len(screened),
                question_screened_packet_count=len(packets),question_screen_authority=SCREEN_AUTHORITY,
                decision_evidence_ready_candidate_count=None,decision_evidence_readiness='NOT_VERIFIED',
                attempted_queries=len(rows), query_outcomes=query_outcomes,
                wage_source_metrics=(sources.wage_snapshot_metrics()
                                     if callable(getattr(sources,'wage_snapshot_metrics',None)) else None),
                web_read_metrics=(sources.web_read_metrics()
                                  if callable(getattr(sources,'web_read_metrics',None)) else None),
                retrieval_errors=failures+list(getattr(sources,'errors',[])),
                authority='UNTRUSTED_PREPARED_SOURCE_TEXT_REQUIRES_EXACT_QUOTE_AND_SCOPE_ADMISSION')


def parse_page(markup):
    import runtime
    parser=runtime.Text();parser.feed(markup)
    everything=' '.join(' '.join(parser.parts).split());body=parser.full()
    return body if len(body)*4>len(everything) else everything


def main():
    import gpu_session
    p=argparse.ArgumentParser()
    p.add_argument('--state',type=Path,default=gpu_session.LEDGER)
    p.add_argument('--prior');p.add_argument('--output',type=Path,required=True)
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
    focus=json.loads(args.focus.read_text()) if args.focus else None
    if focus and focus.get('evaluate_before'):state=before(state,focus['evaluate_before'])
    plan=prepare_plan(state,market_sources.catalogue(),focus)
    if args.prepared_bundle:
        result=json.loads(args.prepared_bundle.read_text())
        if result.get('ledger_fingerprint')!=fingerprint(state):raise SystemExit('reviewed preparation belongs to a different starting ledger')
        if result.get('focus')!=plan.get('focus'):raise SystemExit('prepared source packet belongs to a different focus receipt')
    else:
        result=collect(plan,market_sources.Sources(),parse_page,max_queries=min(80,max(1,args.max_queries))) if args.fetch else plan
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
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
