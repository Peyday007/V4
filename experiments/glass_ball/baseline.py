"""Isolated Glass Ball experiment. No network, model, database or deployment dependency.
The existing research agent supplies freshly retrieved evidence and proposed plans.
Source matching is a mechanical provenance check, not independent truth verification.
Usage: python baseline.py STATE.json CYCLE.json
"""
import json, os, re, sys, tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

def norm(s):
    return ' '.join(str(s).split()).casefold()

def excluded_affiliate(*parts):
    """Owner excludes provider affiliate/referral-reward programs, not independent brokerage."""
    text=' '.join(str(p or '') for p in parts)
    return bool(re.search(r'\baffiliate(?:s)?\b|\breferral[-_/ ]+(?:program|reward|bonus|commission)\b|\bcompany[-_/ ]+referral\b|\bcommission on (?:your |a |the )?referral',text,re.I))

def number(x):
    v = Decimal(str(x))
    if not v.is_finite() or v < 0:
        raise ValueError('invalid nonnegative number')
    return v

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
            if not c['statement'].strip() or c['id'] in prior:
                raise ValueError('missing statement or duplicate id')
            if any(i not in prior for i in c.get('uses', [])):
                raise ValueError('prior evidence unavailable')
            if c.get('scope') != 'source_statement':
                raise ValueError('claim is not scoped to what source states')
            if c.get('value') is not None:
                value = str(number(c['value']))
                compact = c['quote'].replace(',', '').replace('$', '')
                import re
                if not re.search(r'(?<![0-9.])' + re.escape(value) + r'(?![0-9.])', compact):
                    raise ValueError('numeric value not in quoted evidence')
            record = {k:v for k,v in c.items() if k != 'retrieved_text'}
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
    if cycle.get('research_question'):
        receipt['research_question']=cycle['research_question']
        receipt['prior_context_ids']=cycle.get('prior_context_ids',[])
        if cycle.get('next_question'):receipt['next_question']=cycle['next_question']
        if 'verification_rejections' in cycle:receipt['verification_rejections']=cycle['verification_rejections']
        if cycle.get('discovery_receipt'):receipt['discovery_receipt']=cycle['discovery_receipt']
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

