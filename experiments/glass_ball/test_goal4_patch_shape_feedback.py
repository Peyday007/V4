import copy
import unittest
from unittest.mock import patch
import investigation as inv

class PatchShapeFeedback(unittest.TestCase):
    def test_shape_error_preserves_rejected_delta_and_original(self):
        m={'unit':'job','inputs':[{'name':'price','role':'revenue'},{'name':'hours','role':'quantity'}],
           'revenue':'price','direct_costs':'hours','covers':{}}
        p={'cover_updates':{'direct_costs':['hours']}, 'input_updates':[{'name':'hours','low':3,'high':5}]}
        before=copy.deepcopy((m,p))
        with patch.object(inv,'compute',return_value={'unknown':[]}):
            got=inv.rejected_coverage_diagnostic(m,p,[],{'costs':{}})
        self.assertEqual((m,p),before)
        self.assertEqual(got['invalid_coverage_keys'],['direct_costs'])
        self.assertEqual(got['rejected_delta'],p)
        self.assertIn('permit',got['provisional_coverage_errors'])
        self.assertEqual(got['authority'],'REJECTED_UNAPPLIED_PATCH_NOT_EVIDENCE')
        with self.assertRaisesRegex(ValueError,'unknown category'):
            inv.apply_model_patch(m,p)

    def test_nonobject_map_and_actual_math_error_remain_visible(self):
        m={'unit':'job','inputs':[],'revenue':'price','direct_costs':'hours'}
        p={'cover_updates':['hours']}
        with patch.object(inv,'compute',side_effect=ValueError('hired_wage must cite a BLS wage finding')):
            got=inv.rejected_coverage_diagnostic(m,p,[],{'costs':{}})
        self.assertTrue(got['coverage_object_required'])
        self.assertIn('BLS wage',got['provisional_validation_error'])
        with self.assertRaises(ValueError): inv.apply_model_patch(m,p)

    def test_general_diagnostic_does_not_allow_home_service_categories(self):
        m={'inputs':[],'revenue':'price','direct_costs':'rate'}
        p={'cover_updates':{'materials':['rate'],'insurance':['rate']}}
        got=inv.rejected_coverage_diagnostic(m,p,[],None)
        self.assertCountEqual(got['invalid_coverage_keys'],['materials','insurance'])
        self.assertIn('fulfillment',got['permitted_coverage_keys'])
        self.assertNotIn('labour',got['permitted_coverage_keys'])

    def test_bad_noncoverage_change_never_becomes_provisional_model(self):
        p={'cover_updates':{'direct_costs':['rate']},'set':{'unit':'changed'}}
        m={'inputs':[],'unit':'old'}
        with patch.object(inv,'compute') as call:
            got=inv.rejected_coverage_diagnostic(m,p,[],{'costs':{}})
        self.assertIn('transaction unit',got['provisional_validation_error'])
        call.assert_not_called()
        self.assertEqual(m['unit'],'old')

    def test_no_shape_diagnostic_for_unrelated_error(self):
        self.assertIsNone(inv.rejected_coverage_diagnostic({'inputs':[]},{'set':{'unit':'x'}},[],{}))

class InvestigationRecovery(unittest.TestCase):
    def test_real_build_keeps_rejection_and_supplies_bounded_repair_context(self):
        from test_investigation import job, G, STAND
        old=job(); calls=[]
        prior={'version':inv.VERSION,'findings':G,'model':old,
               'frame':{'business':'b','customer':'homeowners','job':'one lot'},
               'result':inv.compute(old,G,standing=STAND),'verdict':'OPEN','reason':'r',
               'finished_at':'t','rounds':[]}
        whole=dict({p:'none is needed because the crew brings its own' for p in inv.PARTS},
                   labour=['hours','hired_wage'])
        bad={'cover_updates':{'direct_costs':['hours','hired_wage']}}
        def ask(step,instruction,data,n):
            if step=='patch':
                self.assertEqual(data['cpu_wage_evidence']['retained_wage_options'][0]['id'],'w1')
                self.assertEqual(data['cpu_wage_evidence']['retained_wage_options'][0]['low'],20)
                self.assertIn('occupation',instruction)
                calls.append((step,copy.deepcopy(data)))
                if len(calls)==2:
                    self.assertEqual(data['rejected_patch_diagnostic']['rejected_delta'],bad)
                    self.assertEqual(data['previous_model'],calls[0][1]['previous_model'])
                return bad
            if step=='model':
                self.assertEqual(data['cpu_wage_evidence']['retained_wage_options'][0]['id'],'w1')
                self.assertIn('not occupation matches',instruction)
                calls.append((step,copy.deepcopy(data)))
                self.assertEqual(data['rejected_patch_diagnostic']['rejected_delta'],bad)
                self.assertIn('your_earlier_model',data)
                return dict(old,covers=whole)
            return {'errors':[],'fatal':False} if step=='challenge' else {'searches':[],'pages':[],'findings':[]}
        class S:
            def search(self,q):return []
            def read(self,p,parse):return ''
        d=inv.investigate({'name':'x'},[prior],ask,S(),str,standing=STAND)
        self.assertEqual([t for t,_ in calls],['patch','patch','model'])
        self.assertEqual(d['work_receipt']['patch_errors'],2)
        self.assertEqual(d['work_receipt']['patch_shape_feedback_calls'],1)
        self.assertEqual(d['work_receipt']['patch_shape_feedback_full_calls'],1)
        self.assertEqual(d['model']['covers'],whole)
        self.assertNotIn('direct_costs',d['model']['covers'])
