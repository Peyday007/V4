"""Decision-critical prerequisite routing, with explicit synthetic scopes only."""
import unittest
from copy import deepcopy
from execution_workbench import build
from execution_workbench_prerequisite_priority_benchmark import CASES, fixture, run_case, task_key, Transport, _anchors
from execution_workbench_round import start
from execution_workbench_continuation import plan_continuation

class PrerequisitePriorityTests(unittest.TestCase):
    def test_exact_critical_frontiers_and_coverage(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                result=run_case(case)
                self.assertEqual(result['inherited']['first_critical_coverage'],result['reference']['first_critical_coverage'])
                self.assertEqual(result['inherited']['critical_ready_wave'],result['reference']['critical_ready_wave'])
                self.assertLess(result['legacy']['first_critical_coverage'],result['inherited']['first_critical_coverage'])
                self.assertEqual([set(w['reviewed']) for w in result['inherited']['waves']],
                                 [set(w['reviewed']) for w in result['reference']['waves']])
                self.assertEqual(result['inherited']['all_scope_tasks'],result['legacy']['all_scope_tasks'])
                self.assertFalse(result['actual_superiority_proven'])

    def test_identity_priority_replay_and_distinct_descendant_causes(self):
        req=fixture(CASES[0]); legacy=build(req)
        req['priority_policy']='INHERIT_BLOCKING_PREREQUISITES'
        active=build(req)
        by={task_key(t):t for t in active['tasks']}
        self.assertEqual([t['task_id'] for t in legacy['tasks']],[t['task_id'] for t in active['tasks']])
        self.assertEqual(by['right_gate']['priority'],'BLOCKING')
        self.assertEqual(by['right_gate']['declared_priority'],'LATER')
        self.assertEqual(by['right_gate']['priority_inherited_from'],[by['decisive']['task_id']])
        self.assertNotIn('priority_inherited_from',by['buyer'])
        self.assertEqual(build({k:v for k,v in req.items() if k!='priority_policy'}),legacy)
        second=deepcopy(req['supplemental'][-1]);second['key']='decisive2';second['question']='Second distinct blocked decision';req['supplemental'].append(second)
        by={task_key(t):t for t in build(req)['tasks']}
        self.assertEqual(by['right_gate']['priority_inherited_from'],sorted([by['decisive']['task_id'],by['decisive2']['task_id']]))
        self.assertFalse(by['right_gate']['proven'])

    def test_expiry_conflict_and_ready_prerequisites_are_not_cleared(self):
        q=fixture(CASES[0]);q['priority_policy']='INHERIT_BLOCKING_PREREQUISITES'
        by={task_key(t):t for t in build(q)['tasks']}
        def finding(key,expiry,status='CONTEXT_READY'):
            return dict(task_id=by[key]['task_id'],status=status,source_ids=['controlled'],summary='fixture only',valid_until=expiry)
        q['findings']=[finding('right_gate','2027-01-04T10:00:00Z'),finding('cash_gate','2027-01-04T12:00:00Z')]
        active={task_key(t):t for t in build(q)['tasks']}
        self.assertEqual(active['right_gate']['route'],'INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW')
        self.assertNotIn('priority_inherited_from',active['right_gate'])
        self.assertEqual(active['bridge']['priority'],'BLOCKING')
        q['as_of']='2027-01-04T11:00:00Z'
        active={task_key(t):t for t in build(q)['tasks']}
        self.assertEqual(active['right_gate']['route'],'REFRESH_SOURCE_CONTEXT')
        self.assertEqual(active['right_gate']['priority'],'BLOCKING')
        self.assertEqual(active['bridge']['route'],'DEFER_PREREQUISITES')
        q['findings'].append(finding('cash_gate','2027-01-04T12:00:00Z','CONFLICT'))
        active={task_key(t):t for t in build(q)['tasks']}
        self.assertEqual(active['cash_gate']['route'],'RESOLVE_CONFLICT')
        self.assertEqual(active['cash_gate']['priority'],'BLOCKING')
        self.assertFalse(active['decisive']['proven'])
        self.assertEqual(len(build(q)['history']),3)

    def test_direct_and_retained_lead_allocation(self):
        legacy=fixture(CASES[0]); tasks=build(legacy)['next_tasks']; q=deepcopy(legacy)
        q['priority_policy']='INHERIT_BLOCKING_PREREQUISITES'
        keys={t['task_id']:task_key(t) for t in tasks}
        direct=[dict(task_id=t['task_id'],alternative=None,urls=['https://fixture.example/'+task_key(t)]) for t in tasks]
        opts=dict(max_urls_per_association=1,max_unique_urls=2,lead_policy='BOUNDED_PRIORITY_COVERAGE')
        reader=Transport()
        r=start(q,[],direct,max_queries=0,anchors=[],max_fresh_reads=2,source_reader=reader,**opts)
        self.assertEqual({keys[x['task_id']] for x in r['directives']},{'right_gate','cash_gate'})
        self.assertEqual(len(reader.reads),2)
        source=Transport()
        first=start(legacy,[],[],max_queries=36,anchors=_anchors(legacy,tasks),
                    max_fresh_reads=0,query_policy='BOUNDED_PRIORITY_TASK_COVERAGE',
                    search_reader=source,source_reader=source,**opts)
        self.assertEqual(source.reads,[])
        resumed=plan_continuation(q,[],first,max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
        self.assertEqual({keys[x['task_id']] for x in resumed['directives']},{'right_gate','cash_gate'})
        self.assertEqual(len(resumed['leads']),len(tasks))
        self.assertEqual(resumed['next_round_options']['max_queries'],0)
        reader=Transport()
        next_round=start(q,[],resumed['directives'],**resumed['next_round_options'],source_reader=reader)
        self.assertEqual(len(reader.reads),2)
        self.assertFalse(next_round['execution_authorized'])

    def test_reject_unknown_policy(self):
        q=fixture(CASES[0]);q['priority_policy']='AUTHORIZE'
        with self.assertRaises(ValueError):build(q)

if __name__=='__main__':unittest.main()
