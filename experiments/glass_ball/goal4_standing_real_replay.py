"""Read-only replay of historically observed standing-yield stdout through the
exact Closeout Report shell; no remote command/provider/database or workflow.
The only transport is a local fixture executable. For native owner regression
use --expect strict; --expect original reproduces the proposed G4 guard.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from datetime import datetime


PROJECT = "prj_10cb43246ad64cc1acaf"
RECEIPT = "CLOSEOUT-STANDING-OBSERVATION: OK "
PACKET_RECEIPT = "CLOSEOUT-OBSERVATION: OK "


def stamp(line):
    return datetime.fromisoformat(line.split(" ", 1)[0].replace("Z", "+00:00"))


def payload(line):
    return line.split(" ", 1)[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def key(rev, scope="standing-yield", ref=PROJECT):
    return sha(f"closeout-{scope}-v1\n{rev}\n{ref}\n".encode())


def shell(path):
    txt = Path(path).read_text()
    raw = txt.split("      - name: Report\n", 1)[1].split("      # Annotations", 1)[0]
    return "\n".join(l[10:] if l.startswith(" "*10) else l
                      for l in raw.split("        run: |\n", 1)[1].splitlines()) + "\n"


def attempt(script, output, rev, *, serving=None, forced_exit="0", scope="standing-yield"):
    """Execute the real Bash guard. Refuse any command other than the exact
    fixed read command; do NOT forward secrets or allow actual flyctl."""
    ref = "orc_08694634789b4fe28f2a" if scope == "packet" else ""
    project = PROJECT if scope == "standing-yield" else ""
    receipt = PACKET_RECEIPT if scope == "packet" else RECEIPT
    with tempfile.TemporaryDirectory(prefix="g4-stand-real-") as d:
        p = Path(d)
        (p / "fly.toml").write_text('app = "brain-fixture"\n')
        (p / "fixture").write_text(output)
        stub = p / "flyctl"
        stub.write_text(r'''#!/bin/bash
printf '%s\n' "$*" > invoked
[[ "$#" = 6 && "$1 $2 $3" = "ssh console --app" && "$5" = "-C" ]] || exit 97
case "$6" in
  *"sh /app/scripts/goals.sh inventory standing-yield --project prj_10cb43246ad64cc1acaf") ;;
  *"sh /app/scripts/packet-report.sh --orchestration orc_08694634789b4fe28f2a") ;;
  *"sh /app/scripts/goals.sh inventory standing-yield --project prj_10cb43246ad64cc1acaf'") ;;
  *"sh /app/scripts/packet-report.sh --orchestration orc_08694634789b4fe28f2a'") ;;
  *) exit 97;;
esac
cmd="$(printf '%s' "$6" | sed -e 's|sh /app/scripts/goals.sh inventory standing-yield --project prj_10cb43246ad64cc1acaf|cat fixture; exit "$FIXTURE_EXIT"|' -e 's|sh /app/scripts/packet-report.sh --orchestration orc_08694634789b4fe28f2a|cat fixture; exit "$FIXTURE_EXIT"|')"
case "$cmd" in *"/app/"*) exit 97;; esac
bash -c "$cmd"
''')
        stub.chmod(0o755)
        env = {"PATH": f"{d}:/usr/bin:/bin", "IN_WHAT": scope,
               "IN_PROJECT": project, "IN_REF": ref, "IN_CAMPAIGN": "",
               "EXPECTED_REVISION": rev, "OBSERVATION_KEY": key(rev, scope, project or ref),
               "GITHUB_REF": "refs/heads/production", "GITHUB_RUN_ID": "42",
               "GITHUB_RUN_ATTEMPT": "1", "BRAIN_REVISION": serving or rev,
               "FIXTURE_EXIT": forced_exit}
        x = subprocess.run(["bash", "-e", "-c", script], cwd=d, env=env,
                           capture_output=True, text=True, timeout=15)
        # A receipt inside supplied data must not count as observer output.
        result = [l for l in x.stdout.splitlines() if l.startswith(receipt) and "run=42 attempt=1" in l]
        return {"exit": x.returncode, "transport_called": (p/"invoked").exists(),
                "receipt": len(result) == 1, "accepted": x.returncode == 0 and len(result) == 1}


def with_change(lines, prefix, modify):
    new = list(lines)
    i = next(i for i, l in enumerate(new) if l.startswith(prefix))
    row = json.loads(new[i][len(prefix):])
    modify(row)
    new[i] = prefix + json.dumps(row, separators=(",", ":"))
    return "\n".join(new) + "\n"


def timing(r):
    created = stamp(r["created_at"])
    runner = stamp(r["first_runner_log_at"])
    completed = stamp(r["updated_at"])
    stages = {"created_to_first_runner_log_s": (runner-created).total_seconds(),
              "first_runner_log_to_run_updated_s": (completed-runner).total_seconds(),
              "created_to_run_updated_s": (completed-created).total_seconds()}
    if r["observed_lines"]:
        cmd = stamp(r["command_line"])
        terminal = stamp(r["observed_lines"][-1])
        stages["command_log_to_terminal_marker_s"] = (terminal-cmd).total_seconds()
        stages["created_to_terminal_marker_s"] = (terminal-created).total_seconds()
    if r.get("integrity_terminal"):
        stages["integrity_terminal_to_run_updated_s"] = (completed-stamp(r["integrity_terminal"])).total_seconds()
    return {k: round(v, 3) for k, v in stages.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow")
    parser.add_argument("records")
    parser.add_argument("--expect", choices=("base", "original", "strict"), required=True)
    args = parser.parse_args()
    script = shell(args.workflow)
    records = json.loads(Path(args.records).read_text())["records"]
    actual = []
    historical = []
    for r in records[:2]:
        lines = [payload(r["packet_lines"][0])] + [payload(l) for l in r["observed_lines"]]
        rev = lines[0].split(" ")[1]
        assert lines[1] == "GB2 serving revision " + rev
        out = "\n".join(lines) + "\n"
        historical.append((out,rev,r["workflow_revision"]))
        scan = json.loads(lines[3][len("GB2_SCAN "):])
        actual.append({"run": r["run"], "served": rev, "workflow": r["workflow_revision"],
                       "scan_id": scan["round"]["id"], "scan_state": scan["round"]["state"],
                       "packet_state": scan["mission"]["packet"]["state"], "stdout_sha256": sha(out.encode()),
                       "replay": attempt(script, out, rev)})
    # The older successful workflow ran a different SHA than the serving
    # revision. Bind to actual served SHA; never claim it observed workflow SHA.
    assert actual[0]["served"] != actual[0]["workflow"]
    assert actual[0]["scan_id"] == actual[1]["scan_id"]
    r = records[1]
    lines = [payload(r["packet_lines"][0])] + [payload(l) for l in r["observed_lines"]]
    rev = actual[1]["served"]
    stdout = "\n".join(lines) + "\n"
    controls = {
        "stale_transport_revision": (stdout, {"serving": "b"*40}),
        "right_transport_wrong_stdout_revision": (stdout.replace("GB2 serving revision "+rev, "GB2 serving revision "+"b"*40), {}),
        "wrong_project": (with_change(lines,"GB2_LAUNCH ", lambda x:x.update(projectId="prj_other")), {}),
        "scan_read_error": (with_change(lines,"GB2_SCAN ", lambda x:(x.clear(),x.update(error="SCAN_LINEAGE_READ_FAILED"))), {}),
        "duplicate_verdict": (stdout+"GOALS: OK\n", {}),
        "nonclean_transport": (stdout, {"forced_exit":"1"}),
        "missing_round_openedAt": (with_change(lines,"GB2_SCAN ", lambda x:x["round"].pop("openedAt")), {}),
        "empty_round_id": (with_change(lines,"GB2_SCAN ", lambda x:x["round"].update(id="")), {}),
        "missing_candidate_state": (with_change(lines,"GB2_SCAN ", lambda x:x["candidate"].pop("state")), {}),
        "missing_mission_packet_member": (with_change(lines,"GB2_SCAN ", lambda x:x["mission"].pop("packet")), {}),
        "nonobject_mission_packet": (with_change(lines,"GB2_SCAN ", lambda x:x["mission"].update(packet=42)), {}),
        "missing_mission_orchestration_member": (with_change(lines,"GB2_SCAN ", lambda x:x["mission"].pop("orchestrationId")), {}),
        "trailing_unidentified_line": (stdout+"unexpected trailing line\n", {}),
        "late_failure_verdict": (stdout+"GOALS: FAILED late\n", {}),
    }
    # Legitimately absent scan (no row) and a packet LEFT JOIN with no match must
    # remain valid observations, not evidence of a good candidate.
    null_scan = "\n".join("GB2_SCAN null" if l.startswith("GB2_SCAN ") else l for l in lines)+"\n"
    # Use old OPEN capture for the missing-packet shape to avoid assuming the
    # lifecycle state in a non-atomic read. The row's missing join is observable.
    prior = records[0]
    old_lines = [payload(prior["packet_lines"][0])] + [payload(l) for l in prior["observed_lines"]]
    missing_packet = with_change(old_lines,"GB2_SCAN ",lambda x:x["mission"].update(packet={
        "state":None,"createdAt":None,"updatedAt":None,"completedAt":None}))
    positive_controls = {"literal_null_scan":attempt(script,null_scan,rev),
                         "legitimate_missing_packet_join":attempt(script,missing_packet,actual[0]["served"])}
    negative_controls = {k:attempt(script,o,rev,**kw) for k,(o,kw) in controls.items()}
    old_out, old_served, old_workflow = historical[0]
    historical_mismatch = attempt(script, old_out, old_workflow, serving=old_served)
    integrity = records[2]
    incomplete_out = "\n".join([payload(integrity["packet_lines"][0]), payload(integrity["integrity_terminal"])])+"\n"
    integrity_negative = attempt(script, incomplete_out, rev, forced_exit="1")
    packet = records[-1]
    packet_out = "\n".join(payload(l) for l in packet["packet_lines"][:2])+"\n"
    packet_parity = attempt(script,packet_out,rev,scope="packet")
    result = {"mode":args.expect,"workflow_sha256":sha(Path(args.workflow).read_bytes()),
              "actual":actual,"packet_parity":packet_parity,"positive_controls":positive_controls,
              "negative_controls":negative_controls,
              "historical_workflow_serving_mismatch":historical_mismatch,
              "actual_incomplete_integrity_receipt":integrity_negative,
              "timings":[{"run":r["run"],**timing(r)} for r in records],
              "distinct_scan_successor_observed":False,
              "independent_qualification":"NOT_ESTABLISHED"}
    print(json.dumps(result,indent=2,sort_keys=True))
    assert packet_parity["accepted"], "legacy correlated packet broken"
    assert not historical_mismatch["accepted"], "historical workflow revision falsely accepted as serving"
    assert not integrity_negative["accepted"], "real incomplete integrity receipt falsely accepted as standing"
    if args.expect == "base":
        assert not any(a["replay"]["accepted"] for a in actual)
    else:
        assert all(a["replay"]["accepted"] for a in actual)
        assert all(x["accepted"] for x in positive_controls.values())
        for name,x in negative_controls.items():
            # The shipped proposal has seven real-shape holes; confirm red
            # without treating it as a qualified observation.
            if args.expect == "original" and name in list(controls)[6:-1]:
                assert x["accepted"], name
            else:
                assert not x["accepted"], name


if __name__ == "__main__":
    main()
