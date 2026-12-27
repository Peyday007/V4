"""Do not pay to restate a correctly derived but buyer-unverified reference.

Narrow exact filter tariff shape, not a general tariff parser or price admission.
The ordinary calculation MUST already have rejected the derived figure. The
receipt explains the price gap, but leaves the original model/result unchanged.
"""
from decimal import Decimal, InvalidOperation
import re

MONEY=r'(\d+\.\d{2})'
MINIMUM=re.compile(r'^Minimum charge: \$'+MONEY+r' includes up to (\d+) filters\. (Each additional filter: \$'+MONEY+r' Includes free inspection, labor and materials\.)$')
FACILITY=re.compile(r'\bfacilit|\bcommercial\b|\boffice buildings?\b',re.I)
EXAMPLE=re.compile(r'^(?:for example,|hypothetical:|worked example:|example calculation:)',re.I)
WAGE=re.compile(r'\b(?:wages?|salary|salaries)\b|\b(?:techs?|technicians?)\s+(?:earn|make)\b',re.I)
PRICE_SIGNAL=re.compile(r'\b(?:pay|pays|paid|price[ds]?|charge[ds]?|bill(?:ed|ing)?|fees?|per visit|per service|per contract)\b',re.I)
WORDS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,
       'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,'seventeen':17,
       'eighteen':18,'nineteen':19,'twenty':20}
JOB_COUNT=re.compile(r'\b(\d+|'+ '|'.join(WORDS)+r')(?:\s+\d+[x×]\d+[x×]\d+[-‑–]in)?\s+filters\b',re.I)


def decimal(v):
    if type(v) not in (int,float):
        raise ValueError('not numeric')
    n=Decimal(str(v))
    if not n.is_finite():
        raise ValueError('not finite')
    return n


def deferred_tier_retry(model,result,findings,frame):
    """Return an advisory receipt only for the exact unverified source tariff.
    Any possible alternative buyer-specific priced quote retains normal retry.
    No positive or negative commercial conclusion, no edited input or result.
    """
    try:
        if not FACILITY.search(frame.get('customer','')) or result.get('best') is not None or result.get('worst') is not None:
            return None
        rows=model['inputs']
        revenues=[r for r in rows if r.get('role')=='revenue']
        if len(revenues)!=1:
            return None
        revenue=revenues[0]
        name=revenue['name']
        if model['revenue'].strip()!=name or name not in result['unknown'] or not result['dropped'].get(name,'').startswith('no cited finding states '):
            return None
        counts=[r for r in rows if r.get('name')=='filter_count']
        if len(counts)!=1:
            return None
        quantity=counts[0]
        count=decimal(quantity['low'])
        if quantity.get('role')!='choice' or quantity.get('finding_ids') or count!=decimal(quantity['high']) or count!=count.to_integral_value():
            return None
        if result['known'].get('filter_count')!=[int(count),int(count)]:
            return None
        matches=JOB_COUNT.findall(frame.get('job',''))
        if len(matches)!=1 or (WORDS[matches[0].lower()] if matches[0].lower() in WORDS else int(matches[0]))!=count:
            return None
        if not re.search(r'\bfilter change\b',model.get('unit',''),re.I) or not re.search(r'\('+str(int(count))+r'\)',model['unit']):
            return None
        ids=revenue['finding_ids']
        if not isinstance(ids,list) or len(ids)!=2 or len(set(ids))!=2:
            return None
        held={f['id']:f for f in findings}
        if len(held)!=len(findings):
            return None
        first,second=(held[i] for i in ids)
        if not MINIMUM.fullmatch(first['quote']):
            first,second=second,first
        match=MINIMUM.fullmatch(first['quote'])
        if not match or match[3]!=second['quote']:
            return None
        base,included,increment=Decimal(match[1]),int(match[2]),Decimal(match[4])
        if included<=0 or count<=included or base<=0 or increment<=0:
            return None
        if not first.get('url') or first['url']!=second.get('url'):
            return None
        for f,amount,unit in ((first,base,f'per service visit (up to {included} filters)'),(second,increment,'per additional filter')):
            if (f.get('source_kind')!='web' or f.get('basis')!='observed' or f.get('supports')!='economics'
                or f.get('unit')!=unit or FACILITY.search(f['quote'])
                or decimal(f['low'])!=amount or decimal(f['high'])!=amount):
                return None
        total=base+(count-included)*increment
        if decimal(revenue['low'])!=total or decimal(revenue['high'])!=total:
            return None
        for f in findings:
            if f['id'] in ids or f.get('supports')!='economics' or f.get('source_kind')=='wage':
                continue
            quote=f.get('quote','')
            if f.get('source_kind')=='contracts':
                return None
            if FACILITY.search(quote) and '$' in quote:
                if EXAMPLE.search(quote) and not re.search(r'\.\s+[A-Z]',quote):
                    continue # unambiguously one illustrative sentence
                if WAGE.search(quote) and not PRICE_SIGNAL.search(quote):
                    continue # unambiguously an earnings quote
                return None
        return {'authority':'REFERENCE_ONLY_BUYER_UNVERIFIED','revenue_input':name,
                'source_ids':[first['id'],second['id']],'source_url':first['url'],
                'reference_only_total_usd':format(total,'.2f'),
                'minimum_usd':format(base,'.2f'),'increment_usd':format(increment,'.2f'),
                'included_filters':included,'chosen_filters':int(count),
                'next_required':'buyer-specific quoted price for the same transaction; keep revenue unknown'}
    except (AttributeError,KeyError,TypeError,ValueError,InvalidOperation,OverflowError):
        return None
