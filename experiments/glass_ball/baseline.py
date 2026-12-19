"""Isolated Glass Ball experiment. No network, model, database or deployment dependency.
The existing research agent supplies freshly retrieved evidence and proposed plans.
Source matching is a mechanical provenance check, not independent truth verification.
Usage: python baseline.py STATE.json CYCLE.json
"""
import json, os, sys, tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

def norm(s):
    return ' '.join(str(s).split()).casefold()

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
            cost = number(prior[p['cost_evidence']]['value']) * number(p['units'])
            price = number(p['price'])
            slots = number(p['slots'])
            if slots != slots.to_integral_value() or number(p['units']) != number(p['units']).to_integral_value():
                raise ValueError('noninteger inventory')
            gross = price * slots
            fees = gross * number(p['fee_rate'])
            expenses = cost + fees + number(p['other_cost'])
            profit = gross - expenses
            target = number(p['target'])
            cap = number(p['cap'])
            verdict = 'INFEASIBLE' if profit < target or expenses > cap else 'NEEDS_EVIDENCE'
            plans.append({'id':p['id'], 'gross':str(gross), 'expenses':str(expenses), 'profit':str(profit), 'verdict':verdict, 'missing':p.get('missing', []) + ['actual demand and fulfillment proof']})
        except (ValueError, KeyError, InvalidOperation, TypeError) as e:
            plans.append({'id':p.get('id'), 'verdict':'INVALID', 'reason':str(e)})
    receipt = {'id':cycle['id'], 'accepted':accepted, 'rejected':rejected, 'plans':plans}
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

