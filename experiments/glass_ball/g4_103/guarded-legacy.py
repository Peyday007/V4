import json,os,sys,unittest
from pathlib import Path
root=Path(os.environ['G4_GUARD_SANDBOX'])
sys.path.insert(0,os.getcwd())
selected=[
'test_legacy_reuse.LegacyReuse.test_adopt_retains_transaction_identity_for_existing_hypothesis',
'test_legacy_reuse.LegacyReuse.test_reserved_capacity_prevents_starvation_even_when_model_selects_only_new',
'test_legacy_reuse.LegacyReuse.test_only_exact_retained_quotes_can_be_retyped_and_provenance_preserved',
'test_legacy_reuse.LegacyReuse.test_general_cost_model_refuses_omitted_categories',
'test_legacy_reuse.LegacyReuse.test_inherited_transaction_is_computed_from_saved_quotes_before_new_search',
]
suite=unittest.defaultTestLoader.loadTestsFromNames(selected)
result=unittest.TextTestRunner(verbosity=2).run(suite)
audit=[json.loads(x) for x in (root/'audit.jsonl').read_text().splitlines()]
summary=dict(tests=result.testsRun,failures=[t.id() for t,_ in result.failures],errors=[t.id() for t,_ in result.errors],skipped=[t.id() for t,_ in result.skipped],allowed=[x[1] for x in audit if x[0]=='allowed'],denied=[x[1] for x in audit if x[0]=='denied'],children=sum(x==['startup','child'] for x in audit))
print('G4_LEGACY_RESULT '+json.dumps(summary,sort_keys=True))
raise SystemExit(not result.wasSuccessful() or bool(summary['denied']) or bool(summary['allowed']))
