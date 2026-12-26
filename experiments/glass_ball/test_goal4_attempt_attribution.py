import unittest
from goal4_attempt_attribution import attribution

class Attribution(unittest.TestCase):
    def row(self,start,end,call,attempt=1,step='read',session='s',error=False):
        row={'clock_version':'attempt-v1','logical_call_id':call,'attempt':attempt,
             'attempt_started_monotonic_ns':start*10**9,'attempt_finished_monotonic_ns':end*10**9,
             'seconds':end-start,'trace':{'session_id':session,'step':step,'candidate':'case','dossier_id':'d'}}
        if error:row['error']='failure'
        return row

    def test_concurrency_and_retries_not_billed_wall_clock(self):
        rows=[self.row(0,10,'a',error=True),self.row(3,15,'b',step='patch'),self.row(12,20,'a',attempt=2)]
        got=attribution(rows)['sessions']['s']
        self.assertEqual(got['attempts'],3)
        self.assertEqual(got['logical_calls'],2)
        self.assertEqual(got['failed_attempts'],1)
        self.assertEqual(got['aggregate_request_seconds'],30)
        self.assertEqual(got['request_in_flight_union_seconds'],20)
        self.assertEqual(got['by_step']['read']['request_in_flight_union_seconds'],18)
        self.assertEqual(got['by_step']['patch']['request_in_flight_union_seconds'],12)

    def test_old_receipt_does_not_invent_intervals_or_candidates(self):
        got=attribution([{'seconds':18},{'seconds':12}])
        self.assertEqual(got['legacy_attempts_without_intervals'],2)
        self.assertEqual(got['sessions'],{})
        self.assertEqual(got['recorded_attempts_aggregate_seconds'],30)

    def test_separate_sessions_and_duplicate_attempt_identity(self):
        a=self.row(0,10,'a')
        got=attribution([a,a,self.row(1,5,'b',session='t')])
        self.assertEqual(got['sessions']['s']['status'],'INVALID_DUPLICATE_ATTEMPT_IDENTITY')
        self.assertEqual(got['sessions']['t']['request_in_flight_union_seconds'],4)

if __name__=='__main__':
    unittest.main()
