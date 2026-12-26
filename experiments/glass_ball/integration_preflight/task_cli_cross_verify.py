"""Controlled exact G1 CLI -> V5 private coordinator CLI acceptance only."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest import mock

g1=Path(sys.argv[1]).resolve()
v5=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(v5))
from test_gb2_task_review_cli import TaskCLI, gate
from test_gb2_task_review_gate import task_body, comment, TASK_COMMENT_TIME

results=[]
for n in (0,2):
    fixture=TaskCLI()
    fixture.setUp()
    try:
        fixture.create(n,whitespace=True)
        # Replace manually materialized replay with exact separate G1 CLI.
        cmd=[sys.executable,str(g1/"exclusive_task_replay.py"),str(fixture.stage),fixture.mhash]
        replay=subprocess.run(cmd,cwd=g1,capture_output=True,check=True)
        result=json.loads(replay.stdout)
        assert result==fixture.replay
        (fixture.root/"replay.json").write_bytes(replay.stdout)
        fixture.rhash=hashlib.sha256(replay.stdout).hexdigest()
        first=fixture.execute("export")
        assert first["paid_ready"]==0 and not first["rental_authorized"]
        if n==0:
            assert first["status"]=="SKIP_NO_TASK_REVIEW_REQUIRED" and not fixture.calls
            assert not (fixture.root/"task.json").exists()
            results.append(dict(proposed=0,comment_reads=0,paid_ready=0,output_artifacts=0))
            continue
        req=json.loads((fixture.root/"task.json").read_bytes())
        fixture.task=comment(task_body(req),43,TASK_COMMENT_TIME)
        assert fixture.execute("review")["status"]=="PRIVATE_TASK_RECEIPT_PENDING_ASSERT"
        pending=json.loads((fixture.root/"pending.json").read_bytes())
        assert pending["reviewer_asserted"] is False
        assert fixture.execute("assert")["status"]=="PRIVATE_TASK_AUTHENTICATION_ONLY"
        asserted=json.loads((fixture.root/"asserted.json").read_bytes())
        for name in ("task.json","pending.json","asserted.json"):
            assert (fixture.root/name).stat().st_mode&0o777==0o600
        assert asserted["reviewer_asserted"] is True and asserted["authenticated_admit_count"]==1
        assert asserted["paid_ready"]==0 and not asserted["rental_authorized"]
        good_reads=len(fixture.calls)
        # Add exact approved contradictory source review before a second
        # independent task assertion. Old valid receipt must not pass.
        body=json.loads(fixture.source["body"])
        for batch in body["responses"]:
            for row in batch["decisions"]:
                if not row["id"].startswith("control-"):
                    row.update(decision="INSUFFICIENT",quote="",reason="Later controlled independent scope correction")
        late=comment(body,44,"2026-12-25T00:00:04Z")
        old_fetch=fixture.fetch
        def fetch(path,token):
            value=old_fetch(path,token)
            return value+[late] if "/comments?" in path else value
        fixture.fetch=fetch
        try:
            fixture.execute("assert",**{"asserted-receipt":fixture.root/"late-assert.json"})
        except gate.GateError:
            pass
        else:
            raise AssertionError("conflicting later source was accepted")
        assert not (fixture.root/"late-assert.json").exists()
        results.append(dict(proposed=n,structural_exact=True,controlled_authenticated_admits=1,
                            comment_reads=good_reads,private_outputs=3,
                            later_conflicting_source_refused=True,paid_ready=0))
    finally:
        fixture.doCleanups()

print(json.dumps({"authority":"CONTROLLED_CROSS_COMPONENT_AUTHENTICATION_ONLY_NO_REAL_AUTHORITY",
                  "cases":results,"actual_api_requests":0,"paid_spend":0},sort_keys=True,indent=2))
