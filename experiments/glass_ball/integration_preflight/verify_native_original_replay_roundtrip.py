"""Controlled exact retained-ledger cross-boundary integration; no source reads."""
import argparse,hashlib,json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'integration_preflight'))
import test_v5_native_replay_origin_proposal as h
import research_preflight as pre
import market_sources,gpu_session
import native_frame_packet as frame
import native_review_outcomes as outcomes
import native_public_replay_runner as runner
import native_replay_input as reconstruction

def run(ledger_path,canonical,prior,positive_context=False):
    source=ledger_path.read_bytes();state=json.loads(source);catalog_raw=gpu_session.CATALOG.read_bytes();catalog=json.loads(catalog_raw)['sources']
    assert pre.fingerprint(state)=='8c30ec3573e16aca5205cf7759ca48d0bce9eaab2bc0800151a9cea8ec410228'
    plan=pre.prepare_plan(state,market_sources.catalogue(),native_catalog=catalog,native_only=True)
    ids=[c['native_decisive_task']['task_id'] for c in plan['candidates']]
    assert set(ids)=={'9b802b282d8e420e20008e97','299234c16367a900214b941f'},ids
    class Fixture:
        def read(self,hit,parse):
            return 'Controlled synthetic fixture text solely for replay. An independent delivery operator supplies delivery services; permit fee and lead time depend on the location and customer.'
        def search(self,q):raise AssertionError('unexpected generic search')
    bundle=pre.collect(plan,Fixture(),pre.parse_page)
    priv=frame.build(state,bundle,catalog)
    assert len(priv['tasks'])==1
    fixture=h.OriginalNativeReviewTests();fixture.setUp()
    gate=h.gate
    fixture.request=gate.review_request(bundle,h.CTX,h.ISSUED)
    responses=[]
    for batch in gate.build_batches(bundle):
        ds=[]
        for item in gate.with_controls(batch):
            control=next((x[-1] for x in gate.CONTROLS if x[0]==item['id']),None)
            decision=control or ('ANSWERS_QUESTION' if positive_context else 'INSUFFICIENT')
            quote=item['excerpts'][0] if control and decision!='INSUFFICIENT' else ('permit fee and lead time depend on the location and customer.' if not control and positive_context else '')
            if not control and quote:assert gate.quote_matches_index(fixture.request,item,quote),'exact original opaque quote precheck failed'
            ds.append({'id':item['id'],'decision':decision,'quote':quote,
                       'reason':'Controlled exact transport only; no commercial finding.'})
        responses.append({'decisions':ds})
    fixture.body={'protocol':gate.REVIEW_PROTOCOL,'context':h.CTX,'bundle_fingerprint':gate.fingerprint(bundle),
                  'request_fingerprint':gate.fingerprint(fixture.request),'responses':responses}
    fixture.source_comment=h.comment(fixture.body,42)
    response,identity=gate.comment_response(fixture.source_comment,fixture.request)
    receipt=gate.external_receipt(bundle,fixture.request,response,identity,h.CTX)
    admitted,count=gate.validate_receipt(bundle,receipt,h.CTX,enforce_minimum=False)
    fixture.summary=gate.native_prepare_summary(bundle,receipt,admitted,count)
    compact=outcomes.export_same_run(state,catalog,bundle,fixture.request,fixture.summary,receipt)
    exporter=h.load('disposition_export',h.V5/'scripts/gb2-native-dispositions-public.py')
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        for role,value in {'ledger':state,'source_request':fixture.request,'source_summary':fixture.summary,
                         'private_receipt':receipt,'bundle':bundle}.items():
            (root/(role+'.json')).write_text(json.dumps(value))
        private=root/'compact.json';private.write_text(json.dumps(compact,sort_keys=True))
        dest=root/'public.json';exporter.export(root,private,dest);fixture.disposition=json.loads(dest.read_bytes())
        fixture.frame=h.frame_export.public_packet(priv,h.CTX,h.ISSUED)
        fixture.frame_body={'protocol':h.auth.FRAME_EXTERNAL,'context':h.CTX,'public_request_fingerprint':gate.fingerprint(fixture.frame),'response':{
            'protocol':frame.RESPONSE,'request_fingerprint':fixture.frame['private_request_fingerprint'],
            'decisions':[{'id':t['id'],'decision':'INSUFFICIENT','frame':None,'quotes':[],'reason':'Fixture only.'} for t in priv['tasks']]}}
        fixture.frame_comment=h.comment(fixture.frame_body,43)
        fixture.comments=[fixture.source_comment,fixture.frame_comment]
        fixture.direct={42:fixture.source_comment,43:fixture.frame_comment}
        fixture.pre={'native_only':True,'ledger_fingerprint':bundle['ledger_fingerprint'],
                     'native_scoped_association_count':0,'native_constraint_association_count':1,'native_frame_request_count':1}
        fixture.refresh()
        packet=fixture.run_auth()
        assert fixture.calls==[1,2,3],fixture.calls
        packet_raw=json.dumps(packet,sort_keys=True).encode()
        (root/'packet.json').write_bytes(packet_raw)
        # The original prospective producer need not upload its private input.
        # Reconstruct from immutable canonical/prior/catalog/envelope pins, then
        # bind that state to the authenticated original *test* artifact.
        data={'canonical':canonical.read_bytes(),'prior':prior.read_bytes(),'catalog':catalog_raw,
              'envelope':(ROOT/'integration_preflight/actual-c8-targeted-connector-leads.json').read_bytes()}
        pins={'canonical':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc',
              'prior':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295',
              'catalog':'a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87',
              'envelope':'5f165de5c5981a0afebb4fa33531b45b04a6b9a1dcee1af73c70f97f8a6cb167',
              'merged':'d441e9426ddf3850eae5e028229be906720550a04ba2e8b99e64db54d5a98371'}
        rebuilt,_=reconstruction.reconstruct(data,pins,'https://github.com/Peyday007/V4/issues/2#issuecomment-8085062905',
                                             packet['source']['request']['ledger_fingerprint'])
        pre.capture_effective_ledger(rebuilt,root/'ledger-original.json')
        assert (root/'ledger-original.json').read_bytes()==source,'original bytes differed'

        (root/'catalog.json').write_bytes(catalog_raw)
        def sha(raw):return hashlib.sha256(raw).hexdigest()
        result=runner.apply(root/'ledger-original.json',root/'catalog.json',root/'packet.json',root/'updated.json',
                            ledger_sha256=sha(source),catalog_sha256=sha(catalog_raw),packet_sha256=sha(packet_raw),positive_work_out=root/'private_work.json')
        updated=json.loads((root/'updated.json').read_bytes())
        assert {k:v for k,v in updated.items() if k!='native_source_receipt_history'}=={k:v for k,v in state.items() if k!='native_source_receipt_history'},'non-scheduling state changed'
        assert result['source_records']==result['frame_records']==1
        assert result['positive_free_tasks']==int(positive_context)
        assert result['unrouted_positive_questions']==0
        if positive_context:
            work=json.loads((root/'private_work.json').read_bytes())
            assert work['tasks'][0]['source']['source_review_decision']=='ANSWERS_QUESTION'
            assert work['tasks'][0]['decision_target']=='dimension_legality'
            assert work['tasks'][0]['literal_reference'] is None
            assert work['tasks'][0]['next_action']=='EXTRACT_EXACT_SOURCE_PROPOSITION_AND_MATCH_SCOPE'
            assert work['commercial_qualification'] is False and work['paid_ready']==0
        else:assert not (root/'private_work.json').exists()
        assert result['commercial_qualification'] is False and result['rental_authorized'] is False and result['paid_ready']==0
        assert ledger_path.read_bytes()==source and gpu_session.CATALOG.read_bytes()==catalog_raw
        new=pre.prepare_plan(updated,market_sources.catalogue(),native_catalog=catalog,native_only=True)
        selected=[c['native_decisive_task']['task_id'] for c in new['candidates']]
        assert not set(ids)&set(selected),(ids,selected)
        print(json.dumps({'authority':'CONTROLLED_ACTUAL_LEDGER_REPLAY_SYNTHETIC_SOURCES_AND_REVIEWS_ONLY','starting':result['starting_ledger_fingerprint'],
             'before_native_tasks':ids,'after_native_tasks':selected,'source_records':result['source_records'],'frame_records':result['frame_records'],
             'qualified':False,'paid_ready':0,'positive_free_tasks':result['positive_free_tasks'],'non_scheduling_changes':0,'exact_original_bytes_reconstructed':True,'archives_downloaded':len(fixture.calls)},sort_keys=True))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('ledger',type=Path);p.add_argument('canonical',type=Path);p.add_argument('prior',type=Path);p.add_argument('--positive-context',action='store_true');args=p.parse_args();run(args.ledger,args.canonical,args.prior,args.positive_context)
