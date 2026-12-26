# Derived runnable integration preview (not original or production)
The original controlled engineering bundle `af2065b87367ebce484d5264ccdb46b384b7770c` remains inaccessible. This isolated target starts from `ff36456ba6fef400cbbc7a2edea3a7851621ad40` (artifact-only additions to G1 `86c81c5c…`), incorporates the exact current G2 owner source/test files from `3921dc3a…`, reviewed G1/G4 projections, and retains the verified combined runtime. The exact source pins, original raw receipt exclusions, two actual test invocations and independent smoke are recorded in `derived-runtime-preview-manifest.json`. The G2 receipt/history branch is not overwritten; no raw private receipt or retained ledger is added. This is not reconstruction of the missing original bundle, no owner workstream adoption or production approval is asserted.

## Offline reproduction
Supply the existing immutable retained ledger SHA256 `d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295` as an authorized external read-only input; **do not replace it with the older repository snapshot**. In `experiments/glass_ball`:
```sh
export GOAL2_REAL_LEDGER=/authorized/path/public-research-state.json
export GOAL4_PREFLIGHT_SOURCE="$PWD/research_preflight.py"
export PYTHONDONTWRITEBYTECODE=1
python -m unittest discover -s . -p 'test*.py' -q
python integration_preflight/derived_shared_transaction_smoke.py --target "$PWD" --actual-ledger "$GOAL2_REAL_LEDGER" --receipt /authorized/output/new-control-receipt.json
```
The single-transaction control uses only fixtures and mock review identities; it admits ten exact quote-bound facts, refuses a forged figure, maps conditional cash and independently holds whole-plan claim for missing external receipts. Real retained ledger still has zero qualified and zero selected plans. No actual confirmation, review request, outreach, paid authority or execution.

Vercel automatic deployment is disabled for the exact runtime-preview branch, with additional ignored-build and pre-migration refusal guards. Do not dispatch workflows. The normal protected V5 owner CLI/wiring and original canonical merge remain separate. Preserve original evidence and approval boundaries.
