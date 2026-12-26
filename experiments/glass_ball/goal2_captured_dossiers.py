"""Exact historical regression inputs retained in later append-only ledgers.

Do not select latest by index when assertions describe a historical
observation. Missing/replaced captured input is an explicit test failure.
"""
from plan_integration import fingerprint

CAPTURED_51752576246={
    'emergency_generator_monthly_test':'c65f867b1dfa648000dacc3fec3ec74c73121d6bbe9b57f1b7b805341e4cae3a',
    'boiler_annual_safety_inspection':'732e9b5eb5124b0cafcbe436bd27bcf0dae2b9a5470c57b5aed1d022125dda26',
    'venue_rental_coordination':'2167e1ac3b2257aba56e92ac76b330a0d24405a150fed76c4f85aedcc460b145',
}

def historical_prefix(dossiers,candidate):
    rows=dossiers[candidate]
    expected=CAPTURED_51752576246[candidate]
    matches=[i for i,row in enumerate(rows) if fingerprint(row)==expected]
    if len(matches)!=1:
        raise AssertionError(f'{candidate}: expected exactly one original 51752576246 dossier {expected}; found {len(matches)}')
    return rows[:matches[0]+1]

def historical_dossier(dossiers,candidate):
    return historical_prefix(dossiers,candidate)[-1]
