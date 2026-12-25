import json
import unittest
from pathlib import Path
from investigation import shared_batch_scope_gap

class SharedBatchControl(unittest.TestCase):
    def test_actual_retained_shared_mailing_has_inconsistent_unit(self):
        ledger=json.loads(Path(__file__).with_name('public-research-state.json').read_text())
        rows=ledger['investigations']['dossiers']['pooled_local_advertising']
        model=next(d['model'] for d in reversed(rows) if (d.get('model') or {}).get('revenue')=='ad_slot_price')
        self.assertIn('shared',shared_batch_scope_gap(model).lower())
    def test_matched_batch_or_allocated_cost_not_rejected(self):
        model={'unit':'one shared ad slot in a mailing','revenue':'ad_slot_price',
               'direct_costs':'(postage_per_piece*homes_in_mailing)/paid_slots',
               'inputs':[{'name':'ad_slot_price','role':'revenue','meaning':'payment for one slot'},
                         {'name':'homes_in_mailing','role':'quantity','meaning':'addresses in mailing'},
                         {'name':'paid_slots','role':'quantity','meaning':'paid slots'}]}
        self.assertIsNone(shared_batch_scope_gap(model))
        model.update(unit='one complete shared mailing campaign',revenue='ad_slot_price*paid_slots',
                     direct_costs='postage_per_piece*homes_in_mailing')
        self.assertIsNone(shared_batch_scope_gap(model))
    def test_unrelated_single_unit_untouched(self):
        self.assertIsNone(shared_batch_scope_gap({'unit':None,'inputs':[]}))
        self.assertIsNone(shared_batch_scope_gap({'unit':'one room painted','revenue':'price',
                                                 'direct_costs':'wage*hours','inputs':[]}))
if __name__=='__main__':unittest.main()
