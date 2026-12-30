"""Read-only exact-tree coverage preflight for the reconstructed execution suite.

The root tree SHA must come from an independently obtained intended commit.
A successful inventory check is not a test result or dependency/production proof.
"""
import argparse
import hashlib
from importlib.machinery import PathFinder
import importlib
import json
from pathlib import Path
import re
import sys
import subprocess
import tempfile

_PREFIX = "experiments/glass_ball/"
_SCOPE = re.compile(r"(?:execution_|test_execution)[^/]*\.py\Z")
_SHA = re.compile(r"[0-9a-f]{40}\Z")
_MODES = {"tree": {"040000", "40000"},
          "blob": {"100644", "100755", "120000"},
          "commit": {"160000"}}


def _git_hash(kind, payload):
    return hashlib.sha1(
        f"{kind} {len(payload)}\0".encode("ascii") + payload
    ).hexdigest()


def _verified_entries(manifest, expected_tree):
    """Reconstruct every tree, including its root; reject incomplete inventories."""
    if (not isinstance(expected_tree, str) or not _SHA.fullmatch(expected_tree)
            or not isinstance(manifest, dict)
            or manifest.get("sha") != expected_tree
            or manifest.get("truncated") is not False
            or not isinstance(manifest.get("tree"), list)):
        raise ValueError("Expected complete recursive tree with pinned root SHA")
    entries = {}
    children = {"": []}
    for entry in manifest["tree"]:
        if not isinstance(entry, dict):
            raise ValueError("Invalid tree entry")
        path, mode, kind, sha = (entry.get(k) for k in ("path", "mode", "type", "sha"))
        if (not all(isinstance(v, str) for v in (path, mode, kind, sha))
                or not _SHA.fullmatch(sha) or mode not in _MODES.get(kind, ())
                or any(part in ("", ".", "..") for part in path.split("/"))
                or "\0" in path or "\\" in path or path in entries):
            raise ValueError("Malformed or duplicate tree entry")
        entries[path] = entry
        if kind == "tree":
            children[path] = []
    for path, entry in entries.items():
        parent, _, name = path.rpartition("/")
        if parent not in children:
            raise ValueError("Missing or non-tree parent: " + path)
        children[parent].append((name, entry))
    # Hash every folder from its complete immediate child list. Git tree
    # ordering compares tree names as if they end in a slash.
    for folder, items in children.items():
        payload = bytearray()
        for name, entry in sorted(items, key=lambda pair:
                                  pair[0].encode("utf-8") +
                                  (b"/" if pair[1]["type"] == "tree" else b"")):
            mode = entry["mode"].lstrip("0")
            payload.extend(mode.encode("ascii") + b" " + name.encode("utf-8")
                           + b"\0" + bytes.fromhex(entry["sha"]))
        actual = _git_hash("tree", payload)
        expected = entries[folder]["sha"] if folder else expected_tree
        if actual != expected:
            raise ValueError("Incomplete or altered git tree: " + (folder or "/"))
    return entries


def verify_execution_suite(manifest, local_directory, expected_tree):
    """Return exact scoped inventory result; never run or claim passing tests."""
    entries = _verified_entries(manifest, expected_tree)
    if any(path.startswith(_PREFIX) and "/" in path[len(_PREFIX):]
           and _SCOPE.fullmatch(path.rsplit("/", 1)[-1])
           for path in entries):
        raise ValueError("Nested execution modules require an updated suite scope")
    expected = {
        path[len(_PREFIX):]: entry
        for path, entry in entries.items()
        if path.startswith(_PREFIX) and _SCOPE.fullmatch(path[len(_PREFIX):])
    }
    test_modules = sorted(name[:-3] for name in expected if name.startswith("test_execution"))
    if any(not name.isidentifier() for name in test_modules):
        raise ValueError("Tracked execution test is not an importable module name")
    if not test_modules:
        raise ValueError("Pinned tree contains no tracked execution tests")
    root = Path(local_directory)
    if not root.is_dir():
        raise ValueError("Execution suite directory does not exist")
    errors = []
    importlib.invalidate_caches()
    for name, entry in sorted(expected.items()):
        path = root / name
        if (entry["type"] != "blob" or entry["mode"] not in ("100644", "100755")
                or path.is_symlink() or not path.is_file()):
            errors.append({"path": name, "reason": "missing_or_not_regular"})
            continue
        # An untracked same-name package or extension can shadow a verified
        # .py file even with an exact inventory and isolated bytecode cache.
        spec = PathFinder.find_spec(name[:-3], [str(root.resolve())])
        if spec is None or spec.origin is None or Path(spec.origin) != path.resolve():
            errors.append({"path": name, "reason": "module_import_shadow"})
        try:
            if _git_hash("blob", path.read_bytes()) != entry["sha"]:
                errors.append({"path": name, "reason": "blob_mismatch"})
        except OSError:
            errors.append({"path": name, "reason": "unreadable"})
    for path in sorted(root.rglob("*.py")):
        if path.parent != root and _SCOPE.fullmatch(path.name):
            errors.append({"path": str(path.relative_to(root)),
                           "reason": "unexpected_nested_execution_module"})
    for path in sorted(root.iterdir()):
        if path.is_symlink() and path.is_dir():
            errors.append({"path": path.name, "reason": "unexpected_symlink_directory"})
        if _SCOPE.fullmatch(path.name) and path.name not in expected:
            errors.append({"path": path.name, "reason": "unexpected_untracked"})
    return {
        "status": "exact_inventory" if not errors else "inventory_mismatch",
        "tree_sha": expected_tree,
        "tracked_execution_python_files": len(expected),
        "tracked_execution_test_files": sum(
            name.startswith("test_execution") for name in expected),
        "errors": errors,
        "test_modules": test_modules,
        "test_command": ("python -B -X pycache_prefix=<fresh empty directory> "
                         "-m unittest -q <exact tracked test modules>"),
        "test_result": "not_run",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--tree-sha", required=True)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--run", action="store_true",
                        help="Run the suite only after exact inventory verification")
    args = parser.parse_args(argv)
    try:
        report = verify_execution_suite(json.loads(args.manifest.read_bytes()),
                                        args.directory, args.tree_sha)
    except (ValueError, OSError) as error:
        print(json.dumps({"status": "invalid_inventory", "error": str(error),
                          "test_result": "not_run"}, sort_keys=True))
        return 2
    print(json.dumps({k: v for k, v in report.items() if k != "test_modules"},
                     sort_keys=True))
    if report["status"] != "exact_inventory":
        return 1
    if not args.run:
        return 0
    # Matching timestamp/size .pyc can conceal changed failing source.
    # A fresh private prefix prevents cache reads, -B prevents writes.
    # Explicit module names avoid discovery executing unrelated packages.
    with tempfile.TemporaryDirectory(prefix="execution-suite-pycache-") as cache:
        completed = subprocess.run(
            [sys.executable, "-B", "-X", "pycache_prefix=" + cache, "-m",
             "unittest", "-q", *report["test_modules"]],
            cwd=args.directory, check=False)
    try:
        after = verify_execution_suite(json.loads(args.manifest.read_bytes()),
                                       args.directory, args.tree_sha)
    except (ValueError, OSError) as error:
        print(json.dumps({"post_run_inventory": "invalid_inventory",
                          "runner_exit_code": completed.returncode,
                          "error": str(error)}, sort_keys=True))
        return 2
    print(json.dumps({"post_run_inventory": after["status"],
                      "runner_exit_code": completed.returncode,
                      "errors": after["errors"]}, sort_keys=True))
    return completed.returncode if after["status"] == "exact_inventory" else 1


if __name__ == "__main__":
    sys.exit(main())
