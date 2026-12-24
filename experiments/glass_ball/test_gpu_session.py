import io,json,os,unittest
from unittest.mock import patch
import commercial_exam as exam, gpu_session, runtime, self_hosted
from types import SimpleNamespace

POD='https://abcd1234efgh-8000.proxy.runpod.net/v1/chat/completions'

class Reply(io.BytesIO):
    def geturl(self):return POD

def sse(content,finish='stop',model='m'):
    rows=[{'model':model,'choices':[{'delta':{'reasoning_content':'think'}}]},{'model':model,'choices':[{'delta':{'content':content},'finish_reason':finish}]},{'model':model,'choices':[],'usage':{'completion_tokens':3}}]
    return Reply(b''.join(b'data: '+json.dumps(r).encode()+b'\n\n' for r in rows)+b'data: [DONE]\n\n')

class Transport(unittest.TestCase):
    def test_only_an_own_pod_is_an_address(self):
        self.assertTrue(self_hosted.is_pod_url(POD))
        for bad in ('https://api.openai.com/v1/chat/completions',POD.replace('https','http'),POD+'?k=1','https://x@abcd1234efgh-8000.proxy.runpod.net/v1/chat/completions',
                    'https://abcd1234efgh-8000.proxy.runpod.net.evil.com/v1/chat/completions',None):
            self.assertFalse(self_hosted.is_pod_url(bad),bad)
    def test_ask_uses_the_pod_and_retries_a_truncated_answer(self):
        sent=[]
        replies=[sse('{"a"','length'),sse('{"a":1}')]
        def fake(request,timeout):
            sent.append(json.loads(request.data));self.assertEqual(request.get_header('Authorization'),'Bearer k');return replies.pop(0)
        with patch.dict(os.environ,{'GB2_LLM_KEY':'k'}),patch.object(self_hosted,'urlopen',fake),patch.object(self_hosted.time,'sleep'):
            got=runtime.ask(SimpleNamespace(local_chat_url=POD,model='m',inference_timeout=60),'i',{'x':1},max_tokens=100)
        self.assertEqual(got,{'a':1})
        self.assertEqual([s['temperature'] for s in sent],[0.6,0.8])
        self.assertGreater(sent[0]['max_tokens'],self_hosted.REASONING_TOKENS)
    def test_a_different_model_is_never_accepted(self):
        with patch.dict(os.environ,{'GB2_LLM_KEY':'k'}),patch.object(self_hosted,'urlopen',lambda *a,**k:sse('{"a":1}',model='weak')),patch.object(self_hosted.time,'sleep'):
            with self.assertRaisesRegex(ValueError,'identity'):
                self_hosted.complete(POD,'m','i',{},max_tokens=9,timeout=60,parse=json.loads)

class Exam(unittest.TestCase):
    def test_keys_pass_themselves_and_never_reach_a_prompt(self):
        for c in exam.KEYED:
            key={k:sorted(v) if isinstance(v,set) else v for k,v in c['key'].items()}
            self.assertTrue(all(exam.score(c,key).values()),c['id'])
            self.assertEqual(set(c['ask']),set(c['key']))
            self.assertNotIn("'key'",str(exam.prompt(c)))
    def test_the_sample_keys_are_what_the_exact_binomial_says(self):
        from math import comb
        def upper(n,k,p=.006):return 1-sum(comb(n,i)*p**i*(1-p)**(n-i) for i in range(k))
        self.assertGreater(upper(240,3),.025);self.assertLess(upper(6000,78),.025)
    def test_a_failed_call_is_a_failure_not_an_answer(self):
        def infer(*_):raise ValueError('down')
        r=exam.run(infer,samples=1)
        self.assertEqual(r['keyed_total'][0],0);self.assertFalse(r['complete'])
    def test_null_is_right_only_where_the_facts_do_not_settle_it(self):
        self.assertTrue(exam.matches(None,None));self.assertFalse(exam.matches(None,0));self.assertFalse(exam.matches(5,None))

class Ledger(unittest.TestCase):
    A={'claims':{'1':{'q':1}},'cycles':[{'id':'a'}],'research_decisions':[{'d':1}]}
    def test_divergent_sessions_keep_both_histories(self):
        x={'claims':{'1':{'q':1},'2':{'q':2}},'cycles':[{'id':'a'},{'id':'b'}],'research_decisions':[{'d':1},{'d':2}]}
        y={'claims':{'1':{'q':1},'3':{'q':3}},'cycles':[{'id':'a'},{'id':'c'}],'research_decisions':[{'d':1},{'d':3}]}
        m=gpu_session.merge_ledgers(x,y)
        self.assertTrue(gpu_session.extends(m,x));self.assertEqual([c['id'] for c in m['cycles']],['a','b','c'])
        self.assertEqual(set(m['claims']),{'1','2','3'});self.assertEqual(len(m['research_decisions']),3)
    def test_a_rewritten_record_is_refused(self):
        with self.assertRaises(ValueError):gpu_session.merge_ledgers(self.A,{'claims':{'1':{'q':9}},'cycles':[]})
        self.assertFalse(gpu_session.extends({'claims':{},'cycles':[]},self.A))

class Upload(unittest.TestCase):
    def test_the_uploading_runner_can_read_what_the_container_wrote(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'public-research-state.json';runtime.persist_state(f,{'a':1})
            self.assertEqual(f.stat().st_mode&0o077,0)
            gpu_session.readable(d);self.assertEqual(f.stat().st_mode&0o044,0o044)

if __name__=='__main__':unittest.main()
