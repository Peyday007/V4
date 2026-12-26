"""Controlled original GitHub API/artifact transport. No network or auth claims.
Run with V5_PROPOSAL_ROOT pointing at exact tested V5 proposal checkout.
"""
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone
import unittest
import zipfile

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent))
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
auth=load('native_origin',BASE/'v5-native-replay-origin-proposal.py')
V5=Path(os.environ['V5_PROPOSAL_ROOT'])
gate=load('native_gate',V5/'scripts/gb2-review-gate.py')
frame_export=load('native_frame_export',V5/'scripts/gb2-native-frame-public.py')
from test_exclusive_native_prepare import native_fixture

RUN=51900525119
SHA='a'*40  # controlled only; no approved or deployed producer claim
CTX={'GITHUB_RUN_ID':str(RUN),'GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':SHA}
START='2026-12-26T05:04:38Z';ISSUED='2026-12-26T05:06:00Z';CREATED='2026-12-26T05:07:00Z';REVIEWED='2026-12-26T05:08:00Z';END='2026-12-26T05:12:01Z'
NOW=datetime(2026,12,26,6,20,tzinfo=timezone.utc)

def archive(files):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,value in files.items():z.writestr(name,json.dumps(value))
    return stream.getvalue()

def comment(body,cid):
    return {'id':cid,'user':{'id':gate.APPROVED_CODEX_ID},'body':json.dumps(body),
           'issue_url':f'https://api.github.com/repos/{gate.REVIEW_REPO}/issues/{gate.REVIEW_ISSUE}',
           'created_at':REVIEWED,'updated_at':REVIEWED}

class OriginalNativeReviewTests(unittest.TestCase):
    def setUp(self):
        f=native_fixture();bundle=f['bundle']
        self.request=gate.review_request(bundle,CTX,ISSUED)
        responses=[]
        for batch in gate.build_batches(bundle):
            ds=[]
            for item in gate.with_controls(batch):
                control=next((x[-1] for x in gate.CONTROLS if x[0]==item['id']),None)
                decision=control or 'INSUFFICIENT'
                ds.append({'id':item['id'],'decision':decision,'quote':item['excerpts'][0] if decision!='INSUFFICIENT' else '',
                           'reason':'Controlled exact transport only; no commercial finding.'})
            responses.append({'decisions':ds})
        self.body={'protocol':gate.REVIEW_PROTOCOL,'context':CTX,'bundle_fingerprint':gate.fingerprint(bundle),
                   'request_fingerprint':gate.fingerprint(self.request),'responses':responses}
        self.source_comment=comment(self.body,42)
        response,identity=gate.comment_response(self.source_comment,self.request)
        receipt=gate.external_receipt(bundle,self.request,response,identity,CTX)
        admitted,count=gate.validate_receipt(bundle,receipt,CTX,enforce_minimum=False)
        self.summary=gate.native_prepare_summary(bundle,receipt,admitted,count)
        catalog='b'*64
        self.disposition={'protocol':'gb2_native_reviewed_disposition_summary_v1','authority':'HASH_ONLY_REPLAY_LINK_NOT_QUALIFICATION',
                          'starting_ledger_sha256':bundle['ledger_fingerprint'],'catalog_sha256':catalog,'compact_private_sha256':'c'*64,
                          'source_request_fingerprint':gate.fingerprint(self.request),'source_response_fingerprint':gate.fingerprint(self.body),
                          'source_summary_fingerprint':gate.fingerprint(self.summary),'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        q='Controlled synthetic independent operator receives delivery request.'
        item={'candidate':'fixture','task_id':'d'*24,'request_fingerprint':'e'*64,'question':'What unit is being sold?',
              'sources':[{'url':'https://example.org/fixture','kind':'web','body_sha256':hashlib.sha256(q.encode()).hexdigest(),'excerpt':q}]}
        original={'protocol':frame_export.REQUEST,'authority':'FRAMING_HYPOTHESIS_ONLY_NOT_SOURCE_ADMISSION',
                  'ledger_fingerprint':bundle['ledger_fingerprint'],'catalog_fingerprint':catalog,'bundle_fingerprint':gate.fingerprint(bundle),
                  'tasks':[dict(item,id=gate.fingerprint(item))],'instruction':'Controlled fixture only.',
                  'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        self.frame=frame_export.public_packet(original,CTX,ISSUED)
        self.frame_body={'protocol':auth.FRAME_EXTERNAL,'context':CTX,'public_request_fingerprint':gate.fingerprint(self.frame),
                         'response':{'protocol':frame_export.RESPONSE,'request_fingerprint':self.frame['private_request_fingerprint'],
                                     'decisions':[{'id':original['tasks'][0]['id'],'decision':'INSUFFICIENT','frame':None,'quotes':[],'reason':'Fixture only.'}]}}
        self.frame_comment=comment(self.frame_body,43)
        self.pre={'native_only':True,'ledger_fingerprint':bundle['ledger_fingerprint'],'native_scoped_association_count':1,
                  'native_constraint_association_count':0,'native_frame_request_count':1}
        self.run={'id':RUN,'run_attempt':1,'head_sha':SHA,'head_branch':'production','event':'workflow_dispatch','workflow_id':auth.WORKFLOW_ID,
                  'path':auth.WORKFLOW,'repository':{'id':auth.REPO_ID},'head_repository':{'id':auth.REPO_ID},'status':'completed',
                  'conclusion':'success','run_started_at':START,'updated_at':END}
        steps=['CPU evidence preparation before any GPU is rented','Every receipt, failures included',
               'Native CPU-only independent source review (no rental authority)','Native CPU-only reassert real independent source receipt',
               'Prepare native selected tasks from exact protected originals (CPU only)','Export bounded unscoped native framing request (free hypothesis only)']
        self.job={'name':'GB2 on a self-hosted model','run_id':RUN,'run_attempt':1,'head_sha':SHA,'status':'completed',
                  'steps':[{'name':s,'conclusion':'success'} for s in steps]+[{'name':s,'conclusion':'skipped'} for s in ('Rent the card','GB2 uses it','Give the card back')]}
        self.calls=[];self.comments=[self.source_comment,self.frame_comment];self.direct={42:self.source_comment,43:self.frame_comment}
        self.refresh()

    def refresh(self):
        self.archives={1:archive({'preflight-summary.json':self.pre,'independent-preflight-summary.json':self.summary,
                                  'native-reviewed-disposition-summary.json':self.disposition}),
                       2:archive({'request.json':self.request}),3:archive({'request.json':self.frame})}
        self.artifacts=[]
        for ident,name in ((1,auth.RECEIPTS),(2,auth.SOURCE),(3,auth.FRAME)):
            raw=self.archives[ident]
            self.artifacts.append({'id':ident,'name':name,'size_in_bytes':len(raw),'expired':False,'created_at':CREATED,
                                   'expires_at':'2027-01-02T05:07:00Z','digest':'sha256:'+hashlib.sha256(raw).hexdigest(),
                                   'workflow_run':{'id':RUN,'repository_id':auth.REPO_ID,'head_repository_id':auth.REPO_ID,'head_branch':'production','head_sha':SHA}})

    def fetch(self,path,token):
        self.assertEqual(token,'fixture-only')
        if path==f'{auth.ROOT}/actions/runs/{RUN}':return self.run
        if '/attempts/1/jobs?' in path:return {'jobs':[self.job],'total_count':1}
        if 'artifacts?' in path:return {'artifacts':self.artifacts,'total_count':len(self.artifacts)}
        if 'comments?' in path:return self.comments
        if '/issues/comments/' in path:return self.direct[int(path.rsplit('/',1)[1])]
        raise AssertionError(path)

    def download(self,ident,token):
        self.assertEqual(token,'fixture-only');self.calls.append(ident)
        return self.archives[ident]

    def run_auth(self):
        return auth.authenticate(gate,RUN,1,SHA,'fixture-only',fetch=self.fetch,download=self.download,now=NOW)

    def test_both_exact_lanes_bound_and_each_archive_only_once(self):
        result=self.run_auth()
        self.assertEqual(result['source']['response'],self.body)
        self.assertEqual(result['frame']['response'],self.frame_body['response'])
        self.assertEqual(result['frame']['origin']['artifact_id'],3)
        self.assertEqual(result['frame']['origin']['review_comment_id'],43)
        self.assertEqual(self.calls,[1,2,3])

    def test_malformed_run_or_paid_execution_cannot_replay(self):
        for field,value in [('head_sha','b'*40),('run_attempt',2),('head_branch','other'),('workflow_id',1),('status','in_progress'),('event','push')]:
            with self.subTest(field=field):
                self.setUp();self.run[field]=value
                with self.assertRaises(ValueError):self.run_auth()
        self.setUp();next(s for s in self.job['steps'] if s['name']=='Rent the card')['conclusion']='success'
        with self.assertRaises(ValueError):self.run_auth()

    def test_unbound_archive_digest_duplicate_stale_missing_lane(self):
        for kind in ('digest','duplicate','foreign','attempt','missing','expired'):
            with self.subTest(kind=kind):
                self.setUp()
                if kind=='digest':self.archives[3]+=b'corruption'
                if kind=='duplicate':self.artifacts.append(copy.deepcopy(self.artifacts[2]))
                if kind=='foreign':self.artifacts[1]['workflow_run']['head_sha']='b'*40
                if kind=='attempt':self.artifacts[2]['created_at']='2026-12-26T05:00:00Z'
                if kind=='missing':self.artifacts.remove(self.artifacts[2])
                if kind=='expired':self.artifacts[2]['expired']=True
                with self.assertRaises(ValueError):self.run_auth()

    def test_source_and_frame_comments_must_be_unique_actual_unchanged(self):
        for kind in ('duplicate-source','duplicate-frame','edited-frame','wrong-reviewer','different-frame-request','changed-original','missing-frame'):
            with self.subTest(kind=kind):
                self.setUp()
                if kind=='duplicate-source':self.comments.append(dict(self.source_comment,id=44))
                if kind=='duplicate-frame':self.comments.append(dict(self.frame_comment,id=44))
                if kind=='edited-frame':self.frame_comment['updated_at']=END
                if kind=='wrong-reviewer':self.frame_comment['user']['id']=100
                if kind=='different-frame-request':
                    body=copy.deepcopy(self.frame_body);body['public_request_fingerprint']='d'*64;self.frame_comment['body']=json.dumps(body)
                if kind=='changed-original':self.direct[43]=dict(self.frame_comment,updated_at=END)
                if kind=='missing-frame':self.comments=[self.source_comment]
                with self.assertRaises(ValueError):self.run_auth()

    def test_cross_lane_catalog_and_original_summary_refused(self):
        for key,value in [('catalog_sha256','f'*64),('source_summary_fingerprint','f'*64),('starting_ledger_sha256','f'*64)]:
            with self.subTest(key=key):
                self.setUp();self.disposition[key]=value;self.refresh()
                with self.assertRaises(ValueError):self.run_auth()

    def test_original_legacy_run_without_native_step_refused(self):
        self.job['steps']=[s for s in self.job['steps'] if not s['name'].startswith('Native CPU-only')]
        with self.assertRaises(ValueError):self.run_auth()

if __name__=='__main__':unittest.main()
