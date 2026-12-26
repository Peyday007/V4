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

class PublicationAttribution(unittest.TestCase):
    row=Attribution.row
    def pub(self, name='case', dossier='d', session='s', *, start=0,
            append=(1,2,3), final=(3,4,5,5,8), error=False):
        names=('publication_lock_requested_monotonic_ns','publication_lock_acquired_monotonic_ns',
               'finished_monotonic_ns','ledger_persist_started_monotonic_ns','ledger_persist_finished_monotonic_ns')
        r={'publication_clock_version':'ledger-publication-v1','name':name,
           'session_trace_id':session,'dossier_trace_id':dossier,'started_monotonic_ns':start*10**9}
        r.update({k:v*10**9 for k,v in zip(names,final)})
        if error:r['error']='controlled failure'
        else:
            r['verdict']='OPEN'
            r.update({k:v*10**9 for k,v in zip(('dossier_append_lock_requested_monotonic_ns',
                'dossier_append_lock_acquired_monotonic_ns','dossier_append_finished_monotonic_ns'),append)})
        return r

    def second(self):
        return self.pub('other','e',start=1,append=(5,8,9),final=(9,10,10,11,13))

    def model(self,start,end,call,name,dossier,session='s'):
        r=self.row(start,end,call,session=session)
        r['trace'].update(candidate=name,dossier_id=dossier)
        return r

    def test_publication_union_overlap_and_worker_wait_separate(self):
        calls=[self.model(0,1,'a','case','d'),self.model(1,5,'b','other','e'),
               self.model(6,10,'c',None,None)]
        got=attribution(calls,[self.pub(),self.second()])['publication_attribution']
        s=got['sessions']['s']
        self.assertEqual(s['status'],'OBSERVED_PUBLICATION_INTERVALS')
        self.assertEqual(s['valid_publications'],2)
        self.assertEqual(s['ledger_persist_union_seconds'],5)
        self.assertEqual(s['worker_lock_wait_aggregate_seconds'],6)
        self.assertEqual(s['worker_lock_wait_union_seconds'],6)
        self.assertEqual(s['ledger_model_request_overlap_seconds'],2)
        self.assertEqual(s['ledger_or_model_request_union_seconds'],12)
        self.assertEqual(s['matched_candidate_attempt_identities'],2)

    def test_legacy_and_unmatched_only_not_fabricated(self):
        calls=[{'seconds':4},self.model(1,2,'unmatched','new','unpublished')]
        got=attribution(calls,[{'name':'case','seconds':1}])['publication_attribution']
        self.assertEqual(got['legacy_publication_rows_without_intervals'],1)
        s=got['sessions']['s']
        self.assertEqual(s['valid_publications'],0)
        self.assertEqual(s['observed_candidate_attempt_identities_without_valid_publication'],1)
        self.assertNotIn('ledger_persist_union_seconds',s)
        self.assertEqual(s['status'],'NO_VALID_PUBLICATION_INTERVALS')
        self.assertNotIn('publication_attribution',attribution(calls))

    def test_error_publication_no_append_still_counted(self):
        p=self.pub(error=True)
        got=attribution([], [p])['publication_attribution']['sessions']['s']
        self.assertEqual(got['error_publications'],1)
        self.assertEqual(got['valid_publications'],1)
        self.assertEqual(got['worker_lock_wait_aggregate_seconds'],1)
        self.assertEqual(got['publication_identities_without_candidate_attempt'],1)

    def test_bad_intervals_and_incomplete_identity_not_counted(self):
        for invalid in (
            {'ledger_persist_finished_monotonic_ns':True},
            {'ledger_persist_started_monotonic_ns':-1},
            {'dossier_append_finished_monotonic_ns':99*10**9},
            {'dossier_trace_id':None},
            {'publication_clock_version':'future'},
            {'dossier_append_lock_requested_monotonic_ns':None},
        ):
            with self.subTest(invalid=invalid):
                p=self.pub();p.update(invalid)
                got=attribution([], [p])['publication_attribution']
                self.assertEqual(got['invalid_publication_rows'],1)
                if 's' in got['sessions']:
                    self.assertNotIn('ledger_persist_union_seconds',got['sessions']['s'])

    def test_duplicates_cross_scope_and_overlap_refuse_session_metrics(self):
        for calls,pubs in (
            ([],[self.pub(),self.pub()]),
            ([],[self.pub(),self.pub('other','e')]),
            ([self.model(0,1,'a','not-case','d')],[self.pub()]),
            ([self.model(0,1,'a','case','d')]*2,[self.pub()]),
        ):
            with self.subTest(calls=calls,pubs=pubs):
                got=attribution(calls,pubs)['publication_attribution']['sessions']['s']
                self.assertEqual(got['status'],'INVALID_SESSION_PUBLICATION_ATTRIBUTION')
                self.assertNotIn('ledger_persist_union_seconds',got)

    def test_malformed_model_receipt_or_out_of_window_is_not_silently_joined(self):
        malformed=self.model(0,1,'a','case','d')
        malformed['attempt']=True
        for calls in ([malformed], [self.model(0,2,'outside','case','d')]):
            got=attribution(calls,[self.pub()])['publication_attribution']['sessions']['s']
            self.assertEqual(got['status'],'INVALID_SESSION_PUBLICATION_ATTRIBUTION')
            self.assertEqual(got['valid_publications'],0)
            self.assertNotIn('ledger_persist_union_seconds',got)
        partial=self.pub('other','e'); partial['ledger_persist_finished_monotonic_ns']=None
        got=attribution([], [self.pub(),partial])['publication_attribution']
        self.assertEqual(got['invalid_publication_rows'],1)
        self.assertEqual(got['sessions']['s']['status'],'INVALID_SESSION_PUBLICATION_ATTRIBUTION')

    def test_malformed_duration_is_explicit_not_nan_or_reconstructed(self):
        got=attribution([{'seconds':'NaN'}, {'seconds':3}, []], [])
        self.assertEqual(got['recorded_attempts_aggregate_seconds'],3)
        self.assertEqual(got['invalid_reported_duration_rows'],2)
        self.assertEqual(got['publication_attribution']['invalid_model_attempt_rows'],1)


    def test_sessions_separate_even_when_clock_and_dossier_id_match(self):
        got=attribution([], [self.pub(),self.pub(session='t')])['publication_attribution']['sessions']
        self.assertEqual(set(got),{'s','t'})
        self.assertEqual([got[k]['ledger_persist_union_seconds'] for k in ('s','t')],[3,3])

if __name__=='__main__':
    unittest.main()
