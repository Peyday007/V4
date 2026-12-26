"""Synthetic exact-history replay and persistent manifest checks."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_sources import collect
from test_execution_workbench_cache import fixture,later_wave
from test_execution_workbench_sources import Reader,B


def history(count=48):
    req,root,desired=fixture()
    waves=[root]
    for i in range(1,count):
        url=f"https://fixture.example/terms/{i}"
        d=[dict(desired[1],urls=[url])]
        c=collect(req,d,reader=Reader({url:f"Distinct synthetic receipt {i}"}))
        waves.append(later_wave(req,d,c,cutoff="2027-01-03T00:00:00Z"))
    return req,waves,desired


class ArchiveTests(unittest.TestCase):
    def test_large_exact_replay_retains_every_wave_duplicate_and_expiry(self):
        from execution_workbench_retention import merge_context
        from execution_workbench_archive import pack,unpack
        req,waves,_=history()
        waves += [waves[0]]
        a=pack(waves)
        self.assertEqual(len(a["records"]),48)
        self.assertEqual(len(a["order"]),49)
        self.assertEqual(unpack(a),waves)
        raw=merge_context(req,waves)
        self.assertEqual(merge_context(req,a),raw)
        self.assertEqual(len(raw["history"]),48)
        self.assertEqual(raw["duplicate_waves"],1)
        self.assertEqual(len(raw["findings"][0]["source_ids"]),48)
        stale=merge_context(dict(req,as_of="2027-01-02T00:00:00Z"),a)
        self.assertEqual(stale["history"][0]["status"],"EXPIRED")
        self.assertEqual(len(stale["history"]),48)
        self.assertFalse(stale["execution_authorized"])

    def test_append_with_exact_parent_and_no_silent_dropped_record(self):
        from execution_workbench_archive import pack,append,unpack
        req,waves,_=history(3)
        a=pack(waves[:2]);b=append(a,[waves[2]],expected_fingerprint=a["archive_fingerprint"])
        self.assertEqual(unpack(b),waves)
        self.assertEqual(unpack(a),waves[:2])
        with self.assertRaises(ValueError):append(a,[waves[2]],expected_fingerprint=b["archive_fingerprint"])
        for bad in [dict(b,order=b["order"][:-1]), dict(b,records={**b["records"],"unreferenced":waves[0]})]:
            bad["archive_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="archive_fingerprint"})
            with self.assertRaises(ValueError):unpack(bad)
        bad=copy.deepcopy(b)
        bad["records"][bad["order"][0]]["notes"][0]["quote"]="changed"
        bad["archive_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="archive_fingerprint"})
        with self.assertRaises(ValueError):unpack(bad)

    def test_archive_round_reuses_original_root_beyond_old_cap(self):
        from execution_workbench_archive import pack,append
        from execution_workbench_round import start,complete
        from execution_workbench_cache import plan_reuse
        from test_execution_workbench_round import notes
        req,waves,desired=history(40)
        a=pack(waves)
        d=[desired[0]]
        self.assertEqual(plan_reuse(req,d,a)["fresh_urls"],[])
        r=start(req,a,d,max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[])
        self.assertEqual(r["collection"]["metrics"]["reader_calls"],0)
        done=complete(r,notes(r),recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(len(done["waves"]),41)
        extended=append(a,done["waves"][-1:],expected_fingerprint=a["archive_fingerprint"])
        from execution_workbench_retention import merge_context
        self.assertEqual(len(merge_context(req,extended)["history"]),41)
        missing=pack(done["waves"][1:])
        with self.assertRaises(ValueError):merge_context(req,missing)
        from execution_workbench_cli import dispatch
        self.assertEqual(dispatch(dict(operation="archive_history",request=req,waves=waves))["archive"],a)
        self.assertEqual(dispatch(dict(operation="append_history",request=req,archive=a,waves=done["waves"][-1:],
                                       expected_fingerprint=a["archive_fingerprint"]))["archive"],extended)

class ContinuationArchiveTests(unittest.TestCase):
    def make_origins(self):
        from test_execution_workbench_sources import inputs, A
        from test_execution_workbench_mixed_continuation import make,C,CUTOFF,OPTS
        from execution_workbench_round import complete
        from execution_workbench_continuation import prepare_continuation_round,start_continuation_retained_review_round
        from test_execution_workbench_round import notes
        req,ds=inputs()
        first=make(req,[dict(ds[2],urls=[A,C])],{A:"Synthetic retained context"})
        closed=complete(first,[],recheck_by=CUTOFF)
        p=prepare_continuation_round(closed["next_request"],closed["waves"],first,**OPTS)
        second=start_continuation_retained_review_round(closed["next_request"],closed["waves"],first,
            expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"],**OPTS)
        end=complete(second,[dict(n,classification="PARTIAL") for n in notes(second)])
        return end,first,second

    def test_restart_originals_are_exact_and_prefix_is_not_duplicated(self):
        import json
        from execution_workbench_archive import pack,unpack,recover_rounds
        from execution_workbench_continuation import prepare_continuation_round
        from test_execution_workbench_mixed_continuation import OPTS
        end,first,second=self.make_origins()
        a=pack(end["waves"],rounds=[first,second,first])
        a=json.loads(json.dumps(a))
        self.assertEqual(unpack(a),end["waves"])
        self.assertEqual(len(a["round_order"]),3)
        self.assertEqual(len(a["round_records"]),2)
        self.assertNotIn("prior_waves",a["round_records"][second["round_fingerprint"]]["body"])
        self.assertEqual(a["round_records"][second["round_fingerprint"]]["prior_wave_count"],1)
        ids=[end["continuation_origin_round_fingerprint"],second["round_fingerprint"]]
        recovered=recover_rounds(a,ids,expected_fingerprint=a["archive_fingerprint"])
        self.assertEqual(recovered,[first,second])
        self.assertEqual(prepare_continuation_round(end["next_request"],a,recovered[0],**OPTS),
                         prepare_continuation_round(end["next_request"],end["waves"],first,**OPTS))
        recovered[0]["prior_waves"].append({"invalid":"caller mutation"})
        self.assertEqual(recover_rounds(a,ids,expected_fingerprint=a["archive_fingerprint"]),[first,second])

    def test_archive_append_keeps_existing_origins_and_refuses_bad_links(self):
        from execution_workbench_archive import pack,append,recover_rounds,unpack
        end,first,second=self.make_origins()
        old=pack(end["waves"][:1],rounds=[first])
        a=append(old,end["waves"][1:],rounds=[second],expected_fingerprint=old["archive_fingerprint"])
        ids=[first["round_fingerprint"],second["round_fingerprint"]]
        self.assertEqual(recover_rounds(a,ids,expected_fingerprint=a["archive_fingerprint"]),[first,second])
        self.assertEqual(unpack(old),end["waves"][:1])
        plain=pack(end["waves"][:1])
        upgraded=append(plain,end["waves"][1:],rounds=[first,second],expected_fingerprint=plain["archive_fingerprint"])
        self.assertEqual(upgraded,a)
        with self.assertRaises(ValueError):pack(end["waves"][:1],rounds=[second])
        for selectors,expected in ((ids,"0"*64),([ids[0],ids[0]],a["archive_fingerprint"]),
                                   (["0"*64],a["archive_fingerprint"]),([],a["archive_fingerprint"])):
            with self.assertRaises(ValueError):recover_rounds(a,selectors,expected_fingerprint=expected)
        bad=copy.deepcopy(a);bad["round_records"][ids[1]]["prior_wave_count"]=0
        bad["archive_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="archive_fingerprint"})
        with self.assertRaises(ValueError):unpack(bad)
        bad=copy.deepcopy(a);bad["round_records"][ids[0]]["body"]["unresolved"]=[]
        bad["archive_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="archive_fingerprint"})
        with self.assertRaises(ValueError):recover_rounds(bad,ids,expected_fingerprint=bad["archive_fingerprint"])
        with self.assertRaises(ValueError):append(a,[],rounds=[first],expected_fingerprint=old["archive_fingerprint"])

    def test_cli_round_archive_and_recovery_preserve_legacy_route(self):
        from execution_workbench_cli import dispatch
        end,first,second=self.make_origins()
        req=end["next_request"]
        a=dispatch(dict(operation="archive_history",request=req,waves=end["waves"][:1],rounds=[first]))["archive"]
        b=dispatch(dict(operation="append_history",request=req,archive=a,waves=end["waves"][1:],
                        expected_fingerprint=a["archive_fingerprint"],rounds=[second]))["archive"]
        ids=[first["round_fingerprint"],second["round_fingerprint"]]
        got=dispatch(dict(operation="recover_continuation_rounds",archive=b,expected_fingerprint=b["archive_fingerprint"],
                          round_fingerprints=ids))
        self.assertEqual(got["rounds"],[first,second])
        self.assertEqual(got["round_fingerprints"],ids)
        self.assertFalse(got["execution_authorized"])
