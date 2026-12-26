"""CPU-only packet partition and local response reassembly for existing reviewer.

The original protected request remains immutable. Opaque quote indexes stay
with the CPU coordinator, not in judgment packets; the established protected
gate's local quote-check helper and control verifier must be supplied. This
is transport preparation, not source admission, reviewer authentication,
a new review mechanism, or a mandate to use multiple reviewers.
"""
from goal4_reviewed_worklist import plan_pending_review, fingerprint
from reviewed_source_priority import DECISIONS

PACKET='gb2_review_judgment_packet_v1'
FRAGMENT='gb2_review_fragment_v1'

def make_review_packets(request, *, reviewers, expected_request_fingerprint):
    """Assign original item+batch slots without copying opaque quote indexes."""
    plan=plan_pending_review(request,reviewers=reviewers,
                             expected_request_fingerprint=expected_request_fingerprint)
    if (not isinstance(request.get('instructions'),str) or not request['instructions'].strip()
        or request.get('response_protocol')!='gb2_codex_external_review_v1'):
        raise ValueError('missing exact reviewer instructions or response protocol')
    packets=[]
    for w in plan['workers']:
        assigned=[slot for group in w['source_groups'] for slot in group['slots']]+w['calibration_slots']
        slots=[]
        for s in sorted(assigned,key=lambda x:(x['batch'],x['item'])):
            q=request['batches'][s['batch']][s['item']]
            if fingerprint(q)!=s['item_fingerprint']:
                raise ValueError('exact assigned question changed')
            slots.append({'batch':s['batch'],'item':s['item'],'question':q,
                          'question_fingerprint':s['item_fingerprint']})
        packets.append({'protocol':PACKET,'authority':'JUDGMENT_INPUT_ONLY_NOT_ADMISSION',
                        'worker_slot':w['worker_slot'],'request_fingerprint':expected_request_fingerprint,
                        'run_context':plan['run_context'],'bundle_fingerprint':plan['bundle_fingerprint'],
                        'ledger_fingerprint':plan['ledger_fingerprint'],'instructions':request['instructions'],
                        'slots':slots,
                        'local_quote_check_required':True,
                        'commercial_qualification':False,'rental_authorized':False})
    return packets

def assemble_response(request, packets, fragments, *, expected_request_fingerprint,
                      quote_matches_index, verify_control_batch):
    """Reassemble exactly one original-shaped response, not submit/authenticate it.

    Positive non-control quotes go through the existing protected quote-index
    CPU diagnostic; all calibration copies go through the existing verifier.
    Semantic judgment remains independent and the protected original-body
    verifier, reviewer identity and run binding remain authoritative.
    """
    if (not isinstance(packets,list) or not isinstance(fragments,list)
        or not callable(quote_matches_index) or not callable(verify_control_batch)):
        raise ValueError('missing original packet set or existing CPU checks')
    expected=make_review_packets(request,reviewers=len(packets),
                                 expected_request_fingerprint=expected_request_fingerprint)
    if packets!=expected:
        raise ValueError('judgment packet set changed after exact assignment')
    by_fp={fingerprint(p):p for p in packets}
    seen=set(); slots={}; checked=0
    for f in fragments:
        if (not isinstance(f,dict) or set(f)!={'protocol','packet_fingerprint','decisions'}
            or f['protocol']!=FRAGMENT or not isinstance(f['packet_fingerprint'],str)
            or f['packet_fingerprint'] not in by_fp or f['packet_fingerprint'] in seen
            or not isinstance(f['decisions'],list)):
            raise ValueError('missing, duplicate or foreign response fragment')
        seen.add(f['packet_fingerprint'])
        packet=by_fp[f['packet_fingerprint']]
        assigned={(s['batch'],s['item']):s['question'] for s in packet['slots']}
        local=set()
        for row in f['decisions']:
            if (not isinstance(row,dict) or set(row)!={'batch','item','decision'}
                or type(row['batch']) is not int or type(row['item']) is not int):
                raise ValueError('malformed original-slot response')
            key=(row['batch'],row['item'])
            if key not in assigned or key in local or key in slots:
                raise ValueError('duplicate, foreign or reassigned review slot')
            q=assigned[key];d=row['decision']
            if (not isinstance(d,dict) or set(d)!={'id','decision','quote','reason'}
                or not all(isinstance(v,str) for v in d.values()) or d['id']!=q['id']
                or d['decision'] not in DECISIONS | {'INSUFFICIENT'} or len(d['reason'].split())<4 or len(d['reason'])>600):
                raise ValueError('malformed exact review decision')
            if d['decision']=='INSUFFICIENT':
                if d['quote'].strip():raise ValueError('insufficient result must not assert quote')
            elif not q['id'].startswith('control-'):
                if quote_matches_index(request,q,d['quote']) is not True:
                    raise ValueError('existing CPU quote precheck refused exact source span: '+q['id'])
                checked+=1
            local.add(key);slots[key]=d
        if local!=set(assigned):
            raise ValueError('fragment did not cover every assigned original slot')
    if seen!=set(by_fp):
        raise ValueError('not every original judgment packet was returned')
    responses=[]
    for i,batch in enumerate(request['batches']):
        answers=[slots[(i,j)] for j in range(len(batch))]
        # The existing verifier is responsible for the original calibration
        # contents, including positive exact quote. Never merge control copies.
        verify_control_batch({'decisions':[d for d in answers if d['id'].startswith('control-')]})
        responses.append({'decisions':answers})
    response={'protocol':request['response_protocol'],'context':request['context'],
              'bundle_fingerprint':request['bundle_fingerprint'],
              'request_fingerprint':expected_request_fingerprint,'responses':responses}
    return {'protocol':'gb2_review_response_assembly_v1',
            'authority':'LOCAL_TRANSPORT_PREFLIGHT_ONLY_NOT_AUTHENTICATED_REVIEW',
            'response':response,'positive_quote_prechecks':checked,
            'review_authenticated':False,'commercial_qualification':False,
            'paid_ready_count':0,'rental_authorized':False}
