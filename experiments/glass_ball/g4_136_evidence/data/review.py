import collections, hashlib, json, pathlib, subprocess, sys, zipfile
P=pathlib.Path(__file__).resolve().parent
def dig(b):return hashlib.sha256(b).hexdigest()
def unique(items):
    x=dict(items); assert len(x)==len(items),'duplicate JSON key';return x
def parse(b):return json.loads(b,object_pairs_hook=unique)
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
pins=parse((P/'expected.json').read_bytes())
for tag,name in [('base','18457384323.zip'),('stage','18462783278.zip')]:
    allowed={'public-research-state.json','public-research-status.json'}
    with zipfile.ZipFile(P/name) as z:
        assert set(z.namelist())==allowed and len(z.namelist())==2
        for n in sorted(allowed):
            b=z.read(n);assert b==(P/tag/n).read_bytes()
            f=next(v for v in pins[tag]['files'] if v['path'].rsplit('/',1)[-1]==n)
            assert (blob(b),len(b),f['mode'])==(f['sha'],f['size'],'100644')
            print(tag,n,'Git',blob(b),'SHA256',dig(b),'bytes',len(b))
srcpin={f['path'].rsplit('/',1)[-1]:f for f in pins['base']['files']}
srcs=list((P/'source').glob('*.py'))+[P/'source/research-tick.json']
for p in sorted(srcs):
    b=p.read_bytes(); assert blob(b)==srcpin[p.name]['sha'] and len(b)==srcpin[p.name]['size']
print('Exact reviewed source/catalog files:',len(srcs))
def load(tag,n):return parse((P/tag/n).read_bytes())
O=load('base','public-research-state.json'); N=load('stage','public-research-state.json')
os=load('base','public-research-status.json');ns=load('stage','public-research-status.json')
for tag,s in [('base',os),('stage',ns)]:
    assert s['ledger_sha256']==dig((P/tag/'public-research-state.json').read_bytes())
    assert s['source_catalog_sha256']==dig((P/'source/research-tick.json').read_bytes())
    assert s['green_light'] is False and s['qualified_candidate_count']==0 and s['same_model_reviewed_comparable_count']==0 and not s['authenticated_qualification_receipts'] and not s['independently_qualified_candidates']
assert O['claims'].keys()<=N['claims'].keys()
assert all(k==v['id'] for k,v in N['claims'].items())
assert all(N['claims'][k]==v for k,v in O['claims'].items())
assert len({(v['url'],v['quote']) for v in N['claims'].values()})==len(N['claims'])
newids=set(N['claims'])-set(O['claims']);print('Prior exact claims:',len(O['claims']),'new:',len(newids),'distinct source/quote pairs:',len(N['claims']))
for key in ['cycles','research_decisions','discovery_batches']:
    a,b=O[key],N[key]; assert b[:len(a)]==a;print('Append-only',key,len(a),'->',len(b))
assert N['investigations']==O['investigations'];print('Exact investigations (candidate/dossier/decision/standing):',[(k,len(v)) for k,v in N['investigations'].items()])
for key in ['candidate_reviews','candidate_quality_benchmarks']:
    assert N[key]==O[key]; print('Exact retained', key, len(N[key]))
assert O['public_discovery_leads'].keys()<=N['public_discovery_leads'].keys()
print('Public discovery lead identity:',len(O['public_discovery_leads']),'->',len(N['public_discovery_leads']))
newcy=N['cycles'][len(O['cycles']):]; newde=N['research_decisions'][len(O['research_decisions']):]
ckeys={x['id'] for x in newcy};assert len(ckeys)==len(newcy) and not ckeys&{x['id'] for x in O['cycles']}
dkey=lambda x:(x['decision_id'],x['completed_at'])
dkeys={dkey(x) for x in newde};assert len(dkeys)==len(newde) and not dkeys&{dkey(x) for x in O['research_decisions']}
print('Distinct new cycle IDs and decision/time pairs:',len(ckeys),len(dkeys))
accept=collections.Counter(x for c in newcy for x in c.get('accepted',[]))
knowledge=collections.Counter(x for c in newcy for x in c.get('money_knowledge_ids',[]))
repeats=collections.Counter(x for c in newcy for x in c.get('repeat_evidence_ids',[]))
outcomes=collections.Counter(x for d in newde for x in d['outcome']['new_claim_ids'])
for k in sorted(newids):
    v=N['claims'][k]
    assert v['value'] is None and v['numeric_input_ready'] is False and v['uses']==[] and v['statement_authority']=='exact_source_quote_only'
    assert accept[k]==1
    cycle=next(c for c in newcy if k in c.get('accepted',[]));assert v['cycle']==cycle['id']
    if v['intelligence_status']=='money_knowledge':
        assert knowledge[k]==1 and repeats[k]==0 and outcomes[k]==1
    else:
        assert v['intelligence_status']=='repeat_evidence' and knowledge[k]==0 and repeats[k]==1 and outcomes[k]==0
        ds=[d for d in newde if k in str(d['outcome'].get('error'))];assert len(ds)==1 and ds[0]['outcome']['failed'] is True
    print(k,v['intelligence_status'],'accepted exactly',accept[k],'new_claim_ids',outcomes[k])
assert set(accept)==newids and ns['retained_money_findings']-os['retained_money_findings']==8
print('No numeric use; one repeat is failed outcome receipt, not a success/retained finding; retained',os['retained_money_findings'],'->',ns['retained_money_findings'])
# Independent exact runtime status regeneration, network/subprocess denied in child.
result=subprocess.run([sys.executable,str(P/'offline_status.py')],cwd=P/'source',capture_output=True)
assert result.returncode==0,result.stderr.decode()[:2000]
assert result.stdout==(P/'stage/public-research-status.json').read_bytes()
print('Protected runtime regenerated byte-identical status SHA256',dig(result.stdout),'exit',result.returncode)
print('PASS: #7 receiving data integrity independently verified on exact #28 open head; not review/merge/adoption or qualification.')
