"""Controlled SQLite replay of exact V5 native library pagination SQL and DDL.
Production data are not available; exact workflow times supply actual bottleneck evidence."""
import hashlib,json,re,sqlite3,sys,time
from pathlib import Path
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sqls(path):
    code=Path(path).read_text().split('export async function constructedArrangementsPage(',1)[1].split('/**',1)[0]
    return re.findall(r'`(SELECT \* FROM monetization_paths.*?)`',code,re.S)
def setup(schema):
    db=sqlite3.connect(':memory:')
    full=Path(schema).read_text()
    table=full.split('CREATE TABLE monetization_paths_rebuilt (',1)[1].split('\n);',1)[0]
    db.execute('CREATE TABLE monetization_paths ('+table+'\n)')
    for sql in re.findall(r'CREATE (?:UNIQUE )?INDEX IF NOT EXISTS .*?;',full,re.S):
        if 'ON monetization_paths(' in sql:db.execute(sql)
    db.execute('ALTER TABLE monetization_paths ADD COLUMN position_json TEXT')
    db.execute('ALTER TABLE monetization_paths ADD COLUMN position_key TEXT')
    db.execute('CREATE INDEX idx_monetization_paths_position ON monetization_paths(project_id, position_key)')
    # Scale of 9,908 constructed rows + 74 MB JSON was documented in exact source.
    # Controlled payloads, IDs, dates and mixed verdicts, not actual private rows.
    payload='x'*7360
    rows=[]
    for i in range(9908):
        stamp=f'2026-11-{1+i//500:02d}T00:00:00.000Z'
        sig=f'{i:032x}'
        doc=json.dumps({'version':1,'arrangement':{'signature':sig,'composedUnder':f'under-{i}','label':payload}})
        if i==507:doc='{bad json' # preserve exact legacy malformed bytes
        rows.append((f'mpx_{i:06d}','target','SERVICE_FEE','title','CONSTRUCTED',stamp,stamp,sig,doc,'FORWARD','digest','REFUTED' if i%17==0 else None,'digest' if i%17==0 else None))
    for i in range(600):
        rows.append((f'external_{i:06d}','other','SERVICE_FEE','title','CONSTRUCTED','2026-11-01','2026-11-01',f'{i:032x}','{}','FORWARD','digest',None,None))
    db.executemany('INSERT INTO monetization_paths(id,project_id,method,title,origin,created_at,updated_at,design_signature,design_json,construction_origin,inputs_digest,research_verdict,verdict_inputs_digest) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',reversed(rows))
    db.executemany("INSERT INTO monetization_paths(id,project_id,method,title,origin,created_at,updated_at,industry_node_id) VALUES (?, 'target','SERVICE_FEE','other','SEED','2026-11-01','2026-11-01',?)",[(f'nonconstructed_{i}',f'node_{i}') for i in range(250)])
    db.execute('ANALYZE')
    return db
def run(db, queries, project='target',page=500,tuple_cursor=False):
    cur=None;count=0;pages=0;digest=hashlib.sha256();opcodes=0;ids=[]
    def tick():
        nonlocal opcodes
        opcodes+=1
        return 0
    db.set_progress_handler(tick,100)
    start=time.perf_counter()
    while True:
        q=queries[0] if cur else queries[1]
        params=(project,*cur,page) if cur and tuple_cursor else (project,cur[0],cur[0],cur[1],page) if cur else (project,page)
        c=db.execute(q,params);rows=c.fetchall();pages+=1
        for row in rows:
            packed=json.dumps(row,ensure_ascii=True,separators=(',',':')).encode();digest.update(packed);digest.update(b'\n')
            ids.append(row[0]);count+=1
        if len(rows)<page:break
        cur=(rows[-1][[x[0] for x in c.description].index('created_at')],rows[-1][0])
    elapsed=time.perf_counter()-start
    db.set_progress_handler(None,0)
    assert len(set(ids))==count
    return {'count':count,'pages':pages,'digest':digest.hexdigest(),'approx_sql_vm_ops':opcodes*100,'wall_seconds_including_hash':round(elapsed,5)}
def explain(db,queries,tuple_cursor):
    p=('target','2026-11-17T00:00:00.000Z','mpx_008020',500) if tuple_cursor else ('target','2026-11-17T00:00:00.000Z','2026-11-17T00:00:00.000Z','mpx_008020',500)
    return {'first':[r[-1] for r in db.execute('EXPLAIN QUERY PLAN '+queries[1],('target',500))],
            'tail':[r[-1] for r in db.execute('EXPLAIN QUERY PLAN '+queries[0],p)]}
if __name__=='__main__':
    base,new,schema,index,trace=sys.argv[1:]
    actual=Path(trace).read_text()
    assert sha(trace)=='28b36e777bf9a9dbc9aab91ff9427963f7957ead4bb1e16178015c8b6746d7b5'
    stage=[int(x) for x in re.findall(r'trace construct \+(\d+)ms \(\d+ms\) construction library indexed',actual)]
    assert len(stage)==5
    db=setup(schema);oldq=sqls(base);newq=sqls(new)
    assert len(oldq)==len(newq)==2
    old=run(db,oldq);oldplan=explain(db,oldq,False)
    db.executescript(Path(index).read_text());db.execute('ANALYZE')
    indexed_or=run(db,oldq);indexed_or_plan=explain(db,oldq,False)
    newplan=explain(db,newq,True);newresult=run(db,newq,tuple_cursor=True)
    for field in ('count','pages','digest'):assert old[field]==indexed_or[field]==newresult[field],field
    assert old['count']==9908
    for project,page,n in [('other',500,600),('absent',499,0),('target',997,9908),('target',2000,9908)]:
        a=run(db,oldq,project,page);b=run(db,newq,project,page,True)
        assert a['count']==b['count']==n and a['digest']==b['digest'] and a['pages']==b['pages']
    assert all(any('TEMP B-TREE' in p for p in x) for x in oldplan.values()),oldplan
    assert all('TEMP B-TREE' not in p for x in newplan.values() for p in x),newplan
    assert any('created_at,id' in p.replace(' ','') for p in newplan['tail']),newplan
    out={'protocol':'goal2_native_library_keyset_replay_v1','actual_stage_ms':stage,'actual_aggregate_ms':sum(stage),'actual_receipt_sha256':sha(trace),'controlled_sqlite_version':sqlite3.sqlite_version,'source_sha256':sha(base),'schema_sha256':sha(schema),'proposed_source_sha256':sha(new),'migration_sha256':sha(index),'old':old,'new':newresult,'old_plan':oldplan,'indexed_or':indexed_or,'indexed_or_plan':indexed_or_plan,'new_plan':newplan,'negative_controls':['other project','absent project','different page sizes','equal created_at ties','unconstructed rows excluded','malformed design JSON bytes preserved'],'limits':'Actual production query plan, rows, PostgreSQL performance and wall time are unverified. Controlled SQLite rows only.'}
    print(json.dumps(out,indent=2,sort_keys=True))
