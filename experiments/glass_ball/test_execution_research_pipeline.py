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
