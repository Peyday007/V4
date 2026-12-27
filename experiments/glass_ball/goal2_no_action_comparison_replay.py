"""Paired current whole-plan no-new-commitment comparator. Pinned actual
ledgers/aggregate negative controls; historical E-2 archive illustrative only;
funding, review, positive economic cases controlled, never real cash."""
import argparse,copy,hashlib,json,subprocess,sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS,blob

PARENT={'plan_integration.py':'dfd0b274770f8ff3b18e46eeb3dd81783986488f',
        'whole_plan_review.py':'1d33cb81c5c8bdc697046e2327eb7b37dee17cbc',
        'whole_plan_originals.py':'4e84939e6eba7537ef88183a81873a2363818e47'}
ARCHIVE_SHA='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'

def worker(src,archive,ledgers):
    sys.path.insert(0,str(src.resolve()))
    from test_whole_plan_response import ready
    from test_whole_plan_recovery import case,ACTUAL_AGGREGATE
    from test_whole_held_comparison import comparison,make_claim
    from test_objective_funding import funded
    from test_peak_funding import peaked
    from test_plan_integration import invoke as plain
    import planning,plan_integration as p
    def sha(raw):return hashlib.sha256(raw).hexdigest()
    def row(o,q=None):
        i=o['gb2_integration'];m=i['whole_plan_challenge_manifest']
        sibling=dict(o,gb2_integration={k:v for k,v in i.items() if k!='whole_plan_challenge_manifest'})
        assert i['selected_plan'] is None and not o['execution_authorized']
        b=m.get('no_action_comparison')
        if q is not None and b is not None:assert q['no_action_comparison']==b
        return dict(result_sha256=p.fingerprint(o),sibling_sha256=p.fingerprint(sibling),
            prior_manifest_fields_sha256=p.fingerprint({k:v for k,v in m.items() if k not in ('fingerprint','no_action_comparison')}),
            manifest_fingerprint=m['fingerprint'],request_fingerprint=q and q['fingerprint'],
            status=m['status'],qualified=i['authenticated_qualified_count'],comparator=b,
            selected_plan=None,execution_authorized=False)
    f,run,m,o,q=ready()
    controlled={'ready':row(o,q)}
    agg,man=case(f,ACTUAL_AGGREGATE,all_receipts=True);out=agg(man,whole_request=True)
    assert out['whole_review_request'] is None
    controlled['actual_aggregate']=row(out['current_result'])
    actual=[]
    for path in ledgers:
        h=sha(path.read_bytes());assert h==PINS[path.name]
        unbound=plain(path)
        # Unbound no-proposals output has no whole manifest; exact full hash.
        bound=run(m,path,whole_request=True);i=bound['current_result']['gb2_integration']
        assert i['authenticated_qualified_count']==0 and bound['whole_review_request'] is None
        actual.append(dict(ledger_sha256=h,unbound_sha256=p.fingerprint(unbound),bound=row(bound['current_result'])))
    raw=archive.read_bytes();assert sha(raw)==ARCHIVE_SHA
    f,run,m,work,wr,o,q,doc,contract=comparison(raw)
    response,claim,rec=make_claim(f,run,m,work,wr,o,q)
    env=run(m,alternatives=[work],work_recovery=wr,whole_ref=q['fingerprint']+':44',
            whole_response=response,whole_originals=rec)
    b=env['whole_review_original_binding'];h=b['protected_lineage_request']
    assert b['all_original_bytes_match'] and not h['execution_authorized']
    mixed=row(o,q);mixed.update(unresolved_findings=sum(c['finding']=='UNRESOLVED' for a in h['alternatives'] for c in a['challenges']),
                              original_count=len(h['originals']),handoff_comparison_sha256=h['no_action_comparison_sha256'])
    controlled['mixed_held_illustrative_archive']=mixed
    g1=peaked(funded(),ceiling=40,existing=10)
    g2=funded(cash_basis=planning.NET_CASH_BASIS);g2['objective_funding_basis'].pop('other_unavailable_cash_excluding_goal_held_unpaid')
    for label,g in [('gross_with_prior_commitments',g1),('net_deployable_with_prior_commitments',g2)]:
        c=planning.structural_guidance(g,None,{},lambda *a:False)['objective_contract']
        b=p.no_action_comparison(g,c) if hasattr(p,'no_action_comparison') else None
        controlled[label]=dict(objective_contract_sha256=p.fingerprint(c),comparator=b)
    return dict(cases=controlled,actual=actual,actual_aggregate_sha256=sha(ACTUAL_AGGREGATE),archive_sha256=ARCHIVE_SHA)

def main(parent,archive,ledgers):
    here=Path(__file__).resolve().parent;assert all(blob(parent/k)==v for k,v in PARENT.items())
    def run(src):return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    assert before['actual']==after['actual']
    for label in ('ready','mixed_held_illustrative_archive'):
        a=after['cases'][label];b=before['cases'][label]
        assert a['sibling_sha256']==b['sibling_sha256'] and a['prior_manifest_fields_sha256']==b['prior_manifest_fields_sha256']
        assert a['manifest_fingerprint']!=b['manifest_fingerprint'] and a['request_fingerprint']!=b['request_fingerprint']
        assert b['comparator'] is None and a['comparator']['remaining_incremental_target_gap']==a['comparator']['remaining_incremental_target']
    a=after['cases']['mixed_held_illustrative_archive'];b=before['cases']['mixed_held_illustrative_archive']
    assert a['unresolved_findings']==b['unresolved_findings'] and a['original_count']==b['original_count']
    assert a['handoff_comparison_sha256']!=b['handoff_comparison_sha256']
    assert before['cases']['actual_aggregate']==after['cases']['actual_aggregate']
    for label in ('gross_with_prior_commitments','net_deployable_with_prior_commitments'):
        a=after['cases'][label];b=before['cases'][label]
        assert a['objective_contract_sha256']==b['objective_contract_sha256'] and b['comparator'] is None
        assert a['comparator']['prior_goal_held_unpaid_snapshot']=='30' and not a['comparator']['prior_commitment_release_assumed']
    return dict(protocol='goal2_no_action_comparison_replay_v1',classification=__doc__,parent=PARENT,
                source={k:blob(here/k) for k in PARENT},paired_cases=8,before=before,after=after)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('parent',type=Path)
    p.add_argument('archive',type=Path);p.add_argument('ledgers',nargs=3,type=Path);a=p.parse_args()
    print(json.dumps(worker(a.parent,a.archive,a.ledgers) if a.worker else main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
