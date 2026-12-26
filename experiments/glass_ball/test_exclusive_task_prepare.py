"""Offline structural tests; no reviewer identity or commercial facts claimed."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import exclusive_task_prepare as prep
import exclusive_task_replay as replay
from exclusive_task_review import stage
from research_preflight import fingerprint as ledger_fingerprint
from reviewed_source_priority import KEYS, digest, fingerprint
from test_exclusive_task_review import fixture


def input_fixture():
    f,r,a,s,_ = fixture()
    ledger={'investigations':{'candidates':{n:{'business':n} for n in ('fixture','other_fixture','outside_fixture')},'dossiers':{}}}
    f['ledger_fingerprint']=r['ledger_fingerprint']=s['ledger_fingerprint']=ledger_fingerprint(ledger)
    for row in f['focus'].values():
        row['sources']=[{'url':'https://example.com/fixture'}]
    for row in f['focus'].values():
        row['question']['decision_target']='dimension_operating_costs'
    q=r['batches'][0][0];q['decision_target']='dimension_operating_costs'
    ident=fingerprint([q[k] for k in KEYS]);q['id']=ident
    a['responses'][0]['decisions'][0]['id']=ident
    s['accepted'][0]['question_sha256']=ident
    a['request_fingerprint']=fingerprint(r)
    s['reviewer_identity']['body_fingerprint']=fingerprint(a)
    return ledger,f,r,a,s


def add_unanswered(inputs, *, buyer=None, candidate='fixture'):
    _,f,r,a,s=inputs
    q=copy.deepcopy(r['batches'][0][0]);q.update(url='https://example.com/another',candidate=candidate)
    if buyer is not None:
        q['buyer']=buyer
    q['id']=fingerprint([q[k] for k in KEYS])
    r['batches'][0].append(q)
    a['responses'][0]['decisions'].append({'id':q['id'],'decision':'DOES_NOT_ANSWER','quote':''})
    a['request_fingerprint']=fingerprint(r)
    s['reviewer_identity']['body_fingerprint']=fingerprint(a)
    return q['id']


def write_roles(path, roles, protocol, name):
    artifacts={}
    for role,value in roles.items():
        raw=json.dumps(value,sort_keys=True).encode()
        (path/(role+'.json')).write_bytes(raw)
        artifacts[role]=hashlib.sha256(raw).hexdigest()
    raw=json.dumps({'protocol':protocol,'artifacts':artifacts},sort_keys=True).encode()
    (path/name).write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def replace_quote(inputs, quote):
    _,_,r,a,s=inputs
    q=r['batches'][0][0];q['text_sha256']=digest(quote)
    ident=fingerprint([q[k] for k in KEYS]);q['id']=ident
    a['responses'][0]['decisions'][0].update(id=ident,quote=quote)
    s['accepted'][0].update(question_sha256=ident,source_sha256=q['text_sha256'],quote_sha256=digest(quote))
    a['request_fingerprint']=fingerprint(r)
    s['reviewer_identity']['body_fingerprint']=fingerprint(a)
    return ident


class ExactLiteralExtractionTests(unittest.TestCase):
    def test_explicit_marketplace_fee_is_source_fact_not_operator_receipt(self):
        i=input_fixture()
        quote='Our MarketPlace Fee is calculated as a 12.5% cut from the total amount paid by the Customer for the Services.'
        ident=replace_quote(i,quote);missing=add_unanswered(i)
        out=prep.prepare(*i);p=out['proposals']['fixture']
        row=out['records']['fixture']['literal_extractions'][0]
        self.assertEqual(row['question_id'],ident)
        self.assertEqual(row['quote_sha256'],digest(quote))
        self.assertEqual(row['type'],'marketplace_fee_percent')
        self.assertEqual(row['percent'],'12.5')
        self.assertEqual(row['basis'],'total amount paid by the Customer for the Services')
        self.assertEqual(p['literal_facts'][0]['role'],'USED')
        self.assertIn('\"percent\": \"12.5\"', p['literal_facts'][0]['finding'])
        self.assertIn(quote,p['literal_facts'][0]['finding'])
        self.assertEqual([r['status'] for r in p['prerequisites']],['MISSING','SATISFIED','MISSING','MISSING'])
        self.assertEqual(p['unaccepted_source_dispositions'][0]['question_id'],missing)
        self.assertEqual(p['unaccepted_source_dispositions'][0]['status'],'UNRESOLVED')
        self.assertEqual(out['counts']['proposed'],0)
        self.assertEqual(out['counts']['paid_ready'],0)

    def test_whole_span_parser_refuses_hypothetical_competing_amounts(self):
        for quote in (
            'Example: Our MarketPlace Fee is calculated as a 12.5% cut from the total amount paid by the Customer for the Services.',
            'Our MarketPlace Fee is calculated as a 12.5% cut from the total amount paid by the Customer for the Services. Additional 15% charge applies.',
            'Our MarketPlace Fee is calculated as a 12.5% cut from the total amount paid by the Customer for the Services, if eligible.',
            'Our MarketPlace Fee is calculated as a 112.5% cut from the total amount paid by the Customer for the Services.',
        ):
            with self.subTest(quote=quote):
                i=input_fixture();replace_quote(i,quote)
                out=prep.prepare(*i)
                p=out['proposals']['fixture']
                self.assertEqual(p['literal_facts'][0]['role'],'DEFERRED_WITH_REASON')
                self.assertEqual(p['prerequisites'][1]['status'],'MISSING')

    def test_role_and_timing_predicates_preserve_limiting_conditions(self):
        examples=(
            ('The Payment Code is a 6-digit code that holds your prepaid funds until the job has been completed.',
             'prepayment_hold_condition','condition','holds your prepaid funds until the job has been completed'),
            ('Where approved in advance by the Client in the Chat Thread for the Task, Providers may engage assistants, helpers, subcontractors or other personnel',
             'assistant_permission_condition','condition','Where approved in advance by the Client in the Chat Thread for the Task'),
            ('Owners are not required to carry insurance to list their gear on Example.',
             'owner_listing_insurance_not_required','scope','listing gear only'),
            ('All rentals require some type of coverage. Other coverage options include Short Term, Annual, and Third-Party Insurance.',
             'rental_coverage_required','scope','rentals; owner obligations not stated'),
        )
        for quote,kind,key,value in examples:
            with self.subTest(kind=kind):
                i=input_fixture();ident=replace_quote(i,quote)
                out=prep.prepare(*i);p=out['proposals']['fixture']
                row=out['records']['fixture']['literal_extractions'][0]
                self.assertEqual(row['question_id'],ident)
                self.assertEqual(row['type'],kind)
                self.assertEqual(row[key],value)
                self.assertIn(quote,p['literal_facts'][0]['finding'])
                self.assertEqual(p['prerequisites'][0]['status'],'MISSING')
                self.assertEqual(p['prerequisites'][2]['status'],'MISSING')
                self.assertEqual(p['prerequisites'][3]['status'],'MISSING')
                self.assertEqual(out['counts']['paid_ready'],0)

    def test_partial_literal_extraction_retains_unparsed_accepted_span(self):
        i=input_fixture();replace_quote(i,'Our MarketPlace Fee is calculated as a 12.5% cut from the total amount paid by the Customer for the Services.')
        _,_,r,a,s=i;new=add_unanswered(i)
        other='Published pricing is subject to a separate conditional contract.'
        q=r['batches'][0][-1];q['text_sha256']=digest(other)
        ident=fingerprint([q[k] for k in KEYS]);q['id']=ident
        a['responses'][0]['decisions'][-1].update(id=ident,quote=other,decision='ANSWERS_QUESTION')
        s['accepted'].append(dict(candidate='fixture',question_sha256=ident,source_sha256=q['text_sha256'],quote_sha256=digest(other),decision='ANSWERS_QUESTION'))
        a['request_fingerprint']=fingerprint(r);s['reviewer_identity']['body_fingerprint']=fingerprint(a)
        out=prep.prepare(*i);p=out['proposals']['fixture']
        self.assertEqual(len(out['records']['fixture']['literal_extractions']),1)
        self.assertEqual({f['role'] for f in p['literal_facts']},{'USED','DEFERRED_WITH_REASON'})
        self.assertEqual(p['prerequisites'][1]['status'],'MISSING')
        self.assertEqual(out['counts']['proposed'],0)

    def test_conditional_permission_is_not_operator_authorization(self):
        i=input_fixture()
        q='All Assistants must be registered as a Tasker through the Example Platform and follow our identity policy'
        ident=replace_quote(i,q)
        out=prep.prepare(*i);p=out['proposals']['fixture']
        row=out['records']['fixture']['literal_extractions'][0]
        self.assertEqual(row['question_id'],ident)
        self.assertEqual(row['type'],'assistant_registration_requirement')
        self.assertEqual(row['platform'],'Example')
        self.assertEqual(row['registered_role'],'Tasker')
        self.assertEqual(p['prerequisites'][0]['status'],'MISSING')
        self.assertEqual(p['prerequisites'][3]['status'],'MISSING')
        self.assertEqual(out['counts']['paid_ready'],0)


class FreePreparationTests(unittest.TestCase):
    def test_exact_source_context_is_deferred_and_no_candidate_disappears(self):
        i=input_fixture();before=copy.deepcopy(i)
        out=prep.prepare(*i)
        self.assertEqual(i,before)
        self.assertEqual(out['counts'],{'focused':2,'outside_focus':1,'proposed':0,'paid_ready':0,'free_drafts':1})
        self.assertEqual(out['outside_focus'],i[1]['other_candidates'])
        p=out['proposals']['fixture']
        self.assertEqual([x['status'] for x in p['prerequisites']],['MISSING']*4)
        self.assertEqual(p['literal_facts'][0]['role'],'DEFERRED_WITH_REASON')
        self.assertEqual(p['literal_facts'][0]['quote_sha256'],digest(i[3]['responses'][0]['decisions'][0]['quote']))
        self.assertEqual({x['kind'] for x in p['unresolved']},{'FREE_FACT'})
        self.assertIn('NO_DECISIVE_HARD_JUDGMENT',out['records']['fixture']['deferred_reasons'])
        self.assertEqual(out['records']['fixture']['historical_context']['dimension_count'],20)
        self.assertIsNone(out['records']['fixture']['historical_context']['economic_context']['unknown_input_names'])
        self.assertFalse(out['records']['other_fixture']['draft_created'])
        self.assertEqual(out['records']['other_fixture']['next_free_prerequisites'][1],i[1]['focus']['other_fixture']['question']['to_learn'])
        self.assertEqual(out['task_packet_fingerprint'],fingerprint(stage(*i[1:],out['proposals'])))
        self.assertEqual(out,prep.prepare(*i))
        self.assertFalse(any(out[k] for k in ('reviewer_authenticated','rental_authorized','commercial_qualification','requires_task_review')))

    def test_unanswered_and_no_admitted_sources_have_explicit_next_work(self):
        i=input_fixture();q=add_unanswered(i);other=add_unanswered(i,candidate='other_fixture')
        out=prep.prepare(*i)
        self.assertEqual(out['counts']['free_drafts'],2)
        self.assertEqual(out['records']['fixture']['unanswered_source_question_ids'],[q])
        self.assertEqual(out['proposals']['fixture']['unaccepted_source_dispositions'][0]['status'],'UNRESOLVED')
        self.assertEqual(out['proposals']['other_fixture']['literal_facts'],[])
        self.assertEqual(out['records']['other_fixture']['source_scopes'][0]['question_ids'],[other])
        self.assertIn('NO_REVIEWED_SOURCE_SCOPE',out['records']['other_fixture']['deferred_reasons'])
        self.assertEqual(out['counts']['proposed'],0)

    def test_mixed_source_scope_does_not_merge_into_one_draft(self):
        i=input_fixture();q=add_unanswered(i,buyer='different buyer')
        out=prep.prepare(*i)
        self.assertNotIn('fixture',out['proposals'])
        self.assertEqual(len(out['records']['fixture']['source_scopes']),2)
        self.assertIn(q,out['records']['fixture']['unanswered_source_question_ids'])
        self.assertEqual(out['counts']['proposed'],0)

    def test_wrong_starting_ledger_or_incomplete_partition_refused(self):
        i=input_fixture();i[0]['investigations']['candidates']['fixture']['business']='changed'
        with self.assertRaisesRegex(ValueError,'exact starting ledger'):
            prep.prepare(*i)
        i=input_fixture();i[1]['other_candidates']=[{'candidate':'invented'}]
        with self.assertRaisesRegex(ValueError,'exact starting-ledger candidate partition'):
            prep.prepare(*i)
        i=input_fixture();i[1]['ledger_sha256']='a'*64
        with self.assertRaisesRegex(ValueError,'raw ledger SHA256'):
            prep.prepare(*i,ledger_sha256='b'*64)

    def test_fixed_manifest_to_existing_replay_roundtrip(self):
        i=input_fixture()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            roles=dict(zip(prep.ROLES,i))
            manifest=write_roles(p,roles,prep.MANIFEST_PROTOCOL,'prepare-manifest.json')
            prepared=prep.replay(p,manifest)
            old_roles={k:v for k,v in roles.items() if k!='ledger'}
            old_roles['proposals']=prepared['proposals']
            m2=write_roles(p,old_roles,replay.MANIFEST_PROTOCOL,'manifest.json')
            checked=replay.replay(p,m2,expected_packet_fingerprint=prepared['task_packet_fingerprint'])
            self.assertEqual(checked['task_packet']['counts']['proposed'],0)
            self.assertFalse(checked['requires_task_review'])
            with self.assertRaisesRegex(ValueError,'SHA256 mismatch'):
                prep.replay(p,'0'*64)
            (p/'ledger.json').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'SHA256 mismatch'):
                prep.replay(p,manifest)

    def test_dispositions_and_receipt_hashes_are_exact_not_inferred_from_names(self):
        i=input_fixture()
        i[4]['accepted'][0]['quote_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'exact scope and quote'):
            prep.prepare(*i)

if __name__=='__main__': unittest.main()
