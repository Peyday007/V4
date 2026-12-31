import json,os,sys,unittest,hashlib,contextlib,io
from pathlib import Path
root=Path(os.environ['G4_GUARD_SANDBOX'])
sys.path.insert(0,os.getcwd())
# These 8 acceptance and 2 shared batch positive-control methods are absent
# from the exact G4-91/101/102/103/104 selected manifests.
selection=['test_acceptance.RepresentativeWorkload','test_batch_scope_guard.SharedBatchControl.test_matched_batch_or_allocated_cost_not_rejected','test_batch_scope_guard.SharedBatchControl.test_unrelated_single_unit_untouched']
suite=unittest.defaultTestLoader.loadTestsFromNames(selection)
assert suite.countTestCases()==10
printed=io.StringIO()
with contextlib.redirect_stdout(printed):
    result=unittest.TextTestRunner(verbosity=2).run(suite)
raw=printed.getvalue()
receipts=[json.loads(l) for l in raw.splitlines() if l.strip()]
assert all(r['classification']=='representative conditional arithmetic; not market evidence' for r in receipts)
audit=[json.loads(x) for x in (root/'audit.jsonl').read_text().splitlines()]
summary=dict(tests=result.testsRun,failures=[t.id() for t,_ in result.failures],errors=[t.id() for t,_ in result.errors],skipped=[t.id() for t,_ in result.skipped],allowed=[x[1] for x in audit if x[0]=='allowed'],denied=[x[1] for x in audit if x[0]=='denied'],children=sum(x==['startup','child'] for x in audit),cli_receipts=len(receipts),controlled_receipt_sha256=hashlib.sha256(raw.encode()).hexdigest())
print('G4_FINAL_PARITY_RESULT '+json.dumps(summary,sort_keys=True))
raise SystemExit(not result.wasSuccessful() or bool(summary['denied']) or len(summary['allowed'])!=summary['children'] or len(receipts)!=summary['children'])
