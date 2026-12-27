"""Controlled ready pathway; actual archive/ledger controls remain unqualified."""
import copy, os, unittest
from pathlib import Path
from test_whole_plan_response import ready, shape
import whole_plan_review as review

class ExactSemanticOriginalBinding(unittest.TestCase):
    def test_unrelated_original_cannot_support_current_cohort_semantics(self):
        f,run,m,o,q=ready()
        v=shape(q)
        # The exact prior price original really is in the request, but it
        # cannot replace the cohort original or occurrence/availability lines.
        price=next(r for r in q['alternatives'][0]['original_receipt_addresses']
                   if r['id']=='fixture-local:price')
        for i in range(len(v['alternatives'][0]['semantic_challenges'])):
            bad=copy.deepcopy(v)
            bad['alternatives'][0]['semantic_challenges'][i]['support']=[{k:price[k] for k in ('id','sha256')}]
            self.assertFalse(review.validate(q,bad)['valid_response'])

    def test_request_binds_both_exact_cohort_and_original_line_artifacts(self):
        f,run,m,o,q=ready()
        for c in q['alternatives'][0]['mandatory_semantic_challenges']:
            self.assertEqual({r['id'] for r in c['required_original_receipts']},
                             {'controlled-export','controlled-role-source'})
        v=shape(q)
        self.assertTrue(review.validate(q,v)['valid_response'])
        for i in range(len(v['alternatives'][0]['semantic_challenges'])):
            for j in range(2):
                bad=copy.deepcopy(v)
                bad['alternatives'][0]['semantic_challenges'][i]['support'].pop(j)
                self.assertFalse(review.validate(q,bad)['valid_response'])
    def test_separate_role_and_availability_artifacts_do_not_cross_bind(self):
        import acquisition_cohort as ac
        from plan_integration import receipt_line_span
        from test_whole_plan_ready import complete_inputs
        from test_acquisition_event_lineage import encode,ref
        f,doc,source,raw=complete_inputs()
        lines=raw.splitlines()
        artifacts={}
        for name in ('occurrence_receipts','transaction_receipts','availability_receipts'):
            claims=doc[name]
            data=b'\n'.join(lines[receipt_line_span(c['line_locator'])[0]-1] for c in claims)+b'\n'
            r=ref(name,data);artifacts[(r['id'],r['sha256'])]=data
            for i,c in enumerate(claims,1):c.update(receipt=r,line_locator=f'lines:{i}-{i}')
        raw=encode(doc);export=ref('controlled-export',raw)
        artifacts[(export['id'],export['sha256'])]=raw
        _,_,_,o,_=ready()
        route=copy.deepcopy(o['proposals'][0]['gb2_binding']['plan_review_resolution'])
        for row in route['checks'].values():
            row['support_evidence']=[r for r in row['support_evidence'] if r['id'] not in ('controlled-export','controlled-role-source')]
            row['support_evidence'] += [dict(kind='external_receipt',id=i,sha256=h) for i,h in artifacts]
        a=ac.audit_recovered(route,artifacts,set(artifacts),receipt_line_span)
        self.assertEqual(a['transaction_role_timing']['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertEqual(a['dated_availability']['status'],'DECLARED_DATED_MATCH_ONLY')
        self.assertEqual({r['id'] for r in a['transaction_role_timing']['required_original_receipts']},
                         {'controlled-export','occurrence_receipts','transaction_receipts'})
        self.assertEqual({r['id'] for r in a['dated_availability']['required_original_receipts']},
                         {'controlled-export','availability_receipts'})
    @unittest.skipUnless(os.environ.get('GOAL2_WORK_ARCHIVE'),'actual archived negative required')
    def test_real_illustrative_archive_not_replaceable_by_unrelated_claim(self):
        from test_whole_held_comparison import comparison, make_claim, ARCHIVE_SHA
        import hashlib
        raw=Path(os.environ['GOAL2_WORK_ARCHIVE']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),ARCHIVE_SHA)
        f,run,m,work,wr,o,q,doc,contract=comparison(raw)
        response,claim,rec=make_claim(f,run,m,work,wr,o,q)
        self.assertTrue(review.validate(q,response)['valid_response'])
        # This is archived illustrative ledger output, not a settlement.
        # A positive claim about its event without citing it is invalid.
        c=response['alternatives'][1]['semantic_challenges'][0]
        c.update(finding='SUPPORTED',support=[dict(id='unrelated',sha256='1'*64)])
        self.assertFalse(review.validate(q,response)['valid_response'])
        self.assertFalse(o['execution_authorized'])
        self.assertIsNone(o['gb2_integration']['selected_plan'])

if __name__=='__main__':unittest.main()
