#!/usr/bin/env bash
set -euo pipefail
mode="$1"
cd "$(dirname "$0")"
node late-final-replay.cjs "$mode/server/services/cash/opportunities.ts" "$mode/server/repos/cashAuthority.ts" "$mode/server/services/cash/authority.ts" "$mode/server/repos/cashMode.ts" "$mode/server/services/planning/contactAdmission.ts" "$mode/server/repos/register.ts" "$mode/server/services/planning/sessionPlanning.ts" "$mode/server/services/scenario/model.ts" "$mode/server/repos/cashLedger.ts" "$mode/server/services/cash/money.ts" "$mode/server/services/goals/spending.ts" "$mode/server/domain/sessionPlanning.ts"
