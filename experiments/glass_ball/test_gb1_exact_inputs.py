"""Controlled raw GB1 input ambiguity; genuine unqualified ledger as negative input."""
import base64, copy, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from test_whole_plan_originals import fixture,ref,row
from acquisition_cohort import canonical
import whole_plan_originals as originals
import whole_plan_review as review


def changed_input(run,manifest,name,transform,**kwargs):
    """Alter the actual coordinator-local file, not the parsed object."""
    original=Path.write_text
    modified=[]
    def write(path,data,*args,**kw):
        if path.name==name:
            data=transform(data);modified.append(True)
        return original(path,data,*args,**kw)
    with patch.object(Path,'write_text',write):
        result=run(manifest,**kwargs)
    assert modified, name
    return result


def duplicate(key,value):
    def transform(raw):
        pos=raw.index('{')+1
        return raw[:pos]+json.dumps(key)+':'+json.dumps(value)+','+raw[pos:]
    return transform


def float_alias(raw):
    assert '"reply_rate": 0.2,' in raw
    return raw.replace('"reply_rate": 0.2,','"reply_rate": 0.200000000000000000000001,',1)


def raw_original_alias(f,run,m,o,q,response,rec):
    task=base64.b64decode(rec['receipts'][0]['data_base64'])
    assert b'"reply_rate":0.2,' in task
    task=task.replace(b'"reply_rate":0.2,',b'"reply_rate":0.200000000000000000000001,',1)
    r=copy.deepcopy(response);r['task_artifact']=ref('whole-task',task)
    raw=canonical(originals.response_document(r));r['response_artifact']=ref('whole-response',raw)
    claim=run(m,whole_ref=q['fingerprint']+':44',whole_response=r)['whole_review_claim']
    recovery=dict(rec,claim_fingerprint=review.fingerprint(claim),receipts=[row('whole-task',task),row('whole-response',raw),rec['receipts'][2]])
    return originals.bind(f[2],[f[1]],o,claim,m,recovery)


class ExactGB1Inputs(unittest.TestCase):
    def test_ambiguous_raw_goal_proposal_and_float_never_reach_review(self):
        f,run,m,o,q,response,claim,rec=fixture()
        args=dict(whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)
        good=run(m,**args)
        self.assertTrue(good['whole_review_original_binding']['all_original_bytes_match'])
        for name,mutate in [('goal.json',duplicate('target',1)),('proposal.json',duplicate('price',1)),
                            ('proposal.json',float_alias),('goal.json',duplicate('deadline_days',1)),
                            ('goal.json',lambda x:x.replace('"target": 500','"target": NaN',1)),
                            ('goal.json',lambda x:x.replace('"target": 500','"target": 1e999',1)),
                            ('proposal.json',lambda x:x.replace('"reply_rate": 0.2,','"reply_rate": 1e-999,',1)),
                            ('goal.json',lambda x:x.replace('"objective": "','"objective": "\\ud800',1))]:
            with self.subTest(name=name,mutate=mutate),patch('plan_integration.attach',side_effect=AssertionError('ambiguous input reached coordinator')):
                with self.assertRaisesRegex(ValueError,'invalid or ambiguous GB1'):
                    changed_input(run,m,name,mutate,**args)

    def test_exact_numbers_unicode_and_nested_members(self):
        from plan_integration import strict_plan_json,read_recovery_manifest
        good=b'{"amount":1.25,"rate":1e-3,"exact":"0.200000000000000000000001","emoji":"\\ud83d\\ude00","literal":"\\\\ud800"}'
        self.assertEqual(strict_plan_json(good),json.loads(good))
        for raw in (b'{"nested":{"a":1,"a":2}}',b'{"a":1e-999}',b'{"a":1e999}',b'{"a":NaN}',
                    b'{"a":Infinity}',b'{"a":0.200000000000000000000001}',b'{"a":"\\ud800"}',b'{"a":"\\udfff"}',b'{"a":"\xff"}'):
            with self.subTest(raw=raw),self.assertRaises((ValueError,UnicodeError)):
                strict_plan_json(raw)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'recovery.json';path.write_bytes(good)
            self.assertEqual(read_recovery_manifest(path),json.loads(good))
            path.write_bytes(b'{"a":1e-999}');self.assertEqual(read_recovery_manifest(path),{})

    def test_rehashed_original_numeric_alias_fails_content_binding(self):
        f,run,m,o,q,response,claim,rec=fixture()
        result=raw_original_alias(f,run,m,o,q,response,rec)
        self.assertEqual(result['status'],'HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES')
        self.assertFalse(result['all_original_bytes_match'])
        task=next(r for r in result['receipts'] if r['id']=='whole-task')
        self.assertTrue(task['exact_bytes_match']);self.assertFalse(task['content_matches_current_document'])
        self.assertEqual(task['status'],'ORIGINAL_DOCUMENT_CONTENT_MISMATCH')

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact actual retained ledger required')
    def test_duplicate_actual_ledger_claims_member_rejected_before_admission(self):
        f,run,m,o,q,response,claim,rec=fixture()
        p=Path(os.environ['GOAL2_REAL_LEDGER']);raw=p.read_bytes();pos=raw.index(b'{')+1
        with tempfile.TemporaryDirectory() as d:
            bad=Path(d)/'altered.json';bad.write_bytes(raw[:pos]+b'"claims":{},'+raw[pos:])
            # Only this controlled mutation is ambiguous. Original remains real/unmodified.
            self.assertEqual(json.loads(bad.read_bytes()),json.loads(raw))
            with patch('plan_integration.attach',side_effect=AssertionError('ambiguous ledger reached coordinator')):
                with self.assertRaisesRegex(ValueError,'invalid or ambiguous GB1 ledger JSON'):
                    run(m,bad,whole_request=True)
            current=run(m,p,whole_request=True)
            self.assertIsNone(current['whole_review_request'])
            self.assertEqual(current['current_result']['gb2_integration']['authenticated_qualified_count'],0)
            self.assertFalse(current['execution_authorized'])

if __name__=='__main__':unittest.main()
