import json,os,sys,unittest
from pathlib import Path
root=Path(os.environ['G4_GUARD_SANDBOX'])
sys.path.insert(0,os.getcwd())
selected=[
'test_legacy_reuse.LegacyReuse.test_actual_ledger_adopts_old_evidence_and_preserves_refinement',
'test_legacy_reuse.LegacyReuse.test_actual_unpriced_hypothesis_earns_one_transaction_specific_probe',
'test_legacy_reuse.LegacyReuse.test_actual_retained_general_search_strings_are_not_lost',
'test_unit_economics.Loop.test_the_decisive_unknown_becomes_the_search_and_a_loss_ends_the_candidate',
'test_batch_scope_guard.SharedBatchControl.test_actual_retained_shared_mailing_has_inconsistent_unit',
]
suite=unittest.defaultTestLoader.loadTestsFromNames(selected)
result=unittest.TextTestRunner(verbosity=2).run(suite)
audit=[json.loads(x) for x in (root/'audit.jsonl').read_text().splitlines()]
summary=dict(tests=result.testsRun,failures=[t.id() for t,_ in result.failures],errors=[t.id() for t,_ in result.errors],skipped=[t.id() for t,_ in result.skipped],allowed=[x[1] for x in audit if x[0]=='allowed'],denied=[x[1] for x in audit if x[0]=='denied'],children=sum(x==['startup','child'] for x in audit))
print('G4_ACTUAL_LEDGER_RESULT '+json.dumps(summary,sort_keys=True))
raise SystemExit(not result.wasSuccessful() or bool(summary['denied']) or bool(summary['allowed']))
