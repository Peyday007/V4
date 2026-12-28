"""Exact wage adapter + candidate pool grouping, actual historic questions and current
official rendered table excerpt. Not historical source bytes or live provider results."""
import ast,collections,hashlib,html,json,re,sys
from pathlib import Path
from types import SimpleNamespace
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def extract(path,names,env):
    raw=Path(path).read_bytes();tree=ast.parse(raw)
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets)]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),path,'exec'),env)
    return env,blob(raw)
def main():
    market,invest,ledger,summary,excerpt=sys.argv[1:]
    env,mb=extract(market,{'words','wage','WAGE_TABLE'},dict(re=re,html=html,web=SimpleNamespace(fetch=None)))
    ie,ib=extract(invest,{'combine_wage_leads','relevant_text'},dict(re=re))
    grouping=ie.get('combine_wage_leads',lambda a:a)
    raw=Path(ledger).read_bytes();inv=Path(summary).read_bytes();src=Path(excerpt).read_bytes()
    assert sha(raw)=='15ff80689f0a48d0ca308267adb5d06874be0edf7ae668acf439477bb6fdacc9'
    assert sha(inv)=='c0965b4014a6748a01b1b9fa3e95f6b70de792b5d0d69bf250b87f9a307983b2'
    d=json.loads(raw);counts=collections.Counter(x['name'] for x in json.loads(inv));source=json.loads(src)
    body='\n'.join(x['text'] for x in source['rows'])
    lines={}
    for row in source['rows']:
        if re.search(r'\.{2,}',row['text']):
            title,fields=re.split(r'\.{2,}',row['text'],maxsplit=1)
            if len(fields.split())==4:lines[title.strip()]=(fields.split(),row['line'])
    results=[]
    # Exact examine() dedup by URL, projected on choice of all available wage rows.
    def display(pages):
        seen=set();out=[]
        for p in pages:
            if p['url'] not in seen:
                seen.add(p['url']);out.append(ie['relevant_text'](p['text'],['hourly wage']))
        return '\n'.join(out)
    for name,n in counts.items():
        for rec in d['investigations']['dossiers'][name][-n:]:
            for round in rec.get('rounds',[]):
                for s in round.get('searches',[]):
                    if s['kind']!='wage':continue
                    hits=env['wage'](s['phrase'],lambda *a,**k:body.encode());pool=[dict(x,id='p'+str(i)) for i,x in enumerate(hits)]
                    pristine=json.dumps(pool,sort_keys=True); grouped=grouping(pool)
                    assert json.dumps(pool,sort_keys=True)==pristine
                    old,new=display(pool),display(grouped)
                    checked=[]
                    for item in hits:
                        title=item['title'].removeprefix('BLS hourly wage: ')
                        (emp,mean,annual,median),line=lines[title]
                        assert f'median ${median}, mean ${mean}; {emp} employed' in item['text']
                        assert 'May 2025' in item['text']
                        checked.append(dict(line=line,title=title,old=item['text'] in old,new=item['text'] in new))
                    results.append(dict(candidate=name,question=s['phrase'],historicWageReads=sum(p.get('kind')=='wage' for p in round.get('pages',[])),returned=len(hits),oldPool=len(pool),newPool=len(grouped),rows=checked))
    assert len(results)==9 and sum(x['historicWageReads'] for x in results)==0
    positives={x['candidate']:any(y['new'] and not y['old'] and needle in y['title'] for y in x['rows']) for x in results for candidate,needle in [('septic_tank_pumping_service','Septic tank servicers'),('garage_insulation','Insulation workers')] if x['candidate']==candidate}
    hits=env['wage']('licensed electrician hourly wage',lambda *a,**k:body.encode())
    assert len(hits)==2
    p,q=hits
    controls=[
        [p,dict(q,kind='web')],[p,dict(q,url='https://example.com/')],[p,dict(q,text=q['text'].replace('May 2025','May 2024'))],[p,dict(q,text='unverified row')]]
    assert all(grouping(x)==x for x in controls)
    other=dict(p,kind='guide'); assert grouping([other])==[other]
    oldcount=sum(y['old'] for x in results for y in x['rows']);newcount=sum(y['new'] for x in results for y in x['rows'])
    print(json.dumps(dict(marketBlob=mb,investigationBlob=ib,ledgerSha256=sha(raw),investigationsSha256=sha(inv),excerptSha256=sha(src),officialExcerptRows=len(lines),historicRequests=len(results),historicWageReads=0,oldVisibleRows=oldcount,newVisibleRows=newcount,sourceRowsReturned=sum(x['returned'] for x in results),oldPool=sum(x['oldPool'] for x in results),newPool=sum(x['newPool'] for x in results),controls=5,exactSecondOccupation=positives,results=results,actualProviderTransportOrQualificationMeasured=False),indent=2))
    if not all(positives.values()) or newcount!=sum(x['returned'] for x in results):sys.exit(1)
if __name__=='__main__':main()
