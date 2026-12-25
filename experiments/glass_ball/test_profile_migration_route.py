"""Exact held-role migration regressions. All commercial amounts in the
controlled positive fixture are synthetic, never observed demand."""
import copy
import unittest
from test_automatic_cost_profile_hold import complete_home_case, frame
from test_preflight_qualification import healthy_dossier
from test_investigation import STAND
import investigation as inv
import qualification as qual
import research_preflight as pre

class NoSource:
    def __init__(self,test): self.test=test
    def search(self,*args,**kwargs):self.test.fail('network not expected before model validation')
    def read(self,*args,**kwargs):self.test.fail('read not expected before model validation')

class ProfileRoute(unittest.TestCase):
    def setup_case(self):
        frozen=frame('A compliance-broker service arranging services.','Arrange one inspection.')
        frozen['biggest_doubt']='Actual broker acquisition cost remains unverified.'
        s=complete_home_case(frozen)
        c=s['investigations']['candidates']['x'];c['name']='x'
        d=s['investigations']['dossiers']['x'][0]
        d['verdict']='OPEN'
        d['rounds']=[{'searches':[{'kind':'web','phrase':'broker rates','decision_target':'revenue'}],
                      'source_pipeline':{'status':'NO_RELEVANT_EVIDENCE'},'pages':[]}]
        # Additional retained source-bound model fixture; it is not a new
        # live cost, direct service frame, nor a verified entrant result.
        control=healthy_dossier()['investigations']['dossiers']['freight'][0]
        d['findings'] += control['findings']
        general=copy.deepcopy(control['model'])
        # Reuse literal fixture receipts, but no assumed cost can fill the
        # decisive unresolved current acquisition charge.
        for r in general['inputs']:
            if r['name']=='acquisition':
                r.update(low=None,high=None,finding_ids=[])
        general['support']['acquisition']['established']=False
        return s,c,d,general

    def test_first_migration_fresh_general_model_fixed_frame_and_scope(self):
        s,c,d,general=self.setup_case()
        before=copy.deepcopy(d); model_calls=[]
        def ask(step,instruction,packet,max_tokens):
            self.assertEqual(step,'model')
            self.assertEqual(instruction,inv.GENERAL_MODEL)
            self.assertEqual(packet['business'],d['frame'])
            self.assertEqual(set(p['id'] for p in packet['findings']),{f['id'] for f in d['findings']})
            self.assertEqual(set(packet['searches_already_run']),{'web: broker rates'})
            self.assertNotIn('previous_model',packet)
            self.assertNotIn('lead_costs_by_trade',packet)
            model_calls.append(step)
            return copy.deepcopy(general)
        result=inv.investigate(c,[d],ask,NoSource(self),str,standing=STAND,
                               time_left=lambda: 0 if model_calls else 1000)
        self.assertEqual(model_calls,['model'])
        self.assertEqual(d,before)
        self.assertEqual(result['economic_profile'],'transaction_specific')
        self.assertEqual(result['frame'],before['frame'])
        self.assertEqual(result['automatic_cost_profile_migration'],inv.profile_migration_receipt(before))
        self.assertNotIn('continues',result)
        self.assertIn('acquisition',result['result']['unknown'])
        self.assertIsNone(result['result']['worst'])
        self.assertFalse(result['result'].get('overheads'))
        self.assertEqual(result['verdict'],'OPEN')  # first valid profile not a repeated standing hold
        self.assertEqual(result['findings'],[])

        # The latest dossier has no new findings: the original source truths
        # remain available through the append-only history and valid receipt.
        prior=[before,result]
        self.assertEqual(inv.compatible_dossiers(c,prior),[result])
        self.assertEqual(inv.profile_migration_origin(prior),before)
        s['investigations']['dossiers']['x']=prior
        planned=pre.prepare_plan(s)['candidates'][0]
        self.assertEqual(set(f['id'] for f in planned['retained_findings']),{f['id'] for f in before['findings']})
        self.assertEqual(qual.review_packets(s),[])
        self.assertIsNone(inv.summary('x',c,[result],source_history=prior)['computed']['worst'])

        # Future cycle reuses only the new transaction-specific model; no
        # reframe, original standing model/challenge, or new costs inserted.
        def stop_any(*a):self.fail('no fresh model call expected with unchanged retained evidence')
        later=inv.investigate(c,prior,stop_any,NoSource(self),str,standing=STAND,time_left=lambda:0)
        self.assertEqual(later['economic_profile'],'transaction_specific')
        self.assertEqual(later['automatic_cost_profile_migration'],result['automatic_cost_profile_migration'])
        self.assertEqual(later['frame'],result['frame'])
        self.assertEqual(later['continues']['finished_at'],result['finished_at'])
        self.assertEqual(later['model'],result['model'])
        self.assertFalse(later['result'].get('overheads'))

    def test_tampered_origin_lineage_blocks_before_model_or_source(self):
        _,c,d,general=self.setup_case()
        invalid=copy.deepcopy(d)
        invalid.update(economic_profile='transaction_specific',
                       automatic_cost_profile_migration={'origin_sha256':'unbound'},model=general)
        with self.assertRaisesRegex(ValueError,'originating dossier'):
            inv.investigate(c,[d,invalid],lambda *a:self.fail('must fail closed'),NoSource(self),str,standing=STAND)
        invalid['verdict']='READY_TO_COMPARE'
        s={'investigations':{'candidates':{'x':c},'dossiers':{'x':[d,invalid]},'standing':STAND}}
        self.assertEqual(qual.review_packets(s),[])

    def test_direct_subcontracted_service_not_migrated(self):
        s=complete_home_case(frame('We sell and subcontract the installed device.','Install a device including scheduling.'))
        d=s['investigations']['dossiers']['x'][0]
        self.assertIsNone(inv.profile_migration_origin([d]))
        self.assertEqual(inv.compatible_dossiers(s['investigations']['candidates']['x'],[d]),[d])

if __name__=='__main__':unittest.main()
