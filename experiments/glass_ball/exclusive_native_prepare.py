"""Private free-only native-selected preparation, separate from focus packets.

Consumes the complete original verified *structure* supplied by the
credential-free CPU adapter. Neither this module nor that adapter authenticates
a reviewer. Do not fabricate a focus receipt or submit a reduced review set.
The output is intentionally not an exclusive task-review request or proposal
manifest, and there is no positive task admission path.
"""
import investigation as inv
import exclusive_task_prepare as prep
from exclusive_task_review import _spec_reasons
from research_preflight import fingerprint as ledger_fingerprint
from reviewed_source_priority import fingerprint, flat, DECISIONS

PROTOCOL = 'gb2_native_exclusive_free_preparation_v1'
SCOPED = 'SCOPED_QUESTION_TRANSPORT'
UNSCOPED = 'UNSCOPED_SOURCE_TRANSPORT_ONLY'
DIRECT = 'RETAINED_DIRECT_TRANSPORT'
STATUSES = {SCOPED, UNSCOPED, DIRECT, 'NATIVE_QUERY_LENGTH_HOLD',
            'EXISTING_INVESTIGATION_GATE_HOLD', 'ALREADY_RESEARCHED_HOLD'}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _select(ledger, bundle, rows, summary):
    book=ledger['investigations']
    _require('focus' not in bundle and bundle['ledger_fingerprint']==ledger_fingerprint(ledger),
             'native bundle does not bind exact starting ledger or is explicitly focused')
    selected=bundle.get('native_decisive_source_tasks')
    _require(isinstance(selected,list) and len(selected)<=len(book['candidates']),
             'native source selection metadata required')
    candidates={c['name']:c for c in bundle['candidates']}
    declared={}
    task_ids=set()
    for row in selected:
        _require(isinstance(row,dict) and set(row)=={'candidate','task_id','status'}
                 and row['candidate'] in book['candidates'] and row['candidate'] not in declared
                 and isinstance(row['task_id'],str) and bool(row['task_id'])
                 and row['task_id'] not in task_ids and row['status'] in STATUSES,
                 'ambiguous native selection record')
        declared[row['candidate']]=row
        task_ids.add(row['task_id'])
    transported={}
    for receipt in bundle.get('native_source_search_receipts',[]):
        name=receipt.get('candidate');row=declared.get(name)
        _require(row is not None and row['status'] in (SCOPED,UNSCOPED)
                 and row['task_id']==receipt.get('task_id') and name not in transported
                 and receipt.get('authority')=='UNVERIFIED_NATIVE_DISCOVERY_METADATA_ONLY'
                 and isinstance(receipt.get('query'),str) and type(receipt.get('lead_count')) is int
                 and receipt['lead_count']>=0,
                 'unbound or duplicate native source transport receipt')
        transported[name]=receipt
    for receipt in bundle.get('native_direct_source_receipts',[]):
        name=receipt.get('candidate');row=declared.get(name)
        task=candidates.get(name,{}).get('native_decisive_task',{})
        _require(row is not None and row['status']==DIRECT and row['task_id']==receipt.get('task_id')
                 and name not in transported and receipt.get('authority')=='UNVERIFIED_NATIVE_DIRECT_TRANSPORT_ONLY'
                 and receipt.get('lead_id')==task.get('lead_id') and isinstance(receipt.get('lead_id'),str)
                 and receipt.get('url')==task.get('direct_source',{}).get('url')
                 and receipt.get('request_fingerprint')==ledger_fingerprint(task.get('request')),
                 'unbound native direct transport receipt')
        transported[name]=receipt
    _require({name for name,c in candidates.items() if 'native_decisive_task' in c}
             =={name for name,r in declared.items() if r['status'] in (SCOPED,UNSCOPED,DIRECT)},
             'native task candidates differ from native selection metadata')
    items=[]; selected_ids=set(); source_rows={}; extra={}
    admitted={r['question_sha256']:r for r in summary['accepted']}
    for name,row in declared.items():
        if row['status'] not in (SCOPED,DIRECT):
            continue
        candidate=candidates[name]; task=candidate['native_decisive_task']; request=task['request']
        if row['status']==DIRECT and task.get('scope_status') in ('UNSCOPED_SOURCE_TRANSPORT_ONLY','RETAINED_CONSTRAINT_CONTEXT_HYPOTHESIS'):
            continue
        _require(task.get('task_id')==row['task_id']
                 and task.get('scope_status')=='EXACT_RETAINED_FRAME_HYPOTHESIS'
                 and request.get('model')==name and request.get('facet') in ('brokerage_spread','service_unit_economics')
                 and isinstance(request.get('query'),str) and isinstance(request.get('question'),str)
                 and 3<=len(flat(request['query']))<=80 and bool(request['question'].strip())
                 and isinstance(candidate.get('queries'),list) and bool(candidate['queries']),
                 'native task request or scope metadata mismatch')
        prior=book.get('dossiers',{}).get(name,[])
        valid=inv.compatible_dossiers(book['candidates'][name],prior)
        frame=valid[-1].get('frame') if valid else None
        if task.get('working_frame_receipt_id'):
            from native_frame_replay import resolve
            lead=ledger.get('public_discovery_leads',{}).get(task.get('lead_id'),{})
            working=resolve(ledger,lead.get('row',{}))
            _require(row['status']==DIRECT and not prior and working is not None
                     and working['receipt_id']==task['working_frame_receipt_id']
                     and lead.get('row',{}).get('url')==task.get('direct_source',{}).get('url'),
                     'native working frame receipt no longer matches exact source and scope')
            frame=working['frame']
        _require(isinstance(frame,dict) and frame==candidate.get('frame')
                 and all(isinstance(frame.get(k),str) and frame[k].strip() for k in ('customer','job','business')),
                 'native task does not match exact retained frame')
        # Match the exact native question generated by current preflight
        # (ordinary additional questions remain outside this selection).
        question={'kind':task.get('direct_source',{}).get('kind','web'),'phrase':flat(request['query']),
            'to_learn':request['question']+
              ' Treat every price and cost in the historical frame as an unverified hypothesis; verify the same buyer, transaction, operator role and unit or explicitly contradict the assumption.',
            'decision_target':'dimension_unit_margin'}
        _require(candidate['queries'][0]==question,
                 'native first question differs from selected task request')
        if name in transported:
            _require(flat(transported[name]['query']).lower()==question['phrase'].lower(),
                     'native transport question differs from selected task')
        # All review rows were checked against the full original request,
        # body corpus and receipt before arriving here. Select exact question
        # IDs, never build a subset response or candidate-source receipt.
        matching=[]
        for q,d,quote in rows:
            if (q['candidate']==name and q['kind']==question['kind']
                and flat(q['phrase']).lower()==question['phrase'].lower()
                and q['decision_target']==question['decision_target']
                and flat(q['question'])==flat(question['to_learn'])
                and (row['status']!=DIRECT or q['url']==task.get('direct_source',{}).get('url'))):
                _require(flat(q['buyer'])==flat(frame['customer'])
                         and flat(q['transaction'])==flat(frame['job']),
                         'reviewed native question differs from exact retained scope')
                matching.append((q,d,quote))
        if matching:
            _require(name in transported, 'reviewed native question lacks matching native transport receipt')
        reviewed=[];missing=[]
        for q,d,quote in sorted(matching,key=lambda r:r[0]['id']):
            ident=q['id'];selected_ids.add(ident);source_rows[ident]=q
            if d['decision'] not in DECISIONS:
                missing.append(ident)
                continue
            reviewed.append({'question_id':ident,'buyer':q['buyer'],'transaction':q['transaction'],
                'question':q['question'],'source_sha256':q['text_sha256'],'source_url':q['url'],
                'quote_sha256':admitted[ident]['quote_sha256'],
                'quote':quote,'source_review_decision':d['decision']})
        # The shared internal draft builder uses focus_question as a field
        # name for the exact material question. It is not a focus receipt.
        items.append({'candidate':name,'focus_question':question,'reviewed_source_receipts':reviewed,
                      'unanswered_source_question_ids':missing})
        extra[name]={'native_task_id':row['task_id'],'native_request_fingerprint':fingerprint(request),
                    'retained_frame_fingerprint':fingerprint(frame),
                    'native_transport_present':name in transported}
    return items,source_rows,selected_ids,extra,declared


def prepare(ledger,bundle,request,response,summary,rows,*,ledger_sha256):
    # Only called after the CPU adapter checked the exact original artifacts.
    # Never mutate or rehash the original bundle or receipt as a new review packet.
    items,by_id,ids,extra,declared=_select(ledger,bundle,rows,summary)
    proposals,records=prep._build_drafts(ledger['investigations'],{'items':items},by_id)
    for item in items:
        name=item['candidate']; spec=proposals.get(name)
        reasons=(_spec_reasons(spec,{'question':item['focus_question']},
                              item['reviewed_source_receipts'],set(item['unanswered_source_question_ids']))
                 if spec is not None else ['NO_EXACT_REVIEWED_NATIVE_QUESTION'])
        _require(bool(reasons), 'native free preparation must not create eligible task')
        if not item['reviewed_source_receipts'] and 'NO_REVIEWED_SOURCE_SCOPE' not in reasons:
            reasons.append('NO_REVIEWED_SOURCE_SCOPE')
        records[name].update(extra[name],deferred_reasons=sorted(set(reasons)))
        records[name]['native_question']=records[name].pop('focus_question')
        if spec is not None:
            # Distinct output cannot impersonate a focused explicit task
            # proposal. Do not provide it as a source/task review submission.
            spec['native_question']=spec.pop('focus_question')
    outside={name:{'native_selection_status':declared[name]['status'] if name in declared else None}
             for name in ledger['investigations']['candidates'] if name not in records}
    excluded=[q['id'] for q,_,_ in rows if q['id'] not in ids]
    _require(len(ids)+len(excluded)==len(rows), 'native selection lost source question IDs')
    output={'protocol':PROTOCOL,'authority':'PRIVATE_NATIVE_FREE_PREPARATION_ONLY_NOT_REVIEW_OR_QUALIFICATION',
            'ledger_fingerprint':bundle['ledger_fingerprint'],'ledger_sha256':ledger_sha256,
            'bundle_fingerprint':fingerprint(bundle),'source_request_fingerprint':fingerprint(request),
            'source_response_fingerprint':fingerprint(response),'source_summary_fingerprint':fingerprint(summary),
            'native_selection_rows':bundle['native_decisive_source_tasks'],
            'native_selected_source_question_ids':sorted(ids),'other_source_question_ids':excluded,
            'counts':{'native_scoped':len(records),'outside_native':len(outside),
                      'selected_source_questions':len(ids),'other_source_questions':len(excluded),
                      'free_drafts':len(proposals),'proposed':0,'paid_ready':0},
            'records':records,'native_free_drafts':proposals,'outside_native':outside,
            'requires_task_review':False,'reviewer_authenticated':False,
            'commercial_qualification':False,'rental_authorized':False}
    return {**output,'native_preparation_fingerprint':fingerprint(output)}
