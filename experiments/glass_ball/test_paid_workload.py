import unittest
from paid_workload import workload_decision

class PaidWorkloadTests(unittest.TestCase):
    def test_both_actual_short_batches_block_90_minutes(self):
        for ready, total in [(8,10),(8,8)]:
            result=workload_decision(ready,total,90)
            self.assertEqual(result['decision'],'HOLD_INSUFFICIENT_REVIEWED_WORK')
            self.assertEqual(result['required_ready'],123)
            self.assertEqual(result['unreviewed_deferred'],total-ready)
    def test_larger_reviewed_batch_can_support_shorter_window(self):
        result=workload_decision(36,36,25)
        self.assertEqual(result['decision'],'WORKLOAD_SUFFICIENT_ESTIMATE_ONLY')
        self.assertEqual(result['required_ready'],27)
        self.assertFalse(result['commercial_qualification'])
        self.assertFalse(result['rental_authorized'])
    def test_transport_ready_or_small_batch_is_not_sufficient(self):
        self.assertEqual(workload_decision(8,36,25)['decision'],'HOLD_INSUFFICIENT_REVIEWED_WORK')
    def test_invalid_inputs(self):
        for args in [(37,36,25),(True,36,25),(36,36,0),(36,36,181)]:
            with self.assertRaises(ValueError):workload_decision(*args)

if __name__=='__main__':unittest.main()
