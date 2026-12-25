"""Read-only replay. Usage: python build_receipt.py LEDGER EXACT_GLASS_BALL_DIR OUTPUT."""
import sys,json,hashlib,pathlib
lp,code,out=map(pathlib.Path,sys.argv[1:4])
sys.path.insert(0,str(code.resolve()))
import investigation as i
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=lp.read_bytes()
assert sha(raw)=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
h=sha((code/'investigation.py').read_bytes())
assert h=='65d6a9abf9e69ad34d865c731c6deef7ac0d76300bebc9baf7ed9446bc44382a'
x=json.loads(raw); b=x['investigations']; names=['pressure_washing','hydro_jetting_service']; cases={}
oldkeys=['best','middle','worst','middle_when_the_customer_orders_again','assumed','widened','unknown']
for name in names:
 ds=b['dossiers'][name]; d=ds[-1]; m=d['model']; f={f['id']:f for dd in ds for f in dd.get('findings',[])}
 c=b['candidates'][name]
 cases[name]={'dossier_timestamp':d['finished_at'],'dossier_count':len(ds),'version':d['version'],'historical_verdict':d['verdict'],'historical_result':{k:d['result'].get(k) for k in oldkeys},'exact_old_formula':m['direct_costs'],'reopen_reason':i.reopen_reason(c,ds,b['standing']),'compatible_dossiers':len(i.compatible_dossiers(c,ds))}
 if name=='pressure_washing':
  normalized,removed=i.normalize_automatic_charges(m['revenue'],m['direct_costs'])
  try: i.compute(m,list(f.values()),standing=b['standing'])
  except ValueError as e: refusal=str(e)
  else: raise AssertionError('must refuse')
  corrected=i.best_earlier(ds,f,b['standing'])['result']
  v={k:sum(r)/2 for k,r in corrected['known'].items()}
  physical=(v['crew_hours']+v['extra_crew_hours'])*v['crew_size']*v['hired_wage']*v['payroll_burden']+v['rental_rate']+v['fuel_cost']
  fixed=physical+sum(v[k] for k in ('over_payment_fixed','over_travel','over_insurance','over_winning_the_customer'))
  cases[name].update(current_raw_refusal=refusal,normalized_direct_costs=normalized,removed_duplicates=removed,corrected_retained_model_result={k:corrected.get(k) for k in oldkeys},conditional_middle_break_even_gross_usd=round(fixed/(1-v['over_payment_rate']),2),conditional_middle_contribution_at_advertised_499_usd=round(499*(1-v['over_payment_rate'])-fixed,2))
  specs={
    'f103db3baae':'Whole-house national price $213–449; framed job also contains driveway/walkways and is therefore not a matched bundle.',
    'f65f378cf3f':'One professional house/siding duration 2.3 hours; no matched two-person crew or additional surfaces duration.',
    'f26e45e8eab':'General rental day $45–250; cannot convert to half-day cost without actual rental terms.',
    'f709e357c9e':'Generic national construction laborer wage, not observed pressure-washing technician job expense.'
  }
  cases[name].update(disposition='Historical negative is invalid under duplicate cost and scope controls; not viable/qualified proof. Corrected best is positive only conditional on old unverified extrema; corrected midpoint and repeat midpoint remain negative.',new_primary_advertised_comparator={'url':'https://www.procarecommercialcleaningservices.com/residential-pressure-cleaning','scope':'Miami-Dade/Broward residential single-family up to 2,000 sq ft, walls/windows/porch/driveway/sidewalks/walkways/patio/pool deck, roof excluded','advertised_retail_package_usd':499,'limit':'Posted asking price, not observed paid transaction or wholesale cost; not permission to subcontract or verified new entrant access.'},decisive_remaining='Matched buyer payment for complete specified job, confirmed labor in person-hours, actual supplier quote or self-delivery expense and customer acquisition economics; no contact, budgets or execution authorized.')
 else:
  specs={
    'fac981f04e0':'Residential hydro-jetting price $600–1,400 cannot establish industrial manufacturing facility 500 ft 12-inch buyer price.',
    'f468a9cf421':'General Chicago 3–4 hours for severe/long/commercial jobs, not exact 500-foot 12-inch industrial person-hours.',
    'f77e3eb736c':'Industrial/municipal $1,000–3,000+ with pressure specification is not evidence of a truck purchase; original model misused as truck capital.'
  }
  cases[name].update(disposition='Historical buyer-scope mismatch plus inadmissible truck startup cost, assumed equipment allocation/disposal and no entrant acquisition evidence. Do not transfer any retail, public, or assumed numbers into profitability.',new_primary_context=[{'url':'https://d3n9y02raazwpg.cloudfront.net/gatewaydistrict/3831dffa-500d-11ef-bafe-005056a89546-45496d7a-89b1-4c32-91dc-bd376b79a63e-1744811228.pdf#page=39','scope':'Gateway Services district public infrastructure procurement bids, line for 6–12-inch heavy/mechanical sewer cleaning and CCTV quantity 500','three_bid_line_totals_usd':[5000,2375,2405],'limit':'Bid submissions (not paid invoices), public sewer authority rather than private plant, CCTV bundled, excludes separate mobilization and other line-item terms; no supplier quote.'},{'url':'https://ppines.legistar.com/LegislationDetail.aspx?GUID=AA1A5D1C-8B7E-4A7A-89CA-41140733E449&ID=7806135&Options=&Search=','scope':'Pembroke Pines municipal jet-vac truck acquisition authorized not-to-exceed price','buyer_authorization_usd':604057.56,'limit':'Different truck specification and public capital purchase, not exact model, rental price or evidence of cash clearing. It shows capital assumption cannot be relied on.'}],decisive_remaining='Exact accessible private manufacturing buyer actual scope and paid price/award; licensed/insured subcontract fulfillment permission and matched quote including mobilization and waste handling; cleared cash terms and lawful operating requirements. Distinct public procurement lane is not the original candidate.')
 cases[name]['finding_contradictions']=[{'finding_id':fid,'url':f[fid]['url'],'finding_sha256':sha(json.dumps(f[fid],sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()),'defect':defect} for fid,defect in specs.items()]
def stub(op,prompt,payload,limit):
 for r in payload['candidates']:
  if r['name'] in names:
   cases[r['name']]['actual_current_choose_eligibility']={k:r.get(k) for k in ['name','verdict','reason','integrity_recheck','times_investigated','decision_query']}
 return {'chosen':[]}
i.choose(x,stub,1)
assert all(c['actual_current_choose_eligibility']['integrity_recheck'] for c in cases.values())
result={'schema':'g1-abandoned-ranking-integrity-replay-v1','branch_head':'95d3b4043253093d8a4c35933dc51ee9f57dfcb3','investigation_source_sha256':h,'ledger_sha256':sha(raw),'github_run_id':51836815409,'github_artifact_id':17868948686,'method':'Latest abandoned dossiers excluding three previously repaired cases were inspected for consequential erroneous negative economics. Two concrete examples are replayed; deterministic dummy chooser capture checks actual eligibility without a model. No further ranking of opportunities or claim that other historical negatives are defensible. Preserve history.','cases':cases,'overall':'Two historic negatives invalidated as genuine scope/assumption problems; exact current controls already reopen both and safely normalize exact duplicate charges, so do not patch/re-run those controls needlessly. Neither is independently qualified or displaces stronger buyer-payment-backed contenders based on these facts.','new_costs_usd':0,'live_actions':False}
out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
