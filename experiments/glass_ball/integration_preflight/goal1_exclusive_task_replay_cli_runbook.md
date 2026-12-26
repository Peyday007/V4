# G1 exact task-stage reconstruction — owner-only handoff

This is an isolated patch for the existing G1 stage, not a replacement or an
authorization path. It adds a credential-free CLI to call the existing
`exclusive_task_review.stage` and `validate_response` without importing V4 code
into a credentialed workflow. Parent G1:
`86c81c5c386e18e324aadfd360fbc88a6ccc5072`. Check exact three dependency blobs
and the two absent added paths in the receipt. Apply only in an authorized
isolated worktree using normal review. Run both focused modules.

## Protected-runner contract (not deployed)

The protected V5 owner must first independently re-assert the source review using
the original artifact and authenticated, unedited approved reviewer comment,
then independently pin the reviewed exact V4 checkout. No claim in a supplied
summary or manifest substitutes for protected authentication. Do not pass
credentials into the network-none bounded V4 runner.

Build a directory of these fixed JSON filenames using exact original inputs
from protected source verification and the explicit proposals:
`focus.json`, `source_request.json`, `source_response.json`,
`source_summary.json`, `proposals.json`. Write `manifest.json` with exactly
`protocol: gb2_exclusive_task_stage_inputs_v1` and an `artifacts` object mapping
each role name (no extension) to the lowercase SHA256 of its raw file bytes.
The protected caller independently pins the exact raw manifest SHA256. No
symlinks, nonregular files, duplicate keys, nonfinite values, arbitrary paths,
unlisted artifact roles, or prebuilt task packet.

Inside pinned isolated V4:
```sh
python exclusive_task_replay.py <input-dir> <protected-manifest-sha256>
```

The returned `task_packet_fingerprint` binds canonical existing G1 packet.
If `requires_task_review` false, stop: never export, poll or pay for a task
review. If true, the protected task adapter must bind exact context, pinned
V4 ref, reconstructed packet fingerprint, original authenticated source request,
receipt and summary, and a fresh task request envelope. A task response may
be shape-replayed only after the protected caller obtains the exact inner
response from the authenticated task comment. Add `task_response.json` and its
digest to a newly pinned manifest; use:
```sh
python exclusive_task_replay.py <input-dir> <new-protected-manifest-sha256> --expected-packet-fingerprint <original-reconstructed-digest>
```

This always returns reviewer_authenticated=false, paid_ready=0, rental_authorized=false.
V5 alone can establish protected reviewer identity through normal controls;
even task authentication is not rental or commercial authorization.

Actual retained run 51836815409: exact 30 focused/110 outside, 44 observations,
29 explicit prerequisite packets, 0 proposed/paid-ready; prior curated triage
reconstructed byte-equivalent as JSON, exact packet bfdad12e…, two CLI outputs
byte-identical e40cd36f…. No actual private inputs or quote-bearing packet
published; no new review, work dispatch, spending or deployment.
