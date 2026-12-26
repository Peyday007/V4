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

if __name__=='__main__':unittest.main()
