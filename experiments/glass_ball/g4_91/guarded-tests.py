import json, os, sys, unittest
blocked = []
def no_effect(event, args):
    if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyname_ex','socket.sendto','subprocess.Popen','os.system','os.exec','os.posix_spawn','os.spawn'):
        blocked.append(event)
        raise RuntimeError('offline effect blocked: '+event)
sys.addaudithook(no_effect)
sys.path.insert(0, os.getcwd())
modules=['test_gpu_session','test_investigation','test_preflight_qualification','test_codex_focus','test_decision_search','test_evidence_pipeline','test_goal4_readiness','test_goal4_reviewed_source_priority']
suite=unittest.defaultTestLoader.loadTestsFromNames(modules)
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('G4_NATIVE_RESULT '+json.dumps(dict(tests=result.testsRun, failures=[t.id() for t,_ in result.failures], errors=[t.id() for t,_ in result.errors], skipped=[t.id() for t,_ in result.skipped], blocked_effects=blocked),sort_keys=True))
raise SystemExit(not result.wasSuccessful() or bool(blocked))
