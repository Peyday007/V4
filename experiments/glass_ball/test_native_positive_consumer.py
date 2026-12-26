"""Synthetic source-policy fixtures, not market or legal evidence."""
import copy
import hashlib
import unittest
from unittest.mock import patch
import native_positive_consumer as c
import native_review_outcomes as outcomes
import runtime
from reviewed_source_priority import fingerprint
import test_native_review_outcomes as fixture_review

class PositiveConsumerTests(unittest.TestCase):
    def setUp(self):
        f=fixture_review.ReviewOutcomeTests();f.setUp();self.f=f
        # Explicit synthetic conditional requirement; preserve modal and list logic.
        f.make_positive('A special use permit may be required if your event: Expects more than 150 participants Requests donations')
        self.work=f.get_positive_work();self.item=self.work['tasks'][0]
        self.origin=self.item['origin']
        # Simulate exact protected extended pending receipt, not a new fact.
        from native_transport_replay import retain_pending_work
        transport_origin={'run_id':self.origin['run_id'],'run_attempt':self.origin['run_attempt'],
                          'producer_sha':self.origin['producer_sha'],'artifact_id':42,'artifact_sha256':'a'*64,
                          'completed_at':'2026-12-26T06:00:00Z'}
        self.state=retain_pending_work(f.state,self.work,transport_origin)

    def consume(self,state=None,work=None,origin=None):
        f=self.f
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.native_request):
            return c.consume(state or self.state,f.catalog,work or self.work,origin or self.origin)

    def test_literal_conditional_no_inferred_commercial_or_permission(self):
        updated,private=self.consume()
        self.assertEqual({k:v for k,v in updated.items() if k!=c.HISTORY},self.state)
        r=private['results'][0]['literal_reference']
        self.assertEqual(r['modal'],'may be required');self.assertEqual(r['condition_logic'],'UNSPECIFIED')
        self.assertEqual(r['literal_thresholds'],[{'comparison':'more than','count':150,'unit':'participants'}])
        value=next(iter(updated[c.HISTORY].values()))
        self.assertEqual(value['disposition'],'SOURCE_PROPOSITION_EXTRACTED_APPLICABILITY_OPEN')
        self.assertIn('matched_buyer_paid_demand',value['unresolved'])
        self.assertNotIn(self.item['source']['quote'],str(updated[c.HISTORY]))
        self.assertFalse(value['commercial_qualification'])
        self.assertEqual(value['paid_ready'],0)

    def test_tamper_and_wrong_origin_rejected(self):
        work=copy.deepcopy(self.work);work['tasks'][0]['source']['quote']+=' changed'
        work['work_fingerprint']=fingerprint({k:v for k,v in work.items() if k!='work_fingerprint'})
        with self.assertRaises(ValueError):self.consume(work=work)
        origin=dict(self.origin,review_comment_id=999)
        with self.assertRaises(ValueError):self.consume(origin=origin)
        with self.assertRaises(ValueError):self.consume(state=self.f.state)

    def test_extended_replay_consumes_before_next_selection(self):
        import native_transport_replay as transport
        import native_public_replay_runner as runner
        import native_direct_preflight as direct
        import research_preflight as pre
        import json,tempfile
        from pathlib import Path
        f=self.f; req,res,summary=(f.f[k] for k in ('source_request','source_response','source_summary'))
        compact=outcomes._compact(f.state,f.catalog,req,res,summary,[])
        public={'protocol':'gb2_native_reviewed_disposition_summary_v1','authority':'HASH_ONLY_REPLAY_LINK_NOT_QUALIFICATION',
                'direct_insufficient_count':0,'constraint_context_reviewed_count':0,
                'compact_private_sha256':hashlib.sha256(json.dumps(compact,sort_keys=True).encode()).hexdigest(),
                'starting_ledger_sha256':compact['starting_ledger_sha256'],'catalog_sha256':compact['catalog_sha256'],
                'source_request_fingerprint':compact['request_sha256'],'source_response_fingerprint':compact['response_sha256'],
                'source_summary_fingerprint':compact['summary_sha256'],'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        origin={'run_id':self.origin['run_id'],'run_attempt':self.origin['run_attempt'],'producer_sha':self.origin['producer_sha'],
                'artifact_id':42,'artifact_sha256':'b'*64,'completed_at':'2026-12-26T06:00:00Z'}
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.native_request),patch.object(pre,'prepare_plan',return_value={'native_decisive_source_tasks':[{'task_id':f.task['decision_id'],'status':'RETAINED_DIRECT_TRANSPORT'}]}):
            d=direct.retained_direct_task(f.state,f.task,f.catalog,constraint_context=True)
            row=dict(transport._identity(f.state,f.task,d),body_sha256=self.item['source']['source_sha256'],status='READABLE_SCOPED_PENDING_REVIEW')
            receipt={'protocol':transport.PROTOCOL_V2,'authority':transport.AUTHORITY,'ledger_fingerprint':fingerprint(f.state),
                     'catalog_fingerprint':fingerprint(f.catalog),'bundle_fingerprint':req['bundle_fingerprint'],
                     'records':[row],'discovery_receipts':[],'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
            packet={'source':{'request':req,'response':res,'summary':summary,'disposition':public},
                    'frame':None,'transport':{'receipt':receipt,'origin':origin}}
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);paths=[root/(k+'.json') for k in ('ledger','catalog','packet')];hashes=[]
                for path,value in zip(paths,(f.state,{'sources':f.catalog},packet)):
                    raw=json.dumps(value).encode();path.write_bytes(raw);hashes.append(hashlib.sha256(raw).hexdigest())
                result=runner.apply(*paths,root/'out.json',ledger_sha256=hashes[0],catalog_sha256=hashes[1],packet_sha256=hashes[2],
                                    positive_work_out=root/'private.json')
                out=json.loads((root/'out.json').read_bytes())
                self.assertEqual(result['literal_extracted_count'],1)
                self.assertEqual(len(out[c.HISTORY]),1);self.assertEqual(len(out[transport.PENDING]),1)
                self.assertEqual(out['investigations'],f.state['investigations'])
                self.assertNotIn(self.item['source']['quote'],str(out[c.HISTORY]))
                # Original selection predates accepted review. Next task
                # consumption must use the subsequent protected clock.
                from native_selection_clock import now,parse
                from datetime import timedelta
                checked=parse(summary['reviewer_identity']['created_at'])
                original=(checked-timedelta(seconds=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
                next_time=(checked+timedelta(seconds=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
                packet['transport']['origin']['completed_at']=summary['reviewer_identity']['created_at']
                raw=json.dumps(packet).encode();paths[2].write_bytes(raw)
                seen=[];original_consume=c.consume
                def capture(*args,**kwargs):
                    seen.append(now());return original_consume(*args,**kwargs)
                with patch.object(c,'consume',side_effect=capture):
                    runner.apply(*paths,root/'clocked.json',ledger_sha256=hashes[0],catalog_sha256=hashes[1],
                        packet_sha256=hashlib.sha256(raw).hexdigest(),positive_work_out=root/'clocked-private.json',
                        selection_at=original,next_selection_at=next_time)
                self.assertEqual(seen,[parse(next_time)])
                with self.assertRaises(ValueError):
                    runner.apply(*paths,root/'bad-clock.json',ledger_sha256=hashes[0],catalog_sha256=hashes[1],
                        packet_sha256=hashlib.sha256(raw).hexdigest(),positive_work_out=root/'bad-private.json',
                        selection_at=original,next_selection_at=original)
                self.assertFalse((root/'bad-clock.json').exists())

    def test_no_demand_or_cost_inference_from_conditional(self):
        source=copy.deepcopy(self.item['source'])
        source['source_review_decision']='CONTRADICTS_ASSUMPTION'
        self.assertIsNone(c.literal(source))
        source['source_review_decision']='ANSWERS_QUESTION'
        source['quote']='The hypothetical operator will qualify and earn $2,000.'
        self.assertIsNone(c.literal(source))

if __name__=='__main__':unittest.main()
