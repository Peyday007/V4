"""Controlled general CLI receipt confidentiality and interruption recovery."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from execution_workbench import build
from test_execution_workbench import request
from test_execution_workbench_incomplete_ready import origin,OPTIONS as QUERY_OPTIONS
from test_execution_workbench_atomic_receipt_cli import PATCHES as PRIVATE_PATCHES

ROOT=Path(__file__).resolve().parent
# Exercise the previous direct writer as well as the existing atomic publisher.
# Abort after a real half-write to whichever destination is used.
MIDWRITE=PRIVATE_PATCHES["midwrite"].replace("cli.main()",'''
from pathlib import Path
real_open=Path.open
def open_path(path,mode="r",*a,**kw):
    h=real_open(path,mode,*a,**kw)
    return Partial(h) if mode=="xb" else h
Path.open=open_path
cli.main()
''')
PATCHES=dict(PRIVATE_PATCHES,midwrite=MIDWRITE,normal="import execution_workbench_cli as cli; cli.main()")

def cases():
    q=request("Synthetic rental","Fixture buyer","Fixture rental")
    yield "build",dict(operation="build",request=q)
    q=request("Synthetic service","Fixture buyer","Fixture service")
    task=build(q)["next_tasks"][0]
    yield "prepare",dict(operation="prepare",request=q,directives=[dict(task_id=task["task_id"],alternative=None,urls=["https://fixture.example/terms"])])
    q,waves,_,_,r,_=origin("Synthetic license","permissions","error")
    yield "prepare_query_progress",dict(operation="prepare_query_progress",request=q,waves=waves,prior_rounds=[r],options=QUERY_OPTIONS)

def invoke(root,name,command,mode="normal",parent_path=None,setup=""):
    source=root/(name+".json");dst=root/(name+".out")
    raw=json.dumps(command).encode();source.write_bytes(raw)
    script=PATCHES[mode]
    # Compare the exact earlier CLI module, using the same dependencies and input.
    if parent_path:
        script=script.replace("import execution_workbench_cli as cli","import cli_parent as cli").replace("import os, execution_workbench_cli as cli","import os, cli_parent as cli").replace("import os, stat, execution_workbench_cli as cli","import os, stat, cli_parent as cli")
        prelude=("import sys, importlib.util; spec=importlib.util.spec_from_file_location('cli_parent',"+repr(str(parent_path))+"); "
                 "module=importlib.util.module_from_spec(spec); sys.modules['cli_parent']=module; spec.loader.exec_module(module)\n")
    else:prelude=""
    p=subprocess.run([sys.executable,"-c","import os; os.umask(0o022)\n"+prelude+setup+script,"--input",str(source),
        "--sha256",hashlib.sha256(raw).hexdigest(),"--output",str(dst)],cwd=ROOT,
        capture_output=True,text=True,timeout=30)
    return p,dst

class GeneralReceiptCLI(unittest.TestCase):
    def test_every_scoped_general_receipt_is_private_and_midwrite_never_publishes(self):
        for name,command in cases():
            with self.subTest(operation=name),TemporaryDirectory() as tmp:
                root=Path(tmp)
                p,normal=invoke(root,name+"-normal",command)
                self.assertEqual(p.returncode,0,p.stderr)
                self.assertEqual(normal.stat().st_mode&0o777,0o600)
                receipt=json.loads(normal.read_bytes())
                self.assertEqual(receipt["operation"],name)
                self.assertFalse(receipt["result"]["execution_authorized"])
                p,out=invoke(root,name+"-crash",command,"midwrite")
                self.assertEqual(p.returncode,47,p.stderr)
                self.assertFalse(out.exists(),"interrupted output must never become a partial receipt")
                p,out=invoke(root,name+"-retry",command)
                self.assertEqual(p.returncode,0,p.stderr)
                self.assertEqual(normal.read_bytes(),out.read_bytes())

    def test_postlink_race_and_sync_failure_keep_original_bytes(self):
        for name,command in cases():
            with self.subTest(operation=name),TemporaryDirectory() as tmp:
                root=Path(tmp)
                p,normal=invoke(root,"normal",command);self.assertEqual(p.returncode,0,p.stderr)
                p,out=invoke(root,"afterlink",command,"afterlink")
                self.assertEqual(p.returncode,48,p.stderr)
                self.assertEqual(out.read_bytes(),normal.read_bytes())
                self.assertEqual(out.stat().st_mode&0o777,0o600)
                p,out=invoke(root,"race",command,"race")
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertEqual(out.read_bytes(),b"independent competing receipt")
                p,out=invoke(root,"dirsync",command,"dirsync")
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertIn("inspect exact output before retry",p.stderr)
                self.assertEqual(out.read_bytes(),normal.read_bytes())
                self.assertEqual(out.stat().st_mode&0o777,0o600)


# These are controlled source packets, never commercial investigations.
FIXED_CLOCK="""
import execution_workbench_queries as query_module
import execution_workbench_sources as source_module
from test_execution_workbench_scope_replay_cost import FixedCaptureTime
query_module.datetime=FixedCaptureTime
source_module.datetime=FixedCaptureTime
"""
NO_PAGE="""
def unexpected_page(*a,**kw):raise AssertionError("page callback before exact source key validation")
source_module.ExactRoundSnapshotReader.read=unexpected_page
"""
NO_SEARCH="""
def unexpected_search(*a,**kw):raise AssertionError("repeat search after checkpoint recovery")
query_module._read_search_capture=unexpected_search
"""
PENDING_URL="https://fixture.example/cli-private-pending"
PENDING_BODY="Synthetic exact source body"
def pending_cases():
    from execution_workbench_round import preview
    from test_execution_workbench_round import OPTIONS
    def envelope(core,phrases):
        return dict(core,search_snapshots={p:[dict(kind="web",url=PENDING_URL)] for p in phrases},
                    source_snapshots={PENDING_URL:PENDING_BODY})
    for name in ("Synthetic equipment lease","Synthetic service coordination","Synthetic supply schedule"):
        q=request(name,"Fixture buyer","Fixture offer")
        core=dict(operation="research_round_snapshot",request=q,waves=[],directives=[],options=OPTIONS)
        yield "ordinary",envelope(core,preview(q,[],[],**OPTIONS)["search_phrases"])
    from test_execution_workbench_query_progress_bound import CASES,first,BUDGETS
    from execution_workbench_query_progress import prepare_query_progress
    for case in CASES:
        q,h,r,_,_=first(case)
        p=prepare_query_progress(q,h,[r],**BUDGETS)
        core=dict(operation="query_progress_round_snapshot",request=q,waves=h,prior_rounds=[r],
                  options=BUDGETS,expected_fingerprint=p["progress_fingerprint"])
        yield "bound",envelope(core,p["round_preview"]["search_phrases"])
    from test_execution_workbench_scope_replay_cost import CASES as SCOPE_CASES,inputs,OPTIONS as SCOPE_OPTIONS
    from execution_workbench_scope_adjudication import prepare_scope_research_round
    for case in SCOPE_CASES:
        args,a=inputs(case,"retrieve")
        base=prepare_scope_research_round(*args,a,**SCOPE_OPTIONS)
        link=base["criterion_links"][0]
        question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
        opts=dict(SCOPE_OPTIONS,cell_ids=[link["cell_id"]],max_queries=1,anchors=[dict(
            task_id=link["task_id"],alternative=link["alternative"],scope_anchor=args[0]["scope"]["business"],
            alternative_anchor=link["alternative"],intent=question)])
        p=prepare_scope_research_round(*args,a,**opts)
        core=dict(operation="scope_research_round_snapshot",**dict(zip(("request","waves","task_id","criteria","mappings"),args)),
                  assessments=a,options=opts,expected_fingerprint=p["scope_research_fingerprint"])
        yield "scope",envelope(core,p["round_preview"]["search_phrases"])
    from test_execution_workbench_gb1 import upstream,prepared,raw
    from execution_workbench_gb1 import start_gb1_checks
    from test_execution_workbench_queries import Search
    from unittest.mock import patch
    from test_execution_workbench_scope_replay_cost import FixedCaptureTime
    original=upstream();b,d=raw(original);q=prepared(original)["workbench_request"];cid="local:price"
    empty=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],association_key="GB1_CHECK_ID")
    blank=start_gb1_checks(b,d,q,[],[cid],directives=[],options=empty)
    tid=blank["checks"][cid]["task_id"];current=blank["round"]["active_request"]
    task=next(t for t in build(current)["tasks"] if t["task_id"]==tid)
    anchor=dict(check_id=cid,scope_anchor=current["scope"]["business"],intent=task["question"].split()[0])
    opts=dict(empty,max_queries=3,anchors=[anchor]);search=Search([dict(kind="web",url=PENDING_URL)])
    with patch("execution_workbench_queries.datetime",FixedCaptureTime):
        start_gb1_checks(b,d,q,[],[cid],directives=[],options=opts,search_reader=search,capture_search_only=True)
    core=dict(operation="gb1_check_round_snapshot",gb1_request_json=b.decode(),gb1_request_sha256=d,
              request=q,waves=[],check_ids=[cid],directives=[],options=opts)
    yield "selected",envelope(core,[x["phrase"] for x in search.calls])


class PendingSearchReceiptCLI(unittest.TestCase):
    def test_subprocess_preserves_exact_pending_search_and_resumes_without_second_search(self):
        from unittest.mock import patch
        from execution_workbench_cli import dispatch
        from execution_workbench_round import SearchReceiptPending
        from test_execution_workbench_scope_replay_cost import FixedCaptureTime
        for index,(route,valid) in enumerate(pending_cases()):
            with self.subTest(route=route,index=index),TemporaryDirectory() as tmp:
                root=Path(tmp);broken=dict(valid,source_snapshots={}) if index%2==0 else dict(valid,
                    source_snapshots={**valid["source_snapshots"],"https://fixture.example/unrequested":"Unrequested fixture"})
                with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                    with self.assertRaises(SearchReceiptPending) as original:dispatch(broken)
                    expected=dispatch(valid)
                p,out=invoke(root,"pending",broken,setup=FIXED_CLOCK+NO_PAGE)
                self.assertEqual(p.returncode,1,p.stderr)
                self.assertTrue(out.is_file(),"completed exact search must survive the process boundary")
                self.assertEqual(out.stat().st_mode&0o777,0o600)
                pending=json.loads(out.read_bytes())
                self.assertEqual(pending["protocol"],"goal5_offline_pending_search_receipt_v1")
                self.assertEqual(pending["operation"],broken["operation"])
                self.assertEqual(pending["input_sha256"],hashlib.sha256((root/"pending.json").read_bytes()).hexdigest())
                self.assertEqual(pending["status"],"SOURCE_COLLECTION_PENDING")
                self.assertFalse(pending["execution_authorized"]);self.assertNotIn("result",pending)
                self.assertEqual(pending["capture"],original.exception.capture)
                self.assertEqual(pending["reason"],original.exception.reason)
                self.assertEqual(pending["capture"]["round_preview"]["fresh_source_urls"],[PENDING_URL])
                self.assertNotIn(PENDING_URL,p.stderr);self.assertNotIn(PENDING_BODY,p.stderr);self.assertEqual(p.stdout,"")
                # An imported exact receipt must go back through the same checked operation.
                imported=dict(valid,search_result=pending["capture"]["search_result"])
                if route in ("ordinary","selected"):imported["search_snapshots"]={}
                else:imported.pop("search_snapshots")
                resumed,receipt=invoke(root,"resume",imported,setup=FIXED_CLOCK+NO_SEARCH)
                self.assertEqual(resumed.returncode,0,resumed.stderr)
                self.assertEqual(json.loads(receipt.read_bytes())["result"],expected)
                # A never-executed/invalid search is an ordinary failure, not a pending receipt.
                invalid=dict(valid,search_snapshots={})
                fail,absent=invoke(root,"invalid",invalid,setup=FIXED_CLOCK+NO_SEARCH+NO_PAGE)
                self.assertEqual(fail.returncode,2,fail.stderr);self.assertFalse(absent.exists())

    def test_pending_receipt_atomic_failure_paths_do_not_publish_false_completion(self):
        _,valid=next(pending_cases());broken=dict(valid,source_snapshots={})
        with TemporaryDirectory() as tmp:
            root=Path(tmp);p,normal=invoke(root,"normal",broken,setup=FIXED_CLOCK+NO_PAGE)
            self.assertEqual(p.returncode,1,p.stderr);exact=normal.read_bytes()
            for mode,exit_code in (("midwrite",47),("afterlink",48),("race",2),("dirsync",2)):
                with self.subTest(mode=mode):
                    p,out=invoke(root,mode,broken,mode,setup=FIXED_CLOCK+NO_PAGE)
                    self.assertEqual(p.returncode,exit_code,p.stderr)
                    if mode=="midwrite":self.assertFalse(out.exists())
                    elif mode=="race":self.assertEqual(out.read_bytes(),b"independent competing receipt")
                    else:
                        self.assertEqual(out.read_bytes(),exact)
                        self.assertEqual(out.stat().st_mode&0o777,0o600)
                        if mode=="dirsync":self.assertIn("inspect exact output before retry",p.stderr)
            p,out=invoke(root,"normal",broken,setup=FIXED_CLOCK+NO_PAGE)
            self.assertEqual(p.returncode,2,p.stderr);self.assertEqual(out.read_bytes(),exact)


def staged_cases():
    from execution_workbench_round import start,preview,complete
    from test_execution_workbench_round import OPTIONS,notes
    from test_execution_workbench_sources import Reader
    from test_execution_workbench_query_progress_bound import CASES,first,BUDGETS,PAGE
    from execution_workbench_query_progress import prepare_query_progress
    cached="https://fixture.example/retained-staged"
    for name in ("Synthetic device lease","Synthetic managed support","Synthetic term license"):
        q=request(name,"Fixture buyer","Fixture offer")
        task=build(q)["next_tasks"][0]
        prior=start(q,[],[dict(task_id=task["task_id"],alternative=None,urls=[cached])],
                    **OPTIONS,source_reader=Reader({cached:"Synthetic retained text"}))
        complete_prior=complete(prior,notes(prior),recheck_by="2027-01-01T00:00:00Z")
        q,h=complete_prior["next_request"],complete_prior["waves"]
        core=dict(request=q,waves=h,directives=[],options=OPTIONS)
        yield "ordinary",core,preview(q,h,[],**OPTIONS),cached,("fresh","cached","empty")
    for case in CASES:
        q,h,r,_,_=first(case)
        p=prepare_query_progress(q,h,[r],**BUDGETS)
        core=dict(request=q,waves=h,prior_rounds=[r],options=BUDGETS,expected_fingerprint=p["progress_fingerprint"])
        yield "bound",core,p["round_preview"],PAGE,("fresh","cached","empty")
    from test_execution_workbench_residual_fresh_progress import CASES as RESIDUAL_CASES,setup,opts,NEW
    for case in RESIDUAL_CASES:
        q,h,r,_=setup(case);opt=dict(opts(1),fresh_allocation_policy=NEW)
        p=prepare_query_progress(q,h,[r],**opt)
        core=dict(request=q,waves=h,prior_rounds=[r],options=opt,expected_fingerprint=p["progress_fingerprint"])
        yield "residual",core,p["round_preview"],None,("fresh","empty")


class StagedSearchCaptureCLI(unittest.TestCase):
    def test_one_checked_capture_command_replaces_exact_two_command_manual_stages(self):
        from unittest.mock import patch
        from execution_workbench_cli import dispatch
        from test_execution_workbench_scope_replay_cost import FixedCaptureTime
        from execution_intelligence import _fingerprint
        import execution_workbench_queries as queries
        for index,(route,core,preview,cached,modes) in enumerate(staged_cases()):
            for mode in modes:
                with self.subTest(route=route,index=index,mode=mode),TemporaryDirectory() as tmp:
                    root=Path(tmp)
                    hits=[] if mode=="empty" else [dict(kind="web",url=cached if mode=="cached" else PENDING_URL)]
                    snapshots={phrase:hits for phrase in preview["search_phrases"]}
                    self.assertTrue(snapshots)
                    old_search=dict(operation="search_snapshot",request=preview["active_request"],query_plan=preview["query_plan"],
                                    snapshots=snapshots,prior_waves=core["waves"])
                    ordinary=route=="ordinary"
                    capture=(dict(core,operation="research_round_snapshot",capture_search_only=True,
                                  search_snapshots=snapshots,source_snapshots={}) if ordinary else
                             dict(core,operation="capture_query_progress_search_snapshot",search_snapshots=snapshots))
                    with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                        raw=dispatch(old_search)
                        checked=dispatch(dict(core,operation="preview_research_round" if ordinary else "preview_query_progress_search_receipt",
                                              search_result=raw))
                        with patch("execution_workbench_round._collect_ready",side_effect=AssertionError("unexpected page collection")), \
                             patch.object(queries,"_read_search_capture",wraps=queries._read_search_capture) as calls:
                            actual=dispatch(capture)
                            self.assertEqual(calls.call_count,len(snapshots))
                        self.assertEqual(actual["search_result"],raw)
                        self.assertEqual(actual["round_preview"],checked if ordinary else checked["round_preview"])
                        if not ordinary:self.assertEqual(actual,checked)
                        self.assertFalse(actual["execution_authorized"])
                        self.assertEqual(actual["checkpoint_fingerprint"],_fingerprint({k:v for k,v in actual.items() if k!="checkpoint_fingerprint"}))
                        if mode!="fresh":self.assertFalse(actual["round_preview"]["fresh_source_urls"])
                        sources={url:PENDING_BODY for url in actual["round_preview"]["fresh_source_urls"]}
                        old_full=(dict(core,operation="research_round_snapshot",search_result=raw,search_snapshots={},source_snapshots=sources) if ordinary else
                                  dict(core,operation="query_progress_round_snapshot",search_result=raw,source_snapshots=sources))
                        self.assertEqual(dispatch(old_full),dispatch(dict(old_full,search_result=actual["search_result"])))
                        # Missing/surplus keys or page input never starts a capture.
                        invalid=[dict(capture,search_snapshots={}),dict(capture,search_snapshots={**snapshots,"unrequested":[]}),
                                 dict(capture,source_snapshots={PENDING_URL:PENDING_BODY})]
                        if not ordinary:invalid.append(dict(capture,expected_fingerprint="0"*64))
                        with patch.object(queries,"_read_search_capture",side_effect=AssertionError("unexpected query")) as reject, \
                             patch("execution_workbench_round._collect_ready",side_effect=AssertionError("unexpected collection")):
                            for bad in invalid:
                                with self.assertRaises(ValueError):dispatch(bad)
                            reject.assert_not_called()
                        if ordinary:
                            imported=dict(capture,search_result=raw,search_snapshots={})
                            with patch.object(queries,"_read_search_capture",side_effect=AssertionError("repeat search")):
                                self.assertEqual(dispatch(imported),actual)
                        if route=="residual":
                            with self.assertRaises(ValueError):dispatch(dict(old_search,prior_waves=[]))
                    # The normal intentional capture is an actual successful private local file command,
                    # not an engineered pending error, even with no hits or cache-only source keys.
                    p,out=invoke(root,"capture",capture,setup=FIXED_CLOCK+NO_PAGE)
                    self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(out.stat().st_mode&0o777,0o600)
                    self.assertEqual(json.loads(out.read_bytes())["result"],actual)


    def test_capture_neither_invents_fresh_acquisition_nor_claims_unexecuted_search(self):
        from unittest.mock import patch
        from execution_workbench_cli import dispatch
        from execution_workbench_query_progress import prepare_query_progress
        from test_execution_workbench_search_acquisition import REJECTED,OPTS,rounds
        from test_execution_workbench_search_diagnostics import Script,source_for,HIT
        from test_execution_workbench_search_refresh import RefreshReader
        q=request("Synthetic exact retry","Fixture buyer","Fixture offer")
        index,web=Script([[REJECTED]]),Script([[]]);reader=RefreshReader(source_for(index))
        with patch("market_sources.web_search",web):
            previous=rounds(q,[reader])
        options=dict(OPTS,retry_failed_searches=True)
        p=prepare_query_progress(q,[],previous,**options)
        self.assertTrue(p["explicit_search_refresh_query_ids"])
        attempt=dict(operation="capture_query_progress_search_snapshot",request=q,waves=[],prior_rounds=previous,
            options=options,expected_fingerprint=p["progress_fingerprint"],
            search_snapshots={phrase:[HIT] for phrase in p["round_preview"]["search_phrases"]})
        unexecuted=dict(operation="research_round_snapshot",request=q,waves=[],directives=[],
            options=dict(OPTS,max_queries=0,anchors=[]),capture_search_only=True,search_snapshots={},source_snapshots={})
        with patch("execution_workbench_queries._read_search_capture",side_effect=AssertionError("unexpected acquisition")) as queried:
            with self.assertRaisesRegex(ValueError,"refresh transport required"):dispatch(attempt)
            with self.assertRaisesRegex(ValueError,"nonempty query plan"):dispatch(unexecuted)
            queried.assert_not_called()
        self.assertEqual((len(index.calls),len(web.calls)),(1,1))

class UnusableReceiptDestinationCLI(unittest.TestCase):
    def test_unusable_output_refused_before_input_or_dispatch(self):
        # The actual command boundary must reject deterministic path failures
        # before reading even a valid fixture input or dispatching research.
        setup = """import execution_workbench_cli as cli
from pathlib import Path
def unexpected(*a,**kw):
    raise AssertionError("unexpected input read or dispatch")
Path.read_bytes = unexpected
cli.dispatch = unexpected
cli.main()
"""
        for index,(route,command) in enumerate(pending_cases()):
            for kind in ("existing","dangling","missing_parent"):
                with self.subTest(route=route,index=index,kind=kind),TemporaryDirectory() as tmp:
                    root=Path(tmp)
                    source=root/"input.json"
                    raw=json.dumps(command).encode()
                    source.write_bytes(raw)
                    output=root/"receipt.json"
                    if kind=="existing":
                        output.write_bytes(b"independent original")
                    elif kind=="dangling":
                        output.symlink_to(root/"untouched")
                    else:
                        output=root/"absent"/"receipt.json"
                    p=subprocess.run([sys.executable,"-c",setup,"--input",str(source),
                        "--sha256",hashlib.sha256(raw).hexdigest(),"--output",str(output)],
                        cwd=ROOT,capture_output=True,text=True,timeout=30)
                    self.assertEqual(p.returncode,2,p.stderr)
                    self.assertNotIn("unexpected input read or dispatch",p.stderr)
                    self.assertIn("parent directory must exist" if kind=="missing_parent"
                                  else "unused private receipt output path required",p.stderr)
                    self.assertEqual(source.read_bytes(),raw)
                    if kind=="existing":
                        self.assertEqual(output.read_bytes(),b"independent original")
                    elif kind=="dangling":
                        self.assertTrue(output.is_symlink())
                        self.assertFalse((root/"untouched").exists())
                    else:
                        self.assertFalse(output.parent.exists())


def resume_pending_file(root,name,original,pending,snapshots,*,setup="",parent_hash=None,map_hash=None):
    correction=root/(name+".sources");output=root/(name+".out")
    raw=json.dumps(snapshots).encode();correction.write_bytes(raw);correction.chmod(0o600)
    original.chmod(0o600)
    p=subprocess.run([sys.executable,"-c",setup+PATCHES["normal"],
        "--input",str(original),"--sha256",hashlib.sha256(original.read_bytes()).hexdigest(),
        "--pending-search-file",str(pending),"--pending-search-sha256",parent_hash or hashlib.sha256(pending.read_bytes()).hexdigest(),
        "--source-snapshots-file",str(correction),"--source-snapshots-sha256",map_hash or hashlib.sha256(raw).hexdigest(),
        "--output",str(output)],cwd=ROOT,capture_output=True,text=True,timeout=30)
    return p,output,correction


class OneCommandPendingRecoveryCLI(unittest.TestCase):
    def test_intentional_staged_capture_file_collects_without_envelope_edit(self):
        from unittest.mock import patch
        from execution_workbench_cli import dispatch
        from test_execution_workbench_scope_replay_cost import FixedCaptureTime
        from execution_intelligence import _fingerprint
        for index,(route,core,preview,cached,modes) in enumerate(staged_cases()):
            for mode in modes:
                with self.subTest(route=route,index=index,mode=mode),TemporaryDirectory() as tmp:
                    root=Path(tmp)
                    hits=[] if mode=="empty" else [dict(kind="web",url=cached if mode=="cached" else PENDING_URL)]
                    snapshots={p:hits for p in preview["search_phrases"]}
                    ordinary=route=="ordinary"
                    capture=(dict(core,operation="research_round_snapshot",capture_search_only=True,search_snapshots=snapshots,source_snapshots={}) if ordinary else
                             dict(core,operation="capture_query_progress_search_snapshot",search_snapshots=snapshots))
                    p,parent=invoke(root,"intentional",capture,setup=FIXED_CLOCK+NO_PAGE)
                    self.assertEqual(p.returncode,0,p.stderr)
                    original=root/"intentional.json";parent_bytes=parent.read_bytes();original_bytes=original.read_bytes()
                    wrapper=json.loads(parent_bytes);cap=wrapper["result"]
                    sources={u:PENDING_BODY for u in cap["round_preview"]["fresh_source_urls"]}
                    manual=(dict(core,operation="research_round_snapshot",search_result=cap["search_result"],search_snapshots={},source_snapshots=sources) if ordinary else
                            dict(core,operation="query_progress_round_snapshot",search_result=cap["search_result"],source_snapshots=sources))
                    with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                        expected=dispatch(manual)
                    previous=parent
                    if mode=="fresh" and index in (0,3,7):
                        p,previous,_=resume_pending_file(root,"again",original,parent,{},setup=FIXED_CLOCK+NO_SEARCH+NO_PAGE)
                        self.assertEqual(p.returncode,1,p.stderr)
                        second=json.loads(previous.read_bytes())
                        self.assertEqual(second["operation"],manual["operation"])
                        self.assertEqual(second["input_sha256"],wrapper["input_sha256"])
                        self.assertEqual(second["resume_provenance"]["original_operation"],capture["operation"])
                    p,out,correction=resume_pending_file(root,"collect",original,previous,sources,setup=FIXED_CLOCK+NO_SEARCH)
                    self.assertEqual(p.returncode,0,p.stderr)
                    result=json.loads(out.read_bytes())
                    self.assertEqual(result["result"],expected)
                    self.assertEqual(result["operation"],manual["operation"])
                    self.assertEqual(result["input_sha256"],wrapper["input_sha256"])
                    self.assertEqual(result["resume_provenance"],dict(original_operation=capture["operation"],
                        parent_search_receipt_sha256=hashlib.sha256(previous.read_bytes()).hexdigest(),
                        parent_receipt_protocol=json.loads(previous.read_bytes())["protocol"],
                        corrected_source_snapshots_sha256=hashlib.sha256(correction.read_bytes()).hexdigest(),
                        effective_command_fingerprint=_fingerprint(manual)))
                    self.assertEqual(original.read_bytes(),original_bytes);self.assertEqual(parent.read_bytes(),parent_bytes)
                    self.assertEqual(out.stat().st_mode&0o777,0o600)

    def test_original_import_is_preserved_and_foreign_receipt_is_refused(self):
        from unittest.mock import patch
        from execution_workbench_cli import dispatch
        from test_execution_workbench_scope_replay_cost import FixedCaptureTime
        variants=list(pending_cases());_,valid=variants[0];_,foreign=variants[1]
        with TemporaryDirectory() as tmp:
            root=Path(tmp);p,first=invoke(root,"first",dict(valid,source_snapshots={}),setup=FIXED_CLOCK+NO_PAGE)
            self.assertEqual(p.returncode,1,p.stderr)
            search=json.loads(first.read_bytes())["capture"]["search_result"]
            imported=dict(valid,search_snapshots={},search_result=search,source_snapshots={})
            p,pending=invoke(root,"imported",imported,setup=FIXED_CLOCK+NO_SEARCH+NO_PAGE)
            self.assertEqual(p.returncode,1,p.stderr)
            original=root/"imported.json"
            p,out,_=resume_pending_file(root,"fixed",original,pending,valid["source_snapshots"],setup=FIXED_CLOCK+NO_SEARCH)
            self.assertEqual(p.returncode,0,p.stderr)
            with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                expected=dispatch(dict(imported,source_snapshots=valid["source_snapshots"]))
            self.assertEqual(json.loads(out.read_bytes())["result"],expected)
            p,other=invoke(root,"other",dict(foreign,source_snapshots={}),setup=FIXED_CLOCK+NO_PAGE)
            self.assertEqual(p.returncode,1,p.stderr)
            forged=json.loads(other.read_bytes());forged["input_sha256"]=hashlib.sha256(original.read_bytes()).hexdigest()
            other=root/"foreign-rebound";other.write_text(json.dumps(forged));other.chmod(0o600)
            p,out,_=resume_pending_file(root,"reject",original,other,valid["source_snapshots"],setup=FIXED_CLOCK+NO_SEARCH+NO_PAGE)
            self.assertEqual(p.returncode,2,p.stderr);self.assertFalse(out.exists())

    def test_actual_private_pending_to_complete_without_manual_envelope_edit(self):
        from unittest.mock import patch
        from execution_workbench_cli import dispatch
        from test_execution_workbench_scope_replay_cost import FixedCaptureTime
        from execution_intelligence import _fingerprint
        for index,(route,valid) in enumerate(pending_cases()):
            with self.subTest(route=route,index=index),TemporaryDirectory() as tmp:
                root=Path(tmp)
                broken=dict(valid,source_snapshots={})
                p,pending=invoke(root,"original",broken,setup=FIXED_CLOCK+NO_PAGE)
                self.assertEqual(p.returncode,1,p.stderr)
                original=root/"original.json";original_bytes=original.read_bytes();pending_bytes=pending.read_bytes()
                parent=json.loads(pending_bytes);search=parent["capture"]["search_result"]
                manual=dict(valid,search_result=search)
                if route in ("ordinary","selected"):manual["search_snapshots"]={}
                else:manual.pop("search_snapshots")
                with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                    expected=dispatch(manual)
                # A second valid pending result is not a completed round or an
                # invitation to repeat search. Its parent is replaceable, the
                # original exact input remains the same.
                p,again,correction=resume_pending_file(root,"again",original,pending,{},setup=FIXED_CLOCK+NO_SEARCH+NO_PAGE)
                self.assertEqual(p.returncode,1,p.stderr)
                second=json.loads(again.read_bytes())
                self.assertEqual(second["capture"],parent["capture"])
                self.assertEqual(second["input_sha256"],parent["input_sha256"])
                self.assertEqual(second["resume_provenance"]["parent_pending_sha256"],hashlib.sha256(pending_bytes).hexdigest())
                self.assertEqual(second["resume_provenance"]["corrected_source_snapshots_sha256"],hashlib.sha256(correction.read_bytes()).hexdigest())
                p,out,correction=resume_pending_file(root,"fixed",original,again,valid["source_snapshots"],setup=FIXED_CLOCK+NO_SEARCH)
                self.assertEqual(p.returncode,0,p.stderr)
                receipt=json.loads(out.read_bytes())
                self.assertEqual(receipt["result"],expected)
                self.assertEqual(receipt["operation"],parent["operation"])
                self.assertEqual(receipt["input_sha256"],parent["input_sha256"])
                self.assertEqual(receipt["resume_provenance"],dict(parent_pending_sha256=hashlib.sha256(again.read_bytes()).hexdigest(),
                    corrected_source_snapshots_sha256=hashlib.sha256(correction.read_bytes()).hexdigest(),effective_command_fingerprint=_fingerprint(manual)))
                self.assertEqual(out.stat().st_mode&0o777,0o600)
                self.assertEqual(original.read_bytes(),original_bytes);self.assertEqual(pending.read_bytes(),pending_bytes)

    def test_pending_resume_rejects_foreign_or_modified_pins_and_unsafe_files(self):
        from copy import deepcopy
        from execution_intelligence import _fingerprint
        _,valid=next(pending_cases())
        with TemporaryDirectory() as tmp:
            root=Path(tmp);p,pending=invoke(root,"original",dict(valid,source_snapshots={}),setup=FIXED_CLOCK+NO_PAGE)
            self.assertEqual(p.returncode,1,p.stderr)
            original=root/"original.json";parent=json.loads(pending.read_bytes());setup=FIXED_CLOCK+NO_SEARCH+NO_PAGE
            # Same checked query plan, different raw snapshot hits. A caller
            # can repin outer bytes; custody still requires original values.
            different="https://fixture.example/different-original-hits"
            alternate=dict(valid,search_snapshots={k:[dict(kind="web",url=different)] for k in valid["search_snapshots"]},source_snapshots={})
            p,alternate_file=invoke(root,"alternate",alternate,setup=FIXED_CLOCK+NO_PAGE)
            self.assertEqual(p.returncode,1,p.stderr)
            swapped=json.loads(alternate_file.read_bytes());swapped["input_sha256"]=parent["input_sha256"]
            alternate_file=root/"swapped";alternate_file.write_text(json.dumps(swapped));alternate_file.chmod(0o600)
            p,out,_=resume_pending_file(root,"swapped-result",original,alternate_file,{different:"Other fixture"},setup=setup)
            self.assertEqual(p.returncode,2,p.stderr);self.assertFalse(out.exists())
            variants=[dict(parent,input_sha256="0"*64),dict(parent,operation="build"),dict(parent,execution_authorized=True),
                      dict(parent,capture=dict(parent["capture"],checkpoint_fingerprint="0"*64))]
            for i,bad in enumerate(variants):
                path=root/("bad"+str(i));path.write_text(json.dumps(bad));path.chmod(0o600)
                p,out,_=resume_pending_file(root,"bad-result"+str(i),original,path,valid["source_snapshots"],setup=setup)
                self.assertEqual(p.returncode,2,p.stderr);self.assertFalse(out.exists())
            for kind in ("wrong_hash","world_readable","symlink","fifo","map_hash"):
                path=pending;kwargs={}
                if kind=="wrong_hash":kwargs["parent_hash"]="0"*64
                elif kind=="map_hash":kwargs["map_hash"]="0"*64
                elif kind=="world_readable":
                    path=root/"public";path.write_bytes(pending.read_bytes());path.chmod(0o644)
                elif kind=="symlink":path=root/"link";path.symlink_to(pending)
                else:path=root/"fifo";os.mkfifo(path,0o600)
                if kind=="fifo":kwargs["parent_hash"]=hashlib.sha256(pending.read_bytes()).hexdigest()
                p,out,_=resume_pending_file(root,kind,original,path,valid["source_snapshots"],setup=setup,**kwargs)
                self.assertEqual(p.returncode,2,p.stderr);self.assertFalse(out.exists())

if __name__=="__main__":unittest.main()
