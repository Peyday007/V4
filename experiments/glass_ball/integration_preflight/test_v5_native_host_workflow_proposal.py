"""Controlled syntax and host output boundaries, not deployment or approval."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import yaml
from . import test_v5_native_replay_origin_proposal as f
from . import test_v5_native_continuation_coordinator_proposal as c

HOST=f.load('native_host',f.BASE/'v5-native-continuation-host-proposal.py')
BUILD=f.load('native_build',f.BASE/'v5-native-workflow-builder-proposal.py')

class WorkflowTests(unittest.TestCase):
    def test_generated_workflow_protected_paid_steps_unchanged_and_shell_syntax(self):
        old=(f.V5/'.github/workflows/gb2-research.yml').read_text()
        gate=(f.V5/'scripts/gb2-review-gate.py').read_text()
        new,g=BUILD.build(old,gate,'f'*40,'a'*64,'b'*64,'c'*64,'d'*64)
        before=yaml.safe_load(old);after=yaml.safe_load(new)
        b={s['name']:s for s in before['jobs']['session']['steps'] if 'name' in s}
        a={s['name']:s for s in after['jobs']['session']['steps'] if 'name' in s}
        for name in ('Check remaining authorized rental budget without touching pods','Require enough exact reviewed research work before rental',
                     'Rent the card','GB2 uses it','Give the card back','Every receipt, failures included','The ledger the next run starts from'):
            self.assertEqual(a[name],b[name],name)
        self.assertEqual(before['jobs']['handback'],after['jobs']['handback'])
        self.assertEqual(before['permissions'],after['permissions'])
        self.assertEqual(before['concurrency'],after['concurrency'])
        self.assertIn('inputs.mode == \'prepare\'',a[c.COORD.MARKER]['if'])
        self.assertIn('inputs.mode == \'prepare\'',a[c.COORD.EXPORT]['if'])
        self.assertNotIn('RUNPOD_API_KEY',json.dumps(a[c.COORD.MARKER]))
        self.assertNotIn('RUNPOD_API_KEY',json.dumps(a[c.COORD.EXPORT]))
        self.assertIn('min_transport=0',a[c.COORD.CPU]['run'])
        self.assertIn('native_clocked_cli',a[c.COORD.CPU]['run'])
        self.assertIn('native_clocked_cli',a['Prepare native selected tasks from exact protected originals (CPU only)']['run'])
        for step in after['jobs']['session']['steps']:
            if 'run' in step:
                p=subprocess.run(['bash','-n'],input=step['run'],text=True,capture_output=True)
                self.assertEqual(p.returncode,0,(step.get('name'),p.stderr))
        compile(g,'gb2-review-gate.py','exec')

    def test_exact_pins_and_exact_old_shape_required(self):
        old=(f.V5/'.github/workflows/gb2-research.yml').read_text();g=(f.V5/'scripts/gb2-review-gate.py').read_text()
        for pin in ('main','',BUILD.REPLAY):
            with self.assertRaises(ValueError):BUILD.build(old,g,pin,'a'*64,'b'*64,'c'*64,'d'*64)

class HostTests(unittest.TestCase):
    def setUp(self):
        x=c.ContextTests();x.setUp();self.x=x
        self.h={'protocol':'gb2_native_protected_host_handoff_v1','context':f.CTX,'is_bootstrap':True,
                'base_sha256':'a'*64,'base_fingerprint':x.base,'catalog_sha256':'b'*64,'catalog_fingerprint':x.catalog,
                'starting_state_fingerprint':x.base,'original_selection_at':None,'packet_sha256':None,
                'previous_sha256':None,'previous_fingerprint':None,'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        self.pre={k:0 for k in ('query_count','attempted_queries','prepared_candidate_count','question_screened_candidate_count',
            'freshly_retrieved_page_count','retrieval_error_count','native_selected_task_count','native_scoped_association_count',
            'native_constraint_association_count','native_frame_request_count')}
        self.pre.update(protocol='gb2_cpu_preflight_v1',ledger_fingerprint=x.base,decision_evidence_readiness='HOLD',
                        authority='TRANSPORT_ONLY',native_only=True,native_acquisition_status='NO_NATIVE_SCOPED_BODIES_HOLD')
        self.transport=x.h.receipt
    def test_publish_allowlist_and_binding(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)
            got=HOST.publish(c.COORD,f.gate,self.h,self.x.base,self.pre,self.transport,self.x.context['selection_at'],out)
            self.assertEqual(set(got),c.COORD.CONTEXT_FIELDS)
            self.assertEqual({p.name for p in out.iterdir()},{'preflight-summary.json','native-transport-checkpoint.json'})
            self.assertFalse(got['commercial_qualification'])
    def test_refuse_raw_extra_fields_and_changed_state(self):
        for field in ('private_body','raw_review'):
            with tempfile.TemporaryDirectory() as temp:
                pre=dict(self.pre,**{field:'fixture forbidden'})
                with self.assertRaises(ValueError):
                    HOST.publish(c.COORD,f.gate,self.h,self.x.base,pre,self.transport,self.x.context['selection_at'],Path(temp))
                self.assertEqual(list(Path(temp).iterdir()),[])
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                HOST.publish(c.COORD,f.gate,self.h,'0'*64,self.pre,self.transport,self.x.context['selection_at'],Path(temp))
    def test_missing_bootstrap_policy_does_not_activate(self):
        p={'protocol':HOST.POLICY_PROTOCOL,'native_v4_pin':'f'*40,'base_sha256':'a'*64,'base_fingerprint':'b'*64,
           'catalog_sha256':'c'*64,'catalog_fingerprint':'d'*64,'reviewed_producers':[],'bootstrap_identity':None}
        with self.assertRaises(ValueError):HOST.policy(p,'f'*40)

if __name__=='__main__':unittest.main()
