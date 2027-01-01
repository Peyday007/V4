# G2-154 archived forecast native collection gate (isolated, read-only source)

Observation 2027-01-01 05:55:01–05:55:05 UTC. G2 owned head f0452fd01df5c948d94fe19bea05abdf8b8fd6e8; current G3 a3e450c91bc369bb50f43f132b9d33b5bfeb6fe4 (checkpoint only change). Disposable copy from g2-153-combined-owned/app. All 12 applicable source/fixture Git blob pins matched the G2-153 receiving sequence; remaining archived test was absent, then restored from exact G2-54 patch using `git apply --include=tests/revisionPaymentTerms.test.ts ../../g2-152-semantic-readonly/g2-54.patch`; resulting Git blob 787420be4cfebcd2a470f8b03108d8a8f98a74a3. No source changes or producer actions.

Command from the disposable app directory:
```sh
NODE_ENV=test BRAIN_DATA_DIR="$PWD/../data" BRAIN_DB_PATH="$PWD/../data/test.db" BRAIN_REASONING_THREADS=0 timeout 40 ./node_modules/.bin/vitest run tests/revisionPaymentTerms.test.ts --maxWorkers=1 --minWorkers=1 --no-cache
```

Vitest 2.1.9: exit 1, one failed collection suite, zero tests collected, 1.40s. First unresolved import `server/services/cheap/modelBench.ts` from `server/services/operator/decisions.ts` (local blob 799d924afee527cfeadb1189aade91aee5b61ea3; absent exact native modelBench Git blob b107cd6579699785d38733e2c01af24b66b887c1 at G3 head). Data directory remained empty. No model/DB external effects, no private records, no hydration of unrelated cheap/operator graph, no branch edits. This is a collection failure in a known incomplete native projection, not failed forecast assertions or a new G2 economic defect. Existing pure-source 40/40 historical fixture replay remains valid. Full trusted exact native checkout remains the decisive prerequisite per #8272578435; run the archived native test and the existing sessionPlanningPath native test on the complete composed source with isolated test DB, then independently review. Log `native.log` SHA256 c2fe9e6981f6d111925f8066de0294731cad20226fc0ad7e745afdbdec02d7dc.
