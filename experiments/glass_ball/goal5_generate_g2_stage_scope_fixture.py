"""Reproduce controlled G2 pending-review fixtures from exact pinned owner Python sources.
No actual ledger, verification, market, network, model or commercial actions.
"""
import ast
import hashlib
import json
import lzma
from pathlib import Path
from test_plan_integration import fixture, invoke
from test_structural import GOAL
from test_batch_cash import BatchCashTest
from test_fixed_batch_pilot import FixedBatchPilotTest
from test_objective_fit_packet import ObjectiveFitPacket


def owner_helpers(file, names, supplied):
    # Extract exact controlled helper definitions/constants only, avoiding
    # unrelated tests with optional authentic receipt/reviewer paths.
    tree=ast.parse(Path(file).read_text(),filename=file)
    nodes=[n for n in tree.body if (isinstance(n,ast.FunctionDef) and n.name in names)
           or (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets))]
    env=dict(supplied)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),file,'exec'),env)
    return env


def emit():
    state,_,base=fixture()
    fixed=FixedBatchPilotTest()
    acq=owner_helpers('test_acquisition_cash.py',{'SCOPE','terms'},{'fixture':fixture})
    recurring=owner_helpers('test_recurring_cash.py',{'SCOPE','proposal','goal'},
                            {'terms':acq['terms'],'GOAL':GOAL})
    payer=owner_helpers('test_payer_route.py',{'SCOPE','DIRECT','BORNE','ADVANCE','goal','proposal'}, {})
    _,_,scalar,scalar_goal=ObjectiveFitPacket().feasible()
    inputs=[('scalar_fit',scalar,scalar_goal),
            ('generic_joint_batch',BatchCashTest().terms(),fixed.goal()),
            ('partial_refund_and_payout_batch',fixed.terms(),fixed.goal()),
            ('fixed_joint_batch',fixed.terms(),fixed.goal()),
            ('recurring',recurring['proposal'](),recurring['goal']()),
            ('payer_direct',payer['proposal'](payer['DIRECT']),payer['goal']()),
            ('payer_advance',payer['proposal'](payer['ADVANCE']),payer['goal']())]
    inputs[2][1].pop('pilot_design_contract')
    cases=[]
    for name,terms,objective in inputs:
        terms.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        row=invoke(state,[terms],objective)['proposals'][0]
        b=row.get('gb2_binding',{})
        req=b.get('objective_fit_review_request') or b.get('source_to_local_translation_request')
        if req is None:
            print(name,'HOLD',b.get('status'),file=__import__('sys').stderr)
            continue
        checks=req['review_response_schema']['checks']
        desc=next(v for v in checks.values() if 'cohort_scope' in v)
        raw=json.dumps(req,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        cases.append({'label':name,'request':req,'exact_bytes_sha256':hashlib.sha256(raw).hexdigest()})
        print(name,req['protocol'],desc['cohort_scope']['model_mode'],len(checks),len(desc['cohort_scope']['stage_timing_terms']),file=__import__('sys').stderr)
    # All dependencies were fetched by exact owner commit and hash checked.
    pins={p.name:hashlib.sha1(('blob '+str(len(p.read_bytes()))+'\0').encode()+p.read_bytes()).hexdigest()
          for p in sorted(Path('.').glob('*.py')) if p.name!=Path(__file__).name}
    payload={'classification':'SYNTHETIC OWNER CODE REQUESTS ONLY; NO COMMERCIAL EVIDENCE',
             'owner_commit':'c36a680f864322910fa619e958b3feab2963e900',
             'source_blobs':pins,'cases':cases}
    return json.dumps(payload,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()


if __name__=='__main__':
    import sys
    raw=emit()
    Path(sys.argv[1]).write_bytes(lzma.compress(raw,preset=6))
    print('fixture bytes',len(raw),'SHA256',hashlib.sha256(raw).hexdigest())
