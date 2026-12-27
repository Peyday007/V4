"""Exact current preferred standing packet SQL over receipt-derived row projections.
No admission, lease, external effects or production DB. Prior exhaustion variants controlled.
python runner worker.ts workQueue.ts packet_ready_observations.json preferred_scope_observations.json
"""
import copy,hashlib,json,re,sqlite3,sys
from pathlib import Path
worker,queue,receipt_path,scope_path=map(Path,sys.argv[1:])
def blob(s):return hashlib.sha1(b"blob "+str(len(s)).encode()+b"\0"+s).hexdigest()
w,q=worker.read_bytes(),queue.read_bytes()
assert blob(w)=="6ae2e8a5735f0bc57ae4323aec362ab2b17bc6e6"
assert blob(q)=="c601485325616e8e2d8a7fe0752b13bb644f6a98"
claim=re.search(r"export const CLAIMABLE_SQL = `([\s\S]+?)`;",q.decode()).group(1)
exhaust=re.search(r"function standingProducerExhaustionSql\(fragmentMatch: string\): string \{\s*return `([\s\S]+?)`;",q.decode()).group(1)
continuation=re.search(r"export const STANDING_PRODUCER_CONTINUATION_SQL = standingProducerExhaustionSql\(`([\s\S]+?)`\);",q.decode()).group(1)
sql=re.search(r"`(SELECT m\.orchestration_id AS id, replacement\.id AS replacement_id[\s\S]+?)`,\s*\[now, now, now, SYSTEM_COMMERCIAL_PROJECT_ID, grant.id, now, now, now\]",w.decode()).group(1)
sql=sql.replace("${STANDING_PRODUCER_CONTINUATION_SQL}",exhaust.replace("${fragmentMatch}",continuation)).replace("${CLAIMABLE_SQL}",claim)
assert "${" not in sql
record=json.loads(scope_path.read_text())
source={x["run"]:x for x in json.loads(receipt_path.read_text())}
scans={"old":json.loads(record["old_standing_line"].split("GB2_SCAN ",1)[1]),"new":json.loads(record["new_standing_line"].split("GB2_SCAN ",1)[1])}
P="prj_10cb43246ad64cc1acaf"; G="rgl_system_commercial_discovery"
def rows(c):
 s=source[c["run"]]
 scan=copy.deepcopy(scans["new" if c["run"]==52160391740 else "old"])
 lines=[x.split(" ",1)[1] for x in c["lines"]]
 assert f"  standing mission {scan['mission']['id']} RUNNING" in lines
 assert any(scan["round"]["id"]+" OPEN SCAN" in x for x in lines)
 assert f"  standing grant  {G}   active for mission yes" in lines
 hold=next(x for x in lines if x.startswith("  mission hold")).split()
 assert hold[3:5]==["MISSION","HELD"] and hold[5]=="·" and hold[6]=="expires"
 hold_id,expires=hold[2],hold[7]
 assert "held and unexpired yes" in " ".join(hold)
 l=[x.split(" ",1)[1] for x in s["lines"]]
 item=next(x for x in l if re.match(r"      RESEARCH_FRAGMENT \w+ (?:QUEUED|LEASED) attempt ",x))
 id,state,attempt,max_attempt=re.search(r"RESEARCH_FRAGMENT (\w+) (\w+) attempt (\d+)/(\d+)",item).groups()
 ix=next(i for i,x in enumerate(l) if x.startswith("      producer queue "+id+" "))
 _,_,created,available=re.search(r"producer queue \w+ (\w+) · queue ready (yes|no) · created (\S+) · available (\S+)",l[ix]).groups()
 frag=re.search(r"fragment (\w+) · attempts",l[ix+1]).group(1)
 lease=next(x for x in l if x.startswith("      producer lease "+id+" "))
 lease_expiry=lease.split(" expires ")[1]
 now=next(x for x in l if "producer queue receipts" in x).split("sampled ")[1]
 return dict(run=c["run"],scan=scan,hold_id=hold_id,expires=expires,now=now,project=P,grant=G,item=dict(id=id,state=state,attempt_count=int(attempt),max_attempts=int(max_attempt),fragment_id=frag,created_at=created,available_at=available,lease_expires_at=None if lease_expiry=="—" else lease_expiry),expected=c["run"]==52160391740)
fixtures=[rows(c) for c in record["packet_scope_records"]]
def run(f):
 sc=f["scan"];rd,ca,mi=sc["round"],sc["candidate"],sc["mission"];item=f["item"];p=f["project"];g=f["grant"]
 con=sqlite3.connect(":memory:");con.executescript("""
 CREATE TABLE industry_rounds(id,candidate_id,project_id,state,purpose,node_id,bucket_id,opportunity_id,cash_mode_id,opened_at);
 CREATE TABLE russell_missions(id,candidate_id,project_id,goal_id,state,reservation_id,orchestration_id);
 CREATE TABLE russell_budget_reservations(id,goal_id,kind,state,expires_at);
 CREATE TABLE work_items(id,project_id,orchestration_id,work_type,fragment_id,state,available_at,lease_expires_at,attempt_count,max_attempts,created_at,failure_category,priority);
 CREATE TABLE research_fragments(id,parent_fragment_id,orchestration_id,project_id,layer_id,fragment_key,attempt,status);
 """)
 con.execute("INSERT INTO industry_rounds VALUES (?,?,?,?,?,?,?,?,?,?)",(rd["id"],ca["id"],p,rd["state"],rd["purpose"],rd["nodeId"],rd["bucketId"],f.get("opportunity"),None,rd["openedAt"]))
 con.execute("INSERT INTO russell_missions VALUES (?,?,?,?,?,?,?)",(mi["id"],ca["id"],p,g,mi["state"],f["hold_id"],mi["orchestrationId"]))
 con.execute("INSERT INTO russell_budget_reservations VALUES (?,?,?,?,?)",(f["hold_id"],g,"MISSION",f.get("hold_state","HELD"),f["expires"]))
 def work(item,packet,project):
  con.execute("INSERT INTO work_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",(item["id"],project,packet,"RESEARCH_FRAGMENT",item["fragment_id"],item["state"],item["available_at"],item["lease_expires_at"],item["attempt_count"],item["max_attempts"],item["created_at"],item.get("failure_category"),1))
 work(item, f.get("work_packet",mi["orchestrationId"]),p)
 if f.get("prior"):
  q=copy.deepcopy(item);q.update(id="controlled-prior",state="FAILED",attempt_count=2,max_attempts=2,failure_category="ATTEMPTS_EXHAUSTED",created_at="2026-12-27T19:00:00.000Z")
  work(q,mi["orchestrationId"],p)
 now=f["now"]
 selected=con.execute(sql,(now,now,now,P,G,now,now,now)).fetchall()
 con.close()
 assert len(selected)<=1
 return selected
cases=[]
for f in fixtures:
 selected=run(f);assert bool(selected)==f["expected"]
 if selected:assert selected==[(f["scan"]["mission"]["orchestrationId"],None)]
 cases.append(dict(name=f"actual_{f['run']}",selected=selected,expected=f["expected"]))
fresh=fixtures[-1]
def control(name,change,expected,replacement=False):
 f=copy.deepcopy(fresh);change(f);selected=run(f)
 assert bool(selected)==expected,(name,selected)
 if expected:assert selected==[(f["scan"]["mission"]["orchestrationId"],f["item"]["id"] if replacement else None)]
 cases.append(dict(name="controlled_"+name,selected=selected,expected=expected))
control("expired_fresh_no_prior",lambda f:f.update(expires=f["now"]),False)
control("expired_exact_same_fragment_exhaustion",lambda f:f.update(expires=f["now"],prior=True),True,True)
control("foreign_packet",lambda f:f.update(work_packet="orc_other"),False)
control("foreign_project",lambda f:f.update(project="prj_other"),False)
control("other_grant",lambda f:f.update(grant="rgl_other"),False)
control("released_hold",lambda f:f.update(hold_state="SETTLED"),False)
control("not_standing_scope",lambda f:f.update(opportunity="controlled_opportunity"),False)
control("harvested_round",lambda f:f["scan"]["round"].update(state="HARVESTED"),False)
control("terminal_mission",lambda f:f["scan"]["mission"].update(state="DONE"),False)
control("delayed_work",lambda f:f["item"].update(available_at="2026-12-27T20:00:00.000Z"),False)
control("attempt_exhausted",lambda f:f["item"].update(attempt_count=2),False)
control("lease_expired_under_current_hold",lambda f:f["item"].update(state="LEASED",lease_expires_at=f["now"],attempt_count=1),True)
print(json.dumps(dict(worker_blob=blob(w),queue_blob=blob(q),sql_sha256=hashlib.sha256(sql.encode()).hexdigest(),cases=cases,
  actual_scope="Receipt projection of one live producer per snapshot; two old held-leased negatives and current fresh SCAN positive. Old prior lineage not reconstructed; unexpired holds make it irrelevant.",limitations="SELECT only, not actual live read, claim, grant availability check, route/capacity, worker refusal, model or commercial proof. Controlled cases explicitly labeled. No code change justified by this selector."),indent=2))
