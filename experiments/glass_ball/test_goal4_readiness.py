"""Regression for nonempty text being mistaken for ready commercial evidence."""
import unittest
import research_preflight as pre


class OfflineSources:
    errors=[]
    def __init__(self, body):
        self.body=body
    def search(self,q):
        return [{'kind':'web','url':'https://example.test/'+q['phrase'].replace(' ','-'),'title':q['phrase'],'snippet':'Price quote'}]
    def read(self,item,parse):
        return self.body


def plan(names):
    candidates=[]
    queries=[]
    for name in names:
        q={'kind':'web','phrase':name.replace('_',' ')+' cost',
           'to_learn':'actual price charged to buyer','decision_target':'price','candidates':[name]}
        candidates.append({'name':name,'price_page':None,'queries':[q]})
        queries.append(q)
    return {'candidates':candidates,'queries':queries,'ledger_fingerprint':'exact'}


class ReadinessScreen(unittest.TestCase):
    def test_six_unrelated_nonempty_pages_are_transport_only(self):
        p=plan(['siding_repair','awning_installation','garage_floor','tree_removal','carpet_cleaning','plumbing'])
        result=pre.collect(p,OfflineSources('An ocean whale migration counts fish every spring.'),str,pages_per_query=1)
        self.assertEqual(result['prepared_candidate_count'],6)
        self.assertEqual(result['transport_ready_candidate_count'],6)
        self.assertEqual(result['question_screened_candidate_count'],0)
        self.assertEqual(result['question_screened_packet_count'],0)
        self.assertIsNone(result['decision_evidence_ready_candidate_count'])
        self.assertEqual(result['decision_evidence_readiness'],'NOT_VERIFIED')
        self.assertEqual(set(result['candidate_pages']),{c['name'] for c in p['candidates']})
        self.assertIn('not evidence',result['question_screen_authority'].lower())
        self.assertRaisesRegex(ValueError,'question-screened',pre.check_counts,result,6,6)

    def test_body_topic_and_question_can_pass_screen_not_admission(self):
        p=plan(['awning_installation'])
        result=pre.collect(p,OfflineSources('An awning installation cost is $500 for the advertised installation only.'),str,pages_per_query=1)
        self.assertEqual(result['transport_ready_candidate_count'],1)
        self.assertEqual(result['question_screened_candidate_count'],1)
        self.assertEqual(result['question_screened_packet_count'],1)
        self.assertIsNone(result['decision_evidence_ready_candidate_count'])
        receipt=result['question_screen_receipts'][0]
        self.assertEqual(receipt['candidate'],'awning_installation')
        self.assertEqual(receipt['decision_target'],'price')
        self.assertEqual(receipt['status'],'LEXICAL_MATCH_ONLY')
        self.assertTrue(receipt['text_sha256'])
        pre.check_counts(result,1,1)

    def test_dedup_query_keeps_distinct_candidate_question_identity(self):
        q={'kind':'web','phrase':'garage floor permit cost','candidates':['garage_floor','siding_repair']}
        p={'candidates':[{'name':'garage_floor','queries':[dict(q,to_learn='permit for garage floor',decision_target='permit')]},
                         {'name':'siding_repair','queries':[dict(q,to_learn='siding unit purchase',decision_target='buyer_price')]}],
           'queries':[q],'ledger_fingerprint':'exact'}
        result=pre.collect(p,OfflineSources('Garage floor permit cost is $50.'),str,pages_per_query=1)
        self.assertEqual(result['transport_ready_candidate_count'],2)
        self.assertEqual(result['question_screened_candidate_count'],1)
        receipts={r['candidate']:r for r in result['question_screen_receipts']}
        self.assertEqual(receipts['siding_repair']['decision_target'],'buyer_price')
        self.assertEqual(receipts['siding_repair']['status'],'NO_LEXICAL_MATCH')
        self.assertEqual(receipts['garage_floor']['decision_target'],'permit')
