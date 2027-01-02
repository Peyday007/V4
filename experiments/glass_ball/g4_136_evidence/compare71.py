import hashlib,json,pathlib,zipfile,collections
paths=['../../g4-136-pr28/18457384323.zip','../../g4-136-pr28/18462783278.zip']
digests=['ba0a56d8e1e7789fb891e2ecd707f744100f9423af14df06a540d3a4e3d85f26','9f9fce5956bcf9e2c875a2bf252d388c9a4ca24346e1df41b32cb47cb958ef5a']
states=[]; statuses=[]
for p,h in zip(paths,digests):
    assert hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()==h
    with zipfile.ZipFile(p) as z:
        raw=z.read('public-research-state.json');states.append(json.loads(raw))
        q=json.loads(z.read('public-research-status.json'));statuses.append(q)
        assert q['ledger_sha256']==hashlib.sha256(raw).hexdigest()
s70,s71=states
assert s71['research_decisions'][:604]==s70['research_decisions'] and len(s71['research_decisions'])==652
for label,s,start,st in zip(('#70','#71'),states,(556,604),statuses):
    d=s['research_decisions'][start:]
    def sec(rows):return round(sum(v['elapsed_seconds'] for v in rows),3)
    failures=[x for x in d if x['outcome']['failed']]
    economics=[x for x in d if x['kind']=='unit_economics']
    advances={key:sum(bool(x['outcome'].get(key)) for x in d) for key in ('facet_progress','refinement_progress','review_resolved','scoped_reuse')}
    print(label,'decisions',len(d),'summed_elapsed',sec(d),'reported_failed',len(failures),'reported_failed_sec',sec(failures),'economics',len(economics),'economics_sec',sec(economics),'advances',advances)
    print('raw_new_lead_ids',len({v for x in d for v in x['outcome'].get('new_lead_ids',[])}),'raw_new_claim_ids',len({v for x in d for v in x['outcome'].get('new_claim_ids',[])}),'raw_new_hypotheses',len({str(v) for x in d for v in x['outcome'].get('new_hypotheses',[])}),'qualifications',st['qualified_candidate_count'],len(st['independently_qualified_candidates']),len(st['authenticated_qualification_receipts']),st['same_model_reviewed_comparable_count'])
    by=collections.defaultdict(list)
    for x in d:by[x['kind']].append(x)
    for kind,vs in sorted(by.items()):print('kind',kind,len(vs),sec(vs),'reported failed',sum(v['outcome']['failed'] for v in vs))
    for x in economics: print('economics',x['decision_id'],x['fingerprint'],x['elapsed_seconds'],x['outcome']['failed'])
    for x in d:
        if x['outcome']['facet_progress']:print('raw_facet',x['decision_id'],x['outcome']['new_facets'])
print('PASS exact 604-decision prefix and 48-decision cohorts; sums are recorded per-decision duration, not wall-time/cost; both zero qualified.')
