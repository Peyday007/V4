import unittest
from test_acquisition_cohort_bytes import fixture,export,audit

class RemainingPool(unittest.TestCase):
    def test_sale_ceiling_is_not_required_contact_count(self):
        # Exact controlled existing arithmetic path: four declared possible
        # sales and four uncontacted people, but target needs eight contacts
        # even at its assumed 25% paid conversion.
        for fit in (False,True):
            f=fixture(fit=fit);x=audit(f,export(f[4],f[5]))
            self.assertEqual(x['status'],'POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY')
            h=x['remaining_horizon']
            self.assertEqual(h['status'],'HOLD_REMAINING_DISTINCT_CONTACT_SHORTFALL')
            self.assertEqual(h['minimum_required_contacts_at_assumed_conversion'],8)
            self.assertEqual(h['declared_remaining_contact_count'],4)
            self.assertEqual(h['minimum_contact_shortfall'],4)
            self.assertFalse(h['execution_authorized'])
    def test_enough_ids_does_not_prove_dated_availability(self):
        f=fixture();q=export(f[4],f[5]);q['remaining_reachable_ids']=[f'future-{i}' for i in range(8)]
        h=audit(f,q)['remaining_horizon']
        self.assertEqual(h['status'],'HOLD_DATED_REACHABILITY_UNPROVEN')
        self.assertEqual(h['minimum_contact_shortfall'],0)
        self.assertFalse(h['dated_availability_verified'])
        self.assertFalse(h['forecast_verified'])

    def test_actual_planner_controlled_joined_pilot_and_scale_are_distinct(self):
        from acquisition_cohort import audit_remaining_horizon
        from test_payer_adverse_owner import mixed,obj
        from test_payer_adverse import fixed
        a=fixed(mixed(),obj());j=a['joined_threshold_path']
        pilot=a['contract']['contact_schedule'];scale=j['scale_contact_schedule']
        n=sum(r['contacts'] for r in pilot)
        self.assertEqual(sum(r['contacts'] for r in scale),7)
        sc=dict(deadline_days=obj()['deadline_days'],remaining_contact_requirement=dict(
            minimum_required_contacts_at_assumed_conversion=None,
            fixed_pilot_contact_schedule=pilot,conditional_post_review_contact_schedule=scale,
            assumed_booking_window_days=None,modeled_contact_purchase_window=None,conditional_acquisition_window_days=None))
        h=audit_remaining_horizon({'declared_remaining_unique_reachable_count':n+6},sc)
        self.assertEqual(h['fixed_pilot_contacts'],n)
        self.assertEqual(h['conditional_joined_path_contacts'],n+7)
        self.assertEqual(h['conditional_joined_path_contact_shortfall'],1)
        self.assertEqual(h['status'],'HOLD_REMAINING_DISTINCT_CONTACT_SHORTFALL')
        self.assertFalse(h['execution_authorized'])

if __name__=='__main__':unittest.main()
