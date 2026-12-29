# G2-87 — goal-specific execution need ownership and shared-field defense

V4 Goal2 start c36a680f864322910fa619e958b3feab2963e900; checkpoint blob 90b54c6d45f1befbf403293c5738bdba72ab0db8. Current V4 #2, Goal1/3/4 checkpoints and V5 supervisor #2024 read first. Goal1 16836a498..., Goal3 a42b361c..., Goal4 7f8fb9e...; V5 canonical 01d67c1a466e4ee8a27a843ecaaf4c71e3d3f08c (#2061 merged, PG 52614784827 green; deploy 52614892325 in progress at initial read). Ordinary Goals intentional recovery hold; supervisor owns release and live proof. Isolated V4 integration patch on the exact G2-86 projection; no changes to V5 or other branches, no dispatch/spend/outreach.

## Failure register
- G2-87a, isolated repaired: shared question key prevented second legitimate goal or unbound legacy clarification from even being staged. New goal-scoped exact key; scoped receipt must identify its immutable need and forecaster goal, same goal continues a uniquely stamped existing generic occurrence, foreign/legacy rows untouched, ambiguous/person/typed generic ownership holds. Changed quantity on scoped own key supersedes by new occurrence only through prior CAS and atomic receipt. No inferred ownership, no stale authorization. Red 35/41 -> green 41/41 (6 corrected).
- G2-87b, isolated repaired: separate keys could allocate duplicate candidate work, including earlier active mission hidden by newest terminal mission. Both allocation entrances now serialize opening-level capture and re-read exact open row/current scope/current requirement, check all same-field sibling pointers and rescope candidates (including withdrawn rows) and all mission attempts, refuse active/unknown/foreign/parked or equivalent terminal current requirement without cancelling siblings. Distinct terminal requirement may proceed. Existing actual candidate/repoint SQL and rollback remain. Red 217/249 -> green 249/249 (32 corrected); producer through compiler/fragment 69/69. Controlled SQLite and extracted functions; not PG concurrency/live scheduler proof. Existing pathway capture/grant ownership separate.
- G2-87c, isolated repaired: answer routing/need condition/immutable witness recognize both exact keys; candidate target identity includes goal-specific key; malformed reserved key cannot settle by substitution. Scoped load binds current actual goal receipt and independently recomputed proposed leg quantity; shared source may be reused only when actual quantity matches and exact original source current. Same-field conflict set includes scoped siblings and retained rescope candidates; first/repeated/temporal writes and READ_CURRENT plan/readback/fingerprint reject conflicting results even before another write. Historical replacement excludes only specifically proved old claim, read side elects conservative hold when a surviving conflicting historically scoped claim cannot be safely excluded. Writer red 1320/1323 -> green 1323/1323; loader red 253/255 -> green 255/255. Existing readback 786/786, transport 37/37. No reviewer authentication or commercial qualification created.
- Real evidence limit: no genuine two-goal/legacy forecast occurrence and source-positive counterpart recorded, controlled cases above not market proof. Real D9 ledger SHA256 d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295 (458 literal rows) and native REDO e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8 (two displays), 3,220 actual negative attempts each on writer/readback. Latest 52600840071 artifact18179286246 ZIP SHA256 990b3a908b0a072940f264011041bb4293b0d5eb18cf376fc1367f97e4082dd3 report SHA256 af4bfc7c7da684ae1f93c2b1b889d74e301d37efa570b0023102ad66a44512fc QUEUED/mission null/READY dry read, prior complete 52572060123 NEEDS_HUMAN zero globally accepted. No new confirmed qualified candidate. 2,760 passing checks in seven suites; 43 new red checks corrected. Six changed files parse/transpile; exact forward/reverse apply byte parity. Whole native typecheck, PG multi-worker/dispatch proof, independent reviewer, actual plan/market proof remain open.
- Next exact action: resolve legacy stamped generic source-only witness and shared card quantity compatibility without guessing legacy unstamped goal; test stamped legacy generic mismatch, no proof fallback, correct exact transfer; adjudicate read-side exclusion of specifically proved obsolete historical scope using exact correction receipt; wire scoped readback positives and broaden capture/dispatch fence to pathway owner. Then prioritize actual qualified packet and chronological cash/whole-plan independent verification when evidence available. Existing generic source-only path intentionally retained for historical evidence; not a proven objective-specific binding. Supervisor owns integration review. No paid validation or release authorized.

## Reproduction
Run Node 24 with TypeScript on NODE_PATH in exact prior projection. D9 and native report inputs hash checked. G2-87 scripts snapshot G2-85/86 extraction harnesses with controlled cross-goal cases. node need-replay.cjs SOURCE_ROOT; node reask.cjs SOURCE_ROOT D9 NATIVE_REDO; node producer.cjs SOURCE_ROOT NATIVE_REDO LATEST_CLOSEOUT; node replay.cjs SOURCE_ROOT D9 NATIVE_REDO; node loader.cjs SOURCE_ROOT D9 NATIVE_REDO; unchanged G2-85 readback.cjs SOURCE_ROOT D9 NATIVE_REDO and transport-replay.cjs SOURCE_ROOT NATIVE_REDO. Source fixtures stub repo boundaries as documented; source quantities computed by actual function, scoped binding fixture split from actual need-binding tests. Full local logs and hashes, targeted red evidence and summary retained. No external effects.

## Exact projection source Git blobs before -> after
server/domain/executionAskTransport.ts 08de8b42c6eeb52b4eaaa499fccc3d9f494d1789 -> fc1dcbb62d7c0e2ab531cac26d3e4f1e2e1825ee
server/services/cash/answers.ts 38321a91e3d99335e0fa59bb80d6e945d306ae10 -> 7fe533a7350acc7263337693fc0e1dab6dbc7b4b
server/services/cash/conditions.ts 9d91534f2ebbd9b45daaa8cbb242289fbe5cfda0 -> 2dd697ba94c97e7cac06fff57f56a1a6e63b83bf
server/services/cash/needs.ts 4ab2eb2c63af92fdb3f325c16f2ae18f80126a51 -> 8df6ba2b40f5cd8325c17c78c52bd31c67c886d0
server/services/cash/operate.ts e4606e6b0eecd7f218e4b86e58a98c6ac563efff -> 9081997bcadd1ba5deeabf1452a86515dab10dec
server/services/planning/revisionModel.ts 84ea45212710b99581a8357cfeb7c56b050cf3ae -> 0c95a2dc34b1978b6e2f3b3a7a01b799feef9a95

## SHA256 receipts (logs and scripts)
cf87b9eff991018eb996b945f5a56f52ca015b7ef86b54f2953eb6f1565f6e4a  g2-87.patch
bd7d37fbfddd67276392ebe562b8ee3fb21e923ba0e09337ea82e47367c968a6  capacity-fixture.cjs
f269f38950788600387bb5d29cffc2bba510deb0cf0fab5c1cc987323074a3ee  fee-fixture.cjs
ea543b58ca69e336192f6985624fd8fd0c40edb0b6ac123ce9a4b69467e7d2c3  lineage-fixture.cjs
438712f90f88a9d3e6238eb845a271e1c81ddb904c6395f7ab149c22d9ce4858  loader.cjs
538fd0aa5e850bf2358d03099a53500ac59ba7147c090d7763fec5005d9b8b1a  need-replay.cjs
8b40dc7f37b575c98921de33f1dc1a5e5286040b3bab303c09e0766a3cb7c14b  outcome-fixture.cjs
e3db827ee858825dbfc2a5e4f82d809b3eae6ac3e23d0172c4efee9c417e74a4  producer.cjs
33a0a551d95f875e46ba4a731e0931e35bd714c47b11b7c68539d3ce01485f80  readback.cjs
63ca1630f2ed62ddfcf71e860c57622c9b6238ee19bf7c99df589f14cd0a83f2  reask.cjs
ea8348d73aa4d2de8a6824ad716322c77aa1e21a2e819320b3919d2683cac83b  replay.cjs
bb9e714947fae486fb25cfff313128f77ff1375d004c7d33cafd66a3ba943363  loader-green.log
cc9772dee749778f8fd1afb28d9ec9534a0bf167e833d3b9e37d01768a2625df  loader-red.log
07762de9152948ac49931998d180d0ffac7189c41fa990b16a271f067da23ca0  need-green.log
36d2447d1efc2d30d8f04f844b6f30388f8f55407eaf1b4f72e30da03a520b9d  need-red.log
12fa35d921425aa263a926c314d53500409221a206e239322a25d06579878091  producer-green.log
b25cdc6adc2fc07cfc1d861fe50a7828d85851ea848565c37f7b6ba4b3e6106f  readback-green.log
cec129c3479966ff128a0bf8eb909097acb4702ae0410d4d4369ebdc1169b3d9  reask-green.log
b96725b0ec0e46832a98ecf5ed86af370fe0be08e3218aad4c044732e6796831  reask-red.log
df4ec303d998508b8c72fbe052734449034325d0adf586d9b91c8a06f8930084  replay-green.log
00a2d1455eee7bec33abec193a3ca9ae3b7adf2e5275158209219a39872616ee  replay-red.log
dcebcc0481bf1140c89b6a6be6ca87b9cab9fefcd1fc172ab15cedb0ef5cbc64  transport-replay-green.log
f78502fb09352729743f35a7fdd8b345dca817c72bf7f1a251315bfaae62a403  native-latest.json
