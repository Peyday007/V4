"""Held-out native round-2 observation and order regression.
Use the exact deployed workflow and locally apply ONLY the separately owned
supervisor marker-order candidate. No external transport or workflow dispatch.
"""
import argparse
import hashlib
import json
from pathlib import Path

from goal4_standing_real_replay import attempt, key, payload, sha, shell, stamp, with_change

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workflow", type=Path)
    ap.add_argument("record", type=Path)
    a = ap.parse_args()
    r = json.loads(a.record.read_text())
    data = a.workflow.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    assert blob == r["workflow_blob"]
    original = shell(a.workflow)
    marker = "    launch, scan, bootstrap = row('GB2_LAUNCH '), row('GB2_SCAN '), row('GB2_BOOTSTRAP ')"
    # The supervisor owns this correction. Only reproduce it locally on the
    # held-out actual successor, rather than edit the canonical owner workflow.
    order_guard = """    # Retain normal transport diagnostics, but require native evidence
    # markers to appear in producer order after the remote revision gate.
    prefixes = ('SERVING_REVISION ', 'GB2 serving revision ', 'GB2_LAUNCH ', 'GB2_SCAN ', 'GB2_BOOTSTRAP ', 'GOALS: ')
    observed = [prefix for line in lines for prefix in prefixes if line.startswith(prefix)]
    if observed != list(prefixes):
        raise ValueError('out-of-order native observation markers')
"""
    assert original.count(marker) == 1
    corrected = original.replace(marker, order_guard + marker)
    rev = r["workflow_revision"]
    lines = [payload(line) for line in r["observed_lines"]]
    # The production receipt is never injected into the stub. Only native markers.
    assert lines[0] == "SERVING_REVISION " + rev
    assert lines[1] == "GB2 serving revision " + rev
    assert payload(r["correlated_receipt"]) == (
        f"CLOSEOUT-STANDING-OBSERVATION: OK key={key(rev)} revision={rev} "
        f"project=prj_10cb43246ad64cc1acaf run={r['run']} attempt={r['attempt']}")
    scan = json.loads(lines[3][len("GB2_SCAN "):])
    assert scan["round"]["id"] != r["previous_scan_id"]
    assert scan["round"]["number"] == 2 and scan["round"]["state"] == "OPEN"
    assert scan["candidate"]["state"] == "CAPTURED"
    assert scan["mission"] is None and not scan["eligible"]
    def join(rows):
        return "\n".join(rows) + "\n"
    stdout = join(lines)
    def swap(i,j):
        copy = lines[:]
        copy[i],copy[j] = copy[j],copy[i]
        return join(copy)
    def elapsed(start,end):
        return round((stamp(end)-stamp(start)).total_seconds(),3)
    positives = {
        "actual_successor": stdout,
        "diagnostics_before_and_after_native_markers": join(["Connecting to fixture", *lines, "Connection closed"]),
        "literal_null_scan": join(["GB2_SCAN null" if x.startswith("GB2_SCAN ") else x for x in lines]),
        # Native mission without orchestration has packet=null; no state
        # inference from separate, non-atomic reads is made.
        "native_missing_join": with_change(lines,"GB2_SCAN ",lambda x:x.update(mission={
            "id":"controlled-mission","state":"QUEUED","orchestrationId":None,"packet":None})),
    }
    order_negatives = {
        "launch_scan_swapped":swap(2,3),
        "verdict_before_scan":swap(3,5),
        "native_revision_before_transport_revision":swap(0,1),
        "bootstrap_before_launch":swap(2,4),
    }
    negatives = {
        "missing_mission_member":with_change(lines,"GB2_SCAN ",lambda x:x.pop("mission")),
        "wrong_project":with_change(lines,"GB2_LAUNCH ",lambda x:x.update(projectId="prj_other")),
        "duplicate_scan":join([*lines,lines[3]]),
        "wrong_revision":stdout.replace(lines[1],"GB2 serving revision "+"b"*40),
        "malformed_packet_without_orchestration":with_change(lines,"GB2_SCAN ",lambda x:x.update(mission={
            "id":"controlled-mission","state":"QUEUED","orchestrationId":None,"packet":{}})),
    }
    def check(script):
        return {group:{name:attempt(script,o,rev) for name,o in cases.items()}
                for group,cases in (("positive",positives),("order_negative",order_negatives),("negative",negatives))}
    base, fixed = check(original),check(corrected)
    for result in (base,fixed):
        assert all(x["accepted"] for x in result["positive"].values())
        assert not any(x["accepted"] for x in result["negative"].values())
    assert all(x["accepted"] for x in base["order_negative"].values())
    assert not any(x["accepted"] for x in fixed["order_negative"].values())
    result = {
        "actual_run":r["run"],"actual_job":r["job"],"actual_stdout_sha256":sha(stdout.encode()),
        "workflow_blob":blob,"workflow_sha256":sha(data),
        "local_order_guard_sha256":sha(order_guard.encode()),
        "deployed":base,"local_supervisor_order_correction":fixed,
        "timings_s":{
            "created_to_first_runner":elapsed(r["created_at"],r["first_runner_log_at"]),
            "command_log_to_terminal":elapsed(r["command_line"],r["observed_lines"][-1]),
            "remote_revision_to_terminal":elapsed(r["observed_lines"][0],r["observed_lines"][-1]),
            "created_to_completed":elapsed(r["created_at"],r["updated_at"]),
            "round_open_to_observed":elapsed(scan["round"]["openedAt"]+" round",r["observed_lines"][3]),
        },
        "distinct_successor":scan["round"],"candidate":scan["candidate"],
        "mission":scan["mission"],"eligible":scan["eligible"],
        "independent_qualification":"NOT_ESTABLISHED",
        "fixture_mutations":"controlled, not production failures",
    }
    print(json.dumps(result,indent=2,sort_keys=True))

if __name__ == "__main__":
    main()
