"""Controlled Git-generated inventory fixtures; no commercial or live proof."""
import contextlib
import copy
import io
import json
import os
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from execution_suite_preflight import main, verify_execution_suite


class ExecutionSuitePreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.root = self.repo / "experiments/glass_ball"
        self.root.mkdir(parents=True)
        self.source = self.root / "execution_example.py"
        self.source.write_text("VALUE = 1\n")
        self.test = self.root / "test_execution_example.py"
        self.test.write_text("import unittest\n")
        (self.repo / "unrelated").mkdir()
        (self.repo / "unrelated/fixture.txt").write_text("other\n")
        # Git itself is the independent reference for tree and blob hashes.
        self.git("init", "-q")
        self.update_manifest()

    def update_manifest(self):
        self.git("add", str(self.source), str(self.test), "unrelated")
        self.sha = self.git("write-tree").decode().strip()
        rows = self.git("ls-tree", "-r", "-t", "-z", self.sha).split(b"\0")
        self.manifest = {"sha": self.sha, "truncated": False, "tree": []}
        for row in filter(None, rows):
            meta, path = row.split(b"\t", 1)
            mode, kind, sha = meta.decode().split()
            self.manifest["tree"].append(dict(
                path=path.decode(), mode=mode, type=kind, sha=sha))
        self.manifest_path = self.repo / "manifest.json"
        self.manifest_path.write_text(json.dumps(self.manifest))

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args])

    def verify(self):
        return verify_execution_suite(self.manifest, self.root, self.sha)

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            return main(["--manifest", str(self.manifest_path),
                         "--tree-sha", self.sha, "--directory",
                         str(self.root), *args])

    def test_exact_git_tree_inventory_is_not_test_proof(self):
        report = self.verify()
        self.assertEqual("exact_inventory", report["status"])
        self.assertEqual(2, report["tracked_execution_python_files"])
        self.assertEqual(1, report["tracked_execution_test_files"])
        self.assertEqual("not_run", report["test_result"])
        self.assertEqual(0, self.cli())

    def test_missing_test_fails_even_when_remaining_tests_could_run(self):
        self.test.unlink()
        self.assertEqual([{"path": self.test.name, "reason": "missing_or_not_regular"}],
                         self.verify()["errors"])
        with patch("execution_suite_preflight.subprocess.run") as runner:
            self.assertEqual(1, self.cli("--run"))
            runner.assert_not_called()

    def test_omitting_any_tree_entry_cannot_reuse_pinned_root(self):
        original = copy.deepcopy(self.manifest)
        for i, row in enumerate(original["tree"]):
            with self.subTest(path=row["path"]):
                self.manifest = copy.deepcopy(original)
                del self.manifest["tree"][i]
                with self.assertRaises(ValueError):
                    self.verify()

    def test_changed_blob_and_changed_manifest_sha_are_both_refused(self):
        self.source.write_text("VALUE = 2\n")
        self.assertEqual("blob_mismatch", self.verify()["errors"][0]["reason"])
        entry = next(x for x in self.manifest["tree"]
                     if x["path"].endswith(self.source.name))
        entry["sha"] = "1" * 40
        with self.assertRaisesRegex(ValueError, "altered git tree"):
            self.verify()

    def test_wrong_root_truncated_duplicate_and_traversal_refused(self):
        original = copy.deepcopy(self.manifest)
        variants = [
            {**original, "sha": "1" * 40},
            {**original, "truncated": True},
            {**original, "tree": original["tree"] + [original["tree"][0]]},
            {**original, "tree": original["tree"] + [
                {**original["tree"][0], "path": "../outside"}]},
        ]
        for variant in variants:
            self.manifest = variant
            with self.assertRaises(ValueError):
                self.verify()

    def test_untracked_and_symlinked_files_refused(self):
        extra = self.root / "test_executionUnexpected.py"
        extra.write_text("import unittest\n")
        self.test.unlink()
        self.test.symlink_to(extra)
        errors = {x["path"]: x["reason"] for x in self.verify()["errors"]}
        self.assertEqual("missing_or_not_regular", errors[self.test.name])
        self.assertEqual("unexpected_untracked", errors[extra.name])

    def test_nested_execution_modules_require_updated_scope(self):
        nested = self.root / "package"
        nested.mkdir()
        (nested / "test_execution_hidden.py").write_text("import unittest\n")
        self.assertEqual("unexpected_nested_execution_module",
                         self.verify()["errors"][0]["reason"])

    def test_run_only_exact_inventory_and_rechecks_after_child(self):
        with patch("execution_suite_preflight.subprocess.run") as runner:
            runner.return_value.returncode = 0
            self.assertEqual(0, self.cli("--run"))
            self.assertEqual(1, runner.call_count)
            args = runner.call_args.args[0]
            self.assertIn("-B", args)
            self.assertTrue(any(x.startswith("pycache_prefix=") for x in args))
            self.assertEqual("test_execution_example", args[-1])
        with patch("execution_suite_preflight.subprocess.run") as runner:
            def modify(*args, **kwargs):
                self.test.unlink()
                return subprocess.CompletedProcess(args, 0)
            runner.side_effect = modify
            self.assertEqual(1, self.cli("--run"))

    def test_stale_timestamp_bytecode_cannot_mask_exact_failing_source(self):
        passing = ("import unittest\nclass Test(unittest.TestCase):\n"
                   "    def test_result(self): self.assertEqual(1, 1)\n")
        failing = passing.replace("1, 1", "1, 2")
        self.test.write_text(passing)
        subprocess.run([sys.executable, "-m", "py_compile", str(self.test)],
                       check=True)
        stat = self.test.stat()
        self.test.write_text(failing)
        os.utime(self.test, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        self.update_manifest()
        self.assertEqual("exact_inventory", self.verify()["status"])
        command = [sys.executable, "-m", "unittest", "discover",
                   "-p", "test_execution*.py", "-q"]
        stale = subprocess.run(command, cwd=self.root, capture_output=True)
        self.assertEqual(0, stale.returncode, stale.stderr)
        native_run = subprocess.run
        def capture(*args, **kwargs):
            return native_run(*args, **kwargs, capture_output=True)
        with patch("execution_suite_preflight.subprocess.run", side_effect=capture):
            self.assertEqual(1, self.cli("--run"))

    def test_directory_symlink_cannot_expand_verified_runner_scope(self):
        outside = self.repo / "outside"
        outside.mkdir()
        (outside / "__init__.py").write_text("")
        (outside / "test_execution_hidden.py").write_text("raise RuntimeError()")
        (self.root / "external_package").symlink_to(outside, target_is_directory=True)
        self.assertEqual("unexpected_symlink_directory",
                         self.verify()["errors"][0]["reason"])
        with patch("execution_suite_preflight.subprocess.run") as runner:
            self.assertEqual(1, self.cli("--run"))
            runner.assert_not_called()

    def test_same_name_package_cannot_shadow_pinned_source_or_test(self):
        for file in (self.source, self.test):
            package = self.root / file.stem
            package.mkdir()
            (package / "__init__.py").write_text("raise RuntimeError()")
        errors = self.verify()["errors"]
        self.assertEqual({self.source.name, self.test.name},
                         {x["path"] for x in errors})
        self.assertTrue(all(x["reason"] == "module_import_shadow" for x in errors))
        with patch("execution_suite_preflight.subprocess.run") as runner:
            self.assertEqual(1, self.cli("--run"))
            runner.assert_not_called()

    def test_runner_failure_is_not_masked(self):
        with patch("execution_suite_preflight.subprocess.run") as runner:
            runner.return_value.returncode = 7
            self.assertEqual(7, self.cli("--run"))


if __name__ == "__main__":
    unittest.main()
