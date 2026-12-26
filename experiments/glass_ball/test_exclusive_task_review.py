"""Synthetic contract fixtures only; structural checks never confer authority."""
import copy
import unittest
import exclusive_task_review as stage
from reviewed_source_priority import digest, fingerprint, KEYS


def fixture():
    quote='Published fee is 10 units per transaction.'
    question={'kind':'web','phrase':'fixture published transaction fee',
              'decision_target':'dimension_fees','to_learn':'Which operating mode fits the stated objective?'}
    ledger=digest('fixture ledger')
    context={'GITHUB_RUN_ID':'fixture','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':digest('fixture SHA')}
    q={'candidate':'fixture','kind':question['kind'],'phrase':question['phrase'],
       'decision_target':question['decision_target'],'url':'https://example.com/fixture',
       'text_sha256':digest(quote),'buyer':'fixture buyer','transaction':'fixture transaction',
       'question':question['to_learn']}
    ident=fingerprint([q[k] for k in KEYS])
    q['id']=ident
    focus={'protocol':'gb2_codex_focus_v1','ledger_fingerprint':ledger,'indexed_count':3,
           'focus':{'fixture':{'question':question},'other_fixture':{'question':question}},
           'other_candidates':[{'candidate':'outside_fixture'}]}
    request={'protocol':'gb2_codex_review_request_v1','context':context,'ledger_fingerprint':ledger,
             'bundle_fingerprint':digest('fixture bundle'),'batches':[[q]]}
    response={'protocol':'gb2_codex_external_review_v1','context':context,
              'bundle_fingerprint':request['bundle_fingerprint'],'request_fingerprint':fingerprint(request),
              'responses':[{'decisions':[{'id':ident,'decision':'ANSWERS_QUESTION','quote':quote}]}]}
    summary={'protocol':'gb2_protected_codex_preflight_v2','authority':stage.SOURCE_AUTHORITY,
             'gate_status':'PASS','ledger_fingerprint':ledger,'run_context':context,
             'bundle_fingerprint':request['bundle_fingerprint'],'reviewer_identity':{'body_fingerprint':fingerprint(response)},
             'reviewed_batches':1,'ready_candidate_count':1,
             'accepted':[{'candidate':'fixture','question_sha256':ident,'source_sha256':q['text_sha256'],
                          'quote_sha256':digest(quote),'decision':'ANSWERS_QUESTION'}]}
    # No authenticated approval: synthetic fixture merely tests the wire shape.
    spec={'buyer':q['buyer'],'transaction':q['transaction'],'focus_question':question,
          'decision_options':['operating mode A','operating mode B'],'required_output':'compare feasible modes',
          'why_not_free':'Fixture assumes literal extraction and computation are complete; tradeoff remains.',
          'literal_facts':[{'question_id':ident,'quote_sha256':digest(quote),'finding':quote,'role':'USED'}],
          'prerequisites':[{'name':name,'status':'SATISFIED','source_question_ids':[ident],'result':'fixture only'}
                           for name in stage.PREREQUISITES],
          'unaccepted_source_dispositions':[],
          'unresolved':[{'kind':'JUDGMENT_ONLY','question':'Which tradeoff fits the objective?',
                         'decision_effect':'changes operating mode'}]}
    return focus,request,response,summary,{'fixture':spec}


def review(packet, decisions):
    return {'protocol':stage.RESPONSE_PROTOCOL,'context':packet['context'],
            'request_fingerprint':fingerprint(packet),'decisions':decisions}


class TaskReviewTests(unittest.TestCase):
    def test_declared_focus_frame_binds_exact_source_buyer_and_transaction(self):
        for changes in ({"customer":"different buyer","job":"fixture transaction"},
                        {"customer":"fixture buyer","job":"different transaction"},
                        {"customer":"fixture buyer"}):
            with self.subTest(changes=changes):
                f,r,a,s,p=fixture()
                f["focus"]["fixture"]["research_frame"]=changes
                with self.assertRaisesRegex(ValueError,"declared focus frame"):
                    stage.stage(f,r,a,s,p)
        f,r,a,s,p=fixture()
        f["focus"]["fixture"]["research_frame"]={"customer":" fixture   buyer ","job":"fixture transaction"}
        self.assertEqual(stage.stage(f,r,a,s,p)["counts"]["proposed"],1)

    def test_source_only_holds_preserving_denominator(self):
        f,r,a,s,p=fixture()
        packet=stage.stage(f,r,a,s,{})
        self.assertEqual(packet['counts'],{'focused':2,'outside_focus':1,'proposed':0,'paid_ready':0})
        self.assertIn('NO_EXPLICIT_TASK_PROPOSAL',packet['items'][0]['deferred_reasons'])
        receipt=stage.validate_response(packet,review(packet,[]))
        self.assertEqual(set(receipt['deferred_names']),{'fixture','other_fixture'})
        self.assertEqual(receipt['paid_ready'],0)

    def test_exact_task_and_complete_structure_still_not_authentication(self):
        packet=stage.stage(*fixture())
        self.assertEqual(packet['counts']['proposed'],1)
        task=packet['items'][0]
        self.assertEqual(task['route'],'PROPOSE_INDEPENDENT_EXCLUSIVE_TASK_REVIEW')
        decision={'task_id':task['task_id'],'decision':'ADMIT_EXCLUSIVE_TASK','reason':'fixture shape only'}
        receipt=stage.validate_response(packet, review(packet,[decision]))
        self.assertEqual(receipt['structural_admit_count'],1)
        self.assertEqual(receipt['paid_ready'],0)
        self.assertFalse(receipt['rental_authorized'])
        self.assertFalse(receipt['commercial_qualification'])

    def test_free_or_missing_work_cannot_be_admitted(self):
        for case in ('mismatched_buyer','missing_prerequisite','unknown_free_fact'):
            with self.subTest(case=case):
                f,r,a,s,p=fixture()
                if case=='mismatched_buyer':
                    p['fixture']['buyer']='another buyer'
                    reason='SOURCE_SCOPE_MISMATCH'
                elif case=='missing_prerequisite':
                    p['fixture']['prerequisites'][-1]['status']='MISSING'
                    reason='PREREQUISITE_OPEN:decision_prerequisites'
                else:
                    p['fixture']['unresolved'].append({'kind':'FREE_FACT','question':'Find exact fee',
                                                       'decision_effect':'changes estimated cost'})
                    reason='UNRESOLVED_FREE_FACT'
                packet=stage.stage(f,r,a,s,p)
                self.assertEqual(packet['counts']['proposed'],0)
                self.assertIn(reason,packet['items'][0]['deferred_reasons'])
                forged={'task_id':packet['items'][0]['task_id'],'decision':'ADMIT_EXCLUSIVE_TASK','reason':'bad'}
                with self.assertRaisesRegex(ValueError,'deferred'):
                    stage.validate_response(packet,review(packet,[forged]))

    def test_source_summary_quote_normalization_keeps_raw_reviewer_identity(self):
        f,r,a,s,p=fixture()
        source=a['responses'][0]['decisions'][0]
        raw=source['quote'].replace('fee is','fee  is')
        source['quote']=raw
        # V5 binds the original full response to its reviewer and separately
        # hashes its normalized exact source span.
        original_identity=s['reviewer_identity']['body_fingerprint']
        with self.assertRaisesRegex(ValueError,'context, digest or request'):
            stage.stage(f,r,a,s,p)
        s['reviewer_identity']['body_fingerprint']=fingerprint(a)
        packet=stage.stage(f,r,a,s,p)
        self.assertEqual(packet['counts']['proposed'],1)
        span=packet['items'][0]['reviewed_source_receipts'][0]
        self.assertEqual(span['quote'],'Published fee is 10 units per transaction.')
        self.assertEqual(span['quote_sha256'],digest(span['quote']))
        self.assertEqual(source['quote'],raw)
        self.assertNotEqual(s['reviewer_identity']['body_fingerprint'],original_identity)
        source['quote']='Published free is 10 units per transaction.'
        s['reviewer_identity']['body_fingerprint']=fingerprint(a)
        with self.assertRaisesRegex(ValueError,'exact scope and quote'):
            stage.stage(f,r,a,s,p)

    def test_wrong_source_quote_or_request_digest_rejected(self):
        f,r,a,s,p=fixture()
        p['fixture']['literal_facts'][0]['quote_sha256']=digest('wrong')
        with self.assertRaisesRegex(ValueError,'exact protected quote'):
            stage.stage(f,r,a,s,p)
        f,r,a,s,p=fixture()
        a['responses'][0]['decisions'][0]['quote']='changed'
        with self.assertRaisesRegex(ValueError,'context, digest or request'):
            stage.stage(f,r,a,s,p)
        f,r,a,s,p=fixture()
        r['batches'][0][0]['url']='https://example.com/replaced'
        with self.assertRaisesRegex(ValueError,'context, digest or request'):
            stage.stage(f,r,a,s,p)

    def test_unaccepted_questions_retained_not_silently_dropped(self):
        f,r,a,s,p=fixture()
        q=copy.deepcopy(r['batches'][0][0]); q['url']='https://example.com/another'
        q['id']=fingerprint([q[k] for k in KEYS])
        r['batches'][0].append(q)
        a['responses'][0]['decisions'].append({'id':q['id'],'decision':'DOES_NOT_ANSWER','quote':''})
        a['request_fingerprint']=fingerprint(r)
        s['reviewer_identity']['body_fingerprint']=fingerprint(a)
        packet=stage.stage(f,r,a,s,p)
        task=packet['items'][0]
        self.assertEqual(task['unanswered_source_question_ids'],[q['id']])
        self.assertIn('UNACCEPTED_SOURCE_QUESTIONS_UNACCOUNTED',task['deferred_reasons'])
        p['fixture']['unaccepted_source_dispositions']=[{'question_id':q['id'],'status':'UNRESOLVED','reason':'Unknown scope'}]
        packet=stage.stage(f,r,a,s,p)
        self.assertIn('UNACCEPTED_SOURCE_QUESTION_UNRESOLVED',packet['items'][0]['deferred_reasons'])
        p['fixture']['unaccepted_source_dispositions'][0].update(status='NON_MATERIAL_DUPLICATE',reason='Fixture only')
        self.assertEqual(stage.stage(f,r,a,s,p)['counts']['proposed'],1)

    def test_task_response_requires_exact_context_and_accounting(self):
        packet=stage.stage(*fixture())
        with self.assertRaisesRegex(ValueError,'account for all'):
            stage.validate_response(packet,review(packet,[]))
        d={'task_id':packet['items'][0]['task_id'],'decision':'FREE_WORK','reason':'fixture'}
        wrong=review(packet,[d]); wrong['request_fingerprint']=digest('different task')
        with self.assertRaisesRegex(ValueError,'exact request'):
            stage.validate_response(packet,wrong)
        with self.assertRaisesRegex(ValueError,'duplicated'):
            stage.validate_response(packet,review(packet,[d,d]))
        result=stage.validate_response(packet,review(packet,[d]))
        self.assertEqual(result['structural_admit_count'],0)
        self.assertEqual(result['paid_ready'],0)
