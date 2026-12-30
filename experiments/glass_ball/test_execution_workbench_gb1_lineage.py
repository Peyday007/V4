"""Synthetic source snapshots only; verify lineage metadata, not actual claims."""
import copy,unittest
from execution_workbench_archive import pack
from execution_workbench_gb1 import _gb1_digest
from test_execution_workbench_gb1_current import cases
from test_execution_workbench_gb1_resolution import raw
import test_execution_workbench_gb1_resolution as harness
from test_execution_workbench_round import notes
from test_execution_workbench_sources import Reader,A

class ResolutionLineageTests(unittest.TestCase):
    def setUp(self):
        cs=cases();self.prior=cs['startup_suballocation'];self.current=cs['shared_counter']
        self.assertEqual(self.prior['protected_request_sha256'],self.current['protected_request_sha256'])
        h=harness.GB1ResolutionCompletionTests(); rd=Reader({A:'Synthetic retained context only'})
        first=h.start(self.prior,['local:price'],source_reader=rd,directives=[dict(check_id='local:price',urls=[A])])
        self.one=h.finish(self.prior,first,notes(first['round']))
        second=h.start(self.current,['local:fee_rate'],waves=self.one['completed_context']['waves'],directives=[dict(check_id='local:fee_rate',urls=[A])])
        self.two=h.finish(self.current,second,notes(second['round']))
        self.assertEqual(rd.reads,[A]);self.assertEqual(second['round']['collection']['metrics']['reader_calls'],0)
        self.waves=self.two['completed_context']['waves'];self.archive=pack(self.waves)
        self.items=[self.binding(self.prior,self.one),self.binding(self.current,self.two)]
    def binding(self,case,sidecar):
        return dict(protected_request_json=raw(case['protected_request']).decode(),resolution_json=raw(case['resolution']).decode(),
                    completion=sidecar,expected_completion_fingerprint=sidecar['completion_fingerprint'])
    def index(self,items=None,archive=None,current=None,expect=None):
        from execution_workbench_gb1_resolution import index_resolution_completions
        c=current or self.current;a=archive or self.archive
        return index_resolution_completions(raw(c['protected_request']),c['protected_request_sha256'],raw(c['resolution']),c['resolution_sha256'],
            origin='FIXTURE',as_of='2026-12-25T23:00:00Z',focus={},archive=a,expected_archive_fingerprint=expect or a['archive_fingerprint'],
            sidecars=self.items if items is None else items)
    def test_index_distinguishes_prior_claim_from_current_and_reuses_exact_history(self):
        from unittest.mock import patch
        import execution_workbench_retention as retention
        with patch.object(retention,'_validate_history',wraps=retention._validate_history) as history_replay:
            result=self.index()
            lengths=[len(w.get("order",[])) if isinstance(w,dict) else len(w)
                     for (w,),_ in history_replay.call_args_list]
            self.assertEqual(lengths,[0,2,0,0])
        rows=result['waves']
        self.assertEqual([r['lineage_status'] for r in rows],['PRIOR_RESOLUTION_CONTEXT_ONLY','CURRENT_RESOLUTION_CONTEXT_ONLY'])
        self.assertEqual([r['wave_fingerprint'] for r in rows],self.archive['order'])
        self.assertEqual(rows[0]['context_note_check_ids'],['local:price']);self.assertEqual(rows[1]['context_note_check_ids'],['local:fee_rate'])
        self.assertEqual(result['current_claims']['local:price'],self.current['resolution']['checks']['local:price'])
        self.assertFalse(result['execution_authorized']);self.assertFalse(result['independent_review_authenticated'])
        self.assertEqual(result['unique_waves_validated'],2)
    def test_index_validates_exact_resolution_once_per_binding(self):
        from unittest.mock import patch
        import execution_workbench_gb1_resolution as resolution
        with patch.object(resolution,'_validate',wraps=resolution._validate) as validates:
            result=self.index()
        self.assertEqual(validates.call_count,3) # current plus two original links
        self.assertEqual(result['unique_waves_validated'],2)
        self.assertEqual(result['current_claims'],self.current['resolution']['checks'])
    def test_missing_and_duplicate_positions_preserved(self):
        archive=pack(self.waves+[self.waves[0]])
        result=self.index([self.items[1]],archive)
        self.assertEqual([r['lineage_status'] for r in result['waves']],['NO_COMPLETION_SIDECAR_SUPPLIED','CURRENT_RESOLUTION_CONTEXT_ONLY','NO_COMPLETION_SIDECAR_SUPPLIED'])
        self.assertEqual(result['unique_waves_validated'],2);self.assertEqual(result['duplicate_wave_positions'],1)
        self.assertEqual(result['missing_lineage_wave_fingerprints'],[archive['order'][0]])
        linked=self.index(self.items,archive)
        self.assertEqual(linked['waves'][2]['duplicate_of_position'],0)
        self.assertEqual(linked['waves'][2]['completion_fingerprint'],linked['waves'][0]['completion_fingerprint'])
        self.assertNotIn('check_review_queue',linked['waves'][2])
        self.assertNotIn('context_note_check_ids',linked['waves'][2])
    def test_wrong_archive_and_rehashed_forged_queue_or_claim_rejected(self):
        with self.assertRaises(ValueError):self.index(expect='a'*64)
        with self.assertRaises(ValueError):self.index([self.items[1]],pack(self.waves[:1]))
        with self.assertRaises(ValueError):self.index([self.items[0],self.items[0]])
        for mutation in ('queue','claim','authority','scope','notes','route'):
            bad=copy.deepcopy(self.items[0]);c=bad['completion']
            if mutation=='queue':c['check_review_queue']['local:price']['new_reviewed_context']=[]
            elif mutation=='claim':c['original_resolution']['checks']['local:price']['claimed_status']='SUPPORTED'
            elif mutation=='authority':c['execution_authorized']=True
            elif mutation=='scope':c['checks']['local:price']['task_id']='other-task'
            elif mutation=='route':
                c['checks']['local:price']['route']='EXECUTION_READY';c['check_review_queue']['local:price']['route']='EXECUTION_READY'
            else:c['context_note_check_ids']=[]
            c['completion_fingerprint']=_gb1_digest({k:v for k,v in c.items() if k!='completion_fingerprint'});bad['expected_completion_fingerprint']=c['completion_fingerprint']
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):self.index([bad])
    def test_historical_route_cannot_be_relabelled_without_prior_review(self):
        for route in ("UNTRUSTED_CONTEXT_FOR_REVIEW","UNRESOLVED_CONTEXT_REVIEW_OR_RETRIEVAL"):
            bad=copy.deepcopy(self.items[0]);c=bad["completion"]
            c["checks"]["local:price"]["route"]=route
            c["check_review_queue"]["local:price"]["route"]=route
            c["completion_fingerprint"]=_gb1_digest({k:v for k,v in c.items() if k!="completion_fingerprint"})
            bad["expected_completion_fingerprint"]=c["completion_fingerprint"]
            with self.subTest(route=route),self.assertRaises(ValueError):self.index([bad])

    def test_prefix_route_reproduces_retained_and_partial_context(self):
        from unittest.mock import patch
        import execution_workbench_retention as retention
        h=harness.GB1ResolutionCompletionTests()
        for classification,expected in (("SUPPORTS_CONTEXT","UNTRUSTED_CONTEXT_FOR_REVIEW"),
                                        ("PARTIAL","UNRESOLVED_CONTEXT_REVIEW_OR_RETRIEVAL")):
            with self.subTest(classification=classification):
                first=h.start(self.prior,["local:price"],source_reader=Reader({A:"Synthetic prior price context"}),
                              directives=[dict(check_id="local:price",urls=[A])])
                ns=notes(first["round"]);ns[0]["classification"]=classification
                done=h.finish(self.prior,first,ns)
                second=h.start(self.prior,["local:price","local:fee_rate"],waves=done["completed_context"]["waves"],
                               directives=[dict(check_id="local:fee_rate",urls=[A])])
                self.assertEqual(second["checks"]["local:price"]["route"],expected)
                self.assertEqual(second["round"]["collection"]["metrics"]["reader_calls"],0)
                completed=h.finish(self.prior,second,notes(second["round"]))
                archive=pack(completed["completed_context"]["waves"])
                bindings=[self.binding(self.prior,done),self.binding(self.prior,completed)]
                with patch.object(retention,"_validate_history",wraps=retention._validate_history) as replay:
                    index=self.index(bindings,archive)
                    lengths=[len(w.get("order",[])) if isinstance(w,dict) else len(w)
                             for (w,),_ in replay.call_args_list]
                    self.assertEqual(lengths,[0,2,0,0])
                self.assertEqual(index["waves"][1]["check_review_queue"]["local:price"]["route"],expected)
                self.assertFalse(index["execution_authorized"])
                bad=copy.deepcopy(bindings[1]);c=bad["completion"]
                c["checks"]["local:price"]["route"]="RETRIEVE_EXACT_PUBLIC_CONTEXT"
                c["check_review_queue"]["local:price"]["route"]="RETRIEVE_EXACT_PUBLIC_CONTEXT"
                c["completion_fingerprint"]=_gb1_digest({k:v for k,v in c.items() if k!="completion_fingerprint"})
                bad["expected_completion_fingerprint"]=c["completion_fingerprint"]
                with self.assertRaises(ValueError):self.index([bindings[0],bad],archive)

    def test_expired_prefix_cannot_be_relabelled_as_review_ready(self):
        from execution_workbench_gb1_resolution import start_resolution_checks,complete_resolution_checks
        case=self.prior
        args=(raw(case["protected_request"]),case["protected_request_sha256"],
              raw(case["resolution"]),case["resolution_sha256"])
        opts=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                  max_fresh_reads=1,lead_policy="BOUNDED_PRIORITY_COVERAGE")
        first=start_resolution_checks(*args,origin="FIXTURE",as_of="2026-12-25T22:00:00Z",
                  focus={},check_ids=["local:price"],waves=[],directives=[dict(check_id="local:price",urls=[A])],
                  options=opts,source_reader=Reader({A:"Synthetic expired context"}))
        done=complete_resolution_checks(*args,first,notes(first["round"]),
                  expected_resolution_round_fingerprint=first["resolution_round_fingerprint"],
                  recheck_by="2026-12-25T22:30:00Z")
        second=start_resolution_checks(*args,origin="FIXTURE",as_of="2026-12-25T23:00:00Z",
                  focus={},check_ids=["local:price","local:fee_rate"],waves=done["completed_context"]["waves"],
                  directives=[dict(check_id="local:fee_rate",urls=[A])],options=opts,
                  source_reader=Reader({A:"Synthetic refreshed fee context"}))
        self.assertEqual(second["checks"]["local:price"]["route"],first["checks"]["local:price"]["route"])
        complete=complete_resolution_checks(*args,second,notes(second["round"]),
                  expected_resolution_round_fingerprint=second["resolution_round_fingerprint"],
                  recheck_by="2027-01-01T00:00:00Z")
        archive=pack(complete["completed_context"]["waves"])
        bindings=[self.binding(case,done),self.binding(case,complete)]
        self.assertEqual(self.index(bindings,archive)["waves"][1]["check_review_queue"]["local:price"]["route"],
                         first["checks"]["local:price"]["route"])
        bad=copy.deepcopy(bindings[1]);c=bad["completion"]
        for k in ("checks","check_review_queue"):
            c[k]["local:price"]["route"]="UNTRUSTED_CONTEXT_FOR_REVIEW"
        c["completion_fingerprint"]=_gb1_digest({k:v for k,v in c.items() if k!="completion_fingerprint"})
        bad["expected_completion_fingerprint"]=c["completion_fingerprint"]
        with self.assertRaises(ValueError):self.index([bindings[0],bad],archive)

    def test_cli_exact_output(self):
        from execution_workbench_cli import dispatch
        c=self.current
        x=dict(operation='index_gb1_resolution_completions',protected_request_json=raw(c['protected_request']).decode(),protected_request_sha256=c['protected_request_sha256'],resolution_json=raw(c['resolution']).decode(),resolution_sha256=c['resolution_sha256'],origin='FIXTURE',as_of='2026-12-25T23:00:00Z',focus={},archive=self.archive,expected_archive_fingerprint=self.archive['archive_fingerprint'],sidecars=self.items)
        self.assertEqual(dispatch(x),self.index())
        with self.assertRaises(ValueError):dispatch(dict(x,auto_search=True))
