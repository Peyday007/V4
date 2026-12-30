"""Retain explicit query changes without losing earlier source attempts."""
import unittest
from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from test_execution_workbench_empty_query_progress import CASES,BUDGET,Reader,first
from test_execution_workbench_query_progress import notes


def changed(q,ids,opts,*,outcome='empty'):
    # Explicit new literal question on same exact decision and scope.
    new_opts=dict(opts,anchors=[dict(a,intent='Resolve original scope') if a['task_id']==ids['first_gate'] else a for a in opts['anchors']])
    reader=Reader(outcome)
    r=start(q,[],[],**new_opts,search_reader=reader,source_reader=reader)
    assert len(reader.searches)==1
    return r,reader,new_opts


def comparison(case):
    q,ids,opts,old,t=first(case)
    r,reader,new_opts=changed(q,ids,opts)
    q3=dict(q,as_of='2027-01-04T11:00:00Z')
    # Both originals present -- same decision, separately explicit literal
    # change, strictly newer research clock (caller supplied, not verified).
    manifest=prepare_query_progress(q3,[],[old,r],**BUDGET)
    reverse=prepare_query_progress(q3,[],[r,old],**BUDGET)
    assert manifest['round_preview']['search_phrases']==reverse['round_preview']['search_phrases']
    chosen=next(x for x in manifest['literal_anchor_changes'] if x['task_id']==ids['first_gate'])
    assert chosen['selection_status']=='LATEST_UNAMBIGUOUS_RECORDED_ANCHOR'
    assert chosen['selected_origin_round_fingerprints']==[r['round_fingerprint']]
    assert {row['origin_round_fingerprint'] for row in chosen['candidates']}=={old['round_fingerprint'],r['round_fingerprint']}
    assert chosen==next(x for x in reverse['literal_anchor_changes'] if x['task_id']==ids['first_gate'])
    held=manifest['temporary_empty_query_holds'];assert len(held)==1 and held[0]['task_id']==ids['first_gate']
    assert [a['origin_round_fingerprint'] for a in held[0]['attempts']]==[r['round_fingerprint']]
    # Efficient manual comparator: both previous exact successful-empty
    # queries are indexed; new distinct task gets one provider query.
    manual=Reader('hit');manual_opts=dict(new_opts,anchors=[a for a in new_opts['anchors'] if a['task_id']==ids['second_gate']],defer_associations=opts['defer_associations']+[dict(task_id=ids['first_gate'],alternative=None)])
    ref=start(q3,[],[],**manual_opts,search_reader=manual,source_reader=manual)
    new=Reader('hit');rr=start_query_progress(q3,[],[old,r],expected_fingerprint=manifest['progress_fingerprint'],search_reader=new,source_reader=new,**BUDGET)
    assert new.searches==manual.searches and new.reads==manual.reads
    assert rr['query_plan']['queries']==ref['query_plan']['queries'] and rr['directives']==ref['directives']
    assert len(rr['collection']['review_items'])==1 and rr['collection']['review_items'][0]['task_id']==ids['second_gate']
    assert not rr['execution_authorized'] and len(manifest['original_round_fingerprints'])==2
    return dict(fixture=case[0],retained_originals=2,automatic_distinct_queries=1,manual_distinct_queries=1,exact_trace_match=True,prior_empty_unknown=True)

class ChangedAnchorProgressTests(unittest.TestCase):
    def test_four_mechanisms_keep_both_originals(self):
        for case in CASES:
            with self.subTest(case=case[0]): self.assertTrue(comparison(case)['exact_trace_match'])
    def test_exact_new_failed_query_not_held_by_older_empty(self):
        q,ids,opts,old,_=first(CASES[0]);r,t,_=changed(q,ids,opts,outcome='error')
        p=prepare_query_progress(dict(q,as_of='2027-01-04T11:00:00Z'),[],[old,r],**BUDGET)
        self.assertEqual(p['round_preview']['search_phrases'],t.searches)
        self.assertFalse(p.get('temporary_empty_query_holds'))
    def test_same_time_ambiguity_routes_unrelated_work_and_exact_selection(self):
        q,ids,opts,old,t=first(CASES[0]);same=dict(q,as_of=old['active_request']['as_of']);r,new,_=changed(same,ids,opts,outcome='error')
        p=prepare_query_progress(q,[],[old,r],**BUDGET)
        candidates=p['literal_anchor_changes'][0]
        self.assertEqual(candidates['selection_status'],'AMBIGUOUS_EXPLICIT_ANCHOR_SELECTION_REQUIRED')
        self.assertEqual(candidates['selected_origin_round_fingerprints'],[])
        self.assertEqual(p['temporary_ambiguous_anchor_query_holds'],[dict(task_id=ids['first_gate'],alternative=None)])
        self.assertNotIn(p['round_preview']['search_phrases'][0],t.searches+new.searches)
        reader=Reader('hit');rr=start_query_progress(q,[],[old,r],expected_fingerprint=p['progress_fingerprint'],search_reader=reader,source_reader=reader,**BUDGET)
        self.assertEqual([x['task_id'] for x in rr['collection']['review_items']],[ids['second_gate']])
        out=complete(rr,notes(rr),recheck_by='2027-01-04T12:00:00Z');q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
        p3=prepare_query_progress(q3,out['waves'],[old,r,rr],**BUDGET)
        self.assertEqual(p3['next_action'],'SELECT_EXACT_ORIGINAL_LITERAL_ANCHOR')
        self.assertFalse(p3['round_preview']['search_phrases'])
        bad=dict(task_id=ids['first_gate'],alternative=None,origin_round_fingerprint='0'*64)
        with self.assertRaises(ValueError):prepare_query_progress(q3,out['waves'],[old,r,rr],anchor_selections=[bad],**BUDGET)
        select=dict(bad,origin_round_fingerprint=r['round_fingerprint'])
        selected=prepare_query_progress(q3,out['waves'],[old,r,rr],anchor_selections=[select],**BUDGET)
        self.assertEqual(selected['round_preview']['search_phrases'],new.searches)
        self.assertEqual(selected['literal_anchor_changes'][0]['selection_status'],'EXPLICIT_ORIGINAL_ANCHOR_SELECTED')
        self.assertFalse(selected.get('temporary_empty_query_holds'))
        explicit=Reader('hit')
        with self.assertRaises(ValueError):start_query_progress(q3,out['waves'],[old,r,rr],expected_fingerprint=selected['progress_fingerprint'],search_reader=explicit,source_reader=explicit,**BUDGET)
        self.assertFalse(explicit.searches)
        result=start_query_progress(q3,out['waves'],[old,r,rr],anchor_selections=[select],expected_fingerprint=selected['progress_fingerprint'],search_reader=explicit,source_reader=explicit,**BUDGET)
        self.assertEqual(explicit.searches,new.searches)
        self.assertEqual([x['task_id'] for x in result['collection']['review_items']],[ids['first_gate']])
    def test_no_extra_selection_on_unchanged_anchor(self):
        q,ids,opts,old,_=first(CASES[0]);select=dict(task_id=ids['first_gate'],alternative=None,origin_round_fingerprint=old['round_fingerprint'])
        with self.assertRaises(ValueError):prepare_query_progress(q,[],[old],anchor_selections=[select],**BUDGET)
    def test_new_successful_original_remains_context_and_old_empty_never_overrules(self):
        q,ids,opts,old,_=first(CASES[1]);r,_,_=changed(q,ids,opts,outcome='hit')
        out=complete(r,notes(r),recheck_by='2027-01-04T12:00:00Z');q3=dict(out['next_request'],as_of='2027-01-04T11:00:00Z')
        p=prepare_query_progress(q3,out['waves'],[old,r],**BUDGET)
        self.assertFalse(p.get('temporary_empty_query_holds'))
        self.assertEqual(p['round_preview']['query_plan']['queries'][0]['associations'][0]['task_id'],ids['second_gate'])
        by={x['task_id']:x['route'] for x in p['round_preview']['task_worksheet']}
        self.assertEqual(by[ids['first_gate']],'INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW')
        self.assertEqual(p['literal_anchor_changes'][0]['selected_origin_round_fingerprints'],[r['round_fingerprint']])
        self.assertFalse(p['source_context_authenticated'])
    def test_empty_unexecuted_plan_must_replay_even_if_rehashed(self):
        from copy import deepcopy
        from execution_intelligence import _fingerprint
        q,ids,opts,old,_=first(CASES[0]);defer=opts['defer_associations']+[dict(task_id=t,alternative=None) for t in ids.values()]
        r=start(q,[],[],**dict(opts,defer_associations=defer))
        self.assertFalse(r['query_plan']['queries']);self.assertIsNone(r['search_result'])
        p=prepare_query_progress(q,[],[old,r],**BUDGET)
        self.assertFalse(p['round_preview']['search_phrases'])
        fake=deepcopy(r);qp=fake['query_plan'];qp['anchors'][0]['intent']='not a scope-bound literal'
        qp['query_plan_fingerprint']=_fingerprint({k:v for k,v in qp.items() if k!='query_plan_fingerprint'})
        fake['round_fingerprint']=_fingerprint({k:v for k,v in fake.items() if k!='round_fingerprint'})
        with self.assertRaises(ValueError):prepare_query_progress(q,[],[old,fake],**BUDGET)
    def test_bound_lineage_pinned_before_search_and_page_callbacks(self):
        from copy import deepcopy
        from unittest.mock import patch
        from execution_intelligence import _fingerprint
        from test_execution_workbench_scope_replay_cost import FixedCaptureTime
        for case in CASES:
            for phase in ("search","page"):
                with self.subTest(case=case[0],phase=phase):
                    q,ids,opts,old,_=first(case);same=dict(q,as_of=old["active_request"]["as_of"])
                    changed_round,_,_=changed(same,ids,opts,outcome="error")
                    sel=dict(task_id=ids["first_gate"],alternative=None,origin_round_fingerprint=changed_round["round_fingerprint"])
                    orig=deepcopy(sel);options=dict(BUDGET,anchor_selections=[sel])
                    p=prepare_query_progress(q,[],[old,changed_round],**options)
                    outcome="error" if phase=="search" else "hit"
                    control=Reader(outcome)
                    class Mutating(Reader):
                        def search(self,item):
                            if phase=="search":sel["origin_round_fingerprint"]="0"*64
                            return super().search(item)
                        def read(self,item,parse):
                            if phase=="page":sel["origin_round_fingerprint"]="0"*64
                            return super().read(item,parse)
                    t=Mutating(outcome)
                    with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                        baseline=start_query_progress(q,[],[old,changed_round],expected_fingerprint=p["progress_fingerprint"],
                            search_reader=control,source_reader=control,**options)
                        frozen=deepcopy(baseline)
                        result=start_query_progress(q,[],[old,changed_round],expected_fingerprint=p["progress_fingerprint"],
                            search_reader=t,source_reader=t,**options)
                    self.assertEqual(sel["origin_round_fingerprint"],"0"*64)
                    self.assertEqual(t.searches,control.searches);self.assertEqual(t.reads,control.reads)
                    self.assertEqual(result,frozen);self.assertEqual(baseline,frozen)
                    line=result["query_anchor_lineage"]
                    self.assertEqual(line["explicit_anchor_selections"],[orig])
                    self.assertEqual(line["lineage_fingerprint"],_fingerprint({k:v for k,v in line.items()
                        if k not in ("lineage_fingerprint","bound_progress_fingerprint")}))
                    self.assertEqual(result["round_fingerprint"],_fingerprint({k:v for k,v in result.items() if k!="round_fingerprint"}))
                    if phase=="page":
                        completed=complete(result,notes(result),recheck_by="2027-01-04T12:00:00Z")
                        control_completed=complete(frozen,notes(frozen),recheck_by="2027-01-04T12:00:00Z")
                        self.assertEqual(completed,control_completed)
                        self.assertEqual(prepare_query_progress(completed["next_request"],completed["waves"],[old,changed_round,result],**BUDGET),
                            prepare_query_progress(control_completed["next_request"],control_completed["waves"],[old,changed_round,frozen],**BUDGET))
                    else:
                        self.assertEqual(prepare_query_progress(q,[],[old,changed_round,result],**BUDGET),
                            prepare_query_progress(q,[],[old,changed_round,frozen],**BUDGET))

    def test_cli_exact_selection_preview_and_snapshot_parity(self):
        from execution_workbench_cli import dispatch
        q,ids,opts,old,_=first(CASES[0]);same=dict(q,as_of=old['active_request']['as_of']);r,new,_=changed(same,ids,opts,outcome='error')
        sel=dict(task_id=ids['first_gate'],alternative=None,origin_round_fingerprint=r['round_fingerprint'])
        options=dict(BUDGET,anchor_selections=[sel]);p=prepare_query_progress(q,[],[old,r],**options)
        env=dict(operation='prepare_query_progress',request=q,waves=[],prior_rounds=[old,r],options=options)
        self.assertEqual(dispatch(env),p)
        snap=dispatch(dict(env,operation='query_progress_round_snapshot',expected_fingerprint=p['progress_fingerprint'],
            search_snapshots={new.searches[0]:[dict(kind='web',url='https://fixture.example/primary')]},source_snapshots={'https://fixture.example/primary':'Controlled original text'}))
        self.assertEqual([x['task_id'] for x in snap['collection']['review_items']],[ids['first_gate']])
        self.assertFalse(snap['execution_authorized'])
