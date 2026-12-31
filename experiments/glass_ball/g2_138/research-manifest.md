# G2-138 research-owner local composition receipt

- Scope: four owned paths only; no remote writes or approval/activation.
- Canonical G2-91 direct parent `0c902a05d1070aa0a0303f077faac36d2cbff28d`; fresh G3 input `04abfd31ef35b8ff4f6ecdd385964d7707233df6`. Current and canonical versions identical for all four native paths; no 3-way intervention required. The later G2 checkpoint deltas checked do not supersede any of these paths. 
- Exact extracted direct patch: `research.patch` blob `1aa21515bf4e75a49804b84ab25ab360b32d1385`, SHA256 `c8e1ecef2f5e22cb1d3f5414896f1832864901a008302e469112fd6712e5eba4`.

| Path | Verified current preimage blob | Verified composed postimage blob |
|---|---|---|
| server/services/research/orchestrator.ts | 96ca55a2598e1155d260e869cf8b63bb9ef42bc3 | 05683a5e07b6f81ae8cc660e6a3e4dd4534e5b0e |
| server/services/research/repair.ts | 4e492c734234026c319513386756f6b613b31f31 | 561b7d36d133d2d37a1a5ea758a52a4c3dbe99fb |
| server/services/research/splitting.ts | 0812f7ee372951749efad8d93872f453760a7e14 | 8113d1f8b728e28737dd9f30e1f7e597b34c892c |
| server/services/russell/compiler.ts | 8b3a6f9cb2746ee02bdd1a6c1dc565b363320933 | 30099a96f5a6dc87c678a0a80003c6f980c807de |

Forward `git apply --check` / apply / reverse check / reverse application + original byte comparisons pass. All four complete source files transform via Node native stripTypeScriptTypes and pass `node --check`. No claim of a full TypeScript build, dependency integration or independent review.

Dependency introduced: `server/domain/executionAskTransport.ts` (the exact G2-137 projection used by controlled replay is blob `fc1dcbb62d7c0e2ab531cac26d3e4f1e2e1825ee`); its cross-owner composition must be checked separately.

Controlled native-function slice replay `node --disable-warning=ExperimentalWarning g2-138-research-owned/replay.cjs` exits zero: 28 passed / 0 failed. SHA256 runner `bf1213381fefecfe84a368b286db56d72492d89b296e965ade9d8d43b10c690d`; log `4bd4797433cb3a5c268092641b90004e585e42fff3e1974fbdbdf9051bbb8397`. Coverage: compiler byte-exact retained original 7 fields, dimensional scope and digest, ambiguous/malformed/conflicting captures refuse, ordinary compilation; scoped splits refuse pre-write, ordinary split continues; scoped repair refuses narrowing, ordinary repair continues; actual retry constructor preserves scoped bytes/dimensions including malformed marker when a controlled planner proposes rewrite, ordinary retry may narrow. These controlled diagnostics are not real-world research or qualified candidates. Prior G2-91 37/37 archived receipt remains relevant but not rerun here (full runner requires TypeScript and prior lineage fixture). No live side effects.

Next: combine disjoint owner patches exactly, verify the exact domain dependency and subsequent replay in integrated current-head projection, preserve existing independently reviewed gate.

Paired controlled negative replay on fresh native preimages: same harness, only path changes from final to current. Exit 1, 6 pass / 22 fail expected; failed cases include all 7 compiler exact scopes, digest collision, malformed/contradictory acceptance, direct split pre-write refusal, scoped narrowing and both scoped retry cases. Ordinary controls continue passing before and after. Some ordinary preexisting guard paths already pass; no attribution of those to this patch. `replay-before.cjs` SHA256 d22caec11a8d44d47d99bb71985029139d9f364e71de12a2e6fa6a64d502ba8f; `replay-before.log` SHA256 1e602c516a149274070c7cdbe695e500e908d15209bd012c35df203f9f856060.
