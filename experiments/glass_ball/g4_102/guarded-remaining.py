import json,os,sys,unittest
from pathlib import Path
root=Path(os.environ['G4_GUARD_SANDBOX'])
sys.path.insert(0,os.getcwd())
selected=json.load(open(sys.argv[1]))['excluded_parent_test_ids']
selected+=['test_workload_cli_regression.WorkloadCLI.test_real_cli_counts_verified_exact_candidates_and_refuses_changed_question']
assert len(set(selected))==24
suite=unittest.defaultTestLoader.loadTestsFromNames(selected)
result=unittest.TextTestRunner(verbosity=2).run(suite)
audit=[json.loads(x) for x in (root/'audit.jsonl').read_text().splitlines()]
summary=dict(tests=result.testsRun,failures=[t.id() for t,_ in result.failures],errors=[t.id() for t,_ in result.errors],skipped=[t.id() for t,_ in result.skipped],allowed=[x[1] for x in audit if x[0]=='allowed'],denied=[x[1] for x in audit if x[0]=='denied'],children=sum(x==['startup','child'] for x in audit))
print('G4_REMAINING_RESULT '+json.dumps(summary,sort_keys=True))
raise SystemExit(not result.wasSuccessful() or bool(summary['denied']) or len(summary['allowed'])!=summary['children'])
