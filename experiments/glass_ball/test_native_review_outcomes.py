"""Controlled receipt controls only; not authenticated commercial evidence."""
import base64
import copy
import hashlib
import json
import unittest
from datetime import datetime,timezone
from unittest.mock import patch

import native_review_outcomes as outcomes
import runtime
import research_preflight as pre
import native_direct_preflight as direct
from reviewed_source_priority import KEYS, digest, fingerprint, FREE_PREP_AUTHORITY
import test_native_direct_preflight as fixture_direct
from test_exclusive_task_preflight import fixture, refresh
import exclusive_task_preflight as adapter


class ReviewOutcomeTests(unittest.TestCase):
    def setUp(self):
        f=fixture_direct.NativeDirectPreflightTest();f.setUp()
        self.state,self.catalog,self.task,self.native_request=f.state,f.catalog,f.task,f.request
        self.state['claims']={}
        self.state['investigations']['dossiers'][f.name]=[{'economic_profile':'transaction_specific',
            'frame':{'customer':'Fixture buyer','job':'Fixture job','business':'Fixture business'}}]
        self.name=f.name
        with patch.object(runtime,'decisive_source_request',return_value=self.native_request):
            self.direct=direct.retained_direct_task(self.state,self.task,self.catalog)
        self.f=fixture()
        request=self.f['source_request']; response=self.f['source_response']; summary=self.f['source_summary']
        q=request['batches'][0][0]
        query=self.direct['query'];frame=self.direct['frame'];source=self.direct['direct_source']
        q.update(candidate=self.name,kind=query['kind'],phrase=query['phrase'],decision_target=query['decision_target'],
                 question=query['to_learn'],source_kind=source['kind'],url=source['url'],buyer=frame['customer'],transaction=frame['job'])
        q['id']=fingerprint([q[k] for k in KEYS])
        response['responses'][0]['decisions'][0].update(id=q['id'],decision='INSUFFICIENT',quote='',reason='Controlled insufficient source.')
        request['ledger_fingerprint']=summary['ledger_fingerprint']=pre.fingerprint(self.state)
        summary.update(authority=FREE_PREP_AUTHORITY,gate_mode='NATIVE_CPU_PREPARE_ONLY',
                       rental_authorized=False,paid_ready=0,accepted=[],ready_candidate_count=0,
                       gate_status='INSUFFICIENT_DECISION_EVIDENCE')
        now=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        request['issued_at']=now
        ctx={'GITHUB_RUN_ID':'1','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':'a'*40}
        request['context']=response['context']=summary['run_context']=ctx
        summary['reviewer_identity'].update(created_at=now,id=42,reviewer_id=364682195,issue=1781)
        refresh(self.f)

    def retain(self):
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[self.task]})),patch.object(runtime,'decisive_source_request',return_value=self.native_request):
            return outcomes.retain(self.state,self.catalog,self.f['source_request'],self.f['source_response'],self.f['source_summary'])

    def row(self):
        return next(r for r in runtime.catalog_with_discovered(self.state,self.catalog) if r['url']==self.task['root'])

    def test_only_exact_insufficient_review_consumes_current_scope(self):
        before=copy.deepcopy(self.state);out,records=self.retain()
        self.assertEqual(before,self.state);self.assertEqual(len(records),1)
        self.assertEqual(out['claims'],before['claims']);self.assertEqual(out['cycles'],before['cycles'])
        self.assertEqual(out['investigations'],before['investigations'])
        key=outcomes.scope_key(out,self.row())
        self.assertIn(key,outcomes.insufficient_scopes(out))
        # A different unit and a different source question/lead revision are fresh.
        changed=copy.deepcopy(out);changed['investigations']['dossiers'][self.name][0]['frame']['job']='Different unit'
        self.assertNotIn(outcomes.scope_key(changed,self.row()),outcomes.insufficient_scopes(changed))
        changed=copy.deepcopy(out);next(iter(changed['public_discovery_leads'].values()))['title']='New source metadata'
        self.assertNotIn(outcomes.scope_key(changed,self.row()),outcomes.insufficient_scopes(changed))
        self.assertIsNone(outcomes.scope_key(out,dict(self.row(),question='Different question?')))

    def test_wrong_or_missing_review_scope_cannot_consume(self):
        for field,value in [('transaction','Different unit'),('buyer','Different buyer'),('url','https://example.org/other'),('question','Different question?')]:
            with self.subTest(field=field):
                self.setUp();q=self.f['source_request']['batches'][0][0];q[field]=value;q['id']=fingerprint([q[k] for k in KEYS])
                self.f['source_response']['responses'][0]['decisions'][0]['id']=q['id'];refresh(self.f)
                out,records=self.retain();self.assertEqual(records,[]);self.assertEqual(out,self.state)

    def test_original_ledger_authority_or_body_identity_mismatch_refuses(self):
        for field,value in [('ledger_fingerprint','0'*64),('authority','NOT_AUTHENTICATED'),('paid_ready',1)]:
            with self.subTest(field=field):
                self.setUp();self.f['source_summary'][field]=value;refresh(self.f)
                with self.assertRaises(ValueError):self.retain()
        self.setUp();self.f['source_request']['quote_window_indexes']={};refresh(self.f)
        with self.assertRaises(ValueError):self.retain()

    def test_review_expiration_reenables_same_source_even_if_title_did_not_change(self):
        out,records=self.retain()
        checked=outcomes.review_time(records[0]['reviewed_at'])
        self.assertIn(records[0]['scope_sha256'],outcomes.insufficient_scopes(out,as_of=checked))
        self.assertNotIn(records[0]['scope_sha256'],outcomes.insufficient_scopes(out,as_of=checked+outcomes.RECHECK_AFTER))
        self.assertEqual(outcomes.insufficient_scopes(out,as_of=checked-outcomes.RECHECK_AFTER),set())

    def test_wrong_review_origin_never_consumes(self):
        self.f['source_summary']['reviewer_identity']['reviewer_id']=123
        refresh(self.f)
        with self.assertRaises(ValueError):self.retain()

    def test_tampered_retention_hash_does_not_suppress(self):
        out,records=self.retain();rid=next(iter(out['native_source_receipt_history']))
        out['native_source_receipt_history'][rid]['source_sha256']='0'*64
        self.assertEqual(outcomes.insufficient_scopes(out),set())

    def make_positive(self,quote='Synthetic price received per unit',decision='ANSWERS_QUESTION'):
        q=self.f['source_request']['batches'][0][0];d=self.f['source_response']['responses'][0]['decisions'][0]
        d.update(id=q['id'],decision=decision,quote=quote,reason='Controlled affirmative source only.')
        self.f['source_summary']['accepted']=[{'candidate':q['candidate'],'question_sha256':q['id'],
            'source_sha256':q['text_sha256'],'quote_sha256':digest(quote),'decision':d['decision']}]
        self.f['source_summary']['ready_candidate_count']=1
        self.f['source_request']['quote_window_indexes']={q['text_sha256']:base64.b64encode(adapter._window(quote,q['text_sha256'])).decode()}
        refresh(self.f)

    def get_positive_work(self):
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[self.task]})),patch.object(runtime,'decisive_source_request',return_value=self.native_request):
            return outcomes.positive_work(self.state,self.catalog,self.f['source_request'],self.f['source_response'],self.f['source_summary'])

    def test_exact_readable_review_positive_does_not_consume(self):
        self.make_positive()
        out,records=self.retain();self.assertEqual(records,[]);self.assertEqual(out,self.state)

    def test_positive_quote_is_reused_without_claim_or_paid_authority(self):
        self.make_positive('Our Marketplace Fee is calculated as a 10% cut from the total amount paid by the Customer for the Services.')
        before=copy.deepcopy(self.state);work=self.get_positive_work()
        self.assertEqual(self.state,before)
        self.assertEqual(len(work['tasks']),1);self.assertEqual(work['unrouted'],[])
        task=work['tasks'][0]
        self.assertEqual(task['native_task_id'],self.task['decision_id'])
        self.assertEqual(task['literal_reference']['percent'],'10')
        self.assertEqual(task['next_action'],'VERIFY_SOURCE_LITERAL_APPLICABILITY_AND_REMAINING_PREREQUISITES')
        self.assertFalse(work['commercial_qualification']);self.assertFalse(work['rental_authorized']);self.assertEqual(work['paid_ready'],0)
        self.assertEqual(work['work_fingerprint'],fingerprint({k:v for k,v in work.items() if k!='work_fingerprint'}))

    def test_contradiction_is_not_extracted_as_affirmative_and_wrong_scope_is_unrouted(self):
        quote='Our Marketplace Fee is calculated as a 10% cut from the total amount paid by the Customer for the Services.'
        self.make_positive(quote,'CONTRADICTS_ASSUMPTION')
        task=self.get_positive_work()['tasks'][0]
        self.assertIsNone(task['literal_reference'])
        self.assertEqual(task['next_action'],'RESOLVE_EXACT_CONTRADICTED_ASSUMPTION')
        q=self.f['source_request']['batches'][0][0];q['buyer']='Different buyer';q['id']=fingerprint([q[k] for k in KEYS])
        self.make_positive(quote)
        work=self.get_positive_work();self.assertEqual(work['tasks'],[])
        self.assertEqual(work['unrouted'][0]['source']['question_id'],q['id'])
        self.assertEqual(work['unrouted'][0]['next_action'],'RESOLVE_EXACT_ORIGINAL_NATIVE_TASK_SCOPE')

    def test_tampered_positive_quote_refused(self):
        self.make_positive();self.f['source_request']['quote_window_indexes']={};refresh(self.f)
        with self.assertRaises(ValueError):self.get_positive_work()

    def test_exact_public_disposition_reproduction_and_fail_closed(self):
        _,records=self.retain()
        req,res,summary=(self.f[k] for k in ('source_request','source_response','source_summary'))
        compact=outcomes._compact(self.state,self.catalog,req,res,summary,records)
        public={'protocol':'gb2_native_reviewed_disposition_summary_v1','authority':'HASH_ONLY_REPLAY_LINK_NOT_QUALIFICATION',
                'direct_insufficient_count':1,'constraint_context_reviewed_count':0,
                'compact_private_sha256':hashlib.sha256(json.dumps(compact,sort_keys=True).encode()).hexdigest(),
                'starting_ledger_sha256':compact['starting_ledger_sha256'],'catalog_sha256':compact['catalog_sha256'],
                'source_request_fingerprint':compact['request_sha256'],'source_response_fingerprint':compact['response_sha256'],
                'source_summary_fingerprint':compact['summary_sha256'],'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[self.task]})),patch.object(runtime,'decisive_source_request',return_value=self.native_request):
            src={'request':req,'response':res,'summary':summary,'disposition':public}
            out,counts=outcomes.retain_public_run(self.state,self.catalog,source=src)
            self.assertEqual(counts,{'source':1,'frame':0})
            self.assertEqual(out['investigations'],self.state['investigations'])
            self.assertIn(outcomes.scope_key(out,self.row()),outcomes.insufficient_scopes(out))
            for k,v in [('compact_private_sha256','0'*64),('direct_insufficient_count',2),('paid_ready',False)]:
                with self.subTest(k=k):
                    bad=dict(src,disposition=dict(public,**{k:v}))
                    with self.assertRaises(ValueError):outcomes.retain_public_run(self.state,self.catalog,source=bad)
            with self.assertRaises(ValueError):outcomes.retain_public_run(self.state,self.catalog,source=src,
                    frame={'request':{'context':{}},'response':{},'origin':{},'reviewed_at':req['issued_at']})


if __name__=='__main__':
    unittest.main()
