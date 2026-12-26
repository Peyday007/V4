"""Opportunity-agnostic scoped automation rehearsal; never real integration.

The exact decision challenge binds competing implementations and evidence.
Mandatory gates and additional caller requirements are hypothetical, never
authenticated by a fixture label. Reuse the existing effect reducer rather
than another idempotency mechanism. All identities/effects are synthetic.
"""
import re
from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_text,_ids
from execution_workbench import _fields
from execution_workbench_decisions import challenge
from execution_dry_run import _reduce_fixture

MANDATORY=("plan","owner_action","operator_access","scope","current_terms","data_permission",
           "not_suppressed","integration_ready","safe_retry","no_prior_effect")
PROTOCOL="goal5_generic_automation_fixture_v1"

def prepare(request,waves,task_id,criteria,mappings,action):
    _fields(action,("name","eligible_unit","effect_identity","additional_gates"))
    declared={k:_text(action[k]) for k in ("name","eligible_unit","effect_identity")}
    extra=_ids(action["additional_gates"])
    if (len(extra)>32 or len(set(extra))!=len(extra) or set(extra)&set(MANDATORY)
        or any(not re.fullmatch("[a-z][a-z0-9_]{0,79}",x) for x in extra)):
        raise ValueError("unique bounded additional fixture gates required")
    declared["additional_gates"]=extra
    decision=challenge(request,waves,task_id,criteria,mappings)
    alternatives=[dict(id=_fingerprint({"scope":decision["scope_fingerprint"],"task":task_id,
                                        "action":declared,"alternative":a}),name=a,
                       context_cells=[c["cell_id"] for c in decision["cells"] if c["alternative"]==a])
                  for a in decision["alternatives"]]
    gates=[*MANDATORY,*extra]
    blueprint=dict(protocol="goal5_generic_automation_rehearsal_v1",decision_challenge=decision,
                   action=declared,alternatives=alternatives,required_gates=gates,
                   actual_gate_proof={g:"NOT_ESTABLISHED" for g in gates},
                   actual_status="HOLD_MISSING_ACTUAL_AUTHORITY_AND_EFFECT_PROOF",
                   comparison_requirements=["Matched complete preassigned eligible cohorts",
                     "All cleared cash, incurred costs, commitments, refunds, nondeliveries and no-sales",
                     "Human minutes, reliability, duplicate effects, compliance, customer outcomes and recovery",
                     "Independent G2/G3 actual permission, attribution and evidence review"],
                   source_context_authenticated=False,actual_comparison=None,best_proven=False,
                   execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(blueprint,blueprint_fingerprint=_fingerprint(blueprint))


def rehearse(request,waves,task_id,criteria,mappings,action,scenario):
    b=prepare(request,waves,task_id,criteria,mappings,action)
    return _reduce_fixture(b,scenario,gates_required=b["required_gates"],scenario_protocol=PROTOCOL,
                           trace_protocol="goal5_generic_automation_fixture_trace_v1",
                           cross_hold="CROSS_ALTERNATIVE_UNIT_REVIEW",allow_fixture_resolution=True)


def rehearse_persisted(path,request,waves,task_id,criteria,mappings,action,scenario,*,initialize=False):
    """Exact generic blueprint and separate local synthetic journal per scope."""
    from execution_dry_state import _persist_fixture
    b=prepare(request,waves,task_id,criteria,mappings,action)
    def reducer(blueprint,events,*,max_events):
        return _reduce_fixture(blueprint,events,gates_required=blueprint["required_gates"],
            scenario_protocol=PROTOCOL,trace_protocol="goal5_generic_automation_fixture_trace_v1",
            cross_hold="CROSS_ALTERNATIVE_UNIT_REVIEW",max_events=max_events,allow_fixture_resolution=True)
    return _persist_fixture(path,b,scenario,initialize=initialize,state_protocol="goal5_generic_fixture_state_v1",
        scenario_protocol=PROTOCOL,result_protocol="goal5_generic_persisted_fixture_trace_v1",reducer=reducer)
