"""Controlled continuation controls; not authenticated research or commercial proof."""
import copy
import unittest
from datetime import timedelta
from unittest.mock import patch

import native_continuation_overlay as overlay
import native_selection_clock as clock
import native_review_outcomes as review
import native_frame_replay as frame
import native_transport_replay as transport
from reviewed_source_priority import fingerprint
import test_native_source_resume as fixtures
import test_native_review_outcomes as review_fixtures
import test_native_frame_replay as frame_fixtures
import test_native_transport_replay as transport_fixtures
import runtime
import research_preflight as pre

ORIGIN={'run_id':'100','run_attempt':'1','producer_sha':'a'*40,'artifact_id':42,'artifact_sha256':'b'*64,'completed_at':'2026-12-26T07:00:00Z'}
AT='2026-12-26T06:55:00Z'

class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.Resume();self.f.setUp()
        self.base=self.f.state;self.catalog=self.f.catalog
        self.f.receipt['provider_errors']=[{'provider':'bing_rss','error':'Provider transport error; source contents unknown.'}]
        self.out=self.f.run_resume()

    def make(self,state=None,**kwargs):
        return overlay.export(self.base,self.catalog,self.out if state is None else state,
                              origin=kwargs.pop('origin',ORIGIN),selection_at=kwargs.pop('selection_at',AT),**kwargs)

    def test_discovery_overlay_exact_roundtrip(self):
        m=self.make()
        self.assertEqual(overlay.restore(self.base,self.catalog,m,expected_sha256=fingerprint(m)),self.out)
        self.assertNotIn('claims',m['maps']);self.assertNotIn('investigations',m['maps'])
        self.assertEqual(m['generation'],1);self.assertFalse(m['commercial_qualification'])

    def test_cumulative_predecessor_exact_second_run(self):
        old=self.make()
        run=dict(ORIGIN,run_id='101',artifact_id=43,completed_at='2026-12-26T07:10:00Z')
        newer=self.make(previous=old,expected_previous_sha256=fingerprint(old),origin=run,selection_at='2026-12-26T07:05:00Z')
        self.assertEqual(newer['generation'],2);self.assertEqual(newer['previous_checkpoint_sha256'],fingerprint(old))
        self.assertEqual(newer['previous_state_sha256'],fingerprint(self.out))
        self.assertEqual(newer['maps'],old['maps'])
        for changed in ('badpin','same','missing','oldtime'):
            args={'previous':old,'expected_previous_sha256':fingerprint(old),'origin':run,'selection_at':'2026-12-26T07:05:00Z'}
            if changed=='badpin':args['expected_previous_sha256']='0'*64
            if changed=='same':args['origin']=ORIGIN
            if changed=='missing':args['previous']=None
            if changed=='oldtime':args['selection_at']=AT
            with self.subTest(changed=changed),self.assertRaises(ValueError):self.make(**args)

    def test_refuse_fact_changes_or_unbound_metadata(self):
        for case in ('claims','candidate','extra_quote','lead','search','drop'):
            state=copy.deepcopy(self.out)
            if case=='claims':state['claims']['new']={'pretend':'fact'}
            if case=='candidate':state['investigations']['candidates']['new']={}
            if case=='extra_quote':
                r=next(iter(state['native_source_receipt_history'].values()));r['raw_quote']='not approved'
            if case=='lead':next(iter(state['public_discovery_leads'].values()))['title']='different'
            if case=='search':next(iter(state['search_receipts'].values()))['attempts']=10
            if case=='drop':state['native_source_receipt_history']={}
            with self.subTest(case=case),self.assertRaises(ValueError):self.make(state)

    def test_wrong_catalog_manifest_or_state_held(self):
        m=self.make()
        with self.assertRaises(ValueError):overlay.restore(self.base,[],m,expected_sha256='0'*64)
        with self.assertRaises(ValueError):overlay.restore(self.base,[{'bad':True}],m,expected_sha256=fingerprint(m))
        m['state_sha256']='0'*64
        with self.assertRaises(ValueError):overlay.restore(self.base,self.catalog,m,expected_sha256=fingerprint(m))

    def test_discovery_transport_history_and_no_review(self):
        f=self.f
        bundle=dict(f.bundle,native_only=True,native_direct_transport_outcomes=[])
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.request),patch.object(pre,'prepare_plan',return_value={'native_decisive_source_tasks':[{'task_id':f.task['decision_id'],'status':'UNSCOPED_SOURCE_TRANSPORT_ONLY'}]}):
            receipt=transport.export(f.state,f.catalog,bundle)
            out=transport.retain(f.state,f.catalog,receipt,ORIGIN)
        m=self.make(out);self.assertEqual(overlay.restore(self.base,self.catalog,m,expected_sha256=fingerprint(m)),out)

class HistoricalClockTests(unittest.TestCase):
    def test_source_review_exact_expiry_and_scope_reset(self):
        f=review_fixtures.ReviewOutcomeTests();f.setUp();out,records=f.retain()
        rec=records[0];checked=review.review_time(rec['reviewed_at'])
        after=(checked+review.RECHECK_AFTER).strftime('%Y-%m-%dT%H:%M:%SZ')
        with clock.at(after):
            self.assertNotIn(rec['scope_sha256'],review.insufficient_scopes(out))
            with clock.at(rec['reviewed_at']):
                self.assertIn(rec['scope_sha256'],review.insufficient_scopes(out))
            self.assertNotIn(rec['scope_sha256'],review.insufficient_scopes(out))
        self.assertLess(abs((clock.now()-checked).total_seconds()),120)

    def test_frame_selection_uses_original_time_and_next_cycle_expires(self):
        f=frame_fixtures.NativeFrameReplayTests();f.setUp();out,ids=f.retain()
        with clock.at((f.now+timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%SZ')):
            self.assertIsNone(frame.resolve(out,f.row))
            with clock.at(f.stamp):
                self.assertEqual(frame.resolve(out,f.row)['receipt_id'],ids[0])
            self.assertIsNone(frame.resolve(out,f.row))

    def test_clock_rejects_nonstrict_utc_and_resets_on_exception(self):
        for value in ('2026-2-1T07:00:00Z','2026-12-26T07:00:00+00:00','2026-12-26T07:0:00Z',None):
            with self.assertRaises(ValueError):clock.parse(value)
        with self.assertRaises(RuntimeError):
            with clock.at('2000-01-01T00:00:00Z'):raise RuntimeError('fixture')
        self.assertNotEqual(clock.now().year,2000)

if __name__=='__main__':unittest.main()
