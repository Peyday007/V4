"""Controlled and actual-retained-context review input consistency only."""
import copy
import json
import os
from pathlib import Path
import unittest

import plan_integration as integration
import test_local_term_refs
from test_objective_scope import scoped_case
from test_plan_integration import invoke
from test_plan_review_response import shaped
from test_whole_plan_review_integrity import repack


class ReviewLocalContextIntegrity(unittest.TestCase):
    def check(self,req,expected):
        result=integration.validate_plan_review_response(req,shaped(req))
        self.assertEqual(result['valid_response'],expected,result.get('reason'))
        self.assertFalse(result['execution_authorized'])
        self.assertFalse(result['independently_verified'])

    def requests(self):
        s,_,p,g=test_local_term_refs.LocalTermRefs().case()
        fit=invoke(s,[p],g)['proposals'][0]['gb2_binding']['objective_fit_review_request']
        s,p,g=scoped_case()
        trans=invoke(s,[p],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        return [(fit,'local_term_evidence'),(trans,'local_terms')]

    def test_scope_and_literal_flags_recomputed_for_fit_and_translation(self):
        for req,kind in self.requests():
            self.check(req,True)
            for field,value in [('buyer','unrelated household'),('transaction_unit','one monthly retainer'),
                                ('currency','usd'),('geography',''),('as_of','1900-01-01'),
                                ('as_of','invalid-date'),('currency','CAD'),('geography','Tokyo, Japan'),
                                ('asserted_objective_scope_match',True if kind=='local_term_evidence' else False),
                                ('unit_relation','DISTINCT_COST_PAYMENT_UNIT_REQUIRES_TRANSLATION'),
                                ('literal_numeric_match',False)]:
                with self.subTest(kind=kind,field=field,value=value):
                    bad=copy.deepcopy(req)
                    rows=(bad['review_dossier'] if kind=='local_term_evidence' else bad)[kind]
                    ref=rows['price']['submitted_source_context'][0]
                    if field in ref['asserted_scope']:ref['asserted_scope'][field]=value
                    else:ref[field]=value
                    self.check(repack(bad),False)

    def test_erased_or_changed_exact_excerpt_is_not_same_review_context(self):
        for req,kind in self.requests():
            for change in ('deleted_ref','body','manifest_ready','removed_context'):
                with self.subTest(kind=kind,change=change):
                    bad=copy.deepcopy(req);d=bad['review_dossier'] if kind=='local_term_evidence' else bad
                    retained=d['retained_source_context'];cid=test_local_term_refs.CID
                    if change=='deleted_ref':d[kind]['price']['submitted_source_context']=[]
                    elif change=='body':retained[cid]['excerpt']+='Altered quotation.'
                    elif change=='manifest_ready':retained[cid]['admission_manifest']['numeric_input_ready']=True
                    elif change=='removed_context':
                        retained.pop(cid);d[kind]['price']['submitted_source_context']=[]
                        if kind=='local_terms':bad['unadmitted_context_ids']=[cid]
                    self.check(repack(bad),False)

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable real ledger required')
    def test_actual_gateway_quote_cannot_be_reported_as_matching_number(self):
        from brain_handoff import prepare
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        actual=json.loads(path.read_text())
        state,_,p,g=test_local_term_refs.LocalTermRefs().case()
        cid=test_local_term_refs.CID;claim=actual['claims'][cid]
        state['claims']={cid:claim}
        state['cycles']=[next(c for c in actual['cycles'] if c['id']==claim['cycle'])]
        _,manifest=prepare(state,cid)
        p['gb2_binding']['local_term_refs']['price'][0]['source_sha256']=manifest['sha256']
        req=invoke(state,[p],g)['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.check(req,True)
        row=req['review_dossier']['local_term_evidence']['price']['submitted_source_context'][0]
        self.assertFalse(row['literal_numeric_match'])
        row['literal_numeric_match']=True
        self.check(repack(req),False)
        result=invoke(path,[p],g)
        self.assertIsNone(result['gb2_integration']['selected_plan'])
        self.assertEqual(result['gb2_integration']['authenticated_qualified_count'],0)

    def test_full_rehash_of_raw_ref_cannot_override_explicit_scope_or_frame(self):
        s,p,g=scoped_case()
        req=invoke(s,[p],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        for field,value in [('buyer','other buyer'),('transaction_unit','a monthly retainer'),
                            ('currency','CAD'),('geography','Windsor, Ontario'),('as_of','2026-11-30')]:
            with self.subTest(field=field):
                bad=copy.deepcopy(req);bind=bad['local_reference_binding']
                bind['local_term_refs']['price'][0]['scope'][field]=value
                bad['local_terms']['price']['submitted_source_context'][0]['asserted_scope'][field]=value
                bad['objective_proposal_fingerprint']=integration.bound_proposal_fingerprint(
                    bad['objective'],bad['proposed_local_inputs'],bad['candidate_packet'],bind)
                self.check(repack(bad),False)

    def test_declared_distinct_payment_unit_remains_review_only(self):
        s,p,g=scoped_case()
        p.update(acquisition_cost_per_contact=1,
                 acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
        refs=p['gb2_binding']['local_term_refs']
        refs['acquisition_cost_per_contact']=copy.deepcopy(refs['price'])
        refs['acquisition_cost_per_contact'][0]['scope']['transaction_unit']='one eligible contact'
        req=invoke(s,[p],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        ref=req['local_terms']['acquisition_cost_per_contact']['submitted_source_context'][0]
        self.assertEqual(ref['unit_relation'],'DISTINCT_COST_PAYMENT_UNIT_REQUIRES_TRANSLATION')
        self.check(req,True)
        # Even with all copied checks and digest revised, a bad cross-term
        # objective currency/geo is never a valid current translation input.
        bad=copy.deepcopy(req)
        bind=bad['local_reference_binding']
        bind['local_term_refs']['acquisition_cost_per_contact'][0]['scope']['geography']='Other market'
        bad['local_terms']['acquisition_cost_per_contact']['submitted_source_context'][0]['asserted_scope']['geography']='Other market'
        bad['objective_proposal_fingerprint']=integration.bound_proposal_fingerprint(
            bad['objective'],bad['proposed_local_inputs'],bad['candidate_packet'],bind)
        self.check(repack(bad),False)
