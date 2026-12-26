"""Controlled protected API fixtures, not authenticated new research."""
import copy
import hashlib
import json
import unittest
from . import test_v5_native_replay_origin_v2_proposal as v2
from . import test_v5_native_replay_origin_proposal as f

AUTH=v2.AUTH
COORD=f.load('native_continuation_coord',f.BASE/'v5-native-continuation-coordinator-proposal.py')
TOKEN='fixture-only'
BOOT=100
CURRENT=101
SHA=f.SHA
BOOT_ID={'run_id':BOOT,'run_attempt':1,'producer_sha':SHA}

def run(ident,start,end,status='completed',event='workflow_dispatch',attempt=1,sha=SHA):
    return {'id':ident,'run_attempt':attempt,'head_sha':sha,'head_branch':'production','event':event,
            'workflow_id':AUTH.WORKFLOW_ID,'path':AUTH.WORKFLOW,'repository':{'id':AUTH.REPO_ID},
            'head_repository':{'id':AUTH.REPO_ID},'status':status,'conclusion':'success' if status=='completed' else None,
            'run_started_at':start,'updated_at':end}

def job(r,start,end,status='completed',marker=True):
    return {'name':COORD.JOB,'run_id':r['id'],'run_attempt':r['run_attempt'],'head_sha':r['head_sha'],'status':status,
            'started_at':start,'completed_at':end,'steps':[{'name':COORD.MARKER,'conclusion':'success' if marker else 'failure'}]}

class CensusTests(unittest.TestCase):
    def setUp(self):
        b=run(BOOT,'2026-12-26T05:00:00Z','2026-12-26T05:10:00Z')
        r=run(CURRENT,'2026-12-26T05:30:00Z','2026-12-26T05:31:00Z','in_progress')
        self.runs={BOOT:b,CURRENT:r}
        self.jobs={BOOT:[job(b,b['run_started_at'],b['updated_at'])],CURRENT:[job(r,r['run_started_at'],None,'in_progress')]}
        self.context={'GITHUB_RUN_ID':str(CURRENT),'GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':SHA}

    def add(self,ident,start='2026-12-26T05:15:00Z',end='2026-12-26T05:20:00Z',status='completed',marker=True,**kw):
        r=run(ident,start,end,status,**kw);self.runs[ident]=r
        self.jobs[ident]=[job(r,start,end,status,marker)]

    def fetch(self,path,token):
        self.assertEqual(token,TOKEN)
        if '/workflows/' in path:return {'total_count':len(self.runs),'workflow_runs':list(reversed(self.runs.values()))}
        if '/attempts/' in path:
            rid=int(path.split('/runs/')[1].split('/')[0]);return {'total_count':len(self.jobs[rid]),'jobs':self.jobs[rid]}
        return self.runs[int(path.rsplit('/',1)[1])]

    def resolve(self):
        return COORD.resolve_predecessor(AUTH,self.context,BOOT_ID,{SHA},fetch=self.fetch,token=TOKEN)

    def test_selects_execution_order_even_lower_dispatch_id(self):
        self.add(104,'2026-12-26T05:12:00Z','2026-12-26T05:15:00Z')
        self.add(99,'2026-12-26T05:18:00Z','2026-12-26T05:22:00Z')
        self.assertEqual(self.resolve()['run_id'],99)

    def test_bootstrap_or_queued_without_execution(self):
        self.add(102,status='queued');self.jobs[102]=[]
        self.assertTrue(self.resolve()['is_bootstrap'])

    def test_skip_only_exact_proven_no_research_or_ledger_write(self):
        self.add(102,marker=False)
        for name in COORD.NO_WORK:
            self.jobs[102][0]['steps'].append({'name':name,'conclusion':'skipped','started_at':'2026-12-26T05:19:00Z','completed_at':'2026-12-26T05:19:00Z'})
        self.assertTrue(self.resolve()['is_bootstrap'])
        next(s for s in self.jobs[102][0]['steps'] if s['name']==COORD.CPU)['conclusion']='failure'
        with self.assertRaises(ValueError):self.resolve()

    def test_never_falls_back_after_failed_or_unapproved_execution(self):
        for kind in ('failed_marker','unknown_producer','active','other_mode','rerun','overlap'):
            self.setUp()
            kwargs={}
            if kind=='failed_marker':kwargs['marker']=False
            if kind=='unknown_producer':kwargs['sha']='b'*40
            if kind=='active':kwargs['status']='in_progress'
            if kind=='other_mode':kwargs['event']='push'
            if kind=='rerun':kwargs['attempt']=2
            if kind=='overlap':kwargs['end']='2026-12-26T05:35:00Z'
            self.add(102,**kwargs)
            with self.subTest(kind=kind),self.assertRaises(ValueError):self.resolve()

class ContextTests(unittest.TestCase):
    def setUp(self):
        self.h=v2.TransportAuthTests();self.h.setUp();self.h.prepare()
        t=self.h.f;self.t=t
        t.job.update(started_at=f.START,completed_at=f.END)
        window={COORD.MARKER:('2026-12-26T05:04:40Z','2026-12-26T05:05:00Z'),
                COORD.CPU:('2026-12-26T05:05:01Z','2026-12-26T05:06:01Z'),
                COORD.EXPORT:('2026-12-26T05:06:02Z','2026-12-26T05:06:03Z'),
                COORD.UPLOAD:('2026-12-26T05:06:55Z','2026-12-26T05:07:05Z')}
        t.job['steps'].append({'name':COORD.MARKER,'conclusion':'success'})
        for s in t.job['steps']:
            if s['name'] in window:s['started_at'],s['completed_at']=window[s['name']]
        self.identity={'run_id':f.RUN,'run_attempt':1,'producer_sha':SHA,'is_bootstrap':False,
                       'session_started_at':f.START,'session_completed_at':f.END}
        self.catalog=self.h.receipt['catalog_fingerprint'];self.base=t.pre['ledger_fingerprint']
        self.context={'protocol':COORD.CONTEXT_PROTOCOL,'context':f.CTX,'selection_at':'2026-12-26T05:05:10Z',
            'base_fingerprint':self.base,'catalog_fingerprint':self.catalog,'ledger_fingerprint':self.base,
            'bundle_fingerprint':self.h.receipt['bundle_fingerprint'],'transport_checkpoint_fingerprint':t.pre['native_transport_checkpoint_fingerprint'],
            'starting_overlay_fingerprint':None,'starting_overlay_sha256':None,'generation':0,'previous_origin':None,
            'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        self.overlay=None
        self.archive()

    def archive(self):
        self.t.pre['native_continuation_context']=self.context
        files={'preflight-summary.json':self.t.pre,'native-transport-checkpoint.json':self.h.receipt}
        if self.overlay is not None:files['starting-overlay.json']=self.overlay
        data=f.archive(files);self.t.archives[1]=data
        art=self.t.artifacts[0];art.update(digest='sha256:'+hashlib.sha256(data).hexdigest(),size_in_bytes=len(data))

    def call(self):
        return COORD.authenticate_predecessor(AUTH,f.gate,self.identity,fetch=self.t.fetch,download=self.t.download,
                token=TOKEN,expected_base=self.base,expected_catalog=self.catalog,now=f.NOW)

    def test_authenticate_exact_clock_and_transport_once(self):
        got=self.call();self.assertEqual(got['selection_at'],self.context['selection_at'])
        self.assertEqual(got['packet']['transport']['receipt'],self.h.receipt);self.assertEqual(self.t.calls,[1])
        self.assertIsNone(got['starting_overlay'])

    def test_reject_unbound_clock_or_artifact_or_state(self):
        for field,value in [('selection_at','2026-12-26T05:04:59Z'),('selection_at','2026-12-26T05:06:03Z'),
                            ('ledger_fingerprint','0'*64),('bundle_fingerprint','0'*64),('generation',1),('paid_ready',1)]:
            self.setUp();self.context[field]=value;self.archive()
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):self.call()
        self.setUp();self.t.artifacts[0]['created_at']='2026-12-26T05:06:00Z'
        with self.assertRaises(ValueError):self.call()

    def test_explicit_starting_overlay_bound_to_exact_prior_origin(self):
        o={'run_id':'99','run_attempt':'1','producer_sha':SHA,'artifact_id':8,'artifact_sha256':'e'*64,'completed_at':'2026-12-26T05:03:30Z'}
        self.overlay={'protocol':'gb2_native_scheduling_overlay_v1',
            'authority':'SCHEDULING_ONLY_REQUIRES_PROTECTED_CANONICAL_PREDECESSOR','base_sha256':self.base,'catalog_sha256':self.catalog,
            'state_sha256':self.base,'generation':1,'previous_checkpoint_sha256':None,'previous_state_sha256':self.base,
            'origin':o,'selection_at':'2026-12-26T05:03:00Z','maps':{},'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        self.context.update(generation=1,previous_origin=o,starting_overlay_fingerprint=f.gate.fingerprint(self.overlay),
            starting_overlay_sha256=hashlib.sha256(json.dumps(self.overlay,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
        self.archive();self.assertEqual(self.call()['starting_overlay'],self.overlay)
        self.overlay['origin']['artifact_id']=99;self.archive()
        with self.assertRaises(ValueError):self.call()

if __name__=='__main__':unittest.main()
