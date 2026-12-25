"""Controlled shape probes; actual historical source/ledger cases stay unqualified."""
import copy
import json
import os
from pathlib import Path
import unittest
from decimal import Decimal
import plan_integration as p
from test_plan_review_response import fit_case, synthetic_pass_shape, shaped, fake_receipt
from test_fit_admission_prerequisites import scoped_fit
from test_plan_integration import invoke

def funded_fit():
    s,proposal,g,_=scoped_fit()
    # Artificial carry-forward book. Values derived from archived illustrative
    # E-2 T1 expenditure ($487 including $340 review), not actual transactions.
    g=copy.deepcopy(g);g.update(cap=5000,preproof_cap=2500,starting_cash=5000)
    g['objective_funding_basis'].update(prior_goal_spent=487,prior_goal_held_unpaid=340,
                                        other_unavailable_cash_excluding_goal_held_unpaid=40)
    req=invoke(s,[proposal],g)['proposals'][0]['gb2_binding']['objective_fit_review_request']
    return s,proposal,g,req

def split_fit():
    s,proposal,g,_=fit_case()
    proposal=copy.deepcopy(proposal)
    # Exact aggregate unchanged: 620 = 602 + 900*.02.
    proposal.update(cost_per_sale=602,fee_rate=.02)
    return invoke(s,[proposal],g)['proposals'][0]['gb2_binding']['objective_fit_review_request']

def archive_line_probe():
    """Controlled line identifiers, same amounts as historical illustrative T1."""
    _,_,_,req=funded_fit()
    distinct=synthetic_pass_shape(req)
    rows=distinct['checks']['proof:opening_funding']['cash_allocations']
    paid=next(x for x in rows if x['funding_term']=='prior_goal_spent')
    paid.update(amount='340',line_locator='review-expense',posting_id='review-paid')
    # A genuine separately held obligation may share a document, but not a line.
    rows.append(dict(paid,amount='147',line_locator='other-expenses',posting_id='other-paid'))
    rows.sort(key=lambda r:(r['effective_date'],r['posting_id']))
    duplicate=copy.deepcopy(distinct)
    held=next(x for x in duplicate['checks']['proof:opening_funding']['cash_allocations'] if x['funding_term']=='prior_goal_held_unpaid')
    held.update(line_locator='REVIEW-EXPENSE')
    return req,distinct,duplicate

class CashAllocationReview(unittest.TestCase):
    def test_same_document_distinct_lines_and_paid_review_reuse(self):
        req,distinct,duplicate=archive_line_probe()
        self.assertTrue(p.validate_plan_review_response(req,distinct)['valid_response'])
        self.assertFalse(p.validate_plan_review_response(req,duplicate)['valid_response'])
        stale=copy.deepcopy(distinct);stale['protocol']='GB1_PLAN_REVIEW_RESPONSE_V1'
        self.assertFalse(p.validate_plan_review_response(req,stale)['valid_response'])
        del distinct['checks']['proof:opening_funding']['cash_allocations']
        self.assertFalse(p.validate_plan_review_response(req,distinct)['valid_response'])

    def test_complex_translation_preserves_net_funding_and_posting_separation(self):
        s,proposal,g,_=funded_fit()
        proposal.update(acquisition_cost_per_contact=1,
           acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
        for net in (False,True):
            with self.subTest(net=net):
                goal=copy.deepcopy(g)
                if net:
                    goal['objective_funding_basis']['cash_basis']='NET_DEPLOYABLE_CASH_AFTER_ALL_EXISTING_RESERVES'
                    del goal['objective_funding_basis']['other_unavailable_cash_excluding_goal_held_unpaid']
                req=invoke(s,[proposal],goal)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
                contract=req['review_response_schema']['cash_allocation_contract']['opening_funding']
                self.assertEqual(contract['check_id'],'translation:cash')
                self.assertEqual('other_unavailable_cash_excluding_goal_held_unpaid' in contract['amounts'],not net)
                good=synthetic_pass_shape(req)
                out=p.validate_plan_review_response(req,good)
                self.assertTrue(out['valid_response']);self.assertFalse(out['translation_verified'])
                rows=good['checks']['translation:cash']['cash_allocations']
                paid=next(x for x in rows if x['funding_term']=='prior_goal_spent')
                held=next(x for x in rows if x['funding_term']=='prior_goal_held_unpaid')
                held['posting_id']=paid['posting_id']
                self.assertFalse(p.validate_plan_review_response(req,good)['valid_response'])

    def test_scalar_contract_requires_exact_nonduplicated_amounts(self):
        req=split_fit(); old=synthetic_pass_shape(req)
        # An old response could map every source expense to cost_per_sale
        # while the proposed separate fee remained 18. Aggregate still matches.
        if 'cash_allocations' not in old['checks']['source:payment']:
            self.assertFalse(p.validate_plan_review_response(req,old)['valid_response'])
        else:
            good=old
            self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
            for label in ('omission','bad_amount','same_line','wrong_scope','bad_receipt','wrong_local_sum'):
                with self.subTest(label=label):
                    bad=copy.deepcopy(good);a=bad['checks']['source:payment']['cash_allocations']
                    if label=='omission':a.clear()
                    elif label=='bad_amount':a[0]['amount']='1000'
                    elif label=='same_line':
                        other=bad['checks']['source:fulfillment'];ref=other['cash_allocations'][0]['receipt']
                        bad['checks']['source:payment']['support_evidence'].append(ref)
                        a[0].update(receipt=ref,line_locator=other['cash_allocations'][0]['line_locator'])
                    elif label=='wrong_scope':a[0]['scope']['transaction_unit']='monthly'
                    elif label=='bad_receipt':a[0]['receipt']=fake_receipt('unbound')
                    else:
                        # Keep source row total 20, but send the entire payment cost
                        # to cost_per_sale instead of the proposed fee.
                        for row in a:row['local_term']='cost_per_sale'
                        bad['checks']['source:payment']['mapped_local_terms']=['cost_per_sale']
                        a[:]=[dict(a[0],amount='20')]
                    self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
            self.assertFalse(p.validate_plan_review_response(req,good)['objective_fit_verified'])

    def test_funding_totals_are_not_evidence_of_disjoint_paid_and_held(self):
        _,_,_,req=funded_fit()
        good=synthetic_pass_shape(req)
        check=good['checks']['proof:opening_funding']
        if 'cash_allocations' not in check:
            # Legacy shape has no allocation details at all.
            self.assertFalse(p.validate_plan_review_response(req,good)['valid_response'])
            return
        self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
        for label in ('same_posting','receipt_alias','future','wrong_currency','wrong_goal','wrong_total','missing','unbound','disordered'):
            with self.subTest(label=label):
                bad=copy.deepcopy(good);a=bad['checks']['proof:opening_funding']['cash_allocations']
                paid=next(x for x in a if x['funding_term']=='prior_goal_spent')
                held=next(x for x in a if x['funding_term']=='prior_goal_held_unpaid')
                if label=='same_posting':held['posting_id']=paid['posting_id']
                elif label=='receipt_alias':held.update(receipt=paid['receipt'],line_locator=paid['line_locator'].upper())
                elif label=='future':held['effective_date']='2026-12-25'
                elif label=='wrong_currency':held['scope']['currency']='CAD'
                elif label=='wrong_goal':held['scope']['goal_id']='different'
                elif label=='wrong_total':held['amount']='339'
                elif label=='missing':a.remove(held)
                elif label=='unbound':held['receipt']=fake_receipt('no source')
                else:a.reverse()
                self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
        self.assertFalse(p.validate_plan_review_response(req,good)['evidence_verified'])

    def test_unresolved_response_can_ask_for_actual_lines_without_fabricating(self):
        _,_,_,req=funded_fit()
        out=p.validate_plan_review_response(req,shaped(req))
        self.assertTrue(out['valid_response']);self.assertEqual(out['claimed_decision'],'NEEDS_EVIDENCE')

if __name__=='__main__':unittest.main()
