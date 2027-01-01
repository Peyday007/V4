# G2-153 exact receiving composition guard (local evidence)

Prior #2 joint receipt 8272863210 requires retention of the v3 same-day-reserve policy. G2-152 checkpoint 7e37f492fe7fa0916202cdfb047244d420361079 and G3 8f08d8a4616ca52c3890534f93bcd0573c60c46f were the starting pins. G2-152 restored native `paymentTiming.ts` from prior G2-54 then G2-118, but left out G2-54's companion `revisionForecast.ts`. This is a demonstrated omission in composition, not a proposal for new policy.

`receiving-sequence.json` pins the prior archived patch hashes, strict ordered before/after Git blob hashes, test source and controlled replay evidence. On a receiving tree, validate the input hashes and apply only the included path from the original archived patch. Do not apply an entire historical patch across later work. G2-152 already contains the final paymentTiming blob (1c9afd060135f0d0a3387f2166af5d74180dee6e), so the immediate correction is simply the forecast file, and restoring the archived test separately:

```sh
# From the exact isolated projected G2 tree; set ROOT to this scratch directory.
ARCHIVE="$ROOT/g2-152-semantic-readonly/g2-54.patch"
git apply --check --include=server/services/planning/revisionForecast.ts "$ARCHIVE"
git apply --include=server/services/planning/revisionForecast.ts "$ARCHIVE"
# If missing, restore the unchanged archived test, after confirming it doesn't already exist.
git apply --check --include=tests/revisionPaymentTerms.test.ts "$ARCHIVE"
git apply --include=tests/revisionPaymentTerms.test.ts "$ARCHIVE"
```

Forecast before 561db8162edf2c39edf3221fe98836becd446ddb -> e0c951fa171c38f0a4f8f0b59f20bc943ce3cc01. Exact reverse/reapply verified. Historical archive test 787420be4cfebcd2a470f8b03108d8a8f98a74a3 with existing fixture 6a78217b6e61bf451115ac7ce8eb92fdfd6956b0: transpiled unchanged into local assertion harness using exact pure native functions, 7/40 assertions pass before, 40/40 pass after; observed invalid variants are controlled. In addition to timing and explicit settlement, forecast must fail closed for unsupported prepayment/1-cent overadvance/net14/competitive-award. The archived chronology-linked boundary was already passing before. No invented real receipts.

Existing same-day v3 controlled evidence retained 7/7 (byte-identical original log), receipt chronology 9/9. Domain/model/session/forecast v3 guard inputs preserved (domain, model and session exact blob pins in JSON); new policy string unnecessary absent evidence of adoption. The final owner receiving tree must consume the ordered composition and if there are any stored grants from an earlier v3 target, explicitly revalidate rather than infer that the policy label certifies corrected source. Full native Vitest/Postgres and current qualified input/independent review/protected adoption remain required; this is local source composition evidence only. No remote writes, external effects, or private records.
