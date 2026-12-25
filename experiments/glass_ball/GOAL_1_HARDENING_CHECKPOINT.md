# Goal 1 — consolidated decision integrity repair (2026-12-24)

Goal: consistently exceptional autonomous commercial discovery and judgment, not
passing unit tests or merely deploying a model. This is one isolated repair
wave, not achievement of the goal. No paid model call or rental was made.

## Actual evidence and prioritized repairs

- Exact base operating commit: 1910943a0dac599b04a521ae0e01a2f6cadfc7a5.
  Ledger unchanged: 435 research cycles, 336 research decisions, 140 candidate
  records, 106 candidate dossiers, latest 51 OPEN / 31 ABANDONED / 24 PARKED.
  Recomputed status: 0 independently qualified candidates and 0 current
  independent review packets. Do not count historical same-model review as
  independent qualification.
- Paid run 51680324762: replayed 123 actual patch responses and 254 actual
  source-reading prompts/responses. Incorporated precisely reviewed Goal 4
  patch-representation, payroll, automatic-cost de-duplication and source
  telemetry fixes from f03288aaad8043305fa049d8f66dae680af0cc31.
  Compared with Goal 4 pre-payroll implementation, 37 accepted calculations
  unchanged, 3 refusals reversed, 83 still refused. This does NOT validate the
  remaining refusals or establish commercial viability. Full source texts from
  that run's preflight were not retained. The lexical replay is advisory.
- Buyer identity: explicit incompatible buyer-price evidence can neither
  establish viability nor establish loss. A model-authored scope label isn't a
  quotation. A public award isn't a private buyer price. Scope comparison for
  the named buyer and every cost still requires independent semantic review.
- Demand: advertised prices, projected purchases, lead benchmarks and award
  commitments cannot establish realized demand. Award API now preserves a
  distinct attributable record per valid award ID; no joined misleading quote.
- Costs: normalize duplicate automatic overhead and payroll representation in
  code, retain refusal receipts, do not hide an unknown cost or treat an
  unsupported quantity as an established negative conclusion.
- Decision: produce initial price questions, missing cost and support
  questions from the current buyer and transaction, prioritize genuine
  decision pivots; no evidence is not the same as negative evidence.
  30 of 31 historical ABANDONED candidates were specifically flagged for
  bounded recheck (23 mismatched/unverified buyer price, 7 unsupported
  assumptions). They are NOT resurrected as qualified. No history rewritten.
  More candidates have a prepared research question (103 of 107 eligible CPU
  packets, 112 unique queries at measured checkpoint; original 10 of 33).
  This is planning coverage, not retrieved relevant evidence.
- Retrieval: distinguish read/extraction failure from no relevant evidence;
  at most one bounded retry for a recorded targeted transport/extraction
  failure; a successful read is NOT equivalent to a decisive question resolved.
  Record exact newly resolved targets and new finding IDs.
- Discovery: live investigation used the narrow guide-price proposal route.
  Reuse the existing outcome-selected discovery strategies once per sufficiently
  long research session (max two calls with bounded individual deadline).
  Candidates carry their complete transaction/falsifier term metadata; new
  hypotheses remain unverified. There is no claim of new live diversity yet.
- Independent review: CPU source preflight exports exact untrusted source
  packets, per-candidate question, URL and body hash. Lexical overlap is an
  advisory attention hint, not an admission gate. A protected coordinator
  must fetch a current, unedited comment by an allowlisted independently
  authenticated account; require exact packet fingerprint, exact quote, buyer
  question and judgment. Model-created identity, stale review, wrong candidate,
  altered text and mere transport counts cannot authorize a rental. Independent
  candidate qualification uses the same provenance boundary and existing
  review packet checks, not self-reporting. A positive review still does not
  establish objective fit or authorize execution.

## Verification

283 unit tests pass on the consolidated isolated tree (8 new explicit
Goal 1 integrity tests, plus Goal 4 regression tests). 123 exact historical
patch response replays and 254 captured reads completed, no model calls.
Read-only status remains NOT_PROVEN. No user approval/key required for this
isolated engineering work. All ledger/catalog/history files are unchanged.

## Mandatory next handoff (do not re-diagnose or buy GPU yet)

1. Operating branch owner: compare current head and adopt this reviewed repair
   without discarding concurrent work; do not replace protected references or
   duplicate the existing Claude session. Run the full suite once against the
   merged tree, and if exact source/ledger changed, recompute affected tests.
2. Protected V5 coordinator: existing paid workflow calls preflight with
   --min-prepared 6 and previously immediately rented. Updated CLI intentionally
   fails closed without authenticated review. It supports a separate CPU-only
   phase: use existing prior ledger, --fetch --transport-only --min-prepared 6
   --output prepared.json, retain the full exact bundle as an artifact, not just
   the count or a summary. No RunPod operations for this phase. Review actual
   candidate-specific question packets with the existing authorized independent
   reviewer. Configure GB2_APPROVED_REVIEWER_IDS, GB2_REVIEW_PRODUCER_ID and
   GB2_REVIEW_READ_TOKEN **only in the protected coordinator**, with actual
   independent principal and existing permitted credential path. No fabricated
   identities, no bypass, no new hosted GB2 inference. Review response schema:
   protocol=gb2_decision_preflight_review_v1, bundle_fingerprint from
   research_preflight.fingerprint(bundle), decisions each with candidate, kind,
   phrase, decision_target, url, text_sha256, exact quote, decision
   (ANSWERS_QUESTION|CONTRADICTS_ASSUMPTION|INSUFFICIENT), reason.
   Use --prepared-bundle prepared.json --review-comment-id <real id>
   --review-issue <real issue> --min-prepared 6 to verify the EXACT preserved
   bundle/ledger. Retain the reviewer receipt and verify count before any
   rental. This integration and real reviewer authentication are not yet
   demonstrated; don't pay until done. If available source packets fail semantic
   check, fix retrieval/queue in the CPU phase, not by spending model time.
3. Independently challenge actual candidate packets using existing authorized
   reviewer, then run runtime.py gb2 --status with --review-comment-id <id>
   (repeat for distinct authenticated reviews) and exact state/catalog. Do not
   infer independent qualification from arithmetic or a same-model challenge.
4. Once integration, no-spend bundle and independent reviewer admission are
   verified, seek/use existing explicit scoped rental authorization; do not
   consume new RunPod spend by this isolated handoff. Test real GB2 and held-out
   candidate cases, actual decision questions, source precision and repeated
   live cycles. Retain exact receipts, count independently qualified candidates,
   challenge false positives and false rejections, and confirm cleanup. Do not
   call Goal 1 exceptional until the actual outcome is sustained.

Known remaining risks: semantic text/market scope, actual source access,
real reviewer identity and protected workflow adapter, live model behavior,
market data freshness and independently verified commercial outcomes. The
offline proof cannot settle these. No five rounds of unchanged paid testing:
each future test must have a specified evidence gap and a material fix.
