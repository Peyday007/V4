# Glass Ball evidence-first answers (mandatory)

Before answering any GB2 status, readiness, candidate count or timeline question, recompute the read-only status from the exact current branch ledger and source catalog:

```sh
python experiments/glass_ball/runtime.py gb2 --status --state experiments/glass_ball/public-research-state.json --sources-file experiments/glass_ball/research-tick.json
```

The existing research workflow also publishes `public-research-status.json` after actual activity, with ledger and catalog SHA-256 digests. Recompute if the snapshot is stale or unavailable. No model calls needed. For a claim of green readiness, use the same command with `--assert-green`; nonzero exit forbids a green statement. The evidence gate must remain fail-closed until actual commercial qualification and fit receipts have been implemented and demonstrated; passing tests, source claims, filled facets, workflow success, and scheduled activity are never substitutes. Null ETA indicates that no evidence-based green-light ETA exists; do not turn it into a clock time. Report actual candidate-level outcomes and clearly distinguished intermediate evidence, any genuine uncertainty, and only owner action actually needed. If you discover a reversible defect, correct it in the same authorized wave and give its real receipt; respect existing independent verification and avoid overlapping releases. Preserve historical evidence and no added paid infrastructure. Do not confuse GB2's goal-free candidate discovery with downstream goal fit.
