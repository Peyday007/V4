"""Credential-free preparation of *deferred* work for a fresh GB2 source packet.

This producer uses the exact starting ledger and the existing source/task
contracts. It does not authenticate a reviewer, fetch a source, establish an operator
commercial fact, complete an economic prerequisite or admit hard judgment.
The caller may pass its proposals to exclusive_task_replay after separately
pinning the new manifest. Keep the quote-bearing output in the private worker.
"""
import argparse
import json
import re
from pathlib import Path
import sys

import commercial_screen
from baseline import typed_quantities
import investigation as inv
from exclusive_task_replay import (_pinned_json, MAX_FILE, MAX_MANIFEST,
                                   MAX_SOURCE_REQUEST, MAX_TOTAL)
from exclusive_task_review import PREREQUISITES, stage
from research_preflight import focus_entries
from reviewed_source_priority import fingerprint, flat

MANIFEST_PROTOCOL = 'gb2_exclusive_task_prepare_inputs_v1'
RESULT_PROTOCOL = 'gb2_exclusive_task_free_preparation_v1'
ROLES = ('ledger', 'focus', 'source_request', 'source_response', 'source_summary')
MAX_LEDGER = 64 * 1024 * 1024


def _strings(value):
    return list(value) if isinstance(value, list) and all(isinstance(x, str) for x in value) else None


# Whole-span literal policy extraction only. No source/business names are
# selected here, and no applicant role, qualifying sale, clearing time or
# price/cost applicability is inferred. Other clauses remain open; in
# particular, do not lift a percent out of a multi-amount/conditional quote.
_MARKETPLACE_FEE = re.compile(
    r"Our Marketplace Fee is calculated as a (?P<rate>[0-9]{1,3}(?:\.[0-9]{1,4})?)% cut from the "
    r"(?P<basis>total amount paid by the Customer for the Services)\.", re.I)
_HELD_PREPAYMENT = re.compile(
    r"The (?P<instrument>[A-Za-z][A-Za-z ]{1,50}) is a [1-9][0-9]?-digit code that "
    r"(?P<condition>holds your prepaid funds until the job has been completed)\.", re.I)
_ADVANCE_APPROVAL = re.compile(
    r"(?P<condition>Where approved in advance by the Client in the Chat Thread for the Task), "
    r"(?P<role>[A-Za-z][A-Za-z ]{1,40}) (?P<permission>may engage assistants, helpers, subcontractors or other personnel)\.?", re.I)
_ASSISTANT_REGISTRATION = re.compile(
    r"All Assistants must be registered as a (?P<registered_role>[A-Za-z][A-Za-z ]{1,40}) through the "
    r"(?P<platform>[A-Za-z][A-Za-z0-9 ]{1,60}) Platform and follow our identity policy\.?", re.I)
_OWNER_INSURANCE = re.compile(
    r"Owners are not required to carry insurance to list their gear on (?P<platform>[A-Za-z][A-Za-z0-9 ]{1,60})\.", re.I)
_RENTAL_COVERAGE = re.compile(
    r"All rentals require some type of coverage\. (?P<options>Other coverage options include [A-Za-z, -]{1,100})\.", re.I)


def _literal_policy(receipt):
    """Extract only the explicit source-stated proposition and its own scope.

    The protected receipt already binds the entire exact quote. An extraction
    is a reusable source-policy reference, not verification of current operator
    applicability, compliance, monetary incidence, or paid demand.
    """
    if receipt['source_review_decision'] != 'ANSWERS_QUESTION':
        return None
    q=receipt['quote']
    m=_MARKETPLACE_FEE.fullmatch(q)
    if m:
        quantities=typed_quantities(q)
        if len(quantities)!=1:
            return None
        rate,unit=next(iter(quantities))
        if unit!='percent' or not 0<=rate<=100:
            return None
        fields={'type':'marketplace_fee_percent','percent':format(rate,'f'),'basis':m['basis']}
    elif m:=_HELD_PREPAYMENT.fullmatch(q):
        fields={'type':'prepayment_hold_condition','instrument':m['instrument'],'condition':m['condition']}
    elif m:=_ADVANCE_APPROVAL.fullmatch(q):
        fields={'type':'assistant_permission_condition',**m.groupdict()}
    elif m:=_ASSISTANT_REGISTRATION.fullmatch(q):
        fields={'type':'assistant_registration_requirement',**m.groupdict(),'condition':'follow our identity policy'}
    elif m:=_OWNER_INSURANCE.fullmatch(q):
        fields={'type':'owner_listing_insurance_not_required',**m.groupdict(),'scope':'listing gear only'}
    elif m:=_RENTAL_COVERAGE.fullmatch(q):
        fields={'type':'rental_coverage_required','scope':'rentals; owner obligations not stated',**m.groupdict()}
    else:
        return None
    return {'question_id':receipt['question_id'],'quote_sha256':receipt['quote_sha256'],
            'source_sha256':receipt['source_sha256'],'source_url':receipt['source_url'],
            'authority':'LITERAL_SOURCE_POLICY_ONLY_OPERATOR_APPLICABILITY_UNPROVEN',**fields}


def _literal_finding(receipt, extracted):
    if extracted is None:
        return 'Exact reviewed context only; extraction and applicability open: '+receipt['quote']
    # Put the extracted fields inside the existing task proposal fingerprint,
    # not just in the private preparation record. The original exact quote
    # remains visible for independent challenge.
    fields={k:v for k,v in extracted.items() if k not in ('question_id','quote_sha256','source_sha256','source_url','authority')}
    return 'Literal source-policy reference; operator applicability open: '+json.dumps(fields,sort_keys=True,ensure_ascii=False)+'; exact quote: '+receipt['quote']


def _historical_context(name, book, pairs, target):
    """Guarded historical economics is scheduling context, never fresh proof."""
    candidate = book['candidates'][name]
    prior = book.get('dossiers', {}).get(name, [])
    compatible = inv.compatible_dossiers(candidate, prior)
    current = compatible[-1] if compatible else None
    # Use the same guarded view as CPU preparation, not old verdict arithmetic.
    shown = inv.summary(name, candidate, compatible, source_history=prior)
    frame = (current or {}).get('frame') or {}
    same_scope = bool(pairs and len(pairs) == 1 and frame.get('customer') and frame.get('job')
                      and (flat(frame['customer']), flat(frame['job'])) == tuple(flat(x) for x in pairs[0]))
    computed = shown.get('computed') or {}
    screen = commercial_screen.assessment(dict(candidate, name=name), prior)
    datum = screen['dimensions'][target]
    # These are historic pointers, not admitted facts for the fresh request.
    return {'authority': 'RETAINED_SCHEDULING_CONTEXT_ONLY_NOT_FRESH_PREREQUISITE_PROOF',
            'candidate_fingerprint': fingerprint(candidate),
            'compatible_dossier_count': len(compatible), 'retained_dossier_count': len(prior),
            'latest_compatible_dossier_fingerprint': fingerprint(current) if current else None,
            'historical_frame': {k:frame.get(k) for k in ('customer','job','business')},
            'historical_frame_matches_source_scope': same_scope,
            'economic_context': {'guarded_result_present': bool(computed),
                'unknown_input_names': _strings(computed.get('unknown')),
                'assumed_input_names': _strings(computed.get('assumed')),
                'buyer_price_hold': bool(shown.get('buyer_price_hold')),
                'automatic_cost_profile_hold': shown.get('automatic_cost_profile_hold'),
                'scope_hold': shown.get('scope_hold'),
                'unit': shown.get('unit')},
            'target_dimension': target, 'target_dimension_historical_lead_ids': datum['finding_ids'],
            'target_dimension_historical_lead_count': datum['finding_count'],
            'dimension_count': len(screen['dimensions']),
            'dimensions_without_retained_leads': [k for k,v in screen['dimensions'].items() if not v['finding_count']]}


def _build_drafts(book, initial, by_id):
    """Reuse deterministic draft content for different exact scoped inputs."""
    proposals, records = {}, {}
    for item in initial['items']:
        name = item['candidate']
        question = item['focus_question']
        reviewed = item['reviewed_source_receipts']
        missing = item['unanswered_source_question_ids']
        ids = [r['question_id'] for r in reviewed]
        assigned = [by_id[i] for i in sorted(ids+missing)]
        # Source '?' from a different buyer/job is not comparable. Do not
        # choose one scope on behalf of the operator, or merge their facts.
        pairs = sorted({(q['buyer'], q['transaction']) for q in assigned})
        historical = _historical_context(name, book, pairs, question['decision_target'].removeprefix('dimension_'))
        econ = historical['economic_context']
        next_steps = [question['to_learn']]
        if not historical['historical_frame_matches_source_scope']:
            next_steps.append('Resolve exact buyer, transaction and operator-role comparability before using historic economics.')
        if missing:
            next_steps.append('Resolve or independently disposition each unanswered source question ID; do not silently drop it.')
        if econ['unknown_input_names'] or econ['assumed_input_names']:
            next_steps.append('Resolve listed retained unknown/assumed cost or revenue inputs in the same transaction scope; never treat them as zero.')
        else:
            next_steps.append('Establish matched transaction receipts, costs, obligations and payment timing; no arithmetic completeness inferred.')
        if len(pairs) != 1:
            next_steps.insert(0, 'Resolve absent or competing buyer/transaction scopes before preparing one exact proposal.')
        extracted = {r['question_id']:v for r in reviewed if (v:=_literal_policy(r)) is not None} if len(pairs)==1 else {}
        records[name] = {'focus_question': question,
            'literal_extractions': list(extracted.values()),
            'source_scopes': [{'buyer':b,'transaction':t,
                'question_ids':[q['id'] for q in assigned if (q['buyer'],q['transaction'])==(b,t)]} for b,t in pairs],
            'reviewed_sources': [{k:r[k] for k in ('question_id','source_sha256','source_url','quote_sha256','source_review_decision')} for r in reviewed],
            'unanswered_source_question_ids': missing, 'historical_context': historical,
            'next_free_prerequisites': next_steps, 'draft_created': len(pairs)==1,
            'route': 'DEFER_FREE_OR_EXTERNAL_WORK'}
        if len(pairs) != 1:
            continue
        buyer, transaction = pairs[0]
        # A complete *source-literal* extraction is distinct from completing
        # scope, calculation, or the decision prerequisite. Unanswered source
        # questions remain separately unresolved even when each accepted span
        # has an explicit literal proposition.
        results = {
            'scope':'Current source buyer/transaction labels retained. Operator-role comparability and permissions remain unestablished.',
            'literal_fact_extraction':'Exact accepted source spans retained as context. Structured facts, role and transaction applicability still require extraction and review.',
            'deterministic_calculation':'Guarded historic input names, including missing-list state, are preserved in the bound record. Current matched calculation not established.',
            'decision_prerequisites':'Resolve the exact focus question and material commercial prerequisites; no readiness inferred from source admission or historical status.'}
        complete_literal = bool(ids) and len(extracted)==len(ids)
        if complete_literal:
            results['literal_fact_extraction']='All accepted spans have exact structured source-policy references; operator applicability and unanswered questions remain open.'
        proposals[name] = {'buyer':buyer, 'transaction':transaction, 'focus_question':question,
            'decision_options':['Continue the exact current scope after free prerequisites are resolved.',
                                'Hold this exact scope and preserve unresolved work.'],
            'required_output':'Resolve exact scoped source facts, operator role, calculation and decision prerequisites; retain unresolved constraints.',
            'why_not_free':'No exclusive paid judgment justified by this preparation; continue free or external evidence work.',
            'literal_facts':[{'question_id':r['question_id'],'quote_sha256':r['quote_sha256'],
                              'finding':_literal_finding(r,extracted.get(r['question_id'])),
                              'role':'USED' if r['question_id'] in extracted else 'DEFERRED_WITH_REASON'} for r in reviewed],
            'prerequisites':[{'name':k,'status':'SATISFIED' if k=='literal_fact_extraction' and complete_literal else 'MISSING',
                              'source_question_ids':ids,'result':results[k]} for k in PREREQUISITES],
            'unaccepted_source_dispositions':[{'question_id':i,'status':'UNRESOLVED','reason':'Not admitted in exact source review; materiality and scope unresolved.'} for i in missing],
            'unresolved':[{'kind':'FREE_FACT','question':question['to_learn'],
                           'decision_effect':'Could change commercial decision; exhaust available cheap evidence or record an external hold.'}]}
    return proposals, records


def prepare(ledger, focus, source_request, source_response, source_summary, *, ledger_sha256=None):
    """Produce exact source-bound free-work drafts; all candidates stay deferred.

    A post-run or other live ledger must never be substituted for the exact
    starting ledger of the source packet. To continue from a newer ledger,
    create a new scoped focus/source packet using the existing preparation path.
    """
    scoped = focus_entries(ledger, focus)
    if focus.get('ledger_sha256') is not None and focus['ledger_sha256'] != ledger_sha256:
        raise ValueError('focus raw ledger SHA256 does not match starting ledger')
    book = ledger['investigations']
    outside = focus.get('other_candidates')
    if (not isinstance(outside, list) or any(not isinstance(x,dict) or not isinstance(x.get('candidate'),str) for x in outside)
        or len({x['candidate'] for x in outside}) != len(outside)
        or set(scoped) & {x['candidate'] for x in outside}
        or set(scoped) | {x['candidate'] for x in outside} != set(book['candidates'])):
        raise ValueError('focus does not preserve exact starting-ledger candidate partition')
    # Stage with no proposals to validate the existing source scope and identity
    # contract before deriving any draft. Authentication remains V5's job.
    initial = stage(focus, source_request, source_response, source_summary, {})
    by_id = {q['id']:q for batch in source_request['batches'] for q in batch
             if isinstance(q.get('id'),str) and q.get('candidate') in scoped}
    proposals, records = _build_drafts(book, initial, by_id)
    # The existing stage contract independently detects unbound/duplicate or
    # incomplete drafts. This producer must never create an eligible task.
    packet = stage(focus, source_request, source_response, source_summary, proposals)
    if packet['counts']['proposed'] or packet['counts']['paid_ready']:
        raise ValueError('free preparation must not grant paid or reviewer authority')
    for item in packet['items']:
        records[item['candidate']].update(task_id=item['task_id'], deferred_reasons=item['deferred_reasons'])
    return {'protocol':RESULT_PROTOCOL, 'authority':'FREE_PREREQUISITE_PREPARATION_ONLY_NOT_AUTHENTICATION_OR_QUALIFICATION',
            'ledger_fingerprint':focus['ledger_fingerprint'], 'ledger_sha256':ledger_sha256,
            'focus_fingerprint':packet['focus_fingerprint'], 'source_request_fingerprint':packet['source_request_fingerprint'],
            'source_response_fingerprint':packet['source_response_fingerprint'], 'source_summary_fingerprint':packet['source_summary_fingerprint'],
            'task_packet_fingerprint':fingerprint(packet), 'counts':{**packet['counts'],'free_drafts':len(proposals)},
            'proposals':proposals, 'records':records, 'outside_focus':packet['outside_focus'],
            'requires_task_review':False, 'reviewer_authenticated':False,
            'commercial_qualification':False, 'rental_authorized':False}


def replay(directory, manifest_sha256):
    """Reuse existing bounded exact-byte reader; no source access or credentials."""
    directory = Path(directory)
    manifest,_ = _pinned_json(directory, 'prepare-manifest.json', manifest_sha256, MAX_MANIFEST)
    if set(manifest) != {'protocol','artifacts'} or manifest['protocol'] != MANIFEST_PROTOCOL:
        raise ValueError('exact free preparation manifest required')
    artifacts = manifest['artifacts']
    if not isinstance(artifacts,dict) or set(artifacts) != set(ROLES):
        raise ValueError('exact free preparation input roles required')
    inputs = {}
    total = 0
    for role in ROLES:
        limit = MAX_LEDGER if role == 'ledger' else MAX_SOURCE_REQUEST if role == 'source_request' else MAX_FILE
        # Ledger has a separate bounded budget; source roles retain the existing
        # task replay aggregate/role caps and the existing strict JSON decoder.
        if role != 'ledger':
            limit = min(limit, MAX_TOTAL-total)
        obj,size = _pinned_json(directory, role+'.json', artifacts[role], limit)
        inputs[role] = obj
        if role != 'ledger':
            total += size
    result = prepare(*(inputs[role] for role in ROLES), ledger_sha256=artifacts['ledger'])
    return {**result,'manifest_sha256':manifest_sha256,'artifact_sha256':artifacts}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input_dir'); parser.add_argument('manifest_sha256')
    args=parser.parse_args(argv)
    try:
        result=replay(args.input_dir,args.manifest_sha256)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):
        print('free preparation refused: invalid, oversized or unbound input',file=sys.stderr)
        return 1
    print(json.dumps(result,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
