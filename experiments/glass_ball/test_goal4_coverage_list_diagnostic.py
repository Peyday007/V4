"""Controlled shape negatives: never convert unsupported prose to no cost."""
import copy
import unittest
import investigation as inv

class CoverageListDiagnostic(unittest.TestCase):
    def test_prose_list_refused_with_exact_type_and_no_cost_approval(self):
        m={'direct_costs':'hours * wage + material',
           'covers':{'labour':['hours * wage'], 'materials':['material'],
                     'equipment':['No equipment cost per job; required tools are owned.'],
                     'disposal':['No disposal costs as the test generates no waste material.'],
                     'permit':['permit_cost']}}
        old=copy.deepcopy(m)
        error=inv.uncovered(m,{})
        notes=inv.coverage_list_diagnostics(m)
        self.assertEqual([n['category'] for n in notes],['equipment','disposal'])
        self.assertEqual(notes[0]['authority'],'COVERAGE_SHAPE_DIAGNOSTIC_NOT_COST_NONAPPLICABILITY_PROOF')
        self.assertIn('which direct_costs does not use',error)
        self.assertIn(m['covers']['equipment'][0],error)
        self.assertIn('permit_cost',error)
        self.assertNotIn('labour:',error)
        self.assertEqual(m,old)
    def test_valid_charged_formula_not_misclassified(self):
        m={'direct_costs':'hours * wage + material', 'covers':
           {p:['hours * wage'] for p in inv.PARTS}}
        self.assertIsNone(inv.uncovered(m,{}))
        self.assertEqual(inv.coverage_list_diagnostics(m),[])
    def test_unknown_name_refusal_and_false_nonapplicability_still_refused(self):
        m={'direct_costs':'hours * wage', 'covers':
           {p:['not_charged'] for p in inv.PARTS}}
        self.assertIn('which direct_costs does not use',inv.uncovered(m,{}))
        self.assertEqual(inv.coverage_list_diagnostics(m),[])
        m['covers']['equipment']='the contractor includes it in the price'
        self.assertIn('being in the price is not a reason', inv.uncovered(m,{}))
    def test_actual_build_routes_refused_shape_without_applying_it(self):
        from test_investigation import job,G,STAND
        old=job()
        covers={p:'none is needed because the crew brings its own' for p in inv.PARTS}
        covers['labour']=['hours','hired_wage']
        covers['equipment']=['No equipment cost per job; required tools are owned.']
        old['covers']=covers
        prior={'version':inv.VERSION,'findings':G,'model':old,
               'frame':{'business':'b','customer':'homeowners','job':'one lot'},
               'result':inv.compute(old,G,standing=STAND),'verdict':'OPEN','reason':'r',
               'finished_at':'t','rounds':[]}
        seen=[]
        def ask(step,instruction,data,n):
            if step=='patch':
                seen.append(copy.deepcopy(data))
                return {'input_updates':[{'name':'equipment_cost','role':'cost','low':None,
                           'high':None,'finding_ids':[],'meaning':'actual cost not yet established'}],
                        'cover_updates':{'equipment':['equipment_cost']},
                        'set':{'direct_costs':old['direct_costs']+' + equipment_cost'}}
            return {'errors':[],'fatal':False} if step=='challenge' else {'searches':[],'pages':[],'findings':[]}
        class S:
            def search(self,q):return []
            def read(self,p,parse):return ''
        inv.investigate({'name':'x'},[prior],ask,S(),str,standing=STAND)
        self.assertTrue(seen)
        self.assertEqual(seen[0]['previous_model']['covers']['equipment'],covers['equipment'])
        self.assertEqual(seen[0]['cpu_coverage_list_shape'][0]['category'],'equipment')
        self.assertIn('which direct_costs does not use',seen[0]['validation_error'])

if __name__=='__main__':unittest.main()
