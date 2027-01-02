"""Isolated Glass Ball experiment. No network, model, database or deployment dependency.
The existing research agent supplies freshly retrieved evidence and proposed plans.
Source matching is a mechanical provenance check, not independent truth verification.
Usage: python baseline.py STATE.json CYCLE.json
"""
import json, os, re, sys, tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from urllib.parse import urlsplit

def norm(s):
    return ' '.join(str(s).split()).casefold()

def excluded_affiliate(*parts):
    """Owner excludes provider affiliate/referral-reward programs, not independent brokerage."""
    text=' '.join(str(p or '') for p in parts)
    return bool(re.search(r'\baffiliate(?:s)?\b|\breferral[-_/ ]+(?:program|reward|bonus|commission)\b|\bcompany[-_/ ]+referral\b|\bcommission on (?:your |a |the )?referral',text,re.I))

# New GB2 knowledge is a source-backed relationship about money. This
# deliberately separates raw facts/market observations from money intelligence.
_MONEY_DIMENSIONS = (
    ('market_demand', r'\b(?:\d[\d,.]*\+?\s*(?:million|billion|thousand)\s+moving tasks? completed|\d[\d,.]*\s*(?:million|billion|thousand)?\s*\+?\s*(?:paid tickets?|moves?|jobs?|(?:paid\s+)?orders?|(?:paid\s+)?bookings?|(?:paid\s+)?transactions?|loads?|sessions?|appointments?|paid rentals?|paid subscriptions?|units?)\b[^.!?]{0,55}\b(?:booked|completed|sold|paid|fulfilled|processed)|(?:booked|completed|sold|fulfilled)\s+(?:over |more than |approximately |around )?\d[\d,.]*\s*(?:million|billion|thousand)?\s*\+?\s*(?:paid tickets?|moves?|jobs?|(?:paid\s+)?orders?|(?:paid\s+)?bookings?|(?:paid\s+)?transactions?|loads?|sessions?|appointments?|paid rentals?|paid subscriptions?|units?)\b|\d[\d,.]*\s*(?:million|billion|thousand|[kmb])?\s+paid tickets?\s+(?:in|during|for)\s+\d{4}|distributed\s+(?:over |more than |approximately |around )?\d[\d,.]*\s*(?:million|billion|thousand)?\s+paid tickets?\b|paid ticket (?:volume|sales)\s*(?:was|of|:)?\s*\d)\b'),
    ('fulfillment_capacity', r'\b(?:(?:maximum|at most|up to)\s+\d[\d,.]*\s+(?:items?|units?|loads?|sessions?|appointments?|rentals?)\s+(?:per|in each)\s+(?:order|booking|appointment|day|week|month|trip|shift|customer|consignment)|(?:cap|limit|maximum|capacity)\w*\b[^.!?]{0,75}\b(?:tickets?|orders?|jobs?|bookings?|loads?|sessions?|appointments?|items?|units?|rentals?)\b[^.!?]{0,55}\b(?:sold|sell|accept\w*|fulfil\w*|book\w*)|(?:tickets?|orders?|jobs?|bookings?|loads?|sessions?|appointments?|items?|units?|rentals?)\b[^.!?]{0,55}\b(?:cap|limit|maximum|capacity)\w*)\b'),
    ('cash_conversion', r'\b(?:settle\w*|payout\w*|payment confirmation|payment\w*[^.!?]{0,80}\binstant confirmation|instant confirmation[^.!?]{0,80}\bpayment\w*|cleared funds|(?:reserved|held|withheld) (?:(?:seller|merchant) )?(?:funds|cash|payments)|cash[- ]?flow|cash conversion|collection time|payment term\w*|payment delay\w*)\b'),
    ('pricing_margin', r'\b(?:pric\w*|margin\w*|profit\w*|markup\w*|unit economics|gross revenue|sales revenue|discount\w*)\b'),
    ('transaction_cost', r'\b(?:fee\w*|transaction cost\w*|processing cost\w*|commission\w*|expense\w*)\b'),
    ('working_capital', r'\b(?:working capital|prepay\w*|deposit\w*|upfront|inventory|receivables|credit term\w*|capital requirement\w*)\b'),
    ('customer_acquisition', r'\b(?:customer acquisition|cost[- ]per[- ]click|cpc|conversion rate\w*|purchase rate\w*|paid order\w*|buyer demand|lead conversion|acquisition cost\w*|repeat purchas\w*)\b'),
    ('distribution_intermediation', r'\b(?:distribut\w*|broker\w*|intermediat\w*|subcontract\w*|reseller\w*|wholesal\w*|marketplace\w*|fulfill\w*|fulfil\w*)\b'),
    ('payment_risk', r'\b(?:chargeback\w*|refund\w*|payment fail\w*|fraud\w*|dispute\w*|default risk\w*)\b'),
    ('payment_access', r'\b(?:payment\w*|payout\w*|bank account\w*|direct debit|ach|checkout|credit card\w*|debit card\w*|invoice\w*)\b'),
)
_RELATION = re.compile(r'\b(?:booked|completed|sold|cap(?:s|ped)?|up to|trigger\w*|reach\w*|allow\w*|accept\w*|enabl\w*|require\w*|deliver\w*|provid\w*|reduc\w*|increas\w*|decreas\w*|charg\w*|costs?|pay(?:s|ing)?|receive\w*|collect\w*|settle\w*|earn\w*|retain\w*|releas\w*|debit\w*|deduct\w*|limit\w*|depend\w*|prevent\w*|cover\w*|protect\w*|higher|lower|faster|slower|instant|per|before|after|within|eligible|minimum|maximum)\b', re.I)
_LEAD_OR_TRIVIA = re.compile(r'\b(?:contact list|contact information|phone number|email address|company directory|company founded|founded in|headquarters|available contracts?|building permits?|permit records?|weight limits?|dimensions|page navigation|pricing information|payment information|can be found|learn more|see documentation)\b',re.I)
def money_dimensions(text):
    return [name for name,pattern in _MONEY_DIMENSIONS if re.search(pattern,str(text or ''),re.I)]

# A conditional money transfer may be stated using a comparison, not the word
# "minimum" (e.g. "when revenue reaches $X"). Match the economic variable,
# comparison operator and currency amount in the same conditional phrase; an
# arbitrary number elsewhere in a payment description is not such a condition.
_PAYMENT_RESTRICTION = re.compile(r'\b(?:only|cannot|not available|limit\w*|minimum|maximum|threshold\w*|must|requires?|subject to)\b',re.I)
_FINANCIAL_THRESHOLD = re.compile(
    r'\b(?P<linker>when(?:ever)?|once|if|after|until|unless|provided that|as soon as)\b[^.;!?]{0,40}?'
    r'\b(?P<variable>revenue|earnings|receipts|balance|sales|proceeds|funds)\b\s+'
    r'(?P<comparison>reach(?:es|ed)?|exceed(?:s|ed)?|hit(?:s)?|equal(?:s|ed)?|total(?:s|ed)?|is at least|are at least|is over|are over|is above|are above)'
    r'(?:\s+(?:a|the|minimum|of|at|least|over|above)){0,5}\s+'
    r'(?P<prefix>US\$|\$|€|£|(?:USD|EUR|GBP)\s+)?(?P<amount>\d[\d,]*(?:\.\d+)?)'
    r'(?P<suffix>\s*(?:US\s+dollars?|dollars?|USD|euros?|EUR|pounds?|GBP))?\b', re.I)

def financial_thresholds(text):
    """Match the threshold's variable, currency, comparison and conditional polarity."""
    currencies = {'us$':'usd','usd':'usd','us dollar':'usd','us dollars':'usd',
                  '$':'dollar','dollar':'dollar','dollars':'dollar',
                  '€':'eur','eur':'eur','euro':'eur','euros':'eur',
                  '£':'gbp','gbp':'gbp','pound':'gbp','pounds':'gbp'}
    thresholds = set()
    for m in _FINANCIAL_THRESHOLD.finditer(text):
        prefix, suffix = (currencies.get(norm(m.group(k) or '')) for k in ('prefix','suffix'))
        if not (prefix or suffix) or (prefix and suffix and prefix != suffix):
            continue
        comparison = norm(m.group('comparison'))
        if comparison.startswith(('reach','hit')) or comparison.endswith('at least'):
            comparison = 'at_least'
        elif comparison.startswith('exceed') or comparison.endswith(('over','above')):
            comparison = 'greater_than'
        else:
            comparison = 'exact'
        linker = norm(m.group('linker'))
        polarity = linker if linker in ('until','unless') else 'positive'
        thresholds.add((norm(m.group('variable')), prefix or suffix, comparison, polarity,
                        Decimal(m.group('amount').replace(',','')).normalize()))
    return thresholds

def negative_source_token(text,start):
    prefix = text[:start]
    sign = re.search(r'(?<!\d)[-−]\s*(?:(?:US\$|[$€£]|USD|EUR|GBP)\s*)?$',prefix,re.I)
    return bool(sign)

def money_dimension(claim):
    quote,statement=claim.get('quote',''),claim.get('statement','')
    if not isinstance(quote,str) or not isinstance(statement,str):
        raise ValueError('money relationship requires text')
    if storefront_navigation(claim) or excluded_affiliate(claim.get('url'),quote,statement) or _LEAD_OR_TRIVIA.search(statement):
        raise ValueError('outside money intelligence: referral, lead, or metadata')
    if len(quote.split())<5 or not _RELATION.search(quote) or not _RELATION.search(statement):
        raise ValueError('money intelligence requires a substantive source-supported relationship')
    # Payment vocabulary and simple ability to accept payments are insufficient:
    # require a specific financial condition/effect, not generic provider docs.
    dimensions=[d for d in money_dimensions(quote) if d in money_dimensions(statement) and d!='payment_access']
    if not dimensions and 'payment_access' in money_dimensions(quote) and 'payment_access' in money_dimensions(statement):
        explicit_restriction = _PAYMENT_RESTRICTION.search(quote) and _PAYMENT_RESTRICTION.search(statement)
        shared_threshold = financial_thresholds(quote) & financial_thresholds(statement)
        if explicit_restriction or shared_threshold:dimensions=['payment_access']
    if not dimensions:
        raise ValueError('source quote and relationship do not establish the same substantive monetary dimension')
    effect=r'(?:[\d%$]|\b(?:higher|lower|faster|slower|instant|immediately|more|less|only|cannot|not available|limits?|minimum|maximum|must|requires?|subject to|varies|depend\w*|before|after|within|until|reduces?|increases?|decreases?|per|free|no fees?|without|prepay\w*|upfront|refundable|nonrefundable)\b|\b(?:balance|funds|account)\s+(?:is|are|will be|may be|can be)\s+debit\w*\b)'
    if not re.search(effect,quote,re.I) or not re.search(effect,statement,re.I):
        raise ValueError('money knowledge must establish a concrete economic effect or binding condition')
    # Numeric claims in the subject statement cannot introduce new quantities.
    # Exact normalization permits comma grouping and insignificant trailing zeroes.
    def mentioned_numbers(text):
        return {Decimal(m.group().replace(',','')).normalize().copy_negate() if negative_source_token(text,m.start())
                else Decimal(m.group().replace(',','')).normalize()
                for m in re.finditer(r'(?<![\w.])\d[\d,]*(?:\.\d+)?(?!\d)',text)}
    if not mentioned_numbers(statement)<=mentioned_numbers(quote):
        raise ValueError('statement introduces an unquoted number')
    return dimensions[0]

# Exact numeric evidence is not a model-authored scalar. Check explicitly
# stated units before review; keep the original source wording for numeric
# claims, so even swapping two same-unit values cannot enter as a verified fact.
_NUM_WORD = re.compile(r'\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|half|double|triple)\b',re.I)
def has_numeric_text(text):
    return bool(re.search(r'\d',text) or _NUM_WORD.search(text))
_TYPED_QUANTITY=re.compile(r'(?<![\w.])(?:(?P<currency>USD|EUR|GBP|[$€£])\s*)?(?P<quantity>\d[\d,]*(?:\.\d+)?)(?!\d|[.,]\d)\s*(?P<unit>%|percent\b|USD\b|EUR\b|GBP\b|dollars?\b|euros?\b|pounds?\b|business days?\b|calendar days?\b|days?\b|hours?\b|minutes?\b|seconds?\b|weeks?\b|months?\b|years?\b)?',re.I)
def typed_quantities(text):
    units={'$':'dollar_symbol','dollar':'dollar_word','€':'eur','euro':'eur','£':'pound_symbol','pound':'pound_word','%':'percent'}
    def unit_name(u):
        u=u.casefold().rstrip('s') if not u.casefold() in {'usd','eur','gbp','%'} else u.casefold()
        return units.get(u,u)
    out=set()
    for m in _TYPED_QUANTITY.finditer(text):
        raw=m.group('currency') or m.group('unit')
        if not raw:continue
        amount=Decimal(m.group('quantity').replace(',','')).normalize()
        if negative_source_token(text,m.start('quantity')):amount=-amount
        out.add((amount,unit_name(raw)))
    return out

def reserve_release_overclaims_bank_deposit(quote, statement):
    bank = r"\bbank account\b"
    return (bool(re.search(r"\breserv(?:e|ed)\b", quote, re.I))
            and bool(re.search(r"\breleas\w*\b", quote, re.I))
            and bool(re.search(r"\bdeposit\w*\b", statement, re.I))
            and bool(re.search(bank, statement, re.I))
            and not re.search(bank, quote, re.I))


def storefront_navigation(claim):
    """An accessibility control or shopping prompt cannot establish unit economics."""
    quote = str(claim.get('quote') or '')
    return bool(re.search(r'\b(?:enable accessibility|skip to (?:main )?content|how are you shopping today|select your store)\b', norm(quote), re.I)
                and not re.search(r'\b(?:charges?|fee[s]?|per order|deducts?|commission|paid|costs?)\b|[$€£%]', quote, re.I))


def money_preflight(claim):
    """Reject only observable scope and evidence defects before semantic review.
    Taxonomy is a hint, not a test of whether equivalent English is true.
    """
    quote,statement=claim.get('quote',''),claim.get('statement','')
    if not isinstance(quote,str) or not isinstance(statement,str) or not statement.strip():
        raise ValueError('money relationship requires text')
    if storefront_navigation(claim) or excluded_affiliate(claim.get('url'),quote,statement) or _LEAD_OR_TRIVIA.search(statement):
        raise ValueError('outside money intelligence: referral, lead, or metadata')
    if len(quote.split())<5:
        raise ValueError('money relationship requires a complete source passage')
    # A help-navigation menu can contain commercial vocabulary without
    # asserting any commercial relationship. Reject the observed menu shape.
    if re.search(r'\b(?:do you (?:still )?have questions|need assistance)\b',quote,re.I) and not _RELATION.search(quote):
        raise ValueError('navigation menu does not establish a money relationship')
    # Operating charges and accrued billing are money mechanisms even where
    # neither passage contains an amount, fee, margin, invoice or payment term.
    # This permits review, not admission: the reviewer must still demonstrate
    # the source-backed relationship and classify the economic dimension.
    operating_billing = (
        r'\b(?:billing (?:cycle|period|model|rates?|amount|total)|your bill|'
        r'(?:accrued|hourly|daily|weekly|monthly|annual|recurring|future|additional) (?:costs?|charges?)|'
        r'(?:costs?|charges?) (?:accru\w*|accumulat\w*|already recorded|(?:is |are |will be )?based on))\b'
    )
    if not (money_dimensions(quote) or money_dimensions(statement) or re.search(r'[$€£]\s*\d|\d\s*(?:%|(?:USD|EUR|GBP)\b)',quote+' '+statement,re.I) or re.search(operating_billing,quote+' '+statement,re.I)):
        raise ValueError('no money mechanism in quote or statement')
    if reserve_release_overclaims_bank_deposit(quote, statement):
        raise ValueError('release from reserve cannot establish a bank deposit')
    # Preserve concrete, independently testable contradictions.
    if re.search(r'\bsettle\w*\b',statement,re.I) and not re.search(r'\bsettle\w*\b',quote,re.I) and re.search(r'\backnowledg\w*|\bnotification\b',quote,re.I):
        raise ValueError('acknowledgement or notification cannot establish settlement')
    stated=financial_thresholds(statement)
    if stated and not stated<=financial_thresholds(quote):
        raise ValueError('statement changes or invents a financial threshold')
    if re.search(r'\w+\s*:\s*\{',quote) and re.search(r'\}',quote):
        raise ValueError('configuration object is not a source-stated commercial relationship')
    # Numeric claims in the subject statement cannot introduce new quantities.
    # Exact normalization permits comma grouping and insignificant trailing zeroes.
    def mentioned_numbers(text):
        return {Decimal(m.group().replace(',','')).normalize().copy_negate() if negative_source_token(text,m.start())
                else Decimal(m.group().replace(',','')).normalize()
                for m in re.finditer(r'(?<![\w.])\d[\d,]*(?:\.\d+)?(?!\d)',text)}
    if not mentioned_numbers(statement)<=mentioned_numbers(quote):
        raise ValueError('statement introduces an unquoted number')
    if has_numeric_text(statement) and not has_numeric_text(quote):
        raise ValueError('numeric statement lacks numeric source evidence')
    if not typed_quantities(statement)<=typed_quantities(quote):
        raise ValueError('statement introduces or changes a numeric unit')
    return True

def candidate_dimension(claim):
    money_preflight(claim)
    try:
        return money_dimension(claim)
    except ValueError:
        # Missing or divergent keywords must not short-circuit semantic review.
        return 'unclassified'

def validate_money_claim(claim):
    dimension=candidate_dimension(claim)
    review=claim.get('semantic_review')
    if not isinstance(review,dict) or review.get('method')!='separate_model_invocation_same_model' or review.get('supported') is not True or review.get('relevant') is not True:
        raise ValueError('separate supported commercial review required before money admission')
    if review.get('provider_independence','not established')!='not established':
        raise ValueError('same-model review cannot establish provider independence')
    for k in ('implication','reason'):
        if not isinstance(review.get(k),str) or len(review[k].split())<3:
            raise ValueError('commercial review requires relationship, condition and reason')
    condition = review.get('condition')
    # Concise conditions (e.g. "successful funding") are valid. Reject missing
    # content and generic placeholders rather than measuring their word count.
    if (not isinstance(condition,str) or not re.search(r'\w',condition) or
        re.fullmatch(r'(?:n\s*[/ .-]?\s*a|none|nil|null|unknown|unspecified|not (?:applicable|known|provided|stated|available|specified)|no (?:specific )?condition|condition|tbd|to be determined|verify|check|unclear|pending)',norm(condition).strip(' .!?:;,'),re.I)):
        raise ValueError('commercial review requires an informative condition')
    if excluded_affiliate(review['implication'], review['condition']) or _LEAD_OR_TRIVIA.search(review['implication']):
        raise ValueError('review outside money scope')
    # A separate semantic adjudication supplies the actual category. Legacy
    # receipts without a category remain valid only under the original strict
    # classifier; a failed heuristic never grants acceptance on its own.
    reviewed_dimension=review.get('dimension')
    if reviewed_dimension is not None:
        if reviewed_dimension not in {name for name,_ in _MONEY_DIMENSIONS}:
            raise ValueError('review must identify a supported commercial dimension')
        if reviewed_dimension in {'market_demand','fulfillment_capacity'}:
            if reviewed_dimension not in money_dimensions(claim['quote']) or claim.get('value') is not None:
                raise ValueError('activity or capacity must remain exact source-scoped evidence, not a monetary scalar')
        dimension=reviewed_dimension
    elif dimension=='unclassified' or (dimension not in money_dimensions(review['implication']) and dimension not in money_dimensions(review['condition'])):
        raise ValueError('uncategorized claim requires a supported semantic dimension')
    if review.get('condition_status')!='not_independently_verified' or review.get('implication_status')!='analysis_not_source_evidence':
        raise ValueError('condition and reviewer interpretation must not be represented as source evidence')
    return dimension

def money_followup(question, claim, previous=None):
    """Accept only worth-pursuing economic questions; don't turn a fact into a company lead."""
    if not isinstance(question,str) or len(question.split())<5 or not question.strip().endswith('?'):
        return False
    if question.casefold().strip()==str(previous or '').casefold().strip() or excluded_affiliate(question) or _LEAD_OR_TRIVIA.search(question):
        return False
    if re.search(r'\b(?:(?:revenue|profit|earnings|income|sales) (?:of|for) (?:the )?(?:banks?|payment providers?|providers?)|(?:bank|provider) (?:revenue|profits?|income|earnings))\b',question,re.I):
        return False
    if re.search(r'\b(?:banks?|payment providers?)\s+(?:earn|collect|receive|generate)\w*\s+(?:revenue|profit|earnings|income)\b',question,re.I):
        return False
    if not money_dimensions(question):
        return False
    # Merchant transaction economics, rather than broad speculation on the
    # provider's own revenue, must remain the subject of the follow-up.
    if not re.search(r'\b(?:customer\w*|buyer\w*|seller\w*|merchant\w*|supplier\w*|operator\w*|broker\w*|transaction\w*|cash|margin\w*|payment\w*|acquisition|conversion|fulfill\w*|fulfil\w*|pricing|distribution|working capital|inventory)\b',question,re.I):
        return False
    dimensions=set(money_dimensions(claim.get('statement'))+money_dimensions(claim.get('quote')))
    reviewed=claim.get('semantic_review') or {}
    if reviewed.get('supported') is True and reviewed.get('relevant') is True and reviewed.get('dimension') in {n for n,_ in _MONEY_DIMENSIONS}:
        dimensions.add(reviewed['dimension'])
    return bool(set(money_dimensions(question)) & dimensions)

def number(x):
    try:
        v = Decimal(str(x))
    except InvalidOperation as exc:
        raise ValueError('expected a finite nonnegative numeric scalar') from exc
    if not v.is_finite() or v < 0:
        raise ValueError('invalid nonnegative number')
    return v

# A model may wrap a source's percentage as a scalar string. Accept it only
# when both the value and unit are literally present in the source quote.
# Percentages are expressed in percent points, as the existing commission
# calculation expects; never infer a percentage from an unqualified number.
_VALUE_NUMBER = r'(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
_VALUE_TOKEN = re.compile(r'(?<![\w.,])(?P<number>'+_VALUE_NUMBER+r')(?!\d|[.,]\d)(?P<percent>\s*(?:%|percent\b))?',re.I)
_PERCENT_SCALAR = re.compile(r'(?P<number>'+_VALUE_NUMBER+r')\s*(?:%|percent)',re.I)

def bind_source_value(raw,quote):
    percent = _PERCENT_SCALAR.fullmatch(raw.strip()) if isinstance(raw,str) else None
    if percent:
        quantity = number(percent.group('number').replace(',',''))
    else:
        try:
            quantity = number(raw)
        except ValueError as exc:
            raise ValueError('malformed source value (numeric scalar or source-supported percentage required): '+repr(raw)[:100]) from exc
    candidates = [(number(m.group('number').replace(',','')),bool(m.group('percent')))
                  for m in _VALUE_TOKEN.finditer(quote)
                  if not negative_source_token(quote,m.start())]
    if not any(quantity == value and (not percent or is_percent) for value,is_percent in candidates):
        raise ValueError('numeric value or explicit unit not in quoted evidence')
    return (format(quantity,'f'),'percent') if percent else (raw,None)

def run(state, cycle):
    if cycle['id'] in [c['id'] for c in state['cycles']]:
        raise ValueError('cycle already recorded')
    prior = state['claims']
    accepted, rejected = [], []
    for c in cycle['claims']:
        if not isinstance(c, dict):
            rejected.append({'id': None, 'reason': 'claim must be an object'})
            continue
        try:
            if any(not isinstance(c.get(k), str) for k in ('id', 'url', 'quote', 'retrieved_text', 'statement', 'scope')):
                raise ValueError('missing or malformed claim text field')
            if not isinstance(c.get('uses', []), list) or any(not isinstance(i, str) for i in c.get('uses', [])):
                raise ValueError('malformed prior evidence references')
            u = urlsplit(c['url'])
            if u.scheme != 'https' or not u.hostname or not c['quote'].strip():
                raise ValueError('missing source')
            if norm(c['quote']) not in norm(c['retrieved_text']):
                raise ValueError('quote not present in retrieved passage')
            if 'evidence_span' in c:
                span=c['evidence_span']
                if not isinstance(span,dict) or type(span.get('start')) is not int or type(span.get('end')) is not int or not 0<=span['start']<span['end']<=len(c['retrieved_text']) or c['retrieved_text'][span['start']:span['end']]!=c['quote']:
                    raise ValueError('evidence span does not exactly match retrieved source')
            if not c['statement'].strip() or c['id'] in prior:
                raise ValueError('missing statement or duplicate id')
            if any(i not in prior for i in c.get('uses', [])):
                raise ValueError('prior evidence unavailable')
            if c.get('scope') != 'source_statement':
                raise ValueError('claim is not scoped to what source states')
            value, value_unit = (None,None)
            if c.get('value') is not None:
                value, value_unit = bind_source_value(c['value'],c['quote'])
            dimension = validate_money_claim(c) if cycle.get('research_kind')=='money' else None
            record = {k:v for k,v in c.items() if k != 'retrieved_text'}
            if value_unit:
                record['value']=value
                record['value_unit']=value_unit
            # Untagged/raw data is preserved but never represented as admitted money knowledge.
            record['intelligence_status']='money_knowledge' if dimension else ('market_observation' if c['id'].startswith('permit-') else 'source_observation')
            if dimension:
                record['money_dimension']=dimension
                # Model paraphrases and reviewer interpretations are analysis,
                # not authoritative evidence (even without an explicit number).
                record['statement']=c['quote']
                record['statement_authority']='exact_source_quote_only'
                record['numeric_input_ready']=False
                record.pop('numeric_authority',None)
                record.pop('value_unit',None)
                record['semantic_review']=dict(record['semantic_review'],provider_independence='not established')
                if has_numeric_text(c['quote']) or has_numeric_text(c['statement']) or c.get('value') is not None:
                    # Only the literal source passage is authoritative. A
                    # typed, independently checked commercial variable is
                    # required before using these numbers in calculation.
                    record['statement']=c['quote']
                    record['value']=None
                    record.pop('value_unit',None)
                    record['numeric_authority']='exact_source_quote_only'
                    record['numeric_input_ready']=False

            # A verbatim repost is evidence, not an additional economic
            # relationship or independent corroboration. Preserve provenance
            # and the original accepted claim; never count the repeat as learning.
            if dimension:
                key = tuple(' '.join(record[k].split()) for k in ('quote','statement'))
                original = next((i for i,v in prior.items()
                    if v.get('intelligence_status')=='money_knowledge'
                    and all(isinstance(v.get(k),str) for k in ('quote','statement'))
                    and tuple(' '.join(v[k].split()) for k in ('quote','statement'))==key),None)
                # Overlapping excerpts from the same publisher cannot establish a
                # distinct relationship just by appending surrounding words.
                # Retain the exact passage as evidence; never delete it or
                # assert semantic equivalence beyond the observed overlap.
                if original is None:
                    words=norm(record['quote']).split()
                    for i,v in prior.items():
                        if v.get('intelligence_status')!='money_knowledge' or not isinstance(v.get('url'),str) or not isinstance(v.get('quote'),str):
                            continue
                        same_document=v['url']==record['url']
                        if urlsplit(v['url']).hostname!=urlsplit(record['url']).hostname:
                            continue
                        earlier=norm(v['quote']).split()
                        shared=SequenceMatcher(None,words,earlier,autojunk=False).find_longest_match().size
                        shared_assertion = False
                        if same_document and shared >= 12:
                            sentences = re.split(r'(?<=[.!?]) +', norm(record['quote']))
                            earlier_sentences = set(re.split(r'(?<=[.!?]) +', norm(v['quote'])))
                            commercial_sentences = [
                                sentence for sentence in sentences
                                if money_dimensions(sentence) and _RELATION.search(sentence)
                            ]
                            shared_assertion = bool(commercial_sentences) and all(
                                sentence in earlier_sentences for sentence in commercial_sentences
                            )
                        if shared_assertion or (same_document and shared>=12 and shared>=.7*min(len(words),len(earlier))) or (shared>=20 and shared>=.45*min(len(words),len(earlier))):
                            original=i
                            record['novelty_basis']='overlap_not_proven_distinct'
                            break
                if original is not None:
                    record['intelligence_status']='repeat_evidence'
                    record['repeats_money_knowledge_id']=original
            record['cycle'] = cycle['id']
            record['retrieved_at'] = cycle['retrieved_at']
            prior[c['id']] = record
            accepted.append(c['id'])
        except (ValueError, KeyError, InvalidOperation, TypeError) as e:
            rejected.append({'id': c.get('id'), 'reason': str(e)})
    plans = []
    for p in cycle.get('plans', []):
        if not isinstance(p, dict):
            plans.append({'id': None, 'verdict': 'INVALID', 'reason': 'plan must be an object'})
            continue
        try:
            units = number(p['units'])
            revenue_evidence = p.get('revenue_evidence', [])
            if not isinstance(revenue_evidence, list) or any(i not in prior for i in revenue_evidence):
                raise ValueError('unavailable revenue evidence')
            if any(excluded_affiliate(prior[i].get('url'),prior[i].get('quote'),prior[i].get('statement')) for i in revenue_evidence):
                raise ValueError('provider affiliate/referral reward evidence is outside commercial planning scope')
            if p.get('no_inventory_purchase') is True:
                if units != 0 or p.get('cost_evidence') is not None or not revenue_evidence:
                    raise ValueError('no-inventory plans require zero units, no purchase cost, and revenue evidence')
                cost = Decimal(0)
            else:
                cost = number(prior[p['cost_evidence']]['value']) * units
            if p.get('price_evidence') and 'commission_rate_evidence' in p:
                raise ValueError('ambiguous price evidence')
            if p.get('price_evidence'):
                if p['price_evidence'] not in revenue_evidence:
                    raise ValueError('price evidence missing')
                price = number(prior[p['price_evidence']]['value'])
            elif 'commission_rate_evidence' in p:
                if p['commission_rate_evidence'] not in revenue_evidence:
                    raise ValueError('commission rate evidence missing')
                rate = number(prior[p['commission_rate_evidence']]['value']) / 100
                if rate > 1:
                    raise ValueError('invalid commission percent')
                price = rate * number(p['assumed_sale_value'])
            else:
                price = number(p['price'])
            slots = number(p['slots'])
            if slots != slots.to_integral_value() or units != units.to_integral_value():
                raise ValueError('noninteger inventory')
            gross = price * slots
            fees = gross * number(p['fee_rate'])
            expenses = cost + fees + number(p['other_cost'])
            profit = gross - expenses
            target = number(p['target'])
            cap = number(p['cap'])
            verdict = 'INFEASIBLE' if profit < target or expenses > cap else 'NEEDS_EVIDENCE'
            result={'id':p['id'], 'gross':str(gross), 'expenses':str(expenses), 'profit':str(profit), 'verdict':verdict, 'revenue_evidence':revenue_evidence, 'missing':p.get('missing', []) + ['actual demand and fulfillment proof']}
            if 'deadline_days' in p:
                deadline=p['deadline_days']
                actions=p.get('actions')
                if type(deadline) is not int or deadline<1 or not isinstance(actions,list) or len(actions)<2:
                    raise ValueError('deadline and executable actions required')
                if any(not isinstance(a,dict) or type(a.get('day')) is not int or not 0<=a['day']<=deadline or not isinstance(a.get('action'),str) or len(a['action'].split())<3 for a in actions):
                    raise ValueError('actions must be concrete and within deadline')
                if not any(a['day']==0 for a in actions):
                    raise ValueError('first evidence action must start on day zero')
                result.update({'required_sales':int(slots),'unit_revenue':str(price),'deadline_days':deadline,'actions':sorted(actions,key=lambda a:a['day']),'assumptions':{'fee_rate':str(number(p['fee_rate'])),'other_cost':str(number(p['other_cost']))},'price_evidence':p.get('price_evidence'),'commission_rate_evidence':p.get('commission_rate_evidence')})
            if p.get('planning_mode') in ('model_proposed','conditional_source_calculation_after_model_evidence_gap'):
                result['planning_mode']=p['planning_mode']
            plans.append(result)
        except (ValueError, KeyError, InvalidOperation, TypeError) as e:
            plans.append({'id':p.get('id'), 'verdict':'INVALID', 'reason':str(e)})
    receipt = {'id':cycle['id'], 'accepted':accepted, 'rejected':rejected, 'plans':plans}
    if cycle.get('research_kind')=='money':
        receipt['research_kind']='money'
        receipt['money_knowledge_ids']=[i for i in accepted if prior[i].get('intelligence_status')=='money_knowledge']
        receipt['repeat_evidence_ids']=[i for i in accepted if prior[i].get('intelligence_status')=='repeat_evidence']
        for field in ('source_url','seed_url','failure','research_lane'):
            if cycle.get(field):receipt[field]=cycle[field]
    if cycle.get('research_question'):
        receipt['research_question']=cycle['research_question']
        if cycle.get('research_mode'):receipt['research_mode']=cycle['research_mode']
        if cycle.get('discovery_question'):receipt['discovery_question']=cycle['discovery_question']
        receipt['prior_context_ids']=cycle.get('prior_context_ids',[])
        if cycle.get('shared_reference_ids'):receipt['shared_reference_ids']=cycle['shared_reference_ids']
        if cycle.get('next_question'):
            receipt['next_question']=cycle['next_question']
            if cycle.get('next_question_origin'):receipt['next_question_origin']=cycle['next_question_origin']
        if 'extraction_attempts' in cycle:receipt['extraction_attempts']=cycle['extraction_attempts']
        if 'verification_rejections' in cycle:receipt['verification_rejections']=cycle['verification_rejections']
        if cycle.get('discovery_receipt'):receipt['discovery_receipt']=cycle['discovery_receipt']
        if cycle.get('frontier_source'):receipt['frontier_source']=cycle['frontier_source']
    if 'mechanism_goal' in cycle:
        from planning import map_mechanisms
        receipt['planning_map']=map_mechanisms(cycle['mechanism_goal'],cycle.get('mechanisms'),prior,excluded_affiliate)
        if len(receipt['planning_map']['candidates'])<2:
            receipt['planning_map']['verdict']='NEEDS_EVIDENCE'
            receipt['planning_map']['incomplete']='Fewer than two distinct valid mechanism candidates; no comparison proven.'
    if cycle.get('revision_of'):receipt['revision_of']=cycle['revision_of']
    state['cycles'].append(receipt)
    return receipt

def main():
    path, inp = sys.argv[1:]
    state = json.load(open(path)) if os.path.exists(path) else {'claims':{},'cycles':[]}
    receipt = run(state, json.load(open(inp)))
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
    with os.fdopen(fd, 'w') as f:
        json.dump(state, f, indent=2)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)
    print(json.dumps(receipt, indent=2))

if __name__ == '__main__':
    main()



