"""Exact missing-original routing across both GB1 recovery mechanisms."""
import unittest
from execution_workbench_cli import dispatch
from test_execution_workbench_gb1_work_event_recovery import fixtures,pool,invoke
from test_execution_workbench_gb1_receipt_recovery import fixtures as protected,raw

def check(test,r):
    expected={}
    for i,route in enumerate(r["route_diagnostics"]):
        for j,row in enumerate(route["missing"]):
            expected.setdefault((row["id"],row["sha256"]),[]).append(dict(route_index=i,missing_index=j))
    work=r["missing_original_worklist"]
    test.assertEqual(r["unique_missing_count"],len(expected))
    test.assertEqual([(x["id"],x["sha256"],x["references"]) for x in work],
                     [(k[0],k[1],v) for k,v in sorted(expected.items())])
    test.assertEqual(sum(len(x["references"]) for x in work),r["missing_count"])
    test.assertTrue(all(not x["receipt_authenticated"] and not x["execution_authorized"] for x in work))

class MissingOriginals(unittest.TestCase):
    def test_held_and_protected_recovery_address_groups(self):
        cs=[c for c in fixtures() if c["label"] in ("complete","unpaid","refunded","omitted_fee","split_documents","bad_claims")]
        cases=protected()[:2]
        routes=[]
        for c in cases:
            w,ws=raw(c["wrapper"]);r,rs=raw(c["initial"])
            routes.append(dict(protected_request_json=w.decode(),protected_request_sha256=ws,resolution_json=r.decode(),resolution_sha256=rs))
        docs=cases[0]["manifest"]["routes"][0]["receipts"]
        for supplied in ([],pool(cs)[:1],pool(cs)):
            result=invoke(cs,supplied);check(self,result)
            if not supplied:self.assertEqual((result["missing_count"],result["unique_missing_count"]),(6,2))
        for supplied in ([],docs):
            result=dispatch(dict(operation="prepare_gb1_receipt_recovery_manifest",origin="FIXTURE",
                                 as_of="2026-12-26T00:00:00Z",routes=routes,originals=supplied))
            check(self,result)
            if not supplied:self.assertEqual((result["missing_count"],result["unique_missing_count"]),(2,1))

    def test_exact_address_never_fuzzy_merged(self):
        from execution_workbench_gb1_recovery import _missing_original_worklist
        diagnostic=[dict(missing=[dict(id="a",sha256="1"*64),dict(id="a",sha256="2"*64),
                                  dict(id="b",sha256="1"*64)]),dict(missing=[dict(id="a",sha256="1"*64)])]
        result=_missing_original_worklist(diagnostic)
        self.assertEqual(len(result),3)
        self.assertEqual(len(result[0]["references"]),2)
