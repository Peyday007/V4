# G2-110 — current-plan read cannot certify evidence that changed during policy checks

Exact parent `470783a745cbfc9e08e8aed132c77c08e0cfebc7`; proposed G2-109 sessionPlanning.ts Git blob `37fac203e6cfaff002e117730a19d11a37caaec1` -> `765b633acc31a546456cffe2493e92fa0f73f638`. Independent read-only audit found the read-side `planningState` checks evidence first, then awaits capability, governing intent, required-probability and refused-review reads. The same saved check/PASS/final can still appear current when evidence changes during those awaits. Source-described 2026-11-27 stale-plan acceptance incident and G2-108's exact historical retained negative payer/opening-context regression establish the materiality; new interleaving is controlled, not a new actual market outcome. G2-109 fixed the write-side finalizer, not subsequent reads. Three cases fail against its native extracted source; at the otherwise-current qualifying read boundary repeat the original exact basis comparison, fail closed on unreadable basis; preserve existing conditional experiments and historical records. The extra read applies only to otherwise-current qualifying finals and is not timed; no transaction atomicity or live proof. Reuse prior G2-108 model fingerprint proof rather than re-run it.

Replay `24/27 -> 27/27` (21 prior G2-109 controls plus 3 new reversals and 3 new controls). Original held source changes during probability/refused-review awaits; unreadable late source read; unchanged valid, already stale, nonqualifying experiment checks. Native extracted functions against controlled dependency adapters; no commercial qualification, native full typecheck or production claim. Independent read-only auditor confirmed exact causal path; no independent post-patch native acceptance yet.

Apply only the narrow insertion after G2-60/61 and G2-109. G6 proposed `planningState` signature/options, missing historical basis and final digest comparison (G2-93 `g6-overlap.patch`) are separately owned; preserve them. If G6 digest guard is composed first, adapt trailing context of insertion only at existing `const current_` boundary, no replacement of G6 source; do not duplicate G2-109 or G3 execution/contact/remedy ownership. Supervisor owns actual composition, release and PG consistency.

SHA256:
- patch `f5866a3b62be751539fc0435efd61853e4dcfc6851d7a07bdbb033d3433ea59a`
- replay `3cfcc8e936ccd19b3612afe374662208833b92e98d50251226f2f5fe767f71fa`
- red `80d3ea6289f76b91474f4c25c7ee526175ff8a2a140e289b34019b681f41fa3c`
- green `72d0b4c54d43c9c0a69872563a42b19888f28aaf9cd577d2e9ef03d4ee37d068`
- forward/reverse zero-fuzz `2b7247cb0de03a61d96ff9cf60e1a6b4ce4729605e847203b393b78e4bbe8f3d`

Next: after this checkpoint, verify remaining actual read-side late independent dissent/check replacement against the existing exact G2-60 bindings, without introducing another producer; use existing event store and controls only if reproduced. Real independently qualified GB2 and independent whole-plan acceptance remain prerequisites. No spend or side effects.
