"""Bounded routing of independently reviewed source snapshots.

Caller MUST verify the protected review gate separately. These files do not
authenticate a reviewer or approve a rental, source claim, or candidate.
"""
import hashlib
import json
import re

KEYS = ('candidate', 'kind', 'phrase', 'decision_target', 'url', 'text_sha256')
DECISIONS = {'ANSWERS_QUESTION', 'CONTRADICTS_ASSUMPTION'}

# Separate structural routing for native free preparation. This authority is
# never accepted on ordinary or focused research dispatch. Authentication is
# still owned by the protected coordinator, not by this consumer.
FREE_PREP_AUTHORITY = 'PROTECTED_AUTHENTICATED_NATIVE_CPU_PREPARE_ONLY_NOT_QUALIFICATION_OR_RENTAL'
FREE_PREP_MODE = 'NATIVE_CPU_PREPARE_ONLY'
NORMAL_AUTHORITY = 'PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION'


def _routing_authority(summary, native_prepare_only):
    if summary.get('authority') == NORMAL_AUTHORITY:
        return (summary.get('gate_status') == 'PASS'
                and 'gate_mode' not in summary)
    count = summary.get('ready_candidate_count')
    return (native_prepare_only is True
            and summary.get('authority') == FREE_PREP_AUTHORITY
            and summary.get('gate_mode') == FREE_PREP_MODE
            and summary.get('rental_authorized') is False
            and type(summary.get('paid_ready')) is int
            and summary['paid_ready'] == 0
            and type(count) is int and count >= 0
            and summary.get('gate_status') ==
                ('PASS' if count >= 6 else 'INSUFFICIENT_DECISION_EVIDENCE'))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()

def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, ensure_ascii=False))

def flat(s):
    return ' '.join(str(s or '').split())

def is_hash(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)

class ReviewedSources:
    def __init__(self, bundle, request, summary, *, native_prepare_only=False):
        self.rows = []
        if (not isinstance(bundle, dict) or not isinstance(request, dict) or not isinstance(summary, dict)
            or bundle.get('protocol') != 'gb2_cpu_preflight_v1'
            or request.get('protocol') != 'gb2_codex_review_request_v1'
            or summary.get('protocol') != 'gb2_protected_codex_preflight_v2'
            or not _routing_authority(summary, native_prepare_only)
            or not request.get('context') or request['context'] != summary.get('run_context')
            or not is_hash(bundle.get('ledger_fingerprint'))
            or bundle['ledger_fingerprint'] != request.get('ledger_fingerprint')
            or bundle['ledger_fingerprint'] != summary.get('ledger_fingerprint')
            or fingerprint(bundle) != request.get('bundle_fingerprint')
            or request['bundle_fingerprint'] != summary.get('bundle_fingerprint')):
            raise ValueError('review routing context does not match prepared bundle')
        questions = {}
        for batch in request['batches']:
            for item in batch:
                if item.get('candidate') == '__CONTROL__' or item.get('id', '').startswith('control'):
                    continue
                key = tuple(item.get(k) for k in KEYS)
                if not all(isinstance(v, str) and v for v in key):
                    continue  # calibration item, never routable
                ident = fingerprint(list(key))
                if item.get('id') != ident or ident in questions:
                    raise ValueError('ambiguous question identity')
                questions[ident] = item
        screen = {tuple(r.get(k) for k in KEYS) for r in bundle['question_screen_receipts']
                  if r.get('own_question') and r.get('decision_target')}
        candidates = {c['name']: c for c in bundle['candidates']}
        pages = {}
        for page in bundle['pages']:
            key = (page['kind'], page['url'], page['text_sha256'])
            if key in pages or not isinstance(page.get('text'), str) or digest(page['text']) != key[2]:
                raise ValueError('ambiguous or changed prepared body')
            pages[key] = page
        seen = set()
        for row in summary['accepted']:
            ident = row.get('question_sha256')
            q = questions.get(ident)
            if (not q or ident in seen or row.get('candidate') != q['candidate']
                or row.get('source_sha256') != q['text_sha256']
                or not is_hash(row.get('quote_sha256')) or row.get('decision') not in DECISIONS):
                raise ValueError('unbound or duplicate reviewed source')
            seen.add(ident)
            c = candidates.get(q['candidate'])
            page = pages.get((q['source_kind'], q['url'], q['text_sha256']))
            if (not c or not page or q['url'] not in bundle['candidate_pages'].get(q['candidate'], [])
                or tuple(q[k] for k in KEYS) not in screen
                or not any((a.get('kind'), flat(a.get('phrase')).lower(), a.get('decision_target')) ==
                           (q['kind'], flat(q['phrase']).lower(), q['decision_target']) for a in c['queries'])
                or flat(q.get('buyer')) != flat(c['frame'].get('customer'))
                or flat(q.get('transaction')) != flat(c['frame'].get('job'))
                or not flat(q.get('buyer')) or not flat(q.get('transaction'))):
                raise ValueError('reviewed source does not bind to prepared candidate question')
            # Bundle stores body only; recover the exact cached result title.
            title = next((h.get('title', '') for r in bundle.get('search_cache', [])
                          if r.get('kind') == q['kind'] and flat(r.get('phrase')).lower() == flat(q['phrase']).lower()
                          for h in r.get('hits', []) if (h.get('kind'), h.get('url')) == (q['source_kind'], q['url'])), '')
            self.rows.append((q, dict(page, title=title), row))

    def matching(self, candidate, searches, frame):
        scope = (flat(frame.get('customer')), flat(frame.get('job')))
        active = {(s.get('kind'), flat(s.get('phrase')).lower(), s.get('decision_target')) for s in searches}
        return [dict(page, _review_routing=dict(row)) for q, page, row in self.rows
                if q['candidate'] == candidate and (flat(q['buyer']), flat(q['transaction'])) == scope
                and (q['kind'], flat(q['phrase']).lower(), q['decision_target']) in active]


def prepared_focus_frame(candidate, question, prior, reviewed):
    """Reuse the already scoped *hypothesis* for a new, one-question focus.

    This avoids buying a second framing answer that can rename the reviewed
    buyer/unit and lose the exact source route. The protected gate must already
    have authenticated the review; the source decision is not frame validation.
    Never recast an existing dossier or infer a new scope from a similar phrase.
    Downstream extraction, economics, support and challenge remain mandatory.
    """
    if prior or not isinstance(reviewed, ReviewedSources) or not isinstance(question, dict):
        return None
    if question.get('kind') != 'web' or not str(question.get('decision_target', '')).startswith('dimension_'):
        return None
    if not isinstance(candidate, dict) or not isinstance(candidate.get('name'), str):
        return None
    scope = candidate.get('focus_research_frame')
    fields = ('business', 'customer', 'job', 'biggest_doubt')
    if not isinstance(scope, dict) or not all(isinstance(scope.get(k), str) and flat(scope[k]) for k in fields):
        return None
    matches = reviewed.matching(candidate['name'], [question], scope)
    if not matches:
        return None
    # Acquisition was not necessarily supplied or demonstrated by a source
    # review. Leave it unknown instead of inventing a route or treating the
    # review as commercial support. Preserve the explicitly hypothesized scope.
    frame = {**{k: scope[k] for k in fields}, 'reached_by': None, 'searches': [dict(question)]}
    receipt = {'authority': 'PREPARED_HYPOTHESIS_SCOPE_ONLY_NOT_QUALIFICATION',
               'candidate': candidate['name'],
               'reviewed_question_ids': sorted({p['_review_routing']['question_sha256'] for p in matches}),
               'scope_sha256': fingerprint([candidate['name'], scope['customer'], scope['job']]),
               'acquisition': 'UNKNOWN_REQUIRES_EVIDENCE'}
    return frame, receipt


def prioritize(ranked, reviewed, limit=3):
    """Keep one ordinary comparison when available. Never delete fallback URLs."""
    if not reviewed or limit < 2:
        return ranked
    by_url = {}
    for page in reviewed:
        by_url.setdefault(page['url'], page)
    ordinary = [p for p in ranked if p['url'] not in by_url]
    priority = list(by_url.values())[:limit-1 if ordinary else limit]
    used = {p['url'] for p in priority}
    initial = priority + ordinary[:limit-len(priority)]
    used.update(p['url'] for p in initial)
    # Keep the remaining reviewed and otherwise ranked alternatives.
    return initial + [p for p in by_url.values() if p['url'] not in used] + [
        p for p in ordinary if p['url'] not in used]

def main():
    # Optional pre-rental structural check; NOT the protected review assertion.
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description='Validate source-priority routing inputs only')
    for arg in ('bundle', 'request', 'summary'):
        p.add_argument('--'+arg, required=True, type=Path)
    p.add_argument('--require-workload-minutes', type=int,
                   help='paid research only: hold if exact approved queue is too short')
    args=p.parse_args()
    bundle,request,summary=(json.loads(path.read_text()) for path in (args.bundle,args.request,args.summary))
    manifest=ReviewedSources(bundle,request,summary)
    receipt={'routing_pairs':len(manifest.rows),
             'authority':'STRUCTURAL_ROUTING_ONLY_NOT_AUTHENTICATION_OR_QUALIFICATION'}
    if args.require_workload_minutes is not None:
        # Existing protected assertion is mandatory before invoking this gate.
        # Exact reviewer-bound source questions establish routing only;
        # they cannot establish task-level admission.
        from goal4_focus_dispatch import FocusDispatch
        from paid_workload import source_only_workload
        names=(bundle.get('focus') or {}).get('names') or []
        if not names:
            raise SystemExit('paid research requires a bounded reviewed focus queue')
        rows={c['name']:c for c in bundle['candidates'] if c['name'] in names}
        dispatch=FocusDispatch(names, rows, manifest)
        ready=sum(bool(dispatch.ids[n]) for n in names)
        check=source_only_workload(ready,len(names),args.require_workload_minutes)
        receipt['workload']=check
        receipt['source_ready_names']=[n for n in dispatch.order if dispatch.ids[n]]
        receipt['ready_names']=[]
        receipt['deferred_names']=list(dispatch.order)
        print(json.dumps(receipt))
        if check['decision']!='WORKLOAD_SUFFICIENT_ESTIMATE_ONLY':
            raise SystemExit('exclusive task review missing; continue free preparation, do not rent')
    else:
        print(json.dumps(receipt))



if __name__ == "__main__":
    # -m executes this file as __main__; the dispatcher imports the named
    # module. Construct the receipt in that same module to preserve the
    # exact ReviewedSources type check rather than weakening the guard.
    from reviewed_source_priority import main
    main()
