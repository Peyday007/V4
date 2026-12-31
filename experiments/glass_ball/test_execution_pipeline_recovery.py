"""Synthetic pinned recovery controls, no real opportunity or source discovery."""
import copy
import unittest
import execution_research_pipeline as p
import execution_pipeline_recovery as r
import execution_workbench_source_population as sp
from execution_workbench_retention import merge_context
from test_execution_research_pipeline import (setup,start,append_snap,snapshot_rows,submissions,
    Reader,BODY,RECHECK,CAPTURED,raw,sha)

LATER="2026-12-26T16:00:00Z"
NEW_DEADLINE="2026-12-28T16:00:00Z"


def mixed():
    b,c,h,s=setup(partial=True)
    v=start(b,c,h,s)
    values={g["url"]:BODY for g in v["bridge"]["source_plan"]["groups"]}
    values[v["bridge"]["source_plan"]["groups"][-1]["url"]]=None
    v=append_snap(b,c,v,snapshot_rows(v,Reader(values)))
    v=p.append_pipeline_reviews(b,c,v["journal"],submissions(v["population"])[1:2],
        expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"])
    return b,c,v


def handoff(b,c,v):
    return r.prepare_pipeline_recovery_handoff(b,c,v["journal"],
        expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"])


def plan(b,c,v,h,choices,at=LATER):
    return r.prepare_pipeline_recovery_population(b,c,v["journal"],h,choices,
        expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
        expected_recovery_fingerprint=h["recovery_fingerprint"],recovery_as_of=at)


def choices_for(h):
    out=[]
    for row in h["cases"]:
        ds=[]
        for link in row["links"]:
            urls=link["missing_retry_urls"]+link["unselected_urls"]
            if urls:ds.append(dict(task_id=link["task_id"],alternative=None,urls=urls[:1]))
        if ds:out.append(dict(case_id=row["case_id"],directives=ds,
            prior_recheck_by=NEW_DEADLINE if row["prior_wave_status"]=="EXPLICIT_EMPTY_NOTE_DEADLINE_REQUIRED" else None))
    return out


class PipelineRecovery(unittest.TestCase):
    def test_exact_missing_and_unselected_recovery_handoff_without_scope_copy(self):
        b,c,v=mixed();h=handoff(b,c,v)
        self.assertEqual(sum(len(x["pending_question_ids"]) for x in h["cases"]),20)
        self.assertEqual(h["source_reads"],0)
        self.assertFalse(h["execution_authorized"])
        self.assertEqual([x["status"] for x in h["cases"]][-2:],["AWAITING_EXPLICIT_SELECTION"]*2)
        orig={(x["case_id"],m["task_id"],m["url"]) for x in v["population"]["cases"]
              for m in x["collection"]["missing_reads"]}
        actual={(x["case_id"],l["task_id"],u) for x in h["cases"] for l in x["links"] for u in l["missing_retry_urls"]}
        self.assertEqual(actual,orig)
        cs=choices_for(h);self.assertGreaterEqual(len(cs),3)
        out=plan(b,c,v,h,cs)
        self.assertEqual(out["journal_fingerprint"],v["journal_fingerprint"])
        self.assertEqual(out["source_plan"],sp.prepare_source_population(out["source_cases"]))
        self.assertEqual(sum(len(x["pending_question_ids"]) for x in out["cases"]),20)
        selected={x["case_id"]:x for x in out["cases"] if x["status"]=="RECOVERY_PLANNED"}
        originals={x["case_id"]:x for x in v["bridge"]["source_cases"]}
        for child in out["source_cases"]:
            record=selected[child["case_id"]];waves=record["prior_waves"]
            if waves:
                original=originals[child["case_id"]]
                self.assertEqual(waves[0]["request"],original["request"])
                base=dict(original["request"],as_of=LATER)
                self.assertEqual(child["request"],merge_context(base,waves)["next_request"])
                self.assertEqual(waves[0]["collection"],next(x["collection"] for x in v["population"]["cases"] if x["case_id"]==child["case_id"]))
        self.assertEqual(v,p.inspect_research_pipeline(b,c,v["journal"],expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"]))
        self.assertFalse(out["qualification_authenticated"])

    def test_fail_closed_altered_scope_old_cutoff_and_repeated_available_link(self):
        b,c,v=mixed();h=handoff(b,c,v);cs=choices_for(h)
        with self.assertRaises(ValueError):plan(b,c,v,h,cs,at=v["journal"]["as_of"])
        forged=copy.deepcopy(h);forged["cases"][0]["pending_question_ids"]=[]
        with self.assertRaises(ValueError):plan(b,c,v,forged,cs)
        available=next((x,l,u) for x in h["cases"] for l in x["links"] for u in l["captured_urls"])
        row,link,url=available
        choice=dict(case_id=row["case_id"],prior_recheck_by=None,directives=[dict(task_id=link["task_id"],alternative=None,urls=[url])])
        out=plan(b,c,v,h,[choice])
        self.assertEqual(next(x for x in out["cases"] if x["case_id"]==row["case_id"])["status"],"RECOVERY_ERROR")
        self.assertEqual(out["context_count"],0)
        self.assertIsNone(out["source_plan"])

    def test_all_missing_requires_explicit_empty_prior_cutoff_no_fake_accepted_notes(self):
        b,c,h,s=setup()
        v=start(b,c,h,s)
        v=append_snap(b,c,v,snapshot_rows(v,Reader({g["url"]:None for g in v["bridge"]["source_plan"]["groups"]})))
        h=handoff(b,c,v);cs=choices_for(h)
        self.assertTrue(all(x["prior_wave_status"]=="EXPLICIT_EMPTY_NOTE_DEADLINE_REQUIRED" for x in h["cases"]))
        without=[dict(x,prior_recheck_by=None) for x in cs]
        failed=plan(b,c,v,h,without)
        self.assertEqual(failed["context_count"],0)
        out=plan(b,c,v,h,cs);self.assertEqual(out["context_count"],4)
        for x in out["cases"]:
            self.assertEqual(x["prior_waves"][0]["notes"],[])
            self.assertEqual(x["prior_waves"][0]["recheck_by"],NEW_DEADLINE)
            self.assertIsNone(x["prior_intake_fingerprint"])
        self.assertEqual(v["stage"],"SNAPSHOTS_IMPORTED")

    def test_original_capture_pending_held_and_no_original_deadline_override(self):
        b,c,h,s=setup(partial=True);v=start(b,c,h,s);h=handoff(b,c,v)
        self.assertEqual([r["prior_wave_status"] for r in h["cases"][:2]],["ORIGINAL_CAPTURE_PENDING"]*2)
        self.assertTrue(all(not l["missing_retry_urls"] and not l["unselected_urls"] for x in h["cases"][:2] for l in x["links"]))
        row=next(r for r in v["bridge"]["source_cases"])
        attempt=dict(case_id=row["case_id"],prior_recheck_by=NEW_DEADLINE,directives=row["directives"])
        out=plan(b,c,v,h,[attempt]);self.assertEqual(out["context_count"],0)
        b,c,v=mixed();h=handoff(b,c,v);cs=choices_for(h)
        accepted=next(x for x in cs if any(r["case_id"]==x["case_id"] and r["prior_wave_status"]=="EXACT_ACCEPTED_WAVE" for r in h["cases"]))
        bad=plan(b,c,v,h,[dict(accepted,prior_recheck_by=NEW_DEADLINE)])
        self.assertEqual(bad["context_count"],0)
        self.assertIn("deadline",next(x["error"] for x in bad["cases"] if x["case_id"]==accepted["case_id"]))

    def test_cli_exact_private_handoff_and_recovery_plan(self):
        import json, pathlib, stat, subprocess, sys, tempfile
        import execution_evidence as e
        b,c,v=mixed();h=handoff(b,c,v);cs=choices_for(h)
        expected=plan(b,c,v,h,cs)
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ledger=d/"ledger.json";ledger.write_bytes(b)
            journal=d/"journal.json";journal.write_bytes(raw(v["journal"]))
            def run(manifest,out,code=0,extra=[]):
                cp=d/"input.json";cp.write_bytes(raw(manifest));op=d/out
                cmd=[sys.executable,str(pathlib.Path(e.__file__).resolve()),"--ledger",str(ledger),
                    "--ledger-sha256",sha(b),"--case",str(cp),"--case-sha256",sha(cp.read_bytes()),
                    "--as-of",v["journal"]["as_of"],"--workbench-pipeline","--pipeline-journal",str(journal),
                    "--pipeline-journal-sha256",sha(journal.read_bytes()),"--output",str(op),*extra]
                proc=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(proc.returncode,code,proc.stderr)
                if op.exists():
                    self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
                    return json.loads(op.read_bytes())
            common=dict(cases=c,expected_journal_fingerprint=v["journal_fingerprint"])
            self.assertEqual(run(dict(common,operation="recovery_handoff"),"handoff.json"),h)
            manifest=dict(common,operation="recovery_plan",handoff=h,choices=cs,
                expected_recovery_fingerprint=h["recovery_fingerprint"],recovery_as_of=LATER)
            self.assertEqual(run(manifest,"plan.json"),expected)
            from test_execution_workbench_source_population import captures
            vals={g["url"]:BODY for g in expected["source_plan"]["groups"]}
            rows=captures(expected["source_plan"],Reader(vals))
            cap=dict(common,operation="recovery_import",recovery_plan=expected,
                expected_recovery_plan_fingerprint=expected["recovery_plan_fingerprint"],
                snapshots=rows,captured_at="2026-12-26T15:00:00Z")
            artifact=r.import_pipeline_recovery_snapshots(b,c,v["journal"],expected,rows,
                expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
                expected_recovery_plan_fingerprint=expected["recovery_plan_fingerprint"],captured_at=cap["captured_at"])
            self.assertEqual(run(cap,"capture.json"),artifact)
            notes=submissions(artifact["population"])
            notes=[dict(n,recheck_by=NEW_DEADLINE) for n in notes]
            review=dict(common,operation="recovery_review",recovery_plan=expected,
                expected_recovery_plan_fingerprint=expected["recovery_plan_fingerprint"],recovery_capture=artifact,
                expected_recovery_capture_fingerprint=artifact["recovery_capture_fingerprint"],submissions=notes)
            reviewed=r.apply_pipeline_recovery_reviews(b,c,v["journal"],expected,artifact,notes,
                expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
                expected_recovery_plan_fingerprint=expected["recovery_plan_fingerprint"],
                expected_recovery_capture_fingerprint=artifact["recovery_capture_fingerprint"])
            self.assertEqual(run(review,"review.json"),reviewed)
            compact=dict(common,operation="recovery_checkpoint",recovery_plan=expected,
                expected_recovery_plan_fingerprint=expected["recovery_plan_fingerprint"],recovery_capture=artifact,
                expected_recovery_capture_fingerprint=artifact["recovery_capture_fingerprint"],recovery_review=reviewed,
                expected_recovery_review_fingerprint=reviewed["recovery_review_fingerprint"])
            checkpoint=run(compact,"compact.json")
            replay=dict(common,operation="recovery_replay",recovery_checkpoint=checkpoint,
                expected_recovery_checkpoint_fingerprint=checkpoint["recovery_checkpoint_fingerprint"])
            restored=run(replay,"replayed.json")
            self.assertEqual(restored["plan"],expected)
            self.assertEqual(restored["capture"],artifact)
            self.assertEqual(restored["review"],reviewed)
            nxt=dict(common,operation="recovery_next",recovery_checkpoint=checkpoint,
                expected_recovery_checkpoint_fingerprint=checkpoint["recovery_checkpoint_fingerprint"],choices=next_options(reviewed))
            expected_next=r.prepare_pipeline_recovery_next(b,c,v["journal"],checkpoint,nxt["choices"],
                expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
                expected_recovery_checkpoint_fingerprint=checkpoint["recovery_checkpoint_fingerprint"])
            self.assertEqual(run(nxt,"next.json"),expected_next)
            pending=next(x for x in reviewed["intake"]["cases"] if x["result"] and x["result"]["source_review"]["unreviewed"])
            item=pending["result"]["source_review"]["unreviewed"][0]
            delta=[dict(case_id=pending["case_id"],notes=[dict(review_id=item["review_id"],
                quote="Synthetic operator terms.",classification="UNKNOWN",claim="Fixture",decision_effect="Keep unknown")],recheck_by=NEW_DEADLINE)]
            append=dict(common,operation="recovery_review_delta",prior=checkpoint,expected_prior_fingerprint=checkpoint["recovery_checkpoint_fingerprint"],
                expected_current_review_fingerprint=reviewed["recovery_review_fingerprint"],submissions=delta)
            chain=run(append,"delta.json")
            self.assertEqual(chain["events"][0]["submissions"],delta)
            delta_replay=dict(common,operation="recovery_review_delta_replay",review_delta_chain=chain,
                expected_chain_fingerprint=chain["review_delta_chain_fingerprint"])
            current=run(delta_replay,"delta_replay.json")
            self.assertEqual(current["chain"],chain)
            self.assertEqual(current["capture"],artifact)
            self.assertEqual(current["plan"],expected)
            pending_manifest=dict(common,operation="recovery_pending_review",prior=chain,expected_prior_fingerprint=chain["review_delta_chain_fingerprint"])
            pending_result=run(pending_manifest,"pending_delta.json")
            self.assertEqual(pending_result["review_delta_chain_fingerprint"],chain["review_delta_chain_fingerprint"])
            self.assertEqual(pending_result["omitted_reviewed_obligation_count"],4)
            next_manifest=dict(common,operation="recovery_delta_next",review_delta_chain=chain,
                expected_chain_fingerprint=chain["review_delta_chain_fingerprint"],choices=next_options(current["review"]))
            chain_next=run(next_manifest,"next_delta.json")
            self.assertEqual(chain_next["review_delta_chain_fingerprint"],chain["review_delta_chain_fingerprint"])
            self.assertEqual(chain_next["context_count"],3)
            selected=next(x for x in chain_next["cases"] if x["preview"] and x["preview"].get("retained_review_plan",{}).get("batches"))
            sel=dict(case_id=selected["case_id"],choices=next_manifest["choices"],expected_next_fingerprint=chain_next["recovery_next_fingerprint"],
                batch_fingerprint=selected["preview"]["retained_review_plan"]["batches"][0]["batch_fingerprint"])
            start_manifest=dict(common,operation="recovery_retained_batch",prior=chain,
                expected_prior_fingerprint=chain["review_delta_chain_fingerprint"],selection=sel)
            batch=run(start_manifest,"retained_batch.json")
            bn=[dict(review_id=i["review_id"],quote="Synthetic operator terms.",classification="UNKNOWN",
                claim="Fixture",decision_effect="Keep unknown") for i in batch["round"]["collection"]["review_items"]]
            finish_manifest=dict(start_manifest,operation="recovery_retained_complete",notes=bn,
                expected_retained_batch_fingerprint=batch["retained_batch_fingerprint"])
            completed=run(finish_manifest,"retained_complete.json")
            self.assertEqual(completed["review_delta_chain_fingerprint"],chain["review_delta_chain_fingerprint"])
            self.assertEqual(completed["completed"]["waves"][:-1],batch["round"]["prior_waves"])
            ap=dict(finish_manifest,operation="recovery_retained_append",expected_retained_completion_fingerprint=completed["retained_completion_fingerprint"])
            retained_chain=run(ap,"retained_chain.json")
            rp=dict(common,operation="recovery_retained_replay",retained_chain=retained_chain,
                expected_chain_fingerprint=retained_chain["retained_chain_fingerprint"])
            replayed_chain=run(rp,"retained_chain_replay.json")
            self.assertEqual(replayed_chain["completed_cases"][0]["completed"],completed["completed"])
            follow=dict(rp,operation="recovery_retained_next",choices=next_manifest["choices"])
            following=run(follow,"retained_chain_next.json")
            self.assertEqual(following["retained_batch_count"],chain_next["retained_batch_count"]-1)
            self.assertEqual(following["retained_chain_fingerprint"],retained_chain["retained_chain_fingerprint"])
            run(follow,"retained_chain_next.json",code=2)
            run(ap,"no_retained_chain.json",code=2,extra=["--pipeline-journal-only"])
            self.assertFalse((d/"no_retained_chain.json").exists())

            run(finish_manifest,"retained_complete.json",code=2)
            run(start_manifest,"no_batch.json",code=2,extra=["--pipeline-journal-only"])
            self.assertFalse((d/"no_batch.json").exists())

            run(next_manifest,"next_delta.json",code=2)
            run(pending_manifest,"no_pending_delta.json",code=2,extra=["--pipeline-journal-only"])
            self.assertFalse((d/"no_pending_delta.json").exists())

            run(delta_replay,"delta_replay.json",code=2)
            run(append,"no_delta.json",code=2,extra=["--pipeline-journal-only"])
            self.assertFalse((d/"no_delta.json").exists())

            all_cases=run(dict(nxt,choices=next_options(reviewed,all_cases=True)),"next_held.json",code=1)
            self.assertEqual(all_cases["held_case_count"],1)
            run(nxt,"next.json",code=2)
            run(nxt,"no_next.json",code=2,extra=["--pipeline-journal-only"])
            self.assertFalse((d/"no_next.json").exists())

            run(dict(replay,expected_recovery_checkpoint_fingerprint="0"*64),"bad_replay.json",code=1)
            self.assertFalse((d/"bad_replay.json").exists())
            run(replay,"replayed.json",code=2)

            broken=copy.deepcopy(review);broken["submissions"][0]["notes"][0]["quote"]="Not in original source."
            result=run(broken,"review_partial.json",code=1)
            self.assertEqual(result["intake_error_count"],1)
            vals[expected["source_plan"]["groups"][-1]["url"]]=None
            partial=run(dict(cap,snapshots=captures(expected["source_plan"],Reader(vals))),"missing.json",code=1)
            self.assertEqual(partial["missing_group_count"],1)
            run(manifest,"plan.json",code=2)
            run(manifest,"no.json",code=2,extra=["--pipeline-journal-only"])
            self.assertFalse((d/"no.json").exists())
            self.assertEqual(json.loads(journal.read_bytes()),v["journal"])

    def test_recovery_capture_exact_snapshot_and_original_scope_parity(self):
        from test_execution_workbench_source_population import captures
        b,c,v=mixed();h=handoff(b,c,v);pl=plan(b,c,v,h,choices_for(h))
        reader=Reader({g["url"]:BODY for g in pl["source_plan"]["groups"]})
        snapshots=captures(pl["source_plan"],reader)
        at="2026-12-26T15:00:00Z"
        result=r.import_pipeline_recovery_snapshots(b,c,v["journal"],pl,snapshots,
            expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
            expected_recovery_plan_fingerprint=pl["recovery_plan_fingerprint"],captured_at=at)
        manual=sp.import_source_population_snapshots(pl["source_cases"],pl["source_plan"],snapshots,
            expected_plan_fingerprint=pl["source_plan"]["plan_fingerprint"],captured_at=at)
        self.assertEqual(result["population"],manual)
        self.assertEqual(result["worksheet"],sp.prepare_source_population_review(pl["source_cases"],pl["source_plan"],manual,
            expected_population_fingerprint=manual["population_fingerprint"]))
        self.assertEqual(result["recovery_plan_fingerprint"],pl["recovery_plan_fingerprint"])
        self.assertEqual(sum(len(x["pending_question_ids"]) for x in result["cases"]),20)
        self.assertEqual(result["case_count"],4)
        self.assertEqual(result["context_count"],3)
        self.assertEqual(result["source_reads"],0)
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],expected_ledger_sha256=sha(b),
            expected_journal_fingerprint=v["journal_fingerprint"]),v)

    def test_recovery_capture_rejects_stale_forged_or_wrong_group_and_retains_new_failure(self):
        from test_execution_workbench_source_population import captures
        b,c,v=mixed();h=handoff(b,c,v);pl=plan(b,c,v,h,choices_for(h))
        values={g["url"]:BODY for g in pl["source_plan"]["groups"]}
        values[pl["source_plan"]["groups"][-1]["url"]]=None
        snapshots=captures(pl["source_plan"],Reader(values))
        def attempt(plan_=pl,rows=snapshots,at="2026-12-26T15:00:00Z",pin=None):
            return r.import_pipeline_recovery_snapshots(b,c,v["journal"],plan_,rows,
                expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
                expected_recovery_plan_fingerprint=pin or plan_["recovery_plan_fingerprint"],captured_at=at)
        for at in (CAPTURED,v["journal"]["as_of"],"2026-12-26T17:00:00Z"):
            with self.assertRaises(ValueError):attempt(at=at)
        with self.assertRaises(ValueError):attempt(pin="0"*64)
        with self.assertRaises(ValueError):attempt(rows=snapshots[:-1])
        forged=copy.deepcopy(pl);forged["source_cases"][0]["request"]["scope"]["objective"]="different"
        forged["recovery_plan_fingerprint"]=r._fingerprint({k:v for k,v in forged.items() if k!="recovery_plan_fingerprint"})
        with self.assertRaises(ValueError):attempt(plan_=forged)
        receipt=attempt()
        self.assertEqual(receipt["missing_group_count"],1)
        self.assertGreater(receipt["worksheet"]["missing_obligation_count"],0)
        self.assertEqual(receipt["case_count"],4)

    def test_recovery_review_native_exact_history_and_no_qualification(self):
        from test_execution_workbench_source_population import captures
        b,c,v=mixed();h=handoff(b,c,v);pl=plan(b,c,v,h,choices_for(h))
        at="2026-12-26T15:00:00Z"
        rows=captures(pl["source_plan"],Reader({g["url"]:BODY for g in pl["source_plan"]["groups"]}))
        cap=r.import_pipeline_recovery_snapshots(b,c,v["journal"],pl,rows,
            expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
            expected_recovery_plan_fingerprint=pl["recovery_plan_fingerprint"],captured_at=at)
        subs=[]
        for x in cap["population"]["cases"]:
            subs.append(dict(case_id=x["case_id"],notes=[dict(review_id=i["review_id"],
                quote="Synthetic operator terms.",classification="SUPPORTS_CONTEXT",claim="Fixture",decision_effect="Retain scope")
                for i in x["collection"]["review_items"]],recheck_by=NEW_DEADLINE))
        out=r.apply_pipeline_recovery_reviews(b,c,v["journal"],pl,cap,subs,
            expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
            expected_recovery_plan_fingerprint=pl["recovery_plan_fingerprint"],
            expected_recovery_capture_fingerprint=cap["recovery_capture_fingerprint"])
        self.assertEqual(out["provisional_case_count"],3)
        by_sub={x["case_id"]:x for x in subs}
        by_case={x["case_id"]:x for x in pl["source_cases"]}
        by_plan={x["case_id"]:x for x in pl["cases"]}
        by_cap={x["case_id"]:x["collection"] for x in cap["population"]["cases"]}
        for row in out["cases"]:
            cid=row["case_id"]
            if cid not in by_case:
                self.assertEqual(row["status"],"RECOVERY_NOT_SELECTED");continue
            sc=by_case[cid];old=by_plan[cid]["prior_waves"];collection=by_cap[cid]
            wave=dict(request=sc["request"],directives=sc["directives"],collection=collection,notes=by_sub[cid]["notes"],
                expected_fingerprint=collection["collection_fingerprint"],recheck_by=NEW_DEADLINE)
            self.assertEqual(row["waves"],old+[wave])
            self.assertEqual(row["merged"],merge_context(sc["request"],old+[wave]))
            if old:
                historical=row["merged"]["history"][0]["review"]["reviewed"]
                self.assertTrue(any(x["classification"]=="CONTRADICTS" for x in historical))
                missing={(x["task_id"],x["url"]) for x in old[0]["collection"]["missing_reads"]}
                pending={(x["task_id"],x["url"]) for d in row["merged"]["unresolved"] for x in d["pending"] if "url" in x}
                self.assertFalse(missing.intersection(pending))
        self.assertEqual(sum(len(row["pending_question_ids"]) for row in out["cases"]),20)
        self.assertEqual(out["source_reads"],0)
        self.assertFalse(out["independent_review_authenticated"])
        self.assertFalse(out["qualification_authenticated"])
        self.assertFalse(out["execution_authorized"])
        self.assertEqual(v,p.inspect_research_pipeline(b,c,v["journal"],expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"]))

    def test_recovery_review_partial_failure_tamper_and_prior_wave_retained(self):
        from test_execution_workbench_source_population import captures
        b,c,v=mixed();h=handoff(b,c,v);pl=plan(b,c,v,h,choices_for(h))
        vals={g["url"]:BODY for g in pl["source_plan"]["groups"]};vals[pl["source_plan"]["groups"][-1]["url"]]=None
        cap=r.import_pipeline_recovery_snapshots(b,c,v["journal"],pl,captures(pl["source_plan"],Reader(vals)),
            expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
            expected_recovery_plan_fingerprint=pl["recovery_plan_fingerprint"],captured_at="2026-12-26T15:00:00Z")
        selected=cap["population"]["cases"][0];coll=selected["collection"]
        bad=dict(case_id=selected["case_id"],notes=[dict(review_id=coll["review_items"][0]["review_id"],
            quote="Not in page",classification="SUPPORTS_CONTEXT",claim="Fixture",decision_effect="Retain")],recheck_by=NEW_DEADLINE)
        def apply(cap_=cap,subs=[bad],pin=None):
            return r.apply_pipeline_recovery_reviews(b,c,v["journal"],pl,cap_,subs,
                expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"],
                expected_recovery_plan_fingerprint=pl["recovery_plan_fingerprint"],
                expected_recovery_capture_fingerprint=pin or cap_["recovery_capture_fingerprint"])
        actual=apply()
        self.assertEqual(actual["missing_group_count"],1)
        self.assertEqual(actual["provisional_case_count"],0)
        row=next(x for x in actual["cases"] if x["case_id"]==selected["case_id"])
        self.assertEqual(row["status"],"REVIEW_ERROR")
        self.assertEqual(row["waves"],next(x["prior_waves"] for x in pl["cases"] if x["case_id"]==row["case_id"]))
        self.assertEqual(actual["awaiting_review_count"],2)
        self.assertEqual(sum(len(x["pending_question_ids"]) for x in actual["cases"]),20)
        with self.assertRaises(ValueError):apply(pin="0"*64)
        forged=copy.deepcopy(cap);forged["worksheet"]["groups"][0]["text"]="Changed body"
        forged["recovery_capture_fingerprint"]=r._fingerprint({k:v for k,v in forged.items() if k!="recovery_capture_fingerprint"})
        with self.assertRaises(ValueError):apply(cap_=forged)

    def test_compact_recovery_checkpoint_exact_replay_complete_and_partial(self):
        from test_execution_workbench_source_population import captures
        import json
        b,c,v=mixed();h=handoff(b,c,v);pl=plan(b,c,v,h,choices_for(h))
        common=dict(expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"])
        pp=pl["recovery_plan_fingerprint"]
        for missing in (False,True):
            vals={g["url"]:BODY for g in pl["source_plan"]["groups"]}
            if missing:vals[pl["source_plan"]["groups"][-1]["url"]]=None
            cap=r.import_pipeline_recovery_snapshots(b,c,v["journal"],pl,captures(pl["source_plan"],Reader(vals)),
                **common,expected_recovery_plan_fingerprint=pp,captured_at="2026-12-26T15:00:00Z")
            subs=[dict(n,recheck_by=NEW_DEADLINE) for n in submissions(cap["population"])]
            cp=cap["recovery_capture_fingerprint"]
            review=r.apply_pipeline_recovery_reviews(b,c,v["journal"],pl,cap,subs,**common,
                expected_recovery_plan_fingerprint=pp,expected_recovery_capture_fingerprint=cp)
            rp=review["recovery_review_fingerprint"]
            checkpoint=r.prepare_pipeline_recovery_checkpoint(b,c,v["journal"],pl,cap,review,**common,
                expected_recovery_plan_fingerprint=pp,expected_recovery_capture_fingerprint=cp,expected_recovery_review_fingerprint=rp)
            def replay(ch=checkpoint,pin=None):
                return r.replay_pipeline_recovery_checkpoint(b,c,v["journal"],ch,**common,
                    expected_recovery_checkpoint_fingerprint=pin or checkpoint["recovery_checkpoint_fingerprint"])
            restored=replay()
            self.assertEqual(restored["plan"],pl)
            self.assertEqual(restored["capture"],cap)
            self.assertEqual(restored["review"],review)
            self.assertFalse(restored["execution_authorized"])
            self.assertEqual(restored["source_reads"],0)
            self.assertEqual(sum(len(x["pending_question_ids"]) for x in restored["review"]["cases"]),20)
            raw=lambda o:len(json.dumps(o,sort_keys=True,separators=(",",":")).encode())
            self.assertLess(raw(checkpoint),sum(map(raw,(pl,cap,review)))/4)
            with self.assertRaises(ValueError):replay(pin="0"*64)
            forged=copy.deepcopy(checkpoint);forged["recovery_review_fingerprint"]="0"*64
            forged["recovery_checkpoint_fingerprint"]=r._fingerprint({k:v for k,v in forged.items() if k!="recovery_checkpoint_fingerprint"})
            with self.assertRaises(ValueError):replay(forged,forged["recovery_checkpoint_fingerprint"])
            forged_review=copy.deepcopy(review);forged_review["execution_authorized"]=True
            with self.assertRaises(ValueError):r.prepare_pipeline_recovery_checkpoint(b,c,v["journal"],pl,cap,forged_review,
                **common,expected_recovery_plan_fingerprint=pp,expected_recovery_capture_fingerprint=cp,expected_recovery_review_fingerprint=rp)
            self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)
            print("RECOVERY_CHECKPOINT_BYTES",missing,raw(checkpoint),sum(map(raw,(pl,cap,review))))


def checkpoint_fixture(*,missing=False,omit=False):
    from test_execution_workbench_source_population import captures
    b,c,v=mixed();h=handoff(b,c,v);pl=plan(b,c,v,h,choices_for(h))
    common=dict(expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"])
    pp=pl["recovery_plan_fingerprint"]
    vals={g["url"]:BODY for g in pl["source_plan"]["groups"]}
    if missing:vals[pl["source_plan"]["groups"][-1]["url"]]=None
    cap=r.import_pipeline_recovery_snapshots(b,c,v["journal"],pl,captures(pl["source_plan"],Reader(vals)),
        **common,expected_recovery_plan_fingerprint=pp,captured_at="2026-12-26T15:00:00Z")
    subs=[dict(n,recheck_by=NEW_DEADLINE) for n in submissions(cap["population"])]
    if omit:subs=subs[:1]
    cp=cap["recovery_capture_fingerprint"]
    review=r.apply_pipeline_recovery_reviews(b,c,v["journal"],pl,cap,subs,**common,
        expected_recovery_plan_fingerprint=pp,expected_recovery_capture_fingerprint=cp)
    ch=r.prepare_pipeline_recovery_checkpoint(b,c,v["journal"],pl,cap,review,**common,
        expected_recovery_plan_fingerprint=pp,expected_recovery_capture_fingerprint=cp,
        expected_recovery_review_fingerprint=review["recovery_review_fingerprint"])
    return b,c,v,pl,cap,review,ch,common


def next_options(review,*,all_cases=False):
    return [dict(case_id=x["case_id"],directives=[],
        round_options=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=6,anchors=[]))
        for x in review["cases"] if all_cases or x["status"]=="PROVISIONAL_RECOVERY_CONTEXT"]


class RecoveryNext(unittest.TestCase):
    def test_native_preview_parity_and_unselected_original_scope(self):
        from execution_workbench_round import preview
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        opts=next_options(review,all_cases=True)
        out=r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,opts,**common,
            expected_recovery_checkpoint_fingerprint=ch["recovery_checkpoint_fingerprint"])
        self.assertEqual(out["case_count"],4)
        self.assertEqual(out["context_count"],3)
        self.assertEqual(out["held_case_count"],1)
        self.assertEqual(sum(len(x["pending_question_ids"]) for x in out["cases"]),20)
        self.assertEqual(out["source_reads"],0)
        self.assertFalse(out["execution_authorized"])
        by_sc={x["case_id"]:x for x in pl["source_cases"]}
        by_review={x["case_id"]:x for x in review["cases"]}
        options={x["case_id"]:x for x in opts}
        for row in out["cases"]:
            cid=row["case_id"];rr=by_review[cid]
            self.assertEqual(row["recovery_status"],rr["status"])
            self.assertEqual(row["pending_question_ids"],rr["pending_question_ids"])
            self.assertEqual(row["history_fingerprint"],r._fingerprint(rr["waves"]))
            if cid in by_sc:
                sc=by_sc[cid];opt=options[cid]
                self.assertEqual(row["preview"],preview(sc["request"],rr["waves"],opt["directives"],**opt["round_options"]))
                self.assertEqual(row["preview"]["active_request"],rr["merged"]["next_request"])
                self.assertEqual(len(row["preview"]["task_worksheet"]),24)
            else:
                self.assertIsNone(row["preview"])
                self.assertEqual(row["status"],"RECOVERY_NEXT_HELD")
                self.assertTrue(row["original_links"])
        self.assertEqual(out["retained_batch_count"],sum(len(x["preview"].get("retained_review_plan",{}).get("batches",[]))
            for x in out["cases"] if x["preview"]))
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)

    def test_partial_review_and_bad_options_isolate_and_keep_original_errors(self):
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture(missing=True,omit=True)
        opts=next_options(review,all_cases=True)
        ready=next(x for x in opts if next(y for y in review["cases"] if y["case_id"]==x["case_id"])["status"]=="PROVISIONAL_RECOVERY_CONTEXT")
        ready["round_options"]["max_queries"]=37
        def call(options=opts,pin=None):
            return r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,options,**common,
                expected_recovery_checkpoint_fingerprint=pin or ch["recovery_checkpoint_fingerprint"])
        out=call()
        self.assertEqual(out["case_count"],4)
        self.assertEqual(out["next_error_count"],1)
        self.assertEqual(out["missing_group_count"],1)
        for row in out["cases"]:
            self.assertIsNone(row["preview"])
            rr=next(x for x in review["cases"] if x["case_id"]==row["case_id"])
            self.assertEqual(row["recovery_error"],rr["error"])
            self.assertEqual(row["original_error"],rr["original_error"])
            self.assertEqual(row["pending_question_ids"],rr["pending_question_ids"])
        with self.assertRaises(ValueError):call(pin="0"*64)
        with self.assertRaises(ValueError):call(opts+[opts[0]])
        with self.assertRaises(ValueError):call([dict(opts[0],case_id="foreign")])
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)


class RecoveryReviewDelta(unittest.TestCase):
    def test_append_native_review_repair_without_snapshot_or_accepted_resubmission(self):
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        subs=copy.deepcopy(review["submissions"])
        subs[-1]["notes"][0]["quote"]="not in supplied original"
        rp=pl["recovery_plan_fingerprint"];cp=cap["recovery_capture_fingerprint"]
        def apply(notes):
            return r.apply_pipeline_recovery_reviews(b,c,v["journal"],pl,cap,notes,**common,
                expected_recovery_plan_fingerprint=rp,expected_recovery_capture_fingerprint=cp)
        root_review=apply(subs)
        root=r.prepare_pipeline_recovery_checkpoint(b,c,v["journal"],pl,cap,root_review,**common,
            expected_recovery_plan_fingerprint=rp,expected_recovery_capture_fingerprint=cp,
            expected_recovery_review_fingerprint=root_review["recovery_review_fingerprint"])
        self.assertEqual(root_review["intake_error_count"],1)
        def note_for(cid):
            rr=next(x for x in review["intake"]["cases"] if x["case_id"]==cid)
            item=rr["result"]["source_review"]["unreviewed"][0]
            return dict(review_id=item["review_id"],quote="Synthetic operator terms.",
                classification="UNKNOWN",claim="Synthetic unknown remains",decision_effect="Retain")
        second,third=subs[1]["case_id"],subs[2]["case_id"]
        delta=[dict(case_id=second,notes=[note_for(second)],recheck_by=NEW_DEADLINE),review["submissions"][-1]]
        def append(prior,prior_pin,review_pin,changes):
            return r.append_pipeline_recovery_review_delta(b,c,v["journal"],prior,changes,**common,
                expected_prior_fingerprint=prior_pin,expected_current_review_fingerprint=review_pin)
        first=append(root,root["recovery_checkpoint_fingerprint"],root_review["recovery_review_fingerprint"],delta)
        def replay(chain,pin=None):
            return r.replay_pipeline_recovery_review_deltas(b,c,v["journal"],chain,**common,
                expected_chain_fingerprint=pin or chain["review_delta_chain_fingerprint"])
        result=replay(first)
        cumulative=copy.deepcopy(review["submissions"]);cumulative[1]["notes"].append(note_for(second))
        self.assertEqual(result["review"],apply(cumulative))
        self.assertEqual(result["capture"],cap)
        self.assertEqual(result["plan"],pl)
        self.assertEqual(first["root_checkpoint"],root)
        self.assertEqual(first["events"][0]["submissions"],delta)
        self.assertEqual(result["review"]["intake_error_count"],0)
        self.assertEqual(first["event_count"],1)
        self.assertEqual(first["source_reads"],0)
        self.assertFalse(first["execution_authorized"])
        second_delta=[dict(case_id=third,notes=[note_for(third)],recheck_by=NEW_DEADLINE)]
        next_chain=append(first,first["review_delta_chain_fingerprint"],result["review"]["recovery_review_fingerprint"],second_delta)
        current=replay(next_chain)
        cumulative[2]["notes"].append(note_for(third))
        self.assertEqual(current["review"],apply(cumulative))
        self.assertEqual(next_chain["events"][:1],first["events"])
        self.assertEqual(next_chain["root_checkpoint"],root)
        self.assertEqual(next_chain["events"][1]["submissions"],second_delta)
        self.assertEqual(sum(len(x["pending_question_ids"]) for x in current["review"]["cases"]),20)
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)
        for changes in (delta,[dict(second_delta[0],recheck_by="2026-12-29T16:00:00Z")],
                [dict(second_delta[0],case_id="foreign")],second_delta+second_delta):
            with self.assertRaises(ValueError):
                append(next_chain,next_chain["review_delta_chain_fingerprint"],current["review"]["recovery_review_fingerprint"],changes)
        with self.assertRaises(ValueError):
            append(first,"0"*64,result["review"]["recovery_review_fingerprint"],second_delta)
        with self.assertRaises(ValueError):
            append(first,first["review_delta_chain_fingerprint"],"0"*64,second_delta)
        forged=copy.deepcopy(next_chain);forged["events"][-1]["current_review_fingerprint"]="0"*64
        event=forged["events"][-1];event["event_fingerprint"]=r._fingerprint({k:v for k,v in event.items() if k!="event_fingerprint"})
        forged["review_delta_chain_fingerprint"]=r._fingerprint({k:v for k,v in forged.items() if k!="review_delta_chain_fingerprint"})
        with self.assertRaises(ValueError):replay(forged,forged["review_delta_chain_fingerprint"])
        a=copy.deepcopy(second_delta);a[0]["notes"][0]["quote"]="missing quote"
        with self.assertRaises(ValueError):
            append(first,first["review_delta_chain_fingerprint"],result["review"]["recovery_review_fingerprint"],a)


class RecoveryPending(unittest.TestCase):
    def test_root_and_delta_pending_partition_and_native_next_lineage(self):
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        pin=ch["recovery_checkpoint_fingerprint"]
        pending=r.prepare_pipeline_recovery_pending_review(b,c,v["journal"],ch,**common,expected_prior_fingerprint=pin)
        original={(o["case_id"],o["review_id"]) for g in cap["worksheet"]["groups"] for o in g["obligations"]
            if o["status"]=="UNREVIEWED"}
        used={(rr["case_id"],n["review_id"]) for rr in review["intake"]["cases"] if rr["result"]
            for n in rr["result"]["source_review"]["reviewed"]}
        def ids(worksheet):
            return {(o["case_id"],o["review_id"]) for g in worksheet["groups"] for o in g["obligations"]
                if o["status"]=="UNREVIEWED"}
        self.assertEqual(ids(pending),original-used)
        self.assertEqual(pending["pending_review_obligation_count"],2)
        self.assertEqual(pending["omitted_reviewed_obligation_count"],3)
        self.assertEqual(sum(len(x["pending_question_ids"]) for x in pending["cases"]),20)
        self.assertIsNone(pending["review_delta_chain_fingerprint"])
        self.assertEqual(pending["root_checkpoint_fingerprint"],pin)
        row=next(x for x in pending["cases"] if x["pending_review_obligation_count"])
        rid=next(i for cid,i in ids(pending) if cid==row["case_id"])
        delta=[dict(case_id=row["case_id"],notes=[dict(review_id=rid,quote="Synthetic operator terms.",
            classification="UNKNOWN",claim="Fixture",decision_effect="Retain unknown")],recheck_by=row["accepted_recheck_by"])]
        chain=r.append_pipeline_recovery_review_delta(b,c,v["journal"],ch,delta,**common,
            expected_prior_fingerprint=pin,expected_current_review_fingerprint=review["recovery_review_fingerprint"])
        chainpin=chain["review_delta_chain_fingerprint"]
        restored=r.replay_pipeline_recovery_review_deltas(b,c,v["journal"],chain,**common,expected_chain_fingerprint=chainpin)
        remaining=r.prepare_pipeline_recovery_pending_review(b,c,v["journal"],chain,**common,expected_prior_fingerprint=chainpin)
        self.assertEqual(ids(remaining),ids(pending)-{(row["case_id"],rid)})
        self.assertEqual(remaining["omitted_reviewed_obligation_count"],4)
        self.assertEqual(remaining["review_delta_chain_fingerprint"],chainpin)
        self.assertEqual(remaining["root_checkpoint_fingerprint"],pin)
        self.assertEqual(remaining["review_delta_event_count"],1)
        from unittest.mock import patch
        with patch.object(p,"MAX_RESUMES",1):
            capped=r.prepare_pipeline_recovery_pending_review(b,c,v["journal"],chain,**common,expected_prior_fingerprint=chainpin)
            self.assertEqual(capped["next_action"],"REVIEW_DELTA_CAPACITY_EXHAUSTED_RETAIN_PENDING")
            self.assertEqual(ids(capped),ids(remaining))
            self.assertEqual(capped["remaining_delta_capacity"],0)
        for row in remaining["cases"]:
            rr=next(x for x in restored["review"]["cases"] if x["case_id"]==row["case_id"])
            self.assertEqual(row["retained_findings"],rr["merged"]["next_request"]["findings"] if rr["merged"] else [])
        self.assertTrue(any(f["status"]=="CONFLICT" for row in remaining["cases"] for f in row["retained_findings"]))

        opts=next_options(restored["review"],all_cases=True)
        nxt=r.prepare_pipeline_recovery_delta_next(b,c,v["journal"],chain,opts,**common,expected_chain_fingerprint=chainpin)
        manual=r.prepare_pipeline_recovery_next(b,c,v["journal"],restored["current_checkpoint"],opts,**common,
            expected_recovery_checkpoint_fingerprint=restored["current_checkpoint"]["recovery_checkpoint_fingerprint"])
        self.assertEqual(nxt["cases"],manual["cases"])
        self.assertEqual(nxt["recovery_checkpoint_fingerprint"],manual["recovery_checkpoint_fingerprint"])
        self.assertEqual(nxt["review_delta_chain_fingerprint"],chainpin)
        self.assertEqual(nxt["root_checkpoint_fingerprint"],pin)
        self.assertEqual(nxt["review_delta_event_count"],1)
        self.assertFalse(nxt["execution_authorized"])
        self.assertEqual(nxt["source_reads"],0)
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)
        with self.assertRaises(ValueError):
            r.prepare_pipeline_recovery_pending_review(b,c,v["journal"],chain,**common,expected_prior_fingerprint=pin)
        with self.assertRaises(ValueError):
            r.prepare_pipeline_recovery_delta_next(b,c,v["journal"],chain,opts,**common,expected_chain_fingerprint="0"*64)

    def test_missing_source_not_reviewable_and_original_held(self):
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture(missing=True,omit=True)
        out=r.prepare_pipeline_recovery_pending_review(b,c,v["journal"],ch,**common,
            expected_prior_fingerprint=ch["recovery_checkpoint_fingerprint"])
        expected_missing={(o["case_id"],o["task_id"],o["url"]) for g in cap["worksheet"]["groups"]
            for o in g["obligations"] if o["status"]=="MISSING_SOURCE"}
        actual={(o["case_id"],o["task_id"],o["url"]) for g in out["groups"]
            for o in g["obligations"] if o["status"]=="MISSING_SOURCE"}
        self.assertEqual(actual,expected_missing)
        self.assertEqual(out["missing_obligation_count"],4)
        self.assertEqual(out["pending_review_obligation_count"],0)
        self.assertEqual(out["omitted_reviewed_obligation_count"],1)
        self.assertEqual(out["missing_group_count"],1)
        self.assertEqual(out["next_action"],"EXPLICIT_MISSING_SOURCE_RETRY_OR_HELD_REVIEW")
        self.assertEqual(sum(len(x["pending_question_ids"]) for x in out["cases"]),20)
        self.assertEqual(len(out["cases"]),4)
        self.assertTrue(all(g["text"] is None for g in out["groups"]))
        self.assertEqual(out["source_reads"],0)


class RecoveryRetainedBatch(unittest.TestCase):
    def test_exact_start_complete_native_batch_from_root_and_chain(self):
        from execution_workbench_round import start_retained_review_round,complete
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        rootpin=ch["recovery_checkpoint_fingerprint"]
        # Use a different exact case to append a note so a retained batch is
        # still pending in the chain; both prior forms must be supported.
        pending=next(x for x in review["intake"]["cases"] if x["result"]["source_review"]["unreviewed"])
        item=pending["result"]["source_review"]["unreviewed"][0]
        note=dict(review_id=item["review_id"],quote="Synthetic operator terms.",classification="UNKNOWN",claim="Fixture",decision_effect="Retain")
        chain=r.append_pipeline_recovery_review_delta(b,c,v["journal"],ch,
            [dict(case_id=pending["case_id"],notes=[note],recheck_by=NEW_DEADLINE)],**common,
            expected_prior_fingerprint=rootpin,expected_current_review_fingerprint=review["recovery_review_fingerprint"])
        cp=chain["review_delta_chain_fingerprint"]
        current=r.replay_pipeline_recovery_review_deltas(b,c,v["journal"],chain,**common,expected_chain_fingerprint=cp)
        for prior,pin,rr,is_chain in [(ch,rootpin,review,False),(chain,cp,current["review"],True)]:
            opts=next_options(rr)
            if is_chain:
                view=r.prepare_pipeline_recovery_delta_next(b,c,v["journal"],prior,opts,**common,expected_chain_fingerprint=pin)
            else:
                view=r.prepare_pipeline_recovery_next(b,c,v["journal"],prior,opts,**common,expected_recovery_checkpoint_fingerprint=pin)
            rows=[x for x in view["cases"] if x["preview"] and x["preview"].get("retained_review_plan",{}).get("batches")]
            self.assertTrue(rows)
            for row in rows:
                cid=row["case_id"];ws=row["preview"]["retained_review_plan"];batch=ws["batches"][0]
                sel=dict(case_id=cid,choices=opts,expected_next_fingerprint=view["recovery_next_fingerprint"],batch_fingerprint=batch["batch_fingerprint"])
                def start(sel_=sel,pin_=pin):
                    return r.prepare_pipeline_recovery_retained_batch(b,c,v["journal"],prior,sel_,**common,expected_prior_fingerprint=pin_)
                out=start()
                sc=next(x for x in pl["source_cases"] if x["case_id"]==cid)
                rec=next(x for x in rr["cases"] if x["case_id"]==cid)
                native=start_retained_review_round(sc["request"],rec["waves"],ws,batch["batch_fingerprint"],projection_at=sc["request"]["as_of"])
                self.assertEqual(out["round"],native)
                self.assertEqual(start(),out)
                self.assertEqual(native["collection"]["captured_at"],sc["request"]["as_of"])
                with self.assertRaises(ValueError):start_retained_review_round(sc["request"],rec["waves"],ws,batch["batch_fingerprint"],projection_at="2026-12-27T00:00:00Z")
                self.assertEqual(out["source_reads"],0)
                self.assertFalse(out["execution_authorized"])
                self.assertEqual(sum(len(x["pending_question_ids"]) for x in out["cases"]),20)
                self.assertEqual(out["review_delta_chain_fingerprint"],cp if is_chain else None)
                notes=[dict(review_id=i["review_id"],quote="Synthetic operator terms.",classification="UNKNOWN",claim="Fixture",decision_effect="Retain")
                    for i in native["collection"]["review_items"]]
                def finish(notes_=notes,pin_=out["retained_batch_fingerprint"]):
                    return r.complete_pipeline_recovery_retained_batch(b,c,v["journal"],prior,sel,notes_,**common,
                        expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=pin_)
                finished=finish()
                self.assertEqual(finished["completed"],complete(native,notes,recheck_by=batch["recheck_by"]))
                self.assertEqual(finished["completed"]["waves"][:-1],rec["waves"])
                self.assertEqual(finished["completed"]["waves"][-1]["recheck_by"],batch["recheck_by"])
                self.assertEqual(finished["review_delta_chain_fingerprint"],cp if is_chain else None)
                self.assertEqual(finished["source_reads"],0)
                with self.assertRaises(ValueError):start(dict(sel,batch_fingerprint="0"*64))
                with self.assertRaises(ValueError):start(dict(sel,expected_next_fingerprint="0"*64))
                with self.assertRaises(ValueError):start(dict(sel,case_id="fixture-0"))
                with self.assertRaises(ValueError):finish(pin_="0"*64)
                bad=copy.deepcopy(notes);bad[0]["quote"]="not in captured text"
                with self.assertRaises(ValueError):finish(bad)
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)


class RecoveryRetainedChain(unittest.TestCase):
    def test_compact_retained_completion_chain_replans_current_cases_only(self):
        from execution_workbench_round import preview
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        rootpin=ch["recovery_checkpoint_fingerprint"]
        opts=next_options(review,all_cases=True)
        # The original explicit recovery selection omits fixture-0.
        nxt=r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,opts,**common,expected_recovery_checkpoint_fingerprint=rootpin)
        prior=ch;pin=rootpin;events=[];overlays={}
        for remaining in (3,2,1):
            self.assertEqual(nxt["retained_batch_count"],remaining)
            row=next(x for x in nxt["cases"] if x["preview"] and x["preview"].get("retained_review_plan",{}).get("batches"))
            cid=row["case_id"];batch=row["preview"]["retained_review_plan"]["batches"][0]
            selection=dict(case_id=cid,choices=opts,expected_next_fingerprint=nxt["recovery_next_fingerprint"],batch_fingerprint=batch["batch_fingerprint"])
            prepared=r.prepare_pipeline_recovery_retained_batch(b,c,v["journal"],prior,selection,**common,expected_prior_fingerprint=pin)
            notes=[dict(review_id=i["review_id"],quote="Synthetic operator terms.",classification="UNKNOWN",claim="Fixture",decision_effect="Keep unknown")
                for i in prepared["round"]["collection"]["review_items"]]
            done=r.complete_pipeline_recovery_retained_batch(b,c,v["journal"],prior,selection,notes,**common,
                expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=prepared["retained_batch_fingerprint"])
            new=r.append_pipeline_recovery_retained_completion(b,c,v["journal"],prior,selection,notes,**common,
                expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=prepared["retained_batch_fingerprint"],
                expected_retained_completion_fingerprint=done["retained_completion_fingerprint"])
            self.assertEqual(new["events"][:-1],events)
            self.assertEqual(new["base_prior"],ch)
            self.assertEqual(new["base_prior_fingerprint"],rootpin)
            self.assertEqual(new["events"][-1]["notes"],notes)
            self.assertNotIn("completed",new["events"][-1])
            self.assertEqual(new["events"][-1]["retained_completion_fingerprint"],done["retained_completion_fingerprint"])
            events=copy.deepcopy(new["events"])
            overlays[cid]=done["completed"]
            prior=new;pin=new["retained_chain_fingerprint"]
            restored=r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],new,**common,expected_chain_fingerprint=pin)
            self.assertEqual(restored["chain"],new)
            self.assertEqual({x["case_id"]:x["completed"] for x in restored["completed_cases"]},overlays)
            nxt=r.prepare_pipeline_recovery_retained_next(b,c,v["journal"],new,opts,**common,expected_chain_fingerprint=pin)
            self.assertEqual(nxt["retained_batch_count"],remaining-1)
            self.assertEqual(nxt["retained_chain_fingerprint"],pin)
            self.assertEqual(sum(len(x["pending_question_ids"]) for x in nxt["cases"]),20)
            self.assertEqual(nxt["held_case_count"],1)
            self.assertEqual(nxt["source_reads"],0)
            self.assertFalse(nxt["execution_authorized"])
            for nr in nxt["cases"]:
                case=nr["case_id"]
                if case in overlays:
                    d=overlays[case];opt=next(x for x in opts if x["case_id"]==case)
                    self.assertEqual(nr["preview"],preview(d["next_request"],d["waves"],opt["directives"],**opt["round_options"]))
                    self.assertEqual(nr["history_fingerprint"],r._fingerprint(d["waves"]))
                    self.assertTrue(nr["recovery_pending_is_historical"])
            with self.assertRaises(ValueError):
                r.prepare_pipeline_recovery_retained_batch(b,c,v["journal"],new,selection,**common,expected_prior_fingerprint=pin)
        self.assertEqual(prior["event_count"],3)
        self.assertEqual(prior["source_reads"],0)
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)
        forged=copy.deepcopy(prior);forged["events"][-1]["retained_completion_fingerprint"]="0"*64
        event=forged["events"][-1];event["event_fingerprint"]=r._fingerprint({k:w for k,w in event.items() if k!="event_fingerprint"})
        forged["retained_chain_fingerprint"]=r._fingerprint({k:w for k,w in forged.items() if k!="retained_chain_fingerprint"})
        with self.assertRaises(ValueError):
            r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],forged,**common,expected_chain_fingerprint=forged["retained_chain_fingerprint"])

    def test_delta_base_chain_and_capacity_exact(self):
        from unittest.mock import patch
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        item=next(x for x in review["intake"]["cases"] if x["result"]["source_review"]["unreviewed"])
        note=dict(review_id=item["result"]["source_review"]["unreviewed"][0]["review_id"],quote="Synthetic operator terms.",
            classification="UNKNOWN",claim="Fixture",decision_effect="Retain")
        rootpin=ch["recovery_checkpoint_fingerprint"]
        base=r.append_pipeline_recovery_review_delta(b,c,v["journal"],ch,
            [dict(case_id=item["case_id"],notes=[note],recheck_by=NEW_DEADLINE)],**common,
            expected_prior_fingerprint=rootpin,expected_current_review_fingerprint=review["recovery_review_fingerprint"])
        pin=base["review_delta_chain_fingerprint"]
        opts=next_options(review,all_cases=True)
        nxt=r.prepare_pipeline_recovery_delta_next(b,c,v["journal"],base,opts,**common,expected_chain_fingerprint=pin)
        row=next(x for x in nxt["cases"] if x["preview"] and x["preview"].get("retained_review_plan",{}).get("batches"))
        sel=dict(case_id=row["case_id"],choices=opts,expected_next_fingerprint=nxt["recovery_next_fingerprint"],
            batch_fingerprint=row["preview"]["retained_review_plan"]["batches"][0]["batch_fingerprint"])
        prepared=r.prepare_pipeline_recovery_retained_batch(b,c,v["journal"],base,sel,**common,expected_prior_fingerprint=pin)
        notes=[dict(note,review_id=x["review_id"]) for x in prepared["round"]["collection"]["review_items"]]
        done=r.complete_pipeline_recovery_retained_batch(b,c,v["journal"],base,sel,notes,**common,
            expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=prepared["retained_batch_fingerprint"])
        def append(notes_=notes,done_pin=done["retained_completion_fingerprint"]):
            return r.append_pipeline_recovery_retained_completion(b,c,v["journal"],base,sel,notes_,**common,
                expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=prepared["retained_batch_fingerprint"],
                expected_retained_completion_fingerprint=done_pin)
        with self.assertRaises(ValueError):append(done_pin="0"*64)
        with self.assertRaises(ValueError):append(notes_=[])
        chain=append()
        self.assertEqual(chain["base_prior"],base)
        self.assertEqual(chain["review_delta_chain_fingerprint"],pin)
        self.assertEqual(chain["root_checkpoint_fingerprint"],rootpin)
        newpin=chain["retained_chain_fingerprint"]
        with patch.object(p,"MAX_RESUMES",1):
            next_=r.prepare_pipeline_recovery_retained_next(b,c,v["journal"],chain,opts,**common,expected_chain_fingerprint=newpin)
            self.assertEqual(next_["retained_chain_remaining_capacity"],0)
            self.assertFalse(next_["retained_append_allowed"])
            self.assertEqual(next_["retained_batch_count"],1)
            pending=next(x for x in next_["cases"] if x["preview"] and x["preview"].get("retained_review_plan",{}).get("batches"))
            s2=dict(case_id=pending["case_id"],choices=opts,expected_next_fingerprint=next_["recovery_next_fingerprint"],
                batch_fingerprint=pending["preview"]["retained_review_plan"]["batches"][0]["batch_fingerprint"])
            with self.assertRaises(ValueError):
                r.prepare_pipeline_recovery_retained_batch(b,c,v["journal"],chain,s2,**common,expected_prior_fingerprint=newpin)


class RecoveryLaterAssessment(unittest.TestCase):
    def test_expiry_reassesses_exact_current_waves_without_rewriting_history(self):
        from execution_workbench_round import preview
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        pin=ch["recovery_checkpoint_fingerprint"]
        choices=next_options(review,all_cases=True)
        original=r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,choices,**common,expected_recovery_checkpoint_fingerprint=pin)
        cid=next(x["case_id"] for x in original["cases"] if x["preview"] and x["preview"].get("retained_review_plan",{}).get("batches"))
        def one(view):return next(x for x in view["cases"] if x["case_id"]==cid)
        def change(at):return [dict(x,assessment_as_of=at) if x["case_id"]==cid else x for x in choices]
        def next_(opts):return r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,opts,**common,expected_recovery_checkpoint_fingerprint=pin)
        after=next_(change(NEW_DEADLINE))
        row=one(after)
        req=next(x["request"] for x in pl["source_cases"] if x["case_id"]==cid)
        waves=next(x["waves"] for x in review["cases"] if x["case_id"]==cid)
        current=dict(req,as_of=NEW_DEADLINE)
        self.assertEqual(row["preview"],preview(current,waves,[],**next(x["round_options"] for x in choices if x["case_id"]==cid)))
        self.assertEqual(row["previous_assessment_as_of"],req["as_of"])
        self.assertEqual(row["assessment_as_of"],NEW_DEADLINE)
        self.assertEqual(row["history_fingerprint"],one(original)["history_fingerprint"])
        self.assertTrue(all(x["status"]=="EXPIRED" for x in row["assessment_history"]))
        self.assertFalse(row["preview"].get("retained_review_plan",{}).get("batches"))
        self.assertEqual([x for x in after["cases"] if x["case_id"]!=cid],[x for x in original["cases"] if x["case_id"]!=cid])
        self.assertEqual(after["source_reads"],0)
        self.assertFalse(after["execution_authorized"])
        for invalid in (LATER,"2026-12-25T00:00:00Z","not-time",None):
            self.assertEqual(one(next_(change(invalid)))["status"],"RECOVERY_NEXT_ERROR")
        # Later, but before expiry: the exact native retained batch can be
        # completed and appended at this cutoff without extending any deadline.
        mid="2026-12-27T00:00:00Z";opts=change(mid);nxt=next_(opts)
        plan=one(nxt)["preview"]["retained_review_plan"]
        batch=plan["batches"][0]
        sel=dict(case_id=cid,choices=opts,expected_next_fingerprint=nxt["recovery_next_fingerprint"],batch_fingerprint=batch["batch_fingerprint"])
        prepared=r.prepare_pipeline_recovery_retained_batch(b,c,v["journal"],ch,sel,**common,expected_prior_fingerprint=pin)
        self.assertEqual(prepared["round"]["active_request"]["as_of"],mid)
        self.assertEqual(prepared["round"]["prior_waves"],waves)
        self.assertTrue(all(x["original_recheck_by"]==batch["recheck_by"] for x in prepared["round"]["collection"]["reused_pages"]))
        notes=[dict(review_id=i["review_id"],quote="Synthetic operator terms.",classification="UNKNOWN",claim="Fixture",decision_effect="Retain") for i in prepared["round"]["collection"]["review_items"]]
        done=r.complete_pipeline_recovery_retained_batch(b,c,v["journal"],ch,sel,notes,**common,expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=prepared["retained_batch_fingerprint"])
        chain=r.append_pipeline_recovery_retained_completion(b,c,v["journal"],ch,sel,notes,**common,expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=prepared["retained_batch_fingerprint"],expected_retained_completion_fingerprint=done["retained_completion_fingerprint"])
        cp=chain["retained_chain_fingerprint"]
        def follow(opts):return r.prepare_pipeline_recovery_retained_next(b,c,v["journal"],chain,opts,**common,expected_chain_fingerprint=cp)
        self.assertEqual(one(follow(change(LATER)))["status"],"RECOVERY_NEXT_ERROR")
        latest=one(follow(change(NEW_DEADLINE)))
        self.assertEqual(latest["previous_assessment_as_of"],mid)
        self.assertTrue(all(i["status"]=="EXPIRED" for i in latest["assessment_history"]))
        self.assertEqual(latest["history_fingerprint"],r._fingerprint(done["completed"]["waves"]))
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)


class RecoveryFreshCompletion(unittest.TestCase):
    def test_fresh_failure_retry_and_mixed_retained_chain(self):
        from execution_workbench_round import complete,preview
        from execution_workbench_sources import _page_digest
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        rootpin=ch["recovery_checkpoint_fingerprint"]
        opts=next_options(review,all_cases=True)
        view=r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,opts,**common,expected_recovery_checkpoint_fingerprint=rootpin)
        row=next(x for x in view["cases"] if x["preview"] and x["preview"].get("retained_review_plan",{}).get("batches"))
        cid=row["case_id"]
        # First preserve an already-available native retained completion.
        sel=dict(case_id=cid,choices=opts,expected_next_fingerprint=view["recovery_next_fingerprint"],
            batch_fingerprint=row["preview"]["retained_review_plan"]["batches"][0]["batch_fingerprint"])
        prepared=r.prepare_pipeline_recovery_retained_batch(b,c,v["journal"],ch,sel,**common,expected_prior_fingerprint=rootpin)
        notes=[dict(review_id=i["review_id"],quote="Synthetic operator terms.",classification="UNKNOWN",claim="Fixture",decision_effect="Keep unknown") for i in prepared["round"]["collection"]["review_items"]]
        done=r.complete_pipeline_recovery_retained_batch(b,c,v["journal"],ch,sel,notes,**common,expected_prior_fingerprint=rootpin,expected_retained_batch_fingerprint=prepared["retained_batch_fingerprint"])
        chain=r.append_pipeline_recovery_retained_completion(b,c,v["journal"],ch,sel,notes,**common,expected_prior_fingerprint=rootpin,expected_retained_batch_fingerprint=prepared["retained_batch_fingerprint"],expected_retained_completion_fingerprint=done["retained_completion_fingerprint"])
        prior_waves=done["completed"]["waves"]
        # The expired source must be explicitly recaptured rather than reusing its old reviewed body.
        dirs=prior_waves[-1]["directives"]
        base=chain;pin=chain["retained_chain_fingerprint"]
        for at,body,deadline in [(NEW_DEADLINE,None,"2026-12-30T00:00:00Z"),("2026-12-29T00:00:00Z",BODY,"2026-12-31T00:00:00Z")]:
            opts=[dict(x,directives=dirs,assessment_as_of=at) if x["case_id"]==cid else x for x in next_options(review,all_cases=True)]
            view=r.prepare_pipeline_recovery_retained_next(b,c,v["journal"],base,opts,**common,expected_chain_fingerprint=pin)
            row=next(x for x in view["cases"] if x["case_id"]==cid)
            self.assertTrue(row["preview"]["fresh_source_urls"])
            self.assertEqual(row["preview"]["active_request"]["as_of"],at)
            snapshots=[dict(url=u,text=body,text_sha256=_page_digest(body) if body else None,error=None if body else "fixture unavailable") for u in row["preview"]["fresh_source_urls"]]
            selected=dict(case_id=cid,choices=opts,expected_next_fingerprint=view["recovery_next_fingerprint"])
            def prepare(sn=snapshots,when=at):return r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],base,selected,sn,**common,expected_prior_fingerprint=pin,captured_at=when)
            fresh=prepare()
            self.assertEqual(fresh,prepare())
            manifest=dict(operation="recovery_fresh_batch",cases=c,expected_journal_fingerprint=v["journal_fingerprint"],
                prior=base,expected_prior_fingerprint=pin,selection=selected,snapshots=snapshots,captured_at=at)
            self.assertEqual(p.dispatch_pipeline(b,manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],fresh)
            self.assertEqual(fresh["round"]["prior_waves"],prior_waves)
            self.assertEqual(fresh["round"]["collection"]["captured_at"],at)
            self.assertEqual(fresh["source_reads"],0)
            self.assertFalse(fresh["execution_authorized"])
            bn=[dict(review_id=i["review_id"],quote="Synthetic operator terms.",classification="UNKNOWN",claim="Fixture",decision_effect="Keep unknown") for i in fresh["round"]["collection"]["review_items"]]
            native=complete(fresh["round"],bn,recheck_by=deadline)
            def append(bp=fresh["fresh_batch_fingerprint"]):
                return r.append_pipeline_recovery_fresh_completion(b,c,v["journal"],base,selected,snapshots,bn,**common,
                    expected_prior_fingerprint=pin,captured_at=at,expected_fresh_batch_fingerprint=bp,recheck_by=deadline)
            with self.assertRaises(ValueError):append("0"*64)
            new=append()
            append_manifest=dict(manifest,operation="recovery_fresh_append",expected_fresh_batch_fingerprint=fresh["fresh_batch_fingerprint"],
                notes=bn,recheck_by=deadline,separate_deadlines=False)
            self.assertEqual(p.dispatch_pipeline(b,append_manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],new)
            self.assertEqual(new["last_fresh_unavailable_count"],len(snapshots) if body is None else 0)
            self.assertEqual(new["events"][:-1],base["events"])
            self.assertEqual(new["events"][-1]["snapshots"],snapshots)
            self.assertEqual(new["events"][-1]["completion_fingerprint"],r._fingerprint(native))
            self.assertEqual(new["source_reads"],0)
            pin=new["retained_chain_fingerprint"];base=new
            restored=r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],new,**common,expected_chain_fingerprint=pin)
            self.assertEqual(restored["completed_cases"][0]["completed"],native)
            prior_waves=native["waves"]
            self.assertEqual(bool(native["waves"][-1]["collection"]["missing_reads"]),body is None)
        self.assertEqual(base["event_count"],3)
        forged=copy.deepcopy(base);event=forged["events"][-1];event["completion_fingerprint"]="0"*64
        event["event_fingerprint"]=r._fingerprint({k:w for k,w in event.items() if k!="event_fingerprint"})
        forged["retained_chain_fingerprint"]=r._fingerprint({k:w for k,w in forged.items() if k!="retained_chain_fingerprint"})
        with self.assertRaises(ValueError):r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],forged,**common,expected_chain_fingerprint=forged["retained_chain_fingerprint"])
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)


class RecoverySearchReceipt(unittest.TestCase):
    def test_exact_search_receipt_routes_fresh_snapshot_and_replays_without_transport(self):
        from unittest.mock import patch
        from datetime import datetime
        from execution_workbench_queries import search
        from test_execution_workbench_queries import Search
        from execution_workbench_sources import _page_digest
        b,c,v,pl,cap,rev,ch,kw=checkpoint_fixture()
        pin=ch["recovery_checkpoint_fingerprint"];opts=next_options(rev)
        choice=opts[0];cid=choice["case_id"];choice["round_options"]["max_queries"]=2;choice["assessment_as_of"]=NEW_DEADLINE
        def next_(options):return r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,options,**kw,expected_recovery_checkpoint_fingerprint=pin)
        def row(view):return next(x for x in view["cases"] if x["case_id"]==cid)
        before=next_(opts);pv=row(before)["preview"];self.assertEqual(pv["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
        sr=Search([dict(kind="web",url="https://caller.example/fixture")])
        with patch("execution_workbench_queries.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(NEW_DEADLINE.replace("Z","+00:00"))
            receipt=search(pv["active_request"],pv["query_plan"],reader=sr,capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT")
        options=copy.deepcopy(opts);options[0]["round_options"]["search_result"]=receipt
        with patch("execution_workbench_queries._search_checked_plan",side_effect=AssertionError("no search")):
            after=next_(options);fresh=row(after)["preview"]
            self.assertEqual(fresh["search_result_fingerprint"],receipt["search_fingerprint"])
            self.assertEqual(fresh["fresh_source_urls"],["https://caller.example/fixture"])
            sel=dict(case_id=cid,choices=options,expected_next_fingerprint=after["recovery_next_fingerprint"])
            sn=[dict(url=u,text=BODY,text_sha256=_page_digest(BODY),error=None) for u in fresh["fresh_source_urls"]]
            batch=r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],ch,sel,sn,**kw,expected_prior_fingerprint=pin,captured_at=NEW_DEADLINE)
            self.assertEqual(batch["round"]["search_result"],receipt)
            chain=r.append_pipeline_recovery_fresh_completion(b,c,v["journal"],ch,sel,sn,[],**kw,expected_prior_fingerprint=pin,
                captured_at=NEW_DEADLINE,expected_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"],recheck_by="2026-12-30T00:00:00Z")
            replayed=r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],chain,**kw,expected_chain_fingerprint=chain["retained_chain_fingerprint"])
            self.assertEqual(replayed["chain"],chain);self.assertEqual(chain["source_reads"],0);self.assertFalse(chain["execution_authorized"])
            for field,value in (("captured_at","2026-12-29T00:00:00Z"),("query_plan_fingerprint","0"*64)):
                bad=copy.deepcopy(options);sr=bad[0]["round_options"]["search_result"];sr[field]=value
                sr["search_fingerprint"]=r._fingerprint({k:v for k,v in sr.items() if k!="search_fingerprint"})
                self.assertEqual(row(next_(bad))["status"],"RECOVERY_NEXT_ERROR")


class RecoveryCachedAssociation(unittest.TestCase):
    def test_unique_active_cached_association_uses_no_new_snapshot_or_transport(self):
        from unittest.mock import patch
        from datetime import datetime
        from execution_workbench_round import start as native_start,complete
        from test_execution_workbench_sources import Reader as NativeReader
        b,c,v,pl,cap,review,ch,common=checkpoint_fixture()
        pin=ch["recovery_checkpoint_fingerprint"]
        rr=next(x for x in review["cases"] if x["waves"]);cid=rr["case_id"]
        req=next(x["request"] for x in pl["source_cases"] if x["case_id"]==cid)
        body=rr["waves"][-1]["collection"]["pages"][0];url=body["url"]
        task=next(x for x in rr["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
        options=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=2,anchors=[])
        dirs=[dict(task_id=task["task_id"],alternative=(task["alternatives"] or [None])[0],urls=[url])]
        choice=dict(case_id=cid,directives=dirs,round_options=options)
        view=r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,[choice],**common,expected_recovery_checkpoint_fingerprint=pin)
        pv=next(x["preview"] for x in view["cases"] if x["case_id"]==cid)
        self.assertEqual(pv["next_action"],"REVIEW_REUSED_SOURCE_ASSOCIATIONS")
        self.assertEqual(pv["fresh_source_urls"],[]);self.assertEqual(pv["reused_source_urls"],[url])
        sel=dict(case_id=cid,choices=[choice],expected_next_fingerprint=view["recovery_next_fingerprint"])
        def prepare(sn=[],at=req["as_of"]):
            return r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],ch,sel,sn,**common,expected_prior_fingerprint=pin,captured_at=at)
        with patch("execution_workbench_round._collect_packet",side_effect=AssertionError("no reader")),patch("execution_workbench_cache._collect_packet",side_effect=AssertionError("no reader")):
            batch=prepare()
            self.assertEqual(batch["source_batch_kind"],"REUSED_ASSOCIATIONS_ONLY")
            self.assertTrue(batch["capture_is_local_projection"])
            self.assertEqual(batch["snapshot_count"],0);self.assertEqual(batch["source_reads"],0)
            self.assertEqual(batch["round"]["collection"]["pages"],[body])
            self.assertEqual(batch["round"]["collection"]["metrics"]["reader_calls"],0)
            with self.assertRaises(ValueError):prepare([dict(url=url,text=BODY,text_sha256=body["text_sha256"],error=None)])
            with self.assertRaisesRegex(ValueError,"projection time"):prepare(at="2026-12-26T14:00:00Z")
        with patch("execution_workbench_sources.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(req["as_of"].replace("Z","+00:00"))
            reader=NativeReader({})
            manual=native_start(req,rr["waves"],dirs,**options,source_reader=reader,source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
        self.assertEqual(reader.reads,[]);self.assertEqual(batch["round"],manual)
        from execution_workbench_cli import dispatch
        env=dict(operation="import_exact_round_snapshots",request=req,waves=rr["waves"],directives=dirs,options=options,
            search_result=None,expected_preview_fingerprint=pv["preview_fingerprint"],captured_at=req["as_of"],snapshots=[])
        self.assertEqual(dispatch(env),manual)
        manifest=dict(operation="recovery_fresh_batch",cases=c,expected_journal_fingerprint=v["journal_fingerprint"],
            prior=ch,expected_prior_fingerprint=pin,selection=sel,snapshots=[],captured_at=req["as_of"])
        self.assertEqual(p.dispatch_pipeline(b,manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],batch)
        original=batch["round"]["collection"]["reused_pages"][0]
        self.assertEqual(original["original_captured_at"],rr["waves"][-1]["collection"]["captured_at"])
        deadline=original["original_recheck_by"]
        notes=[dict(review_id=i["review_id"],quote="Synthetic operator terms.",classification="UNKNOWN",claim="Fixture",decision_effect="Retain unresolved") for i in manual["collection"]["review_items"]]
        def append(ns=notes,until=deadline):
            return r.append_pipeline_recovery_fresh_completion(b,c,v["journal"],ch,sel,[],ns,**common,expected_prior_fingerprint=pin,
                captured_at=req["as_of"],expected_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"],recheck_by=until)
        with self.assertRaisesRegex(ValueError,"nonempty"):append([])
        with self.assertRaises(ValueError):append(until="2027-01-02T00:00:00Z")
        chain=append()
        manifest.update(operation="recovery_fresh_append",expected_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"],
            notes=notes,recheck_by=deadline,separate_deadlines=False)
        self.assertEqual(p.dispatch_pipeline(b,manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],chain)
        self.assertEqual(chain["events"][0]["event_kind"],"REUSED_ASSOCIATION_COMPLETION")
        self.assertEqual(chain["reused_association_event_count"],1)
        self.assertNotIn("fresh_event_count",chain)
        restored=r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],chain,**common,expected_chain_fingerprint=chain["retained_chain_fingerprint"])
        self.assertEqual(restored["completed_cases"][0]["completed"],complete(manual,notes,recheck_by=deadline))
        self.assertEqual(restored["completed_cases"][0]["completed"]["waves"][:-1],rr["waves"])
        self.assertEqual(restored["chain"],chain)
        self.assertFalse(chain["execution_authorized"])
        forged=copy.deepcopy(chain);event=forged["events"][0];event["event_kind"]="FRESH_SNAPSHOT_COMPLETION"
        event["event_fingerprint"]=r._fingerprint({k:w for k,w in event.items() if k!="event_fingerprint"})
        forged["retained_chain_fingerprint"]=r._fingerprint({k:w for k,w in forged.items() if k!="retained_chain_fingerprint"})
        with self.assertRaises(ValueError):r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],forged,**common,expected_chain_fingerprint=forged["retained_chain_fingerprint"])
        self.assertEqual(p.inspect_research_pipeline(b,c,v["journal"],**common),v)


class RecoveryActionWorksheet(unittest.TestCase):
    def test_lossless_tasks_exact_actions_and_physical_group_identity(self):
        from execution_workbench_sources import _page_digest
        b,c,v,pl,cap,review,ch,kw=checkpoint_fixture()
        pin=ch["recovery_checkpoint_fingerprint"]
        opts=next_options(review,all_cases=True)
        for row in opts:
            rr=next(x for x in review["cases"] if x["case_id"]==row["case_id"])
            if rr["waves"]:
                task=next(t for t in rr["merged"]["workbench"]["next_tasks"] if t["lever"]=="buyer")
                row.update(assessment_as_of=NEW_DEADLINE,directives=[dict(task_id=task["task_id"],
                    alternative=(task["alternatives"] or [None])[0],urls=["https://shared.example/fixture"])])
        def sheet(choices=opts,prior=ch,priorpin=pin):
            return r.prepare_pipeline_recovery_action_worksheet(b,c,v["journal"],prior,choices,**kw,expected_prior_fingerprint=priorpin)
        q=sheet()
        base=r.prepare_pipeline_recovery_next(b,c,v["journal"],ch,opts,**kw,expected_recovery_checkpoint_fingerprint=pin)
        self.assertEqual(q["recovery_next_fingerprint"],base["recovery_next_fingerprint"])
        self.assertEqual(q["native_task_count"],sum(len(x["preview"]["task_worksheet"]) for x in base["cases"] if x["preview"]))
        for a,z in zip(q["cases"],base["cases"]):
            self.assertEqual({k:w for k,w in a.items() if k!="native"},{k:w for k,w in z.items() if k!="preview"})
            if z["preview"] is None:
                self.assertIsNone(a["native"]);continue
            n=a["native"];tasks=copy.deepcopy(n["task_worksheet"])
            for t in tasks:
                if t.pop("question_uses_scope_suffix",False):t["question"]+=n["question_scope_suffix"]
            self.assertEqual(tasks,z["preview"]["task_worksheet"])
            self.assertEqual(n["unresolved"],z["preview"]["unresolved"])
            self.assertEqual(n["directives"],z["preview"]["directives"])
            self.assertEqual(n["preview_fingerprint"],z["preview"]["preview_fingerprint"])
            self.assertEqual([x["batch"] for x in n["actions"] if "batch" in x],z["preview"].get("retained_review_plan",{}).get("batches",[]))
        self.assertEqual(q["eligible_fresh_capture_group_count"],1)
        self.assertEqual(q["avoided_duplicate_capture_requests"],2)
        g=q["fresh_capture_groups"][0];self.assertEqual(len(g["consumers"]),3)
        self.assertEqual(len({x["associations"][0]["task_id"] for x in g["consumers"]}),3)
        first=next(x for x in q["cases"] if x["native"])
        action=next(a for a in first["native"]["actions"] if a["kind"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS")
        selection=dict(action["selection"],choices=q["choices"])
        snapshots=[dict(url=g["url"],text=None,text_sha256=None,error="Fixture unavailable")]
        batch=r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],ch,selection,snapshots,**kw,
            expected_prior_fingerprint=pin,captured_at=NEW_DEADLINE)
        chain=r.append_pipeline_recovery_fresh_completion(b,c,v["journal"],ch,selection,snapshots,[],**kw,
            expected_prior_fingerprint=pin,captured_at=NEW_DEADLINE,expected_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"],
            recheck_by="2026-12-30T00:00:00Z")
        retry=copy.deepcopy(opts);next(x for x in retry if x["case_id"]==first["case_id"]).pop("assessment_as_of")
        y=sheet(retry,chain,chain["retained_chain_fingerprint"])
        group=y["fresh_capture_groups"][0];self.assertEqual(group["eligible_consumer_count"],2)
        held=next(x for x in y["cases"] if x["case_id"]==first["case_id"])
        a=next(x for x in held["native"]["actions"] if x["kind"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS")
        self.assertEqual(a["status"],"ADVANCE_ASSESSMENT_REQUIRED");self.assertFalse(a["append_allowed"])
        self.assertEqual(a["capture_after_exclusive_by_url"],{g["url"]:NEW_DEADLINE})
        with self.assertRaisesRegex(ValueError,"postdate"):
            r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],chain,dict(a["selection"],choices=y["choices"]),snapshots,**kw,
                expected_prior_fingerprint=chain["retained_chain_fingerprint"],captured_at=NEW_DEADLINE)
        retry[-1]["assessment_as_of"]="2026-12-29T00:00:00Z"
        split=sheet(retry,chain,chain["retained_chain_fingerprint"])
        self.assertEqual(split["eligible_fresh_capture_group_count"],2)
        self.assertEqual(split["avoided_duplicate_capture_requests"],0)
        from unittest.mock import patch
        search_choices=copy.deepcopy(retry)
        search_choice=search_choices[-1];search_choice["directives"]=[];search_choice["round_options"]["max_queries"]=2
        with patch("execution_research_pipeline.MAX_RESUMES",1):
            exhausted=sheet(search_choices,chain,chain["retained_chain_fingerprint"])
            search_case=next(x["native"] for x in exhausted["cases"] if x["case_id"]==search_choice["case_id"])
            sa=next(x for x in search_case["actions"] if x["kind"]=="IMPORT_EXACT_SEARCH_RESULT")
            self.assertEqual(sa["status"],"CHAIN_CAPACITY_EXHAUSTED");self.assertFalse(sa["append_allowed"])

        self.assertFalse(q["execution_authorized"]);self.assertEqual(q["source_reads"],0)
        manifest=dict(operation="recovery_action_worksheet",cases=c,expected_journal_fingerprint=v["journal_fingerprint"],
            prior=ch,expected_prior_fingerprint=pin,choices=opts)
        self.assertEqual(p.dispatch_pipeline(b,manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],q)

    def test_search_and_cache_only_worksheet_routes_preserve_explicit_choices(self):
        b,c,v,pl,cap,review,ch,kw=checkpoint_fixture()
        pin=ch["recovery_checkpoint_fingerprint"];opts=next_options(review)
        rr=next(x for x in review["cases"] if x["case_id"]==opts[0]["case_id"])
        task=next(x for x in rr["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
        url=rr["waves"][-1]["collection"]["pages"][0]["url"]
        opts[0]["directives"]=[dict(task_id=task["task_id"],alternative=(task["alternatives"] or [None])[0],urls=[url])]
        opts[1]["round_options"]["max_queries"]=2;opts[1]["assessment_as_of"]=NEW_DEADLINE
        q=r.prepare_pipeline_recovery_action_worksheet(b,c,v["journal"],ch,opts,**kw,expected_prior_fingerprint=pin)
        cache=next(x["native"] for x in q["cases"] if x["case_id"]==opts[0]["case_id"])
        a=next(a for a in cache["actions"] if a["kind"]=="REVIEW_REUSED_SOURCE_ASSOCIATIONS")
        self.assertEqual(a["exact_snapshot_urls"],[]);self.assertEqual(a["captured_at_exact"],cache["as_of"])
        batch=r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],ch,dict(a["selection"],choices=q["choices"]),[],**kw,
            expected_prior_fingerprint=pin,captured_at=a["captured_at_exact"])
        self.assertEqual(batch["source_batch_kind"],"REUSED_ASSOCIATIONS_ONLY")
        sr=next(x["native"] for x in q["cases"] if x["case_id"]==opts[1]["case_id"])
        self.assertEqual(sr["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
        self.assertEqual(len(sr["query_plan"]["queries"]),2)
        self.assertEqual(q["eligible_fresh_capture_group_count"],0)


class RecoveryGroupedFreshBatch(unittest.TestCase):
    def test_shared_capture_fanout_native_parity_and_sequential_repin(self):
        from execution_workbench_sources import _page_digest
        b,c,v,pl,cap,rev,prior,kw=checkpoint_fixture()
        pin=prior["recovery_checkpoint_fingerprint"];opts=next_options(rev)
        for choice in opts:
            rr=next(x for x in rev["cases"] if x["case_id"]==choice["case_id"])
            t=next(x for x in rr["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
            choice.update(assessment_as_of=NEW_DEADLINE,directives=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=["https://shared.example/fixture"])])
        for i,cid in enumerate([x["case_id"] for x in opts[:2]]):
            w=r.prepare_pipeline_recovery_action_worksheet(b,c,v["journal"],prior,opts,**kw,expected_prior_fingerprint=pin)
            group=w["fresh_capture_groups"][0]
            if i==0:shots=[dict(group_id=group["group_id"],captured_at=NEW_DEADLINE,text=BODY,text_sha256=_page_digest(BODY),error=None)]
            else:self.assertEqual(group["group_id"],shots[0]["group_id"])
            sel=dict(case_id=cid,choices=opts,expected_next_fingerprint=w["recovery_next_fingerprint"])
            wp=w["action_worksheet_fingerprint"]
            def prep(s=shots,fp=wp):return r.prepare_pipeline_recovery_grouped_fresh_batch(b,c,v["journal"],prior,sel,s,**kw,
                expected_prior_fingerprint=pin,expected_action_worksheet_fingerprint=fp)
            if i:
                changed="Synthetic different body at the same physical instant"
                for bad in ([dict(shots[0],text=changed,text_sha256=_page_digest(changed))],
                            [dict(shots[0],text=None,text_sha256=None,error="Different availability")]):
                    with self.assertRaisesRegex(ValueError,"conflicting retained physical group observation"):
                        prep(bad)
            from unittest.mock import patch
            with patch.object(r,"_fresh_prior",wraps=r._fresh_prior) as restore,patch.object(r,"_native_next_from_replay",wraps=r._native_next_from_replay) as preview_calls:
                out=prep()
            self.assertEqual(restore.call_count,1)
            self.assertEqual(preview_calls.call_count,i+1) # replay of i prior events, then one current view
            payload=out["append_payload"]
            self.assertEqual(out["native_fresh_batch"],r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],prior,sel,payload["snapshots"],
                **kw,expected_prior_fingerprint=pin,captured_at=payload["captured_at"]))
            self.assertEqual(payload["captured_at"],NEW_DEADLINE);self.assertEqual(out["source_reads"],0)
            for bad in ([dict(shots[0],text_sha256="0"*64)],[dict(shots[0],captured_at="2026-12-29T00:00:00Z")],
                        [dict(shots[0],group_id="0"*64)],shots+shots,[]):
                with self.assertRaises(ValueError):prep(bad)
            with self.assertRaises(ValueError):prep(fp="0"*64)
            manifest=dict(operation="recovery_grouped_fresh_batch",cases=c,expected_journal_fingerprint=v["journal_fingerprint"],
                prior=prior,expected_prior_fingerprint=pin,selection=sel,group_snapshots=shots,expected_action_worksheet_fingerprint=wp)
            self.assertEqual(p.dispatch_pipeline(b,manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],out)
            notes=[dict(review_id=x["review_id"],quote=BODY,classification="UNKNOWN",claim="Fixture",decision_effect="Remain unknown")
                for x in out["native_fresh_batch"]["round"]["collection"]["review_items"]]
            prior=r.append_pipeline_recovery_fresh_completion(b,c,v["journal"],prior,notes=notes,**payload,**kw,
                expected_prior_fingerprint=pin,recheck_by="2026-12-30T00:00:00Z")
            pin=prior["retained_chain_fingerprint"]
            opts=[dict(x,directives=[]) if x["case_id"]==cid else x for x in opts]
            next(x for x in opts if x["case_id"]==cid).pop("assessment_as_of")
        self.assertEqual(prior["fresh_event_count"],2);self.assertEqual(prior["source_reads"],0)

    def test_distinct_selected_capture_times_refused_without_restamping(self):
        from execution_workbench_sources import _page_digest
        b,c,v,pl,cap,rev,prior,kw=checkpoint_fixture()
        pin=prior["recovery_checkpoint_fingerprint"];opts=next_options(rev)
        rr=next(x for x in rev["cases"] if x["case_id"]==opts[0]["case_id"])
        t=next(x for x in rr["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
        opts[0].update(assessment_as_of=NEW_DEADLINE,directives=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],
            urls=["https://heldout.example/a","https://heldout.example/b"])])
        w=r.prepare_pipeline_recovery_action_worksheet(b,c,v["journal"],prior,opts,**kw,expected_prior_fingerprint=pin)
        sel=dict(case_id=opts[0]["case_id"],choices=opts,expected_next_fingerprint=w["recovery_next_fingerprint"])
        shots=[dict(group_id=g["group_id"],captured_at=at,text=BODY,text_sha256=_page_digest(BODY),error=None)
            for g,at in zip(w["fresh_capture_groups"],[NEW_DEADLINE,"2026-12-28T15:00:00Z"],strict=True)]
        with self.assertRaisesRegex(ValueError,"one asserted capture timestamp"):
            r.prepare_pipeline_recovery_grouped_fresh_batch(b,c,v["journal"],prior,sel,shots,**kw,
                expected_prior_fingerprint=pin,expected_action_worksheet_fingerprint=w["action_worksheet_fingerprint"])

    def test_grouped_delta_base_and_mixed_chain_one_restore_exact(self):
        from unittest.mock import patch
        from execution_workbench_sources import _page_digest
        b,c,v,pl,cap,review,ch,kw=checkpoint_fixture()
        item=next(x for x in review["intake"]["cases"] if x["result"]["source_review"]["unreviewed"])
        note=dict(review_id=item["result"]["source_review"]["unreviewed"][0]["review_id"],quote="Synthetic operator terms.",
            classification="UNKNOWN",claim="Fixture",decision_effect="Retain")
        prior=r.append_pipeline_recovery_review_delta(b,c,v["journal"],ch,
            [dict(case_id=item["case_id"],notes=[note],recheck_by=NEW_DEADLINE)],**kw,
            expected_prior_fingerprint=ch["recovery_checkpoint_fingerprint"],expected_current_review_fingerprint=review["recovery_review_fingerprint"])
        pin=prior["review_delta_chain_fingerprint"]
        current=r.replay_pipeline_recovery_review_deltas(b,c,v["journal"],prior,**kw,expected_chain_fingerprint=pin)["review"]
        opts=next_options(current,all_cases=True)
        for choice in opts:
            rr=next(x for x in current["cases"] if x["case_id"]==choice["case_id"])
            if rr["status"]!="PROVISIONAL_RECOVERY_CONTEXT":continue
            t=next(x for x in rr["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
            choice.update(assessment_as_of=NEW_DEADLINE,directives=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=["https://delta.example/shared"])])
        eligible=[x["case_id"] for x in opts if x["directives"]]
        self.assertGreaterEqual(len(eligible),2)
        for i,cid in enumerate(eligible[:2]):
            w=r.prepare_pipeline_recovery_action_worksheet(b,c,v["journal"],prior,opts,**kw,expected_prior_fingerprint=pin)
            g=w["fresh_capture_groups"][0]
            shots=[dict(group_id=g["group_id"],captured_at=NEW_DEADLINE,text=None,text_sha256=None,error="Synthetic unavailable")]
            sel=dict(case_id=cid,choices=opts,expected_next_fingerprint=w["recovery_next_fingerprint"])
            def prep(selection=sel,wp=w["action_worksheet_fingerprint"]):
                return r.prepare_pipeline_recovery_grouped_fresh_batch(b,c,v["journal"],prior,selection,shots,**kw,
                    expected_prior_fingerprint=pin,expected_action_worksheet_fingerprint=wp)
            with patch.object(r,"_fresh_prior",wraps=r._fresh_prior) as restore,patch.object(r,"_native_next_from_replay",wraps=r._native_next_from_replay) as preview_calls:
                got=prep()
            self.assertEqual(restore.call_count,1);self.assertEqual(preview_calls.call_count,i+1)
            payload=got["append_payload"]
            baseline=r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],prior,sel,payload["snapshots"],**kw,
                expected_prior_fingerprint=pin,captured_at=NEW_DEADLINE)
            self.assertEqual(got["native_fresh_batch"],baseline)
            self.assertEqual(baseline["fresh_unavailable_count"],1)
            self.assertFalse(got["execution_authorized"]);self.assertEqual(got["source_reads"],0)
            with self.assertRaisesRegex(ValueError,"exact current"):
                prep(selection=dict(sel,expected_next_fingerprint="0"*64))
            with self.assertRaisesRegex(ValueError,"exact current"):
                prep(wp="0"*64)
            prior=r.append_pipeline_recovery_fresh_completion(b,c,v["journal"],prior,notes=[],**payload,**kw,
                expected_prior_fingerprint=pin,recheck_by="2026-12-30T00:00:00Z")
            pin=prior["retained_chain_fingerprint"]
            choice=next(x for x in opts if x["case_id"]==cid);choice.update(directives=[]);choice.pop("assessment_as_of")
        self.assertEqual(prior["event_count"],2);self.assertEqual(prior["fresh_unavailable_observation_count"],2)


class RecoveryCompatibleCaptureWindows(unittest.TestCase):
    def test_exact_overlap_fanout_retry_split_and_conflict_identity(self):
        from execution_workbench_sources import _page_digest
        b,c,v,pl,cap,review,prior,kw=checkpoint_fixture()
        pin=prior["recovery_checkpoint_fingerprint"];opts=next_options(review,all_cases=True)
        early=NEW_DEADLINE;late="2026-12-29T00:00:00Z";until="2026-12-30T00:00:00Z"
        shared="https://compatible.example/shared";extra="https://compatible.example/other"
        eligible=[o for o in opts if next(x for x in review["cases"] if x["case_id"]==o["case_id"])["status"]=="PROVISIONAL_RECOVERY_CONTEXT"]
        first,second,third=eligible
        for i,o in enumerate(eligible):
            rr=next(x for x in review["cases"] if x["case_id"]==o["case_id"])
            t=next(x for x in rr["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
            o.update(assessment_as_of=late if i==1 else early,
                directives=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=[shared,extra] if i==0 else [shared])])
        def plan(choices=opts):
            return r.prepare_pipeline_recovery_capture_windows(b,c,v["journal"],prior,choices,**kw,expected_prior_fingerprint=pin)
        def worksheet(choices=opts):
            return r.prepare_pipeline_recovery_action_worksheet(b,c,v["journal"],prior,choices,**kw,expected_prior_fingerprint=pin)
        def selected(w,cid,choices=opts):
            block=next(wi for wi in w["windows"] if cid in {a["case_id"] for a in wi["case_assignments"]})
            return dict(case_id=cid,choices=choices,expected_next_fingerprint=w["recovery_next_fingerprint"],window_fingerprint=block["window_fingerprint"])
        def prep(w,sel,shots,fp=None):
            return r.prepare_pipeline_recovery_window_fresh_batch(b,c,v["journal"],prior,sel,shots,**kw,
                expected_prior_fingerprint=pin,expected_capture_window_plan_fingerprint=fp or w["capture_window_plan_fingerprint"])
        w=plan();self.assertEqual((w["exact_capture_group_count"],w["projected_capture_slot_count"],w["projected_avoided_capture_slots"]),(3,2,1))
        self.assertEqual(len(w["windows"]),1);block=w["windows"][0]
        self.assertEqual(block["capture_at_most"],early);self.assertIsNone(block["capture_after_exclusive"])
        self.assertEqual(len(block["case_assignments"]),3);self.assertFalse(w["execution_authorized"])
        self.assertEqual({x["case_id"]:x["pending_question_ids"] for x in w["unplanned_cases"]+block["case_assignments"]},
            {x["case_id"]:x["pending_question_ids"] for x in review["cases"]})
        self.assertEqual(w["unplanned_cases"][0]["status"],"RECOVERY_NEXT_HELD")
        self.assertIn("not yet available",w["unplanned_cases"][0]["error"])
        ws=worksheet();self.assertEqual(w["action_worksheet_fingerprint"],ws["action_worksheet_fingerprint"])
        for a in block["case_assignments"]:
            n=next(x["native"] for x in ws["cases"] if x["case_id"]==a["case_id"])
            self.assertEqual(a["residual_actions"],[dict(kind=x["kind"],status=x["status"],append_allowed=x["append_allowed"],
                **({"batch_fingerprint":x["selection"]["batch_fingerprint"]} if "batch_fingerprint" in x.get("selection",{}) else {}))
                for x in n["actions"] if x["kind"]!="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS"])
        # Existing assessment permits a fresh action and retained review
        # simultaneously: the plan must not conceal the residual action.
        residual_choices=copy.deepcopy(opts)
        for x in residual_choices:
            if x["case_id"]==first["case_id"]:x.pop("assessment_as_of")
        residual=plan(residual_choices)
        a=next(a for wi in residual["windows"] for a in wi["case_assignments"] if a["case_id"]==first["case_id"])
        self.assertTrue(any(x["kind"]=="START_EXACT_RETAINED_REVIEW_ROUND" for x in a["residual_actions"]))
        self.assertEqual({g for sl in block["source_slots"] for g in sl["exact_group_ids"]},{g["group_id"] for g in ws["fresh_capture_groups"]})
        manifest=dict(operation="recovery_capture_windows",cases=c,expected_journal_fingerprint=v["journal_fingerprint"],
            prior=prior,expected_prior_fingerprint=pin,choices=opts)
        self.assertEqual(p.dispatch_pipeline(b,manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],w)
        shots=[dict(origin=block["origin"],url=shared,captured_at=early,text=BODY,text_sha256=_page_digest(BODY),error=None),
            dict(origin=block["origin"],url=extra,captured_at=early,text=None,text_sha256=None,error="Synthetic unavailable")]
        sel=selected(w,first["case_id"])
        for bad in ([shots[0]],shots+[shots[0]],[dict(shots[0],origin="WRONG"),shots[1]],
                [dict(shots[0],captured_at=late),shots[1]],[dict(shots[0],captured_at="2026-12-28T15:00:00Z"),shots[1]],
                [dict(shots[0],text_sha256="0"*64),shots[1]]):
            with self.assertRaises(ValueError):prep(w,sel,bad)
        with self.assertRaisesRegex(ValueError,"exact current"):prep(w,sel,shots,fp="0"*64)
        with self.assertRaisesRegex(ValueError,"exact current"):prep(w,dict(sel,expected_next_fingerprint="0"*64),shots)
        with self.assertRaisesRegex(ValueError,"exact selected eligible"):prep(w,dict(sel,window_fingerprint="0"*64),shots)
        # Same supplied physical identity at different cutoff groups may not
        # contain two different body/availability assertions in one invocation.
        native_sel={k:sel[k] for k in ("case_id","choices","expected_next_fingerprint")}
        original_groups=next(x["exact_group_ids"] for x in block["source_slots"] if x["url"]==shared)
        different="Synthetic inconsistent body"
        group_shots=[dict(group_id=gid,captured_at=early,text=body,text_sha256=_page_digest(body),error=None)
            for gid,body in zip(original_groups,[BODY,different],strict=True)]
        with self.assertRaisesRegex(ValueError,"conflicting supplied physical group observation"):
            r.prepare_pipeline_recovery_grouped_fresh_batch(b,c,v["journal"],prior,native_sel,group_shots,**kw,
                expected_prior_fingerprint=pin,expected_action_worksheet_fingerprint=ws["action_worksheet_fingerprint"])
        out=prep(w,sel,shots);payload=out["append_payload"]
        ordinary=r.prepare_pipeline_recovery_fresh_batch(b,c,v["journal"],prior,native_sel,payload["snapshots"],**kw,
            expected_prior_fingerprint=pin,captured_at=early)
        self.assertEqual(out["grouped_batch"]["native_fresh_batch"],ordinary);self.assertEqual(payload["captured_at"],early)
        man=dict(operation="recovery_window_fresh_batch",cases=c,expected_journal_fingerprint=v["journal_fingerprint"],
            prior=prior,expected_prior_fingerprint=pin,selection=sel,window_snapshots=shots,
            expected_capture_window_plan_fingerprint=w["capture_window_plan_fingerprint"])
        self.assertEqual(p.dispatch_pipeline(b,man,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],out)
        # CLI keeps the exact private artifact even when unresolved held or
        # unavailable inputs cause a nonzero status.
        import json,pathlib,stat,subprocess,sys,tempfile
        import execution_evidence as evidence
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ledger=d/"ledger.json";ledger.write_bytes(b)
            journal=d/"journal.json";journal.write_bytes(raw(v["journal"]))
            for i,(m,a) in enumerate(((manifest,w),(man,out))):
                cp=d/f"input{i}.json";cp.write_bytes(raw(m));op=d/f"receipt{i}.json"
                cmd=[sys.executable,str(pathlib.Path(evidence.__file__).resolve()),"--ledger",str(ledger),
                    "--ledger-sha256",sha(b),"--case",str(cp),"--case-sha256",sha(cp.read_bytes()),
                    "--as-of",v["journal"]["as_of"],"--workbench-pipeline","--pipeline-journal",str(journal),
                    "--pipeline-journal-sha256",sha(journal.read_bytes()),"--output",str(op)]
                proc=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(proc.returncode,1,proc.stderr)
                self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
                self.assertEqual(json.loads(op.read_bytes()),a)
                self.assertFalse(json.loads(proc.stdout)["execution_authorized"])
                reject=subprocess.run(cmd+["--pipeline-journal-only"],capture_output=True,text=True)
                self.assertEqual(reject.returncode,2,reject.stderr)
        notes=[dict(review_id=x["review_id"],quote=BODY,classification="UNKNOWN",claim="Synthetic disposition",decision_effect="Unknown")
            for x in ordinary["round"]["collection"]["review_items"]]
        prior=r.append_pipeline_recovery_fresh_completion(b,c,v["journal"],prior,notes=notes,**payload,**kw,
            expected_prior_fingerprint=pin,recheck_by=until)
        pin=prior["retained_chain_fingerprint"]
        # True retry at late cutoff of the failed extra URL must advance past
        # early time. The whole-case block cannot join the earlier peer.
        retry=copy.deepcopy(opts)
        rr=next(o for o in retry if o["case_id"]==first["case_id"]);rr["assessment_as_of"]=late
        split=plan(retry)
        self.assertEqual(len(split["windows"]),2)
        self.assertEqual(split["projected_capture_slot_count"],split["exact_capture_group_count"])
        retry_window=next(wi for wi in split["windows"] if first["case_id"] in {a["case_id"] for a in wi["case_assignments"]})
        self.assertEqual(retry_window["capture_after_exclusive"],early)
        with self.assertRaises(ValueError):
            prep(split,selected(split,first["case_id"],retry),shots)
        # Remove completed first case from fresh selection; the original
        # asserted shared body is suitable for the later cutoff's sibling.
        first.update(directives=[]);first.pop("assessment_as_of")
        w2=plan();sel2=selected(w2,second["case_id"])
        with self.assertRaisesRegex(ValueError,"exact current"):prep(w,sel,shots)
        for changed in (dict(shots[0],text=different,text_sha256=_page_digest(different)),
                dict(shots[0],text=None,text_sha256=None,error="Synthetic inconsistent availability")):
            with self.assertRaisesRegex(ValueError,"conflicting retained physical group observation"):
                prep(w2,sel2,[changed])
        out2=prep(w2,sel2,[shots[0]])
        self.assertEqual(out2["append_payload"]["captured_at"],early)
        self.assertEqual(out2["append_payload"]["snapshots"],[dict(url=shared,text=BODY,text_sha256=_page_digest(BODY),error=None)])
        self.assertEqual(out2["grouped_batch"]["native_fresh_batch"]["round"]["collection"]["as_of"],late)
        self.assertFalse(out2["execution_authorized"]);self.assertEqual(out2["source_reads"],0)
        batch2=out2["grouped_batch"]["native_fresh_batch"]
        notes2=[dict(review_id=x["review_id"],quote=BODY,classification="UNKNOWN",claim="Different scoped review",decision_effect="Unknown")
            for x in batch2["round"]["collection"]["review_items"]]
        self.assertTrue({x["review_id"] for x in notes}.isdisjoint({x["review_id"] for x in notes2}))
        prior=r.append_pipeline_recovery_fresh_completion(b,c,v["journal"],prior,notes=notes2,**out2["append_payload"],**kw,
            expected_prior_fingerprint=pin,recheck_by=until)
        replay=r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],prior,**kw,expected_chain_fingerprint=prior["retained_chain_fingerprint"])
        self.assertEqual(prior["event_count"],2)
        self.assertEqual(len(replay["completed_cases"]),2)

    def test_window_planning_never_merges_origins_or_loses_whole_case_coverage(self):
        # Directly test the deterministic internal partition with structurally
        # representative verified-worksheet rows. Public API above regenerates
        # all pins, groups and constraints rather than accepting this input.
        def make_group(gid,origin,upper,url,cids,lower=None):
            return dict(group_id=gid,origin=origin,as_of=upper,url=url,capture_at_most=upper,
                capture_after_exclusive=lower,eligible_consumer_count=len(cids),consumers=[dict(case_id=c,eligible=True) for c in cids])
        e="2026-12-28T00:00:00Z";l="2026-12-29T00:00:00Z";m="2026-12-28T12:00:00Z"
        groups=[make_group("a","FIXTURE",e,"u",["1"]),make_group("b","FIXTURE",e,"v",["1","2"]),
            make_group("c","FIXTURE",l,"v",["3"],m),make_group("d","FIXTURE",l,"u",["3"]),
            make_group("e","OTHER",e,"u",["4"])]
        rows=[dict(case_id=cid,pending_question_ids=["q"],native=dict(as_of=asof,preview_fingerprint=cid,
            fresh_source_urls=urls,next_action="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS",actions=[]))
            for cid,asof,urls in [("1",e,["u","v"]),("2",e,["v"]),("3",l,["u","v"]),("4",e,["u"])]]
        w=dict(fresh_capture_groups=groups,cases=rows,choices=[],prior_fingerprint="p",recovery_next_fingerprint="n",
            action_worksheet_fingerprint="w",journal_fingerprint="j",case_count=4,context_count=4,intake_error_count=0,
            missing_group_count=0,provisional_case_count=4,awaiting_review_count=0,held_case_count=0,next_error_count=0)
        z=r._compatible_capture_windows(w)
        self.assertEqual(len(z["windows"]),3);self.assertEqual(z["projected_capture_slot_count"],5)
        groups[2]["capture_after_exclusive"]=None
        z=r._compatible_capture_windows(w)
        self.assertEqual(len(z["windows"]),2);self.assertEqual(z["projected_capture_slot_count"],3)
        self.assertEqual(z["projected_avoided_capture_slots"],2)
        self.assertEqual({gid for wi in z["windows"] for sl in wi["source_slots"] for gid in sl["exact_group_ids"]},{"a","b","c","d","e"})


class RecoveryObservationCatalog(unittest.TestCase):
    @staticmethod
    def inputs():
        from execution_workbench_sources import _page_digest
        b,c,v,pl,cap,review,prior,kw=checkpoint_fixture()
        opts=next_options(review,all_cases=True)
        eligible=[o for o in opts if next(x for x in review["cases"] if x["case_id"]==o["case_id"])["status"]=="PROVISIONAL_RECOVERY_CONTEXT"]
        shared="https://catalog.example/shared";extra="https://catalog.example/extra";missing="https://catalog.example/missing"
        for i,o in enumerate(eligible):
            rr=next(x for x in review["cases"] if x["case_id"]==o["case_id"])
            t=next(x for x in rr["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
            o.update(assessment_as_of=NEW_DEADLINE if i==0 else "2026-12-29T00:00:00Z",
                directives=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=[shared,missing if i==1 else extra])])
        # The caller's explicit order is intentionally not worksheet order.
        sels=[dict(case_id=o["case_id"],captured_at=NEW_DEADLINE) for o in reversed(eligible)]
        obs=[dict(origin="FIXTURE",url=u,captured_at=NEW_DEADLINE,text=body,
            text_sha256=_page_digest(body) if body else None,error=None if body else "Synthetic unavailable")
            for u,body in [(shared,BODY),(extra,"Synthetic extra body."),(missing,None)]]
        return b,c,v,review,prior,kw,opts,sels,obs

    def test_catalog_native_exact_sequence_and_single_restore(self):
        from unittest.mock import patch
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs()
        pin=prior["recovery_checkpoint_fingerprint"];journal=v["journal"]
        def prep(o=obs,s=sels):
            return r.prepare_pipeline_recovery_catalog_batches(b,c,journal,prior,opts,s,o,**kw,expected_prior_fingerprint=pin)
        with patch.object(r,"_fresh_prior",wraps=r._fresh_prior) as restore,patch.object(r,"_native_next_from_replay",wraps=r._native_next_from_replay) as view:
            prepared=prep()
        self.assertEqual(restore.call_count,1);self.assertEqual(view.call_count,1)
        plan=prepared["catalog_plan"];plan_pin=plan["catalog_plan_fingerprint"]
        self.assertEqual(plan["distinct_observation_count"],3);self.assertEqual(plan["scoped_observation_reference_count"],6)
        self.assertEqual([x["case_id"] for x in plan["assignments"]],[x["case_id"] for x in sels])
        self.assertEqual({x["case_id"]:x["pending_question_ids"] for x in plan["case_actions"]},
            {x["case_id"]:x["pending_question_ids"] for x in review["cases"]})
        self.assertTrue(any(x["status"]=="RECOVERY_NEXT_HELD" for x in plan["case_actions"]))
        self.assertEqual(prepared["fresh_unavailable_count"],1);self.assertFalse(prepared["execution_authorized"])
        def notes(row):
            collection=row["round"]["collection"]
            return [dict(review_id=x["review_id"],quote=next(p["text"] for p in collection["pages"] if p["url"]==x["url"]),
                classification="UNKNOWN",claim="Synthetic exact scoped disposition",decision_effect="Remain unresolved")
                for x in collection["review_items"]]
        completions=[dict(case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],notes=notes(row),
            recheck_by="2026-12-30T00:00:00Z",separate_deadlines=False) for row in prepared["review_batches"]]
        all_ids=[n["review_id"] for x in completions for n in x["notes"]]
        self.assertEqual(len(all_ids),len(set(all_ids)))
        def append(co=completions,cp=plan,pp=plan_pin,prior_=prior,pin_=pin):
            return r.append_pipeline_recovery_catalog_completions(b,c,journal,prior_,cp,co,**kw,
                expected_prior_fingerprint=pin_,expected_catalog_plan_fingerprint=pp)
        with patch.object(r,"_fresh_prior",wraps=r._fresh_prior) as restore,patch.object(r,"_native_next_from_replay",wraps=r._native_next_from_replay) as view:
            out=append()
        self.assertEqual(restore.call_count,1);self.assertEqual(view.call_count,3)
        self.assertEqual(out["added_event_count"],3);self.assertEqual(out["fresh_unavailable_count"],1)
        self.assertFalse(out["execution_authorized"]);self.assertEqual(out["source_reads"],0)
        # Independent sequential competent native baseline, not reconstructed
        # from returned catalog events. Same caller order and active choices.
        native_prior=prior;native_pin=pin;choices=copy.deepcopy(opts)
        index={(x["origin"],x["url"],x["captured_at"]):x for x in obs}
        for selection,completion,initial in zip(sels,completions,prepared["review_batches"],strict=True):
            sheet=r.prepare_pipeline_recovery_action_worksheet(b,c,journal,native_prior,choices,**kw,expected_prior_fingerprint=native_pin)
            row=next(x["native"] for x in sheet["cases"] if x["case_id"]==selection["case_id"])
            snapshots=[{k:index[(row["origin"],u,selection["captured_at"])][k] for k in ("url","text","text_sha256","error")}
                for u in row["fresh_source_urls"]]
            sel=dict(case_id=selection["case_id"],choices=choices,expected_next_fingerprint=sheet["recovery_next_fingerprint"])
            batch=r.prepare_pipeline_recovery_fresh_batch(b,c,journal,native_prior,sel,snapshots,**kw,expected_prior_fingerprint=native_pin,
                captured_at=selection["captured_at"])
            self.assertEqual(batch["round"],initial["round"])
            native_prior=r.append_pipeline_recovery_fresh_completion(b,c,journal,native_prior,sel,snapshots,completion["notes"],**kw,
                expected_prior_fingerprint=native_pin,captured_at=selection["captured_at"],expected_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"],
                recheck_by=completion["recheck_by"],separate_deadlines=completion["separate_deadlines"])
            native_pin=native_prior["retained_chain_fingerprint"]
            choices=[x for x in choices if x["case_id"]!=selection["case_id"]]
        self.assertEqual(out["chain"],native_prior);self.assertEqual(out["remaining_choices"],choices)
        replay=r.replay_pipeline_recovery_retained_chain(b,c,journal,out["chain"],**kw,expected_chain_fingerprint=native_pin)
        self.assertEqual(len(replay["completed_cases"]),3)
        self.assertEqual([x["case_id"] for x in out["completed_rounds"]],[x["case_id"] for x in sels])
        with self.assertRaisesRegex(ValueError,"ordered case"):append(list(reversed(completions)))
        with self.assertRaisesRegex(ValueError,"every selected"):append(completions[:-1])
        with self.assertRaisesRegex(ValueError,"exact selected case collected round"):
            append([completions[0],dict(completions[1],expected_round_fingerprint=completions[0]["expected_round_fingerprint"]),completions[2]])
        with self.assertRaises(ValueError):
            append([completions[0],dict(completions[1],notes=completions[0]["notes"]),completions[2]])
        self.assertEqual(prior["recovery_checkpoint_fingerprint"],pin)
        with self.assertRaisesRegex(ValueError,"exact pinned current"):append(pp="0"*64)
        altered=copy.deepcopy(plan);altered["assignments"][0]["observation_ids"].reverse()
        altered["catalog_plan_fingerprint"]=r._fingerprint({k:v for k,v in altered.items() if k!="catalog_plan_fingerprint"})
        with self.assertRaisesRegex(ValueError,"catalog plan replay mismatch"):append(cp=altered,pp=altered["catalog_plan_fingerprint"])
        with self.assertRaisesRegex(ValueError,"exact pinned current"):append(prior_=native_prior,pin_=native_pin)
        for bad in (obs+obs[:1],obs+[dict(obs[0],captured_at=NEW_DEADLINE.replace("Z",".000Z"))],obs[:-1],
            obs+[dict(obs[0],url="https://catalog.example/unreferenced")],[dict(obs[0],text_sha256="0"*64),*obs[1:]],
            [dict(obs[0],origin="OTHER"),*obs[1:]]):
            with self.assertRaises(ValueError):prep(o=bad)
        with self.assertRaisesRegex(ValueError,"distinct explicit cases"):prep(s=[*sels,sels[0]])
        with self.assertRaises(ValueError):prep(s=[dict(sels[0],captured_at="2026-12-30T00:00:00Z"),*sels[1:]])
        # New public operations also return exactly their private local CLI artifact.
        base=dict(cases=c,expected_journal_fingerprint=v["journal_fingerprint"],prior=prior,expected_prior_fingerprint=pin)
        man=dict(base,operation="recovery_catalog_batches",choices=opts,selections=sels,observations=obs)
        man2=dict(base,operation="recovery_catalog_append",catalog_plan=plan,completions=completions,expected_catalog_plan_fingerprint=plan_pin)
        for manifest,artifact in ((man,prepared),(man2,out)):
            self.assertEqual(p.dispatch_pipeline(b,manifest,journal,expected_ledger_sha256=sha(b),as_of=journal["as_of"])["recovery_artifact"],artifact)
        import json,pathlib,stat,subprocess,sys,tempfile
        import execution_evidence as evidence
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ledger=d/"ledger.json";ledger.write_bytes(b)
            jf=d/"journal.json";jf.write_bytes(raw(journal))
            for i,(manifest,artifact) in enumerate(((man,prepared),(man2,out))):
                cp=d/f"input{i}.json";cp.write_bytes(raw(manifest));op=d/f"receipt{i}.json"
                cmd=[sys.executable,str(pathlib.Path(evidence.__file__).resolve()),"--ledger",str(ledger),
                    "--ledger-sha256",sha(b),"--case",str(cp),"--case-sha256",sha(cp.read_bytes()),"--as-of",journal["as_of"],
                    "--workbench-pipeline","--pipeline-journal",str(jf),"--pipeline-journal-sha256",sha(jf.read_bytes()),"--output",str(op)]
                proc=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(proc.returncode,1,proc.stderr);self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
                self.assertEqual(json.loads(op.read_bytes()),artifact);self.assertFalse(json.loads(proc.stdout)["execution_authorized"])
                bad=subprocess.run(cmd+["--pipeline-journal-only"],capture_output=True,text=True)
                self.assertEqual(bad.returncode,2,bad.stderr)

    def test_compact_catalog_review_exact_reconstruction_and_tamper(self):
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs()
        pin=prior["recovery_checkpoint_fingerprint"];journal=v["journal"]
        args=(b,c,journal,prior);pins=dict(kw,expected_prior_fingerprint=pin)
        full=r.prepare_pipeline_recovery_catalog_batches(*args,opts,sels,obs,**pins)
        compact=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins)
        def expand(x=compact,**overrides):
            return r.expand_pipeline_recovery_compact_catalog_review(*args,x,**dict(pins,expected_compact_catalog_review_fingerprint=x["compact_catalog_review_fingerprint"],**overrides))
        self.assertEqual(raw(expand()),raw(full));self.assertLess(len(raw(compact)),len(raw(full)))
        self.assertEqual(compact["catalog_plan"],full["catalog_plan"])
        for a,batch in zip(compact["review_batches"],full["review_batches"],strict=True):
            native=batch["round"];self.assertEqual(a["current_round_projection"],{k:v for k,v in native.items() if k!="prior_waves"})
            self.assertEqual(a["prior_waves_reference"],dict(wave_count=len(native["prior_waves"]),history_fingerprint=r._fingerprint(native["prior_waves"])))
            self.assertEqual(a["expected_round_fingerprint"],batch["expected_round_fingerprint"])
        for modify in (lambda x:x["review_batches"][0]["prior_waves_reference"].update(wave_count=0),
                       lambda x:x["review_batches"][0]["current_round_projection"].update(unresolved=[]),
                       lambda x:x["catalog_plan"]["assignments"].reverse(),
                       lambda x:x.update(full_catalog_review_batches_fingerprint="0"*64)):
            bad=copy.deepcopy(compact);modify(bad)
            with self.assertRaises(ValueError):expand(bad)
            bad["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in bad.items() if k!="compact_catalog_review_fingerprint"})
            with self.assertRaisesRegex(ValueError,"replay mismatch"):expand(bad)
        with self.assertRaises(ValueError):
            r.expand_pipeline_recovery_compact_catalog_review(*args,compact,**dict(pins,expected_compact_catalog_review_fingerprint="0"*64))
        base=dict(cases=c,expected_journal_fingerprint=v["journal_fingerprint"],prior=prior,expected_prior_fingerprint=pin)
        man=dict(base,operation="recovery_catalog_compact_review",choices=opts,selections=sels,observations=obs)
        man2=dict(base,operation="recovery_catalog_expand_review",compact_review=compact,expected_compact_catalog_review_fingerprint=compact["compact_catalog_review_fingerprint"])
        import json,pathlib,stat,subprocess,sys,tempfile
        import execution_evidence as evidence
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ledger=d/"ledger.json";ledger.write_bytes(b);jf=d/"journal.json";jf.write_bytes(raw(journal))
            for i,(manifest,artifact) in enumerate(((man,compact),(man2,full))):
                self.assertEqual(p.dispatch_pipeline(b,manifest,journal,expected_ledger_sha256=sha(b),as_of=journal["as_of"])["recovery_artifact"],artifact)
                cp=d/f"input{i}.json";cp.write_bytes(raw(manifest));op=d/f"output{i}.json"
                cmd=[sys.executable,str(pathlib.Path(evidence.__file__).resolve()),"--ledger",str(ledger),"--ledger-sha256",sha(b),"--case",str(cp),"--case-sha256",sha(cp.read_bytes()),"--as-of",journal["as_of"],"--workbench-pipeline","--pipeline-journal",str(jf),"--pipeline-journal-sha256",sha(jf.read_bytes()),"--output",str(op)]
                proc=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(proc.returncode,1,proc.stderr);self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
                self.assertEqual(json.loads(op.read_bytes()),artifact);self.assertFalse(json.loads(proc.stdout)["execution_authorized"])
                self.assertEqual(subprocess.run(cmd+["--pipeline-journal-only"],capture_output=True).returncode,2)

    def test_fresh_catalog_body_reference_exact_and_private(self):
        from execution_workbench_sources import _page_digest
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs()
        # One large shared body, one short body and an unavailable assertion.
        body="Explicit synthetic large source context. "*190
        obs[0]=dict(obs[0],text=body,text_sha256=_page_digest(body))
        pin=prior["recovery_checkpoint_fingerprint"];journal=v["journal"]
        args=(b,c,journal,prior);pins=dict(kw,expected_prior_fingerprint=pin)
        full=r.prepare_pipeline_recovery_catalog_batches(*args,opts,sels,obs,**pins)
        inline=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins)
        compact=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins,reference_fresh_bodies=True)
        compact_pin=compact["compact_catalog_review_fingerprint"]
        self.assertEqual(compact["current_body_reference_count"],3);self.assertLess(len(raw(compact)),len(raw(inline))-20000)
        self.assertEqual(compact["catalog_plan"],inline["catalog_plan"])
        self.assertEqual(compact["fresh_unavailable_count"],full["fresh_unavailable_count"])
        self.assertEqual(raw(r.expand_pipeline_recovery_compact_catalog_review(*args,compact,**pins,expected_compact_catalog_review_fingerprint=compact_pin)),raw(full))
        for projected,native in zip(compact["review_batches"],inline["review_batches"],strict=True):
            cid=projected["case_id"]
            materialized=r.materialize_catalog_review_current_case(compact,cid,expected_compact_catalog_review_fingerprint=compact_pin)
            self.assertEqual(materialized["current_round_projection"],native["current_round_projection"])
            self.assertFalse(materialized["execution_authorized"]);self.assertFalse(materialized["source_context_authenticated"])
            self.assertNotIn("prior_waves",materialized["current_round_projection"])
            page=next(p for p in projected["current_round_projection"]["collection"]["pages"] if p["url"]==obs[0]["url"])
            self.assertNotIn("text",page);self.assertEqual(page["text_reference"],dict(observation_index=0,observation_id=r._fingerprint(obs[0])))
            for short in (p for p in projected["current_round_projection"]["collection"]["pages"] if p["url"]==obs[1]["url"]):
                self.assertEqual(short["text"],obs[1]["text"]);self.assertNotIn("text_reference",short)
        def repin(x):
            x["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in x.items() if k!="compact_catalog_review_fingerprint"})
            return x["compact_catalog_review_fingerprint"]
        for update in (dict(observation_index=1,observation_id=r._fingerprint(obs[1])),
                       dict(observation_index=2,observation_id=r._fingerprint(obs[2])),
                       dict(observation_index=True),dict(observation_index=-1),dict(observation_id="0"*64)):
            bad=copy.deepcopy(compact);row=bad["review_batches"][0]
            page=next(p for p in row["current_round_projection"]["collection"]["pages"] if "text_reference" in p)
            page["text_reference"].update(update)
            badpin=repin(bad)
            with self.assertRaises(ValueError):r.materialize_catalog_review_current_case(bad,row["case_id"],expected_compact_catalog_review_fingerprint=badpin)
            with self.assertRaisesRegex(ValueError,"replay mismatch"):
                r.expand_pipeline_recovery_compact_catalog_review(*args,bad,**pins,expected_compact_catalog_review_fingerprint=badpin)
        # Rehashing the outer artifact (even plus its collection) must not
        # make a mismatched inline source body or old native review IDs valid.
        for rehash_collection in (False,True):
            bad=copy.deepcopy(compact);row=bad["review_batches"][0];collection=row["current_round_projection"]["collection"]
            page=next(p for p in collection["pages"] if "text_reference" not in p)
            page["text"]="Fabricated short inline content";page["text_sha256"]=_page_digest(page["text"])
            if rehash_collection:collection["collection_fingerprint"]=r._fingerprint({k:v for k,v in collection.items() if k!="collection_fingerprint"})
            badpin=repin(bad)
            with self.assertRaises(ValueError):r.materialize_catalog_review_current_case(bad,row["case_id"],expected_compact_catalog_review_fingerprint=badpin)
        with self.assertRaises(ValueError):r.materialize_catalog_review_current_case(compact,"fixture-0",expected_compact_catalog_review_fingerprint=compact_pin)
        with self.assertRaises(ValueError):r.materialize_catalog_review_current_case(compact,sels[0]["case_id"],expected_compact_catalog_review_fingerprint="0"*64)
        with self.assertRaises(ValueError):r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins,reference_fresh_bodies="yes")
        base=dict(cases=c,expected_journal_fingerprint=v["journal_fingerprint"],prior=prior,expected_prior_fingerprint=pin)
        man=dict(base,operation="recovery_catalog_reference_review",choices=opts,selections=sels,observations=obs)
        man2=dict(base,operation="recovery_catalog_expand_review",compact_review=compact,expected_compact_catalog_review_fingerprint=compact_pin)
        import json,pathlib,stat,subprocess,sys,tempfile
        import execution_evidence as evidence
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ledger=d/"ledger.json";ledger.write_bytes(b);jf=d/"journal.json";jf.write_bytes(raw(journal))
            for i,(manifest,artifact) in enumerate(((man,compact),(man2,full))):
                self.assertEqual(p.dispatch_pipeline(b,manifest,journal,expected_ledger_sha256=sha(b),as_of=journal["as_of"])["recovery_artifact"],artifact)
                cp=d/f"input{i}.json";cp.write_bytes(raw(manifest));op=d/f"output{i}.json"
                cmd=[sys.executable,str(pathlib.Path(evidence.__file__).resolve()),"--ledger",str(ledger),"--ledger-sha256",sha(b),"--case",str(cp),"--case-sha256",sha(cp.read_bytes()),"--as-of",journal["as_of"],"--workbench-pipeline","--pipeline-journal",str(jf),"--pipeline-journal-sha256",sha(jf.read_bytes()),"--output",str(op)]
                proc=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(proc.returncode,1,proc.stderr);self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
                self.assertEqual(json.loads(op.read_bytes()),artifact);self.assertFalse(json.loads(proc.stdout)["execution_authorized"])
                self.assertEqual(subprocess.run(cmd+["--pipeline-journal-only"],capture_output=True).returncode,2)

    def test_cached_same_body_and_url_is_not_replaced_by_sibling_fresh_assertion(self):
        from unittest.mock import patch
        from execution_workbench_sources import _page_digest
        body="Synthetic operator terms. Context only. "+"Long retained synthetic context. "*180
        with patch("test_execution_pipeline_recovery.BODY",body):
            b,c,v,pl,cap,review,prior,kw=checkpoint_fixture()
        opts=next_options(review,all_cases=True);reqs={x["case_id"]:x["request"] for x in pl["source_cases"]}
        cache="https://new.example/terms";fresh="https://bodyref.example/fresh";sels=[]
        for o in opts:
            cid=o["case_id"]
            if cid not in ("fixture-1","fixture-2"):continue
            rr=next(x for x in review["cases"] if x["case_id"]==cid)
            t=next(x for x in rr["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
            o["directives"]=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=[cache,fresh])]
            sels.append(dict(case_id=cid,captured_at=reqs[cid]["as_of"]))
        obs=[dict(origin="FIXTURE",url=url,captured_at=sels[0]["captured_at"],text=body,text_sha256=_page_digest(body),error=None) for url in (cache,fresh)]
        args=(b,c,v["journal"],prior);pins=dict(kw,expected_prior_fingerprint=prior["recovery_checkpoint_fingerprint"])
        inline=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins)
        compact=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins,reference_fresh_bodies=True)
        self.assertEqual(compact["current_body_reference_count"],3)
        rows={row["case_id"]:row for row in compact["review_batches"]}
        col=rows["fixture-1"]["current_round_projection"]["collection"]
        reused=next(p for p in col["pages"] if p["url"]==cache)
        self.assertEqual(reused["text"],body);self.assertNotIn("text_reference",reused)
        self.assertEqual([x["url"] for x in col["reused_pages"]],[cache])
        sibling=next(p for p in rows["fixture-2"]["current_round_projection"]["collection"]["pages"] if p["url"]==cache)
        self.assertEqual(sibling["text_reference"],dict(observation_index=0,observation_id=r._fingerprint(obs[0])))
        for row in inline["review_batches"]:
            restored=r.materialize_catalog_review_current_case(compact,row["case_id"],expected_compact_catalog_review_fingerprint=compact["compact_catalog_review_fingerprint"])
            self.assertEqual(restored["current_round_projection"],row["current_round_projection"])
        bad=copy.deepcopy(compact)
        page=next(p for p in bad["review_batches"][0]["current_round_projection"]["collection"]["pages"] if p["url"]==cache)
        page.pop("text");page["text_reference"]=sibling["text_reference"]
        bad["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in bad.items() if k!="compact_catalog_review_fingerprint"})
        with self.assertRaises(ValueError):r.materialize_catalog_review_current_case(bad,"fixture-1",expected_compact_catalog_review_fingerprint=bad["compact_catalog_review_fingerprint"])
        full=r.prepare_pipeline_recovery_catalog_batches(*args,opts,sels,obs,**pins)
        self.assertEqual(raw(full),raw(r.expand_pipeline_recovery_compact_catalog_review(*args,compact,**pins,expected_compact_catalog_review_fingerprint=compact["compact_catalog_review_fingerprint"])))

    def test_materialize_selected_catalog_cases_exact_single_parity_one_validation(self):
        from unittest.mock import patch
        from execution_workbench_sources import _page_digest
        from execution_workbench_cli import dispatch
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs()
        body="Synthetic bounded source review material. "*160
        obs[0]=dict(obs[0],text=body,text_sha256=_page_digest(body))
        args=(b,c,v["journal"],prior);pins=dict(kw,expected_prior_fingerprint=prior["recovery_checkpoint_fingerprint"])
        for refs in (False,True):
            compact=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins,reference_fresh_bodies=refs)
            pin=compact["compact_catalog_review_fingerprint"];ids=[sels[2]["case_id"],sels[0]["case_id"]]
            def batch(ids_=ids,artifact=compact,pin_=pin):
                return r.materialize_catalog_review_current_cases(artifact,ids_,expected_compact_catalog_review_fingerprint=pin_)
            baseline=[r.materialize_catalog_review_current_case(compact,cid,expected_compact_catalog_review_fingerprint=pin) for cid in ids]
            with patch.object(r,"_require_compact_catalog_pin",wraps=r._require_compact_catalog_pin) as pinner,patch.object(r,"_catalog_observations",wraps=r._catalog_observations) as cat,patch("execution_workbench_sources.review",wraps=__import__("execution_workbench_sources").review) as guard:
                result=batch()
            self.assertEqual((pinner.call_count,cat.call_count,guard.call_count),(1,1,2))
            self.assertEqual(result["cases"],baseline);self.assertEqual(result["selected_case_ids"],ids)
            self.assertEqual(result["unrequested_case_ids"],[sels[1]["case_id"]])
            self.assertFalse(result["execution_authorized"]);self.assertFalse(result["independent_review_authenticated"])
            self.assertEqual(result["source_reads"],0)
            orig=copy.deepcopy(compact);result["cases"][0]["current_round_projection"]["collection"]["pages"].clear()
            self.assertEqual(compact,orig);self.assertEqual(result["cases"][1],baseline[1])
            for bad in ([],[ids[0],ids[0]],["fixture-0"],[None],ids+["foreign"]):
                with self.assertRaises(ValueError):batch(bad)
            with self.assertRaises(ValueError):batch(pin_="0"*64)
            # Unrequested current content is not replayed, but is never marked
            # materialized. Explicitly requesting the malformed case must fail.
            altered=copy.deepcopy(compact);row=altered["review_batches"][1]
            row["current_round_projection"]["collection"]["review_items"][0]["review_id"]="0"*64
            altered["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in altered.items() if k!="compact_catalog_review_fingerprint"})
            self.assertEqual(batch(artifact=altered,pin_=altered["compact_catalog_review_fingerprint"])["unrequested_case_ids"],[sels[1]["case_id"]])
            with self.assertRaises(ValueError):batch([ids[0],sels[1]["case_id"]],artifact=altered,pin_=altered["compact_catalog_review_fingerprint"])
            # Even an outer-repinned malformed assignment set is rejected.
            bad=copy.deepcopy(compact);plan=bad["catalog_plan"];plan["assignments"][0]["observation_ids"].append(plan["assignments"][0]["observation_ids"][0])
            plan["catalog_plan_fingerprint"]=r._fingerprint({k:v for k,v in plan.items() if k!="catalog_plan_fingerprint"})
            bad["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in bad.items() if k!="compact_catalog_review_fingerprint"})
            with self.assertRaises(ValueError):batch(artifact=bad,pin_=bad["compact_catalog_review_fingerprint"])
            # A swap between cases preserves global union coverage but not
            # per-case fresh disposition coverage, even with recomputed pins.
            bad=copy.deepcopy(compact);plan=bad["catalog_plan"]
            a,b=plan["assignments"][:2];common=set(a["observation_ids"])&set(b["observation_ids"])
            ai=next(i for i,x in enumerate(a["observation_ids"]) if x not in common)
            bi=next(i for i,x in enumerate(b["observation_ids"]) if x not in common)
            a["observation_ids"][ai],b["observation_ids"][bi]=b["observation_ids"][bi],a["observation_ids"][ai]
            plan["catalog_plan_fingerprint"]=r._fingerprint({k:v for k,v in plan.items() if k!="catalog_plan_fingerprint"})
            bad["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in bad.items() if k!="compact_catalog_review_fingerprint"})
            with self.assertRaisesRegex(ValueError,"catalog assignment"):
                batch([sels[0]["case_id"],sels[1]["case_id"]],artifact=bad,pin_=bad["compact_catalog_review_fingerprint"])
            # Re-pinned catalog assertion mismatch against a still exact native
            # inline body or missing disposition must also be rejected.
            for field,value in (("error","Different synthetic error"),("text","Different synthetic body")):
                bad=copy.deepcopy(compact);plan=bad["catalog_plan"]
                shot=next(x for x in plan["observations"] if x[field] is not None and (field=="error" or len(x["text"])<128))
                old=r._fingerprint(shot);shot[field]=value
                if field=="text":shot["text_sha256"]=_page_digest(value)
                new=r._fingerprint(shot)
                affected=[]
                for assignment in plan["assignments"]:
                    if old in assignment["observation_ids"]:
                        affected.append(assignment["case_id"])
                        assignment["observation_ids"]=[new if i==old else i for i in assignment["observation_ids"]]
                plan["catalog_plan_fingerprint"]=r._fingerprint({k:v for k,v in plan.items() if k!="catalog_plan_fingerprint"})
                bad["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in bad.items() if k!="compact_catalog_review_fingerprint"})
                with self.assertRaises(ValueError):batch(affected,artifact=bad,pin_=bad["compact_catalog_review_fingerprint"])
            manifest=dict(operation="materialize_catalog_current_cases",compact_review=compact,case_ids=ids,expected_compact_catalog_review_fingerprint=pin)
            self.assertEqual(dispatch(manifest),batch())
        # Actual no-clobber private local envelope with no ledger/root read.
        import json,pathlib,stat,subprocess,sys,tempfile
        import execution_workbench_cli as cli
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ip=d/"input.json";ip.write_bytes(raw(manifest));out=d/"receipt.json"
            cmd=[sys.executable,str(pathlib.Path(cli.__file__).resolve()),"--input",str(ip),"--sha256",sha(ip.read_bytes()),"--output",str(out)]
            proc=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr);self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
            self.assertEqual(json.loads(out.read_bytes())["result"],dispatch(manifest))
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,2)
            bad_input=dict(manifest,case_ids=[ids[0],"foreign"]);ip.write_bytes(raw(bad_input));badout=d/"bad.json"
            badcmd=[sys.executable,str(pathlib.Path(cli.__file__).resolve()),"--input",str(ip),"--sha256",sha(ip.read_bytes()),"--output",str(badout)]
            self.assertEqual(subprocess.run(badcmd,capture_output=True).returncode,2);self.assertFalse(badout.exists())

    def test_catalog_current_bounded_review_windows_exact_native_parity(self):
        from unittest.mock import patch
        from execution_workbench_sources import _page_digest,plan_review_windows,review as native_review
        from execution_workbench_cli import dispatch
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs()
        body="Synthetic broad source context with separate review obligations. "*750
        obs[0]=dict(obs[0],text=body,text_sha256=_page_digest(body))
        args=(b,c,v["journal"],prior);pins=dict(kw,expected_prior_fingerprint=prior["recovery_checkpoint_fingerprint"])
        # Explicitly choose an unavailable-bearing case and a different case;
        # leave the third projection unrequested. Nonzero cursor preserves omissions.
        windows=[dict(case_id=sels[1]["case_id"],start_window=1,max_windows=2),
                 dict(case_id=sels[0]["case_id"],start_window=0,max_windows=3)]
        ids=[w["case_id"] for w in windows];sizes=[]
        for refs in (False,True):
            compact=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins,reference_fresh_bodies=refs)
            pin=compact["compact_catalog_review_fingerprint"]
            def run(selection=windows,artifact=compact,pin_=pin):
                return r.plan_catalog_current_review_windows(artifact,selection,expected_compact_catalog_review_fingerprint=pin_,max_chars=512,overlap_chars=64)
            # Competent baseline: shared batch materialization + existing native
            # planner per selected case. No per-case root replay in either arm.
            with patch("execution_workbench_sources.review",wraps=native_review) as guard:
                batch=r.materialize_catalog_review_current_cases(compact,ids,expected_compact_catalog_review_fingerprint=pin)
                baseline=[]
                for row,w in zip(batch["cases"],windows,strict=True):
                    q=row["current_round_projection"];col=q["collection"]
                    worksheet=plan_review_windows(q["active_request"],q["directives"],col,expected_fingerprint=col["collection_fingerprint"],
                        max_chars=512,overlap_chars=64,start_window=w["start_window"],max_windows=w["max_windows"])
                    baseline.append(dict(case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],
                        prior_waves_reference=row["prior_waves_reference"],worksheet=worksheet))
            self.assertEqual(guard.call_count,4)
            with patch("execution_workbench_sources.review",wraps=native_review) as guard,patch.object(r,"_current_catalog_context",wraps=r._current_catalog_context) as context:
                result=run()
            self.assertEqual((guard.call_count,context.call_count),(2,1))
            self.assertEqual(result["case_worksheets"],baseline)
            self.assertEqual(result["selected_case_ids"],ids);self.assertEqual(result["unrequested_case_ids"],[sels[2]["case_id"]])
            self.assertEqual(result["returned_window_count"],5);self.assertEqual(result["source_reads"],0)
            self.assertFalse(result["execution_authorized"]);self.assertFalse(result["independent_review_authenticated"])
            self.assertTrue(result["case_worksheets"][0]["worksheet"]["missing_reads"])
            for row in result["case_worksheets"]:
                ws=row["worksheet"]
                self.assertTrue(ws["unassigned_pending_tasks"]);self.assertTrue(ws["unreviewed"])
                self.assertTrue(ws["omitted_after"]);self.assertEqual(ws["findings"],[])
                self.assertTrue(all(len(x["text"])<=512 for x in ws["windows"]))
            self.assertEqual(result["case_worksheets"][0]["worksheet"]["omitted_before"],1)
            sizes.append((len(raw(batch)),len(raw(result))))
            self.assertLess(sizes[-1][1],sizes[-1][0])
            for bad in ([],[windows[0],windows[0]],[dict(windows[0],case_id="foreign")],[dict(windows[0],start_window=9999)],
                        [dict(windows[0],max_windows=127),windows[1]],[dict(windows[0],max_windows=True)]):
                with self.assertRaises(ValueError):run(bad)
            with self.assertRaises(ValueError):run(pin_="0"*64)
            stale=copy.deepcopy(compact);stale["review_batches"][1]["current_round_projection"]["collection"]["review_items"][0]["review_id"]="0"*64
            stale["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in stale.items() if k!="compact_catalog_review_fingerprint"})
            with self.assertRaises(ValueError):run(artifact=stale,pin_=stale["compact_catalog_review_fingerprint"])
            manifest=dict(operation="plan_catalog_current_review_windows",compact_review=compact,case_windows=windows,
                expected_compact_catalog_review_fingerprint=pin,max_chars=512,overlap_chars=64)
            self.assertEqual(dispatch(manifest),result)
        # Private CLI: exact dispatch, output no-clobber, malformed input no output.
        import json,pathlib,stat,subprocess,sys,tempfile
        import execution_workbench_cli as cli
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ip=d/"input.json";ip.write_bytes(raw(manifest));output=d/"receipt.json"
            cmd=[sys.executable,str(pathlib.Path(cli.__file__).resolve()),"--input",str(ip),"--sha256",sha(ip.read_bytes()),"--output",str(output)]
            proc=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr);self.assertEqual(stat.S_IMODE(output.stat().st_mode),0o600)
            self.assertEqual(json.loads(output.read_bytes())["result"],dispatch(manifest))
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,2)
        print("CATALOG_WINDOWS_BYTES",sizes)

    def test_catalog_windows_preflight_reconciliation_capacity(self):
        from execution_workbench_sources import _page_digest,plan_review_windows,reconcile_review_windows
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs()
        body="Synthetic scoped source context. "*5000
        obs[0]=dict(obs[0],text=body,text_sha256=_page_digest(body))
        compact=r.prepare_pipeline_recovery_compact_catalog_review(b,c,v["journal"],prior,opts,sels,obs,**kw,
            expected_prior_fingerprint=prior["recovery_checkpoint_fingerprint"],reference_fresh_bodies=True)
        pin=compact["compact_catalog_review_fingerprint"];cid=sels[0]["case_id"]
        selection=[dict(case_id=cid,start_window=0,max_windows=1)]
        q=r.materialize_catalog_review_current_case(compact,cid,expected_compact_catalog_review_fingerprint=pin)["current_round_projection"];col=q["collection"]
        native=(q["active_request"],q["directives"],col);fp=col["collection_fingerprint"]
        # Legacy bounded inspection still works, but the direct review task
        # interface must refuse a layout that cannot be reconciled later.
        old=plan_review_windows(*native,expected_fingerprint=fp,max_chars=32,overlap_chars=16,start_window=0,max_windows=1)
        self.assertGreater(old["total_windows"],8192)
        with self.assertRaisesRegex(ValueError,"larger windows or smaller scope"):
            reconcile_review_windows(*native,expected_fingerprint=fp,max_chars=32,overlap_chars=16,results=[],max_next_windows=1)
        with self.assertRaisesRegex(ValueError,"larger windows or smaller scope"):
            r.plan_catalog_current_review_windows(compact,selection,expected_compact_catalog_review_fingerprint=pin,max_chars=32,overlap_chars=16)
        repaired=r.plan_catalog_current_review_windows(compact,selection,expected_compact_catalog_review_fingerprint=pin,max_chars=128,overlap_chars=16)
        progress=reconcile_review_windows(*native,expected_fingerprint=fp,max_chars=128,overlap_chars=16,results=[],max_next_windows=1)
        self.assertEqual(repaired["case_worksheets"][0]["worksheet"]["total_windows"],progress["total_windows"])
        self.assertEqual(repaired["returned_window_count"],1)

    def test_catalog_current_window_checkpoint_native_start_append_and_scope(self):
        from unittest.mock import patch
        from execution_workbench_sources import _page_digest,review as native_review
        from execution_workbench_review_recovery_checkpoint import start_window_recovery_checkpoint,append_window_recovery_checkpoint
        from test_execution_workbench_review_recovery import result,failure
        from execution_workbench_cli import dispatch
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs()
        body="Synthetic scoped source review context with separate obligations. "*750
        obs[0]=dict(obs[0],text=body,text_sha256=_page_digest(body))
        args=(b,c,v["journal"],prior);pins=dict(kw,expected_prior_fingerprint=prior["recovery_checkpoint_fingerprint"])
        ids=[sels[1]["case_id"],sels[0]["case_id"],sels[2]["case_id"]];outputs=[]
        empty=lambda:dict(results=[],failure_attempts=[],context_resolutions=[])
        for refs in (False,True):
            compact=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins,reference_fresh_bodies=refs)
            pin=compact["compact_catalog_review_fingerprint"]
            def run(updates,artifact=compact,pin_=pin):
                return r.update_catalog_current_window_checkpoints(artifact,updates,expected_compact_catalog_review_fingerprint=pin_)
            ws=r.plan_catalog_current_review_windows(compact,[dict(case_id=cid,start_window=0,max_windows=2) for cid in ids],
                expected_compact_catalog_review_fingerprint=pin,max_chars=512,overlap_chars=64)
            rows={x["case_id"]:x for x in ws["case_worksheets"]}
            hydrated=r.materialize_catalog_review_current_cases(compact,ids,expected_compact_catalog_review_fingerprint=pin)
            native_args={x["case_id"]:tuple(x["current_round_projection"][k] for k in ("active_request","directives","collection")) for x in hydrated["cases"]}
            def start(cid,i):
                w=rows[cid]["worksheet"]["windows"][0];rid=w["review_ids"][0]
                delta=empty()
                if i==0:
                    delta["results"]=[result(w,rid,"NEEDS_CONTEXT")]
                elif i==1:
                    delta["failure_attempts"]=[failure(w,[rid],cid,"TRANSIENT_TRANSPORT")]
                else:
                    delta["results"]=[result(w,rid)]
                options=dict(expected_fingerprint=rows[cid]["worksheet"]["collection_fingerprint"],max_chars=512,overlap_chars=64,
                    max_next_windows=2,max_transient_attempts=2)
                return dict(operation="START",case_id=cid,expected_round_fingerprint=rows[cid]["expected_round_fingerprint"],options=options,batch=delta)
            starts=[start(cid,i) for i,cid in enumerate(ids)]
            expected=[start_window_recovery_checkpoint(*native_args[x["case_id"]],options=x["options"],batch=x["batch"]) for x in starts[:2]]
            with patch("execution_workbench_sources.review",wraps=native_review) as guard,patch.object(r,"_current_catalog_context",wraps=r._current_catalog_context) as context:
                first=run(starts[:2])
            self.assertEqual((guard.call_count,context.call_count),(2,1))
            self.assertEqual([x["native_checkpoint"] for x in first["case_checkpoints"]],expected)
            self.assertEqual(first["unrequested_case_ids"],[ids[2]])
            self.assertFalse(first["execution_authorized"]);self.assertFalse(first["source_context_authenticated"])
            saved=copy.deepcopy(first)
            self.assertTrue(expected[0]["recovery"]["canonical_progress"]["context_holds"])
            self.assertTrue(expected[0]["recovery"]["canonical_progress"]["missing_reads"])
            self.assertEqual(expected[1]["recovery"]["metrics"]["retryable_unseen_associations"],1)
            old=first["case_checkpoints"][1];w=rows[ids[1]]["worksheet"]["windows"][0]
            delta=empty();delta["results"]=[result(w,w["review_ids"][0])]
            append=dict(operation="APPEND",case_id=ids[1],expected_round_fingerprint=rows[ids[1]]["expected_round_fingerprint"],
                prior_case_checkpoint=old,expected_case_window_checkpoint_fingerprint=old["case_window_checkpoint_fingerprint"],batch=delta)
            mixed=[starts[2],append]
            expected_mixed=[start_window_recovery_checkpoint(*native_args[ids[2]],options=starts[2]["options"],batch=starts[2]["batch"]),
                append_window_recovery_checkpoint(*native_args[ids[1]],checkpoint=expected[1],expected_checkpoint_fingerprint=expected[1]["checkpoint_fingerprint"],batch=delta)]
            with patch("execution_workbench_sources.review",wraps=native_review) as guard,patch.object(r,"_current_catalog_context",wraps=r._current_catalog_context) as context:
                second=run(mixed)
            self.assertEqual((guard.call_count,context.call_count),(3,1))
            self.assertEqual([x["native_checkpoint"] for x in second["case_checkpoints"]],expected_mixed)
            self.assertEqual(second["selected_case_ids"],[ids[2],ids[1]])
            self.assertEqual(second["unrequested_case_ids"],[ids[0]])
            self.assertEqual(first,saved)
            updated=second["case_checkpoints"][1];native=updated["native_checkpoint"]
            self.assertEqual(native["parent_checkpoint_fingerprint"],expected[1]["checkpoint_fingerprint"])
            self.assertEqual(native["recovery"]["metrics"]["failed_with_recorded_associations"],1)
            self.assertTrue(native["recovery"]["canonical_progress"]["unassigned_pending_tasks"])
            repeat=dict(append,prior_case_checkpoint=updated,expected_case_window_checkpoint_fingerprint=updated["case_window_checkpoint_fingerprint"])
            self.assertEqual(run([repeat])["case_checkpoints"],[updated])
            # Returned native objects are detached from previous receipts.
            second["case_checkpoints"][1]["native_checkpoint"]["batches"].clear();self.assertEqual(first,saved)
            # Exact case, round, collection, prior, result and outer pin gates.
            with self.assertRaises(ValueError):run(starts,pin_="0"*64)
            with self.assertRaises(ValueError):run([dict(starts[0],expected_round_fingerprint="0"*64)])
            with self.assertRaises(ValueError):run([dict(starts[0],options=dict(starts[0]["options"],expected_fingerprint="0"*64))])
            with self.assertRaises(ValueError):run([dict(starts[0],batch=starts[1]["batch"])])
            with self.assertRaises(ValueError):run([dict(append,prior_case_checkpoint=first["case_checkpoints"][0],
                expected_case_window_checkpoint_fingerprint=first["case_checkpoints"][0]["case_window_checkpoint_fingerprint"])])
            with self.assertRaises(ValueError):run([dict(append,expected_case_window_checkpoint_fingerprint="0"*64)])
            for bad in ([],[starts[0],starts[0]],[dict(starts[0],case_id="foreign")],
                         [dict(starts[0],operation="RESTART")],[dict(starts[0],batch=dict(results=[None]*8193))]):
                with self.assertRaises(ValueError):run(bad)
            tampered=copy.deepcopy(old);tampered["native_checkpoint"]["metrics"]["batches"]=99
            tampered["native_checkpoint"]["checkpoint_fingerprint"]=r._fingerprint({k:v for k,v in tampered["native_checkpoint"].items() if k!="checkpoint_fingerprint"})
            tampered["case_window_checkpoint_fingerprint"]=r._fingerprint({k:v for k,v in tampered.items() if k!="case_window_checkpoint_fingerprint"})
            with self.assertRaises(ValueError):run([dict(append,prior_case_checkpoint=tampered,expected_case_window_checkpoint_fingerprint=tampered["case_window_checkpoint_fingerprint"])])
            stale=copy.deepcopy(compact);stale["review_batches"][1]["current_round_projection"]["collection"]["review_items"][0]["review_id"]="0"*64
            stale["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in stale.items() if k!="compact_catalog_review_fingerprint"})
            with self.assertRaises(ValueError):run(starts[:1],artifact=stale,pin_=stale["compact_catalog_review_fingerprint"])
            manifest=dict(operation="update_catalog_current_window_checkpoints",compact_review=compact,case_updates=mixed,
                expected_compact_catalog_review_fingerprint=pin)
            self.assertEqual(dispatch(manifest),run(mixed))
            outputs.append([x["native_checkpoint"] for x in run(mixed)["case_checkpoints"]])
        self.assertEqual(outputs[0],outputs[1])
        import json,pathlib,stat,subprocess,sys,tempfile
        import execution_workbench_cli as cli
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ip=d/"input.json";ip.write_bytes(raw(manifest));output=d/"receipt.json"
            cmd=[sys.executable,str(pathlib.Path(cli.__file__).resolve()),"--input",str(ip),"--sha256",sha(ip.read_bytes()),"--output",str(output)]
            proc=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(proc.returncode,0,proc.stderr);self.assertEqual(stat.S_IMODE(output.stat().st_mode),0o600)
            self.assertEqual(json.loads(output.read_bytes())["result"],dispatch(manifest))
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,2)
            bad=dict(manifest,case_updates=[dict(mixed[0],case_id="foreign")]);ip.write_bytes(raw(bad));badout=d/"bad.json"
            badcmd=[sys.executable,str(pathlib.Path(cli.__file__).resolve()),"--input",str(ip),"--sha256",sha(ip.read_bytes()),"--output",str(badout)]
            self.assertEqual(subprocess.run(badcmd,capture_output=True).returncode,2);self.assertFalse(badout.exists())

    def test_catalog_window_completion_exact_root_native_chain_and_companions(self):
        from unittest.mock import patch
        from execution_workbench_sources import _page_digest
        from execution_workbench_review_recovery_checkpoint import _assemble,_verify_checkpoint
        from execution_workbench_round import complete_window_review_round
        from execution_workbench_review_recovery_completion import _receipt
        from test_execution_workbench_review_recovery import failure
        b,c,v,rv,prior,kw,opts,sels,obs=self.inputs()
        text="Synthetic bounded source context. "*250;obs[0]=dict(obs[0],text=text,text_sha256=_page_digest(text))
        pins=dict(kw,expected_prior_fingerprint=prior["recovery_checkpoint_fingerprint"]);args=(b,c,v["journal"],prior)
        ids=[s["case_id"] for s in sels];results=[]
        for refs in (False,True):
            compact=r.prepare_pipeline_recovery_compact_catalog_review(*args,opts,sels,obs,**pins,reference_fresh_bodies=refs)
            pin=compact["compact_catalog_review_fingerprint"]
            def run(completions,artifact=compact,pin_=pin,prior_=prior,pins_=pins):
                return r.append_pipeline_recovery_catalog_window_completions(b,c,v["journal"],prior_,artifact,completions,
                    **pins_,expected_compact_catalog_review_fingerprint=pin_)
            w=r.plan_catalog_current_review_windows(compact,[dict(case_id=cid,start_window=0,max_windows=2) for cid in ids],
                expected_compact_catalog_review_fingerprint=pin,max_chars=512,overlap_chars=64)
            updates=[]
            for i,row in enumerate(w["case_worksheets"]):
                ws=row["worksheet"];win=ws["windows"][0];rid=win["review_ids"][0];quote=win["text"][:40]
                result=dict(window_index=win["index"],window_id=win["window_id"],review_id=rid,disposition="OBSERVED",reason="Synthetic explicit",
                    observations=[dict(start=win["start"],end=win["start"]+len(quote),quote=quote,classification="CONTRADICTS" if i==1 else "UNKNOWN",
                        claim="Synthetic bounded observation",decision_effect="Remains unresolved")])
                delta=dict(results=[result],failure_attempts=[],context_resolutions=[])
                # Distinct held failed window on same selected association.
                if i==0:
                    w2=ws["windows"][1]
                    delta["failure_attempts"]=[failure(w2,[w2["review_ids"][0]],row["case_id"],"ACCESS_OR_POLICY")]
                updates.append(dict(operation="START",case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],
                    options=dict(expected_fingerprint=ws["collection_fingerprint"],max_chars=512,overlap_chars=64,max_next_windows=2,max_transient_attempts=2),batch=delta))
            checkpoints=r.update_catalog_current_window_checkpoints(compact,updates,expected_compact_catalog_review_fingerprint=pin)
            completions=[]
            for i,case in enumerate(checkpoints["case_checkpoints"]):
                progress=case["native_checkpoint"]["recovery"]["canonical_progress"];o=progress["observations"][0]
                completions.append(dict(case_id=case["case_id"],expected_round_fingerprint=case["expected_round_fingerprint"],
                    case_window_checkpoint=case,expected_case_window_checkpoint_fingerprint=case["case_window_checkpoint_fingerprint"],
                    selections=[dict(review_id=o["review_id"],observation_id=o["observation_id"])],recheck_by="2026-12-30T00:00:00Z",separate_deadlines=i==2))
            # Competent full-root baseline: exact expand, native checkpoint
            # replay + native window completion, then ordinary catalog append.
            with patch.object(r,"_fresh_prior",wraps=r._fresh_prior) as restore,patch.object(r,"_native_next_from_replay",wraps=r._native_next_from_replay) as views:
                expanded=r.expand_pipeline_recovery_compact_catalog_review(*args,compact,**pins,expected_compact_catalog_review_fingerprint=pin)
                baseline_notes=[];baseline_companions=[]
                for row,selection in zip(expanded["review_batches"],completions,strict=True):
                    rnd=row["round"];native=selection["case_window_checkpoint"]["native_checkpoint"]
                    native=_verify_checkpoint(rnd["active_request"],rnd["directives"],rnd["collection"],native,native["checkpoint_fingerprint"])
                    raw_delta,_=_assemble(native["batches"]);options=native["options"];progress=native["recovery"]["canonical_progress"]
                    done=complete_window_review_round(rnd,raw_delta["results"],selection["selections"],expected_round_fingerprint=row["expected_round_fingerprint"],
                        expected_progress_fingerprint=progress["progress_fingerprint"],max_chars=options["max_chars"],overlap_chars=options["overlap_chars"],
                        max_next_windows=options["max_next_windows"],context_resolutions=raw_delta["context_resolutions"],
                        recheck_by=selection["recheck_by"],separate_deadlines=selection["separate_deadlines"])
                    rec=done["window_review_receipt"];baseline_companions.append((rec,_receipt(native,rnd,rec)))
                    baseline_notes.append(dict(case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],notes=rec["notes"],
                        recheck_by=selection["recheck_by"],separate_deadlines=selection["separate_deadlines"]))
                ordinary=r.append_pipeline_recovery_catalog_completions(*args,expanded["catalog_plan"],baseline_notes,**pins,
                    expected_catalog_plan_fingerprint=expanded["catalog_plan"]["catalog_plan_fingerprint"])
            self.assertEqual((restore.call_count,views.call_count),(2,4))
            retained=copy.deepcopy(checkpoints)
            with patch.object(r,"_fresh_prior",wraps=r._fresh_prior) as restore,patch.object(r,"_native_next_from_replay",wraps=r._native_next_from_replay) as views:
                direct=run(completions)
            self.assertEqual((restore.call_count,views.call_count),(1,3))
            self.assertEqual(direct["catalog_completion"],ordinary);self.assertEqual(checkpoints,retained)
            def replay(receipt,**overrides):
                args2=dict(pins,expected_compact_catalog_review_fingerprint=pin,
                    expected_catalog_window_completion_fingerprint=receipt["catalog_window_completion_fingerprint"])
                args2.update(overrides)
                return r.replay_pipeline_recovery_catalog_window_completion(*args,compact,receipt,**args2)
            self.assertEqual(replay(direct),direct)
            with self.assertRaises(ValueError):replay(direct,expected_prior_fingerprint="0"*64)
            with self.assertRaises(ValueError):replay(direct,expected_catalog_window_completion_fingerprint="0"*64)
            for mutation in ("missing","swap","authority","selection","event","native"):
                bad=copy.deepcopy(direct);companions=bad["window_companions"]
                if mutation=="missing":companions.pop()
                elif mutation=="swap":companions.reverse()
                elif mutation=="authority":bad["execution_authorized"]=True
                elif mutation=="selection":companions[1]["window_review_receipt"]["selections"]=[]
                elif mutation=="event":companions[0]["event_fingerprint"]="0"*64
                elif mutation=="native":companions[0]["window_recovery_receipt"]["checkpoint"]["batches"]=[]
                bad["catalog_window_completion_fingerprint"]=r._fingerprint({k:v for k,v in bad.items() if k!="catalog_window_completion_fingerprint"})
                with self.assertRaises(ValueError):replay(bad)

            self.assertEqual([x["case_id"] for x in direct["window_companions"]],ids)
            self.assertFalse(direct["execution_authorized"]);self.assertFalse(direct["independent_review_authenticated"])
            for i,companion in enumerate(direct["window_companions"]):
                self.assertEqual((companion["window_review_receipt"],companion["window_recovery_receipt"]),baseline_companions[i])
                self.assertEqual(companion["event_fingerprint"],ordinary["completed_rounds"][i]["event_fingerprint"])
                self.assertEqual(companion["companion_fingerprint"],r._fingerprint({k:v for k,v in companion.items() if k!="companion_fingerprint"}))
            self.assertTrue(direct["window_companions"][0]["window_recovery_receipt"]["checkpoint"]["recovery"]["holds"])
            self.assertTrue(direct["window_companions"][2]["window_review_receipt"]["wave_fingerprints"])
            self.assertEqual([x["notes"][0]["classification"] for x in baseline_notes],["UNKNOWN","CONTRADICTS","UNKNOWN"])
            chain=ordinary["chain"];restored=r.replay_pipeline_recovery_retained_chain(b,c,v["journal"],chain,**kw,expected_chain_fingerprint=chain["retained_chain_fingerprint"])
            self.assertEqual(len(restored["completed_cases"]),3)
            results.append(ordinary)
            # No adverse selection omission, stale root, partial supportive
            # assertion or cross-case prior can produce ordinary completion.
            with self.assertRaisesRegex(ValueError,"known contrary"):
                run([completions[0],dict(completions[1],selections=[]),completions[2]])
            with self.assertRaises(ValueError):run(completions[:-1])
            with self.assertRaises(ValueError):run(completions[::-1])
            with self.assertRaises(ValueError):run(completions,pin_="0"*64)
            with self.assertRaises(ValueError):run([dict(completions[0],case_window_checkpoint=checkpoints["case_checkpoints"][1],
                expected_case_window_checkpoint_fingerprint=checkpoints["case_checkpoints"][1]["case_window_checkpoint_fingerprint"]),*completions[1:]])
            stale=copy.deepcopy(compact);stale["review_batches"][0]["prior_waves_reference"]["wave_count"]+=1
            stale["compact_catalog_review_fingerprint"]=r._fingerprint({k:v for k,v in stale.items() if k!="compact_catalog_review_fingerprint"})
            with self.assertRaisesRegex(ValueError,"exact compact catalog review replay mismatch"):
                run(completions,artifact=stale,pin_=stale["compact_catalog_review_fingerprint"])
            supportive=copy.deepcopy(updates[0]);supportive["batch"]["results"][0]["observations"][0]["classification"]="SUPPORTS_CONTEXT"
            new=r.update_catalog_current_window_checkpoints(compact,[supportive],expected_compact_catalog_review_fingerprint=pin)["case_checkpoints"][0]
            obs0=new["native_checkpoint"]["recovery"]["canonical_progress"]["observations"][0]
            bad=dict(completions[0],case_window_checkpoint=new,expected_case_window_checkpoint_fingerprint=new["case_window_checkpoint_fingerprint"],
                selections=[dict(review_id=obs0["review_id"],observation_id=obs0["observation_id"])])
            with self.assertRaisesRegex(ValueError,"unresolved window context"):run([bad,*completions[1:]])
            manifest=dict(operation="recovery_catalog_window_append",cases=c,expected_journal_fingerprint=v["journal_fingerprint"],prior=prior,
                expected_prior_fingerprint=pins["expected_prior_fingerprint"],compact_review=compact,expected_compact_catalog_review_fingerprint=pin,completions=completions)
            self.assertEqual(p.dispatch_pipeline(b,manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],direct)
            replay_manifest={k:v for k,v in manifest.items() if k not in ("operation","completions")}
            replay_manifest.update(operation="recovery_catalog_window_replay",catalog_window_completion=direct,
                expected_catalog_window_completion_fingerprint=direct["catalog_window_completion_fingerprint"])
            self.assertEqual(p.dispatch_pipeline(b,replay_manifest,v["journal"],expected_ledger_sha256=sha(b),as_of=v["journal"]["as_of"])["recovery_artifact"],direct)

        self.assertEqual(results[0],results[1])
        import json,pathlib,stat,subprocess,sys,tempfile
        import execution_evidence as evidence
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td);ledger=d/"ledger.json";ledger.write_bytes(b);journal=d/"journal.json";journal.write_bytes(raw(v["journal"]))
            ip=d/"input.json";ip.write_bytes(raw(manifest));output=d/"receipt.json"
            cmd=[sys.executable,str(pathlib.Path(evidence.__file__).resolve()),"--ledger",str(ledger),"--ledger-sha256",sha(b),"--case",str(ip),
                "--case-sha256",sha(ip.read_bytes()),"--as-of",v["journal"]["as_of"],"--workbench-pipeline","--pipeline-journal",str(journal),
                "--pipeline-journal-sha256",sha(journal.read_bytes()),"--output",str(output)]
            proc=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(proc.returncode,1,proc.stderr);self.assertEqual(stat.S_IMODE(output.stat().st_mode),0o600)
            self.assertEqual(json.loads(output.read_bytes()),direct);self.assertFalse(json.loads(proc.stdout)["execution_authorized"])
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,2)
            badout=d/"bad.json";badcmd=[*cmd[:-1],str(badout),"--pipeline-journal-only"]
            self.assertEqual(subprocess.run(badcmd,capture_output=True).returncode,2);self.assertFalse(badout.exists())

    def test_catalog_restarts_from_retained_prefix_and_preserves_it(self):
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs();journal=v["journal"]
        pin=prior["recovery_checkpoint_fingerprint"]
        # First one-case staged catalog uses only the required two observations.
        selected=sels[0];row=next(x for x in opts if x["case_id"]==selected["case_id"])
        urls=row["directives"][0]["urls"]
        def run(prior,pin,choices,selections,observations):
            p0=r.prepare_pipeline_recovery_catalog_batches(b,c,journal,prior,choices,selections,observations,**kw,expected_prior_fingerprint=pin)
            completions=[]
            for x in p0["review_batches"]:
                cs=x["round"]["collection"]
                ns=[dict(review_id=i["review_id"],quote=next(p["text"] for p in cs["pages"] if p["url"]==i["url"]),
                    classification="UNKNOWN",claim="Synthetic",decision_effect="Unknown") for i in cs["review_items"]]
                completions.append(dict(case_id=x["case_id"],expected_round_fingerprint=x["expected_round_fingerprint"],notes=ns,
                    recheck_by="2026-12-30T00:00:00Z",separate_deadlines=False))
            return r.append_pipeline_recovery_catalog_completions(b,c,journal,prior,p0["catalog_plan"],completions,**kw,
                expected_prior_fingerprint=pin,expected_catalog_plan_fingerprint=p0["catalog_plan"]["catalog_plan_fingerprint"])
        first=run(prior,pin,opts,[selected],[o for o in obs if o["url"] in urls])
        second=run(first["chain"],first["chain"]["retained_chain_fingerprint"],first["remaining_choices"],sels[1:],obs)
        self.assertEqual(second["prior_event_count"],1);self.assertEqual(second["added_event_count"],2)
        self.assertEqual(second["chain"]["events"][:1],first["chain"]["events"])
        self.assertEqual(second["chain"]["event_count"],3)
        replay=r.replay_pipeline_recovery_retained_chain(b,c,journal,second["chain"],**kw,
            expected_chain_fingerprint=second["chain"]["retained_chain_fingerprint"])
        self.assertEqual(len(replay["completed_cases"]),3)

    def test_verified_window_companions_survive_later_native_chain(self):
        b,c,v,_,prior,kw,opts,sels,obs=self.inputs();journal=v["journal"]
        pin=prior["recovery_checkpoint_fingerprint"];selected=sels[0]
        row=next(x for x in opts if x["case_id"]==selected["case_id"])
        compact=r.prepare_pipeline_recovery_compact_catalog_review(b,c,journal,prior,opts,[selected],
            [o for o in obs if o["url"] in row["directives"][0]["urls"]],**kw,expected_prior_fingerprint=pin)
        cp=compact["compact_catalog_review_fingerprint"]
        worksheet=r.plan_catalog_current_review_windows(compact,[dict(case_id=selected["case_id"],start_window=0,max_windows=2)],
            expected_compact_catalog_review_fingerprint=cp,max_chars=512,overlap_chars=64)["case_worksheets"][0]
        ws=worksheet["worksheet"];win=ws["windows"][0];quote=win["text"]
        raw_result=dict(window_index=win["index"],window_id=win["window_id"],review_id=win["review_ids"][0],
            disposition="OBSERVED",reason="Synthetic explicit",observations=[dict(start=win["start"],end=win["end"],
                quote=quote,classification="UNKNOWN",claim="Synthetic",decision_effect="Unknown")])
        wrapper=r.update_catalog_current_window_checkpoints(compact,[dict(operation="START",case_id=selected["case_id"],
            expected_round_fingerprint=worksheet["expected_round_fingerprint"],options=dict(expected_fingerprint=ws["collection_fingerprint"],
            max_chars=512,overlap_chars=64,max_next_windows=2,max_transient_attempts=2),
            batch=dict(results=[raw_result],failure_attempts=[],context_resolutions=[]))],
            expected_compact_catalog_review_fingerprint=cp)["case_checkpoints"][0]
        o=wrapper["native_checkpoint"]["recovery"]["canonical_progress"]["observations"][0]
        first=r.append_pipeline_recovery_catalog_window_completions(b,c,journal,prior,compact,[dict(case_id=selected["case_id"],
            expected_round_fingerprint=wrapper["expected_round_fingerprint"],case_window_checkpoint=wrapper,
            expected_case_window_checkpoint_fingerprint=wrapper["case_window_checkpoint_fingerprint"],
            selections=[dict(review_id=o["review_id"],observation_id=o["observation_id"])],
            recheck_by="2026-12-30T00:00:00Z",separate_deadlines=False)],**kw,expected_prior_fingerprint=pin,
            expected_compact_catalog_review_fingerprint=cp)
        chain=first["catalog_completion"]["chain"];choices=first["catalog_completion"]["remaining_choices"]
        next_batch=r.prepare_pipeline_recovery_catalog_batches(b,c,journal,chain,choices,sels[1:],obs,**kw,
            expected_prior_fingerprint=chain["retained_chain_fingerprint"])
        notes=[]
        for row in next_batch["review_batches"]:
            col=row["round"]["collection"]
            notes.append(dict(case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],
                notes=[dict(review_id=i["review_id"],quote=next(p["text"] for p in col["pages"] if p["url"]==i["url"]),
                    classification="UNKNOWN",claim="Synthetic",decision_effect="Unknown") for i in col["review_items"]],
                recheck_by="2026-12-30T00:00:00Z",separate_deadlines=False))
        next_chain=r.append_pipeline_recovery_catalog_completions(b,c,journal,chain,next_batch["catalog_plan"],notes,**kw,
            expected_prior_fingerprint=chain["retained_chain_fingerprint"],
            expected_catalog_plan_fingerprint=next_batch["catalog_plan"]["catalog_plan_fingerprint"])["chain"]
        def verify(descendant,artifact=first):
            return r.verify_pipeline_recovery_catalog_window_descendant(b,c,journal,prior,compact,artifact,descendant,**kw,
                expected_prior_fingerprint=pin,expected_compact_catalog_review_fingerprint=cp,
                expected_catalog_window_completion_fingerprint=artifact["catalog_window_completion_fingerprint"],
                expected_descendant_chain_fingerprint=descendant["retained_chain_fingerprint"])
        result=verify(next_chain)
        self.assertEqual((result["original_event_count"],result["descendant_event_count"],result["original_companion_count"]),(1,3,1))
        self.assertFalse(result["execution_authorized"]);self.assertEqual(result["retained_chain_replay"]["chain"],next_chain)
        with self.assertRaises(ValueError):verify(chain)
        for index in (0,2):
            bad=copy.deepcopy(next_chain);event=bad["events"][index];event["recheck_by"]="2027-01-01T00:00:00Z"
            event["event_fingerprint"]=r._fingerprint({k:v for k,v in event.items() if k!="event_fingerprint"})
            bad["retained_chain_fingerprint"]=r._fingerprint({k:v for k,v in bad.items() if k!="retained_chain_fingerprint"})
            with self.assertRaises(ValueError):verify(bad)
        bad=copy.deepcopy(first);bad["window_companions"]=[]
        bad["catalog_window_completion_fingerprint"]=r._fingerprint({k:v for k,v in bad.items() if k!="catalog_window_completion_fingerprint"})
        with self.assertRaises(ValueError):verify(next_chain,bad)

    def test_unselected_native_error_not_silently_cleared_by_successful_catalog_append(self):
        b,c,v,review,prior,kw,opts,sels,obs=self.inputs();journal=v["journal"]
        pin=prior["recovery_checkpoint_fingerprint"]
        cid=sels[1]["case_id"];selected=[sels[0],sels[2]]
        choices=[copy.deepcopy(x) for x in opts if x["case_id"] in {s["case_id"] for s in sels}]
        next(x for x in choices if x["case_id"]==cid)["round_options"]["max_queries"]=-1
        obs=[x for x in obs if x["text"] is not None]
        prepared=r.prepare_pipeline_recovery_catalog_batches(b,c,journal,prior,choices,selected,obs,**kw,expected_prior_fingerprint=pin)
        self.assertEqual(prepared["next_error_count"],1);self.assertEqual(prepared["held_case_count"],0)
        completions=[]
        for x in prepared["review_batches"]:
            cs=x["round"]["collection"];notes=[dict(review_id=i["review_id"],quote=next(p["text"] for p in cs["pages"] if p["url"]==i["url"]),
                classification="UNKNOWN",claim="Synthetic",decision_effect="Unknown") for i in cs["review_items"]]
            completions.append(dict(case_id=x["case_id"],expected_round_fingerprint=x["expected_round_fingerprint"],notes=notes,
                recheck_by="2026-12-30T00:00:00Z",separate_deadlines=False))
        plan=prepared["catalog_plan"]
        out=r.append_pipeline_recovery_catalog_completions(b,c,journal,prior,plan,completions,**kw,
            expected_prior_fingerprint=pin,expected_catalog_plan_fingerprint=plan["catalog_plan_fingerprint"])
        self.assertEqual(out["next_error_count"],1);self.assertEqual(out["held_case_count"],0)
        self.assertEqual(out["intake_error_count"],prepared["intake_error_count"]);self.assertGreater(out["intake_error_count"],0)
        self.assertEqual(out["fresh_unavailable_count"],0);self.assertEqual(out["remaining_choices"],[next(x for x in choices if x["case_id"]==cid)])
        self.assertFalse(out["independent_review_authenticated"])


class RecoveryGroupedSearchSnapshots(unittest.TestCase):
    def fixture(self):
        from test_execution_workbench_handoff_batch import fixture,NOW
        import execution_evidence as e
        from test_execution_workbench_source_population import captures
        b,cs=fixture();base=cs[0]
        cases=[dict(base,case_id=f"explicit-objective-{i}",scope=dict(base["scope"],objective=f"Synthetic objective {i}")) for i in range(3)]
        h=e.prepare_workbench_handoff_batch(b,cases,expected_ledger_sha256=sha(b),as_of=NOW)
        selections=[dict(case_id=row["case_id"],directives=row["result"]["candidate_directives"]) for row in h["cases"]]
        v=start(b,cases,h,selections)
        v=append_snap(b,cases,v,snapshot_rows(v,Reader({g["url"]:None for g in v["bridge"]["source_plan"]["groups"]})))
        h=handoff(b,cases,v);pl=plan(b,cases,v,h,choices_for(h))
        common=dict(expected_ledger_sha256=sha(b),expected_journal_fingerprint=v["journal_fingerprint"])
        pp=pl["recovery_plan_fingerprint"]
        cap=r.import_pipeline_recovery_snapshots(b,cases,v["journal"],pl,
            captures(pl["source_plan"],Reader({g["url"]:BODY for g in pl["source_plan"]["groups"]})),
            **common,expected_recovery_plan_fingerprint=pp,captured_at="2026-12-26T15:00:00Z")
        subs=[dict(n,recheck_by=NEW_DEADLINE) for n in submissions(cap["population"])]
        cp=cap["recovery_capture_fingerprint"]
        rv=r.apply_pipeline_recovery_reviews(b,cases,v["journal"],pl,cap,subs,**common,
            expected_recovery_plan_fingerprint=pp,expected_recovery_capture_fingerprint=cp)
        prior=r.prepare_pipeline_recovery_checkpoint(b,cases,v["journal"],pl,cap,rv,**common,
            expected_recovery_plan_fingerprint=pp,expected_recovery_capture_fingerprint=cp,
            expected_recovery_review_fingerprint=rv["recovery_review_fingerprint"])
        choices=next_options(rv,all_cases=True)
        for o in choices:o["round_options"]["max_queries"]=2;o["assessment_as_of"]=NEW_DEADLINE
        return b,cases,v["journal"],prior,choices,dict(common,expected_prior_fingerprint=prior["recovery_checkpoint_fingerprint"])

    def test_pool_raw_observations_preserves_native_receipts_routing_and_unknowns(self):
        from datetime import datetime
        from unittest.mock import patch
        import json
        from execution_workbench_cli import dispatch
        class Fixed(datetime):
            @classmethod
            def now(cls,tz=None):return cls.fromisoformat(NEW_DEADLINE.replace("Z","+00:00"))
        b,c,j,prior,choices,kw=self.fixture();pinned=(b,c,j,prior,choices)
        manifest=r.prepare_pipeline_recovery_grouped_search_manifest(*pinned,**kw)
        self.assertEqual((manifest["consumer_query_count"],manifest["physical_group_count"]),(6,2))
        nxt=r.prepare_pipeline_recovery_next(*pinned,expected_ledger_sha256=kw["expected_ledger_sha256"],
             expected_journal_fingerprint=kw["expected_journal_fingerprint"],expected_recovery_checkpoint_fingerprint=kw["expected_prior_fingerprint"])
        plans=[row["preview"] for row in nxt["cases"]]
        self.assertEqual(len({pv["query_plan"]["query_plan_fingerprint"] for pv in plans}),3)
        for mode in ("both-hit","one-empty","one-invalid"):
            with self.subTest(mode=mode):
                pool={};observations={}
                for i,g in enumerate(manifest["groups"]):
                    rows=[dict(kind="web",url=f"https://fixture.example/shared-search/{i}",title="Controlled result "+str(i),snippet="Synthetic shared untrusted lead")] if i==0 or mode=="both-hit" else [] if mode=="one-empty" else [None,dict(kind=1,url="invalid")]
                    pool[(g["kind"],g["phrase"])]=rows;observations[g["group_id"]]=rows
                maps=[{x["phrase"]:pool[(x["kind"],x["phrase"])] for x in pv["query_plan"]["queries"]} for pv in plans]
                with patch("execution_workbench_queries.datetime",Fixed),patch("execution_workbench_sources.datetime",Fixed):
                    receipts=[dispatch(dict(operation="search_snapshot",request=pv["active_request"],query_plan=pv["query_plan"],snapshots=m)) for pv,m in zip(plans,maps)]
                updated=copy.deepcopy(choices)
                for selection,receipt in zip(updated,receipts):selection["round_options"]["search_result"]=receipt
                ready=r.prepare_pipeline_recovery_action_worksheet(b,c,j,prior,updated,**kw)
                actual=r.apply_pipeline_recovery_grouped_search_snapshots(*pinned,manifest,observations,**kw,
                    expected_manifest_fingerprint=manifest["grouped_search_manifest_fingerprint"],captured_at=NEW_DEADLINE)
                self.assertEqual(actual["choices"],updated);self.assertEqual(actual["worksheet"],ready)
                self.assertEqual(list(actual["native_receipts"].values()),receipts)
                self.assertEqual(sum(len(row["pending_question_ids"]) for row in ready["cases"]),15)
                self.assertFalse(actual["execution_authorized"]);self.assertFalse(actual["search_freshness_authenticated"])
                self.assertEqual(actual["source_reads"],0)
                compact=lambda x:len(json.dumps(x,sort_keys=True,separators=(",",":")).encode())
                self.assertLess(compact(observations),compact(maps))
        group=manifest["groups"][0]["group_id"];good={g["group_id"]:[] for g in manifest["groups"]}
        pin=manifest["grouped_search_manifest_fingerprint"]
        for observations,captured in ((dict(good,alien=[]),NEW_DEADLINE),({group:[]},NEW_DEADLINE),
              (dict(good,**{group:None}),NEW_DEADLINE),(good,"2026-12-29T00:00:00Z")):
            with self.assertRaises(ValueError):r.apply_pipeline_recovery_grouped_search_snapshots(*pinned,manifest,observations,**kw,
                expected_manifest_fingerprint=pin,captured_at=captured)
        changed=copy.deepcopy(choices);changed[0]["round_options"]["max_queries"]=1
        with self.assertRaises(ValueError):r.apply_pipeline_recovery_grouped_search_snapshots(b,c,j,prior,changed,manifest,good,**kw,
            expected_manifest_fingerprint=pin,captured_at=NEW_DEADLINE)
        different=copy.deepcopy(choices);different[0]["assessment_as_of"]="2026-12-29T00:00:00Z"
        shifted=r.prepare_pipeline_recovery_grouped_search_manifest(b,c,j,prior,different,**kw)
        self.assertEqual((shifted["consumer_query_count"],shifted["physical_group_count"]),(6,4))
        held=copy.deepcopy(choices);held[0]["round_options"]["max_queries"]=-1
        partial=r.prepare_pipeline_recovery_grouped_search_manifest(b,c,j,prior,held,**kw)
        self.assertEqual((partial["consumer_query_count"],partial["physical_group_count"]),(4,2))
        self.assertEqual(partial["case_dispositions"][0]["status"],"RECOVERY_NEXT_ERROR")

    def test_grouped_search_existing_pipeline_file_cli(self):
        import json,pathlib,subprocess,sys,tempfile
        import execution_evidence as evidence
        b,c,j,prior,choices,kw=self.fixture();common=dict(cases=c,expected_journal_fingerprint=kw["expected_journal_fingerprint"],prior=prior,expected_prior_fingerprint=kw["expected_prior_fingerprint"],choices=choices)
        manifest=r.prepare_pipeline_recovery_grouped_search_manifest(b,c,j,prior,choices,**kw)
        observations={g["group_id"]:[dict(kind="web",url=f"https://fixture.example/group/{i}")] for i,g in enumerate(manifest["groups"])}
        expected=r.apply_pipeline_recovery_grouped_search_snapshots(b,c,j,prior,choices,manifest,observations,**kw,expected_manifest_fingerprint=manifest["grouped_search_manifest_fingerprint"],captured_at=NEW_DEADLINE)
        case_a=dict(common,operation="recovery_grouped_search_manifest")
        case_b=dict(common,operation="recovery_grouped_search_intake",manifest=manifest,observations=observations,expected_manifest_fingerprint=manifest["grouped_search_manifest_fingerprint"],captured_at=NEW_DEADLINE)
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);ledger=root/"ledger";journal=root/"journal";ledger.write_bytes(b);journal.write_text(json.dumps(j));ledger.chmod(0o600);journal.chmod(0o600);prior_bytes=journal.read_bytes()
            def invoke(name,obj,extra=()):
                f=root/(name+".input");out=root/(name+".output");f.write_text(json.dumps(obj));f.chmod(0o600)
                cmd=[sys.executable,str(pathlib.Path(evidence.__file__).resolve()),"--ledger",str(ledger),"--ledger-sha256",sha(b),"--case",str(f),"--case-sha256",sha(f.read_bytes()),"--as-of",j["as_of"],"--workbench-pipeline","--pipeline-journal",str(journal),"--pipeline-journal-sha256",sha(prior_bytes),"--output",str(out),*extra]
                return subprocess.run(cmd,capture_output=True,text=True,timeout=30),out
            for name,case,wanted in (("manifest",case_a,manifest),("intake",case_b,expected)):
                with self.subTest(name=name):
                    pr,out=invoke(name,case);self.assertTrue(out.exists(),pr.stderr);self.assertEqual(json.loads(out.read_text()),wanted);self.assertEqual(out.stat().st_mode&0o777,0o600)
                    summary=json.loads(pr.stdout);self.assertEqual((summary["physical_group_count"],summary["consumer_query_count"]),(2,6));self.assertFalse(summary["execution_authorized"])
                    self.assertEqual(pr.returncode,0 if name=="manifest" else int(any(expected["worksheet"].get(k) for k in ("intake_error_count","missing_group_count","held_case_count","next_error_count"))),pr.stderr)
                    pr,no=invoke(name+"-journal",case,("--pipeline-journal-only",));self.assertEqual(pr.returncode,2);self.assertFalse(no.exists())
            pr,out=invoke("no-work",dict(case_a,choices=expected["choices"]));self.assertEqual(pr.returncode,0,pr.stderr);self.assertEqual(json.loads(pr.stdout)["status"],"NO_SEARCH_REQUIRED")
            held=copy.deepcopy(case_a);held["choices"][0]["round_options"]["max_queries"]=-1
            pr,out=invoke("partial",held);self.assertEqual(pr.returncode,1,pr.stderr);self.assertTrue(out.exists());self.assertEqual(json.loads(pr.stdout)["next_error_count"],1)
            pr,out=invoke("bad-pin",dict(case_b,expected_manifest_fingerprint="0"*64));self.assertNotEqual(pr.returncode,0);self.assertFalse(out.exists())
            failed=copy.deepcopy(observations);failed[manifest["groups"][0]["group_id"]]=dict(rows=[],error="Synthetic source failure")
            failure_expected=r.apply_pipeline_recovery_grouped_search_snapshots(b,c,j,prior,choices,manifest,failed,**kw,
                expected_manifest_fingerprint=manifest["grouped_search_manifest_fingerprint"],captured_at=NEW_DEADLINE)
            pr,out=invoke("failed-group",dict(case_b,observations=failed))
            self.assertEqual(pr.returncode,1,pr.stderr);self.assertEqual(json.loads(out.read_text()),failure_expected)
            summary=json.loads(pr.stdout);self.assertEqual(summary["search_error_consumer_count"],3)
            self.assertIn(summary["status"],("SEARCH_ERRORS_RETAINED","PARTIAL_OR_HELD"))
            self.assertEqual(journal.read_bytes(),prior_bytes);self.assertEqual(ledger.read_bytes(),b)

    def test_grouped_intake_references_exact_existing_files(self):
        import hashlib,json,pathlib,subprocess,sys,tempfile,os
        import execution_evidence as evidence
        b,c,j,prior,choices,kw=self.fixture();common=dict(cases=c,expected_journal_fingerprint=kw["expected_journal_fingerprint"],prior=prior,expected_prior_fingerprint=kw["expected_prior_fingerprint"],choices=choices)
        original=dict(common,operation="recovery_grouped_search_manifest")
        manifest=r.prepare_pipeline_recovery_grouped_search_manifest(b,c,j,prior,choices,**kw)
        observations={g["group_id"]:[dict(kind="web",url=f"https://fixture.example/group/{i}")] if i==0 else [None,{}] for i,g in enumerate(manifest["groups"])}
        delta=dict(observations=observations,expected_manifest_fingerprint=manifest["grouped_search_manifest_fingerprint"],captured_at=NEW_DEADLINE)
        expected=r.apply_pipeline_recovery_grouped_search_snapshots(b,c,j,prior,choices,manifest,observations,**kw,expected_manifest_fingerprint=delta["expected_manifest_fingerprint"],captured_at=NEW_DEADLINE)
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            def write(name,raw):
                f=root/name;f.write_bytes(raw);f.chmod(0o600);return f
            def enc(obj):return json.dumps(obj,sort_keys=True,separators=(",",":")).encode()
            ledger=write("ledger",b);journal=write("journal",enc(j));case=write("case",enc(original));receipt=write("receipt",enc(manifest));df=write("delta",enc(delta))
            originals={p:p.read_bytes() for p in (ledger,journal,case,receipt,df)}
            manual=enc(dict(original,operation="recovery_grouped_search_intake",manifest=manifest,**delta));self.assertLess(len(df.read_bytes())*20,len(manual))
            def run(name,*,cfile=case,mfile=receipt,dfile=df,case_hash=None,manifest_hash=None,delta_hash=None,extra=(),out=None):
                out=out or root/name
                cmd=[sys.executable,str(pathlib.Path(evidence.__file__).resolve()),"--ledger",str(ledger),"--ledger-sha256",sha(b),"--case",str(cfile),"--case-sha256",case_hash or sha(case.read_bytes()),"--as-of",j["as_of"],"--workbench-pipeline","--pipeline-journal",str(journal),"--pipeline-journal-sha256",sha(journal.read_bytes()),"--output",str(out),"--grouped-search-manifest-file",str(mfile),"--grouped-search-manifest-sha256",manifest_hash or sha(receipt.read_bytes()),"--grouped-search-delta-file",str(dfile),"--grouped-search-delta-sha256",delta_hash or sha(df.read_bytes()),*extra]
                return subprocess.run(cmd,capture_output=True,text=True,timeout=15),out
            pr,out=run("result");self.assertTrue(out.exists(),pr.stderr);self.assertEqual(json.loads(out.read_text()),expected);self.assertEqual(out.stat().st_mode&0o777,0o600)
            summary=json.loads(pr.stdout);self.assertEqual(summary["original_case_sha256"],sha(case.read_bytes()));self.assertEqual(summary["manifest_file_sha256"],sha(receipt.read_bytes()));self.assertEqual(summary["delta_file_sha256"],sha(df.read_bytes()))
            for name,opt in (("wrong-case",dict(case_hash="0"*64)),("wrong-manifest",dict(manifest_hash="0"*64)),("wrong-delta",dict(delta_hash="0"*64)),("journal-only",dict(extra=("--pipeline-journal-only",)))):
                pr,no=run(name,**opt);self.assertNotEqual(pr.returncode,0);self.assertFalse(no.exists())
            linked=root/"link";linked.symlink_to(receipt);pr,no=run("linked",mfile=linked);self.assertNotEqual(pr.returncode,0);self.assertFalse(no.exists())
            fifo=root/"fifo";os.mkfifo(fifo,0o600);pr,no=run("pipe",dfile=fifo);self.assertNotEqual(pr.returncode,0);self.assertFalse(no.exists())
            df.chmod(0o644);pr,no=run("public");self.assertNotEqual(pr.returncode,0);self.assertFalse(no.exists());df.chmod(0o600)
            pr,no=run("alias",out=receipt);self.assertNotEqual(pr.returncode,0)
            for p,raw in originals.items():self.assertEqual(p.read_bytes(),raw)

    def test_grouped_search_preserves_failed_and_partial_diagnostic_observations(self):
        from datetime import datetime
        from http.client import BadStatusLine
        from unittest.mock import patch
        from execution_workbench_queries import search
        class Fixed(datetime):
            @classmethod
            def now(cls,tz=None):return cls.fromisoformat(NEW_DEADLINE.replace("Z","+00:00"))
        b,c,j,prior,choices,kw=self.fixture();pinned=(b,c,j,prior,choices)
        m=r.prepare_pipeline_recovery_grouped_search_manifest(*pinned,**kw);pin=m["grouped_search_manifest_fingerprint"]
        nxt=r.prepare_pipeline_recovery_next(*pinned,expected_ledger_sha256=kw["expected_ledger_sha256"],expected_journal_fingerprint=kw["expected_journal_fingerprint"],expected_recovery_checkpoint_fingerprint=kw["expected_prior_fingerprint"])
        bad=m["groups"][1]["phrase"];good=[dict(kind="web",url="https://fixture.example/good",title="Fixture")];partial=[dict(kind="web",url="https://fixture.example/partial",title="Fixture"),None]
        for mode in ("oserror","http","partial","empty"):
            with self.subTest(mode=mode):
                calls=[]
                class ErrorReader:
                    def search(self,item):
                        calls.append(dict(item))
                        if item["phrase"]==bad:
                            if mode=="http":raise BadStatusLine("PRIVATE_REMOTE_BYTES_OMITTED")
                            if mode=="empty":return []
                            raise OSError("Fixture unavailable")
                        return good
                class PartialReader:
                    def search(self,item):raise AssertionError("native diagnostic adapter expected")
                    def search_with_diagnostics(self,item):
                        calls.append(dict(item));return (partial,"Fixture partial provider failure") if item["phrase"]==bad else (good,None)
                manual=copy.deepcopy(choices);receipts={}
                with patch("execution_workbench_queries.datetime",Fixed):
                    for ch,row in zip(manual,nxt["cases"]):
                        pv=row["preview"];receipt=search(pv["active_request"],pv["query_plan"],reader=PartialReader() if mode=="partial" else ErrorReader(),capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT")
                        ch["round_options"]["search_result"]=receipt;receipts[ch["case_id"]]=receipt
                ready=r.prepare_pipeline_recovery_action_worksheet(b,c,j,prior,manual,**kw)
                diagnostics={"oserror":"Fixture unavailable","http":"HTTP_TRANSPORT_FAILURE: BadStatusLine","partial":"Fixture partial provider failure"}
                obs={g["group_id"]:good if g["phrase"]!=bad else [] if mode=="empty" else dict(rows=partial if mode=="partial" else [],error=diagnostics[mode]) for g in m["groups"]}
                actual=r.apply_pipeline_recovery_grouped_search_snapshots(*pinned,m,obs,**kw,expected_manifest_fingerprint=pin,captured_at=NEW_DEADLINE)
                self.assertEqual(actual["native_receipts"],receipts);self.assertEqual(actual["choices"],manual);self.assertEqual(actual["worksheet"],ready)
                errors=[q for rec in actual["native_receipts"].values() for q in rec["queries"] if q["error"] is not None]
                self.assertEqual(len(errors),0 if mode=="empty" else 3);self.assertEqual(sum(len(x["pending_question_ids"]) for x in ready["cases"]),15)
                self.assertEqual(sum(len(x["native"]["fresh_source_urls"]) for x in ready["cases"]),6 if mode=="partial" else 3)
                self.assertFalse(actual["execution_authorized"]);self.assertFalse(actual["search_freshness_authenticated"]);self.assertEqual(actual["source_reads"],0)
                self.assertEqual(len(calls),6);self.assertTrue(all("PRIVATE_REMOTE_BYTES_OMITTED" not in q["error"] for q in errors))
                if mode=="partial":
                    self.assertTrue(all(q["invalid_row_count"]==1 and len(q["hits"])==1 for q in errors))
                    case=dict(operation="recovery_grouped_search_intake",cases=c,prior=prior,expected_prior_fingerprint=kw["expected_prior_fingerprint"],expected_journal_fingerprint=kw["expected_journal_fingerprint"],choices=choices,manifest=m,observations=obs,expected_manifest_fingerprint=pin,captured_at=NEW_DEADLINE)
                    self.assertEqual(p.dispatch_pipeline(b,case,j,expected_ledger_sha256=sha(b),as_of=j["as_of"])["recovery_artifact"],actual)
        base={g["group_id"]:[] for g in m["groups"]};gid=m["groups"][0]["group_id"]
        for invalid in (None,{"rows":[]},{"rows":[],"error":""},{"rows":[],"error":"  "},{"rows":[],"error":"x"*181},{"rows":[],"error":3},{"rows":None,"error":"x"},{"rows":[],"error":"x","acquisition":{}},{"rows":[],"error":"x","unexpected":False}):
            with self.assertRaises(ValueError):r.apply_pipeline_recovery_grouped_search_snapshots(*pinned,m,dict(base,**{gid:invalid}),**kw,expected_manifest_fingerprint=pin,captured_at=NEW_DEADLINE)

    def test_common_capture_opt_in_reuses_compatible_unequal_cutoffs(self):
        import json
        b,c,j,prior,choices,kw=self.fixture();dates=["2026-12-28T01:00:00Z","2026-12-28T02:00:00Z","2026-12-28T03:00:00Z"]
        for ch,at in zip(choices,dates):ch["assessment_as_of"]=at
        pinned=(b,c,j,prior,choices);common=dates[0]
        old=r.prepare_pipeline_recovery_grouped_search_manifest(*pinned,**kw)
        self.assertEqual((old["consumer_query_count"],old["physical_group_count"]),(6,6))
        key=lambda g:(g["origin"],g["kind"],g["phrase"])
        pool={k:[dict(kind="web",url=f"https://fixture.example/shared/{i}",title="Controlled fixture",snippet="Untrusted lead")] for i,k in enumerate(dict.fromkeys(key(g) for g in old["groups"]))}
        raw={g["group_id"]:pool[key(g)] for g in old["groups"]}
        before=r.apply_pipeline_recovery_grouped_search_snapshots(*pinned,old,raw,**kw,expected_manifest_fingerprint=old["grouped_search_manifest_fingerprint"],captured_at=common)
        new=r.prepare_pipeline_recovery_grouped_search_manifest(*pinned,**kw,common_captured_at=common)
        self.assertEqual((new["consumer_query_count"],new["physical_group_count"]),(6,2));self.assertEqual(new["common_captured_at"],common)
        self.assertNotEqual(new["protocol"],old["protocol"]);self.assertEqual(new["case_dispositions"],old["case_dispositions"])
        for g in new["groups"]:self.assertEqual({x["assessment_as_of"] for x in g["consumers"]},set(dates))
        obs={g["group_id"]:pool[key(g)] for g in new["groups"]};pin=new["grouped_search_manifest_fingerprint"]
        after=r.apply_pipeline_recovery_grouped_search_snapshots(*pinned,new,obs,**kw,expected_manifest_fingerprint=pin,captured_at=common,common_captured_at=common)
        for k in ("native_receipts","choices","worksheet"):self.assertEqual(after[k],before[k])
        self.assertEqual(len(after["native_receipts"]),3);self.assertEqual(sum(len(row["pending_question_ids"]) for row in after["worksheet"]["cases"]),15)
        self.assertFalse(after["execution_authorized"]);self.assertFalse(after["search_freshness_authenticated"])
        self.assertLess(len(json.dumps(obs)),len(json.dumps(raw)))
        self.assertEqual(r.prepare_pipeline_recovery_grouped_search_manifest(*pinned,**kw),old)
        with self.assertRaises(ValueError):r.prepare_pipeline_recovery_grouped_search_manifest(*pinned,**kw,common_captured_at="2026-12-28T01:00:01Z")
        for at,committed in (("2026-12-28T00:59:59Z",common),("2026-12-28T01:00:01Z",common),(common,None),(common,"2026-12-28T00:59:59Z")):
            with self.assertRaises(ValueError):r.apply_pipeline_recovery_grouped_search_snapshots(*pinned,new,obs,**kw,expected_manifest_fingerprint=pin,captured_at=at,common_captured_at=committed)
        case=dict(operation="recovery_grouped_search_manifest",cases=c,prior=prior,expected_prior_fingerprint=kw["expected_prior_fingerprint"],expected_journal_fingerprint=kw["expected_journal_fingerprint"],choices=choices,common_captured_at=common)
        self.assertEqual(p.dispatch_pipeline(b,case,j,expected_ledger_sha256=sha(b),as_of=j["as_of"])["recovery_artifact"],new)
        intake=dict(case,operation="recovery_grouped_search_intake",manifest=new,observations=obs,expected_manifest_fingerprint=pin,captured_at=common)
        self.assertEqual(p.dispatch_pipeline(b,intake,j,expected_ledger_sha256=sha(b),as_of=j["as_of"])["recovery_artifact"],after)

