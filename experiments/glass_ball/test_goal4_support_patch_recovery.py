"""Controlled routing regressions. Captured real failure replay is separate."""
import copy
import unittest
from unittest.mock import patch
import investigation as inv


class SupportPatchRecovery(unittest.TestCase):
    def test_actual_shape_classes_remain_refused_and_unapplied(self):
        m={'inputs':[], 'unit':'job','support':{'acquisition':{'established':True,'finding_ids':['old'],'reads':'old'}}}
        for malformed,keys,rows in (
            ({'revenue':['f1'],'acquisition':['f2']},['revenue'],['acquisition']),
            ({'supplier_access':{'reads':'Only one supplier known'}},['supplier_access'],[]),
            (['f1'],None,[]),
        ):
            p={'support_updates':malformed,'set':{'decisive_gap':'unchanged scope'}}
            before=copy.deepcopy((m,p))
            with self.assertRaisesRegex(ValueError,'support_updates contains an unknown category'):
                inv.apply_model_patch(m,p)
            got=inv.rejected_support_diagnostic(p)
            self.assertEqual(got['authority'],'REJECTED_UNAPPLIED_PATCH_NOT_EVIDENCE')
            self.assertEqual(got['invalid_support_keys'],keys)
            self.assertEqual(got['invalid_support_rows'],rows)
            self.assertEqual(got['rejected_delta'],p)
            self.assertEqual((m,p),before)

    def test_valid_or_unrelated_patch_does_not_create_diagnostic(self):
        p={'support_updates':{'demand':{'established':False,'finding_ids':[],'reads':'no source'}}}
        self.assertIsNone(inv.rejected_support_diagnostic(p))
        self.assertIsNone(inv.rejected_support_diagnostic({'cover_updates':{'foo':[]}}))
        for hs in (True, False):
            instruction=inv.patch_instruction(hs)
            self.assertIn('"established":false',instruction)
            self.assertIn('supplier_access',instruction)
            self.assertIn('never applied',instruction.lower())

    def test_bounded_large_rejected_payload_is_not_treated_as_evidence(self):
        p={'support_updates':{'supplier_access':{'reads':'x'*9000}}}
        got=inv.rejected_support_diagnostic(p)
        self.assertNotIn('rejected_delta',got)
        self.assertEqual(len(got['rejected_delta_sha256']),64)
        self.assertEqual(got['invalid_support_keys'],['supplier_access'])

    def test_actual_build_retries_with_exact_rejected_delta_and_prior_model(self):
        from test_investigation import job, G, STAND
        old=job()
        seen=[]
        prior={'version':inv.VERSION,'findings':G,'model':old,
               'frame':{'business':'b','customer':'homeowners','job':'one lot'},
               'result':inv.compute(old,G,standing=STAND),'verdict':'OPEN','reason':'r',
               'finished_at':'t','rounds':[]}
        whole=dict({p:'none is needed because the crew brings its own' for p in inv.PARTS},
                   labour=['hours','hired_wage'])
        bad={'support_updates':{'supplier_access':{'reads':'One supplier is not a reliable network'}},
             'set':{'decisive_gap':'supplier access unresolved'}}
        def ask(step,instruction,data,n):
            if step=='patch':
                seen.append((step,copy.deepcopy(data)))
                if len(seen)==2:
                    self.assertEqual(data['rejected_support_diagnostic']['rejected_delta'],bad)
                    self.assertEqual(data['previous_model'],seen[0][1]['previous_model'])
                return bad
            if step=='model':
                seen.append((step,copy.deepcopy(data)))
                self.assertEqual(data['rejected_support_diagnostic']['rejected_delta'],bad)
                self.assertEqual(data['your_earlier_model'],seen[0][1]['previous_model'])
                return dict(old,covers=whole)
            return {'errors':[],'fatal':False} if step=='challenge' else {'searches':[],'pages':[],'findings':[]}
        class S:
            def search(self,q):return []
            def read(self,p,parse):return ''
        d=inv.investigate({'name':'x'},[prior],ask,S(),str,standing=STAND)
        self.assertEqual([t for t,_ in seen],['patch','patch','model'])
        self.assertEqual(d['work_receipt']['patch_errors'],2)
        self.assertEqual(d['work_receipt']['support_patch_feedback_calls'],1)
        self.assertEqual(d['work_receipt']['support_patch_feedback_full_calls'],1)
        self.assertEqual(len(d['work_receipt']['rejected_support_patch_diagnostics']),2)
        self.assertEqual(d['model']['covers'],whole)
        self.assertNotIn('supplier_access',d['model'].get('support',{}))


if __name__=='__main__':unittest.main()
