"""Controlled source-only and stale-proposal tests; no independent task admission."""
import copy
import unittest
from reviewed_source_priority import fingerprint, digest

def fixture():
    run={'GITHUB_RUN_ID':'one','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':'rev'}
    ledger='a'*64
    focus={'protocol':'gb2_codex_focus_v1','ledger_fingerprint':ledger,'indexed_count':4,
           'focus':{},'other_candidates':['outside']}
    items=[]; decisions=[]; accepted=[]; old_rows=[]
    for i,(name,route) in enumerate([('free','FREE_FACT_EXTRACTION_OR_SCOPE_CHECK'),('hard','HARD_JUDGMENT_PROPOSAL_AFTER_PREREQUISITES'),('missing','FREE_SOURCE_RECOVERY')]):
        question={'kind':'web','phrase':name+' direct terms','decision_target':'dimension_cost','to_learn':'Which terms apply to this transaction?'}
        focus['focus'][name]={'question':question}
        q={'candidate':name,'kind':question['kind'],'phrase':question['phrase'],'decision_target':question['decision_target'],
           'url':'https://example.test/'+name,'text_sha256':digest(name),'buyer':'same buyer','transaction':'one unit','question':question['to_learn']}
        q['id']=fingerprint([q[k] for k in ('candidate','kind','phrase','decision_target','url','text_sha256')])
        decision='INSUFFICIENT' if name=='missing' else 'ANSWERS_QUESTION'
        quote='' if name=='missing' else 'The sample stated a fixed cost.'
        items.append(q);decisions.append({'id':q['id'],'decision':decision,'quote':quote,'reason':'controlled review reason'})
        if name!='missing':
            accepted.append({'candidate':name,'question_sha256':q['id'],'source_sha256':q['text_sha256'],'quote_sha256':digest(quote),'decision':decision})
        old_rows.append({'candidate':name,'question':question,'reviewed_sources':[{'id':q['id'],'decision':decision}],
                         'route':route,'proposed_judgment':'Compare actual acquisition and fulfillment constraints' if name=='hard' else None,'paid_ready':False})
    request={'protocol':'gb2_codex_review_request_v1','context':run,'bundle_fingerprint':'b'*64,'ledger_fingerprint':ledger,'batches':[items]}
    auth={'protocol':'gb2_protected_codex_preflight_v2','authority':'PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION',
          'run_context':run,'gate_status':'PASS','bundle_fingerprint':'b'*64,'ledger_fingerprint':ledger,'accepted':accepted,
          'ready_candidate_count':2,'reviewed_batches':1}
    response={'protocol':'gb2_codex_external_review_v1','context':run,'bundle_fingerprint':'b'*64,'request_fingerprint':fingerprint(request),
              'responses':[{'decisions':decisions}]}
    old_request=copy.deepcopy(request)
    old={'protocol':'gb2_pre_rental_source_review_working_record_v1','authority':'LOCAL_CODEX_REVIEW_NOT_AUTHENTICATED_OR_RENTAL_AUTHORIZATION','summary':{'review_request_fingerprint':fingerprint(old_request),'ledger_fingerprint':ledger},'rows':old_rows}
    return focus,request,response,auth,old,old_request

class WorklistTests(unittest.TestCase):
    def test_exact_free_fact_packet_and_hard_still_not_ready(self):
        from goal4_reviewed_worklist import stage_reviewed_work
        out=stage_reviewed_work(*fixture(),minutes=25)
        self.assertEqual(out['counts'],{'source_ready':2,'free_fact_scope':1,'hard_proposal':1,'refresh_task_scope':0,'source_recovery':1,'paid_ready':0})
        self.assertEqual(out['workload_status'],'HOLD_NO_AUTHENTICATED_EXCLUSIVE_TASK_REVIEW')
        self.assertEqual(out['items'][0]['reviewed_answers'][0]['quote'],'The sample stated a fixed cost.')
        self.assertFalse(out['rental_authorized'])
        self.assertEqual(out['outside_focus'],['outside'])

    def test_changed_current_buyer_does_not_inherit_prior_route(self):
        from goal4_reviewed_worklist import stage_reviewed_work
        f,r,a,s,o,old=fixture()
        r['batches'][0][0]['buyer']='different buyer'
        a['request_fingerprint']=fingerprint(r)
        out=stage_reviewed_work(f,r,a,s,o,old,minutes=25)
        self.assertEqual(out['items'][0]['route'],'REFRESH_TASK_SCOPE')
        self.assertEqual(out['counts']['free_fact_scope'],0)
        self.assertEqual(out['counts']['paid_ready'],0)

    def test_quote_change_missing_response_stale_context_and_duplicate_rejected(self):
        from goal4_reviewed_worklist import stage_reviewed_work
        for variant in range(4):
            f,r,a,s,o,old=fixture()
            if variant==0:a['responses'][0]['decisions'][0]['quote']='not reviewed'
            elif variant==1:a['responses'][0]['decisions'].pop()
            elif variant==2:s['run_context']={'GITHUB_RUN_ID':'older'}
            else:s['accepted'].append(copy.deepcopy(s['accepted'][0]))
            with self.subTest(variant=variant),self.assertRaises(ValueError):
                stage_reviewed_work(f,r,a,s,o,old,minutes=25)

    def test_old_positive_id_replaced_or_missing_never_marks_hard_ready(self):
        from goal4_reviewed_worklist import stage_reviewed_work
        f,r,a,s,o,old=fixture()
        o['rows'][1]['reviewed_sources'][0]['id']='old unrelated id'
        out=stage_reviewed_work(f,r,a,s,o,old,minutes=25)
        self.assertEqual(out['items'][1]['route'],'REFRESH_TASK_SCOPE')
        self.assertEqual(out['counts']['paid_ready'],0)
