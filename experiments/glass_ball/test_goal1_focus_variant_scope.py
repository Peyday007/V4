"""An explicit alternate is not an authorization to relabel prior research."""
import copy
import unittest
from unittest.mock import patch
import research_preflight as pre
from test_decision_search import apartment, ledger
import test_profile_migration_route as migration_fixtures
import investigation as inv

class FocusVariantScope(unittest.TestCase):
    def setUp(self):
        c,d=apartment(); self.name=c['name']; self.state=ledger(c,[d])
        self.frame=copy.deepcopy(d['frame'])
        self.question={'kind':'web','phrase':'verify explicitly scoped provider','to_learn':'What does this exact provider permit?','decision_target':'dimension_platform_permissions'}
        self.manifest={'protocol':'gb2_codex_focus_v1','ledger_fingerprint':pre.fingerprint(self.state),'focus':{self.name:{'question':self.question,'sources':[{'url':'https://example.com/terms'}],'research_frame':copy.deepcopy(self.frame)}}}
    def test_conflicting_explicit_scope_stops_before_preparation_and_keeps_all_inputs(self):
        for k in ('business','customer','job'):
            with self.subTest(field=k):
                m=copy.deepcopy(self.manifest); m['focus'][self.name]['research_frame'][k]='Distinct explicitly supplied '+k
                before=copy.deepcopy((self.state,m))
                with patch('research_preflight.commercial_screen.inventory',side_effect=AssertionError('must stop before building wrong-scope packet')):
                    with self.assertRaisesRegex(ValueError,'FOCUS_ALTERNATE_SCOPE_UNBOUND.*'+self.name):pre.prepare_plan(self.state,focus=m)
                self.assertEqual((self.state,m),before)
    def test_identical_scope_and_whitespace_preserve_routing(self):
        normal=pre.prepare_plan(self.state,focus=self.manifest)
        m=copy.deepcopy(self.manifest); m['focus'][self.name]['research_frame']['customer']='  '+self.frame['customer']+'  '
        spaced=pre.prepare_plan(self.state,focus=m)
        self.assertEqual(normal['candidates'][0]['frame'],spaced['candidates'][0]['frame'])
        self.assertEqual(normal['queries'],spaced['queries'])
        self.assertEqual(normal['focus']['names'],[self.name])
    def test_new_candidate_explicit_scope_remains_unverified(self):
        s=copy.deepcopy(self.state); s['investigations']['dossiers'][self.name]=[]
        m=copy.deepcopy(self.manifest); m['ledger_fingerprint']=pre.fingerprint(s)
        m['focus'][self.name]['research_frame']['customer']='New payer'
        p=pre.prepare_plan(s,focus=m)
        self.assertEqual(p['candidates'][0]['frame']['customer'],'New payer')
        self.assertEqual(p['prepared_candidate_count'],0)
    def test_no_explicit_scope_keeps_prior_behavior(self):
        m=copy.deepcopy(self.manifest); m['focus'][self.name].pop('research_frame')
        self.assertEqual(pre.prepare_plan(self.state,focus=m)['candidates'][0]['frame'],self.frame)
    def test_malformed_explicit_frame_refused(self):
        for f in ([],{'customer':'','job':'one job'},{'customer':'payer','job':None}):
            with self.subTest(frame=f):
                m=copy.deepcopy(self.manifest);m['focus'][self.name]['research_frame']=f
                with self.assertRaisesRegex(ValueError,'INVALID_FOCUS_RESEARCH_FRAME'):pre.focus_entries(self.state,m)

    def test_earlier_complete_scope_cannot_be_relabelled_by_frameless_latest(self):
        s=copy.deepcopy(self.state); later=copy.deepcopy(s['investigations']['dossiers'][self.name][-1]); later.pop('frame')
        s['investigations']['dossiers'][self.name].append(later)
        m=copy.deepcopy(self.manifest);m['ledger_fingerprint']=pre.fingerprint(s)
        m['focus'][self.name]['research_frame']['job']='Another transaction'
        with self.assertRaisesRegex(ValueError,'FOCUS_ALTERNATE_SCOPE_UNBOUND.*'+self.name):pre.focus_entries(s,m)

    def test_first_profile_migration_keeps_frozen_scope_even_without_compatible_dossier(self):
        s,c,d,general=migration_fixtures.ProfileRoute().setup_case();c['origin']='existing_ledger'
        self.assertEqual(inv.compatible_dossiers(c,[d]),[])
        self.assertIsNotNone(inv.profile_migration_origin([d]))
        name=c['name']; m=copy.deepcopy(self.manifest); row=m['focus'].pop(self.name)
        m['focus'][name]=row; m['ledger_fingerprint']=pre.fingerprint(s)
        row['research_frame']=copy.deepcopy(d['frame']); self.assertEqual(set(pre.focus_entries(s,m)),{name})
        row['research_frame']['business']='Alternative role'
        with self.assertRaisesRegex(ValueError,'FOCUS_ALTERNATE_SCOPE_UNBOUND.*'+name):pre.focus_entries(s,m)
        row['research_frame']=copy.deepcopy(d['frame']); invalid=copy.deepcopy(d)
        invalid.update(economic_profile='transaction_specific',automatic_cost_profile_migration={'origin_sha256':'unbound'},model=general)
        s['investigations']['dossiers'][name].append(invalid)
        self.assertIsNone(inv.profile_migration_origin([d,invalid]))
        m['ledger_fingerprint']=pre.fingerprint(s)
        with self.assertRaisesRegex(ValueError,'FOCUS_PRIOR_SCOPE_INVALID.*'+name):pre.focus_entries(s,m)

if __name__=='__main__':unittest.main()
