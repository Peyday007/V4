"""Actual captured source declarations in deliberately artificial review contexts."""
import copy, json, os, unittest
from pathlib import Path
import investigation, qualification
import plan_integration as p
from test_objective_fit_packet import ObjectiveFitPacket
from test_plan_integration import invoke
from test_plan_review_response import shaped, synthetic_pass_shape
from test_source_role_translation import claim

LEDGER=Path(os.environ.get('GOAL2_REAL_LEDGER','../../../receipts/public-research-state.json'))

def acquisition_case(rows, translation):
    state,_,proposal,goal=ObjectiveFitPacket().feasible()
    d=state['investigations']['dossiers']['freight'][-1]
    for source,findings in rows:
        d['model']['inputs'].append(copy.deepcopy(source))
        d['findings'].extend(copy.deepcopy(findings))
    d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
    packet=qualification.review_packets(state)[0]
    proposal['gb2_binding']['packet_fingerprint']=packet['fingerprint']
    if translation:proposal.update(acquisition_cost_per_contact=1,acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
    b=invoke(state,[proposal],goal)['proposals'][0]['gb2_binding']
    return b['source_to_local_translation_request' if translation else 'objective_fit_review_request']

def actual_rows(path=LEDGER):
    state=json.loads(path.read_bytes())
    rows={}
    for cid,names in {
        'fire_alarm_inspection_coordination':('closeRate','annualInspections'),
        'digital_download_sales':('conversion_rate','demand_estimate'),
        'equipment_rental_intermediation':('demand_assumption',),
        'junk_removal_coordination':('leads_per_job','jobs_per_month'),
    }.items():
        ds=state['investigations']['dossiers'][cid];d=ds[-1]
        held={f['id']:f for old in ds for f in old.get('findings',[])}
        for row in d['model']['inputs']:
            if row['name'] in names:
                rows[row['name'].lower()]=(row,[held[i] for i in row.get('finding_ids',[]) if i in held])
    return rows

class AcquisitionReviewScope(unittest.TestCase):
    def test_actual_booked_lead_fraction_is_not_either_local_rate(self):
        row=actual_rows()['closerate']
        for translation in (False,True):
            req=acquisition_case([row],translation)
            for local in ('reply_rate','close_rate','market_sales','sales_days'):
                with self.subTest(translation=translation,local=local):
                    out=p.validate_plan_review_response(req,claim(req,'closerate',local))
                    self.assertFalse(out['valid_response'])
                    self.assertFalse(out['execution_authorized'])
            self.assertTrue(p.validate_plan_review_response(req,shaped(req))['valid_response'])

    def test_market_pool_click_to_purchase_and_annual_volume_cannot_be_mapped_directly(self):
        rows=actual_rows()
        for key in ('conversion_rate','demand_estimate','demand_assumption','annualinspections','leads_per_job','jobs_per_month'):
            row,findings=rows[key]
            manifest=p.source_term_manifest(dict(inputs=[row],revenue='price',direct_costs='other_cost',contribution='price-other_cost'),None,findings)
            desc={}
            p.restrict_source_mapping(desc,key,manifest['terms'][key],['cost_per_sale','fee_rate'],manifest['original_formulas'])
            self.assertEqual(desc.get('allowed_local_terms'),[],key)

    def test_exact_stage_controls_and_derived_cost_preserved(self):
        rows=[
            (dict(name='reply_rate',role='rate',meaning='Fraction of distinct eligible contacted prospects who replied',low=.5,high=.5,finding_ids=[]),[]),
            (dict(name='close_rate',role='rate',meaning='Fraction of replies with paid orders',low=.5,high=.5,finding_ids=[]),[]),
        ]
        req=acquisition_case(rows,True)
        for src,dest in [('reply_rate','reply_rate'),('close_rate','close_rate')]:
            self.assertTrue(p.validate_plan_review_response(req,claim(req,src,dest))['valid_response'])
            other='close_rate' if dest=='reply_rate' else 'reply_rate'
            self.assertFalse(p.validate_plan_review_response(req,claim(req,src,other))['valid_response'])
        row,findings=actual_rows()['leads_per_job']
        m=p.source_term_manifest(dict(inputs=[row],revenue='price',direct_costs='lead_cost * leads_per_job',contribution='price-lead_cost*leads_per_job'),None,findings)
        d={};p.restrict_source_mapping(d,'leads_per_job',m['terms']['leads_per_job'],['cost_per_sale'],m['original_formulas'])
        self.assertEqual(d['allowed_local_terms'],['cost_per_sale'])

    def test_acquisition_joint_proof_must_link_every_local_term(self):
        from test_plan_review_response import fit_case,translation_case,fake_receipt
        for req,check in ((fit_case()[3],'proof:acquisition'),(translation_case(),'translation:acquisition')):
            with self.subTest(check=check):
                desc=req['review_response_schema']['checks'][check]
                self.assertEqual(set(desc['cohort_term_names']),{'reply_rate','close_rate','sales_days','contacts_per_day','market_sales'})
                self.assertEqual(desc['cohort_scope']['deadline_days'],req['objective']['deadline_days'])
                self.assertEqual(desc['cohort_scope']['objective_scope'],req['objective'].get('objective_scope'))
                response=synthetic_pass_shape(req)
                self.assertTrue(p.validate_plan_review_response(req,response)['valid_response'])
                bad=copy.deepcopy(response)
                bad['checks'][check]['support_evidence']=[fake_receipt('unrelated')]
                self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
                bad=copy.deepcopy(response);bad['checks']['local:close_rate']['support_evidence']=[fake_receipt('different-cohort')]
                self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
                self.assertFalse(p.validate_plan_review_response(req,response)['evidence_verified'])

    def test_changed_horizon_invalidates_old_joint_acquisition_response(self):
        from test_plan_review_response import fit_case
        state,proposal,g,old=fit_case()
        current=invoke(state,[proposal],dict(g,deadline_days=g['deadline_days']+1))['proposals'][0]['gb2_binding']['objective_fit_review_request']
        key='proof:acquisition'
        self.assertNotEqual(old['review_response_schema']['checks'][key]['cohort_scope'],current['review_response_schema']['checks'][key]['cohort_scope'])
        self.assertFalse(p.validate_plan_review_response(current,synthetic_pass_shape(old))['valid_response'])
        self.assertTrue(p.validate_plan_review_response(current,synthetic_pass_shape(current))['valid_response'])

if __name__=='__main__':unittest.main()
