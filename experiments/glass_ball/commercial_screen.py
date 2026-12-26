"""Cheap, additive commercial screen. This is an attention and evidence index,
not an economic verdict, a source-semantic review, or permission to execute.

Every candidate receives the same twenty dimensions before eligibility is
decided. Unknowns are retained; lexical and model-labelled evidence pointers
are leads for review, never a PASS, REJECT or proof of inapplicability.
"""
import re
from functools import lru_cache

REVISION = 'commercial-dimensions-v2'
DIMENSIONS = (
    ('entry_capital', 'Economics', 'Setup cost, deposits, equipment, licensing and pre-proof working capital.'),
    ('unit_margin', 'Economics', 'Matched buyer price and fully burdened contribution per correct transaction unit.'),
    ('operating_costs', 'Economics', 'Direct, fixed, recurring, hidden and exceptional costs; avoid double counting.'),
    ('acquisition_cost', 'Economics', 'Cost per actual paying customer, including unsuccessful attempts.'),
    ('cash_timing', 'Economics', 'Commitments, deposits, settlement, holds, working capital and unrestricted cash.'),
    ('paid_demand', 'Market', 'Evidence of actual purchases for this buyer, product and market, not asking prices.'),
    ('competition', 'Market', 'Alternatives, differentiation, price pressure and defensibility of the spread.'),
    ('customer_access', 'Market', 'Reachable decision makers, channels, conversion and onboarding barriers.'),
    ('repeat_purchases', 'Market', 'Actual repeat frequency, retention or recurring commitments; no assumed renewal.'),
    ('fulfillment', 'Execution', 'Deliverable, quality/acceptance, timing and all activities needed to deliver.'),
    ('supplier_access', 'Execution', 'Independent operator access, authorization, matched supplier quotes and substitute supply.'),
    ('operational_complexity', 'Execution', 'Required skills, coordination, exceptions, staffing and process dependencies.'),
    ('capacity', 'Execution', 'Realistic throughput and bottlenecks of suppliers, people, equipment and customer onboarding.'),
    ('platform_reliability', 'Dependencies', 'Outage, changes, account suspension, payout interruptions and workable alternatives.'),
    ('platform_permissions', 'Dependencies', 'Official terms, access rights, resale, commercial use, automation and delegation restrictions.'),
    ('dependency_concentration', 'Dependencies', 'Single points of failure in platforms, buyers, suppliers or acquisition channels.'),
    ('legality', 'Risk', 'Applicable jurisdiction, licenses, permits, prohibited activities and operator eligibility.'),
    ('liability', 'Risk', 'Insurance, contractual exposure, injury/damage, warranties and responsibility for subcontractors.'),
    ('refunds_disputes', 'Risk', 'Refund and cancellation rights, chargebacks, rework, payout reversals and reserves.'),
    ('operational_failure', 'Risk', 'Material failure scenarios, consequences, fallback, continuity and ability to stop safely.'),
)
KEYS = tuple(row[0] for row in DIMENSIONS)
AUTHORITY = 'INITIAL_ATTENTION_INDEX_ONLY_NOT_EVIDENCE_OF_VIABILITY_OR_REJECTION'
POLICY = (
    'Apply the twenty commercial dimensions to every candidate, including missing price and older verdicts. '
    'Use retained evidence first. A missing dimension, low evidence count, or lexical match never proves '
    'viability, a fatal constraint, or irrelevance. Distinguish potential from certainty. Identify the few '
    'unknowns that could change the decision (including independent supplier access, platform permission '
    'or failure, and legality in the actual jurisdiction), not twenty searches per candidate. Check the exact '
    'buyer, transaction, geography and operator; use primary terms or rules for permissions and legal constraints. '
    'If a dependency can prohibit or break the mechanism, investigate that before elaborating its economics. '
    'If the issue is immaterial, defer it with a reason; do not declare it resolved without evidence. '
    'An evidenced fatal blocker belongs in the existing challenged verdict path, not in a screen or heuristic. '
    'Keep sources, uncertainties and comparable units; qualification and objective fit remain separate.'
)

# Existing support names are pointers, not asserted coverage of the new dimensions.
_SUPPORT = {'demand': ('paid_demand',), 'acquisition': ('customer_access',),
            'cash_timing': ('cash_timing',)}
# Legacy findings lack the new labels. These narrow, advisory matches are only
# used to locate relevant existing quotes, NEVER to settle a dimension.
_MATCH = {
    'entry_capital': r'start.?up|working capital|initial investment|setup fee|initial cost',
    'unit_margin': r'contribution|gross margin|selling price|buyer pays|retail price|commission|markup|price per',
    'operating_costs': r'wage|labor cost|labour cost|materials? cost|overhead|operating cost|equipment rental|disposal cost|processing fee',
    'acquisition_cost': r'cost per (?:lead|acquisition|customer)|customer acquisition cost|advertising spend',
    'cash_timing': r'settlement|payment terms|net \d+|payout|deposit|payment due|pay.*up.?front|escrow',
    'paid_demand': r'completed orders|paid orders|paid customers|sales volume|transactions completed',
    'competition': r'competit|alternatives?|price pressure|market share',
    'customer_access': r'customer acquisition|referral|lead generation|onboarding|buyer sourcing',
    'repeat_purchases': r'repeat customer|reorder|renewal|retention|recurring (?:order|customer|contract)',
    'fulfillment': r'delivery|fulfill|turnaround|person.hours|crew hours|service completion|acceptance',
    'supplier_access': r'supplier|subcontract|wholesale|authorized dealer|resell|independent contractor',
    'operational_complexity': r'coordination|training|certification|skill|staffing|workflow',
    'capacity': r'capacity|throughput|availability|jobs per (?:day|week|month)|units per (?:day|week|month)',
    'platform_reliability': r'outage|service disruption|account suspension|uptime|platform failure|payout interruption',
    'platform_permissions': r'terms of service|terms of use|resell|commercial use|prohibited|platform polic|authorized access|affiliate agreement',
    'dependency_concentration': r'sole supplier|single supplier|exclusive supplier|single platform|concentration|sole source',
    'legality': r'licen[sc]|permit|regulat|law\b|prohibited|certificat|legal requirement',
    'liability': r'liability|insurance|indemnif|warranty|bonded|workers.compensation',
    'refunds_disputes': r'refund|chargeback|cancellation|dispute|rework|reversal',
    'operational_failure': r'failure|contingenc|fallback|business continuity|backup|disruption',
}
_MATCH = {k: re.compile(v, re.I) for k, v in _MATCH.items()}


def policy_packet():
    return {'revision': REVISION, 'dimensions': {key: question for key, _, question in DIMENSIONS},
            'policy': POLICY, 'authority': AUTHORITY}


def valid_tags(value):
    if not isinstance(value, list):
        return []
    return [k for k in KEYS if k in value]


def _retained_findings(dossiers):
    """Same exact finding identity and last-retained-record semantics for both readers."""
    found = {}
    for dossier in dossiers:
        for f in dossier.get('findings') or []:
            if isinstance(f, dict) and f.get('id') and f.get('url') and f.get('quote'):
                found[f['id']] = f
    return found


def _has_retained_lead(found, dim):
    """Only the relevant dimension; the complete inventory is unchanged."""
    for f in found.values():
        if dim in valid_tags(f.get('commercial_dimensions')) or dim in _SUPPORT.get(f.get('supports'), ()):
            return True
        text = ' '.join(str(f.get(k) or '') for k in ('what','quote','scope'))
        if _MATCH[dim].search(text):
            return True
    return False


def _lexical_labels(text):
    # This is purely lexical; source identity, explicit tags, and candidate
    # scope stay outside this result even when the literal text is identical.
    return frozenset(k for k, pattern in _MATCH.items() if pattern.search(text))


def assessment(candidate, dossiers=()):
    return _assessment(candidate, dossiers, _lexical_labels)


def _assessment(candidate, dossiers, lexical_labels):
    """Pure bounded indexing over retained rows, no network or reasoning call.
    A quote pointer may be irrelevant, hypothetical or wrong-scope: review it.
    Do not infer a PASS, applicability or a negative finding from its existence.
    """
    pointers = {k: [] for k in KEYS}
    found = _retained_findings(dossiers)
    for f in found.values():
        text = ' '.join(str(f.get(k) or '') for k in ('what','quote','scope'))
        labels = set(valid_tags(f.get('commercial_dimensions'))) | set(_SUPPORT.get(f.get('supports'), ()))
        labels.update(lexical_labels(text))
        for k in labels:
            pointers[k].append(f['id'])
    latest = dossiers[-1] if dossiers else {}
    # Context cues are targeting signals, not evidence. The same classifier
    # feeds both the index and the actual next-question scheduler.
    attention, _ = attention_signals(candidate, dossiers)
    rows = {k: {'status': 'RETAINED_LEADS_REVIEW_REQUIRED' if pointers[k] else 'UNKNOWN',
                'finding_ids': sorted(pointers[k])[:8], 'finding_count': len(pointers[k])}
            for k in KEYS}
    return {'revision': REVISION,'dimensions':rows,
            'material_attention': [k for k in KEYS if k in attention],
            'prior_verdict':latest.get('verdict','UNINVESTIGATED'),'authority':AUTHORITY}


def compact(screen):
    """All twenty checks remain addressable via the shared manifest; only
    evidence-bearing dimensions and context cues need be sent per candidate."""
    return {'revision': REVISION,
            'retained_lead_dimensions': [k for k in KEYS if screen['dimensions'][k]['finding_count']],
            'material_attention': screen['material_attention'],
            'all_other_dimensions': 'UNKNOWN; not rejected or waived'}


def inventory(book):
    # This happens before the priced and prior-verdict scheduling gates.
    # Repeated literal public-reference text occurs across retained candidates.
    # Memoize only lexical matches within THIS inventory; never cache a
    # finding ID, asserted tags, source admission or candidate assessment.
    # Bounded eviction just repeats the pure scan, never loses a pointer.
    lexical_labels = lru_cache(maxsize=4096)(_lexical_labels)
    return {name: _assessment(dict(c, name=name), book.get('dossiers',{}).get(name,[]), lexical_labels)
            for name,c in book.get('candidates',{}).items()}

# Material decision questions, in priority order. The broad mechanism cues
# below are intentionally separate from explicit unresolved doubts: merely
# mentioning a licensed subcontractor does not establish a licensing barrier.
# Economic questions still use the existing buyer/unit/cost machinery.
_QUESTIONS = (
    ('platform_permissions', r'terms of (?:service|use)|platform permissions?|commercial use rights|white.label|affiliate|(?:platform|marketplace|program).{0,55}(?:resell|resale|eligib|access rights|terms|permit|prohibit)|access to.{0,20}(?:data|api)', 'independent operator terms', 'Does the actual platform, program or data owner permit the proposed operator and transaction? Verify official terms, role and any restrictions; distinguish operating a platform from using one.'),
    ('legality', r'licen[sc]e (?:required|requirement)|regulatory approval|statutory certification|permit required|restricted license|(?:legally|lawfully).{0,45}(?:arrang|operat|broker|resell|collect)|(?:non.licensed|unlicensed)|(?:permit|licen[sc]|certificat).{0,25}(?:requirements?|approval|eligib)|(?:ccpa|gdpr|osha).{0,25}(?:compliance|certificat|requirement)', 'operator licensing requirements', 'Which primary rules in the applicable jurisdiction govern this exact operator role, activity and eligibility? Do not infer illegality or a jurisdiction from a keyword.'),
    ('supplier_access', r'proprietary|exclusive supplier|authorized dealer|supplier authorization|franchise rights|(?:sourc|obtain|access|availability|reliable|enough|available).{0,45}(?:supplier|subcontract|installer|provider|refiner|roofer|electrician|crew)|(?:supplier|subcontract|installer|provider|crew).{0,40}(?:access|availability|authorized|available|reliable|bypass)', 'independent supplier access', 'Can an independent operator actually obtain and fulfill the exact product/service? Check manufacturer or supplier authorization, availability and alternatives, not retail prices.'),
    ('platform_reliability', r'outage|account suspens|payout interruption|platform (?:failure|reliability|shutdown)|account (?:ban|terminat)|platform.{0,20}(?:changes|breaks|dependen)', 'account suspension payout continuity', 'Which platform failures, suspensions or payout/terms changes could interrupt this exact mechanism, and what verified alternatives exist?'),
    ('dependency_concentration', r'sole (?:supplier|source|provider)|single (?:point of failure|supplier|platform|buyer|channel)|exclusive (?:supplier|provider)|(?:bypass|disintermediat)|dependency concentration', 'independent alternatives dependencies', 'Which named party is indispensable, can it bypass or terminate the operator, and what independent alternatives exist?'),
    ('paid_demand', r'(?:actual|real|verified|verifiable|documented|evidence of).{0,40}(?:paid demand|paid orders|sales volume|paying customers|purchases|willing to pay)|(?:willingness|will(?:ing)?).{0,30}(?:pay|approve the premium)|(?:conversion|orders).{0,20}(?:actual|verified)', 'actual paid customer transactions', 'Find actual paid transactions or verified buyer demand for the stated buyer and offer; advertised prices are not paid demand.'),
    ('liability', r'liability|indemnif|insurance coverage|(?:warranty|responsib).{0,35}(?:damage|injury|subcontract)|owner.guarantee', 'operator insurance liability obligations', 'What insurance, contract liability and responsibility apply to the actual operator and delivery role? Distinguish coverage from costs and assumptions.'),
    ('refunds_disputes', r'refund|chargeback|cancellation|dispute|payment reversal|rework', 'refund cancellation dispute policy', 'What verified refund, cancellation, dispute or rework obligations and financial exposure apply to the transaction?'),
    ('cash_timing', r'cash.flow timing|cash timing|payment timing|settlement delay|payment hold|payout (?:timing|delay|schedule)|when.{0,45}(?:receive|disburs|payment|payout)|(?:deposit|upfront).{0,25}(?:cash|payment|costs)', 'payment payout settlement timing', 'When does money become unrestricted cash, relative to commitments, deposits, supplier payments and possible holds?'),
    ('entry_capital', r'(?:upfront|initial|start.?up|working capital).{0,25}(?:cost|capital|investment|requirements?|budget)|capital needed|entry capital', 'startup working capital requirements', 'What verified entry costs and pre-proof working capital does the exact operator need?'),
    ('acquisition_cost', r'cost per (?:lead|acquisition|customer|student|buyer)|acquisition cost|marketing spend|advertising spend', 'actual paid customer acquisition cost', 'What measured acquisition costs and conversion to paying customers apply to this buyer/channel?'),
    ('customer_access', r'(?:reach|access|onboard|acquire|find|source).{0,35}(?:buyers|customers|decision makers|clients|paying students)|customer access|sales channel', 'buyer access acquisition channel', 'Can an independent new entrant reach actual decision makers and acquire paying customers through the stated channel?'),
    ('competition', r'price pressure|competit|cheaper (?:alternatives|internal|direct)|alternative providers|differentiation|(?:purchase|buy|sell).{0,45}directly|perceived value of a third', 'buyer alternatives competition', 'What are the actual buyers’ alternatives and why would they pay this operator rather than those alternatives?'),
    ('repeat_purchases', r'repeat (?:order|purchase|customer|volume)|retention|renewal|reorder|recurring (?:demand|customer|contract)|frequency of purchase', 'repeat purchase retention frequency', 'What observed repeat purchases, renewals or contract commitments exist for this buyer and offer?'),
    ('fulfillment', r'fulfill(?:ment)?|delivery (?:time|quality|acceptance)|turnaround|completion (?:time|quality)|quality standards|acceptance criteria', 'delivery requirements acceptance turnaround', 'What is the exact deliverable, all fulfillment activities, acceptance standard and time to deliver?'),
    ('operational_complexity', r'coordination|training required|required skills|staffing|process exceptions|operational complexity', 'operator skills staffing coordination', 'What skills, staffing, dependencies and exception handling are required to carry out the actual service?'),
    ('capacity', r'throughput|capacity|(?:jobs|orders|units|customers) per (?:day|week|month)|volume bottleneck', 'fulfillment throughput capacity', 'What verified real capacity and bottlenecks limit simultaneous paying customers and delivery?'),
    ('operational_failure', r'failure scenario|contingenc|fallback|business continuity|unexpected site conditions|breakdown|spoilage|disruption', 'operational failure contingency', 'What material failure scenarios can prevent the delivery or payment, and what verified mitigation or fallback is available?'),
    ('unit_margin', r'fully burdened|unit margin|contribution margin|gross margin|matched buyer price', 'matched transaction contribution margin', 'Find the matched buyer price and complete costs for the same transaction unit. Do not use an advertised price as realized margin.'),
    ('operating_costs', r'hidden costs|operating costs|recurring costs|fixed costs|overhead|unaccounted costs', 'actual complete operating costs', 'What necessary direct, recurring and fixed operator costs are missing or uncertain for the exact transaction?'),
)
_QUERY_SPEC = {key:(re.compile(pattern,re.I),suffix,question) for key,pattern,suffix,question in _QUESTIONS}
# Contextual admission (not proof of external dependence). Mark a marketplace
# example for access/role verification even when the frame calls it a platform
# business. Generic operator-owned platforms are not presumed third-party.
_CONTEXT = (
    (r'platform|marketplace|affiliate|\bapi\b|\bapp\b|resell|white.label', ('platform_permissions','platform_reliability','dependency_concentration')),
    (r'proprietary|brand(?:ed)?|subcontract|broker|intermediat|supplier|wholesale|franchise|consignment', ('supplier_access','dependency_concentration')),
    (r'licen[sc]|certif|compliance|regulated|inspection|medical|hazardous|fire alarm|asbestos', ('legality','liability')),
    (r'escrow|prepaid|deposit|ticket|refund|consignment', ('cash_timing','refunds_disputes')),
)

def _text(*values):
    return ' '.join(str(v or '').replace('_',' ') for v in values)

def _signal_components(candidate, dossiers):
    latest=dossiers[-1] if dossiers else {}
    frame=latest.get('frame') or {}
    model=latest.get('model') or {}
    structure=_text(*(candidate.get(k) for k in ('name','value','business','anchor','access','collector')),
                    frame.get('business'),frame.get('job'))
    doubt=_text(candidate.get('falsifier'),candidate.get('biggest_doubt'),frame.get('biggest_doubt'),
                model.get('decisive_gap'),model.get('strongest_objection'),model.get('blocker'))
    explicit={key for key,(pattern,_,_) in _QUERY_SPEC.items() if pattern.search(doubt)}
    # Do not confuse generic sector mentions with a fatal constraint. An actual
    # named marketplace or program, or a restricted product, earns a role probe.
    platform = bool(re.search(r'marketplace|affiliate|white.label|resell',structure,re.I) or
                    re.search(r'\(online[^)]*platform|\b[\w-]+\.com\b',str(frame.get('business') or ''),re.I))
    restricted = bool(re.search(r'proprietary|exclusive supplier|authorized dealer|franchise',structure,re.I))
    actionable = explicit | ({'platform_permissions'} if platform else set()) | ({'supplier_access'} if restricted else set())
    return structure,doubt,explicit,actionable


def attention_signals(candidate, dossiers):
    structure,doubt,_,actionable=_signal_components(candidate,dossiers)
    attention=actionable | {k for pattern,keys in _CONTEXT if re.search(pattern,structure+' '+doubt,re.I) for k in keys}
    return attention, actionable

def priority_probe(candidate, dossiers, done):
    """One targeted material question per visit, before ordinary arithmetic.
    A context cue or quote pointer is never a verdict. A completed search is
    not proof of resolution; avoid repeating it, advance only to another
    material question. Failed transport retains the existing retry policy.
    """
    latest=dossiers[-1] if dossiers else {}
    frame=latest.get('frame') or {}
    # Full broad contextual attention is only needed by the complete
    # inventory. The scheduler consumes actionable + explicit signals only.
    _,_,explicit,actionable=_signal_components(candidate,dossiers)
    found=None
    # Retained exact leads should be read and challenged; a new search is only
    # warranted where the recorded doubt remains explicit.
    # For actual platform terms, carry the named business from the frame
    # rather than just a generic candidate key (e.g. ShareGrid, MovingHelp).
    base=candidate.get('test_terms') or candidate.get('name') or frame.get('business')
    historic={q.get('decision_target') for d in dossiers for r in d.get('rounds',[]) for q in r.get('searches',[])
              if isinstance(q,dict) and q.get('decision_target','').startswith('dimension_')
              and (r.get('source_pipeline') or {}).get('status') not in ('RETRIEVAL_FAILED','EXTRACTION_FAILED')
              and not (r.get('pool',0)>0 and not r.get('pages') and not r.get('source_pipeline'))}
    order=list(_QUERY_SPEC)
    # A specific unresolved supplier-access question can disprove the entire
    # mechanism before searching generic licensing costs.
    if 'supplier_access' in explicit:
        order.remove('supplier_access'); order.insert(1,'supplier_access')
    for dim in order:
        _,suffix,question=_QUERY_SPEC[dim]
        if dim not in actionable or 'dimension_'+dim in historic:
            continue
        # An explicit unresolved doubt drives the same question regardless
        # of any retained pointer. Only context-only actionable dimensions
        # need a pointer-existence check. Do not rescan all twenty dimensions
        # or recompute the inventory; retain the identical deduplication.
        if dim not in explicit:
            if found is None:
                found=_retained_findings(dossiers)
            if _has_retained_lead(found,dim):
                continue
        topic=base
        if dim.startswith('platform_') and frame.get('business'):
            topic=re.split(r'\s*\(|\s+[–—]\s+|\s+marketplace\b',str(frame['business']),maxsplit=1,flags=re.I)[0]
        words=re.findall(r'[A-Za-z0-9-]+',_text(topic))[:6]
        while words and (len(' '.join(words+[suffix]))>80 or len(words)+len(suffix.split())>12):
            words.pop()
        if not words: continue
        phrase=' '.join(words+[suffix])
        if ('web',phrase.lower()) in done: continue
        # Keep the exact transaction and buyer in the research instruction
        # even where the search key uses the shorter program name.
        scope=_text(frame.get('customer') or candidate.get('payer') or candidate.get('buyer'),frame.get('job') or candidate.get('value') or candidate.get('business'))
        return {'kind':'web','phrase':phrase,'to_learn':question+(' Scope: '+scope[:180] if scope else ''),
                'decision_target':'dimension_'+dim}
    return None
