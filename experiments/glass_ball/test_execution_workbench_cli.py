"""Offline CLI end-to-end controlled replay, not commercial evidence."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_execution_workbench_sources import inputs, A, B


class CLITests(unittest.TestCase):
    def test_prepare_snapshot_review_ingest_and_merge(self):
        req, ds = inputs()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def invoke(op, **kwargs):
                input_file, output_file = root / (op + "-in.json"), root / (op + "-out.json")
                raw = json.dumps({"operation": op, **kwargs}).encode()
                input_file.write_bytes(raw)
                argv = [sys.executable, str(Path(__file__).with_name("execution_workbench_cli.py")),
                        "--input", str(input_file), "--sha256", hashlib.sha256(raw).hexdigest(),
                        "--output", str(output_file)]
                p = subprocess.run(argv, capture_output=True)
                self.assertEqual(p.returncode, 0, p.stderr.decode())
                out = json.loads(output_file.read_text())
                self.assertEqual(out["input_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertEqual(out["operation"], op)
                self.assertFalse(out["result"]["execution_authorized"])
                self.assertNotEqual(subprocess.run(argv, capture_output=True).returncode, 0)
                return out["result"]
            plan = invoke("prepare", request=req, directives=ds)
            self.assertEqual(len(plan["work_items"]), 3)
            r = invoke("collect_snapshot", request=req, directives=ds,
                       snapshots={A: "Synthetic source A.", B: "Synthetic source B."})
            notes = [dict(review_id=x["review_id"], quote="Synthetic source A." if x["url"] == A else "Synthetic source B.",
                          classification="SUPPORTS_CONTEXT", claim="Fixture quote",
                          decision_effect="No actual decision") for x in r["review_items"]]
            common = dict(request=req, directives=ds, collection=r, notes=notes,
                          expected_fingerprint=r["collection_fingerprint"])
            result = invoke("review", **common)
            self.assertEqual(len(result["reviewed"]), 3)
            merged = invoke("ingest", **common, recheck_by="2027-01-01T00:00:00Z")
            self.assertEqual(len(merged["findings"]), 2)
            again = invoke("merge", request=req, waves=[dict(common, recheck_by="2027-01-01T00:00:00Z")])
            self.assertEqual(len(again["findings"]), 2)

    def test_dispatch_imports_do_not_shadow_other_handlers(self):
        # A conditional import creates a function-wide local binding, even
        # when its branch never runs. Guard cross-route alias regressions.
        import symtable
        source=Path(__file__).with_name("execution_workbench_cli.py").read_text()
        module=symtable.symtable(source,"execution_workbench_cli.py","exec")
        dispatch=next(node for node in module.get_children() if node.get_name()=="dispatch")
        declared={s.get_name() for s in module.get_symbols() if s.is_imported() or s.is_assigned()}
        local={s.get_name() for s in dispatch.get_symbols() if s.is_local()}
        self.assertEqual(declared&local,set())

    def test_snapshot_mismatched_leads_and_invalid_envelope_fail_closed(self):
        from execution_workbench_cli import dispatch
        req, ds = inputs()
        with self.assertRaises(ValueError):
            dispatch(dict(operation="collect_snapshot", request=req, directives=ds,
                          snapshots={A: "Synthetic", B: "Synthetic", "https://unexpected.example/a": "Extra"}))
        with self.assertRaises(ValueError):
            dispatch(dict(operation="collect_snapshot", request=req, directives=ds, snapshots={A: "Synthetic"}))
        with self.assertRaises(ValueError):
            dispatch(dict(operation="send", request=req))
        with self.assertRaises(ValueError):
            dispatch(dict(operation="prepare", request=req, directives=ds, extra=True))

    def test_cli_refuses_bad_digest_duplicate_keys_and_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp)/"input.json", Path(tmp)/"out.json"
            script = str(Path(__file__).with_name("execution_workbench_cli.py"))
            def invoke(raw, digest):
                src.write_bytes(raw)
                return subprocess.run([sys.executable, script, "--input", str(src), "--sha256", digest,
                                       "--output", str(dest)], capture_output=True).returncode
            raw = b'{"operation":"build","operation":"build"}'
            self.assertNotEqual(invoke(raw, hashlib.sha256(raw).hexdigest()), 0)
            self.assertFalse(dest.exists())
            req, _ = inputs()
            raw = json.dumps({"operation":"build", "request":req}).encode()
            self.assertNotEqual(invoke(raw, "0"*64), 0)
            self.assertFalse(dest.exists())
            dest.write_text("unchanged")
            self.assertNotEqual(invoke(raw, hashlib.sha256(raw).hexdigest()), 0)
            self.assertEqual(dest.read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()
