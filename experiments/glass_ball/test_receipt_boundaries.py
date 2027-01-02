"""Offline producer -> review -> readiness boundaries. No paid or external calls."""
import hashlib
import unittest
import research_preflight as pf


def packet(targets=('price',), *, own=True, linked=True, decision='ANSWERS_QUESTION'):
    text = 'The property manager pays $300 per completed installation.'
    page = dict(url='https://example.invalid/a', text=text, text_sha256=hashlib.sha256(text.encode()).hexdigest())
    rows = [dict(candidate='installation', kind='web', phrase='installation payment', decision_target=t,
                 url=page['url'], text_sha256=page['text_sha256']) for t in targets]
    bundle = dict(pages=[page], candidate_pages={'installation':[page['url']] if linked else []},
                  question_screen_receipts=[dict(r, own_question=own) for r in rows])
    response = dict(protocol='gb2_decision_preflight_review_v1',bundle_fingerprint=pf.fingerprint(bundle),
                    decisions=[dict(r,quote=text,reason='The source names the paying party.',decision=decision) for r in rows])
    return bundle, response


class Admission(unittest.TestCase):
    def test_one_candidate_is_one_slot(self):
        bundle, response = packet(('price','payment_timing'))
        self.assertEqual(pf.validate_decision_readiness(bundle,response),1)
        self.assertRaises(ValueError,pf.require_decision_readiness,bundle,2,response)

    def test_shared_source_not_own_question(self):
        self.assertRaises(ValueError,pf.validate_decision_readiness,*packet(own=False))

    def test_source_unlinked(self):
        self.assertRaises(ValueError,pf.validate_decision_readiness,*packet(linked=False))

    def test_unsupported_decision(self):
        self.assertRaises(ValueError,pf.validate_decision_readiness,*packet(decision='PENDING_REVIEW'))

    def test_exact_minimum(self):
        bundle, response = packet()
        try:
            count = pf.require_decision_readiness(bundle,1,response)
        except ValueError as exc:
            self.fail(f'Exact minimum must pass: {exc}')
        self.assertEqual(count,1)

    def test_negative_evidence_preserved(self):
        self.assertEqual(pf.validate_decision_readiness(*packet(decision='CONTRADICTS_ASSUMPTION')),1)

    def test_truncated_quote(self):
        bundle, response = packet()
        response['decisions'][0]['quote']='The property'
        self.assertRaises(ValueError,pf.validate_decision_readiness,bundle,response)

    def test_missing_digest(self):
        import step2_public_prepare as step
        question = dict(kind='web',phrase='price',decision_target='price',candidates=['one'])
        key = pf.fingerprint(question)
        plan = dict(queries=[question])
        for digest, expected in [(None,set()),('',set()),('a'*64,{key})]:
            row = dict(question,candidate='one',text_sha256=digest)
            self.assertEqual(step.readable_queries(plan,[dict(plan,source_checks=[row])]),expected)

    def test_review_context(self):
        bundle, response = packet()
        self.assertEqual(pf.validate_decision_readiness(bundle,response),1)
        # Text, quoted price and question unchanged. Only the bundle context differs.
        self.assertRaises(ValueError,pf.validate_decision_readiness,
                          dict(bundle,ledger_fingerprint='f'*64),response)

    def prepare_limit(self, stale=False, foreign=False, fault=None):
        import json, tempfile
        from pathlib import Path
        from unittest.mock import patch
        import step2_public_prepare as step
        question = dict(kind='web',phrase='price',decision_target='price',candidates=['one'])
        plan = dict(queries=[question], candidates=[dict(name='one')],
                    commercial_screening={'one':dict(dimensions=[1]*20)})
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            raw = json.dumps(dict(investigations=dict(candidates={'one':{}}))).encode()
            (root/'public-research-state.json').write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest()
            catalog = hashlib.sha256(Path('research-tick.json').read_bytes()).hexdigest()
            status = dict(investigations=[dict(name='one')],ledger_sha256=digest,
                          source_catalog_sha256='stale' if stale else catalog)
            (root/'public-research-status.json').write_text(json.dumps(status))
            last = dict(ledger_sha256='foreign' if foreign else digest,
                        routing_sha256=step.routing_hash(plan),authority='UNVERIFIED_FREE_PREPARATION_ONLY',
                        covered_queries=[pf.fingerprint(question)])
            if fault=='route':last['routing_sha256']='different'
            if fault=='authority':last['authority']='not authenticated'
            if fault=='legacy':last.pop('covered_queries')
            if fault=='overlap':plan['candidate_holds']={'one':'hold'}
            if fault=='lost':plan['candidates']=[]
            if fault=='swap':plan['candidates']=[dict(name='different')]
            if fault=='empty':
                plan['candidates']=[]
                raw=json.dumps(dict(investigations=dict(candidates={}))).encode()
                (root/'public-research-state.json').write_bytes(raw)
                status.update(investigations=[],ledger_sha256=hashlib.sha256(raw).hexdigest())
            if fault=='status':status['investigations']=[]
            if fault=='digest':status['ledger_sha256']='stale'
            (root/'public-research-status.json').write_text(json.dumps(status))
            class ReachedCollector(Exception):
                pass
            from contextlib import redirect_stdout
            from io import StringIO
            import gpu_session
            result = dict(decision_evidence_readiness='NOT_VERIFIED',attempted_queries=1,
                          retrieval_errors=[],prepared_candidate_count=1,query_outcomes=[],
                          question_screened_candidate_count=1,question_screen_receipts=[
                              dict(question,own_question=True,candidate='one',text_sha256='b'*64)])
            if fault=='no_pages':result['prepared_candidate_count']=0
            if fault=='no_links':result['question_screen_receipts']=[]
            if fault=='promotion':result['decision_evidence_readiness']='VERIFIED'
            finish = fault in ('promotion','no_pages','no_links','reload','receipt')
            if finish:last['covered_queries']=[]
            with patch.object(pf,'prepare_plan',return_value=plan), \
                 patch.object(pf,'collect',side_effect=None if finish else ReachedCollector,return_value=result) as collect, \
                 patch.object(gpu_session,'load_prepared',return_value={}), redirect_stdout(StringIO()):
                try:
                    step.prepare(root,root/'out',None,history=({},last,None),
                                 packet=root/'packet' if fault=='reload' else None)
                    return 'receipt'
                except ReachedCollector:
                    return collect.call_args.kwargs['max_queries']
                except ValueError as exc:
                    if 'catalog changed' in str(exc) and not collect.called:
                        return 'catalog rejected'
                    raise
            self.fail('neither rejected nor collected')

    def test_foreign_history(self):
        self.assertEqual(self.prepare_limit(foreign=True),1)
        self.assertEqual(self.prepare_limit(),0)

    def test_catalog(self):
        self.assertEqual(self.prepare_limit(stale=True),'catalog rejected')
        self.assertEqual(self.prepare_limit(),0)

    def test_routing_contract(self):
        for fault in ('route','authority','legacy'):
            with self.subTest(fault=fault):
                self.assertEqual(self.prepare_limit(fault=fault),1)
        for fault, message in (
            ('digest','does not describe'), ('empty','exactly one'),('lost','exactly one'),
            ('swap','exactly one'), ('overlap','exactly one'), ('status','disagree'), ('promotion','cannot authorize'),
            ('reload','changed on reload'), ('no_pages','no readable'), ('no_links','no readable')):
            with self.subTest(fault=fault), self.assertRaisesRegex(ValueError,message):
                self.prepare_limit(fault=fault)
        self.assertEqual(self.prepare_limit(fault='receipt'),'receipt')

    def test_malformed_reviews(self):
        b,r = packet()
        with self.assertRaisesRegex(ValueError,'NOT_VERIFIED'):
            pf.require_decision_readiness(b,1)
        for invalid in (None, dict(r,protocol='obsolete')):
            self.assertRaises(ValueError,pf.validate_decision_readiness,b,invalid)
        for override in (dict(quote='A statement not in the source'),dict(quote=None),
                         dict(reason='vague'),dict(reason=None)):
            response = dict(r,decisions=[dict(r['decisions'][0],**override)])
            self.assertRaises(ValueError,pf.validate_decision_readiness,b,response)
        for changed in (dict(b,candidate_pages={}),
                        dict(b,pages=[dict(b['pages'][0],text=b['pages'][0]['text']+' altered')]),
                        dict(b,pages=[dict(b['pages'][0],text=None)])):
            self.assertRaises(ValueError,pf.validate_decision_readiness,changed,
                              dict(r,bundle_fingerprint=pf.fingerprint(changed)))

    def test_award_snapshot(self):
        b,r = packet()
        row=b['question_screen_receipts'][0]
        row['kind']=r['decisions'][0]['kind']='contracts'
        page=b['pages'][0]
        for hit,valid in [(dict(page,kind='contracts'),True),(dict(page,kind='web'),False),
                          (dict(page,kind='contracts',text=None),False),
                          (dict(page,kind='contracts',text='A different award.'),False)]:
            b['search_cache']=[dict(kind='contracts',phrase=row['phrase'],hits=[hit])]
            r['bundle_fingerprint']=pf.fingerprint(b)
            if valid:
                self.assertEqual(pf.validate_decision_readiness(b,r),1)
            else:
                self.assertRaises(ValueError,pf.validate_decision_readiness,b,r)

    def test_exact_quote_and_reason_minimum(self):
        b,r = packet()
        item = r['decisions'][0]
        item.update(quote='The property manager pays', reason='It identifies the payer.')
        self.assertEqual(pf.validate_decision_readiness(b,r),1)
        for field in ('quote','reason'):
            shorter = dict(item)
            shorter[field] = ' '.join(item[field].split()[:3])
            self.assertRaises(ValueError,pf.validate_decision_readiness,b,dict(r,decisions=[shorter]))
