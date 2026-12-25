"""Read-only replay of all 16 retained arithmetic refusals on verified module blobs."""
import hashlib,json,sys,subprocess
from pathlib import Path
base_sha='95d3b4043253093d8a4c35933dc51ee9f57dfcb3'
snapshot=Path('/workspace/scratch/bc579b104f17/qualification-lineage-audit-f3532acd')
modules=snapshot/'experiments/glass_ball'
blobs={'investigation.py':'c663316086b06e95a7b73d07840199c1082dda07','qualification.py':'6a657681cb401424fbe70f67a2f75f4db7484254','test_investigation.py':'0222819cbaf0b8642db15cda75fe829abb5784a2'}
for p,sha in blobs.items():
    assert subprocess.check_output(['git','hash-object',str(modules/p)],text=True).strip()==sha
sys.path.insert(0,str(modules))
import investigation as inv
ledger=Path('/workspace/scratch/a7b973be068c/g4-51836815409/receipts/public-research-state.json')
digest=lambda x:hashlib.sha256(x).hexdigest()
before=digest(ledger.read_bytes())
assert before=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
state=json.loads(ledger.read_bytes()); book=state['investigations']
prior_scan=json.loads((snapshot/'qualification-lineage-receipt.json').read_text())
cases=[r for r in prior_scan['noncomputed_latest_dossiers'] if r['classification']=='ARITHMETIC_REFUSED']
assert len(cases)==16
def result_subset(r):
    return {k:r.get(k) for k in ('best','middle','worst','unknown','assumed','scope_issues')}
rows=[]
for case in cases:
    name=case['candidate']; ds=book['dossiers'][name]; d=ds[-1]; m=d['model']; candidate=book['candidates'][name]; f={f['id']:f for p in ds for f in p.get('findings',[])}
    standing=None if d.get('economic_profile')=='transaction_specific' else book['standing']
    row={'candidate':name,'stored_verdict':d['verdict'],'version':d.get('version'),'economic_profile':d.get('economic_profile'),'stored_reason':d['reason'],'unit':m.get('unit'),'buyer':d['frame'].get('customer'),'job':d['frame'].get('job'),'revenue':m.get('revenue'),'direct_costs':m.get('direct_costs'),'contribution':m.get('contribution'),'stored_result':result_subset(d.get('result') or {}),'reopen_reason':inv.reopen_reason(candidate,ds,standing),'unpriced_model_inputs':[i['name'] for i in m.get('inputs',[]) if i.get('low') is None or i.get('high') is None]}
    try:
        inv.compute(m,list(f.values()),standing=standing)
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        row['raw_refusal']=f'{type(exc).__name__}: {exc}'
    else: raise AssertionError(f'{name}: expected exact raw refusal')
    if standing:
        try:
            direct,removed=inv.normalize_automatic_charges(m.get('revenue'),m.get('direct_costs')); clean=dict(m,direct_costs=direct)
            clean,wages=inv.normalize_payroll_charge(clean,list(f.values()))
            row['duplicate_automatic_terms_removed']=removed
            row['payroll_terms_loaded']=wages
            row['normalized_direct_costs']=clean.get('direct_costs')
            rr=inv.compute(clean,list(f.values()),standing=standing)
            row['existing_normalizers_replay']=result_subset(rr)
            row['unresolved_coverage']=inv.uncovered(clean,rr)
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            row['normalizer_refusal']=f'{type(exc).__name__}: {exc}'
        previous=inv.best_earlier(ds,f,standing)
        row['best_earlier']=dict(finished_at=previous['finished_at'],result=result_subset(previous['result'])) if previous else None
    if name=='underutilized_specialized_equipment_sharing':
        row['classification']='UNSUPPORTED_UNIT_AND_LEGS'
        row['decisive_gap']='Buyer cash outflow unit, not operator cash capture; no revenue-role inputs. Twice one-way delivery is a scenario choice; training and liability costs are also on revenue side. No separately source-bound operator take rate or fulfillment cost.'
    elif name=='prepaid_event_access':
        row['classification']='UNSUPPORTED_FINANCING_MODEL'
        row['decisive_gap']='365 would be calendar basis, but no verified financing day-count or actual ticket price, expected attendance, refund rate, payout lag, cost of capital. Merely admitting 365 would not yield meaningful economics.'
    elif name=='smoke_detector_install':
        row['classification']='AMBIGUOUS_AUTOMATIC_TRAVEL'
        row['decisive_gap']='20 units/job; travel multiplied by units without observed trip count or allocation. Refusal prevents deleting legitimate extra trips. Stored result lacks device cost and buyer matching.'
    elif name=='plumbing_emergency_service':
        row['classification']='EXISTING_PAYROLL_NORMALIZER_BUT_WRONG_SCOPE'
        row['decisive_gap']='Existing deterministic payroll normalizer loads sourced wage; original cost_per_ft cites entire repair price as materials/fittings; source hours for a small accessible pipe do not verify 50 feet. Existing recomputation remains invalid as commercial evidence.'
        row['scope_check_quotes']={i:f[i]['quote'] for i in ['fdcc66d98ae','ffcd143eab7','fcf7592ff16','f4d26a21fbb']}
    elif row.get('duplicate_automatic_terms_removed'):
        row['classification']='EXISTING_EXACT_DUPLICATE_NORMALIZER'
        row['decisive_gap']='Existing best_earlier removes exact duplicate automatic terms; negative worst and unverified quantities/costs remain. Any outdated coverage tags stay unresolved, not silently accepted.'
        assert row['existing_normalizers_replay']['worst']<0
        assert row['best_earlier']['result']==row['existing_normalizers_replay']
    else:
        row['classification']='OBSOLETE_MODEL_LACKS_SEPARATE_REVENUE_COST'
        row['decisive_gap']='Original older model provides an untyped net-contribution expression but no current separate revenue/direct_costs or complete coverage; source scope, costs and unknowns require real evidence and appropriate transaction framing.'
        assert not m.get('revenue') and not m.get('direct_costs')
    rows.append(row)
assert digest(ledger.read_bytes())==before
from collections import Counter
counts=Counter(r['classification'] for r in rows)
assert sum(counts.values())==16 and counts['OBSOLETE_MODEL_LACKS_SEPARATE_REVENUE_COST']==8 and counts['EXISTING_EXACT_DUPLICATE_NORMALIZER']==4
report={'base_sha':base_sha,'verified_source_blob_sha':blobs,'ledger_sha256':before,'ledger_unchanged':True,'read_only':True,'qualification_created':False,'counts':dict(counts),'conclusion':'No new deterministic arithmetic repair shown to change a defensible decision. Existing normalizers already handle exact duplicate and payroll corrections; remaining refusals preserve genuine unknowns or unsupported formula. Do not modify verdicts or expand accepted literals to admit incomplete models.','rows':rows}
output=Path(__file__).parent/'arithmetic-refusal-receipt.json'
output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
print(json.dumps(report['counts'],indent=2));print(output,digest(output.read_bytes()))
