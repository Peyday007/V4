"""Controlled transport controls only, no commercial or authenticated review."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import exclusive_native_runner as runner
from test_exclusive_native_prepare import native_fixture, rebind


PRIVATE_SENTINEL='LEAKTEST_PRIVATE_FRAME https://example.invalid/private-only/receipt'
PUBLIC_KEYS={'protocol','authority','mode','hold','manifest_sha256','artifact_sha256',
             'effective_starting_ledger_fingerprint','bundle_fingerprint','source_request_fingerprint',
             'source_response_fingerprint','source_summary_fingerprint','native_preparation_fingerprint',
             'private_result_sha256','counts','quote_commitments_checked','actual_body_quotes_checked',
             'reviewer_authenticated','requires_task_review','commercial_qualification','rental_authorized','paid_ready'}


def write_inputs(path):
    f=native_fixture()
    # Real output contains this private field, plus the original fixture quote
    # and source URL. None may appear in the public counts/hash receipt.
    f['ledger']['investigations']['dossiers']['fixture'][0]['frame']['business']=PRIVATE_SENTINEL
    f['bundle']['candidates'][0]['frame']['business']=PRIVATE_SENTINEL
    rebind(f)
    for role in runner.adapter.NATIVE:
        data=json.dumps(f[role],ensure_ascii=False,sort_keys=True,indent=2).encode()
        (path/(role+'.json')).write_bytes(data)
    return f


def raw_hashes(path):
    return {role:hashlib.sha256((path/(role+'.json')).read_bytes()).hexdigest()
            for role in runner.adapter.NATIVE}


def manifest_hash(artifacts):
    raw=(json.dumps({'protocol':runner.adapter.MANIFEST_PROTOCOL,'artifacts':artifacts},
                    sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode()
    return hashlib.sha256(raw).hexdigest()


class PrivateRunnerTests(unittest.TestCase):
    def test_private_output_and_public_exact_allowlist_with_original_bytes_unchanged(self):
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            source,output=Path(a),Path(b)
            fixture=write_inputs(source);before={p.name:p.read_bytes() for p in source.iterdir()}
            hashes=raw_hashes(source);pin=manifest_hash(hashes)
            public=runner.run(source,output,mode='prepare',expected_manifest_sha256=pin)
            self.assertEqual(set(public),PUBLIC_KEYS)
            self.assertEqual(public['manifest_sha256'],pin)
            self.assertEqual(public['artifact_sha256'],hashes)
            self.assertEqual(public['counts']['free_drafts'],1)
            self.assertEqual(public['counts']['paid_ready'],0)
            self.assertTrue(all(public[k] is False for k in runner.FALSE_FLAGS))
            raw=(output/runner.RESULT_NAME).read_bytes()
            self.assertEqual(public['private_result_sha256'],hashlib.sha256(raw).hexdigest())
            quote=fixture['source_response']['responses'][0]['decisions'][0]['quote']
            url=fixture['source_request']['batches'][0][0]['url']
            private_text=raw.decode();public_text=json.dumps(public)
            for value in (PRIVATE_SENTINEL,quote,url):
                self.assertIn(value,private_text)
                self.assertNotIn(value,public_text)
            self.assertNotIn('native_free_drafts',public_text)
            self.assertNotIn('reviewer_identity',public_text)
            self.assertNotIn('https:',public_text)
            self.assertEqual((output/runner.RESULT_NAME).stat().st_mode&0o077,0)
            self.assertEqual([p.name for p in output.iterdir()],[runner.RESULT_NAME])
            self.assertEqual({p.name:p.read_bytes() for p in source.iterdir()},before)

    def test_prepare_only_insufficient_source_review_structural_handoff(self):
        from reviewed_source_priority import ReviewedSources
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            p,out=Path(a),Path(b);f=write_inputs(p)
            summary=f['source_summary']
            self.assertEqual(summary['ready_candidate_count'],1)
            summary.update(authority='PROTECTED_AUTHENTICATED_NATIVE_CPU_PREPARE_ONLY_NOT_QUALIFICATION_OR_RENTAL',
                gate_mode='NATIVE_CPU_PREPARE_ONLY',gate_status='INSUFFICIENT_DECISION_EVIDENCE',
                rental_authorized=False,paid_ready=0)
            (p/'source_summary.json').write_text(json.dumps(summary))
            # The general paid-source routing surface must refuse even a
            # structurally sound free-only authenticated summary.
            with self.assertRaises(ValueError):
                ReviewedSources(f['bundle'],f['source_request'],summary)
            result=runner.run(p,out,mode='prepare',expected_manifest_sha256=manifest_hash(raw_hashes(p)))
            self.assertEqual(result['counts']['free_drafts'],1)
            self.assertEqual(result['counts']['paid_ready'],0)
            self.assertFalse(result['rental_authorized'])
            self.assertFalse(result['reviewer_authenticated'])
            self.assertFalse(result['commercial_qualification'])
            for change in ({'rental_authorized':True},{'paid_ready':1},{'gate_mode':'research'},
                           {'ready_candidate_count':6},{'gate_status':'PASS'}):
                with self.subTest(change=change), tempfile.TemporaryDirectory() as c:
                    (p/'source_summary.json').write_text(json.dumps(dict(summary,**change)))
                    with self.assertRaises(ValueError):
                        runner.run(p,c,mode='prepare',expected_manifest_sha256=manifest_hash(raw_hashes(p)))
                    self.assertFalse(list(Path(c).iterdir()))

    def test_prepare_only_zero_accepted_retains_all_questions_without_paid_authority(self):
        from reviewed_source_priority import ReviewedSources
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            p,out=Path(a),Path(b);f=write_inputs(p)
            summary=f['source_summary']
            summary.update(authority='PROTECTED_AUTHENTICATED_NATIVE_CPU_PREPARE_ONLY_NOT_QUALIFICATION_OR_RENTAL',
                gate_mode='NATIVE_CPU_PREPARE_ONLY',gate_status='INSUFFICIENT_DECISION_EVIDENCE',
                rental_authorized=False,paid_ready=0,accepted=[],ready_candidate_count=0)
            d=f['source_response']['responses'][0]['decisions'][0]
            d.update(decision='INSUFFICIENT',quote='',reason='Synthetic unresolved question.')
            rebind(f)
            for role in runner.adapter.NATIVE:
                (p/(role+'.json')).write_text(json.dumps(f[role]))
            result=runner.run(p,out,mode='prepare',expected_manifest_sha256=manifest_hash(raw_hashes(p)))
            self.assertEqual(result['counts']['free_drafts'],1)
            private=json.loads((out/runner.RESULT_NAME).read_text())
            record=private['preparation']['records']['fixture']
            self.assertEqual(record['reviewed_sources'],[])
            self.assertEqual(record['unanswered_source_question_ids'],[d['id']])
            self.assertIn('NO_REVIEWED_SOURCE_SCOPE',record['deferred_reasons'])
            self.assertEqual(record['route'],'DEFER_FREE_OR_EXTERNAL_WORK')
            self.assertEqual(result['counts']['selected_source_questions'],1)
            self.assertEqual(result['counts']['other_source_questions'],1)
            self.assertFalse(result['rental_authorized'])
            self.assertFalse(result['commercial_qualification'])
            with self.assertRaises(ValueError):
                ReviewedSources(f['bundle'],f['source_request'],dict(summary,gate_status='PASS',ready_candidate_count=6))

    def test_cli_stdout_is_public_only_and_failed_payload_is_not_echoed(self):
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b,tempfile.TemporaryDirectory() as c:
            source=Path(a);write_inputs(source)
            cmd=[sys.executable,'-m','exclusive_native_runner','--mode','prepare','--inputs',a,'--private-output-dir',b]
            ok=subprocess.run(cmd,capture_output=True,text=True,check=True)
            self.assertEqual(set(json.loads(ok.stdout)),PUBLIC_KEYS)
            self.assertEqual(ok.stderr,'')
            self.assertNotIn(PRIVATE_SENTINEL,ok.stdout)
            broken=json.loads((source/'private_receipt.json').read_bytes())
            broken['responses'][0]['decisions'][0]['quote']=PRIVATE_SENTINEL
            (source/'private_receipt.json').write_text(json.dumps(broken))
            cmd[-1]=c
            bad=subprocess.run(cmd,capture_output=True,text=True)
            self.assertNotEqual(bad.returncode,0)
            self.assertEqual(bad.stdout,'')
            self.assertNotIn(PRIVATE_SENTINEL,bad.stderr)
            self.assertFalse(list(Path(c).iterdir()))

    def test_wrong_pin_mode_missing_receipt_and_prior_output_are_fail_closed(self):
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            p,out=Path(a),Path(b);write_inputs(p)
            with self.assertRaisesRegex(ValueError,'prepare mode'): runner.run(p,out,mode='research')
            with self.assertRaisesRegex(ValueError,'pinned manifest mismatch'):
                runner.run(p,out,mode='prepare',expected_manifest_sha256='0'*64)
            self.assertFalse(list(out.iterdir()))
            raw=(p/'private_receipt.json').read_bytes();(p/'private_receipt.json').unlink()
            with self.assertRaises(FileNotFoundError): runner.run(p,out,mode='prepare')
            self.assertFalse(list(out.iterdir()))
            (p/'private_receipt.json').write_bytes(raw)
            runner.run(p,out,mode='prepare')
            previous=(out/runner.RESULT_NAME).read_bytes()
            with self.assertRaisesRegex(ValueError,'refusing to replace'):
                runner.run(p,out,mode='prepare')
            self.assertEqual((out/runner.RESULT_NAME).read_bytes(),previous)

    def test_directory_permissions_overlap_symlink_and_artifact_bounds(self):
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            p,out=Path(a),Path(b);write_inputs(p)
            with self.assertRaisesRegex(ValueError,'directories must be separate'):
                runner.run(p,p,mode='prepare')
            out.chmod(0o755)
            with self.assertRaisesRegex(ValueError,'owner-only'): runner.run(p,out,mode='prepare')
            out.chmod(0o700)
            raw=(p/'bundle.json').read_bytes();(p/'bundle.json').unlink()
            (out/'target').write_bytes(raw);(p/'bundle.json').symlink_to(out/'target')
            with self.assertRaises(OSError): runner.run(p,out,mode='prepare')
            (p/'bundle.json').unlink();(p/'bundle.json').write_bytes(raw)
            with patch.object(runner.prep,'MAX_LEDGER',8):
                with self.assertRaisesRegex(ValueError,'bounded original'): runner.run(p,out,mode='prepare')
            self.assertFalse((out/runner.RESULT_NAME).exists())
            self.assertEqual([x.name for x in out.iterdir()],['target'])

    def test_untrusted_extra_fields_never_export_and_unsafe_values_refuse(self):
        original=runner.adapter.replay
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            p,out=Path(a),Path(b);write_inputs(p)
            def extra(*args):
                value=original(*args)
                value['untrusted_public_extra']=PRIVATE_SENTINEL
                return value
            with patch.object(runner.adapter,'replay',extra):
                public=runner.run(p,out,mode='prepare')
            self.assertNotIn(PRIVATE_SENTINEL,json.dumps(public))
            self.assertIn(PRIVATE_SENTINEL,(out/runner.RESULT_NAME).read_text())
            self.assertEqual(set(public),PUBLIC_KEYS)
            (out/runner.RESULT_NAME).unlink()
            for key,unsafe in (('reviewer_authenticated',True),('manifest_sha256',PRIVATE_SENTINEL),
                               ('actual_body_quotes_checked',PRIVATE_SENTINEL),('mode','HISTORICAL_CAPTURE_ONLY')):
                with self.subTest(key=key):
                    def unsafe_field(*args):
                        result=original(*args)
                        result[key]=unsafe
                        return result
                    with patch.object(runner.adapter,'replay',unsafe_field):
                        with self.assertRaises(ValueError): runner.run(p,out,mode='prepare')
                    self.assertFalse(list(out.iterdir()))


if __name__=='__main__': unittest.main()
