"""Exact fixed contact schedule vs generic assumed conversion; no actual market evidence."""
import copy,unittest
from acquisition_cohort import audit_remaining_horizon
from test_fixed_path_authority import low_rate_fixture
from test_acquisition_dated_pool import dated
from test_acquisition_event_lineage import recover

class FixedPoolAuthority(unittest.TestCase):
    def test_exact_current_request_two_distinct_ids_not_generic_4000(self):
        f=low_rate_fixture()
        doc,src,raw=dated(f,[(0,0)]*2)
        x=recover(f,doc,src,raw);h=x['remaining_horizon'];d=x['dated_availability']
        self.assertEqual(h['minimum_required_contacts_at_assumed_conversion'],4000)
        self.assertEqual(h['fixed_pilot_contacts'],2)
        self.assertEqual(h['conditional_joined_path_contacts'],2)
        self.assertEqual(h['generic_comparator_contact_shortfall'],3998)
        self.assertEqual(h['minimum_contact_shortfall'],0)
        self.assertEqual(h['status'],'HOLD_DATED_REACHABILITY_UNPROVEN')
        self.assertEqual(d['status'],'DECLARED_DATED_MATCH_ONLY')
        self.assertEqual(d['conditional_joined_path']['matched_contacts'],2)
        # The controlled observed fixture also contradicts generic point assumptions;
        # no number of prospective IDs establishes actual paid demand.
        self.assertEqual(x['status'],'HOLD_POINT_ASSUMPTION_DISCREPANCY')
        self.assertFalse(h['execution_authorized']);self.assertFalse(d['dated_availability_verified'])
    def test_fixed_schedule_shortage_and_disjoint_scale_preserved(self):
        f=low_rate_fixture();doc,_,_=dated(f,[(0,0)]*2)
        scope=doc['cohort_scope'];r=scope['remaining_contact_requirement']
        h=audit_remaining_horizon({'declared_remaining_unique_reachable_count':1},scope)
        self.assertEqual(h['status'],'HOLD_REMAINING_DISTINCT_CONTACT_SHORTFALL')
        self.assertEqual(h['minimum_contact_shortfall'],1)
        r['conditional_post_review_contact_schedule']=[{'contact_day':4,'contacts':3}]
        h=audit_remaining_horizon({'declared_remaining_unique_reachable_count':4},scope)
        self.assertEqual(h['conditional_joined_path_contact_shortfall'],1)
        self.assertEqual(h['status'],'HOLD_REMAINING_DISTINCT_CONTACT_SHORTFALL')
        h=audit_remaining_horizon({'declared_remaining_unique_reachable_count':5},scope)
        self.assertEqual(h['status'],'HOLD_DATED_REACHABILITY_UNPROVEN')
        for bad in ([],None,[{'day':4,'contacts':2}]):
            s=copy.deepcopy(scope);s['remaining_contact_requirement']['fixed_pilot_contact_schedule']=bad
            h=audit_remaining_horizon({'declared_remaining_unique_reachable_count':5},s)
            self.assertEqual(h['status'],'HOLD_CONTACT_REQUIREMENT_UNRESOLVED')
            self.assertFalse(h['execution_authorized'])

if __name__=='__main__':unittest.main()
