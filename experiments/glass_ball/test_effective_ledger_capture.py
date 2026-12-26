"""Private CPU adapter capture, controlled data not commercial evidence."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import gpu_session
import research_preflight as pre

class EffectiveLedgerCapture(unittest.TestCase):
    def test_exact_effective_merged_input_writes_private_file_once(self):
        committed={'claims':{'1':{}},'cycles':[{'id':'a'}]}
        prior={'claims':{'2':{}},'cycles':[{'id':'b'}]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/gpu_session.LEDGER.name).write_text(json.dumps(prior))
            before,_=gpu_session.starting_ledger(committed,p)
            dest=p/'ledger.json'
            digest=pre.capture_effective_ledger(before,dest)
            self.assertEqual(hashlib.sha256(dest.read_bytes()).hexdigest(),digest)
            self.assertEqual(pre.fingerprint(json.loads(dest.read_bytes())),pre.fingerprint(before))
            self.assertEqual(dest.stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError):pre.capture_effective_ledger({},dest)
            self.assertEqual(json.loads(dest.read_bytes()),before)
    def test_nonprivate_or_symlink_output_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);target=p/'original.json';target.write_text('unchanged')
            (p/'capture.json').symlink_to(target)
            with self.assertRaises(FileExistsError):pre.capture_effective_ledger({},p/'capture.json')
            self.assertEqual(target.read_text(),'unchanged')
            public=p/'public';public.mkdir(mode=0o755)
            public.chmod(0o755)
            with self.assertRaisesRegex(ValueError,'owner-only'):pre.capture_effective_ledger({},public/'ledger.json')
            self.assertFalse((public/'ledger.json').exists())
    def test_exact_raw_connector_origin_and_effective_ledger(self):
        state={'claims':{},'cycles':[]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);prior=p/'prior.json';snapshot=p/'committed.json';catalog=p/'catalog.json'
            raw=json.dumps(state,separators=(',',':')).encode()
            prior.write_bytes(raw);snapshot.write_text(json.dumps(state,indent=2));catalog.write_text('{"sources":[]}')
            envelope={'ledger_sha256':hashlib.sha256(raw).hexdigest()}
            with patch('connector_discovery_import.import_targeted_connector_leads',return_value=(state,{})) as imp:
                self.assertEqual(pre.connector_copy_for_preflight(state,[snapshot,prior],catalog,envelope),(state,{}))
                imp.assert_called_once_with(raw,catalog.read_bytes(),envelope)
            with self.assertRaisesRegex(ValueError,'different effective'):
                pre.connector_copy_for_preflight(dict(state,claims={'new':{}}),[prior],catalog,envelope)
            with self.assertRaisesRegex(ValueError,'exact original'):
                pre.connector_copy_for_preflight(state,[snapshot],catalog,envelope)
            self.assertEqual(prior.read_bytes(),raw)
if __name__=='__main__':unittest.main()
