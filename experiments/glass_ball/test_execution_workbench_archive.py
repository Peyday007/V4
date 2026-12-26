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

class ArchiveSelectorTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        from execution_workbench_bound_continuation_benchmark import FixtureClock
        clock=patch("execution_workbench_sources.datetime",FixtureClock)
        clock.start();self.addCleanup(clock.stop)

    def test_single_direct_archive_selector_matches_exact_full_original(self):
        from test_execution_workbench_bound_continuation import BoundContinuation
        from test_execution_workbench_sources import Reader,B
        from test_execution_workbench_mixed_continuation import D
        from execution_workbench_archive import pack
        from execution_workbench_continuation import plan_continuation,prepare_continuation_round,start_continuation_round
        from execution_workbench_cli import dispatch
        from execution_workbench_round import complete
        import json
        f=BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        a=json.loads(json.dumps(pack(f.waves,rounds=[f.first])))
        s={"archive_fingerprint":a["archive_fingerprint"],"round_fingerprint":f.first["round_fingerprint"]}
        old=f.preview()
        self.assertEqual(plan_continuation(f.req,a,s,**f.opts),old["continuation"])
        self.assertEqual(prepare_continuation_round(f.req,a,s,**f.opts),old)
        snapshots={u:"Synthetic matching receipt" for u in old["round_preview"]["fresh_source_urls"]}
        env=dict(operation="continuation_round_snapshot",request=f.req,waves=a,prior_round=s,options=f.opts,
                 expected_fingerprint=old["manifest_fingerprint"],source_snapshots=snapshots)
        selected=dispatch(env)
        full=dispatch(dict(env,waves=f.waves,prior_round=f.first))
        self.assertEqual(selected,full)
        self.assertEqual(complete(selected,[],recheck_by="2027-01-01T00:00:00Z"),
                         complete(full,[],recheck_by="2027-01-01T00:00:00Z"))
        for bad in (dict(s,archive_fingerprint="0"*64),dict(s,round_fingerprint="0"*64),
                    dict(s,untrusted="unexpected"),dict(s,round_fingerprints=[s["round_fingerprint"]])):
            reader=Reader(snapshots)
            with self.assertRaises(ValueError):start_continuation_round(f.req,a,bad,**f.opts,
                expected_fingerprint=old["manifest_fingerprint"],source_reader=reader)
            self.assertEqual(reader.reads,[])
        reader=Reader(snapshots)
        with self.assertRaises(ValueError):start_continuation_round(f.req,pack(f.waves),s,**f.opts,
            expected_fingerprint=old["manifest_fingerprint"],source_reader=reader)
        self.assertEqual(reader.reads,[])

    def test_retained_single_and_multi_archived_dispatch(self):
        from test_execution_workbench_mixed_continuation import make,C,CUTOFF,OPTS
        from test_execution_workbench_sources import inputs,A
        from execution_workbench_archive import pack
        from execution_workbench_round import complete
        from execution_workbench_continuation import (prepare_continuation_round,prepare_multi_continuation_round,
            start_continuation_retained_review_round,start_multi_continuation_retained_review_round,plan_multi_continuation)
        from execution_workbench_cli import dispatch
        req,ds=inputs();first=make(req,[dict(ds[2],urls=[A,C])],{A:"Synthetic context"})
        done=complete(first,[],recheck_by=CUTOFF);cur,waves=done["next_request"],done["waves"]
        a=pack(waves,rounds=[first]);ids=[first["round_fingerprint"]]
        for multi in (False,True):
            prepare=prepare_multi_continuation_round if multi else prepare_continuation_round
            start=start_multi_continuation_retained_review_round if multi else start_continuation_retained_review_round
            original=[first] if multi else first
            sel={"archive_fingerprint":a["archive_fingerprint"],
                 **({"round_fingerprints":ids} if multi else {"round_fingerprint":ids[0]})}
            p=prepare(cur,waves,original,**OPTS)
            self.assertEqual(prepare(cur,a,sel,**OPTS),p)
            if multi:self.assertEqual(plan_multi_continuation(cur,a,sel,**OPTS),p["continuation"])
            batch=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
            got=start(cur,a,sel,expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch,**OPTS)
            full=start(cur,waves,original,expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch,**OPTS)
            self.assertEqual(got,full);self.assertEqual(got["collection"]["metrics"]["reader_calls"],0)
            key="prior_rounds" if multi else "prior_round"
            op="start_multi_continuation_retained_review_round" if multi else "start_continuation_retained_review_round"
            self.assertEqual(dispatch(dict(operation=op,request=cur,waves=a,options=OPTS,
                expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch,**{key:sel})),full)
        # A second closed exact origin changes the archive root; old selectors
        # cannot operate against this new snapshot even if the old ID exists.
        end,one,two=ContinuationArchiveTests().make_origins()
        b=pack(end["waves"],rounds=[one,two])
        ids=[one["round_fingerprint"],two["round_fingerprint"]]
        sel={"archive_fingerprint":b["archive_fingerprint"],"round_fingerprints":ids}
        self.assertEqual(prepare_multi_continuation_round(end["next_request"],b,sel,**OPTS),
                         prepare_multi_continuation_round(end["next_request"],end["waves"],[one,two],**OPTS))
        for bad in (dict(sel,archive_fingerprint=a["archive_fingerprint"]),dict(sel,round_fingerprints=[ids[0],ids[0]])):
            with self.assertRaises(ValueError):prepare_multi_continuation_round(end["next_request"],b,bad,**OPTS)

class PersistedArchiveSelectorTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        from execution_workbench_bound_continuation_benchmark import FixtureClock
        clock=patch("execution_workbench_sources.datetime",FixtureClock)
        clock.start();self.addCleanup(clock.stop)

    def test_pinned_local_archive_direct_and_retained_restart(self):
        import hashlib,json,tempfile
        from pathlib import Path
        from execution_workbench_archive import pack
        from execution_workbench_cli import dispatch
        from test_execution_workbench_bound_continuation import BoundContinuation
        from test_execution_workbench_mixed_continuation import OPTS,make,CUTOFF,C
        from test_execution_workbench_sources import inputs,A
        from execution_workbench_round import complete
        f=BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"original.json";a=pack(f.waves,rounds=[f.first])
            raw=json.dumps(a,sort_keys=True).encode();path.write_bytes(raw)
            ref={"archive_path":str(path),"archive_sha256":hashlib.sha256(raw).hexdigest()}
            s={"archive_fingerprint":a["archive_fingerprint"],"round_fingerprint":f.first["round_fingerprint"]}
            env=dict(operation="prepare_continuation_round",request=f.req,waves=ref,prior_round=s,options=f.opts)
            p=dispatch(env);self.assertEqual(p,f.preview())
            snapshots={u:"Synthetic direct snapshot" for u in p["round_preview"]["fresh_source_urls"]}
            env.update(operation="continuation_round_snapshot",expected_fingerprint=p["manifest_fingerprint"],source_snapshots=snapshots)
            self.assertEqual(dispatch(env),dispatch(dict(env,waves=a)))
            self.assertEqual(path.read_bytes(),raw)
            req,ds=inputs();first=make(req,[dict(ds[2],urls=[A,C])],{A:"Synthetic retained context"})
            done=complete(first,[],recheck_by=CUTOFF);cur,w=done["next_request"],done["waves"]
            a=pack(w,rounds=[first]);raw=json.dumps(a).encode();path.write_bytes(raw)
            ref=dict(ref,archive_sha256=hashlib.sha256(raw).hexdigest())
            ids=[first["round_fingerprint"]]
            sel={"archive_fingerprint":a["archive_fingerprint"],"round_fingerprints":ids}
            e=dict(operation="prepare_multi_continuation_round",request=cur,waves=ref,prior_rounds=sel,options=OPTS)
            p=dispatch(e);self.assertEqual(p,dispatch(dict(e,waves=a)))
            e.update(operation="start_multi_continuation_retained_review_round",expected_fingerprint=p["manifest_fingerprint"],
                     batch_fingerprint=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"])
            self.assertEqual(dispatch(e),dispatch(dict(e,waves=a)))
            self.assertEqual(path.read_bytes(),raw)

    def test_stale_nonregular_and_malformed_archive_references_fail_before_reader(self):
        import hashlib,json,tempfile,os
        from pathlib import Path
        from execution_workbench_archive import pack
        from execution_workbench_continuation import start_continuation_round
        from test_execution_workbench_bound_continuation import BoundContinuation
        from test_execution_workbench_sources import Reader
        f=BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        a=pack(f.waves,rounds=[f.first]);raw=json.dumps(a).encode()
        s={"archive_fingerprint":a["archive_fingerprint"],"round_fingerprint":f.first["round_fingerprint"]}
        p=f.preview()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"archive.json";path.write_bytes(raw)
            ref={"archive_path":str(path),"archive_sha256":hashlib.sha256(raw).hexdigest()}
            sym=Path(tmp)/"link";sym.symlink_to(path)
            fifo=Path(tmp)/"fifo";os.mkfifo(fifo)
            for descriptor,selector in ((dict(ref,archive_sha256="0"*64),s),
                (dict(ref,archive_path=str(sym)),s),(dict(ref,archive_path=str(fifo)),s),(dict(ref,archive_path=tmp),s),
                (dict(ref,archive_path=str(Path(tmp)/"missing")),s),(dict(ref,extra="unexpected"),s),
                (ref,dict(s,archive_fingerprint="0"*64)),(ref,dict(s,round_fingerprint="invalid"))):
                reader=Reader({})
                with self.assertRaises((ValueError,OSError)):start_continuation_round(f.req,descriptor,selector,**f.opts,
                    expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
                self.assertEqual(reader.reads,[])
            path.write_bytes(raw+b" ")
            with self.assertRaises(ValueError):start_continuation_round(f.req,ref,s,**f.opts,
                expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({}))
            self.assertEqual(path.read_bytes(),raw+b" ")
            from unittest.mock import patch
            path.write_bytes(raw)
            with patch("execution_workbench_archive.MAX_ARCHIVE_FILE_BYTES",len(raw)-1):
                with self.assertRaises(ValueError):start_continuation_round(f.req,ref,s,**f.opts,
                    expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({}))
            bad=b'{"protocol":"goal5_exact_wave_round_archive_v2","protocol":"goal5_exact_wave_round_archive_v2"}'
            path.write_bytes(bad)
            with self.assertRaises(ValueError):start_continuation_round(f.req,dict(ref,archive_sha256=hashlib.sha256(bad).hexdigest()),s,
                **f.opts,expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({}))

class ArchiveCompletionTests(unittest.TestCase):
    make_origins=ContinuationArchiveTests.make_origins
    def test_complete_and_archive_restarts_exactly_and_preserves_prior_rounds(self):
        from execution_workbench_archive import pack,append,complete_and_archive,recover_rounds
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        from execution_workbench_cli import dispatch
        end,first,second=self.make_origins()
        review=[dict(n,classification="PARTIAL") for n in notes(second)]
        for old in (pack(end["waves"][:1]),pack(end["waves"][:1],rounds=[first])):
            original=copy.deepcopy(old)
            round_before=copy.deepcopy(second)
            expected=complete(second,review)
            want=append(old,expected["waves"][-1:],rounds=[second],
                        expected_fingerprint=old["archive_fingerprint"])
            out=complete_and_archive(old,second,review,expected_fingerprint=old["archive_fingerprint"])
            self.assertEqual(out,{"archive":want,"completion":expected,"execution_authorized":False})
            self.assertEqual(out,dispatch(dict(operation="complete_archived_round",archive=old,
                round=second,notes=review,recheck_by=None,expected_fingerprint=old["archive_fingerprint"])))
            self.assertEqual(old,original)
            self.assertEqual(second,round_before)
            self.assertEqual(recover_rounds(out["archive"],[second["round_fingerprint"]],
                expected_fingerprint=out["archive"]["archive_fingerprint"]),[second])
            if "round_order" in old:
                self.assertEqual(out["archive"]["round_order"],[first["round_fingerprint"],second["round_fingerprint"]])

    def test_complete_and_archive_refuses_stale_parent_or_history_before_review(self):
        from execution_workbench_archive import pack,complete_and_archive
        from unittest.mock import patch
        end,first,second=self.make_origins()
        old=pack(end["waves"][:1],rounds=[first])
        stale=pack(end["waves"],rounds=[first,second])
        for archive,round_,expected in ((old,second,"0"*64),(stale,second,stale["archive_fingerprint"]),
                                        (old,first,old["archive_fingerprint"])):
            with patch("execution_workbench_round.complete") as review:
                with self.assertRaises(ValueError):
                    complete_and_archive(archive,round_,[],expected_fingerprint=expected)
                review.assert_not_called()
        original=copy.deepcopy(old)
        with self.assertRaises(ValueError):
            complete_and_archive(old,second,[{"invalid":"note"}],expected_fingerprint=old["archive_fingerprint"])
        self.assertEqual(old,original)

    def test_direct_round_requires_cutoff_and_capacity_before_commit(self):
        from execution_workbench_archive import pack,complete_and_archive,recover_rounds
        from execution_workbench_round import complete
        from test_execution_workbench_mixed_continuation import CUTOFF
        from unittest.mock import patch
        end,first,_=self.make_origins()
        a=pack(first["prior_waves"])
        args=(a,first,[])
        options={"expected_fingerprint":a["archive_fingerprint"]}
        with self.assertRaises(ValueError):complete_and_archive(*args,**options)
        result=complete_and_archive(*args,**options,recheck_by=CUTOFF)
        self.assertEqual(result["completion"],complete(first,[],recheck_by=CUTOFF))
        self.assertEqual(recover_rounds(result["archive"],[first["round_fingerprint"]],
            expected_fingerprint=result["archive"]["archive_fingerprint"]),[first])
        for limit in ("MAX_RETAINED_WAVES","MAX_RETAINED_ROUNDS"):
            with patch("execution_workbench_archive."+limit,0),patch("execution_workbench_round.complete") as review:
                with self.assertRaises(ValueError):complete_and_archive(*args,**options,recheck_by=CUTOFF)
                review.assert_not_called()

    def test_pinned_file_completion_matches_in_memory_and_keeps_file_unchanged(self):
        import hashlib,json,tempfile
        from pathlib import Path
        from execution_workbench_archive import pack,complete_and_archive
        from execution_workbench_cli import dispatch
        from test_execution_workbench_round import notes
        from test_execution_workbench_mixed_continuation import CUTOFF
        end,first,second=self.make_origins()
        for archive,round_,review,cutoff in (
            (pack(first["prior_waves"],rounds=[]),first,[],CUTOFF),
            (pack(end["waves"][:1],rounds=[first]),second,[dict(n,classification="PARTIAL") for n in notes(second)],None)):
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"archive.json";raw=json.dumps(archive,sort_keys=True).encode()
                path.write_bytes(raw)
                ref={"archive_path":str(path),"archive_sha256":hashlib.sha256(raw).hexdigest()}
                options=dict(expected_fingerprint=archive["archive_fingerprint"],recheck_by=cutoff)
                expected=complete_and_archive(archive,round_,review,**options)
                self.assertEqual(complete_and_archive(ref,round_,review,**options),expected)
                self.assertEqual(dispatch(dict(operation="complete_archived_round",archive=ref,round=round_,
                    notes=review,**options)),expected)
                self.assertEqual(path.read_bytes(),raw)

    def test_pinned_file_completion_refuses_changed_digest_parent_and_descriptor_before_review(self):
        import hashlib,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from execution_workbench_archive import pack,complete_and_archive
        end,first,second=self.make_origins()
        archive=pack(end["waves"][:1],rounds=[first])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"archive.json";raw=json.dumps(archive,sort_keys=True).encode()
            path.write_bytes(raw)
            ref={"archive_path":str(path),"archive_sha256":hashlib.sha256(raw).hexdigest()}
            good=archive["archive_fingerprint"]
            for bad,pin in ((dict(ref,archive_sha256="0"*64),good),(ref,"0"*64),
                            (dict(ref,untrusted="extra"),good),(dict(ref,archive_sha256=None),good),
                            ({"archive_path":str(path)},good)):
                with patch("execution_workbench_round.complete") as review:
                    with self.assertRaises(ValueError):
                        complete_and_archive(bad,second,[],expected_fingerprint=pin)
                    review.assert_not_called()
            path.write_bytes(raw+b" ")
            with patch("execution_workbench_round.complete") as review:
                with self.assertRaises(ValueError):
                    complete_and_archive(ref,second,[],expected_fingerprint=good)
                review.assert_not_called()
            self.assertEqual(path.read_bytes(),raw+b" ")
