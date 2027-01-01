#!/usr/bin/env bash
set -euo pipefail
c="${1:-app/server/services/planning/contactAdmission.ts}"
node admission-substitution-replay.cjs app/server/services/cash/opportunities.ts app/server/repos/cashAuthority.ts app/server/services/cash/authority.ts app/server/repos/cashMode.ts "$c" app/server/repos/register.ts app/server/services/planning/sessionPlanning.ts app/server/services/scenario/model.ts app/server/repos/cashLedger.ts app/server/services/cash/money.ts app/server/services/goals/spending.ts app/server/domain/sessionPlanning.ts
