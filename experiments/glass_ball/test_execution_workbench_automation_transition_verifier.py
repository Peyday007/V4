"""Read-only local fixture transition verification, independent of lost output."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from execution_workbench_automation import rehearse_persisted
from test_execution_workbench_atomic_fixture_init import CASES, inputs
from test_execution_workbench_persisted_automation_cli import envelope, invoke


class AutomationTransitionVerifier(unittest.TestCase):
    def test_reconstruct_original_receipt_after_lost_output_and_later_work(self):
        for case in CASES:
            with self.subTest(case=case[0]), TemporaryDirectory() as tmp:
                root=Path(tmp); journal=root/"main.sqlite"; reference=root/"reference.sqlite"
                args, scenario=inputs(case)
                empty=dict(scenario,events=[])
                before=rehearse_persisted(journal,*args,empty,initialize=True)
                rehearse_persisted(reference,*args,empty,initialize=True)
                original=rehearse_persisted(reference,*args,scenario)
                append=envelope("append_automation_journal",journal,args,scenario=scenario)
                proc,_,lost=invoke(root,"interrupted",append,crash=True)
                self.assertEqual(proc.returncode,37,proc.stderr)
                self.assertFalse(lost.exists())
                subsequent=dict(scenario["events"][0],event_id="fixture_e2",request_id="fixture_r2",
                                unit_id="fixture_u2",fixture_effect="AMBIGUOUS")
                latest=rehearse_persisted(journal,*args,dict(scenario,events=[subsequent]))
                before_bytes=journal.read_bytes()
                verify=envelope("verify_automation_journal_transition",journal,args,scenario=scenario,
                    before_event_count=before["recorded_event_count"],before_history_fingerprint=before["history_fingerprint"])
                proc,proof,out=invoke(root,"verify",verify)
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(proof["status"],"MATCHED_RETAINED_FIXTURE_TRANSITION")
                self.assertEqual(proof["reconstructed_receipt"],original)
                self.assertEqual(proof["current_history_fingerprint"],latest["history_fingerprint"])
                self.assertEqual(proof["later_recorded_events"],1)
                self.assertEqual(proof["current_recorded_event_count"],2)
                self.assertEqual(proof["verification_fixture_attempts"],0)
                self.assertFalse(proof["execution_authorized"])
                self.assertFalse(proof["native_assignment_authenticated"])
                self.assertEqual(journal.read_bytes(),before_bytes)
                self.assertEqual(out.stat().st_mode&0o777,0o600)
                # A forged/incorrect original command has no matching transition.
                wrong=dict(scenario,events=[dict(scenario["events"][0],fixture_effect="NO_EFFECT")])
                proc,proof,_=invoke(root,"wrong",dict(verify,scenario=wrong))
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(proof["status"],"HOLD_ORIGINAL_TRANSITION_NOT_MATCHED")
                self.assertIsNone(proof["reconstructed_receipt"])
                self.assertEqual(journal.read_bytes(),before_bytes)
                proc,_,_=invoke(root,"bad-checkpoint",dict(verify,before_history_fingerprint="0"*64))
                self.assertNotEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(journal.read_bytes(),before_bytes)

    def test_unrecorded_and_replay_only_are_not_original_execution_proof(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); journal=root/"state.sqlite"; args,scenario=inputs(CASES[0])
            before=rehearse_persisted(journal,*args,dict(scenario,events=[]),initialize=True)
            verify=envelope("verify_automation_journal_transition",journal,args,scenario=scenario,
                before_event_count=0,before_history_fingerprint=before["history_fingerprint"])
            prior=journal.read_bytes()
            proc,hold,_=invoke(root,"unrecorded",verify)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(hold["status"],"HOLD_ORIGINAL_TRANSITION_NOT_MATCHED")
            self.assertIsNone(hold["reconstructed_receipt"])
            self.assertEqual(journal.read_bytes(),prior)
            current=rehearse_persisted(journal,*args,scenario)
            prior=journal.read_bytes()
            replay=dict(verify,before_event_count=1,before_history_fingerprint=current["history_fingerprint"])
            proc,proof,_=invoke(root,"replay",replay)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(proof["status"],"MATCHED_EXISTING_FIXTURE_EVENTS_ONLY")
            self.assertEqual(proof["reconstructed_receipt"]["new_fixture_attempts"],0)
            self.assertEqual(proof["reconstructed_receipt"]["new_recorded_events"],0)
            self.assertFalse(proof["command_occurrence_authenticated"])
            self.assertEqual(journal.read_bytes(),prior)
            # A distinct committed event inserted before the expected batch
            # cannot be treated as a matching original transition.
            different=dict(scenario["events"][0],event_id="fixture_e3",request_id="fixture_r3",unit_id="fixture_u3")
            rehearse_persisted(journal,*args,dict(scenario,events=[different]))
            prior=journal.read_bytes()
            later=dict(scenario["events"][0],event_id="fixture_e4",request_id="fixture_r4",unit_id="fixture_u4")
            rehearse_persisted(journal,*args,dict(scenario,events=[later]))
            proc,hold,_=invoke(root,"interleaved",dict(replay,scenario=dict(scenario,events=[later])))
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(hold["status"],"HOLD_ORIGINAL_TRANSITION_NOT_MATCHED")
            self.assertIsNone(hold["reconstructed_receipt"])


if __name__=="__main__":
    unittest.main()
