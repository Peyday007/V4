"""Exact reconstructed G1 stage feeds proposed V5 gate in controlled test only."""
import hashlib,json,sys,subprocess,tempfile
from pathlib import Path
g1=Path(sys.argv[1]).resolve();v5=Path(sys.argv[2]).resolve()
sys.path[:0]=[str(v5),str(g1)]
from test_gb2_task_review_gate import fixture,gate,TASK_TIME,TASK_COMMENT_TIME,comment,task_body
from exclusive_task_replay import MANIFEST_PROTOCOL

def emit(root,name,value):
 raw=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
 (root/(name+".json")).write_bytes(raw)
 return hashlib.sha256(raw).hexdigest()

def cli(root,hashes,expected=None):
 pin=emit(root,"manifest",dict(protocol=MANIFEST_PROTOCOL,artifacts=hashes))
 cmd=[sys.executable,str(g1/"exclusive_task_replay.py"),str(root),pin]
 if expected:cmd+=["--expected-packet-fingerprint",expected]
 r=subprocess.run(cmd,check=True,capture_output=True,text=True,cwd=g1)
 return json.loads(r.stdout)

rows=[]
for n in (0,2):
 args,sc=fixture(n);bundle,sr,source_receipt,focus,manual,ctx,v4_ref=args
 admitted,count=gate.validate_receipt(bundle,source_receipt,ctx)
 ss=gate.summary(bundle,source_receipt,admitted,count)
 sb={"protocol":gate.REVIEW_PROTOCOL,"context":ctx,"bundle_fingerprint":gate.fingerprint(bundle),
     "request_fingerprint":gate.fingerprint(sr),"responses":source_receipt["responses"]}
 proposals={x["candidate"]:x["proposal"] for x in manual["items"] if x["proposal"] is not None}
 with tempfile.TemporaryDirectory() as d:
  root=Path(d);hashes={role:emit(root,role,value) for role,value in (("focus",focus),("source_request",sr),("source_response",sb),("source_summary",ss),("proposals",proposals))}
  stage=cli(root,hashes);assert stage["task_packet"]==manual and stage["task_packet_fingerprint"]==gate.fingerprint(manual)
  args[4]=stage["task_packet"];calls=[];task=None
  def fetch(path,token):
   calls.append(path)
   if path.endswith("/comments/42"):return sc
   if path.endswith("/comments/43"):return task
   if "/comments?" in path:return [task]
   raise AssertionError("unexpected read")
  req=gate.task_envelope(*args,TASK_TIME,"fixture-read-only",fetch=fetch)
  if n==0:
   assert req is None and not calls and not stage["requires_task_review"]
   rows.append({"proposed":0,"traffic":len(calls),"same_stage":True,"paid_ready":0});continue
  assert req["task_packet_fingerprint"]==stage["task_packet_fingerprint"]
  body=task_body(req);task=comment(body,43,TASK_COMMENT_TIME)
  hashes["task_response"]=emit(root,"task_response",body["response"])
  shape=cli(root,hashes,stage["task_packet_fingerprint"])
  assert shape["response_structure"]["structural_admit_count"]==1 and not shape["reviewer_authenticated"]
  receipt=gate.receive_task_review(*args,req,"fixture-read-only",wait_seconds=0,fetch=fetch)
  final=gate.assert_task_authenticated(*args,req,receipt,"fixture-read-only",fetch=fetch)
  assert receipt["reviewer_asserted"] is False and receipt["responded_admit_count"]==1
  assert final["reviewer_asserted"] is True and final["authenticated_admit_count"]==1 and not final["rental_authorized"] and final["paid_ready"]==0
  assert not receipt["rental_authorized"] and receipt["paid_ready"]==0
  rows.append({"proposed":n,"structural_admits":shape["response_structure"]["structural_admit_count"],
      "controlled_authenticated_admits":final["authenticated_admit_count"],"same_stage":True,"controlled_comment_reads":len(calls),"paid_ready":0})
print(json.dumps({"authority":"SYNTHETIC_EXACT_CROSS_COMPONENT_TEST_NO_REAL_AUTHENTICATION_OR_AUTHORIZATION","cases":rows,"real_external_provider_calls":0},sort_keys=True,indent=2))
