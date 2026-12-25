"""Replay captured delta merges, not a model call or qualification."""
import copy, hashlib, importlib.util, json, sys
from collections import Counter
from pathlib import Path
D=Path(__file__).parent
BASE=Path(sys.argv[1]) if len(sys.argv)>1 else D/'investigation-before-support-row.py'
NEW=Path(sys.argv[2]) if len(sys.argv)>2 else D/'replay/experiments/glass_ball/investigation.py'
CALLS=Path(sys.argv[3]) if len(sys.argv)>3 else Path('/workspace/scratch/a7b973be068c/g4-51836815409/receipts/calls.jsonl')
sys.path.insert(0,str(NEW.parent))
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
old,new=load('old',BASE),load('new',NEW)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(d):return hashlib.sha256(json.dumps(d,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def outcome(mod,p,d):
    try:return ('merged',mod.apply_model_patch(p,d))
    except (ValueError,TypeError,KeyError,AttributeError) as e:return ('refused',str(e))
audit=[]; before_counts=Counter(); after_counts=Counter(); preserved=0; all_rows=[]
calls=[json.loads(l) for l in CALLS.open()]
for n,row in enumerate(calls,1):
    q=row['input']
    if 'previous_model' not in q:continue
    p=q['previous_model']; d=json.loads(row['content']); original=copy.deepcopy((p,d))
    a=outcome(old,p,d); b=outcome(new,p,d)
    before_counts[a[0]]+=1; after_counts[b[0]]+=1
    assert (p,d)==original
    all_rows.append({'call':n,'before':a[0],'after':b[0],'identical':a==b})
    if a==b:
        preserved+=1
        assert old.rejected_support_diagnostic(d)==new.rejected_support_diagnostic(d)
        continue
    assert n in (77,159) and a[0]=='merged' and b[0]=='refused'
    gate='acquisition' if n==77 else 'cash_timing'
    diag=new.rejected_support_diagnostic(d)
    assert diag['rejected_delta']==d and diag['rejected_delta_sha256']==digest(d)
    assert diag['invalid_support_rows']==[gate] and diag['invalid_support_keys']==[]
    evidence={f['id']:f for k in ('new_findings','retained_cited_findings','other_retained_evidence') for f in q.get(k,[]) if isinstance(f,dict) and 'id' in f}
    previous_row=p.get('support',{}).get(gate)
    attempted_row=d['support_updates'][gate]
    merged_row=a[1]['support'][gate]
    assert all(i in evidence for i in attempted_row)
    assert new.support_of(p,list(evidence.values()))[gate]=={'established':False,'finding_ids':[],'reads':''}
    assert old.support_of(a[1],list(evidence.values()))[gate]=={'established':False,'finding_ids':[],'reads':''}
    assert not set(attempted_row) & new.cited_findings(a[1])
    followup=None
    if n==159:
        later=calls[165]['input']
        assert later['business']==q['business'] and later['previous_model']['support'][gate]==attempted_row
        followup={'call':166,'inherited_invalid_row':later['previous_model']['support'][gate],
                  'validation_error':later['validation_error']}
    audit.append({'call':n,'candidate':q['business']['business'],'gate':gate,'prior_raw_row':previous_row,'old_merged_raw_row':merged_row,
                  'prior_gate_established':False,'old_merged_gate_established':False,'new_outcome':'refused','new_error':b[1],
                  'prior_model_hash':digest(p),'rejected_delta_hash':diag['rejected_delta_sha256'],
                  'exact_prior_and_rejected_context_preserved':True,'all_original_finding_rows_unchanged':True,
                  'actual_source_quotes':[evidence[i] for i in sorted(set(previous_row or [])|set(attempted_row))],
                  'followup_inherited':followup})
assert len(all_rows)==87 and preserved==85 and [a['call'] for a in audit]==[77,159]
assert before_counts=={'merged':81,'refused':6} and after_counts=={'merged':79,'refused':8}
print(json.dumps({'authority':'CAPTURED_PATCH_REPLAY_NO_EVIDENCE_ADMISSION_NO_NEW_MODELS','expected_base_commit':'c990ed2b16c3a8dff4b39230c7218da1e82f1506','base_sha256':sha(BASE),'projection_sha256':sha(NEW),'calls_sha256':sha(CALLS),'paired_cases':len(all_rows),'unchanged':preserved,'before':before_counts,'after':after_counts,'changed_cases':audit,'all_patch_outcomes':all_rows,'new_model_calls':0,'new_qualified_candidates':0},indent=2,sort_keys=True))
