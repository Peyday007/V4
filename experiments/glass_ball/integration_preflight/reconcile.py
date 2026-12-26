#!/usr/bin/env python3
"""Offline exact-ref reconciliation preview; never edits input repository or refs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

PREFIX = "experiments/glass_ball/"
G1 = "86c81c5c386e18e324aadfd360fbc88a6ccc5072"
BUNDLE_HEAD = "af2065b87367ebce484d5264ccdb46b384b7770c"
G2_BASE = "19d4a9b264a9b46bf3a30b300232f34cdca6d116"
G2_HEAD = "8bc10cdb3a11e770207557f4960a2598202ceaad"
G4_HEAD = "d1885894c2b10637d38d9fe80edc724db308c5e6"
PLAN = {
    "integration": BUNDLE_HEAD,
    "g1": G1,
    "g2_base": G2_BASE,
    "g2_head": G2_HEAD,
    "g4_head": G4_HEAD,
    "g2_files": {
        PREFIX+"GOAL_2_CHECKPOINT.md": (
            "fd2d950f1efb0913dbc513afe9a892763d2b2c96", "1188f707db8c9c69472354f95356c7291cce5827"),
        PREFIX+"planning.py": (
            "10377669835eb5ec8aa501fa7904a2b4e5dfe256", "a70717e6303e16be5b8910495b068211253aa70c"),
        PREFIX+"plan_integration.py": (
            "8fd782d9567d0451027a53d3a24d1da50c49248a", "cdb96bc22e6732754276708fcd8685e79b63dbae"),
        PREFIX+"goal2_payer_route_replay.py": (
            None, "84516c9d48cb5e1d552460692d4ac3e6ab94a8c8"),
        PREFIX+"goal2_payer_route_replay_receipt.json": (
            None, "435402cfff7543e1af2d44869b6950c5c75587b6"),
        PREFIX+"test_payer_route.py": (
            None, "4e3e35a773789164d785a3f14e2b984512e911f0"),
    },
    "g4_patch": PREFIX+"goal4_unknown_coverage_bind_handoff.patch",
    "g4_path": PREFIX+"investigation.py",
    "g4_patch_blob": "d087575ac458177e54a9cf3c38582f09201c6449",
    "g4_patch_sha256": "2bdb289943bb69ede118dfa12b774d0de16a11444b7266ebd0011dd0d6cf0da4",
    "g4_base_blob": "0e11387d3d9967d1fc831f4a3c7460faf5a14c67",
    "g4_projection_blob": "b12d83242b2581a90f92a29b6e16c4eb3d4d82d5",
}


def git(cwd, *args, data=None, allowed=(0,)):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0",
               GIT_NO_REPLACE_OBJECTS="1")
    # Avoid inheriting a different checkout/index from the invoking process.
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env.pop(key, None)
    p = subprocess.run(["git", "-C", str(cwd), *args], input=data,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    if p.returncode not in allowed:
        raise ValueError(f"git {' '.join(args[:3])} failed ({p.returncode}): {p.stderr.decode(errors='replace').strip()}")
    return p


def blob(data):
    return None if data is None else hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def pin(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected}, got {actual}")


def read(repo, commit, path):
    raw = git(repo, "ls-tree", "-z", commit, "--", path).stdout
    if not raw:
        return None
    metadata, found = raw.rstrip(b"\0").split(b"\t", 1)
    mode, kind, sha = metadata.decode().split()
    if found.decode() != path or mode != "100644" or kind != "blob":
        raise ValueError(f"unexpected type/mode for {commit}:{path}")
    data = git(repo, "cat-file", "blob", sha).stdout
    pin(f"{commit}:{path}", blob(data), sha)
    return data


def project(g4_path, base, patch):
    # Scope of the pinned patch must be exactly the one expected file.
    before = re.findall(br"^--- (.*?)$", patch, re.M)
    after = re.findall(br"^\+\+\+ (.*?)$", patch, re.M)
    if before != [b"a/"+g4_path.encode()] or after != [b"b/"+g4_path.encode()]:
        raise ValueError("G4 patch scope is not precisely the pinned file")
    with tempfile.TemporaryDirectory(prefix="brain-g4-projection-") as directory:
        dst = Path(directory)/g4_path
        dst.parent.mkdir(parents=True)
        dst.write_bytes(base)
        git(directory, "apply", "--check", "-", data=patch)
        git(directory, "apply", "-", data=patch)
        return dst.read_bytes()


def merge(base, ours, theirs):
    if ours == theirs:
        return "ALREADY_PRESENT_OR_EQUAL", ours
    if ours == base:
        return "EXACT_BASE_ADOPT_UPSTREAM", theirs
    if theirs == base:
        return "KEEP_INTEGRATION", ours
    if base is None or ours is None or theirs is None:
        return "CONFLICT_ADD_DELETE", None
    with tempfile.TemporaryDirectory(prefix="brain-merge-preview-") as directory:
        for name, data in [("ours", ours), ("base", base), ("theirs", theirs)]:
            (Path(directory)/name).write_bytes(data)
        p = git(directory, "merge-file", "--diff3", "-p", "ours", "base", "theirs",
                allowed=tuple(range(128)))
        return ("CLEAN_THREE_WAY_REVIEW_REQUIRED", p.stdout) if p.returncode == 0 else ("CONFLICT_CONTENT", None)


def write_candidate_patch(pairs):
    # Temporary index records exact old and new byte blobs; input repo never touched.
    with tempfile.TemporaryDirectory(prefix="brain-candidate-diff-") as directory:
        git(directory, "init", "--quiet")
        for path, (old, new) in pairs.items():
            if old is not None:
                dst = Path(directory)/path
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(old)
        git(directory, "-c", "core.autocrlf=false", "add", "--all")
        old_tree = git(directory, "write-tree").stdout.decode().strip()
        for path, (old, new) in pairs.items():
            dst = Path(directory)/path
            if new is None:
                dst.unlink(missing_ok=True)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(new)
        git(directory, "-c", "core.autocrlf=false", "add", "--all")
        # Confirm no attribute/filter has changed exact bytes in the staged tree.
        new_tree = git(directory, "write-tree").stdout.decode().strip()
        for path, (old, new) in pairs.items():
            pin("old staging "+path, blob(read(directory, old_tree, path)), blob(old))
            pin("new staging "+path, blob(read(directory, new_tree, path)), blob(new))
        return git(directory, "diff", "--binary", "--full-index", "--no-ext-diff",
                   "--cached", old_tree, "--").stdout


def reconcile(repo, plan, output):
    # Fresh output prevents stale patch reuse after an unsuccessful preview.
    output.mkdir(parents=True, exist_ok=False)
    report = {"authority": "OFFLINE_MERGE_PREVIEW_NOT_INTEGRATED_NOT_QUALIFIED",
              "refs": {k: plan[k] for k in ("integration","g1","g2_base","g2_head","g4_head")},
              "files": {}}
    try:
        for name, sha in report["refs"].items():
            pin(name, git(repo, "rev-parse", "--verify", sha+"^{commit}").stdout.decode().strip(), sha)
        pin("G2 direct parent",
            git(repo, "rev-list", "--parents", "-n", "1", plan["g2_head"]).stdout.decode().split()[1:],
            [plan["g2_base"]])
        changed = set(git(repo, "diff", "--name-only", "-z", plan["g2_base"], plan["g2_head"], "--").stdout.decode().rstrip("\0").split("\0"))
        pin("G2 changed path set", changed, set(plan["g2_files"]))
        triples = {}
        for path, (old, new) in plan["g2_files"].items():
            base = read(repo, plan["g2_base"], path)
            theirs = read(repo, plan["g2_head"], path)
            pin(path+" G2 base", blob(base), old)
            pin(path+" G2 head", blob(theirs), new)
            triples[path] = (base, read(repo, plan["integration"], path), theirs)
        path = plan["g4_path"]
        patch = read(repo, plan["g4_head"], plan["g4_patch"])
        base = read(repo, plan["g1"], path)
        pin("G4 patch git blob", blob(patch), plan["g4_patch_blob"])
        pin("G4 patch SHA256", hashlib.sha256(patch).hexdigest(), plan["g4_patch_sha256"])
        pin("G4 exact original", blob(base), plan["g4_base_blob"])
        theirs = project(path, base, patch)
        pin("G4 exact projected blob", blob(theirs), plan["g4_projection_blob"])
        triples[path] = (base, read(repo, plan["integration"], path), theirs)

        pairs, conflicts = {}, []
        for path, (base, ours, theirs) in triples.items():
            status, result = merge(base, ours, theirs)
            report["files"][path] = {
                "status": status, "base_blob": blob(base), "integration_blob": blob(ours),
                "upstream_blob": blob(theirs), "preview_blob": blob(result)}
            if status.startswith("CONFLICT"):
                conflicts.append(path)
            elif result != ours:
                pairs[path] = (ours, result)
        if conflicts:
            report["status"] = "BLOCKED_CONFLICT"
            report["conflicts"] = conflicts
        else:
            patch = write_candidate_patch(pairs)
            (output/"candidate.patch").write_bytes(patch)
            report["candidate_patch_sha256"] = hashlib.sha256(patch).hexdigest()
            report["status"] = "PREVIEW_READY_REVIEW_AND_TEST_REQUIRED"
    except (ValueError, OSError, AttributeError) as exc:
        report["status"] = "BLOCKED_PIN_OR_ARTIFACT"
        report["error"] = str(exc)
    (output/"review.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo", type=Path, help="local Git object store containing the exact bundle and handoffs")
    p.add_argument("output", type=Path, help="nonexistent output directory (outside repo)")
    args = p.parse_args()
    repo, output = args.repo.resolve(), args.output.resolve()
    if output == repo or repo in output.parents:
        p.error("preview directory must be outside input repository")
    result = reconcile(repo, PLAN, output)
    print(json.dumps({"status": result["status"], "review": str(output/"review.json")}))
    return 0 if result["status"].startswith("PREVIEW_READY") else 2


if __name__ == "__main__":
    raise SystemExit(main())
