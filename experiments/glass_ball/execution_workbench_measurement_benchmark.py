"""Three warmed CPU-only synthetic execution fixtures with competent references.

Each reference and alternative implements a specific same-input contract with
separately specified expected outputs. The fixtures are local work, not real
provider/customer operations. Measured timing includes per-call parsing and
validation, not setup, source research, human work or external transport.
"""
import csv
from datetime import date,datetime
from decimal import Decimal
from io import StringIO
import json
import re
from time import perf_counter_ns,process_time_ns

from execution_workbench_measurement import prepare_local_fixture,compare_local_fixture
from execution_intelligence import NOT_AUTHORIZED


def decimal_reference(x):
    value,quantity=x["amount"],x["quantity"]
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}",value) or type(quantity) is not int or quantity<0:
        return {"status":"HOLD_INVALID"}
    return {"status":"VALIDATED","cents":int(Decimal(value)*100*quantity)}


def cents_variant(x):
    value,quantity=x["amount"],x["quantity"]
    if not isinstance(value,str) or type(quantity) is not int or quantity<0:
        return {"status":"HOLD_INVALID"}
    whole,sep,fraction=value.partition(".")
    if not sep or not value.isascii() or not whole.isdigit() or len(fraction)!=2 or not fraction.isdigit():
        return {"status":"HOLD_INVALID"}
    return {"status":"VALIDATED","cents":(int(whole)*100+int(fraction))*quantity}


def strptime_reference(x):
    value=x["day"]
    try:
        day=datetime.strptime(value,"%Y-%m-%d").date()
    except (TypeError,ValueError):
        return {"status":"HOLD_INVALID"}
    if day.isoformat()!=value:return {"status":"HOLD_INVALID"}
    return {"status":"VALIDATED","in_window":date(2027,1,1)<=day<=date(2027,1,31)}


def iso_variant(x):
    value=x["day"]
    try:day=date.fromisoformat(value)
    except (ValueError,TypeError):return {"status":"HOLD_INVALID"}
    if day.isoformat()!=value:return {"status":"HOLD_INVALID"}
    return {"status":"VALIDATED","in_window":date(2027,1,1)<=day<=date(2027,1,31)}


HEADER=["eligible","opt_out","record_id"]

def dictreader_reference(x):
    reader=csv.DictReader(StringIO(x["csv"]))
    rows=list(reader)
    if reader.fieldnames!=HEADER or len(rows)!=1:return {"status":"HOLD_INVALID"}
    r=rows[0]
    if set(r)!=set(HEADER) or r["eligible"] not in ("Y","N") or r["opt_out"] not in ("Y","N") or not r["record_id"]:
        return {"status":"HOLD_INVALID"}
    return {"status":"VALIDATED","record_id":r["record_id"],"eligible_unsuppressed":r["eligible"]=="Y" and r["opt_out"]=="N"}


def rowreader_variant(x):
    rows=list(csv.reader(StringIO(x["csv"])))
    if len(rows)!=2 or rows[0]!=HEADER or len(rows[1])!=3:return {"status":"HOLD_INVALID"}
    eligible,opt_out,record_id=rows[1]
    if eligible not in ("Y","N") or opt_out not in ("Y","N") or not record_id:return {"status":"HOLD_INVALID"}
    return {"status":"VALIDATED","record_id":record_id,"eligible_unsuppressed":eligible=="Y" and opt_out=="N"}


HOLD={"status":"HOLD_INVALID"}
# Independently specified expected outputs, not produced by either adapter.
CASES=(
    ("Fixture reconciliation","Exact integer line total","Decimal arithmetic","Fixed cents parsing",decimal_reference,cents_variant,(
        ({"amount":"12.50","quantity":3},{"status":"VALIDATED","cents":3750}),
        ({"amount":"0.01","quantity":7},{"status":"VALIDATED","cents":7}),
        ({"amount":"19.99","quantity":0},{"status":"VALIDATED","cents":0}),
        ({"amount":"100.00","quantity":12},{"status":"VALIDATED","cents":120000}),
        ({"amount":"1.2","quantity":1},HOLD),({"amount":"-1.25","quantity":2},HOLD),
        ({"amount":"1.05","quantity":-1},HOLD),({"amount":"0.00","quantity":1},{"status":"VALIDATED","cents":0}),
    )),
    ("Fixture appointment eligibility","Canonical date within fixture range","Standard formatted date parsing","Canonical ISO parsing",strptime_reference,iso_variant,(
        ({"day":"2027-01-01"},{"status":"VALIDATED","in_window":True}),
        ({"day":"2027-01-31"},{"status":"VALIDATED","in_window":True}),
        ({"day":"2027-02-01"},{"status":"VALIDATED","in_window":False}),
        ({"day":"2026-12-31"},{"status":"VALIDATED","in_window":False}),
        ({"day":"2027-02-30"},HOLD),({"day":"20270101"},HOLD),({"day":"2027-1-1"},HOLD),
        ({"day":"2027-01-15"},{"status":"VALIDATED","in_window":True}),
    )),
    ("Fixture suppression validation","Read-only eligibility classification","Standard dictionary CSV parser","Standard indexed CSV parser",dictreader_reference,rowreader_variant,(
        ({"csv":"eligible,opt_out,record_id\nY,N,r1\n"},{"status":"VALIDATED","record_id":"r1","eligible_unsuppressed":True}),
        ({"csv":"eligible,opt_out,record_id\nY,Y,r2\n"},{"status":"VALIDATED","record_id":"r2","eligible_unsuppressed":False}),
        ({"csv":"eligible,opt_out,record_id\nN,N,r3\n"},{"status":"VALIDATED","record_id":"r3","eligible_unsuppressed":False}),
        ({"csv":"eligible,opt_out,record_id\nN,Y,r4\n"},{"status":"VALIDATED","record_id":"r4","eligible_unsuppressed":False}),
        ({"csv":"eligible,opt_out,record_id\nY,N,\"fixture,5\"\n"},{"status":"VALIDATED","record_id":"fixture,5","eligible_unsuppressed":True}),
        ({"csv":"eligible,opt_out,record_id\nY,?,r6\n"},HOLD),
        ({"csv":"eligible,opt_out,record_id\nY,N\n"},HOLD),
        ({"csv":"eligible,opt_out,record_id\nY,N,r8,extra\n"},HOLD),
    )),
)


def evaluate(repeats=5,copies=8):
    if type(copies) is not int or not 1<=copies<=32:raise ValueError("bounded fixture copies")
    cases=[]
    for business,action,ref_id,var_id,reference,variant,examples in CASES:
        req=dict(origin="FIXTURE",scope=dict(plan_id=business,business=business,buyer="Synthetic assigned units",
            offer="Synthetic local output",geography="Fixture only",channel="None",fulfillment="None",payment="None",
            objective="Exact local fixture output and timing comparison, no market claim"),
            as_of="2026-12-25T17:00:00Z",focus={},findings=[])
        p=dict(name=action,eligible_unit="One preassigned synthetic record",effect_identity="No external effect",
            additional_gates=[],required_output="Exact predeclared synthetic output",workload=f"{len(examples)*copies} labeled units, {repeats} repeats",
            jurisdiction="Fixture only",data_scope="Synthetic fields only",quality_basis="Exact expected output per eligible attempt",
            latency_basis="Warmed local wall and process CPU nanoseconds per all eligible attempts",
            cost_basis="No external spending measured",recovery_requirement="No actual effect; hold invalid input")
        impls=[dict(name="Reference",kind="LOCAL",identity=ref_id),dict(name="Variant",kind="LOCAL",identity=var_id)]
        units=[dict(unit_id=f"u{i}-{j}",input=value,expected_output=expected)
               for j in range(copies) for i,(value,expected) in enumerate(examples)]
        f=dict(label=business,baseline="Reference",paths=["Reference","Variant"],units=units,trials=repeats)
        d=prepare_local_fixture(req,p,impls,f); rows=[]
        adapters={"Reference":reference,"Variant":variant}
        # Warm both with first supplied input; measure all subsequent
        # preassigned trials in alternating arm order. No setup/transport.
        for adapter in adapters.values():adapter(units[0]["input"])
        for trial in range(repeats):
            names=f["paths"] if trial%2==0 else list(reversed(f["paths"]))
            for name in names:
                run=adapters[name]
                for unit in d["units"]:
                    cpu0=process_time_ns();wall0=perf_counter_ns()
                    try:output=run(unit["input"]);status="COMPLETED"
                    except (ValueError,TypeError,KeyError,ArithmeticError):output=None;status="ERROR"
                    wall=perf_counter_ns()-wall0;cpu=process_time_ns()-cpu0
                    rows.append(dict(design_fingerprint=d["design_fingerprint"],implementation=name,trial=trial,
                        unit_id=unit["unit_id"],input_fingerprint=unit["input_fingerprint"],status=status,
                        output=output,wall_ns=wall,cpu_ns=cpu))
        result=compare_local_fixture(req,p,impls,f,d,rows)
        cases.append(dict(label=business,profile_fingerprint=d["profile_fingerprint"],design=d,records=rows,measurement=result))
    return dict(protocol="goal5_controlled_local_implementation_benchmark_v1",cases=cases,
                fixture_only=True,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
                limitation="Actual local warmed per-call timings for synthetic fixtures and separately coded competent reference programs; no human, end-to-end integration, independent real-world performance or cost measurements.")


if __name__=="__main__":
    print(json.dumps(evaluate(),indent=2,allow_nan=False))
