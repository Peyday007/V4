"""Controlled diagnostics plus immutable actual prior reviewer receipt replay."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import unittest
from goal4_reviewed_worklist import fingerprint
from goal4_review_dispatch import make_review_packets, assemble_response

ROOT = Path(os.environ.get('G4_REVIEW_FIXTURES', ''))
GATE = os.environ.get('G4_PROTECTED_REVIEW_GATE')

def load_gate():
    spec = importlib.util.spec_from_file_location('protected_quote_gate', GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate

def fragments(packets, response):
    """Replay existing decisions by original slot only; never generate review."""
    return [{'protocol':'gb2_review_fragment_v1',
             'packet_fingerprint':fingerprint(p),
             'decisions':[{'batch':s['batch'],'item':s['item'],
                           'decision':copy.deepcopy(response['responses'][s['batch']]['decisions'][s['item']])}
                          for s in p['slots']]} for p in packets]

@unittest.skipUnless(GATE and (ROOT/'run21-request.json').is_file(), 'requires exact historical request/response and pinned protected gate')
class ReviewDispatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.req=json.loads((ROOT/'run21-request.json').read_text())
        cls.res=json.loads(json.loads((ROOT/'run21-comment.json').read_text())['body'])
        cls.gate=load_gate()
        assert fingerprint(cls.req)=='5afe30191700040b441477752e78cca41f260826c9d3b1da1bffae0277b41d49'
    def packets(self, req=None, workers=3):
        req=self.req if req is None else req
        return make_review_packets(req,reviewers=workers,expected_request_fingerprint=fingerprint(req))
    def assemble(self, req, packets, parts):
        return assemble_response(req, packets, parts, expected_request_fingerprint=fingerprint(req),
                                 quote_matches_index=self.gate.quote_matches_index,
                                 verify_control_batch=lambda response:self.gate.verify_batch([],response))
    def test_actual_exact_negative_roundtrip(self):
        p=self.packets()
        self.assertEqual(sum(len(x['slots']) for x in p),104)
        self.assertTrue(all('quote_window_indexes' not in x for x in p))
        self.assertEqual(self.assemble(self.req,p,fragments(p,self.res))['response'],self.res)
        self.assertFalse(self.assemble(self.req,p,fragments(p,self.res))['review_authenticated'])
        self.assertEqual(self.assemble(self.req,p,fragments(p,self.res))['positive_quote_prechecks'],0)
    @unittest.skipUnless(os.environ.get("G4_REVIEW_ACTUAL20"), "requires original run20 positive artifact")
    def test_actual_earlier_positive_and_contradiction_roundtrip(self):
        folder=Path(os.environ['G4_REVIEW_ACTUAL20'])
        req=json.loads((folder/'request.json').read_text())
        comment=json.loads((folder/'comment.json').read_text())
        summary=json.loads((folder/'independent-preflight-summary.json').read_text())
        response=json.loads(comment['body'])
        self.assertEqual(fingerprint(req),'2b5ad9213210e9079ce5e0d175833159cdb068b2d425bfa3c9aaa98cb908a3f0')
        self.assertEqual(fingerprint(response),summary['reviewer_identity']['body_fingerprint'])
        self.assertEqual(comment['id'],summary['reviewer_identity']['id'])
        p=self.packets(req)
        f=fragments(p,response)
        out=self.assemble(req,p,f)
        self.assertEqual(out['response'],response)
        self.assertEqual(out['positive_quote_prechecks'],41)
        self.assertFalse(out['review_authenticated'])
        # Replay actual prior false-negative control: swapping real quotes
        # between distinct source snapshots must not create a pass.
        decisions=[(slot,entry['decision']) for packet,fragment in zip(p,f)
                   for slot,entry in zip(packet['slots'],fragment['decisions'])
                   if not entry['decision']['id'].startswith('control-')
                   and entry['decision']['decision']!='INSUFFICIENT']
        first=decisions[0][1]
        other=next(d for slot,d in decisions if d['quote']!=first['quote']
                   and not self.gate.quote_matches_index(req,decisions[0][0]['question'],d['quote']))
        first['quote']=other['quote']
        with self.assertRaises(ValueError):self.assemble(req,p,f)

    def test_missing_duplicate_and_changed_assignments(self):
        p=self.packets();f=fragments(p,self.res)
        for altered in (f[:-1], f+[f[0]], [dict(f[0],decisions=f[0]['decisions'][:-1]),*f[1:]]):
            with self.assertRaises(ValueError):self.assemble(self.req,p,altered)
        q=copy.deepcopy(p);q[0]['slots'][0]['question']['buyer']='other buyer'
        with self.assertRaises(ValueError):self.assemble(self.req,q,fragments(q,self.res))
        q=copy.deepcopy(p);q[0]['slots'][0]['item']=q[0]['slots'][1]['item']
        with self.assertRaises(ValueError):self.assemble(self.req,q,f)
        req=copy.deepcopy(self.req);req['context']['GITHUB_RUN_ATTEMPT']='2'
        with self.assertRaises(ValueError):self.assemble(req,p,f)
    def test_changed_calibration_and_bad_positive_quote(self):
        p=self.packets();f=fragments(p,self.res)
        ctl=next(d for x in f for d in x['decisions'] if d['decision']['id']=='control-positive')
        ctl['decision']['quote']='This quote did not appear in the source.'
        with self.assertRaises(ValueError):self.assemble(self.req,p,f)
        f=fragments(p,self.res)
        d=next(d['decision'] for x in f for d in x['decisions'] if not d['decision']['id'].startswith('control-'))
        d.update(decision='ANSWERS_QUESTION',quote='Totally invented quote unsupported by source.')
        with self.assertRaises(ValueError):self.assemble(self.req,p,f)
    def test_controlled_positive_uses_exact_existing_gate(self):
        # Deliberately change one opaque index in a COPY to controlled text.
        # This is not a genuine new source or reviewer decision.
        import base64
        req=copy.deepcopy(self.req)
        item=req['batches'][0][0]; h=item['text_sha256']
        quote='Buyer paid exactly twelve dollars per completed order.'
        req['quote_window_indexes'][h]=base64.b64encode(self.gate.quote_window_index(quote,h)).decode()
        p=self.packets(req);f=fragments(p,self.res)
        d=next(d['decision'] for x in f for d in x['decisions'] if d['decision']['id']==item['id'])
        d.update(decision='ANSWERS_QUESTION',quote=quote)
        out=self.assemble(req,p,f)
        self.assertEqual(out['positive_quote_prechecks'],1)
        self.assertFalse(out['review_authenticated']);self.assertFalse(out['rental_authorized'])
        d['quote']='Buyer paid exactly thirteen dollars per completed order.'
        with self.assertRaises(ValueError):self.assemble(req,p,f)

if __name__=='__main__':unittest.main()
