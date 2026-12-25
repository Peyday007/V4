import copy
import unittest
import investigation as inv


class TopicRouting(unittest.TestCase):
    def test_known_topics_use_ordinary_web_and_preserve_query(self):
        q={'kind':'legal','phrase':'US state anti‑kickback statutes venue referral commissions',
           'to_learn':'whether venues can legally pay third-party referral in each relevant state'}
        old=copy.deepcopy(q)
        self.assertEqual(inv.tidy_searches([q],set(),5),[
            {'kind':'web','phrase':'US state anti-kickback statutes venue referral commissions',
             'to_learn':q['to_learn']}])
        self.assertEqual(q,old)

    def test_dedup_and_limit_uses_actual_web_key(self):
        q={'kind':'cost','phrase':'average customer acquisition cost for event venue referral partners',
           'to_learn':'marketing cost for paying venue partner'}
        done=set()
        self.assertEqual(len(inv.tidy_searches([q,q],done,1)),1)
        self.assertEqual(inv.tidy_searches([q],done,5),[])

    def test_unclear_unknown_or_overlong_topics_not_routed(self):
        base={'kind':'legal','phrase':'venue referral terms Detroit','to_learn':'check venue referral restrictions'}
        bad=[dict(base,kind='paid_api'),dict(base,phrase='https://example.com/a'),
             dict(base,to_learn=''),dict(base,phrase='a '*100),
             dict(base,decision_target='invented_target'),dict(base,phrase=[])]
        self.assertEqual(inv.tidy_searches(bad,set(),5),[])

    def test_rescue_does_not_displace_existing_valid_query(self):
        alias={'kind':'cost','phrase':'venue referral acquisition costs','to_learn':'cost'}
        valid={'kind':'web','phrase':'venue referral buyer','to_learn':'buyer'}
        self.assertEqual(inv.tidy_searches([alias,valid],set(),1),
                         inv.tidy_searches([valid],set(),1))
