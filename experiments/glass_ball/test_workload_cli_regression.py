"""Exercise the exact python -m entrypoint used by protected V5."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from reviewed_source_priority import fingerprint,digest,KEYS

class WorkloadCLI(unittest.TestCase):
 def test_real_cli_preserves_exact_source_count_but_never_admits_hard_task(self):
  names=['case'+str(i) for i in range(28)]
  question={'kind':'web','phrase':'scoped commercial purchase','decision_target':'dimension_competition','to_learn':'Compare equivalent supplier terms and buyer scope.'}
  frame={'customer':'business buyer','job':'one matched unit'}
  pages=[];items=[];rows=[]
  for i,n in enumerate(names):
   page={'kind':'web','url':'https://example.invalid/'+n,'text':'Synthetic exact source '+n};page['text_sha256']=digest(page['text']);pages.append(page)
   q=dict(candidate=n,kind=question['kind'],phrase=question['phrase'],decision_target=question['decision_target'],url=page['url'],text_sha256=page['text_sha256'],source_kind='web',buyer=frame['customer'],transaction=frame['job'],question=question['to_learn']);q['id']=fingerprint([q[k] for k in KEYS]);items.append(q)
   revised=dict(question); revised['to_learn']+=' Changed.' if i==27 else ''
   rows.append({'name':n,'frame':frame,'queries':[question],'focus_question':revised})
  b={'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':'a'*64,'candidates':rows,'pages':pages,'candidate_pages':{n:[pages[i]['url']] for i,n in enumerate(names)},'question_screen_receipts':[dict(q,own_question=True) for q in items],'focus':{'names':names}}
  r={'protocol':'gb2_codex_review_request_v1','context':{'run':'fixture'},'ledger_fingerprint':b['ledger_fingerprint'],'bundle_fingerprint':fingerprint(b),'batches':[items]}
  s={'protocol':'gb2_protected_codex_preflight_v2','authority':'PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION','gate_status':'PASS','run_context':r['context'],'ledger_fingerprint':b['ledger_fingerprint'],'bundle_fingerprint':r['bundle_fingerprint'],'accepted':[dict(candidate=q['candidate'],question_sha256=q['id'],source_sha256=q['text_sha256'],quote_sha256='b'*64,decision='ANSWERS_QUESTION') for q in items]}
  with tempfile.TemporaryDirectory() as tmp:
   args=[]
   for name,obj in [('bundle',b),('request',r),('summary',s)]:
    path=Path(tmp)/f'{name}.json';path.write_text(json.dumps(obj));args.extend(['--'+name,str(path)])
   run=subprocess.run([sys.executable,'-m','reviewed_source_priority',*args,'--require-workload-minutes','25'],cwd=Path(__file__).parent,capture_output=True,text=True)
   self.assertNotEqual(run.returncode,0,run.stdout+run.stderr)
   out=json.loads(run.stdout);self.assertEqual(out['workload']['source_ready'],27);self.assertEqual(out['workload']['reviewed_ready'],0);self.assertEqual(out['ready_names'],[]);self.assertEqual(set(out['deferred_names']),set(names));self.assertEqual(set(out['source_ready_names']),set(names)-{'case27'});self.assertFalse(out['workload']['rental_authorized'])
   self.assertEqual(out['workload']['decision'],'HOLD_MISSING_AUTHENTICATED_EXCLUSIVE_TASK_REVIEW')
   self.assertEqual(out['workload']['source_only_comparator']['decision'],'WORKLOAD_SUFFICIENT_ESTIMATE_ONLY')
   # Exact receipt mutation changes the diagnostic source count, never the hard-task count.
   s['accepted'].pop(0);(Path(tmp)/'summary.json').write_text(json.dumps(s));run=subprocess.run([sys.executable,'-m','reviewed_source_priority',*args,'--require-workload-minutes','25'],cwd=Path(__file__).parent,capture_output=True,text=True)
   self.assertNotEqual(run.returncode,0);out=json.loads(run.stdout);self.assertEqual(out['workload']['source_ready'],26);self.assertEqual(out['workload']['reviewed_ready'],0);self.assertEqual(out['ready_names'],[])
