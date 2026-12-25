"""No retrieval/model/market calls: actual ledger replay + controlled negatives."""
import copy
import json
import os
import unittest
from pathlib import Path
import investigation as inv
import research_preflight as pre
from test_decision_search import apartment, ledger

ACTUAL=Path(os.environ.get('GOAL4_REAL_LEDGER','/nonexistent'))

def parked():
    c,d=apartment('PARKED')
    d['reason']='No source evidence for the retained question.'
    d['frame']['customer']='Homeowners'
    d['result'].update(best=320,worst=100,middle=200)
    q={'kind':'web','phrase':'total person hours 500 square foot mold remediation',
       'to_learn':'actual total person-hours for a job this size'}
    d['model']['next_searches']=[q]
    old=inv.tidy_searches([q],set(),1)[0]
    d['rounds']=[{'searches':[old],'pages':[],
                  'source_pipeline':{'status':'NO_RELEVANT_EVIDENCE','new_findings':0}}]
    return c,d,old


class QueryScopeRepair(unittest.TestCase):
    def test_exact_failed_truncated_question_recovered_identically_in_cpu_and_investigation(self):
        c,d,old=parked()
        q=inv.prior_decision_query(c,[d])
        self.assertEqual(q['phrase'],'total person hours 500 square foot mold remediation')
        self.assertEqual(q['query_scope_repair']['previous_phrase'],old['phrase'])
        self.assertNotIn('decision_target',q)
        self.assertEqual(pre.prepare_plan(ledger(c,[d]))['queries'][0]['phrase'],q['phrase'])
        self.assertEqual(inv.choose(ledger(c,[d]),lambda *_:self.fail('single known recovery should not ask chooser'),1),[c['name']])
        seen=[]
        class Offline:
            def search(self,query):
                seen.append(query);return []
        # No actual retrieval or inference. Stop just after the queued source question.
        inv.investigate(c,[d],lambda *_:self.fail('unexpected model call'),Offline(),str,
                        time_left=lambda:300 if not seen else 0,max_rounds=1)
        self.assertEqual(seen,[q])
    def test_no_recovery_after_success_or_unmatched_intent_or_terminal(self):
        c,d,old=parked()
        for status,n in [('NEW_EVIDENCE',1),('RETRIEVAL_FAILED',0),('EXTRACTION_FAILED',0),('NO_SOURCE_RESULTS',1)]:
            a=copy.deepcopy(d);a['rounds'][0]['source_pipeline']={'status':status,'new_findings':n}
            self.assertIsNone(inv.prior_decision_query(c,[a]),status)
        a=copy.deepcopy(d);a['model']['next_searches'][0]['to_learn']='changed transaction question'
        self.assertIsNone(inv.prior_decision_query(c,[a]))
        for terminal in ('ABANDONED','READY_TO_COMPARE'):
            a=copy.deepcopy(d);a['verdict']=terminal
            self.assertIsNone(inv.prior_decision_query(c,[a]))
    def test_no_guessing_between_ambiguous_origins_or_missing_frame(self):
        c,d,_=parked();a=copy.deepcopy(d)
        a['model']['next_searches'].append(dict(a['model']['next_searches'][0],phrase='total person hours 500 square foot roof cleaning'))
        self.assertIsNone(inv.prior_decision_query(c,[a]))
        a=copy.deepcopy(d);a['frame']['customer']=None
        self.assertIsNone(inv.prior_decision_query(c,[a]))

    def test_actual_full_question_already_attempted_is_not_repeated_even_in_older_dossier(self):
        c,d,old=parked();a=copy.deepcopy(d)
        full=dict(old,phrase='total person hours 500 square foot mold remediation')
        a['rounds'][0]['searches']=[full]
        self.assertIsNone(inv.prior_decision_query(c,[a,d]))
        self.assertIsNone(inv.prior_decision_query(c,[d,a]))
    def test_short_successful_and_other_source_queries_keep_existing_normalization(self):
        c,d,old=parked()
        self.assertEqual(inv.tidy_searches(d['model']['next_searches'],set(),1),[old])
        for phrase in ('short labour cost','x '*100,'https://example.com/x'):
            a=copy.deepcopy(d);a['model']['next_searches'][0]['phrase']=phrase
            self.assertIsNone(inv.prior_decision_query(c,[a]))
        a=copy.deepcopy(d);a['model']['next_searches'][0]['kind']='wage'
        self.assertIsNone(inv.prior_decision_query(c,[a]))
    @unittest.skipUnless(ACTUAL.exists(),'exact actual ledger required')
    def test_exact_historical_parked_cases_have_bounded_nonqualifying_recovery(self):
        state=json.loads(ACTUAL.read_text());b=state['investigations']
        names=['mold_remediation','dog_poop_removal','access_control_system_install','bathtub_refinishing','furniture_restoration','solar_panel_cleaning']
        for n in names:
            c=dict(b['candidates'][n],name=n)
            d=inv.compatible_dossiers(c,b['dossiers'][n])
            self.assertEqual(d[-1]['verdict'],'PARKED')
            q=inv.prior_decision_query(c,d)
            self.assertIn('query_scope_repair',q,n)
            self.assertGreater(len(q['phrase'].split()),5)
            self.assertLessEqual(len(q['phrase']),80)
            self.assertNotIn('decision_target',q)
        self.assertTrue(all(b['dossiers'][n][-1]['verdict']=='PARKED' for n in names))
