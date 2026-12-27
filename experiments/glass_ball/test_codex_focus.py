import copy
import json
import tempfile
import unittest
from pathlib import Path
import research_preflight as pre
import gpu_session

class Focus(unittest.TestCase):
    def setUp(self):
        self.state={'investigations':{'candidates':{'venue':{'origin':'existing_ledger'},'other':{'price_page':'https://example.org/price'}},'dossiers':{},'decisions':[]}}
        self.question={'kind':'web','phrase':'venue referral commission payment terms','to_learn':'What commission is paid after an event?','decision_target':'dimension_cash_timing'}
        self.manifest={'protocol':'gb2_codex_focus_v1','ledger_fingerprint':pre.fingerprint(self.state),'focus':{'venue':{'question':self.question,'sources':[{'url':'https://example.com/venue','observation':'lead only'}]}}}
    def test_exact_scope_retains_full_index_without_requiring_old_price_gate(self):
        original=copy.deepcopy(self.state)
        p=pre.prepare_plan(self.state,focus=self.manifest)
        self.assertEqual(self.state,original)
        self.assertEqual(set(p['commercial_screening']),{'venue','other'})
        self.assertEqual(p['focus']['names'],['venue'])
        self.assertEqual(p['candidates'][0]['queries'],[self.question])
        self.assertEqual(p['prepared_candidate_count'],0)
        modified=copy.deepcopy(self.state);modified['investigations']['decisions'].append({'new':True})
        with self.assertRaisesRegex(ValueError,'exact starting ledger'): pre.prepare_plan(modified,focus=self.manifest)
    def test_source_lead_actually_collected_even_when_search_empty(self):
        p=pre.prepare_plan(self.state,focus=self.manifest)
        class Source:
            errors=[]
            def search(self,q):return []
            def read(self,page,parse):return 'Venue pays referral commission only after event completion.'
        bundle=pre.collect(p,Source(),str,max_queries=1)
        self.assertEqual(bundle['prepared_candidate_count'],1)
        self.assertEqual(bundle['candidate_pages'],{'venue':['https://example.com/venue']})
        receipt=bundle['question_screen_receipts'][0]
        self.assertTrue(receipt['own_question'])
        self.assertEqual(receipt['decision_target'],self.question['decision_target'])
        self.assertEqual(bundle['decision_evidence_readiness'],'NOT_VERIFIED')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'p.json';path.write_text(json.dumps(bundle))
            self.assertEqual(gpu_session.load_prepared(path,self.state)['focus']['names'],['venue'])
            bundle['focus']['names'].append('other');path.write_text(json.dumps(bundle))
            with self.assertRaises(ValueError):gpu_session.load_prepared(path,self.state)
    def test_an_evaluation_asks_without_the_newer_answers_and_nothing_else_may(self):
        when='2026-12-25T19:00:00+00:00'
        state=copy.deepcopy(self.state)
        old={'finished_at':'2026-12-25T18:59:59.9+00:00'};new={'finished_at':'2026-12-25T19:00:00.1+00:00'}
        state['investigations']['dossiers']={'venue':[old,new],'other':[new]}
        kept=copy.deepcopy(state)
        got=pre.before(state,when)
        self.assertEqual(state,kept)
        self.assertEqual(got['investigations']['dossiers'],{'venue':[old]})
        for bad in (None,'2026-12-25','2026-12-25T19:00:00Z'):
            with self.assertRaises(ValueError):pre.before(state,bad)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'p.json';path.write_text(json.dumps({'focus':{'names':['venue'],'evaluate_before':when}}))
            self.assertEqual(gpu_session.evaluation_ledger(path,state,'evaluate'),got)
            with self.assertRaisesRegex(ValueError,'evaluation only'):gpu_session.evaluation_ledger(path,state,'research')
            path.write_text(json.dumps({'focus':{'names':['venue']}}))
            self.assertIs(gpu_session.evaluation_ledger(path,state,'research'),state)
        self.assertIs(gpu_session.evaluation_ledger(None,state,'research'),state)
    def test_wider_cpu_and_review_bounded_focus(self):
        state=copy.deepcopy(self.state)
        state['investigations']['candidates']={f'case{i}':{} for i in range(37)}
        m=copy.deepcopy(self.manifest)
        m['ledger_fingerprint']=pre.fingerprint(state)
        m['focus']={f'case{i}':copy.deepcopy(self.manifest['focus']['venue']) for i in range(36)}
        self.assertEqual(len(pre.focus_entries(state,m)),36)
        m['focus']['case36']=copy.deepcopy(m['focus']['case0'])
        with self.assertRaises(ValueError):pre.focus_entries(state,m)
    def test_review_question_fits_exact_protected_export(self):
        self.question['to_learn']='x'*501
        with self.assertRaisesRegex(ValueError,'invalid material decision question'):pre.focus_entries(self.state,self.manifest)
        self.question['to_learn']='x'*500
        self.assertEqual(len(pre.focus_entries(self.state,self.manifest)),1)
    def test_unknown_name_and_nonpublic_lead_refused(self):
        m=copy.deepcopy(self.manifest);m['focus']['absent']=m['focus']['venue']
        with self.assertRaises(ValueError):pre.prepare_plan(self.state,focus=m)
        m=copy.deepcopy(self.manifest);m['focus']['venue']['sources'][0]['url']='https://user:secret@example.com'
        with self.assertRaises(ValueError):pre.prepare_plan(self.state,focus=m)

if __name__=='__main__':unittest.main()
