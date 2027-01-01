# G2-149 exact active dissent receiving replay (native SQLite)

Observed 2027-01-01 00:54–00:56 UTC. Supervisor receipt https://github.com/Peyday007/V4/issues/2#issuecomment-8269113931. G2 current parent branch reported by the invocation owner: 91b5187f. Independent local read-only selective receiving replay; no remote writes. Baseline session df1af07357296e9377683fb44ff35d544540d0ca and contact b9fe1ccb830b94f87aaf46a5c96206f11237206b. Patched session 87d06c314fb5352df42e158513a95400f7704cf4 and contact 22c4c68608ffe993df7bf744b6cecd4b9ba37ef1. G3 83e1fabed session L2149–2161 two-functions-only receive (reviewCheckProblem, checkedIndependentReviews); contact-active-dissent.patch byte-exact as supervisor, SHA256 16246d403b2cf4293a28d1c28a885db6dcf912cfd16a77d4ee75ddc7c4d35312. No wholesale G3 session copy.

## Changed behavior and real test execution

Independent native SQLite receiver red 55/60 exit 1 → green 60/60 exit 0. Twenty distinct controlled rows/flows (conditional/qualifying × 10 scenarios), three assertions per scenario. Exact native revision/check/PASS and FINAL initially permit the prior negative admission read. Append actual native later REVISE via recordWorkstreamEvent, then later purported PASS using wrong actor, absent check binding, REFUSE intent, wrong author kind, other independent reviewer, or same-principal valid resolution. Dissent-only, no-change, foreign-goal and unrelated-revision controls. Both spend and contact must remain held when active dissent remains and scope controls must remain clear. Red incorrectly cleared both gates on four conditional cases (wrong actor, check absent, refusal, wrong author kind) and the qualifying wrong-author-kind case. Green holds both on all five; valid exact same-principal resolution clears, other reviewer cannot resolve dissent, unrelated revision/goal remain unblocked. Explicit harness export gate prevents the extracted private helper from being incorrectly imported as an actual export.

Native SQLite adapter/driver, register event append, planningState, finalizePlan and admission readers are actual repository implementations extracted from the exact source blobs. Controlled contract, economic evidence, referee/reviewer/fidelity doubles remain bounded as in G2-148; no actual reviewer approval or market outcome asserted. No protected deployment, no external business effects. Prior G2-148 valid controlled exact-binding proofs and independent PostgreSQL proof stay intact; did not rerun unchanged receipts, and no new PostgreSQL claim. This is a focused source-slice replay, not full native build nor Goal 2 acceptance. Root is the sole branch/checkpoint owner.

## Reproduction
```sh
cd g2-149-dissent-readonly
./run.sh contactAdmission.before.ts sessionPlanning.before.ts > red.json 2>red.stderr # exit 1
./run.sh > green.json 2>green.stderr # exit 0
```
`red.json`/`green.json` carry all exact input blob identities, scenario results, row IDs and gate messages.

## Artifact SHA256
```text
56a7f0732b08d4600ab6678ca4439cbfeda6bd559cdc7337509f50e14216413f  run.sh
538013d657f55c9e1289157e6a8c583a8790a4c8ac21ec738324b588d39c7ff9  dissent-replay.cjs
2630245d0f6c34a5776a0c5f81836500c600baf485be3073c9a9cc03aeaa2614  red.json
5255226c85506c0587f9b47f4cac5ea893b2158b6441bf04ad7c31561df05f5d  green.json
5533aead000e7b612fb423e89a221d4e3f88b20ac7bfdf2eca28d1f4f92e5fee  review-helpers.patch
16246d403b2cf4293a28d1c28a885db6dcf912cfd16a77d4ee75ddc7c4d35312  contact-active-dissent.patch
```
