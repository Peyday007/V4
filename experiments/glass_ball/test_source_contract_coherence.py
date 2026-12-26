"""Controlled review shape tests and immutable actual venue mismatch replay."""
import copy
import json
import os
from pathlib import Path
import unittest
from goal2_captured_dossiers import historical_prefix
import plan_integration as p
from test_plan_review_response import fit_case, translation_case, synthetic_pass_shape, fake_receipt
from test_plan_integration import invoke
from test_whole_plan_review_integrity import repack

class SourceContractCoherence(unittest.TestCase):
    def test_fit_equal_total_does_not_skip_per_source_mapping(self):
        _,_,_,req=fit_case()
        checks=req['review_response_schema']['checks']
        self.assertEqual({k for k in checks if k.startswith('source:')},
                         {'source:'+k for k in req['review_dossier']['source_term_manifest']['terms']})
        self.assertIn('proof:source_contract_coherence',checks)
        good=synthetic_pass_shape(req)
        self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
        for action in ('omit','wrong_price','wrong_cost','nonapplicable','missing_source'):
            with self.subTest(action=action):
                bad=copy.deepcopy(good)
                if action=='omit':bad['checks'].pop('source:fulfillment')
                elif action=='wrong_price':bad['checks']['source:price']['mapped_local_terms']=['cost_per_sale']
                elif action=='wrong_cost':bad['checks']['source:fulfillment']['mapped_local_terms']=['price']
                elif action=='nonapplicable':
                    bad['checks']['source:fulfillment'].update(status='NOT_APPLICABLE',mapped_local_terms=[])
                else:bad['checks']['source:price']['support_evidence']=[fake_receipt('no-source')]
                self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
        out=p.validate_plan_review_response(req,good)
        self.assertFalse(out['evidence_verified']);self.assertFalse(out['objective_fit_verified'])

    def test_coherence_requires_every_exact_bound_claim_addressed_and_external_proof(self):
        for req in (fit_case()[3],translation_case()):
            prefix='proof:' if req['protocol']==p.FIT_REVIEW_PROTOCOL else 'translation:'
            key=prefix+'source_contract_coherence'
            descriptor=req['review_response_schema']['checks'][key]
            refs=descriptor['candidate_finding_ids']
            self.assertIn('price',refs);self.assertIn('cash_timing',refs);self.assertIn('obligation_gate',refs)
            good=synthetic_pass_shape(req)
            self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
            bad=copy.deepcopy(good)
            bad['checks'][key]['support_evidence']=[x for x in bad['checks'][key]['support_evidence'] if x['id']!='cash_timing']
            self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
            # A distinct provider or contradictory term can be addressed as
            # counterevidence; do not force it to be asserted as supportive.
            resolved=copy.deepcopy(good)
            claim=resolved['checks'][key]
            contrary=next(x for x in claim['support_evidence'] if x['id']=='cash_timing')
            claim['support_evidence'].remove(contrary)
            claim['counterevidence']=[contrary]
            claim['counterevidence_resolution']='Controlled separate programs require distinct receipts.'
            self.assertTrue(p.validate_plan_review_response(req,resolved)['valid_response'])
            self.assertFalse(p.validate_plan_review_response(req,resolved)['objective_fit_verified'])
            claim['counterevidence_resolution']=None
            self.assertFalse(p.validate_plan_review_response(req,resolved)['valid_response'])
            bad=copy.deepcopy(good)
            claim=bad['checks'][key]
            claim['support_evidence']=[x for x in claim['support_evidence'] if x['kind']!='external_receipt']
            self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
            bad=copy.deepcopy(req)
            if prefix=='proof:':bad['required_proofs'].pop('source_contract_coherence')
            else:bad['required_independent_checks'].pop('source_contract_coherence')
            repack(bad)
            self.assertFalse(p.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])

    def test_canonical_support_is_not_erased_by_model_declared_support(self):
        _,_,_,req=fit_case();m=req['review_dossier']['source_term_manifest']
        ids=p.source_contract_binding_ids(m,{'cash_timing':{'finding_ids':['separate-canonical-citation']}})
        self.assertIn('separate-canonical-citation',ids)
        self.assertIn('cash_timing',ids)
        req=translation_case()
        bad=copy.deepcopy(req)
        bad['required_independent_checks']['scope']='Generic approval only'
        repack(bad)
        self.assertFalse(p.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact actual ledger required')
    def test_actual_mixed_venue_contract_preserved_without_qualification(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        book=json.loads(path.read_text())['investigations']
        ds=historical_prefix(book['dossiers'],'venue_rental_coordination')
        d=ds[-1]
        self.assertEqual(d['verdict'],'OPEN')
        findings={f['id']:f for old in ds for f in old.get('findings',[])}
        m=p.source_term_manifest(d['model'],d['result'],list(findings.values()))
        self.assertEqual(m['terms']['commission_rate']['computed_range'],[.1,.1])
        self.assertIn('15%',m['terms']['commission_rate']['declared_input']['meaning'])
        self.assertEqual(m['terms']['commission_rate']['finding_ids'],['fb2910ea09a'])
        self.assertEqual(m['source_support']['cash_timing']['finding_ids'],['f2fb9448119'])
        self.assertIn('fca4b9f12ee',m['source_support']['platform_permissions']['finding_ids'])
        ids=p.source_contract_binding_ids(m)
        self.assertTrue({'fb2910ea09a','f2fb9448119','fca4b9f12ee'}<=set(ids))
        # Exact URL evidence is retained, not inferred to identify one contract.
        self.assertEqual(findings['fb2910ea09a']['url'],'https://www.thewhitebarnfl.com/pages/affiliate-partner-program')
        self.assertEqual(findings['f2fb9448119']['url'],'https://stakspace.com/event-commission/')
        _,proposal,g,_=fit_case()
        out=invoke(path,[proposal],g)
        self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(out['gb2_integration']['selected_plan'])
        self.assertFalse(out['execution_authorized'])

if __name__=='__main__':unittest.main()
