"""Owner-generated G2 held-work fixtures; no native evidence or commerce."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_gb1_held_work import start_held_work,complete_held_work
from execution_workbench_round import complete
from execution_workbench_cache import plan_reuse
from execution_workbench_cli import dispatch
import test_execution_workbench_gb1_held_work as fixture_source
from test_execution_workbench_gb1_held_work import raw,AT
from test_execution_workbench_sources import A,B,Reader
from test_execution_workbench_round import notes
from test_execution_workbench_round_deadlines import SHORT,LONG

IDS=["bounded_contract","capacity","eligible_cohort","capture_and_payout"]
OPTIONS=dict(max_queries=0,max_urls_per_association=4,max_unique_urls=4,anchors=[])

def fixture(label="scoped",failed=False):
    fixture_source.HeldWork.setUpClass();args=(*raw(fixture_source.HeldWork.cases[label]),*raw(fixture_source.HeldWork.packet))
    first=start_held_work(*args,origin="FIXTURE",as_of=AT,check_ids=IDS,waves=[],
        directives=[dict(check_id="bounded_contract",urls=[A])],options=OPTIONS,source_reader=Reader({A:"Fixture A"}))
    root=complete_held_work(*args,first,notes(first["round"]),expected_fingerprint=first["held_round_fingerprint"],recheck_by=SHORT)
    reader=Reader({B:None if failed else "Fixture B"})
    r=start_held_work(*args,origin="FIXTURE",as_of=AT,check_ids=IDS,waves=root["waves"],
        directives=[dict(check_id="capacity",urls=[A,B])],options=OPTIONS,source_reader=reader)
    return args,root,r,reader

def finish(args,r,ns,**kw):
    return complete_held_work(*args,r,ns,expected_fingerprint=r["held_round_fingerprint"],**kw)

class HeldDeadlineTests(unittest.TestCase):
    def test_held_exact_group_queue_and_cli_no_authority(self):
        args,root,r,reader=fixture();rnd=r["round"];ns=notes(rnd)
        self.assertEqual(reader.reads,[B])
        with self.assertRaises(ValueError):finish(args,r,ns,recheck_by=LONG)
        out=finish(args,r,ns,recheck_by=LONG,separate_deadlines=True)
        standard=complete(rnd,ns,recheck_by=LONG,separate_deadlines=True)
        self.assertEqual(out["protocol"],"goal5_gb1_held_work_context_completion_v2")
        self.assertEqual(out["waves"],standard["waves"])
        self.assertEqual(out["wave_fingerprints"],[_fingerprint(w) for w in standard["waves"][1:]])
        self.assertEqual(out["deadline_partition"],standard["deadline_partition"])
        self.assertEqual(len(out["context_by_check"]["capacity"]["reviewed"]),2)
        self.assertEqual(out["context_by_check"]["bounded_contract"]["reviewed"],[])
        self.assertEqual(out["context_by_check"]["capture_and_payout"]["route"],"ORIGINAL_SETTLEMENT_RECEIPTS_REQUIRED")
        for key in ("execution_authorized","evidence_verified","independent_lineage_verified","review_request_created"):
            self.assertFalse(out[key])
        self.assertEqual(reader.reads,[B])
        cr,ch,pr,ph=args
        cli=dispatch(dict(operation="complete_gb1_held_work_round",contract_json=cr.decode(),contract_sha256=ch,
            candidate_packet_json=pr.decode(),candidate_packet_sha256=ph,held_round=r,notes=ns,
            expected_fingerprint=r["held_round_fingerprint"],recheck_by=LONG,separate_deadlines=True))
        self.assertEqual(cli,out)
        one=finish(args,r,ns,recheck_by=SHORT,separate_deadlines=True)
        old=finish(args,r,ns,recheck_by=SHORT)
        self.assertEqual(one["waves"],old["waves"])
        self.assertEqual(one["context_by_check"],old["context_by_check"])
        self.assertEqual(old,finish(args,r,ns,recheck_by=SHORT,separate_deadlines=False))
        self.assertEqual(out["contract"],root["contract"])
        self.assertEqual(out["candidate_packet"],root["candidate_packet"])

    def test_missing_and_partial_do_not_become_evidence(self):
        args,root,r,reader=fixture(failed=True)
        out=finish(args,r,[],recheck_by=LONG,separate_deadlines=True)
        q=out["context_by_check"]["capacity"]
        self.assertEqual(len(q["missing_reads"]),1)
        self.assertEqual(len(q["unreviewed"]),1)
        self.assertEqual(len(q["reviewed"]),0)
        self.assertFalse(q["verified"])
        self.assertEqual(reader.reads,[B])
        forged=copy.deepcopy(r);forged["prepared"]["routes"]["capture_and_payout"]["route"]="RETRIEVE_EXACT_PUBLIC_CONTEXT"
        forged["held_round_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="held_round_fingerprint"})
        with self.assertRaises(ValueError):finish(args,forged,[],recheck_by=LONG,separate_deadlines=True)

    def test_held_fixture_variants_competent_manual_parity(self):
        from execution_workbench_gb1_held_deadline_benchmark import evaluate
        out=evaluate(repeats=1)
        self.assertEqual(len(out["results"]),4)
        self.assertTrue(all(x["exact_manual_held_check_queue_waves_and_later_completion"] for x in out["results"]))
        self.assertFalse(out["distinct_independent_mechanisms"])
        self.assertFalse(out["actual_superiority_proven"])
