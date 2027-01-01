#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
a="${1:-app}/server"
node content-replay.cjs "$a/services/cash/opportunities.ts" "$a/repos/cashAuthority.ts" "$a/services/cash/authority.ts" "$a/repos/cashMode.ts" "$a/services/planning/contactAdmission.ts" "$a/repos/register.ts" "$a/services/planning/sessionPlanning.ts" "$a/services/scenario/model.ts" "$a/repos/cashLedger.ts" "$a/services/cash/money.ts" "$a/services/goals/spending.ts" "$a/domain/sessionPlanning.ts"
