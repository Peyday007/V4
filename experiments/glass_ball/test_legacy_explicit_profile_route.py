"""Controlled narrower earlier operator-role fixtures, not commercial claims."""
import copy
import unittest
import investigation as inv
import qualification as qual
from test_investigation import STAND, finding
from test_automatic_cost_profile_hold import frame, complete_home_case

# Role-pair wording captured from the four old explicitly administrative frames.
# Do not infer operator permission, actual convenience fees or costs from it.
FRAMES=(
    ('A coordination service enrolls workers, pays the trainer, and files certificates.',
     'Enroll, pay for and file one training certificate, earning markup over the trainer’s base fee.'),
    ('A coordination service schedules, documents, and files inspections, charging a convenience fee.',
     'Contact a licensed alarm contractor, arranging the visit and obtaining the report, filing required paperwork.'),
    ('A concierge schedules a test and charges a convenience fee.',
     'The concierge books the appointment at an authorized station, pays the station, collects the certificate, and emails it to the driver.'),
    ('Independent coordinator of outsourced clinic equipment calibration',
     'One annual calibration of a diagnostic device by an accredited lab.'),
)

class ModelIntercept(BaseException):
    pass


class EarlierRoleMigration(unittest.TestCase):
    def test_explicit_roles_do_not_depend_on_a_modern_model_shape(self):
        for b,j in FRAMES:
            with self.subTest(b=b):
                f=frame(b,j)
                for model in (None,{}, {'contribution':'fee - cost'}):
                    d={'frame':f,'model':model,'version':'investigation-v2','verdict':'OPEN'}
                    self.assertIs(inv.profile_migration_origin([d]),d)
                    self.assertIsNone(inv.automatic_cost_profile_gap(f,model,'transaction_specific'))

    def test_empty_training_evidence_uses_scoped_source_first_no_model(self):
        b,j=FRAMES[0];f=frame(b,j);f['biggest_doubt']='Buyer alternatives and competition.'
        c={'name':'training_administration','origin':'proposed','business':b,'biggest_doubt':f['biggest_doubt']}
        d={'version':'investigation-v2','frame':f,'model':None,'findings':[],
           'verdict':'OPEN','reason':'unverified fixture','rounds':[],'finished_at':'fixture'}
        scope=inv.profile_frame(f)
        expected=inv.prior_decision_query(c,[d],source_history=[d])
        self.assertIsNotNone(expected)
        calls=[]
        class EmptySource:
            def search(self,query):calls.append(query);return []
            def read(self,*args):raise AssertionError('no candidate page should be read')
        result=inv.investigate(c,[d],lambda *a: self.fail('no model call without retained evidence'),
                              EmptySource(),str,standing=STAND,max_rounds=1)
        self.assertEqual(calls,[expected])
        self.assertEqual(result['frame'],scope)
        self.assertEqual(result['economic_profile'],'transaction_specific')
        self.assertEqual(result['automatic_cost_profile_migration'],inv.profile_migration_receipt(d))
        self.assertEqual(result['work_receipt']['full_model_calls'],0)
        self.assertIsNone(result['model']);self.assertIsNone(result['result'])
        self.assertEqual(result['verdict'],'OPEN')
        self.assertEqual(result['rounds'][0]['source_pipeline']['status'],'NO_SOURCE_RESULTS')

    def test_old_revenue_unknown_and_sources_retained_not_used_as_implicit_old_model(self):
        for b,j in FRAMES[1:]:
            with self.subTest(b=b):
                f=frame(b,j);f['biggest_doubt']='Own operator fee and obligations unverified.'
                c={'name':'arranging_service','origin':'proposed','business':b}
                d={'version':inv.VERSION if 'calibration' in b else 'investigation-v2',
                   'frame':f,'model':{'contribution':'fee - cost'},
                   'findings':[finding('f','A provider charges $50 for one service.',50,50)],
                   'verdict':'OPEN','reason':'unverified fixture','result':{'unknown':['own_fee']},
                   'rounds':[{'searches':[{'kind':'web','phrase':'old scope fee'}],'pages':[],
                              'source_pipeline':{'status':'NO_RELEVANT_EVIDENCE'}}],
                   'finished_at':'fixture'}
                orig=copy.deepcopy(d)
                class NoSource:
                    def search(self,*a):raise AssertionError('fresh scoped model first only when sources exist')
                    def read(self,*a):raise AssertionError('no read expected')
                def ask(step,instruction,packet,*args):
                    self.assertEqual(step,'model');self.assertEqual(instruction,inv.GENERAL_MODEL)
                    self.assertEqual(packet['business'],f)
                    self.assertEqual([r['id'] for r in packet['findings']],['f'])
                    self.assertEqual(packet['searches_already_run'],
                                     [f'{kind}: {phrase}' for kind,phrase in sorted(inv.completed_search_keys([d]))])
                    self.assertNotIn('previous_model',packet);self.assertNotIn('lead_costs_by_trade',packet)
                    raise ModelIntercept()
                with self.assertRaises(ModelIntercept):
                    inv.investigate(c,[d],ask,NoSource(),str,standing=STAND)
                self.assertEqual(d,orig)

    def test_physical_collection_and_installed_work_do_not_trigger_new_roles(self):
        controls=[
            ('Background-check coordination service handles fingerprint collection and charges a coordination fee.',
             'Collect employee fingerprints and submit a clearance report.'),
            ('A brokerage contracts licensed siding contractors, managing scheduling and warranty.',
             'Replace damaged siding, including removal and finishing.'),
            ('A licensed wildlife operator contracts out physical exclusion, permit and caulking.',
             'Install netting, perimeter caulk and crew labor.'),
            ('The operator sells a carpet repair service performed by a subcontractor.',
             'Repair a 100 square foot carpet patch.'),
            ('The operator purchases a ceiling fan and manages licensed electrician labor.',
             'Install a fan including wiring and labor.'),
            ('The operator contracts a plumber, charging a coordination fee.',
             'Replace the toilet flange including materials and labor.'),
        ]
        for b,j in controls:
            d={'frame':frame(b,j),'model':{'revenue':'price','direct_costs':'labor'},'version':'investigation-v8'}
            self.assertIsNone(inv.profile_migration_origin([d]))

if __name__=='__main__':unittest.main()
