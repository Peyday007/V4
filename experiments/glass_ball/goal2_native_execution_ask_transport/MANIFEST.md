# G2-84: immutable scoped execution asks — isolated native projection

Intake: V4 Goal 2 b0c911a18ac4fa48952b029229a4daba95ed8b57; V5 canonical 2a79131a2f70db8b09ee617e08ad270d80399119. Apply this patch after reviewed G2-81/82/83 projected changes only. This is not a V5 deployment. Do not apply to protected branch without the supervisor's ordinary review. Compiler/repair/split changes also touch shared research mechanics; ordinary question controls checked, native integration/typecheck still owed.

## Failure / causal repair
- The existing compiler tidies the immutable candidate statement (including JSON whitespace and terminal delimiters), substitutes unrelated person text, clamps identity to an 1,800-character objective, and sets 3 of 4 execution fragment dimensions to null. The previously added admission witness requires full dimensions and cannot reliably bind the actual fragment. Splitting treats question marks in embedded JSON as separate questions. Repair narrows the captured question. The old witness accepts a different fragment question from a linked round.
- Preserve captured question bytes through compiler, original assignment/placement/view/prompt, and split/repair paths; use full SHA256 in bounded objective identity. Scope is explicitly requested by original need/pathway, not inferred from buyer/provenance date or authorized envelope. Refuse ambiguities and missing explicit dimensions with a precise clarification. Actual native producers do not yet consistently declare this scope; this defers those asks rather than fabricating scope or authorizing research under impossible dimensions. Cap is 16,000 UTF-16 code units for a single immutable question; refusal, never truncation.
- Witness reads exact actual fragment by ID, project, orchestration, full question, all 4 dimensions. Bind current and historical scoped evidence paths, writer, closure readback, model and fingerprint. No threshold changes, no approval, no real commercial outcome generated.

## Replay
Projected source files are the exact before/after blobs listed below. Controlled repository/approval/profile/IO doubles; actual selected native functions parsed and transpiled. PostgreSQL/whole-repo integration not executed. Existing native worker assignment/brief forwarding inspected; live worker model not used. Genuine historical native title tested as ordinary control (not claimed to be full original request). Actual D9 ledger and historical REDO display are real negative inputs, not qualified records. Positive cases controlled.
Set NODE_PATH to installed TypeScript; Node 24 and node:sqlite. Run:
- node transport-replay.cjs before NATIVE_REDO_REPORT; 6 pass / 31 fail
- node transport-replay.cjs after NATIVE_REDO_REPORT; 37 pass / 0 fail
- node replay.cjs after D9_LEDGER NATIVE_REDO_REPORT; 1318 pass
- node readback.cjs after D9_LEDGER NATIVE_REDO_REPORT; 786 pass
- node loader.cjs after D9_LEDGER NATIVE_REDO_REPORT; 252 pass (new mutated actual fragment question invalidates both forecast/approval identity)
- D9 458 captured text rows and native REDO 2 display records x 7 fields = 3220 real negative attempts each on writer and closure seam. D9 SHA256 d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295; REDO report e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8; latest native 52572060123 artifact 18166880692 packet hash 58f9011b51dc7b7f4c76a562e5c7a711a6b7a13ddcc9111c85f995da88e92ebc, zero accepted demand, 0 globally accepted.
- all 8 changed files parse/transpile; git apply --check, forward/reverse exact byte parity.

## Exact blob identities (before -> after)
server/domain/executionAskTransport.ts: new 419b4f454e4b2fe88aed916f6d05524af50a2431
server/services/cash/answers.ts: 1abe6da2706dc04ff7dfb5243909ec7b1e1515a9 38321a91e3d99335e0fa59bb80d6e945d306ae10
server/services/cash/conditions.ts: 7d5b1b4ca4fcbba6d348c06a94100e504894882f 9d91534f2ebbd9b45daaa8cbb242289fbe5cfda0
server/services/planning/revisionModel.ts: b35da4988a40df2967f7f5bdb260f63740034298 96e30925c36bc96cbbf8696f1fbd6f4f51446169
server/services/research/orchestrator.ts: 96ca55a2598e1155d260e869cf8b63bb9ef42bc3 05683a5e07b6f81ae8cc660e6a3e4dd4534e5b0e
server/services/research/repair.ts: 4e492c734234026c319513386756f6b613b31f31 561b7d36d133d2d37a1a5ea758a52a4c3dbe99fb
server/services/research/splitting.ts: 0812f7ee372951749efad8d93872f453760a7e14 8113d1f8b728e28737dd9f30e1f7e597b34c892c
server/services/russell/compiler.ts: 8b3a6f9cb2746ee02bdd1a6c1dc565b363320933 30099a96f5a6dc87c678a0a80003c6f980c807de

## Reproducibility checksums
e1faf94ca293fb236d6ec1bb10324a3e2f27743656f73b187ee5a4875a76b4e2  g2-84.patch
611eec5c5d53570c2f15020357c91fd71c3cd275c61caebf2fd7614be51d8990  transport-replay.cjs
8a345fa6610d9e61b18d8124dcee93744cb8af98cdc3c4bbca3fb8c4a91581b2  replay.cjs
110596f4a5bd316d44f068cbfa6c9753fbd8879a8502b58c6b2f45067d736848  readback.cjs
b55c0e4b99b7511395e9e3bd6f97cd4e7f637f03cceb4191828b4f5ee5ac147a  loader.cjs
ea543b58ca69e336192f6985624fd8fd0c40edb0b6ac123ce9a4b69467e7d2c3  lineage-fixture.cjs
bd7d37fbfddd67276392ebe562b8ee3fb21e923ba0e09337ea82e47367c968a6  capacity-fixture.cjs
8b40dc7f37b575c98921de33f1dc1a5e5286040b3bab303c09e0766a3cb7c14b  outcome-fixture.cjs
f269f38950788600387bb5d29cffc2bba510deb0cf0fab5c1cc987323074a3ee  fee-fixture.cjs
54d1f09f3e5b318f3d6826b0cc9fb702cdc5ae81896e991f213da878143b4459  replay-final.log
b25cdc6adc2fc07cfc1d861fe50a7828d85851ea848565c37f7b6ba4b3e6106f  readback-final.log
205d40a5151e5462a09df38b24f1d72ab00655277bf3674c5a39235a1c99637d  loader-final.log
2aef733526bf2709c556fd15b04adbaa1e9abe5209290cfc663c467394666c9b  transport-red.log
dcebcc0481bf1140c89b6a6be6ca87b9cab9fefcd1fc172ab15cedb0ef5cbc64  transport-green.log
f78502fb09352729743f35a7fdd8b345dca817c72bf7f1a251315bfaae62a403  native-latest.json
