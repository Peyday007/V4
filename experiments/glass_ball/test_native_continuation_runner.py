"""Controlled worker/clock fixtures; no actual producer or business proof."""
from datetime import timedelta
from pathlib import Path
import hashlib
import json
import tempfile
import unittest
from unittest.mock import patch

import native_continuation_runner as runner
import native_continuation_overlay as overlay
import native_clocked_cli as cli
import native_selection_clock as clock
import native_transport_replay as transport
from reviewed_source_priority import fingerprint
import test_native_transport_replay as fixtures

class WorkerTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.TransportReplayTests();f.setUp();self.addCleanup(f.doCleanups)
        self.f=f;self.state=f.f.state;self.catalog=f.f.catalog
        self.receipt=transport.export(self.state,self.catalog,f.bundle)
        self.packet={'source':None,'frame':None,'transport':{'receipt':self.receipt,'origin':f.origin}}

    def paths(self,root):
        paths=[];hashes=[]
        for name,obj in [('base',self.state),('catalog',{'sources':self.catalog}),('packet',self.packet)]:
            raw=json.dumps(obj).encode();path=root/(name+'.json');path.write_bytes(raw)
            paths.append(path);hashes.append(hashlib.sha256(raw).hexdigest())
        return paths,hashes

    def run_worker(self,paths,hashes,out,**kw):
        args=dict(base_sha256=hashes[0],catalog_sha256=hashes[1],packet_sha256=hashes[2],
            expected_starting_state=fingerprint(self.state),selection_at='2026-12-26T05:59:00Z',
            next_selection_at='2026-12-26T06:01:00Z');args.update(kw)
        return runner.advance(*paths,out,**args)

    def test_exact_single_predecessor_restores_hash_only_overlay(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths,hs=self.paths(root);out=root/'out';out.mkdir(mode=0o700)
            result=self.run_worker(paths,hs,out);m=json.loads((out/'starting-overlay.json').read_text())
            expected=transport.retain(self.state,self.catalog,self.receipt,self.f.origin)
            self.assertEqual(overlay.restore(self.state,self.catalog,m,expected_sha256=result['starting_overlay_fingerprint']),expected)
            self.assertEqual(json.loads((out/'ledger.json').read_text()),expected)
            self.assertEqual(result['transport_records'],1)
            self.assertFalse((out/'private-positive-work.json').exists());self.assertFalse(result['commercial_qualification'])

    def test_refuse_clock_origin_hash_mismatch_and_no_partial_output(self):
        for bad in ({'next_selection_at':'2026-12-26T05:59:00Z'},{'expected_starting_state':'0'*64},
                    {'packet_sha256':'0'*64},{'previous_fingerprint':'0'*64}):
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as d:
                root=Path(d);paths,hs=self.paths(root);out=root/'out';out.mkdir(mode=0o700)
                with self.assertRaises(ValueError):self.run_worker(paths,hs,out,**bad)
                self.assertEqual(list(out.iterdir()),[])

    def test_overlay_uses_execution_order_not_dispatch_id(self):
        first=self.f.origin;prior=transport.retain(self.state,self.catalog,self.receipt,first)
        m=overlay.export(self.state,self.catalog,prior,origin=first,selection_at='2026-12-26T05:59:00Z')
        # Dispatch IDs can be lower when a queued job executes later. Producer
        # must authenticate actual session order; here test structural policy.
        second=dict(first,run_id='110',artifact_id=43,completed_at='2026-12-26T06:10:00Z')
        after=overlay.export(self.state,self.catalog,prior,origin=second,selection_at='2026-12-26T06:01:00Z',previous=m,expected_previous_sha256=fingerprint(m))
        self.assertEqual(after['generation'],2)

class ClockedEntryTests(unittest.TestCase):
    def test_known_cli_has_scope_fresh_and_resets(self):
        stamp='2026-12-26T05:59:00Z';observed=[]
        with patch('research_preflight.main',side_effect=lambda:observed.append(clock.now())):
            cli.run('research_preflight',stamp,['--fixture'])
        self.assertEqual(observed,[clock.parse(stamp)])
        self.assertNotEqual(clock.now(),observed[0])
        with self.assertRaises(ValueError):cli.run('os',stamp,[])

if __name__=='__main__':unittest.main()
