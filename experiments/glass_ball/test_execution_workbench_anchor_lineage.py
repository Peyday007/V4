"""Bound copied anchors must not masquerade as new recorded choices."""
import unittest
from copy import deepcopy
from execution_intelligence import _fingerprint
from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from test_execution_workbench_changed_anchor_progress import changed
from test_execution_workbench_empty_query_progress import CASES,BUDGET,Reader,first
from test_execution_workbench_query_progress import notes


def stale_copy(case):
    q,ids,opts,old,t=first(case);latest,b,_=changed(q,ids,opts,outcome='error')
    q11=dict(q,as_of='2027-01-04T11:00:00Z');p=prepare_query_progress(q11,[],[old],**BUDGET)
    reader=Reader('hit');stale=start_query_progress(q11,[],[old],expected_fingerprint=p['progress_fingerprint'],search_reader=reader,source_reader=reader,**BUDGET)
    out=complete(stale,notes(stale),recheck_by='2027-01-04T12:00:00Z');q3=dict(out['next_request'],as_of='2027-01-04T11:30:00Z')
    return q3,out['waves'],ids,old,latest,stale,b


def compare(case):
    q,h,ids,old,latest,stale,b=stale_copy(case)
    p=prepare_query_progress(q,h,[old,latest,stale],**BUDGET)
    assert p['next_action']=='IMPORT_EXACT_SEARCH_RESULT' and p['round_preview']['search_phrases']==b.searches
    c=next(x for x in p['literal_anchor_changes'] if x['task_id']==ids['first_gate'])
    assert c['selected_origin_round_fingerprints']==[latest['round_fingerprint']]
    assert {row['origin_round_fingerprint'] for row in c['candidates']}=={old['round_fingerprint'],latest['round_fingerprint']}
    assert not p.get('temporary_empty_query_holds')
    ch=next(x for x in stale['query_anchor_lineage']['anchors'] if x['task_id']==ids['first_gate'])
    assert ch['kind']=='CARRIED_RECORDED_ANCHOR' and ch['origins'][0]['origin_round_fingerprint']==old['round_fingerprint']
    # A competent manual indexed researcher preserves the recorded change;
    # the automatically copied old phrase is not a choice or negative result.
    manual=Reader('hit');mopts=dict(BUDGET,anchors=[a for a in latest['query_plan']['anchors'] if a['task_id']==ids['first_gate']],
        defer_associations=latest['query_plan']['skip_associations'],query_policy='BOUNDED_PRIORITY_TASK_COVERAGE',lead_policy='BOUNDED_PRIORITY_COVERAGE')
    reference=start(q,h,[],**mopts,search_reader=manual,source_reader=manual)
    reader=Reader('hit');res=start_query_progress(q,h,[old,latest,stale],expected_fingerprint=p['progress_fingerprint'],search_reader=reader,source_reader=reader,**BUDGET)
    assert reader.searches==manual.searches==b.searches and reader.reads==manual.reads
    assert res['query_plan']['queries']==reference['query_plan']['queries'] and res['directives']==reference['directives']
    assert [x['task_id'] for x in res['collection']['review_items']]==[ids['first_gate']]
    assert not res['execution_authorized']
    return dict(fixture=case[0],retained_original_rounds=3,automatic_new_literal_selected=True,new_queries=len(reader.searches),new_reads=len(reader.reads),new_reviews=len(res['collection']['review_items']),old_empty_not_misapplied=True,exact_indexed_manual_trace=True)

class AnchorLineageTests(unittest.TestCase):
    def test_four_stale_copies_do_not_override_recorded_change(self):
        for case in CASES:
            with self.subTest(case=case[0]):self.assertTrue(compare(case)['automatic_new_literal_selected'])
    def test_missing_original_root_held_without_using_legacy_copy(self):
        q,h,ids,old,latest,stale,b=stale_copy(CASES[0])
        p=prepare_query_progress(q,h,[latest,stale],**BUDGET)
        self.assertEqual(p['next_action'],'SUPPLY_EXACT_ORIGINAL_ANCHOR_LINEAGE')
        self.assertFalse(p['round_preview']['search_phrases'])
        missing=p['missing_literal_anchor_origins']
        self.assertTrue(any(x['task_id']==ids['first_gate'] and x['origin_round_fingerprint']==old['round_fingerprint'] for x in missing))
        self.assertEqual(p['temporary_missing_anchor_lineage_holds'],[dict(task_id=ids['first_gate'],alternative=None)])
        self.assertFalse(p['execution_authorized'])
    def test_explicit_selection_creates_new_recorded_lineage(self):
        q,h,ids,old,latest,stale,b=stale_copy(CASES[0])
        # Explicit selection of the newest error variant is itself recorded at
        # this caller supplied time; later copies cannot change that selection.
        sel=dict(task_id=ids['first_gate'],alternative=None,origin_round_fingerprint=latest['round_fingerprint'])
        p=prepare_query_progress(q,h,[old,latest,stale],anchor_selections=[sel],**BUDGET)
        r=start_query_progress(q,h,[old,latest,stale],anchor_selections=[sel],expected_fingerprint=p['progress_fingerprint'],search_reader=Reader('error'),**BUDGET)
        line=next(x for x in r['query_anchor_lineage']['anchors'] if x['task_id']==ids['first_gate'])
        self.assertEqual(line['kind'],'EXPLICIT_SELECTED_ORIGINAL_ANCHOR')
        self.assertEqual(line['origins'][0]['origin_round_fingerprint'],latest['round_fingerprint'])
        nxt=prepare_query_progress(dict(q,as_of='2027-01-04T11:45:00Z'),h,[old,latest,stale,r],**BUDGET)
        change=next(x for x in nxt['literal_anchor_changes'] if x['task_id']==ids['first_gate'])
        self.assertEqual(change['selected_origin_round_fingerprints'],[r['round_fingerprint']])
    def test_rehashed_lineage_cannot_bind_wrong_original(self):
        q,h,ids,old,latest,stale,b=stale_copy(CASES[0])
        fake=deepcopy(stale);line=next(x for x in fake['query_anchor_lineage']['anchors'] if x['task_id']==ids['first_gate'])
        line['origins']=[dict(origin_round_fingerprint=latest['round_fingerprint'],query_plan_fingerprint=latest['query_plan']['query_plan_fingerprint'],as_of=latest['active_request']['as_of'])]
        fake['round_fingerprint']=_fingerprint({k:v for k,v in fake.items() if k!='round_fingerprint'})
        with self.assertRaises(ValueError):prepare_query_progress(q,h,[old,latest,fake],**BUDGET)
    def test_missing_copy_root_does_not_hold_independently_recorded_identical_literal(self):
        from execution_workbench import build
        from test_execution_workbench_empty_query_progress import fixture
        q,_,_=fixture(CASES[0]);q['supplemental'].append(dict(key='third_gate',lever='trust',priority='LATER',depends_on=[],question='Find third primary terms',alternatives=[],decision='Retain third unknown',evidence_needed='Distinct retained scope'))
        w=build(q);ids={x['key']:x['task_id'] for x in w['tasks'] if x.get('key')}
        skip=[dict(task_id=x['task_id'],alternative=a) for x in w['next_tasks'] if x['task_id'] not in ids.values() for a in x['alternatives'] or [None]]
        anchors=[dict(task_id=ids[k],alternative=None,scope_anchor=q['scope']['buyer'],alternative_anchor=None,intent=i) for k,i in [('first_gate','Find exact primary terms'),('second_gate','Find distinct primary terms'),('third_gate','Find third primary terms')]]
        opts=dict(BUDGET,anchors=anchors,defer_associations=skip,query_policy='BOUNDED_PRIORITY_TASK_COVERAGE',lead_policy='BOUNDED_PRIORITY_COVERAGE')
        old=start(q,[],[],**opts,search_reader=Reader('empty'))
        latest,_,_=changed(dict(q,as_of='2027-01-04T10:00:00Z'),ids,opts,outcome='error')
        q11=dict(q,as_of='2027-01-04T11:00:00Z');p=prepare_query_progress(q11,[],[old],**BUDGET);t=Reader('hit')
        stale=start_query_progress(q11,[],[old],expected_fingerprint=p['progress_fingerprint'],search_reader=t,source_reader=t,**BUDGET)
        out=complete(stale,notes(stale),recheck_by='2027-01-04T12:00:00Z');q3=dict(out['next_request'],as_of='2027-01-04T11:30:00Z')
        p3=prepare_query_progress(q3,out['waves'],[latest,stale],**BUDGET)
        self.assertEqual(p3['temporary_missing_anchor_lineage_holds'],[dict(task_id=ids['first_gate'],alternative=None)])
        self.assertTrue(any(x['task_id']==ids['third_gate'] for x in p3['missing_literal_anchor_origins']))
        self.assertEqual([x['task_id'] for x in p3['round_preview']['query_plan']['queries'][0]['associations']],[ids['third_gate']])
        self.assertEqual(next(x for x in p3['selected_literal_anchor_origins'] if x['task_id']==ids['third_gate'])['origins'][0]['origin_round_fingerprint'],latest['round_fingerprint'])
    def test_actual_executed_search_attempt_survives_copied_choice_marker(self):
        q,ids,opts,old,_=first(CASES[0]);p=prepare_query_progress(q,[],[old],**BUDGET);reader=Reader('empty')
        r=start_query_progress(q,[],[old],expected_fingerprint=p['progress_fingerprint'],search_reader=reader,**BUDGET)
        self.assertIsNone(r['collection']);self.assertEqual([a['task_id'] for a in r['query_plan']['queries'][0]['associations']],[ids['second_gate']])
        next_=prepare_query_progress(dict(q,as_of='2027-01-04T11:00:00Z'),[],[old,r],**BUDGET)
        self.assertEqual(next_['next_action'],'SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH')
        self.assertEqual({x['task_id'] for x in next_['temporary_empty_query_holds']},{ids['first_gate'],ids['second_gate']})
        second=next(x for x in next_['temporary_empty_query_holds'] if x['task_id']==ids['second_gate'])
        self.assertEqual(second['attempts'][0]['origin_round_fingerprint'],r['round_fingerprint'])
    def test_rehashed_round_cannot_relabel_committed_copy_as_explicit(self):
        q,h,ids,old,latest,stale,b=stale_copy(CASES[0])
        fake=deepcopy(stale);marker=fake['query_anchor_lineage'];line=next(x for x in marker['anchors'] if x['task_id']==ids['first_gate'])
        line['kind']='EXPLICIT_SELECTED_ORIGINAL_ANCHOR'
        fake['round_fingerprint']=_fingerprint({k:v for k,v in fake.items() if k!='round_fingerprint'})
        with self.assertRaises(ValueError):prepare_query_progress(q,h,[old,latest,fake],**BUDGET)
        # Even a rehashed internally different commitment cannot claim an
        # explicit selection without the exact bound selector in its preimage.
        marker['lineage_fingerprint']=_fingerprint({k:v for k,v in marker.items() if k not in ('bound_progress_fingerprint','lineage_fingerprint')})
        fake['round_fingerprint']=_fingerprint({k:v for k,v in fake.items() if k!='round_fingerprint'})
        with self.assertRaises(ValueError):prepare_query_progress(q,h,[old,latest,fake],**BUDGET)
