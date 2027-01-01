# G2-150 exact late PLANNING_FINAL row identity — native SQLite receiving verification

Observed 2027-01-01 01:54:49 UTC (2026-12-31 Eastern), independently replayed in the exclusive local read-only receiving directory. No remote writes, permission changes, protected integration, live actions, or market acceptance. G3 handoff V4 #2 comment 8269905676 and supervisor V4 #2 comment 8270186093. G2 starting head e3695dd1dbe07df3ebd0bba4529c739856f0dcd6, checkpoint ed511348b10d7ba983b2fc6801940587638310df; starting session ffbbca59b49f79881af9263d6fdeae214c7800fd and corrected 50a365779896f4d1624f47f17c6011781b4ae27b. Contact 22c4c68608ffe993df7bf744b6cecd4b9ba37ef1, register 447a9410eacee010b442f561dcd49dcd017a86f6, G2 domain a50361172ec98f96eb34baa1b679b6e0f5a5749e unchanged. Selective late-event patch only, preserving .map(checkedEvent) and original G2 stronger review comparators. Actual exact patch equals root copy bdb0a0f..., no source overwrite outside receiving projection.

## Result

Red exit 1 **272/304** → green exit 0 **304/304**, 46 cases, 32 late failures corrected. Eight each state/post-bind/contact/spend. Conditional and qualifying plans: native recordWorkstreamEvent append of changed reviewer or author role, valid new distinct FINAL or byte-identical payload with new FINAL row ID during awaited requiredProbabilityFor. Baseline missed replacement within the read. Capturing original FINAL event ID and comparing latest scoped row ID after awaited reads fails closed. Wrong-role imported FINAL remains held on subsequent read, valid and identical replacements remain current on subsequent refresh, stable control and a foreign-goal replacement with disjoint strategy and chain IDs do not create false holds. All deliberate copies produce their own native row and only one original binding, zero in-lock external effects. The scope is a change during the read; intentionally later separate content/writer-identity challenge not asserted by this receipt.

G2 native controlled cash/feedback/financing/qualification source from existing qualifying harness, including plan chain and revisionForecast/revisionEvaluation, with the G3 exact race injection/assertion cases adapted to G2. Actual native SQLite adapter, exact source slices for register writer/readers, planningState, finalizePlan, and negative contact/spend admission. Controlled plan, evidence, financial and role/authority inputs; this is not genuine actual approval, market acceptance, independent economic qualification. No claim of a new native PG run: preserve independent PG 0/24→24/24 supervisor receipt separately for this source hash. No full app claim.

## Reproduce

Copy existing exact G2-149 native app projection to before and after; independently apply exact-final-event.patch to after only (source hashes above). Prior captured native SQLite helper dependencies shared from before: adapter 0eb2f5c8b5046ad00292f41a6aa1e60afbca559e, driver 47342a8f9c7766ffd1f6a3012786ad6e9f59d867, transactions 800e86a0c15b95ca844703abbaadb55ca3b9959f, cashLock 756d0978fcc3f7a59e30ef331749f32af9b85d07, planReady 621ee5c1dfccc51828e659859adea1da2c5bc67b. Node v24.24.0. Red/green list all 12 explicit source hashes; only sessionPlanning.ts differs.

    ./run.sh before >red.json 2>red.err  # exit 1
    ./run.sh after >green.json 2>green.err # exit 0

SHA256:
- exact-final-event.patch bdb0a0f74d12ad17d688212ef0cacb72350771196cfc4b2b5cfcb53ffb865082
- late-final-replay.cjs 45ac910203b5fec110fcc3cdee65e53cb0cc7f7dbbf9108e57ff65b8353bab9c
- run.sh 84bbee6f51dc6c9bf08d068c6b4c7b79c59f10e2d40f274cb732a4157117c50a
- red.json f95cac3d98c95c8412624f915704f7cea1c77a9c80ecb5d00648f7c1f83dbef6
- green.json f6eb42aba0c3c68b03963caa3e11113e6a3501c96d4161a3a9e344ffcec1d3aa
