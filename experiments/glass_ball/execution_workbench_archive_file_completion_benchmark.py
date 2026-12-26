"""Matched exact file-backed completion argument workload, controlled only."""
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import hashlib
import json
import execution_workbench_archive as archive
from execution_workbench_archive_completion_benchmark import case_result
from execution_workbench_archive_restart_benchmark import raw,restart
from execution_workbench_mixed_continuation_benchmark import MODES
from execution_workbench_heldout_context_benchmark import ORACLE
from execution_workbench_bound_continuation_benchmark import FixtureClock


def evaluate_case(case,mode):
    counts=dict(exact_file_completions=0,memory_completion_arg_bytes=0,
                file_completion_arg_bytes=0,actual_file_reads=0,actual_file_bytes_read=0)
    with TemporaryDirectory() as tmp,chdir(tmp):
        path=Path("archive.json")
        def compare(arguments,expected):
            body=raw(arguments["archive"]);path.write_bytes(body)
            ref={"archive_path":str(path),"archive_sha256":hashlib.sha256(body).hexdigest()}
            file_args=dict(arguments,archive=ref)
            with patch.object(archive,"load_archive_file",wraps=archive.load_archive_file) as checked:
                result=archive.complete_and_archive(**restart(file_args))
                assert checked.call_count==1
                checked.assert_called_once_with(str(path),expected_sha256=ref["archive_sha256"])
            assert result==expected and path.read_bytes()==body
            counts["exact_file_completions"]+=1
            counts["memory_completion_arg_bytes"]+=len(raw(arguments))
            counts["file_completion_arg_bytes"]+=len(raw(file_args))
            counts["actual_file_reads"]+=checked.call_count
            counts["actual_file_bytes_read"]+=checked.call_count*len(body)
        baseline=case_result(case,mode,compare_completion=compare)
    assert counts["exact_file_completions"]==baseline["exact_stages"]
    assert counts["memory_completion_arg_bytes"]==baseline["bound_completion_payload_bytes"]
    return dict(case=case["id"],mode=mode,**counts,
        caller_arg_bytes_saved=counts["memory_completion_arg_bytes"]-counts["file_completion_arg_bytes"],
        exact_reader_vector=baseline["exact_reader_vector"],
        same_input_fresh_reads=baseline["bound_fresh_reads"],same_input_semantic_reviews=baseline["bound_semantic_reviews"],
        final_exact_originals=baseline["final_exact_originals"])


def evaluate():
    cases=json.loads(ORACLE.read_text())["cases"]
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[evaluate_case(c,m) for c,m in zip(cases,MODES,strict=True)]
    keys=("exact_file_completions","memory_completion_arg_bytes","file_completion_arg_bytes",
          "actual_file_reads","actual_file_bytes_read","caller_arg_bytes_saved",
          "same_input_fresh_reads","same_input_semantic_reviews","final_exact_originals")
    return dict(protocol="goal5_controlled_file_completion_benchmark_v1",cases=rows,
        **{k:sum(r[k] for r in rows) for k in keys},
        exact_reader_vectors=sum(r["exact_reader_vector"] for r in rows),
        actual_superiority_proven=False,execution_authorized=False,actual_cash=None,actual_human_minutes=None,
        comparison="Identical explicit completion inputs from exact matched prior rounds; each complete argument envelope includes archive or file descriptor, round, notes, cutoff and root pin. Earlier research calls are shared or matched, excluded. Full file-read bytes counted separately; no actual wall time, CPU, total I/O or cash proof.")


if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
