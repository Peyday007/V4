import json, os, sys, unittest
blocked=[]
def no_effect(event,args):
    if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyname_ex','socket.sendto','subprocess.Popen','os.system','os.exec','os.posix_spawn','os.spawn'):
        blocked.append(event)
        raise RuntimeError('offline effect blocked: '+event)
sys.addaudithook(no_effect)
sys.path.insert(0,os.getcwd())
# No repetition of G4-91's eight modules; actual-ledger and subprocess suites excluded.
modules=['test_candidate_quality','test_commercial_screen','test_frontier','test_goal1_integrity',
'test_goal4_bundled_cost','test_goal4_challenged_price','test_goal4_derived_charge_remove',
'test_goal4_focus_dispatch','test_goal4_focus_scope','test_goal4_patch_representation','test_goal4_payroll',
'test_goal4_period_fee_annotation','test_goal4_permit_carry','test_goal4_tier_proxy','test_inference_timing',
'test_intake','test_money','test_paid_workload','test_planning','test_research_policy','test_structural',
'test_targeted_judgment','test_unit_economics.Economics','test_unit_economics.Search']
suite=unittest.defaultTestLoader.loadTestsFromNames(modules)
def flatten(x):
    for child in x:
        if isinstance(child,unittest.TestSuite): yield from flatten(child)
        else: yield child
excluded=set(json.load(open(os.path.join(os.path.dirname(__file__),'excluded.json')))['excluded_parent_test_ids'])
tests=list(flatten(suite))
assert excluded <= {t.id() for t in tests}
suite=unittest.TestSuite(t for t in tests if t.id() not in excluded)
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('G4_NATIVE_RESULT '+json.dumps(dict(tests=result.testsRun,failures=[t.id() for t,_ in result.failures],errors=[t.id() for t,_ in result.errors],skipped=[t.id() for t,_ in result.skipped],blocked_effects=blocked),sort_keys=True))
raise SystemExit(not result.wasSuccessful() or bool(blocked))
