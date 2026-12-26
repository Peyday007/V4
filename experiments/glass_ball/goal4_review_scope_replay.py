"""Replay exact public review-field serializer on an actual failed request.

No private prepared page bodies exist here. This does not replay source-quote
validation, alter the historical response, qualify anyone, or authorize rent.
"""
import argparse
import ast
import hashlib
import importlib.util
import json
from pathlib import Path

KEYS = ('candidate','kind','phrase','decision_target','url','text_sha256')
FIELDS = ('buyer','transaction','question')

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load_module(path, name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def scope_serializer(path, module):
    """Execute exact field expressions from protected build_batches, not a clone."""
    t=ast.parse(path.read_text())
    fn=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='build_batches')
    items=[n.value for n in ast.walk(fn) if isinstance(n,ast.Assign) and
           any(isinstance(a,ast.Name) and a.id=='item' for a in n.targets)]
    assert len(items)==1 and isinstance(items[0],ast.Dict)
    fields={k.value:v for k,v in zip(items[0].keys,items[0].values) if isinstance(k,ast.Constant) and k.value in FIELDS}
    assert set(fields)==set(FIELDS)
    compiled=compile(ast.fix_missing_locations(ast.Expression(ast.Dict(keys=[ast.Constant(k) for k in FIELDS],
                  values=[fields[k] for k in FIELDS]))),str(path),'eval')
    return lambda frame,row:eval(compiled,vars(module),dict(frame=frame,row=row))

def replay(request_path,comment_path,focus_path,ledger_path,before_path,after_path):
    req=json.loads(request_path.read_text()); record=json.loads(comment_path.read_text())
    focus=json.loads(focus_path.read_text()); ledger=json.loads(ledger_path.read_text())
    before=load_module(before_path,'scope_before'); after=load_module(after_path,'scope_after')
    got=before.comment_response(record,req)
    assert got, 'actual review comment does not match request identity'
    body,identity=got
    assert focus['ledger_sha256']==sha(ledger_path)
    assert req['ledger_fingerprint']==focus['ledger_fingerprint']==before.fingerprint(ledger)
    assert len(req['batches'])==len(body['responses'])
    old=scope_serializer(before_path,before); new=scope_serializer(after_path,after)
    rows=[]; total=0; actual_ids=set(); positives=set()
    for batch,response in zip(req['batches'],body['responses']):
        decisions={r['id']:r for r in response['decisions']}
        assert len(decisions)==len(response['decisions'])==len(batch) and set(decisions)=={i['id'] for i in batch}
        for item in batch:
            if item['id'].startswith('control-'):continue
            total+=1
            assert item['id']==before.fingerprint([item[k] for k in KEYS])
            n=item['candidate']; actual_ids.add(n)
            entry=focus['focus'][n]; q=entry['question']
            assert (item['kind'],item['phrase'],item['decision_target'])==(q['kind'],q['phrase'],q['decision_target'])
            ds=ledger['investigations']['dossiers'].get(n,[])
            frame=(ds[-1].get('frame') if ds else None) or entry.get('research_frame') or {}
            row={'to_learn':q['to_learn']}
            a,b=old(frame,row),new(frame,row)
            expected={k:item[k] for k in FIELDS}
            assert a==expected, (n,a,expected)
            full=dict(buyer=before.flat(frame['customer']),transaction=before.flat(frame['job']),question=before.flat(q['to_learn']))
            assert b==full
            verdict=decisions[item['id']]['decision']
            if verdict!='INSUFFICIENT': positives.add(n)
            if a!=b:
                rows.append({'candidate':n,'question_sha256':item['id'],'original_decision':verdict,
                  'changed_fields':{k:{'old_chars':len(a[k]),'new_chars':len(b[k]),'old_sha256':before.digest(a[k]),'full_sha256':before.digest(b[k])}
                                    for k in FIELDS if a[k]!=b[k]},
                  'actual_scope_loss':True,'requires_fresh_review':True})
    return {'authority':'CAPTURED_PUBLIC_METADATA_REPLAY_ONLY_NOT_GATE_PASS_OR_QUALIFICATION',
      'run_id':req['context']['GITHUB_RUN_ID'],'request_sha256':sha(request_path),'ledger_sha256':sha(ledger_path),
      'ledger_fingerprint':req['ledger_fingerprint'],'focus_sha256':sha(focus_path),
      'comment_id':identity['id'],'comment_body_fingerprint':identity['body_fingerprint'],
      'before_source_sha256':sha(before_path),'after_source_sha256':sha(after_path),
      'manifest_candidates':len(focus['focus']),'actual_source_question_items':total,
      'actual_candidates':len(actual_ids),'actual_positive_proposal_candidates_not_ready':len(positives),
      'unchanged_export_scope_items':total-len(rows),'corrected_scope_items':len(rows),
      'actual_changed_positive_proposals':sum(r['original_decision']!='INSUFFICIENT' for r in rows),
      'protected_gate_pass':False,'new_qualified_candidates':0,'changes':rows}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('request','comment','focus','ledger','before','after'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args(); print(json.dumps(replay(a.request,a.comment,a.focus,a.ledger,a.before,a.after),indent=2))
