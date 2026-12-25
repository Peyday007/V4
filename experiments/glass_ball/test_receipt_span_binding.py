"""Controlled line-reference adversarial tests; no receipt authenticity claimed."""
import copy
import hashlib
import unittest
import plan_integration as p
from test_cash_allocation_review import funded_fit, split_fit
from test_complex_cash_allocation_review import standing_translation
from test_plan_review_response import synthetic_pass_shape

class ReceiptSpanBinding(unittest.TestCase):
    def test_opening_posting_label_alias_and_overlapping_ranges_refused(self):
        _,_,_,req=funded_fit()
        good=synthetic_pass_shape(req)
        rows=good['checks']['proof:opening_funding']['cash_allocations']
        for k,row in enumerate(rows,1):row['line_locator']=f'lines:{k}-{k}'
        self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
        for first,second in [('review expense','line 27'),('lines:27-27','lines:26-29'),
                             ('lines:27-28','lines:28-29'),('lines:027-027','lines:28-28'),
                             ('lines:27-26','lines:28-28'),('lines:0-0','lines:28-28')]:
            bad=copy.deepcopy(good);a=bad['checks']['proof:opening_funding']['cash_allocations']
            for i,row in enumerate(a,50):row['line_locator']=f'lines:{i}-{i}'
            paid=next(r for r in a if r['funding_term']=='prior_goal_spent')
            held=next(r for r in a if r['funding_term']=='prior_goal_held_unpaid')
            paid['line_locator']=first;held['line_locator']=second
            self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'],(first,second))

    def test_same_digest_different_address_overlapping_in_allocation_categories(self):
        for req,kind in [(split_fit(),'scalar'),(standing_translation(),'complex')]:
            good=synthetic_pass_shape(req)
            for check in good['checks'].values():
                for i,row in enumerate(check['cash_allocations'],1):row['line_locator']=f'lines:{i}-{i}'
            # complex local expense rows grouped in a single check; scalar sources separate
            self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
            if kind=='scalar':
                c1=good['checks']['source:fulfillment'];c2=good['checks']['source:payment']
                a,b=c1['cash_allocations'][0],c2['cash_allocations'][0]
                local=None
            else:
                c1=c2=good['checks']['translation:costs'];a,b=c1['cash_allocations'][:2]
                local=good['checks']['local:'+req['review_response_schema']['cash_allocation_contract']['complex_local']['events'][b['event_id']]['local_term']]
            alias=dict(a['receipt'],id='distinct-address-same-bytes')
            c2['support_evidence'].append(alias)
            if local is not None:local['support_evidence'].append(alias)
            a['line_locator']='lines:101-103';b.update(receipt=alias,line_locator='lines:103-104')
            self.assertFalse(p.validate_plan_review_response(req,good)['valid_response'])

    def test_exact_recovered_bytes_not_semantic_proof(self):
        data=b'header\r\nreview 340.00\r\nother 147.00\r\n'
        sha=hashlib.sha256(data).hexdigest()
        out=p.receipt_span_bytes(data,sha,'lines:2-2')
        self.assertEqual(out['span_sha256'],hashlib.sha256(b'review 340.00\r\n').hexdigest())
        self.assertFalse(out['semantic_scope_verified'])
        self.assertFalse(out['receipt_authenticated'])
        for raw,digest,locator in [(data+b'x',sha,'lines:2-2'),(data,sha,'lines:4-4'),
                                       (data,sha,'lines:2-1'),(data,sha,'lines:02-2'),
                                       (data,sha,'lines:2-2\n'),(b'\xff',hashlib.sha256(b'\xff').hexdigest(),'lines:1-1')]:
            with self.subTest(locator=locator,raw=raw):
                with self.assertRaises(ValueError):p.receipt_span_bytes(raw,digest,locator)
