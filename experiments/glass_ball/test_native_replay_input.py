"""Controlled replay checks; no external transport or commercial authority."""
import json
import research_preflight as pre
import unittest
from unittest.mock import patch

import native_replay_input as replay
import connector_discovery_import as connector
import runtime
import test_connector_discovery_import as fixture_tests


class ReplayTests(unittest.TestCase):
    def fixture(self):
        f=fixture_tests.ConnectorImportTest()
        f.setUp()
        original=json.dumps(f.state).encode()
        prior=json.dumps(dict(f.state,cycles=[{'id':'retained-prior'}])).encode()
        cat=json.dumps(f.catalog).encode()
        env={'protocol':connector.PROTOCOL,'ledger_sha256':replay.sha(original),
             'catalog_sha256':replay.sha(cat),'checkpoint_url':'https://github.com/Peyday007/V4/issues/2#issuecomment-123',
             'entries':[f.entry]}
        return f,original,prior,cat,json.dumps(env).encode()

    def test_replay_preserves_original_and_exact_selected_scope(self):
        f,original,prior,cat,raw=self.fixture()
        checkpoint='https://github.com/Peyday007/V4/issues/2#issuecomment-456'
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.request):
            state,rebound,receipt=replay.bind(original,prior,cat,raw,checkpoint)
        self.assertEqual(state['cycles'],[{'id':'retained-prior'}])
        self.assertEqual(state['claims'],f.state['claims'])
        self.assertEqual(state['public_discovery_leads'],{})
        self.assertEqual(rebound['entries'],json.loads(raw)['entries'])
        self.assertEqual(rebound['replay_history']['original_envelope_sha256'],replay.sha(raw))
        self.assertEqual(rebound['replay_history']['prior_ledger_sha256'],replay.sha(prior))
        self.assertEqual(len(receipt['new_lead_ids']),1)

    def test_rebound_revalidation_refuses_changed_native_frontier(self):
        f,original,prior,cat,raw=self.fixture()
        with patch.object(runtime,'mechanism_frontier',side_effect=[([],{'selected':[f.task]}),([],{'selected':[]})]),patch.object(runtime,'decisive_source_request',return_value=f.request):
            with self.assertRaisesRegex(ValueError,'exact selected native'):
                replay.bind(original,prior,cat,raw,'https://github.com/Peyday007/V4/issues/2#issuecomment-456')

    def test_original_mismatch_cannot_be_relabelled(self):
        f,original,prior,cat,raw=self.fixture()
        altered=json.loads(raw);altered['ledger_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'exact retained inputs'):
            replay.bind(original,prior,cat,json.dumps(altered).encode(),'https://github.com/Peyday007/V4/issues/2#issuecomment-456')


    def test_reconstruct_exact_original_effective_bytes_and_refuse_changed_pins(self):
        f,original,prior,cat,raw=self.fixture()
        checkpoint='https://github.com/Peyday007/V4/issues/2#issuecomment-456'
        data=dict(canonical=original,prior=prior,catalog=cat,envelope=raw)
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.request):
            merged,rebound,_=replay.bind(original,prior,cat,raw,checkpoint)
            merged_bytes=(json.dumps(merged,indent=2,ensure_ascii=False)+'\n').encode()
            effective,_=connector.import_targeted_connector_leads(merged_bytes,cat,rebound)
            pins={k:replay.sha(v) for k,v in data.items()};pins['merged']=replay.sha(merged_bytes)
            rebuilt,receipt=replay.reconstruct(data,pins,checkpoint,pre.fingerprint(effective))
            self.assertEqual(rebuilt,effective)
            self.assertEqual(rebuilt['claims'],f.state['claims'])
            self.assertEqual(len(receipt['new_lead_ids']),1)
            for key in pins:
                with self.subTest(key=key):
                    bad=dict(pins,**{key:'0'*64})
                    with self.assertRaises(ValueError):replay.reconstruct(data,bad,checkpoint,pre.fingerprint(effective))
            with self.assertRaisesRegex(ValueError,'authenticated original'):
                replay.reconstruct(data,pins,checkpoint,'0'*64)
            with self.assertRaisesRegex(ValueError,'authenticated original'):
                replay.reconstruct(data,pins,'https://github.com/Peyday007/V4/issues/2#issuecomment-789',pre.fingerprint(effective))

if __name__=='__main__':
    unittest.main()
