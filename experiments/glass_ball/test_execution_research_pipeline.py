"""Persisted whole-pipeline synthetic controls, not commercial evidence."""
import copy
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import execution_evidence as e
import execution_research_pipeline as p
import execution_workbench_source_population as sp
import execution_workbench_sources as s
from test_execution_intake import raw,sha
from test_execution_workbench_handoff_batch import fixture,NOW
from test_execution_workbench_source_population import captures,Reader

CAPTURED="2026-12-26T13:00:00Z"
RECHECK="2026-12-27T16:00:00Z"
BODY="Synthetic operator terms. Context only."


def setup(*,partial=False):
    b,cases=fixture()
    handoff=e.prepare_workbench_handoff_batch(b,cases,expected_ledger_sha256=sha(b),as_of=NOW)
    selected=handoff["cases"][:2] if partial else handoff["cases"]
    selections=[dict(case_id=r["case_id"],directives=r["result"]["candidate_directives"])
                for r in selected]
    return b,cases,handoff,selections


def start(b,cases,handoff,selections):
    return p.start_research_pipeline(b,cases,handoff,selections,expected_ledger_sha256=sha(b),
        expected_handoff_batch_fingerprint=handoff["batch_fingerprint"],as_of=NOW)


def snapshot_rows(view,reader):
    return captures(view["bridge"]["source_plan"],reader)


def append_snap(b,cases,view,rows):
    journal=json.loads(raw(view["journal"]))
    return p.append_pipeline_snapshots(b,cases,journal,rows,expected_ledger_sha256=sha(b),
        expected_journal_fingerprint=journal["journal_fingerprint"],captured_at=CAPTURED)


def submissions(population):
    classes=["SUPPORTS_CONTEXT","CONTRADICTS","PARTIAL","UNKNOWN"]
    out=[]
    for index,r in enumerate(population["cases"]):
        c=r["collection"]
        if not c or not c["review_items"]:continue
        item=c["review_items"][0]
        out.append(dict(case_id=r["case_id"],notes=[dict(review_id=item["review_id"],quote="Synthetic operator terms.",
            classification=classes[index],claim="Fixture context",decision_effect="Retain unresolved scope")],recheck_by=RECHECK))
    return out


class PipelineJournal(unittest.TestCase):
    def test_restart_all_stage_canonical_manual_comparator(self):
        for partial in (False,True):
            b,cases,handoff,selections=setup(partial=partial)
            bridge=e.prepare_handoff_source_population(b,cases,handoff,selections,expected_ledger_sha256=sha(b),
                expected_handoff_batch_fingerprint=handoff["batch_fingerprint"],as_of=NOW)
            plan=bridge["source_plan"]
            values={g["url"]:BODY for g in plan["groups"]}
            values[plan["groups"][-1]["url"]]=None
            controlled=Reader(values)
            with patch.object(e.json,"loads",wraps=e.json.loads) as parser:
                first=start(b,cases,handoff,selections)
            self.assertEqual(sum(x.args[0] is b for x in parser.call_args_list),1)
            self.assertEqual(first["bridge"],bridge)
            rows=snapshot_rows(first,controlled)
            pop=sp.import_source_population_snapshots(bridge["source_cases"],plan,rows,
                expected_plan_fingerprint=plan["plan_fingerprint"],captured_at=CAPTURED)
            ws=sp.prepare_source_population_review(bridge["source_cases"],plan,pop,
                expected_population_fingerprint=pop["population_fingerprint"])
            second=append_snap(b,cases,first,rows)
            self.assertEqual(second["population"],pop)
            self.assertEqual(second["worksheet"],ws)
            subs=submissions(pop)
            manual=sp.apply_source_population_review(bridge["source_cases"],plan,pop,ws,subs,
                expected_population_fingerprint=pop["population_fingerprint"],expected_worksheet_fingerprint=ws["worksheet_fingerprint"])
            journal=json.loads(raw(second["journal"]))
            with patch.object(e.json,"loads",wraps=e.json.loads) as parser:
                final=p.append_pipeline_reviews(b,cases,journal,subs,expected_ledger_sha256=sha(b),
                    expected_journal_fingerprint=journal["journal_fingerprint"])
            self.assertEqual(sum(x.args[0] is b for x in parser.call_args_list),1)
            self.assertEqual(final["intake"],manual)
            self.assertEqual(sum(len(r["pending_question_ids"]) for r in final["cases"]),20)
            self.assertEqual(final["awaiting_selection_count"],2 if partial else 0)
            self.assertEqual(final["source_reads"],0)
            self.assertFalse(final["execution_authorized"])
            self.assertFalse(final["independent_review_authenticated"])
            self.assertEqual(first["journal"]["events"],final["journal"]["events"][:1])
            self.assertEqual(second["journal"]["events"],final["journal"]["events"][:2])
            self.assertEqual(p.inspect_research_pipeline(b,cases,json.loads(raw(final["journal"])),
                expected_ledger_sha256=sha(b),expected_journal_fingerprint=final["journal"]["journal_fingerprint"]),final)

    def test_wrong_stage_rehashed_event_or_original_input_fail_closed(self):
        b,cases,handoff,selections=setup(partial=True)
        first=start(b,cases,handoff,selections)
        rows=snapshot_rows(first,Reader({g["url"]:BODY for g in first["bridge"]["source_plan"]["groups"]}))
        second=append_snap(b,cases,first,rows)
        actual=second["journal"]
        with self.assertRaises(ValueError):append_snap(b,cases,second,rows)
        with self.assertRaises(ValueError):
            p.append_pipeline_reviews(b,cases,first["journal"],[],expected_ledger_sha256=sha(b),
                expected_journal_fingerprint=first["journal"]["journal_fingerprint"])
        forged=copy.deepcopy(actual);event=forged["events"][-1]
        event["receipts"]["worksheet_fingerprint"]="0"*64
        event["event_fingerprint"]=p._fingerprint({k:v for k,v in event.items() if k!="event_fingerprint"})
        forged["journal_fingerprint"]=p._fingerprint({k:v for k,v in forged.items() if k!="journal_fingerprint"})
        with self.assertRaises(ValueError):
            p.inspect_research_pipeline(b,cases,forged,expected_ledger_sha256=sha(b),
                expected_journal_fingerprint=forged["journal_fingerprint"])
        modified=copy.deepcopy(cases);modified[0]["scope"]["objective"]="Changed"
        with self.assertRaises(ValueError):
            p.inspect_research_pipeline(b,modified,actual,expected_ledger_sha256=sha(b),
                expected_journal_fingerprint=actual["journal_fingerprint"])
        with self.assertRaises(ValueError):
            p.inspect_research_pipeline(b,cases,actual,expected_ledger_sha256=sha(b),
                expected_journal_fingerprint="0"*64)

    def test_no_selection_remains_explicit_and_does_not_fake_snapshot(self):
        b,cases,handoff,_=setup()
        view=start(b,cases,handoff,[])
        self.assertEqual(view["awaiting_selection_count"],4)
        self.assertEqual(view["next_action"],"AWAIT_EXPLICIT_SELECTION")
        self.assertEqual(view["source_reads"],0)
        with self.assertRaises(ValueError):append_snap(b,cases,view,[])

    def test_private_cli_restart_exact_bytes_and_no_clobber(self):
        b,cases,handoff,selections=setup()
        first=start(b,cases,handoff,selections)
        rows=snapshot_rows(first,Reader({g["url"]:BODY for g in first["bridge"]["source_plan"]["groups"]}))
        second=append_snap(b,cases,first,rows)
        subs=submissions(second["population"])
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);ledger=d/"ledger.json";ledger.write_bytes(b)
            def run(case,outname,prior=None,compact=True,file_pin=None,expected=0):
                cp=d/"input.json";cp.write_bytes(raw(case));out=d/outname
                cmd=[sys.executable,str(Path(e.__file__).resolve()),"--ledger",str(ledger),
                     "--ledger-sha256",sha(b),"--case",str(cp),"--case-sha256",sha(cp.read_bytes()),
                     "--as-of",NOW,"--workbench-pipeline","--output",str(out)]
                if compact:cmd.append("--pipeline-journal-only")
                if prior is not None:
                    cmd+=["--pipeline-journal",str(prior),"--pipeline-journal-sha256",file_pin or sha(prior.read_bytes())]
                proc=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(proc.returncode,expected,proc.stderr)
                if expected==0:
                    self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
                    return out,json.loads(out.read_bytes())
            a,j1=run(dict(operation="start",cases=cases,handoff=handoff,selections=selections,
                expected_handoff_batch_fingerprint=handoff["batch_fingerprint"]),"a.json")
            self.assertEqual(j1,first["journal"])
            manifest=dict(operation="import_snapshots",cases=cases,expected_journal_fingerprint=j1["journal_fingerprint"],
                          snapshots=rows,captured_at=CAPTURED)
            c,j2=run(manifest,"b.json",a);self.assertEqual(j2,second["journal"])
            run(manifest,"wrong.json",a,file_pin="0"*64,expected=1)
            self.assertFalse((d/"wrong.json").exists())
            prior_bytes=c.read_bytes();run(manifest,"b.json",a,expected=2)
            self.assertEqual(c.read_bytes(),prior_bytes)
            f,j3=run(dict(operation="apply_reviews",cases=cases,expected_journal_fingerprint=j2["journal_fingerprint"],
                submissions=subs),"c.json",c)
            _,view=run(dict(operation="inspect",cases=cases,expected_journal_fingerprint=j3["journal_fingerprint"]),
                       "view.json",f,compact=False)
            self.assertEqual(view,p.inspect_research_pipeline(b,cases,j3,expected_ledger_sha256=sha(b),
                expected_journal_fingerprint=j3["journal_fingerprint"]))
            first_case=view["intake"]["cases"][0]
            pending=first_case["result"]["source_review"]["unreviewed"][0]
            extra=dict(subs[0],notes=[dict(subs[0]["notes"][0],review_id=pending["review_id"],classification="CONTRADICTS")])
            manifest=dict(operation="resume_reviews",cases=cases,expected_journal_fingerprint=j3["journal_fingerprint"],
                expected_intake_fingerprint=view["intake"]["intake_fingerprint"],submissions=[extra])
            _,j4=run(manifest,"resume.json",f)
            expected=p.resume_pipeline_reviews(b,cases,j3,[extra],expected_ledger_sha256=sha(b),
                expected_journal_fingerprint=j3["journal_fingerprint"],expected_intake_fingerprint=view["intake"]["intake_fingerprint"])
            self.assertEqual(j4,expected["journal"])
            self.assertEqual(j4["events"][:3],j3["events"])
            _,pending=run(dict(operation="pending_review",cases=cases,expected_journal_fingerprint=j4["journal_fingerprint"]),
                          "pending.json",d/"resume.json",compact=False)
            self.assertEqual(pending,p.prepare_pipeline_pending_review(b,cases,j4,expected_ledger_sha256=sha(b),
                expected_journal_fingerprint=j4["journal_fingerprint"]))
            run(dict(operation="pending_review",cases=cases,expected_journal_fingerprint=j4["journal_fingerprint"]),
                "wrong_pending.json",d/"resume.json",compact=True,expected=2)
            self.assertFalse((d/"wrong_pending.json").exists())
            run(dict(manifest,expected_intake_fingerprint="0"*64),"wrong_resume.json",f,expected=1)
            self.assertFalse((d/"wrong_resume.json").exists())

    def test_resume_exact_pending_notes_and_retry_preserve_original_history(self):
        b,cases,handoff,selections=setup()
        first=start(b,cases,handoff,selections)
        rows=snapshot_rows(first,Reader({g["url"]:BODY for g in first["bridge"]["source_plan"]["groups"]}))
        second=append_snap(b,cases,first,rows)
        pop=second["population"];all_subs=submissions(pop)
        # One accepted partial note, one malformed review, two omitted cases.
        invalid=copy.deepcopy(all_subs[1]);invalid["notes"][0]["quote"]="Never present"
        initial=[all_subs[0],invalid]
        third=p.append_pipeline_reviews(b,cases,second["journal"],initial,
            expected_ledger_sha256=sha(b),expected_journal_fingerprint=second["journal_fingerprint"])
        self.assertEqual([r["status"] for r in third["cases"]],
                         ["PROVISIONAL_CONTEXT","REVIEW_ERROR","AWAITING_REVIEW","AWAITING_REVIEW"])
        old=third["intake"]["cases"][0]["result"]["source_review"]
        self.assertGreater(len(old["unreviewed"]),0)
        note=dict(all_subs[0]["notes"][0],review_id=old["unreviewed"][0]["review_id"],classification="CONTRADICTS")
        new=dict(all_subs[0],notes=[note])
        def resume(view,subs,pin=None):
            return p.resume_pipeline_reviews(b,cases,json.loads(raw(view["journal"])),subs,
                expected_ledger_sha256=sha(b),expected_journal_fingerprint=view["journal_fingerprint"],
                expected_intake_fingerprint=pin or view["intake"]["intake_fingerprint"])
        for bad in ([all_subs[0]],[dict(new,recheck_by="2026-12-28T16:00:00Z")],
                    [dict(new,notes=[dict(note,quote="Not present")])]):
            with self.assertRaises(ValueError):resume(third,bad)
        with self.assertRaises(ValueError):resume(third,[new],pin="0"*64)
        # Valid repair and absent case are recorded without touching fourth.
        fourth=resume(third,[new,all_subs[1],all_subs[2]])
        combined=[dict(all_subs[0],notes=all_subs[0]["notes"]+[note]),all_subs[1],all_subs[2]]
        bridge=second["bridge"];ws=second["worksheet"]
        manual=sp.apply_source_population_review(bridge["source_cases"],bridge["source_plan"],pop,ws,combined,
            expected_population_fingerprint=pop["population_fingerprint"],expected_worksheet_fingerprint=ws["worksheet_fingerprint"])
        self.assertEqual(fourth["intake"],manual)
        self.assertEqual(fourth["journal"]["events"][:3],third["journal"]["events"])
        self.assertEqual(fourth["intake"]["cases"][0]["result"]["source_review"]["reviewed"][:len(old["reviewed"])],old["reviewed"])
        self.assertEqual(fourth["awaiting_review_count"],1)
        self.assertEqual(sum(len(r["pending_question_ids"]) for r in fourth["cases"]),20)
        fifth=resume(fourth,[all_subs[3]])
        self.assertEqual(fifth["intake"]["cases"][:3],fourth["intake"]["cases"][:3])
        self.assertEqual(fifth["provisional_case_count"],4)
        self.assertFalse(fifth["independent_review_authenticated"])
        self.assertEqual(fifth["source_reads"],0)
        self.assertEqual(p.inspect_research_pipeline(b,cases,fifth["journal"],expected_ledger_sha256=sha(b),
            expected_journal_fingerprint=fifth["journal_fingerprint"]),fifth)
        forged=copy.deepcopy(fifth["journal"]);leaf=forged["events"][-1]
        leaf["payload"]["expected_intake_fingerprint"]="0"*64
        leaf["event_fingerprint"]=p._fingerprint({k:v for k,v in leaf.items() if k!="event_fingerprint"})
        forged["journal_fingerprint"]=p._fingerprint({k:v for k,v in forged.items() if k!="journal_fingerprint"})
        with self.assertRaises(ValueError):
            p.inspect_research_pipeline(b,cases,forged,expected_ledger_sha256=sha(b),
                expected_journal_fingerprint=forged["journal_fingerprint"])

    def test_resume_failure_does_not_erase_preexisting_valid_notes_and_missing_sources(self):
        b,cases,handoff,selections=setup()
        a=start(b,cases,handoff,selections)
        values={g["url"]:BODY for g in a["bridge"]["source_plan"]["groups"]}
        values[a["bridge"]["source_plan"]["groups"][-1]["url"]]=None
        bview=append_snap(b,cases,a,snapshot_rows(a,Reader(values)))
        subs=submissions(bview["population"])
        c=p.append_pipeline_reviews(b,cases,bview["journal"],subs[:1],expected_ledger_sha256=sha(b),
            expected_journal_fingerprint=bview["journal_fingerprint"])
        invalid=copy.deepcopy(subs[1]);invalid["notes"][0]["quote"]="unavailable text"
        d=p.resume_pipeline_reviews(b,cases,c["journal"],[invalid,subs[2]],
            expected_ledger_sha256=sha(b),expected_journal_fingerprint=c["journal_fingerprint"],
            expected_intake_fingerprint=c["intake"]["intake_fingerprint"])
        self.assertEqual(d["intake"]["cases"][0],c["intake"]["cases"][0])
        self.assertEqual(d["intake"]["cases"][1]["status"],"REVIEW_ERROR")
        self.assertEqual(d["intake"]["cases"][2]["status"],"PROVISIONAL_CONTEXT")
        self.assertEqual(d["missing_group_count"],1)
        self.assertEqual(d["journal"]["events"][:3],c["journal"]["events"])
        self.assertEqual(sum(len(r["pending_question_ids"]) for r in d["cases"]),20)

    def test_zero_reviewable_missing_sources_and_exhausted_resume_do_not_advertise_impossible_work(self):
        b,cases,handoff,selections=setup()
        a=start(b,cases,handoff,selections)
        values={g["url"]:None for g in a["bridge"]["source_plan"]["groups"]}
        second=append_snap(b,cases,a,snapshot_rows(a,Reader(values)))
        self.assertEqual(second["next_action"],"CONTINUE_UNRESOLVED_RESEARCH")
        third=p.append_pipeline_reviews(b,cases,second["journal"],[],expected_ledger_sha256=sha(b),
            expected_journal_fingerprint=second["journal_fingerprint"])
        self.assertEqual(third["awaiting_review_count"],4)
        self.assertEqual(third["missing_group_count"],2)
        self.assertEqual(third["next_action"],"CONTINUE_UNRESOLVED_RESEARCH")
        # Exact small configured boundary exercise: still leave remaining tasks visible.
        second=append_snap(b,cases,a,snapshot_rows(a,Reader({g["url"]:BODY for g in a["bridge"]["source_plan"]["groups"]})))
        subs=submissions(second["population"])
        third=p.append_pipeline_reviews(b,cases,second["journal"],subs[:1],expected_ledger_sha256=sha(b),
            expected_journal_fingerprint=second["journal_fingerprint"])
        with patch.object(p,"MAX_RESUMES",1):
            fourth=p.resume_pipeline_reviews(b,cases,third["journal"],subs[1:2],expected_ledger_sha256=sha(b),
                expected_journal_fingerprint=third["journal_fingerprint"],expected_intake_fingerprint=third["intake"]["intake_fingerprint"])
            self.assertEqual(fourth["awaiting_review_count"],2)
            self.assertEqual(fourth["next_action"],"CONTINUE_UNRESOLVED_RESEARCH")
            with self.assertRaises(ValueError):
                p.resume_pipeline_reviews(b,cases,fourth["journal"],subs[2:3],expected_ledger_sha256=sha(b),
                    expected_journal_fingerprint=fourth["journal_fingerprint"],expected_intake_fingerprint=fourth["intake"]["intake_fingerprint"])

    def test_replay_reuses_only_internally_verified_population_and_untouched_case_intakes(self):
        b,cases,handoff,selections=setup()
        first=start(b,cases,handoff,selections)
        second=append_snap(b,cases,first,snapshot_rows(first,Reader({g["url"]:BODY for g in first["bridge"]["source_plan"]["groups"]})))
        initial=submissions(second["population"])
        view=p.append_pipeline_reviews(b,cases,second["journal"],initial,expected_ledger_sha256=sha(b),
            expected_journal_fingerprint=second["journal_fingerprint"])
        merged=[]
        for sub in initial:
            r=next(r for r in view["intake"]["cases"] if r["case_id"]==sub["case_id"])
            extra=[dict(sub["notes"][0],review_id=i["review_id"]) for i in r["result"]["source_review"]["unreviewed"]]
            self.assertTrue(extra)
            merged.append(dict(sub,notes=sub["notes"]+extra))
            view=p.resume_pipeline_reviews(b,cases,view["journal"],[dict(sub,notes=extra)],
                expected_ledger_sha256=sha(b),expected_journal_fingerprint=view["journal_fingerprint"],
                expected_intake_fingerprint=view["intake"]["intake_fingerprint"])
        self.assertEqual(len(view["journal"]["events"]),7)
        bridge=second["bridge"];pop=second["population"];ws=second["worksheet"]
        manual=sp.apply_source_population_review(bridge["source_cases"],bridge["source_plan"],pop,ws,merged,
            expected_population_fingerprint=pop["population_fingerprint"],expected_worksheet_fingerprint=ws["worksheet_fingerprint"])
        self.assertEqual(view["intake"],manual)
        with patch.object(sp,"import_source_population_snapshots",wraps=sp.import_source_population_snapshots) as imports, \
                patch.object(s,"ingest_context",wraps=s.ingest_context) as ingests:
            replay=p.inspect_research_pipeline(b,cases,view["journal"],expected_ledger_sha256=sha(b),
                                              expected_journal_fingerprint=view["journal_fingerprint"])
        self.assertEqual(replay,view)
        self.assertEqual(imports.call_count,1)
        self.assertEqual(ingests.call_count,8)
        self.assertEqual(sum(len(r["pending_question_ids"]) for r in replay["cases"]),20)
        # Public surface must independently reconstruct the supplied exact
        # receipts, not reuse a prior pipeline's internal state.
        forged=copy.deepcopy(pop);forged["cases"][0]["collection"]["pages"][0]["text"]="Changed"
        forged["population_fingerprint"]=p._fingerprint({k:v for k,v in forged.items() if k!="population_fingerprint"})
        with self.assertRaises(ValueError):
            sp.apply_source_population_review(bridge["source_cases"],bridge["source_plan"],forged,ws,merged,
                expected_population_fingerprint=forged["population_fingerprint"],expected_worksheet_fingerprint=ws["worksheet_fingerprint"])

    def test_pending_only_worksheet_exact_scope_partition_and_no_repeated_body(self):
        b,cases,h,selections=setup()
        a=start(b,cases,h,selections)
        a=append_snap(b,cases,a,snapshot_rows(a,Reader({g["url"]:BODY for g in a["bridge"]["source_plan"]["groups"]})))
        first_url=a["worksheet"]["groups"][0]["url"]
        subs=[]
        for case in a["population"]["cases"]:
            notes=[dict(review_id=i["review_id"],quote="Synthetic operator terms.",
                        classification="SUPPORTS_CONTEXT",claim="Fixture",decision_effect="Retain scope")
                   for i in case["collection"]["review_items"] if i["url"]==first_url]
            subs.append(dict(case_id=case["case_id"],notes=notes,recheck_by=RECHECK))
        v=p.append_pipeline_reviews(b,cases,a["journal"],subs,expected_ledger_sha256=sha(b),
             expected_journal_fingerprint=a["journal_fingerprint"])
        out=p.prepare_pipeline_pending_review(b,cases,v["journal"],expected_ledger_sha256=sha(b),
             expected_journal_fingerprint=v["journal_fingerprint"])
        reviewed={(r["case_id"],i["review_id"]) for r in v["intake"]["cases"] for i in r["result"]["source_review"]["reviewed"]}
        baseline=[dict(g,obligations=[i for i in g["obligations"] if (i["case_id"],i["review_id"]) not in reviewed])
                  for g in a["worksheet"]["groups"]]
        baseline=[g for g in baseline if g["obligations"]]
        self.assertEqual(out["groups"],baseline)
        self.assertEqual((out["pending_review_obligation_count"],out["omitted_reviewed_obligation_count"]), (3,8))
        self.assertEqual(len(out["groups"]),1)
        self.assertEqual(sum(len(r["pending_question_ids"]) for r in out["cases"]),20)
        self.assertTrue(all(r["accepted_recheck_by"]==RECHECK for r in out["cases"]))
        self.assertFalse(out["execution_authorized"])
        self.assertEqual(out["source_reads"],0)
        self.assertEqual(out["journal_fingerprint"],v["journal_fingerprint"])

    def test_pending_only_missing_and_omitted_case_dont_disappear(self):
        b,cases,h,selections=setup(partial=True)
        a=start(b,cases,h,selections)
        values={g["url"]:BODY for g in a["bridge"]["source_plan"]["groups"]}
        values[a["bridge"]["source_plan"]["groups"][-1]["url"]]=None
        a=append_snap(b,cases,a,snapshot_rows(a,Reader(values)))
        out=p.prepare_pipeline_pending_review(b,cases,a["journal"],expected_ledger_sha256=sha(b),
             expected_journal_fingerprint=a["journal_fingerprint"])
        self.assertEqual(out["groups"],a["worksheet"]["groups"])
        self.assertEqual(out["missing_obligation_count"],a["worksheet"]["missing_obligation_count"])
        self.assertEqual(out["unassigned_pending_task_count"],a["worksheet"]["unassigned_pending_task_count"])
        self.assertEqual([r["status"] for r in out["cases"]][-2:],["AWAITING_EXPLICIT_SELECTION"]*2)
        self.assertEqual(sum(len(r["pending_question_ids"]) for r in out["cases"]),20)
        with self.assertRaises(ValueError):
            p.prepare_pipeline_pending_review(b,cases,a["journal"],expected_ledger_sha256=sha(b),expected_journal_fingerprint="0"*64)

    def test_pending_normalizes_existing_accepted_note_id_without_changing_raw_history(self):
        b,cases,h,selections=setup()
        a=start(b,cases,h,selections)
        a=append_snap(b,cases,a,snapshot_rows(a,Reader({g["url"]:BODY for g in a["bridge"]["source_plan"]["groups"]})))
        sub=submissions(a["population"])[0]
        original=sub["notes"][0]["review_id"]
        sub["notes"][0].update(review_id="  "+original+" ",classification="OUT_OF_SCOPE")
        v=p.append_pipeline_reviews(b,cases,a["journal"],[sub],expected_ledger_sha256=sha(b),
            expected_journal_fingerprint=a["journal_fingerprint"])
        self.assertEqual(v["intake"]["cases"][0]["status"],"PROVISIONAL_CONTEXT")
        w=p.prepare_pipeline_pending_review(b,cases,v["journal"],expected_ledger_sha256=sha(b),
            expected_journal_fingerprint=v["journal_fingerprint"])
        self.assertEqual(w["omitted_reviewed_obligation_count"],1)
        self.assertEqual(w["cases"][0]["accepted_review_ids"],["  "+original+" "])
        self.assertFalse(any(i["case_id"]==sub["case_id"] and i.get("review_id")==original
                             for g in w["groups"] for i in g["obligations"]))
