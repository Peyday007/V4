"""Synthetic native/default CPU contract controls, not commercial evidence."""
import base64
import copy
import tempfile
import unittest
from pathlib import Path

import exclusive_task_preflight as adapter
import exclusive_native_prepare as native
from reviewed_source_priority import KEYS, digest, fingerprint
from test_exclusive_task_prepare import write_roles
from test_exclusive_task_preflight import fixture, refresh


def native_question(request):
    return {'kind':'web','phrase':request['query'],
        'to_learn':request['question']+
         ' Treat every price and cost in the historical frame as an unverified hypothesis; verify the same buyer, transaction, operator role and unit or explicitly contradict the assumption.',
        'decision_target':'dimension_unit_margin'}


def rebind(f):
    f['bundle']['ledger_fingerprint']=f['source_request']['ledger_fingerprint']=f['source_summary']['ledger_fingerprint']=fingerprint(f['ledger'])
    f['source_request']['bundle_fingerprint']=f['source_response']['bundle_fingerprint']=f['source_summary']['bundle_fingerprint']=fingerprint(f['bundle'])
    refresh(f)


def native_fixture():
    f=fixture(); b=f['bundle'];r=f['source_request'];s=f['source_summary'];a=f['source_response'];q=r['batches'][0][0]
    b.pop('focus'); f.pop('focus')
    frame={'business':'fixture business','customer':q['buyer'],'job':q['transaction']}
    f['ledger']['investigations']['dossiers']['fixture']=[{'frame':frame,'model':{},'result':{},'verdict':'OPEN','economic_profile':'transaction_specific'}]
    request={'model':'fixture','facet':'service_unit_economics','query':'fixture verified fee','question':'What price does the operator receive?'}
    c=b['candidates'][0];c['frame']=frame;c['queries']=[native_question(request)]
    c['native_decisive_task']={'task_id':'native-fixture-only','request':request,'scope_status':'EXACT_RETAINED_FRAME_HYPOTHESIS'}
    b['native_decisive_source_tasks']=[{'candidate':'fixture','task_id':'native-fixture-only','status':'SCOPED_QUESTION_TRANSPORT'},
        {'candidate':'other_fixture','task_id':'native-fixture-other-hold','status':'EXISTING_INVESTIGATION_GATE_HOLD'}]
    b['native_source_search_receipts']=[{'task_id':'native-fixture-only','candidate':'fixture','query':request['query'],
        'lead_count':1,'provider_errors':[],'authority':'UNVERIFIED_NATIVE_DISCOVERY_METADATA_ONLY'}]
    question=c['queries'][0]
    q.update(kind=question['kind'],phrase=question['phrase'],decision_target=question['decision_target'],question=question['to_learn'])
    ident=fingerprint([q[k] for k in KEYS]);q['id']=ident
    a['responses'][0]['decisions'][0]['id']=ident;s['accepted'][0]['question_sha256']=ident
    b['question_screen_receipts']=[{**{k:q[k] for k in KEYS},'own_question':True,'to_learn':q['question']}]
    # Add an ordinary question for the same candidate; it remains entirely in
    # the original authenticated response, but not in the selected native draft.
    ordinary={'kind':'web','phrase':'other ordinary fixture','decision_target':'dimension_operating_costs','to_learn':'What are the ordinary operating costs?'}
    c['queries'].append(ordinary)
    x=copy.deepcopy(q);x.update(kind=ordinary['kind'],phrase=ordinary['phrase'],decision_target=ordinary['decision_target'],question=ordinary['to_learn'])
    x['id']=fingerprint([x[k] for k in KEYS]);r['batches'][0].append(x)
    a['responses'][0]['decisions'].append({'id':x['id'],'decision':'INSUFFICIENT','quote':'','reason':'Ordinary fixture question remains unproved.'})
    b['question_screen_receipts'].append({**{k:x[k] for k in KEYS},'own_question':True,'to_learn':x['question']})
    rebind(f)
    return f


def run(f,p):
    m=write_roles(p,{k:f[k] for k in adapter.NATIVE},adapter.MANIFEST_PROTOCOL,'preflight-prepare-manifest.json')
    return adapter.replay(p,m)


class NativePreparationTest(unittest.TestCase):
    def test_full_review_is_preserved_but_only_exact_native_question_is_prepared(self):
        f=native_fixture();before=copy.deepcopy(f)
        with tempfile.TemporaryDirectory() as d:
            out=run(f,Path(d));result=out['preparation'];q,x=f['source_request']['batches'][0]
            self.assertEqual(out['mode'],'PINNED_NATIVE_PROTECTED_INPUTS_FREE_ONLY')
            self.assertEqual(result['protocol'],native.PROTOCOL)
            self.assertNotIn('focus_fingerprint',result)
            self.assertNotIn('proposals',result)
            self.assertEqual(result['native_selected_source_question_ids'],[q['id']])
            self.assertEqual(result['other_source_question_ids'],[x['id']])
            self.assertEqual(result['source_request_fingerprint'],fingerprint(f['source_request']))
            self.assertEqual(result['source_response_fingerprint'],fingerprint(f['source_response']))
            self.assertEqual(result['bundle_fingerprint'],fingerprint(f['bundle']))
            self.assertEqual(result['outside_native']['other_fixture']['native_selection_status'],'EXISTING_INVESTIGATION_GATE_HOLD')
            self.assertEqual(result['counts'],{'native_scoped':1,'outside_native':2,'selected_source_questions':1,'other_source_questions':1,'free_drafts':1,'proposed':0,'paid_ready':0})
            self.assertNotIn('focus_question',result['native_free_drafts']['fixture'])
            self.assertFalse(out['reviewer_authenticated'])
            self.assertEqual(f,before)

    def test_selected_but_unreviewed_native_question_is_retained_as_open(self):
        f=native_fixture()
        q=f['source_request']['batches'][0].pop(0);f['source_response']['responses'][0]['decisions'].pop(0)
        f['source_summary']['accepted']=[];f['source_summary']['ready_candidate_count']=0
        f['bundle']['native_source_search_receipts']=[]
        rebind(f)
        with tempfile.TemporaryDirectory() as d:
            # Synthetic summary PASS used for shape only; no reviewer authority.
            out=run(f,Path(d))['preparation']
            self.assertEqual(out['native_selected_source_question_ids'],[])
            self.assertEqual(out['counts']['free_drafts'],0)
            self.assertIn('NO_EXACT_REVIEWED_NATIVE_QUESTION',out['records']['fixture']['deferred_reasons'])

    def test_native_scope_and_transport_binding_are_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);f=native_fixture();f['bundle']['native_source_search_receipts']=[]
            rebind(f)
            with self.assertRaisesRegex(ValueError,'lacks matching native transport'): run(f,p)
            f=native_fixture();f['ledger']['investigations']['dossiers']['fixture'][0]['frame']={**f['ledger']['investigations']['dossiers']['fixture'][0]['frame'],'customer':'Other payer'};rebind(f)
            with self.assertRaisesRegex(ValueError,'exact retained frame'): run(f,p)
            f=native_fixture();f['bundle']['native_decisive_source_tasks'][0]['task_id']='Different task';rebind(f)
            with self.assertRaisesRegex(ValueError,'unbound or duplicate native source transport'): run(f,p)

    def test_unframed_unaccepted_ordinary_rows_preserved_not_promoted(self):
        f=native_fixture();b=f['bundle'];r=f['source_request'];a=f['source_response'];s=f['source_summary']
        ordinary={'kind':'web','phrase':'unframed ordinary fixture','decision_target':'dimension_operating_costs','to_learn':'What costs apply?'}
        x=copy.deepcopy(r['batches'][0][0]);x.update(candidate='outside_fixture',buyer='',transaction='',
            kind=ordinary['kind'],phrase=ordinary['phrase'],decision_target=ordinary['decision_target'],question=ordinary['to_learn'])
        x['id']=fingerprint([x[k] for k in KEYS]);r['batches'][0].append(x)
        b['candidates'].append({'name':'outside_fixture','frame':None,'queries':[ordinary]})
        b['candidate_pages']['outside_fixture']=[x['url']]
        b['question_screen_receipts'].append({**{k:x[k] for k in KEYS},'own_question':True,'to_learn':x['question']})
        row={'id':x['id'],'decision':'INSUFFICIENT','quote':'','reason':'Unframed fixture does not establish scope.'}
        a['responses'][0]['decisions'].append(row);rebind(f)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);out=run(f,p)['preparation']
            self.assertIn(x['id'],out['other_source_question_ids'])
            self.assertEqual(out['counts']['free_drafts'],1)
            row.update(decision='ANSWERS_QUESTION',quote=a['responses'][0]['decisions'][0]['quote'])
            s['accepted'].append({'candidate':'outside_fixture','question_sha256':x['id'],
                'source_sha256':x['text_sha256'],'quote_sha256':digest(row['quote']),'decision':row['decision']})
            s['ready_candidate_count']=2;rebind(f)
            with self.assertRaises((ValueError,AttributeError)): run(f,p)

    def test_direct_receipt_stays_free_only_and_exact_url_bound(self):
        from research_preflight import fingerprint as ledger_fp
        f=native_fixture(); b=f['bundle'];q=f['source_request']['batches'][0][0]
        task=b['candidates'][0]['native_decisive_task']
        task.update(lead_id='fixture-retained-lead',direct_source={'url':q['url'],'kind':'web','title':'Fixture'})
        b['native_decisive_source_tasks'][0]['status']='RETAINED_DIRECT_TRANSPORT'
        b['native_source_search_receipts']=[]
        b['native_direct_source_receipts']=[{'task_id':task['task_id'],'candidate':'fixture','query':task['request']['query'],
            'request_fingerprint':ledger_fp(task['request']),'url':q['url'],'lead_id':task['lead_id'],
            'authority':'UNVERIFIED_NATIVE_DIRECT_TRANSPORT_ONLY'}]
        rebind(f)
        with tempfile.TemporaryDirectory() as d:
            out=run(f,Path(d))['preparation']
            self.assertEqual(out['native_selected_source_question_ids'],[q['id']])
            self.assertEqual(out['counts']['paid_ready'],0)
            b['native_direct_source_receipts'][0]['url']='https://example.org/unbound'
            rebind(f)
            with self.assertRaisesRegex(ValueError,'unbound native direct transport'):run(f,Path(d))

    def test_constraint_context_review_cannot_build_economics_draft(self):
        from research_preflight import fingerprint as ledger_fp
        f=native_fixture();b=f['bundle'];q=f['source_request']['batches'][0][0]
        c=b['candidates'][0];task=c['native_decisive_task']
        task.update(lead_id='fixture-retained-lead',scope_status='RETAINED_CONSTRAINT_CONTEXT_HYPOTHESIS',
                    direct_source={'url':q['url'],'kind':'web','title':'Constraint fixture'})
        b['native_decisive_source_tasks'][0]['status']='RETAINED_DIRECT_TRANSPORT'
        b['native_source_search_receipts']=[]
        b['native_direct_source_receipts']=[{'task_id':task['task_id'],'candidate':'fixture','query':task['request']['query'],
            'request_fingerprint':ledger_fp(task['request']),'url':q['url'],'lead_id':task['lead_id'],
            'authority':'UNVERIFIED_NATIVE_DIRECT_TRANSPORT_ONLY'}]
        q['decision_target']=c['queries'][0]['decision_target']='dimension_legality'
        q['question']=c['queries'][0]['to_learn']='Which explicit conditional permission applies?'
        ident=fingerprint([q[k] for k in KEYS]);q['id']=ident
        f['source_response']['responses'][0]['decisions'][0]['id']=ident
        f['source_summary']['accepted'][0]['question_sha256']=ident
        b['question_screen_receipts'][0]={**{k:q[k] for k in KEYS},'own_question':True,'to_learn':q['question']}
        rebind(f)
        with tempfile.TemporaryDirectory() as d:
            out=run(f,Path(d))['preparation']
            self.assertEqual(out['native_selected_source_question_ids'],[])
            self.assertIn(ident,out['other_source_question_ids'])
            self.assertEqual(out['counts']['free_drafts'],0);self.assertEqual(out['counts']['paid_ready'],0)
            self.assertFalse(out['commercial_qualification'])

    def test_native_mode_has_no_historical_or_focused_fallback(self):
        f=native_fixture()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            m=write_roles(p,{k:f[k] for k in adapter.NATIVE},adapter.MANIFEST_PROTOCOL,'preflight-prepare-manifest.json')
            (p/'private_receipt.json').unlink()
            with self.assertRaises(FileNotFoundError): adapter.replay(p,m)
            f=native_fixture();f['bundle']['focus']={};rebind(f)
            with self.assertRaisesRegex(ValueError,'default CPU bundle'): run(f,p)


if __name__=='__main__': unittest.main()
