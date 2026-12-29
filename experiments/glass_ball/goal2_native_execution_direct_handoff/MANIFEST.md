# G2-91 — one direct, reproducible V5 execution-evidence integration handoff

Owned parent V4 db9a51d59a2b9f4ef3611d5b7827a0d4fb65902d (G2-90). Shared V4 issue #2, current checkpoint, peer handoffs and V5 issue #2024 read. V5 canonical and serving 0c902a05d1070aa0a0303f077faac36d2cbff28d. Supervisor comment 8203677392 documents hosted verification; 8203900098 documents concrete G2-81 patch applicability failure. No production changes, free/paid producer dispatch, branch protection edits, expenditure, or other branch writes.

## Failure register
- G2-91a (fixed isolated): G2-81 incremental V5 patch requires previous projections and failed directly against current canonical at revisionModel.ts. Actual reproduction in applicability-red.log: patch does not apply. Fresh canonical exact fetched Git blobs for 21 source files and absent new transport file; verify against source_manifest.txt. Compose last G2-90 tested execution-evidence projection into a **single direct patch**, 16 files (1 new, 15 changed), 1967 insertions / 119 deletions. Apply/check, reverse/check, reapply exact byte parity, zero parse/transpile diagnostics; re-run all seven harnesses from directly patched canonical copy. Scope is the cumulative native execution-evidence, transport, writer/readback, forecast and need-authority projection, **not** every historical Goal 2 whole-plan assembly patch. No changes to current native worker or its tests. Other independent Goal 2 plan modules remain separately owned/integration pending. G3 overlap in plan/session/revision files requires supervisor conflict review; do not overlay concurrent G3 changes or treat this as release-ready.
- G2-91b (harness repaired): G2-84 transport harness was stale for the G2-90 source projection (omitted executionResearchQuestionCurrent and ordinary need authority dependency). Initial composed 36/37 with a missing extracted symbol; updated harness extracts exact current scope validation code, explicitly supplies and verifies the ordinary-need repository-authority boundary fixture (authority itself tested by need-replay); 37/37. Not a production defect or a live reviewer.
- Current actual native run 52640466885, artifact 18195237891; ZIP SHA256 53036bf15ebb4bec1ddd3190b36a3a77c8027326a5313369f2e5c3eb91f15e0d, report ec7bed9d46476d6b152379449e277d28d8fcf19d933f96e1ab346dc22f1aa2a7. 0 stored/accepted, mandatory market signal missing, no synth/audit/bytes; post-deploy new item wki_a76a72f8bdf84931ac3a generation 1, 23:42:56Z, both discovery/extraction thrown; not a length limited retry exercise or evidence of market absence. Native producer remediation owned by supervisor/G1. Actual fresh report remains fail-closed in loader; no positive candidate invented.

## Reproduction
Get the 21 exact canonical files of the G2-90 projection and manifest; direct git apply --check g2-91-direct.patch, git apply, confirm output Git blobs (source_manifest.txt); test using Node24/TypeScript plus prior G2-90 fixture/harness files and G2-84 transport harness replaced by this revised version. D9 458 actual literal text rows SHA d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295, REDO actual two displays SHA e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8, native historical queued report (G2-85 latest-report.txt) SHA af4bfc7c7da684ae1f93c2b1b889d74e301d37efa570b0023102ad66a44512fc. Current report from run above must be placed beside loader.cjs, not republished here. 
- node replay.cjs verify D9 REDO: 1357
- node loader.cjs verify D9 REDO: 258 (revised live negative)
- node readback.cjs verify D9 REDO: 791 
- node need-replay.cjs verify: 50
- node reask.cjs verify D9 REDO: 249
- node producer.cjs verify REDO HISTORICAL_QUEUED: 69
- node transport-replay.cjs verify REDO: 37
- 2811 harness passes total; 3220 literal negative admission attempts each writer/readback, not 6440 independent successful commercial cases. Controlled positive fixtures only. No full V5 typecheck, DB concurrency/PG integration or deployment established. 

## Next
Supervisor can now adopt/check this exact direct patch on canonical by normal protected PR path; resolve Goal 3 overlap, full typecheck, focused native tests/PG and independent review before release. No owner action required for that offline integration. Next isolated Goal 2 defect: successive scope changes A→B→C and return A, safely exclude only authenticated exact historical predecessors (otherwise hold). Actual qualified candidate packet, objective-bound whole-plan economics/chronology and authenticated independent review remain mandatory.
12fa35d921425aa263a926c314d53500409221a206e239322a25d06579878091  producer-green.log
24d74fa9765a4d3ed5d257691838b1b4614b6a8cf3f3ebb6bef6217a5d4b8373  readback-green.log
5b89011be15b2446a1abb85a78e39bd309665a3bf1deb4d9a76e706f0fd8da4c  source_manifest.txt
7c164054b4c77e30e641a0151737dc56f15d5b61895d4a1bca63634565b0cf94  loader-green.log
a169748a3acd11e641b7c8e260627cc2b32605f69430851e7a22a85b64465195  g2-91-direct.patch
b1794a5dd638992c532f48355406f7429d7f35e163f6680783fb7c24720c1b27  loader.cjs
bfe8ae9bd35c6b6bfa89cccbdff1aafe930ce2a551d1651c2e4202bc50ddfefa  applicability-green.log
cad76565d21eccba992559ebc08a3615a94a4ae5e6577a55e7b5bfb48b05708e  parse-green.log
cec129c3479966ff128a0bf8eb909097acb4702ae0410d4d4369ebdc1169b3d9  reask-green.log
cfae695036a6d7e87512c97d9db9ae087fb2dc469434d26cd484cbf6e7a3f929  transport-replay.cjs
d13fceabf3b9e670c29e13ea25f3b8e9c9a24facffb8e585acd234ede556aae5  applicability-red.log
d38adc233ef8a2af9916bbd8cd02b663a11da9ea17f712105de7a425ed817699  need-green.log
dcebcc0481bf1140c89b6a6be6ca87b9cab9fefcd1fc172ab15cedb0ef5cbc64  transport-green.log
e7582a892907da78c7b6678c0ff7d78e78784a8984a43ccc26bf13e013dab213  transport-harness-stale.log
f4838ac6e5968fe10c3f1d0b19f1e84eb487d05a35d9b6073c2eda55773ea361  replay-green.log
