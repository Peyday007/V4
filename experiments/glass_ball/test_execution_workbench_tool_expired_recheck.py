"""Controlled explicit implementation-choice refresh; no real provider lookup."""
import unittest
from unittest.mock import patch
from test_execution_workbench_pending_recovery import Clock
import execution_workbench_sources as sources
import execution_workbench_queries as queries
from execution_workbench_tools import prepare_tool_choice,start_tool_choice
from execution_workbench_round import start
from test_execution_workbench_tools import inputs
from test_execution_workbench import request
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench_queries import Search
from test_execution_workbench_sources import Reader
from test_execution_workbench_g3_receipt_window import FIXTURES

OLD='https://fixture.example/old';X='https://fixture.example/fresh';Y='https://fixture.example/fresh2';NEW='https://fixture.example/new'

def fixture(scope):
    _,profile,impls=inputs();q=request(*scope)
    impls=[impls[-1],dict(name='Provider Y',kind='HYBRID',identity='Synthetic second provider')]
    pre=prepare_tool_choice(q,[],profile,impls,[]);q=pre['request'];parent=pre['parent_task_id'];child=pre['criterion_links']['capability']
    old=capture(q,[dict(task_id=parent,alternative='Provider X',urls=[OLD])],{OLD:'Original old source'});old['recheck_by']='2026-12-25T14:00:00Z'
    q=dict(q,as_of='2026-12-26T13:00:00Z')
    fresh=capture(q,[dict(task_id=child,alternative=a,urls=[u]) for a,u in [('Provider X',X),('Provider Y',Y)]],{X:'Fresh matched X',Y:'Fresh matched Y'})
    old_id=old['collection']['review_items'][0]['review_id']
    mappings=[dict(criterion='capability',alternative=a,scope_match='MATCHED_CONTEXT',review_ids=[n['review_id'] for n in fresh['collection']['review_items'] if n['alternative']==a]+([old_id] if a=='Provider X' else [])) for a in ('Provider X','Provider Y')]
    anchor=dict(task_id=child,alternative='Provider X',scope_anchor=scope[0],alternative_anchor='Provider X',intent='Supported operations')
    return q,[old,fresh],profile,impls,mappings,anchor,old_id

@patch.object(sources,"datetime",Clock)
@patch.object(queries,"datetime",Clock)
def trace(scope):
    q,w,p,impls,m,anchor,oid=fixture(scope);child=anchor['task_id'];choice=prepare_tool_choice(q,w,p,impls,m)
    row=next(x for x in choice['routes'] if x['criterion']=='capability' and x['alternative']=='Provider X')
    assert row['route']=='PUBLIC_CONTEXT_NEEDED'
    assert child in {t['task_id'] for t in choice['workbench']['review_queue']}
    opts=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[anchor])
    hits=[dict(url=X,kind='web',title='Already reviewed',snippet='Fixture'),dict(url=NEW,kind='web',title='Replacement',snippet='Fixture')]
    sr=Search(hits);rd=Reader({NEW:'Fresh replacement'});out=start_tool_choice(q,w,p,impls,m,directives=[],options=opts,search_reader=sr,source_reader=rd)
    bs=Search(hits);br=Reader({NEW:'Fresh replacement'})
    defer=[dict(task_id=t['task_id'],alternative=a) for t in choice['workbench']['next_tasks'] for a in t['alternatives'] or [None]]
    manual=start(choice['request'],w,[],**opts,defer_associations=defer,recheck_associations=[dict(task_id=child,alternative='Provider X')],search_reader=bs,source_reader=br)
    cell=next(c for c in out['choice']['decision_challenge']['cells'] if c['cell_id']==row['cell_id'])
    return dict(fixture=scope[0],queries=len(sr.calls),reads=len(rd.reads),manual_queries=len(bs.calls),manual_reads=len(br.reads),
       exact_manual_round=out['round']==manual,exact_manual_transport=sr.calls==bs.calls and rd.reads==br.reads,
       retained_expired_mapping=oid in cell['inactive_review_ids'],unreplaced_route=row['route'],
       only_fresh_source=rd.reads==[NEW],execution_authorized=out['execution_authorized'])

class ToolExpiredRecheck(unittest.TestCase):
    def test_exact_expired_public_choice_query_four_mechanisms(self):
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                r=trace(scope)
                self.assertEqual((r['queries'],r['reads']),(1,1))
                self.assertTrue(r['exact_manual_round'])
                self.assertTrue(r['exact_manual_transport'])
                self.assertTrue(r['retained_expired_mapping'])
                self.assertTrue(r['only_fresh_source'])
                self.assertFalse(r['execution_authorized'])
    def test_no_explicit_anchor_no_refresh_and_no_unrelated_ready_recheck(self):
        q,w,p,impls,m,a,oid=fixture(FIXTURES[0]);opts=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[])
        s=Search([]);r=Reader({})
        start_tool_choice(q,w,p,impls,m,directives=[],options=opts,search_reader=s,source_reader=r)
        self.assertEqual(s.calls,[]);self.assertEqual(r.reads,[])
        with self.assertRaises(ValueError):start_tool_choice(q,w,p,impls,m,directives=[],options=dict(opts,anchors=[dict(a,alternative='Provider Y',alternative_anchor='Provider Y')]),search_reader=s,source_reader=r)
        for x in m:x['review_ids']=[i for i in x['review_ids'] if i!=oid]
        with self.assertRaises(ValueError):start_tool_choice(q,w,p,impls,m,directives=[],options=dict(opts,anchors=[a]),search_reader=s,source_reader=r)
        self.assertEqual(s.calls,[]);self.assertEqual(r.reads,[])

if __name__=='__main__':unittest.main()
