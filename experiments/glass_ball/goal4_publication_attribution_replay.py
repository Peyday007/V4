"""Historical actual paid receipts + controlled publication replay of captured dossiers.
No source/model usage, no qualification or live speed claim. Observer receives the
exact serialized rows from the previous producer harness; never fabricate IDs.
"""
import argparse,copy,hashlib,importlib.util,json,zipfile
from pathlib import Path
from goal4_attempt_attribution import attribution
from goal4_ledger_publication_replay import main as replay,blob
from collections import Counter

def sha(raw):return hashlib.sha256(raw).hexdigest()
def digest(value):return sha(json.dumps(value,sort_keys=True,separators=(',',':')).encode())

def main(parent,archive,before,after,ledger):
    assert blob(parent.read_bytes())=='ce1c6366c239797bfa6703f6c8745b1c58508e73'
    assert blob(before.read_bytes())=='0d0561badc6851824ab1dfe16be18f56698b6150'
    assert blob(after.read_bytes())=='69b69134d09647f039744091535ac0f15aafb42f'
    spec=importlib.util.spec_from_file_location('old_attribution',parent)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    original=archive.read_bytes()
    assert sha(original)=='a85269d11072ee61163e0541fcf1527f5bea25d799c5f81db26520ba01486f20'
    with zipfile.ZipFile(archive) as z:
        raw_calls=z.read('calls.jsonl'); raw_pubs=z.read('investigations.json')
    assert sha(raw_calls)=='f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275'
    assert sha(raw_pubs)=='c0965b4014a6748a01b1b9fa3e95f6b70de792b5d0d69bf250b87f9a307983b2'
    calls=[json.loads(x) for x in raw_calls.splitlines()];pubs=json.loads(raw_pubs)
    before_report=old.attribution(calls)
    assert attribution(calls)==before_report
    actual=attribution(calls,pubs)
    p=actual.pop('publication_attribution')
    assert actual==before_report and p['supplied_publication_rows']==77
    assert p['legacy_publication_rows_without_intervals']==77 and p['legacy_model_attempt_rows_without_intervals']==542
    assert p['invalid_publication_rows']==p['invalid_model_attempt_rows']==0 and p['sessions']=={}
    raw={}
    prior=replay(before,after,ledger,observe=lambda ver,width,rows:raw.update({(ver,width):copy.deepcopy(rows)}))
    assert prior['input_sha256']=='7424295dc5f62c7606e71f67f3a66b25dea55aeb9ce740f931769969b91777a8'
    expected_result='6d95b9908f84911f6f7b876ebf16473d40352b0f3271bcccfed0a5e08f85d579'
    reports={}
    challenges=[]
    for key,capture in [(('old',1),'old_serial'),(('new',1),'new_serial'),(('new',2),'new_two_workers')]:
        rows=raw[key]
        report=attribution([],rows)['publication_attribution']
        assert prior[capture]['result_sha256']==expected_result and prior[capture]['queue_count']==0
        if capture=='old_serial':
            assert report['legacy_publication_rows_without_intervals']==2 and report['sessions']=={}
        else:
            assert len(report['sessions'])==1
            session=next(iter(report['sessions']))
            s=report['sessions'][session]
            intervals=prior[capture]['intervals']
            assert s['status']=='OBSERVED_PUBLICATION_INTERVALS' and s['valid_publications']==2
            assert s['ledger_persist_union_seconds']==round(sum(i['persist_ns'] for i in intervals)/1e9,9)
            assert s['worker_lock_wait_aggregate_seconds']==round(sum(i['append_lock_wait_ns']+i['lock_wait_ns'] for i in intervals)/1e9,9)
            assert s['observed_candidate_attempt_identities_without_valid_publication']==0
            assert s['publication_identities_without_candidate_attempt']==2
            assert s['ledger_model_request_overlap_seconds'] is None
            # Actual produced row mutations are controlled counterexamples.
            dup=copy.deepcopy(rows);dup.append(copy.deepcopy(rows[0]))
            broken=copy.deepcopy(rows);broken[0]['ledger_persist_finished_monotonic_ns']=broken[0]['ledger_persist_started_monotonic_ns']-1
            scope=copy.deepcopy(rows);scope[1]['dossier_trace_id']=scope[0]['dossier_trace_id']
            for label,bad in [('duplicate',dup),('negative_persist_interval',broken),('cross_candidate_dossier_alias',scope)]:
                denied=attribution([],bad)['publication_attribution']['sessions'][session]
                assert denied['status']=='INVALID_SESSION_PUBLICATION_ATTRIBUTION' and 'ledger_persist_union_seconds' not in denied
                challenges.append({'capture':capture,'mutation':label,'reasons':denied['reasons']})
        reports[capture]={'actual_serialized_row_digest':digest(rows),'report':report,
             'capture_result_sha256':prior[capture]['result_sha256'],
             'candidate_output_sha256':prior[capture]['output_sha256'],
             'independent_review_queue_count':prior[capture]['queue_count']}
    assert sha(archive.read_bytes())==sha(original)
    return {'protocol':'goal4_publication_attribution_replay_v1','classification':'Historical paid Run 51680324762 raw receipts; actual preserved candidate dossiers through controlled local producer replay with no model/fetch calls. Mutations are controlled adversarial negatives; no qualification, independent assessment or measured hosted improvement.',
            'historical':{'run':51680324762,'artifact':17809315724,'archive_sha256':sha(original),
                        'calls_sha256':sha(raw_calls),'publications_sha256':sha(raw_pubs),
                        'model_attempt_count':len(calls),'investigation_count':len(pubs),
                        'unique_candidate_count':len({r['name'] for r in pubs}),
                        'verdicts':dict(Counter(r.get('verdict','ERROR') for r in pubs)),
                        'old_attempt_report_sha256':digest(before_report),'new_attempt_report_exact_equal':True,
                        'publication_attribution':p},'producer_replay':prior,'reports':reports,'negative_challenges':challenges}
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('parent','archive','before','after','ledger'):p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(main(*[getattr(a,n).resolve() for n in ('parent','archive','before','after','ledger')]),indent=2,sort_keys=True))
