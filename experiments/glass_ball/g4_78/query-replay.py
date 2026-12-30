"""Exact event identity from 52640466885; hypothetical missing reason/DB identity
controls, not a retrieval of hidden current reason. SQL emits only allowlisted
item-final category/status and already-visible identifiers."""
from pathlib import Path
import json, sqlite3, sys, hashlib
sql=Path(__file__).with_name('exact-existing-event-redacted.sql').read_text()
f=json.loads(Path(__file__).with_name('observations.json').read_text())
e=next(x for x in f['events'] if x['id']=='bev_20ade67262ec42dda1bd')
l=next(x for x in f['leases'] if x['item']==e['item'] and x['gen']==1)
assert e['safe']['completion']['total']==2 and all(x['result']=='thrown' for x in e['safe']['completion']['calls'])
project='prj_10cb43246ad64cc1acaf'
worker='CONTROLLED_SAME_WORKER'
def read(reason=None,event={},lease={},item={},extra=[]):
 db=sqlite3.connect(':memory:')
 db.executescript('''
 CREATE TABLE bin_events(id,at,outcome,reason,work_item_id,project_id,bin_id,event_type,evidence_class,workload_class,worker_id);
 CREATE TABLE work_items(id,project_id,orchestration_id,work_type);
 CREATE TABLE work_leases(work_item_id,project_id,worker_id,lease_generation,ended_at,outcome);
 ''')
 ev=dict(id=e['id'],at=e['at'],outcome='RELEASED_TRANSIENT',reason=reason,work_item_id=e['item'],project_id=project,bin_id=f['bin'],event_type='FREE_LANE_ITEM',evidence_class='MEASURED',workload_class='RESEARCH_FRAGMENT',worker_id=worker)|event
 le=dict(work_item_id=l['item'],project_id=project,worker_id=worker,lease_generation=l['gen'],ended_at=l['ended'],outcome=l['outcome'])|lease
 wi=dict(id=e['item'],project_id=project,orchestration_id=f['packet'],work_type='RESEARCH_FRAGMENT')|item
 db.execute('INSERT INTO work_items VALUES (?,?,?,?)',tuple(wi.values()))
 db.execute('INSERT INTO work_leases VALUES (?,?,?,?,?,?)',tuple(le.values()))
 for r in [ev]+[ev|x for x in extra]: db.execute('INSERT INTO bin_events VALUES (?,?,?,?,?,?,?,?,?,?,?)',tuple(r.values()))
 out=db.execute(sql).fetchall();db.close();return out
prefix='model '+e['safe']['route']['selected']+': model call failed ['
def msg(tag,words):return prefix+tag+']: '+words
checks=[]
def ck(name,actual,expected):
 assert actual==expected,(name,actual,expected)
 checks.append(name)
def out(tag=None,status=None):return [(e['id'],e['at'],'RELEASED_TRANSIENT',tag,status)]
ck('actual unknown reason stays unknown',read(),out())
for tag,status in [('credentials','401'),('task routing','404'),('unclassified','413'),('provider availability','429'),('provider availability','503'),('database','500')]:
 ck('controlled exact '+tag+' '+status,read(msg(tag,'cheap lane HTTP '+status+' (standing claims extraction)')),out(tag,status))
for val in ['fetch timed out PRIVATE_FIXTURE','malformed cheap lane HTTP 429','cheap lane HTTP 429 PRIVATE_FIXTURE','cheap lane HTTP 200','cheap lane HTTP 4xx','cheap lane HTTP 666','cheap lane HTTP 429 (standing claims extraction) PRIVATE_FIXTURE']:
 ck('unknown status no raw output: '+val,read(msg('provider availability',val)),out('provider availability'))
ck('unknown tag',read(msg('PRIVATE_FIXTURE','cheap lane HTTP 429')),out())
ck('wrong route',read(msg('provider availability','cheap lane HTTP 429').replace(e['safe']['route']['selected'],'other/model')),out())
for k,v in [('id','other'),('project_id','other'),('bin_id','other'),('event_type','OTHER'),('evidence_class','INFERRED'),('workload_class','RESEARCH_VERIFY'),('worker_id','different'),('outcome','SUBMITTED'),('at','2026-12-29T23:42:57.000Z')]:
 ck('wrong event '+k,read(msg('provider availability','cheap lane HTTP 429'),event={k:v}),[])
for k,v in [('worker_id','other'),('lease_generation',2),('ended_at',None),('outcome','FAILED')]:
 ck('wrong lease '+k,read(msg('provider availability','cheap lane HTTP 429'),lease={k:v}),[])
ck('wrong packet',read(msg('provider availability','cheap lane HTTP 429'),item={'orchestration_id':'other'}),[])
ck('other event does not replace exact target',read(msg('provider availability','cheap lane HTTP 429'),extra=[{'id':'another','reason':msg('credentials','cheap lane HTTP 401')}]),out('provider availability','429'))
print(json.dumps(dict(passed=len(checks),checks=checks,reason_actual='NOT_CAPTURED',sql_sha256=hashlib.sha256(sql.encode()).hexdigest()),indent=2))
