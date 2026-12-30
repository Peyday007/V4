"""Owner-local automation regression: only synthetic captures."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from hashlib import sha256
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from test_execution_workbench_g3_owner_exports import context,pick,action,commitment,CAPTURE,AT,REVISIONS
from execution_workbench_g3_owner_exports import project_owner_journey_exports
from execution_workbench_g3 import review_g3_journey_exports,review_g3_cohort_evidence
from test_execution_workbench_cohort import fixture

HERE=Path(__file__).resolve().parent
CLI=HERE/"execution_workbench_g3_owner_cli.py"

def envelope(revision):
    p,e,d,s,plan=context(revision)
    a=pick(plan,"actionsFor","opp-one")
    c=pick(plan,"listCommitments")
    captures=[dict(request_id=a["request_id"],native_rows=[action()],captured_at=CAPTURE,
                claimed_complete_history=True),
              dict(request_id=c["request_id"],native_rows=[commitment("mapped","opp-one"),commitment("other",None)],
                captured_at=CAPTURE,claimed_complete_history=True,project_commitment_ids=["mapped","other"])]
    f=pick(plan,"fulfillmentsForOpportunity","opp-one")
    parent=dict(id="fulfillment-a",projectId="fixture-project",opportunityId="opp-one",agreementId="agreement-a",
        kind="SUPPLIER",createdAt=AT,updatedAt=AT,performer="private worker",supplierName="private supplier")
    captures.append(dict(request_id=f["request_id"],native_rows=[parent],captured_at=CAPTURE,claimed_complete_history=True))
    event=dict(id="event-a",projectId="fixture-project",opportunityId="opp-one",fulfillmentId="fulfillment-a",
        kind="DELIVERED",amountCents=None,refundKey=None,recordedBy="private actor",requestKey="private event",
        createdAt=AT,detail="private delivery",evidenceRef="private evidence")
    events=[dict(fulfillment_id="fulfillment-a",native_rows=[event],captured_at=CAPTURE,claimed_complete_history=True)]
    return dict(operation="project_owner_journey_exports",packet=p,experiment=e,design=d,g3_scope=s,
                captures=captures,dependent_captures=events)

def raw_write(path,value):
    raw=json.dumps(value,separators=(",",":"),allow_nan=False).encode()
    path.write_bytes(raw);path.chmod(0o600)
    return sha256(raw).hexdigest()

def run_cli(source,digest,target):
    return subprocess.run([sys.executable,str(CLI),"--input",str(source),"--sha256",digest,"--output",str(target)],
                          capture_output=True,timeout=10,text=True)

@unittest.skipUnless(all(hasattr(os,k) for k in ("O_NOFOLLOW","O_NONBLOCK","geteuid")),"POSIX owner mode")
class OwnerLocalJourneyCLITests(unittest.TestCase):
    def test_exact_private_file_and_joined_receipt_parity(self):
        for rev in REVISIONS:
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder);source=path/"in.json";target=path/"out.json"
                env=envelope(rev);digest=raw_write(source,env);original=source.read_bytes()
                proc=run_cli(source,digest,target)
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(proc.stdout,"");self.assertEqual(proc.stderr,"")
                self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
                self.assertEqual(source.read_bytes(),original)
                result=json.loads(target.read_bytes())
                self.assertEqual(result["input_sha256"],digest)
                expected=project_owner_journey_exports(*(env[k] for k in ("packet","experiment","design","g3_scope","captures")),
                    dependent_captures=env["dependent_captures"])
                self.assertEqual(result["result"],expected)
                self.assertNotIn("private ",target.read_text())
                review=review_g3_journey_exports(*(env[k] for k in ("packet","experiment","design","g3_scope")),
                    result["result"]["base_exports"],result["result"]["event_exports"])
                self.assertFalse(review["actual_receipts_authenticated"])
                self.assertEqual(review["event_reviews"][0]["row_id"],"event-a")
                _,_,_,rows=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
                args=[env[k] for k in ("packet","experiment","design","g3_scope")]
                def joined(x):
                    return review_g3_cohort_evidence(*args,[],[],x["base_exports"],x["event_exports"],records,
                        project_commitment_export=x["project_commitment_export"])
                self.assertEqual(joined(expected),joined(result["result"]))
                before=target.read_bytes()
                failed=run_cli(source,digest,target)
                self.assertNotEqual(failed.returncode,0)
                self.assertEqual(target.read_bytes(),before)

    def test_invalid_private_inputs_no_output_or_raw_diagnostics(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);source=path/"in.json";target=path/"out.json";env=envelope(REVISIONS[0])
            digest=raw_write(source,env)
            for s,pin in ((source,"0"*64),):
                proc=run_cli(s,pin,target)
                self.assertNotEqual(proc.returncode,0);self.assertFalse(target.exists())
            source.chmod(0o644)
            self.assertNotEqual(run_cli(source,digest,target).returncode,0)
            source.chmod(0o600)
            alias=path/"symlink";alias.symlink_to(source)
            self.assertNotEqual(run_cli(alias,digest,target).returncode,0)
            fifo=path/"fifo";os.mkfifo(fifo,0o600)
            self.assertNotEqual(run_cli(fifo,digest,target).returncode,0)
            self.assertFalse(target.exists())
            for bad in (dict(env,operation="PRIVATE-RAW-LEAK"),dict(env,unexpected="PRIVATE-RAW-LEAK"),
                        dict(env,captures=[dict(env["captures"][0],native_rows=[dict(action(),performedBy="PRIVATE-RAW-LEAK")])])):
                bad_pin=raw_write(source,bad);proc=run_cli(source,bad_pin,target)
                self.assertNotEqual(proc.returncode,0)
                self.assertNotIn("PRIVATE-RAW-LEAK",proc.stdout+proc.stderr)
                self.assertFalse(target.exists())
            raw=b'{"operation":"PRIVATE-RAW-LEAK","operation":"duplicate"}'
            source.write_bytes(raw)
            proc=run_cli(source,sha256(raw).hexdigest(),target)
            self.assertNotEqual(proc.returncode,0);self.assertNotIn("PRIVATE-RAW-LEAK",proc.stdout+proc.stderr)
            self.assertFalse(target.exists())
            digest=raw_write(source,env)
            self.assertNotEqual(run_cli(source,digest,source).returncode,0)
            self.assertEqual(sha256(source.read_bytes()).hexdigest(),digest)
            alias.unlink();alias.symlink_to(path/"nonexistent")
            self.assertNotEqual(run_cli(source,digest,alias).returncode,0)
            self.assertFalse((path/"nonexistent").exists())

    def test_bounded_private_input_and_no_clobber(self):
        from execution_workbench_g3_owner_cli import load_owner_input,MAX_INPUT_BYTES
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);source=path/"oversize"
            with source.open("wb") as handle:handle.truncate(MAX_INPUT_BYTES+1)
            source.chmod(0o600)
            with self.assertRaises(ValueError):load_owner_input(source,"0"*64)


    def test_concurrent_owner_file_publication_has_one_exact_winner(self):
        for rev in REVISIONS:
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder);source=path/"owner.json";target=path/"projected.json"
                env=envelope(rev);digest=raw_write(source,env);original=source.read_bytes()
                with ThreadPoolExecutor(max_workers=8) as pool:
                    results=list(pool.map(lambda _:run_cli(source,digest,target),range(8)))
                self.assertEqual(sum(p.returncode==0 for p in results),1)
                self.assertTrue(all(not p.stdout for p in results))
                self.assertEqual(source.read_bytes(),original)
                self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
                self.assertEqual(set(path.iterdir()),{source,target})
                expected=project_owner_journey_exports(*(env[k] for k in ("packet","experiment","design","g3_scope","captures")),
                    dependent_captures=env["dependent_captures"])
                self.assertEqual(json.loads(target.read_bytes())["result"],expected)
