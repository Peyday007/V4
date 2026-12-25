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
