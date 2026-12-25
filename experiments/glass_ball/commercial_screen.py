"""Cheap, additive commercial screen. This is an attention and evidence index,
not an economic verdict, a source-semantic review, or permission to execute.

Every candidate receives the same twenty dimensions before eligibility is
decided. Unknowns are retained; lexical and model-labelled evidence pointers
are leads for review, never a PASS, REJECT or proof of inapplicability.
"""
import re

REVISION = 'commercial-dimensions-v1'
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
_CUES = (
    (r'platform|marketplace|affiliate|api\b|app\b|resell|white.label', ('platform_permissions','platform_reliability','dependency_concentration')),
    (r'proprietary|brand(?:ed)?|subcontract|broker|intermediat|supplier|wholesale|franchise|consignment', ('supplier_access','dependency_concentration')),
    (r'licen[sc]|certif|compliance|regulated|inspection|medical|hazardous|fire alarm|asbestos', ('legality','liability')),
    (r'escrow|prepaid|deposit|ticket|refund|consignment', ('cash_timing','refunds_disputes')),
)


def policy_packet():
    return {'revision': REVISION, 'dimensions': {key: question for key, _, question in DIMENSIONS},
            'policy': POLICY, 'authority': AUTHORITY}


def valid_tags(value):
    if not isinstance(value, list):
        return []
    return [k for k in KEYS if k in value]


def assessment(candidate, dossiers=()):
    """Pure bounded indexing over retained rows, no network or reasoning call.
    A quote pointer may be irrelevant, hypothetical or wrong-scope: review it.
    Do not infer a PASS, applicability or a negative finding from its existence.
    """
    pointers = {k: [] for k in KEYS}
    # Preserve different historical findings (IDs are exact quote identities).
    found = {}
    for dossier in dossiers:
        for f in dossier.get('findings') or []:
            if isinstance(f, dict) and f.get('id') and f.get('url') and f.get('quote'):
                found[f['id']] = f
    for f in found.values():
        text = ' '.join(str(f.get(k) or '') for k in ('what','quote','scope'))
        labels = set(valid_tags(f.get('commercial_dimensions'))) | set(_SUPPORT.get(f.get('supports'), ()))
        labels.update(k for k, pattern in _MATCH.items() if pattern.search(text))
        for k in labels:
            pointers[k].append(f['id'])
    latest = dossiers[-1] if dossiers else {}
    model = latest.get('model') or {}
    frame = latest.get('frame') or {}
    # Model descriptions are context cues for targeting ONLY, not evidence.
    text = ' '.join(str(x or '') for x in (
        candidate.get('name'), candidate.get('value'), candidate.get('business'),
        candidate.get('anchor'), candidate.get('access'), candidate.get('falsifier'),
        frame.get('business'), frame.get('job'), frame.get('biggest_doubt'),
        model.get('decisive_gap'), model.get('strongest_objection')))
    attention = {key for pattern, keys in _CUES if re.search(pattern, text, re.I) for key in keys}
    # Always make feasibility/media permissions separate from arithmetic, but
    # do not turn an unspecified platform into a new search on every service.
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
    return {name: assessment(dict(c, name=name), book.get('dossiers',{}).get(name,[]))
            for name,c in book.get('candidates',{}).items()}

# Only explicit, potentially fatal dependency cues earn a first-pass source
# probe. This is not twenty searches or an inferred legal violation. Broad
# platform/industry cues remain attention hints in the chooser's packet.
_PROBES = (
    ('platform_permissions', r'\b(?:affiliate|resell(?:er|ing)?|white.label|platform terms|platform permission|commercial use rights)\b',
     'commercial use authorization', 'Do the actual platform or program terms permit this operator to resell, broker or deliver the stated service?'),
    ('supplier_access', r'\b(?:proprietary|exclusive supplier|authorized dealer|supplier authorization|franchise rights)\b',
     'independent operator authorization', 'Can an independent operator lawfully obtain and fulfill the exact branded or restricted product or service?'),
    ('legality', r'\b(?:license required|licence required|regulatory approval|statutory certification|permit required|restricted license)\b',
     'operator licensing requirements', 'Which primary rules in the applicable jurisdiction establish this independent operator’s eligibility and required permissions?'),
)


def priority_probe(candidate, dossiers, done):
    """At most one additional probe across a candidate history for an explicit
    fatal-risk cue. It can compete with economics before deeper investigation;
    a handled/failed probe remains unresolved, not a rejection."""
    if any(str(q.get('decision_target','')).startswith('dimension_')
           for d in dossiers for r in d.get('rounds',[]) for q in r.get('searches',[])
           if isinstance(q,dict)):
        return None
    latest = dossiers[-1] if dossiers else {}
    frame=latest.get('frame') or {}
    model=latest.get('model') or {}
    text=' '.join(str(candidate.get(k) or '') for k in ('name','value','business','access','falsifier','biggest_doubt'))
    text+=' '+' '.join(str(v or '') for v in (frame.get('business'),frame.get('job'), frame.get('biggest_doubt'),model.get('blocker'),model.get('decisive_gap')))
    topic = ' '.join(re.findall(r'[A-Za-z0-9-]+',str(candidate.get('name') or candidate.get('test_terms') or '').replace('_',' '))[:5])
    if not topic:
        return None  # no invented named platform or jurisdiction
    screen=assessment(candidate,dossiers)
    for dim,pattern,suffix,question in _PROBES:
        if not re.search(pattern,text,re.I) or screen['dimensions'][dim]['finding_count']:
            continue  # retained lead needs semantic review, not another blind query
        phrase=f'{topic} {suffix}'
        if len(phrase)>80:
            continue
        if ('web',phrase.lower()) in done:
            return None  # one material-risk probe, then the usual decision path
        return {'kind':'web','phrase':phrase,'to_learn':question,
                'decision_target':'dimension_'+dim}
    return None
