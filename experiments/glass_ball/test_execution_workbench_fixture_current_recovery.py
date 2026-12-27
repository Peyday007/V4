"""New controlled fixture recovery coverage, never actual execution authority."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from execution_intelligence import _fingerprint
from execution_workbench_automation import (
    PROTOCOL, rehearse, rehearse_persisted, prepare_fixture_resolution,
    prepare_persisted_fixture_resolution,
)
from execution_workbench_automation_benchmark import CASES, _fixture
from execution_workbench_cli import dispatch


def fixture(case):
    args,b,batches,_,_=_fixture(case)
    base=batches[0][0]; gates=dict.fromkeys(b['required_gates'],'FIXTURE_PASS')
    def event(kind,number,effect='ACKNOWLEDGED',**gate_changes):
        return dict(base,event_id=f'fixture_{kind}_{number}',request_id=f'fixture_{kind}',
                    unit_id=f'fixture_unit_{kind}',gates=dict(gates,**gate_changes),fixture_effect=effect)
    rows=[event('denied',1,owner_action='FIXTURE_DENIED'),event('retry',1,'NO_EFFECT'),
          event('exhausted',1,'NO_EFFECT'),event('exhausted',2,'NO_EFFECT'),
          event('resolved',1,'AMBIGUOUS'),event('ack',1),event('ambiguous',1,'AMBIGUOUS')]
    def scenario(events):return dict(protocol=PROTOCOL,blueprint_fingerprint=b['blueprint_fingerprint'],events=events)
    selections=[dict(request_id=rows[4]['request_id'],ambiguous_event_fingerprint=_fingerprint(rows[4]),
                     outcome='NO_EFFECT',event_id='fixture_resolved_note')]
    prep=prepare_fixture_resolution(*args,scenario(rows),selections)
    full=rows+prep['resolution_scenario']['events']
    # Predeclared competent indexed manual worklist. Exact accepted intent,
    # recognized original receipt and latest relevant gate event per unit.
    expected=[('denied','FIXTURE_FIRST_ATTEMPT_GATE_REVIEW',0,rows[0],None),
              ('retry','FIXTURE_RETRY_GATE_REVIEW',1,rows[1],rows[1]),
              ('exhausted','FIXTURE_RETRY_EXHAUSTED_REVIEW',2,rows[3],rows[3]),
              ('resolved','FIXTURE_RETRY_GATE_REVIEW',1,rows[4],full[-1]),
              ('ambiguous','FIXTURE_RECONCILIATION_REQUIRED',1,rows[6],rows[6])]
    return args,b,scenario,full,prep,expected,event


def projection(work):
    return [(w['request_id'],w['status'],w['attempts'],w['latest_gate_observation']['event_id'],
             w['latest_effect_receipt']['event_id'] if w['latest_effect_receipt'] else None) for w in work]


def expected_projection(expected):
    return [('fixture_'+k,status,attempts,gate['event_id'],effect['event_id'] if effect else None)
            for k,status,attempts,gate,effect in expected]


class CurrentRecoveryTests(unittest.TestCase):
    def test_four_distinct_controlled_mechanisms_exact_recovery_and_preparation(self):
        for case in CASES:
            with self.subTest(mechanism=case[0]):
                args,b,scenario,full,prep,expected,_=fixture(case)
                r=rehearse(*args,scenario(full));current=r['current_fixture_recovery_worklist']
                self.assertEqual(projection(current),expected_projection(expected))
                self.assertEqual(prep['remaining_fixture_recovery_worklist'],current)
                self.assertEqual(r['pending_ambiguous_request_ids'],['fixture_ambiguous'])
                self.assertEqual(r['fixture_attempts'],6)
                self.assertFalse(r['execution_authorized']);self.assertEqual(r['external_effects'],0)
                for w,(_,status,attempts,gate,effect) in zip(current,expected,strict=True):
                    self.assertEqual(w['latest_gate_observation']['event_fingerprint'],_fingerprint(gate))
                    self.assertEqual(w['latest_gate_observation']['fixture_gate_values'],gate['gates'])
                    self.assertEqual(w['latest_effect_receipt']['event_fingerprint'] if effect else None,_fingerprint(effect) if effect else None)
                    self.assertEqual(w['work_fingerprint'],_fingerprint({k:v for k,v in w.items() if k!='work_fingerprint'}))
                    self.assertFalse(w['execution_authorized'])
                    self.assertEqual(w['fixture_attempt_possible_after_fresh_gates'],status in ('FIXTURE_FIRST_ATTEMPT_GATE_REVIEW','FIXTURE_RETRY_GATE_REVIEW'))
                self.assertEqual(current[0]['latest_gate_observation']['held_gates'],['owner_action'])
                self.assertEqual(current[3]['latest_effect_receipt']['reconciled_ambiguity'],dict(event_id=full[4]['event_id'],event_fingerprint=_fingerprint(full[4])))
                env=dict(zip(('request','waves','task_id','criteria','mappings','action'),args),operation='rehearse_automation',scenario=scenario(full))
                self.assertEqual(dispatch(env),r)

    def test_reopened_journal_empty_read_and_explicit_resolution_forecast(self):
        args,b,scenario,full,prep,expected,_=fixture(CASES[0])
        with TemporaryDirectory() as d:
            path=Path(d)/'recovery.sqlite'
            before=rehearse_persisted(path,*args,scenario(full[:-1]),initialize=True)
            predicted=prepare_persisted_fixture_resolution(path,*args,[dict(request_id='fixture_resolved',ambiguous_event_fingerprint=_fingerprint(full[4]),outcome='NO_EFFECT',event_id='fixture_resolved_note')])
            after=rehearse_persisted(path,*args,prep['resolution_scenario'])
            reopened=rehearse_persisted(path,*args,scenario([]))
            self.assertEqual(after['current_fixture_recovery_worklist'],reopened['current_fixture_recovery_worklist'])
            self.assertEqual(predicted['remaining_fixture_recovery_worklist'],after['current_fixture_recovery_worklist'])
            self.assertEqual(projection(reopened['current_fixture_recovery_worklist']),expected_projection(expected))
            self.assertEqual(reopened['trace'],[]);self.assertEqual(reopened['new_fixture_attempts'],0)
            self.assertEqual(after['history_fingerprint'],reopened['history_fingerprint'])
            self.assertEqual(before['fixture_attempts'],after['fixture_attempts'])
            self.assertFalse(reopened['execution_authorized'])

    def test_conflict_replay_latest_gate_and_exhaustion_controls(self):
        args,b,scenario,full,prep,expected,event=fixture(CASES[1])
        original=rehearse(*args,scenario(full));work=original['current_fixture_recovery_worklist']
        conflict=dict(full[1],event_id='fixture_wrong_intent',operator_id='fixture_other_operator')
        duplicate=dict(full[1],event_id='fixture_duplicate',request_id='fixture_other_request')
        exhausted=event('exhausted',3)
        r=rehearse(*args,scenario(full+[full[1],conflict,duplicate,exhausted]))
        self.assertEqual(r['current_fixture_recovery_worklist'],work)
        self.assertEqual([x['status'] for x in r['trace'][-4:]],['EXACT_EVENT_REPLAY','REQUEST_ID_CONFLICT','DUPLICATE_UNIT_HOLD','RETRY_LIMIT_HOLD'])
        hold=event('retry',2,owner_action='UNKNOWN')
        held=rehearse(*args,scenario(full+[hold]));row=held['current_fixture_recovery_worklist'][1]
        self.assertEqual(row['latest_gate_observation']['event_id'],hold['event_id'])
        self.assertEqual(row['latest_effect_receipt']['event_id'],full[1]['event_id'])
        self.assertEqual(row['attempts'],1)
        done=rehearse(*args,scenario(full+[hold,event('retry',3)]))
        self.assertNotIn('fixture_retry',[x['request_id'] for x in done['current_fixture_recovery_worklist']])
        self.assertEqual(done['fixture_attempts'],original['fixture_attempts']+1)
        self.assertEqual(done['external_effects'],0)


def receipt():
    rows=[]
    for case in CASES:
        args,b,scenario,full,prep,expected,_=fixture(case)
        trace=rehearse(*args,scenario(full)); p=projection(trace['current_fixture_recovery_worklist']); baseline=expected_projection(expected)
        assert p==baseline
        rows.append(dict(mechanism=case[0],observed_accepted_intents=6,expected_open=5,
            parent_current_actionable=1,revised_current_actionable=len(p),manual_expected=baseline,actual=p,
            preexisting_event_visits=len(full),new_effect_attempts=0,exact_open_worklist=p==baseline,
            source_worklist_fingerprint=_fingerprint(trace['current_fixture_recovery_worklist']),execution_authorized=False))
    return dict(protocol='goal5_fixture_current_recovery_controlled_v1',fixtures=rows,
        prior_open_work_coverage=4,revised_open_work_coverage=20,competent_indexed_manual_coverage=20,
        additional_effect_attempts=0,actual_time_or_outcome_improvement_proven=False,execution_authorized=False)

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--receipt']:print(json.dumps(receipt(),sort_keys=True,indent=2))
    else:unittest.main()
