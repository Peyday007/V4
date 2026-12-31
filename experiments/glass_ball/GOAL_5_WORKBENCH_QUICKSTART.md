# Execution research workbench

Use only an explicitly supplied opportunity and objective. This local tool
does not discover or qualify opportunities, authenticate private receipts or
authorize actual actions. Fixture inputs are never business recommendations.

Request fields: origin (OWNER_SUPPLIED, GB1_SUPPLIED or FIXTURE), scope
(plan_id, business, buyer, offer, geography, channel, fulfillment, payment,
objective), as_of, focus and findings. Explicitly retain unknown scope fields.
Focus supplies questions, competing alternatives and decision consequences.
Preserve source-bound findings and original reviewed waves.

Python: import dispatch from execution_workbench_cli. The file interface
accepts the same operation envelope, its exact SHA-256 and new output path.
From experiments/glass_ball:

```sh
umask 077
python -B execution_workbench_cli.py --input request.json \
  --sha256 "$(sha256sum request.json | cut -d' ' -f1)" --output receipt.json
```

Normal exit 0 file protocol: goal5_offline_command_result_v1, with operation,
input_sha256 and result. This is local completion, not commercial approval.

## Checked staged research

1. build(request) maps all 19 default execution levers and ordered work,
   including deferred unknowns. In the CLI use operation: build.
2. preview_research_round takes request, waves, directives, bounded options
   and search_result (null initially). Use the exact search_phrases.
3. research_round_snapshot takes the same request, waves, directives and
   options, capture_search_only: true, exact phrase-to-row-list
   search_snapshots and empty source_snapshots. It emits a checked
   checkpoint in one command without collecting pages.
4. Resume research_round_snapshot with the same scope/options,
   capture_search_only omitted or false, exact search_result from the
   checkpoint, empty search_snapshots, and source_snapshots keyed to exactly
   the checkpoint's round_preview.fresh_source_urls (null body = unavailable).
   Existing eligible source context is reused.
5. complete_round takes the exact round, original review notes for each
   review_id (quote, classification, claim, decision_effect) and recheck_by.
   Keep returned waves and next_request. Preserve contradictory and unknown
   findings and use prepare_query_progress with exact original prior_rounds.

For bound continuation, use prepare_query_progress, then
capture_query_progress_search_snapshot with request, waves, prior_rounds,
options, expected_fingerprint (progress_fingerprint) and search_snapshots.
Collect via query_progress_round_snapshot with search_result instead of
search_snapshots and exact source_snapshots. Raw offline snapshots cannot
establish distinct fresh acquisition when explicit refresh is required.

Scoped capture uses prepare_scope_research_round,
capture_scope_research_search_snapshot and scope_research_round_snapshot
with exact scope pin, mappings and assessments. Selected GB1 public checks
use prepare_gb1, prepare_gb1_check_tasks and the relevant checked GB1 wrapper
with original packet bytes/digest; native review and authorization remain
with their owners.

## Runnable smoke test — synthetic only

Run from experiments/glass_ball. These fabricated fixture inputs never make
a live request and must not be reused as commercial evidence.

```python
from execution_workbench_cli import dispatch
from datetime import datetime, timezone, timedelta

now = datetime.now(timezone.utc)
q = dict(origin="FIXTURE", as_of=now.strftime("%Y-%m-%dT%H:%M:%SZ"), focus={}, findings=[],
         scope=dict(plan_id="synthetic", business="Synthetic mechanism",
                    buyer="Synthetic buyer", offer="Synthetic offer",
                    geography="Unknown", channel="Unknown",
                    fulfillment="Unknown", payment="Unknown",
                    objective="Synthetic assessment of constraints"))
mapped = dispatch(dict(operation="build", request=q))
core = dict(request=q, waves=[], directives=[],
            options=dict(max_queries=3, max_urls_per_association=1,
                         max_unique_urls=1, anchors=[]))
preview = dispatch(dict(core, operation="preview_research_round", search_result=None))
url = "https://fixture.example/context"
queries = {p: [dict(kind="web", url=url)] for p in preview["search_phrases"]}
capture = dispatch(dict(core, operation="research_round_snapshot",
                        capture_search_only=True, search_snapshots=queries,
                        source_snapshots={}))
pages = {u: "Synthetic context; actual evidence not established."
         for u in capture["round_preview"]["fresh_source_urls"]}
round_ = dispatch(dict(core, operation="research_round_snapshot",
                       search_snapshots={}, search_result=capture["search_result"],
                       source_snapshots=pages))
notes = [dict(review_id=item["review_id"], quote=pages[item["url"]],
              classification="UNKNOWN", claim="Fixture only",
              decision_effect="Hold actual conclusion")
         for item in round_["collection"]["review_items"]]
completed = dispatch(dict(operation="complete_round", round=round_, notes=notes,
                          recheck_by=(now+timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")))
assert len(mapped["tasks"]) == 19
assert completed["waves"] and not completed["execution_authorized"]
print("Fixture: exact search, page collection, unresolved review.")
```

## Recovery and evaluation

Exit 1 with protocol goal5_offline_pending_search_receipt_v1 and status
SOURCE_COLLECTION_PENDING is not a completed round. Retain exact capture,
its search_result, original operation and input_sha256. Inspect the private
reason and capture.round_preview.fresh_source_urls; correct source
configuration and resume the same operation with a new output path.
To recover directly without editing or reconstructing the original command,
retain the exact original input, the private pending file and a separate
corrected URL-to-text-or-null JSON snapshot map. All three files must be
owner-private regular files (0600 or stricter). Their byte SHA-256 pins bind
the supplied contents, not commercial authenticity.

```sh
umask 077
python -B execution_workbench_cli.py --input request.json \
  --sha256 "$(sha256sum request.json | cut -d' ' -f1)" \
  --pending-search-file pending.json \
  --pending-search-sha256 "$(sha256sum pending.json | cut -d' ' -f1)" \
  --source-snapshots-file corrected.json \
  --source-snapshots-sha256 "$(sha256sum corrected.json | cut -d' ' -f1)" \
  --output recovered.json
```

The exact original operation and input SHA remain in the output; the
resume_provenance records the parent pending file digest, corrected map
digest and effective command fingerprint. The existing native scoped
replay still validates the receipt, original query plan and page keys.
A second exit 1 pending receipt can serve as the next parent with the same
original input; no search is repeated. This is offline recovery only.

For an intentional successful staged capture (exit 0), the same command accepts
its untouched normal result file instead of a pending file. Use the clearer
aliases `--search-receipt-file` and `--search-receipt-sha256` (do not supply both
names for either argument). Supply the original capture input and a private
URL-to-text-or-null map; the native collection operation is derived only from
that explicit capture, including bound-query and scope capture. The receipt
records the original capture operation, parent receipt protocol and byte digest,
corrected map digest, and effective collection command fingerprint. A later
pending result can be resumed using the same original capture input. A receipt
from an unrelated input or modified original raw hit set is rejected. The
SHA pins and local replay do not establish independent commercial evidence.

Other exit 1 operations may report partial population results; inspect the
protocol. Exit 2 denotes validation/publication failure. If publication is
uncertain, inspect the exact output before retrying; do not overwrite receipts.

Use challenge, prioritize_decision, prepare_tool_choice and
prepare_automation_rehearsal for scoped decision/implementation comparisons.
Real comparisons need matched preassigned eligible cohorts, qualified
cleared cash including costs, commitments, refunds and non-sales, human
minutes, reliability, compliance and customer outcomes. Existing
prepare_matched_allocation, reveal_matched_allocation, design_cohort and
review_g3_cohort_evidence accept exact supplied data. Outputs do not
authenticate authority or prove superiority; independent native reviewers
own qualification, plan and authenticated outcomes. No live effect authorized.

## Pinned recovery: pooled exact search snapshots (Python)

For explicitly selected native recovery choices, use
`prepare_pipeline_recovery_grouped_search_manifest` and
`apply_pipeline_recovery_grouped_search_snapshots` from
`execution_pipeline_recovery`. The original ledger, cases, journal, prior
checkpoint, choices and their existing SHA/fingerprint pins remain required.
The manifest retains each case disposition, query plan and consumer association;
only exact origin, assessment cutoff, search kind and literal phrase are pooled.

```python
manifest = prepare_pipeline_recovery_grouped_search_manifest(
    ledger_bytes, cases, journal, prior, choices,
    expected_ledger_sha256=ledger_sha,
    expected_journal_fingerprint=journal_pin,
    expected_prior_fingerprint=prior_pin)
# Explicit caller-supplied raw hit lists (including empty or invalid rows),
# one per manifest group_id. No search or provider call runs here.
result = apply_pipeline_recovery_grouped_search_snapshots(
    ledger_bytes, cases, journal, prior, choices, manifest, observations,
    expected_ledger_sha256=ledger_sha,
    expected_journal_fingerprint=journal_pin,
    expected_prior_fingerprint=prior_pin,
    expected_manifest_fingerprint=manifest["grouped_search_manifest_fingerprint"],
    captured_at=asserted_capture_time)
# result["choices"] has exact per-case native untrusted search receipts.
# result["worksheet"] is the existing native next-action projection, not an append.
```

The same explicit asserted capture timestamp must be no later than every
consumer cutoff. Do not use pooled snapshots to claim separate fresh acquisitions;
valid raw rows, invalid and overflow counts, and independently scoped routing
remain native. No automatic source collection, review, evidence authentication,
commercial selection or execution authorization. A competent manual cache already
shares the physical observations; this workflow removes repeated raw-map and
receipt assembly, not an independently demonstrated reduction in real searches.

The existing private pinned file pipeline also exposes these operations:

- `recovery_grouped_search_manifest` — exact case object fields `operation`,
  `cases`, `expected_journal_fingerprint`, `prior`,
  `expected_prior_fingerprint`, `choices`.
- `recovery_grouped_search_intake` — the same fields plus `manifest`,
  `expected_manifest_fingerprint`, `observations`, `captured_at`.

Use the existing ledger and exact case/journal byte SHA pins, original journal
assessment cutoff, `--workbench-pipeline` and an unused output from
`execution_evidence.py`:

```sh
umask 077
python -B execution_evidence.py --workbench-pipeline \
  --ledger ledger.json --ledger-sha256 "$(sha256sum ledger.json | cut -d' ' -f1)" \
  --case grouped-case.json --case-sha256 "$(sha256sum grouped-case.json | cut -d' ' -f1)" \
  --pipeline-journal journal.json --pipeline-journal-sha256 "$(sha256sum journal.json | cut -d' ' -f1)" \
  --as-of "$ORIGINAL_JOURNAL_AS_OF" --output grouped-receipt.json
```

Use the exact private manifest result as the intake's `manifest`. Both projections
publish the exact native artifact, not a new journal; `--pipeline-journal-only`
is refused. A zero-group manifest with no search demand is normal completion;
zero groups with outstanding search demand is a capacity hold. Partial or held
cases publish diagnostic receipts and exit 1; inspect the status, counts and
case dispositions. No live searches or source reads.

For a small delta without rebuilding the full grouped intake case, use the
same original `recovery_grouped_search_manifest` case file and existing
private manifest receipt, then author a separate delta object containing only
`observations`, `captured_at`, and `expected_manifest_fingerprint`. Supply
both file paths and exact SHA-256 pins in addition to the normal original
case, ledger and journal pins:

```sh
umask 077
python -B execution_evidence.py --workbench-pipeline \
  --ledger ledger.json --ledger-sha256 "$(sha256sum ledger.json | cut -d' ' -f1)" \
  --case grouped-case.json --case-sha256 "$(sha256sum grouped-case.json | cut -d' ' -f1)" \
  --pipeline-journal journal.json --pipeline-journal-sha256 "$(sha256sum journal.json | cut -d' ' -f1)" \
  --grouped-search-manifest-file grouped-manifest.json \
  --grouped-search-manifest-sha256 "$(sha256sum grouped-manifest.json | cut -d' ' -f1)" \
  --grouped-search-delta-file grouped-delta.json \
  --grouped-search-delta-sha256 "$(sha256sum grouped-delta.json | cut -d' ' -f1)" \
  --as-of "$ORIGINAL_JOURNAL_AS_OF" --output grouped-intake.json
```

The three case/manifest/delta files must be owner-private regular files (0600
or stricter); symlinks and FIFOs are refused. All byte pins are checked, and the
native manifest is reconstructed from the exact original input scope before
routing. The existing native intake receipt is unchanged; stdout adds the exact
three input byte digests. Only the incremental input is smaller; all retained
input data still must be read and verified. This remains offline and does not
authorize sources, qualification or execution.

### Preserve failed and partial search observations

Each group observation can be its existing raw row list (including a clean
empty list), or the exact object `{"rows":[...],"error":"sanitized diagnostic"}`
when a caller-observed search failure accompanies zero or more raw hits. The
error must be explicit, nonblank text at most 180 characters. Supply the
already-normalized and sanitized diagnostic, never unconstrained remote bytes,
credentials or personal information. Existing native HTTP parser failures use
class-only diagnostics; generic error text is bounded, not universally redacted.

Both complete failures and partial useful results are kept in each scoped
native receipt, including invalid row counts and successful siblings. They are
not clean no-hit outcomes and convey no fresh acquisition or source authority.
The existing pipeline file runner publishes the exact partial receipt and exits
1 with the search-error consumer count (status SEARCH_ERRORS_RETAINED unless
other partial/held conditions exist). A clean empty raw list remains distinct.
Use the native worksheet to proceed with useful available sources; do not repeat
all searches simply because one observation failed.


### Optional compatible common capture across assessment cutoffs

By default, grouped native search demands still require exact origin, cutoff,
kind and phrase; the existing manifest and intake protocol are unchanged.
When multiple explicit cases have different assessment cutoffs but share a
single asserted capture compatible with every eligible cutoff, opt in by
adding `common_captured_at` (explicit UTC string) to the original grouped
manifest case. A separate manifest protocol binds the exact asserted timestamp
and preserves each consumer's original assessment cutoff. Only same origin,
kind and phrase share a group. Each consumer still receives its native scoped
receipt; no findings, pending questions or error/partial distinctions are lost.

For combined intake retain the same `common_captured_at` and set
`captured_at` to exactly the agreed timestamp. For the three-file reference
route retain the original common-capture manifest case unchanged and put
`captured_at` in the delta as before. A missing/changed capture agreement or
timestamp later than any consumer cutoff is refused. This is an asserted
offline snapshot timestamp, not authenticated freshness, actual acquisition,
qualification or execution authority.


### Exact worklist-bound synthetic first attempts and retries

When a generic fixture recovery worklist contains
`FIXTURE_FIRST_ATTEMPT_GATE_REVIEW` or `FIXTURE_RETRY_GATE_REVIEW`, prepare a
new explicit selection using its exact `request_id`, `work_fingerprint`,
unique new `event_id`, complete fresh `gates` map and selected
`fixture_effect`. No gate or outcome is inferred. Ambiguous or exhausted
work is refused, and denied/unknown test gates preview a hold, not an effect.

Use the normal pinned `execution_workbench_cli.py` command envelope with the
six blueprint arguments (`request`, `waves`, `task_id`, `criteria`,
`mappings`, `action`):

- `prepare_automation_attempts`: include exact `history` scenario and
  `selections` (pure preparation).
- `prepare_persisted_automation_attempts`: include `journal_path` and
  `selections` (existing private journal, read only).
- `append_prepared_automation_attempts`: include `journal_path`, the
  exact preparation `result` as `preparation`, and
  `expected_preparation_fingerprint` from the preparation.

The prepared scenario and preview retain the original intended attempt number.
The append reconstructs the preparation and uses the existing transactional
journal lock to compare the exact retained history digest before deriving any
new event. A changed history (even an unrelated intervening event) refuses
the prepared append. Inspect current work and explicitly prepare again;
don't manually reinterpret a stale first attempt as a retry. The original
raw synthetic append remains available for deliberately authored scenarios;
it does not gain this opt-in stale-choice protection. If receipt publication
is interrupted, use existing `verify_automation_journal_transition` with
the preparation's `attempt_scenario`, `before_event_count` and
`before_history_fingerprint` to recover the exact retained receipt; don't
submit the same prepared attempt again. No real provider effects,
authentication, authority or commercial performance is established.


### Optional disjoint-history reuse of a prepared synthetic attempt

Strict whole-journal CAS remains the default. For multiple independently
prepared, genuinely disjoint synthetic requests in one exact journal, the
same `append_prepared_automation_attempts` envelope may explicitly set
`allow_disjoint_history` to true. It reconstructs the original exact retained
prefix and all selected work. Every intervening event must have different
request, unit **and** event identities from every selected event; even
rejected conflicts on the same request/unit are refused. The current work
fingerprints, native prepared event scenario and predicted trace must still
match exactly. The existing transaction then checks the current verified
history digest under its write lock. A further racing append refuses;
no automatic retry or changed work reinterpretation.

After an interrupted output, the same original preparation and its
fingerprint can be used with `verify_prepared_automation_attempts`, the
same six blueprint arguments and journal path, and the same explicit
`allow_disjoint_history` option. The read-only verifier checks an exact
complete retained event sequence, the original prefix and the disjoint
suffix, then uses the native transition verifier against the actual retained
pre-append count/digest. On match the `native_verification.reconstructed_receipt`
is precisely the native receipt; a missing, partial, changed or conflicting
sequence holds without a claimed match. Later history remains intact.
This demonstrates retained synthetic consistency, not command occurrence,
actual gate freshness, external effects or commercial authority. No new
gate values are inferred; actual conditions are not authenticated.


### Explicit synthetic terminal-exhaustion review

When two synthetic no-effect attempts exhaust a request, the current
`FIXTURE_RETRY_EXHAUSTED_REVIEW` work can be explicitly acknowledged without
removing its failed attempt history or permitting any third attempt. This
closes only the exact reviewed work fingerprint, never an entire business
or unobserved population. Supply a selection with exact `request_id`,
`work_fingerprint`, new fixture `event_id`, opaque fixture `reviewer_id`,
`disposition` equal to `KEEP_EXHAUSTED` and an explicit `reason`.

Use the normal pinned CLI with six blueprint arguments and exact selections:

- `prepare_automation_exhaustion_review`: include exact `history`.
- `prepare_persisted_automation_exhaustion_review`: include owner-private
  existing `journal_path` (read only).

Use the returned `review_scenario` as the existing
`append_automation_journal` scenario. The native reducer checks the exact
current accepted intent, terminal no-effect condition and work digest even
after a competing append. The event never attempts an effect and cannot
alter other pending ambiguity/conflict or first/retry work. The reviewed
snapshot and reason are retained in `fixture_exhaustion_review_history`,
and the exact already-reviewed item drops from the current actionable
recovery worklist. A genuinely changed gate observation changes the work
fingerprint and reopens the changed work; the earlier review remains
historical. Exact event replay is idempotent, a different duplicate review
of the same work is refused, and a third attempt remains held. If original
response is lost, inspect exact review history or use the native
`verify_automation_journal_transition` with the prepared scenario and
before-count/digest when the original append prefix matches. Neither
review nor recovered record authenticates human approval or a real outcome.

### Explicit irreversible synthetic unit withdrawal

A reversible `not_suppressed` gate observation is **not** a permanent
withdrawal. To exercise a durable stop in a local generic fixture, use the
existing exact `append_automation_journal` scenario with one explicit event
(and the exact blueprint fingerprint). The event requires no accepted
request or alternative:

```json
{"event_id":"fixture_explicit_stop","unit_id":"fixture_unit_a","fixture_unit_withdrawal":{"operator_id":"fixture_reviewer","reason":"Synthetic explicit permanent withdrawal"}}
```

Only opaque synthetic unit/operator/event identities are accepted. The
append-only `fixture_unit_withdrawal_history` records the original event and
reason, including any prior request identity. Exact event replay is inert;
a different duplicate stop is refused. Subsequent raw PASS observations
or new requests for that unit cannot attempt an effect or reclaim ownership.
First/retry work drops from the active list; already observed ambiguity,
exhaustion and conflicts remain reviewable. Reconciliation may record the
earlier ambiguous outcome but cannot release the stopped unit for retry.
Prior accepted effects and the two-attempt limit remain unchanged.

Prepared attempts overlapping the stopped unit or event identity fail even
with disjoint-history reuse enabled. A unit withdrawal unrelated to the
selected work may pass that existing exact disjoint check; all normal
preview and transaction checks still apply. Verify a lost append response
using the existing exact `verify_automation_journal_transition` and original
before-count/digest. This stop has no reopen operation and applies only to
the exact synthetic blueprint journal, not real opt-out/eligibility data.
Actual consent, suppression, review and execution permissions remain with
the existing protected owners; neither PASS nor withdrawal is real authority.

### Missing complementary bound research

With the existing explicit `include_bound_priority: true` option, exact
reviewed one-sided bounds may identify a missing decision-changing endpoint.
For example, a known lower bound cannot prove an AT_MOST threshold if the
upper endpoint is unknown. `RETRIEVE_REMAINING_DECISIVE_BOUND` carries
`remaining_decisive_bounds` entries with the original constraint/basis,
required inclusive endpoint, and already known endpoints. This is scoped
retrieval work, not a new conditional conclusion.

The existing `prepare_priority_round` and priority-round dispatch use the
same exact criterion refinement identity. With
`dispatch_scope: "EXACT_PRIORITY_CRITERIA"`, only its eligible missing-bound
association (and other deliberately eligible retrievals) may consume the
caller-set query/source budget. Original evidence and unknowns are retained;
a source result still needs exact independent review and mapping before the
conditional threshold can change. No scalar is imputed from a bound.

A both-known straddling interval, contradiction, unmapped or pending
source work, prerequisite, or another applicable necessary constraint
breach does not trigger this new retrieval unless the remaining criterion was
explicitly declared nondeferrable. A previously reviewed exact
child with a still-missing endpoint is labeled
`EXPLICIT_RECHECK_REQUIRED`; no automatic requery is performed. Use the
existing explicit research/recheck workflow if the caller decides more
evidence is needed. The legacy flag-off priority path is unchanged. No
source relevance, real terms, eligibility or actual commercial authority
is established by this conditional review route.

### Standalone source-page population at a common capture time

`prepare_source_population` normally groups exact URL, origin and assessment
cutoff. If the caller explicitly plans one **identical** capture timestamp
for multiple separately scoped cases, it may supply `common_captured_at`
(an exact UTC string) in the existing prepare envelope. The common-capture
plan binds that timestamp and groups only identical origin and URL. Every
valid case must have an original assessment cutoff at or after it; a
postdated, malformed or null common time rejects. Different origins stay
separate; invalid-case diagnostics are retained.

Submit one exact snapshot or unavailable disposition per resulting group
to `import_source_population_snapshots` with the original plan and pin.
Its `captured_at` must exactly equal the planned common timestamp. Both
manifest and group identity are recomputed from the original cases.
Each native case collection still retains its original `as_of`, source
scope, all associations, original missing dispositions and exact evidence
routing. The review worksheet displays one body per common group, with every
consumer/obligation's original cutoff. Use the usual
`prepare_source_population_review` and `apply_source_population_review`;
one review note or finding never stands for another case.

Omitting the common-time field preserves the original grouping and output.
The common time and captured body are caller assertions, not authenticated
freshness, actual transport or evidence applicability. This reduces repeated
snapshot/worksheet representation, not necessarily physical source reads
versus a competent existing cache. No external action or authority.

### Exact punctuated numeric intervals (diagnostic only)

A source-bound, independently mapped, standalone reviewed line can express a nonnegative ordered interval using an en dash (`5–7` or `5 – 7`, optionally `range`) or an ASCII hyphen explicitly introduced by `range` (`range 5-7`). The unit, denominator and period must match the existing exact basis suffix; both original endpoints and the original quote remain intact. Bare ASCII hyphens, signed punctuated endpoints, reversed/degenerate intervals, clipped or qualified lines (including directly wrapped qualified range headings), stale or conflicting mappings, and mixed basis remain held. The same conservative closed-envelope comparison and native priority dispatch rules as `between` apply; this is conditional triage, never scalar imputation, actual settlement, payment proof, or authority to act.

### Bounded coordinated query-group exchange (opt-in)

Where the query budget is fixed and the caller elects `BOUNDED_PRIORITY_EXCHANGE_COMPLETE_TASK_COVERAGE`, the existing refined literal-group planner runs first. On a large-set heuristic fallback, a separate maximum 4096 candidate evaluations considers equal-size one- and two-group exchanges, accepting only strictly improved lexicographic complete-task/coverage scores. Exact-small plans use the original exact selection. All unresolved or newly deferred associations remain in the same scope-bound plan; same query budget, no new literal grouping, no authority. The new `exchange_refinement` describes the final pass and is locally optimal in its stated one/two-exchange neighborhood only after a full unsuccessful scan; `initial_single_swap_refinement` describes the seed, not the final plan. Capacity stops and global non-optimality remain explicit. This opt-in trades modest deterministic CPU for better priority coverage; lower-priority or raw association count can fall. Existing policies/receipts, lead routing and actual evidence gates are unchanged. Fixture coverage is transport allocation, not source relevance, research-time reduction or commercial superiority.

### Bounded coordinated source-page exchange (separate lead opt-in)

Select `lead_policy=BOUNDED_PRIORITY_EXCHANGE_COMPLETE_TASK_COVERAGE` independently of the query policy to refine supplied or returned public leads. Standalone exact search receipt routing: `route_exchange_complete_coverage` / CLI `route_leads_exchange_complete_coverage`. The old refined first-cover URL allocation is the seed. On heuristic fallback, consider representative URL add/drop, one-for-one, two-for-two, two-for-one and one-for-two moves under a separate 4096 candidate cap (including infeasible candidates). Overlapping URL association unions are rebuilt every time; original unique URL and fresh-read limits, retained-cache identity, exact source gates, max linked alternatives, tie-breaking by cash-free read count and unique URL count, and all unresolved/unsafe links remain intact. The `initial_add_drop_swap_refinement` describes only the seed and final `exchange_refinement` names the exact checked neighborhood. A complete failed scan proves only local optimality among the representative URL candidates; capacity holds do not prove optimality. Small exact selection stays the same. Priority gains can trade lower-tier coverage or extra fresh reads within the caller's budget; this is source transport scheduling, not evidence relevance or independent outcomes. No real-source or commercial superiority claim from fixture evaluations.

### History-bound residual fresh exchange (separate opt-in)

For a scoped fresh round with retained evidence, choose `query_policy=lead_policy=BOUNDED_PRIORITY_RESIDUAL_EXCHANGE_COMPLETE_TASK_COVERAGE`, or `fresh_allocation_policy=BOUNDED_PRIORITY_RESIDUAL_EXCHANGE_COMPLETE_TASK_COVERAGE` in query-progress entrypoints. The exact original residual history, admitted active association credits, explicit holds, original receipt replay, changed/expired context rules and fresh/unique budgets are the same as the existing residual policy; they must be reconstructed from the supplied waves before any new transport. Both query and returned-lead allocation can use their bounded coordinated exchanges over remaining named associations. Exact-small paths stay exact; old residual policy retains its original receipt. Mixing the two residual policy identities, standalone history-free planning, altered credit claims or applying ordinary anchor review to a residual plan is rejected. Standalone residual search/route still requires exact prior waves. For already-returned leads, separately choose `allocation_policy=BOUNDED_PRIORITY_RESIDUAL_EXCHANGE_COMPLETE_TASK_COVERAGE` in single/multi prior-lead continuation, or `continuation_allocation_policy` with that same value in query-progress. This applies the bounded coordinated source-page exchange only after original receipt, exact current history, retained context, explicit holds, failure/review barriers and read budgets have been checked. It introduces zero searches; bind the exact returned manifest and options before any fresh source reads. Retry rotation uses the same bounded exchange and retains its unchanged coverage, reuse, and failure-count guards. Legacy and original residual continuation receipts stay unchanged; fresh-query allocation remains a separate explicit option. No new review credit, source authority or actual commercial outcome is inferred from a transport selection.
