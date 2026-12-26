"""Controlled credential-free replay, never substantive commercial proof."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import native_public_replay_runner as runner
import native_frame_replay
import runtime
from test_native_frame_replay import NativeFrameReplayTests
import test_native_review_outcomes as fixture_outcomes
import native_review_outcomes as outcomes

class NativePublicRunnerTests(unittest.TestCase):
    def setUp(self):
        fixture=NativeFrameReplayTests();fixture.setUp();self.f=fixture

    def run_replay(self,root,mutate=None):
        f=self.f;input_paths=[root/(k+'.json') for k in ('ledger','catalog','packet')]
        values=[f.f.state,{'sources':f.f.catalog},{'source':None,'frame':{'request':f.req,'response':f.response,'origin':f.origin,'reviewed_at':f.stamp}}]
        hashes=[]
        for path,value in zip(input_paths,values):
            raw=json.dumps(value).encode();path.write_bytes(raw);hashes.append(hashlib.sha256(raw).hexdigest())
        if mutate=='packet':input_paths[2].write_bytes(input_paths[2].read_bytes()+b' ')
        if mutate=='ledger':input_paths[0].write_bytes(input_paths[0].read_bytes()+b' ')
        if mutate=='catalog':input_paths[1].write_bytes(input_paths[1].read_bytes()+b' ')
        before=[path.read_bytes() for path in input_paths]
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.f.request):
            result=runner.apply(*input_paths,root/'updated.json',ledger_sha256=hashes[0],catalog_sha256=hashes[1],packet_sha256=hashes[2])
        self.assertEqual([path.read_bytes() for path in input_paths],before)
        return result

    def test_output_private_originals_unchanged_no_authority(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);result=self.run_replay(root)
            self.assertEqual(result['source_records'],0);self.assertEqual(result['frame_records'],1)
            self.assertFalse(result['commercial_qualification']);self.assertFalse(result['rental_authorized'])
            self.assertEqual(result['paid_ready'],0)
            raw=(root/'updated.json').read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),result['output_sha256'])
            self.assertEqual((root/'updated.json').stat().st_mode&0o077,0)
            updated=json.loads(raw)
            self.assertEqual(updated['investigations'],self.f.f.state['investigations'])
            self.assertTrue(native_frame_replay.resolve(updated,self.f.row,as_of=self.f.now))
            self.assertNotIn(self.f.quote,json.dumps(result))

    def test_changed_raw_pins_refused_before_any_output(self):
        for role in ('ledger','catalog','packet'):
            with self.subTest(role=role),tempfile.TemporaryDirectory() as temp:
                root=Path(temp)
                with self.assertRaises(ValueError):self.run_replay(root,role)
                self.assertFalse((root/'updated.json').exists())

class PositiveWorkOutputTests(unittest.TestCase):
    def test_private_positive_work_required_no_partial_or_overwrite(self):
        f=fixture_outcomes.ReviewOutcomeTests();f.setUp();f.make_positive()
        req,res,summary=(f.f[k] for k in ('source_request','source_response','source_summary'))
        compact=outcomes._compact(f.state,f.catalog,req,res,summary,[])
        public={'protocol':'gb2_native_reviewed_disposition_summary_v1','authority':'HASH_ONLY_REPLAY_LINK_NOT_QUALIFICATION',
                'direct_insufficient_count':0,'constraint_context_reviewed_count':0,
                'compact_private_sha256':hashlib.sha256(json.dumps(compact,sort_keys=True).encode()).hexdigest(),
                'starting_ledger_sha256':compact['starting_ledger_sha256'],'catalog_sha256':compact['catalog_sha256'],
                'source_request_fingerprint':compact['request_sha256'],'source_response_fingerprint':compact['response_sha256'],
                'source_summary_fingerprint':compact['summary_sha256'],'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        packet={'source':{'request':req,'response':res,'summary':summary,'disposition':public},'frame':None}
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);inpaths=[root/(k+'.json') for k in ('ledger','catalog','packet')]
            hashes=[]
            for path,value in zip(inpaths,(f.state,{'sources':f.catalog},packet)):
                raw=json.dumps(value).encode();path.write_bytes(raw);hashes.append(hashlib.sha256(raw).hexdigest())
            out=root/'updated.json';work=root/'private_work.json'
            def apply(**kwargs):
                return runner.apply(*inpaths,out,ledger_sha256=hashes[0],catalog_sha256=hashes[1],packet_sha256=hashes[2],**kwargs)
            with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.native_request):
                with self.assertRaisesRegex(ValueError,'requires private positive work output'):apply()
                self.assertFalse(out.exists());self.assertFalse(work.exists())
                work.write_bytes(b'existing private artifact')
                with self.assertRaises(FileExistsError):apply(positive_work_out=work)
                self.assertEqual(work.read_bytes(),b'existing private artifact');self.assertFalse(out.exists());work.unlink()
                out.write_bytes(b'existing ledger')
                with self.assertRaises(FileExistsError):apply(positive_work_out=work)
                self.assertEqual(out.read_bytes(),b'existing ledger');self.assertFalse(work.exists());out.unlink()
                result=apply(positive_work_out=work)
                self.assertEqual(result['positive_free_tasks'],1);self.assertEqual(result['unrouted_positive_questions'],0)
                self.assertEqual(result['source_records'],0)
                self.assertEqual(result['positive_work_sha256'],hashlib.sha256(work.read_bytes()).hexdigest())
                self.assertEqual(work.stat().st_mode&0o077,0)
                self.assertEqual(json.loads(out.read_bytes()),f.state)
                self.assertNotIn('Synthetic price received per unit',json.dumps(result))
                self.assertEqual(json.loads(work.read_bytes())['tasks'][0]['source']['quote'],'Synthetic price received per unit')


if __name__=='__main__':unittest.main()
