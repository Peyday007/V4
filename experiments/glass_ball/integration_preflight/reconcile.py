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
G1_SCOPE_HEAD = "5dfe7d87c526d653af3bff9f5b9dd3005c3dec41"
G1_REVIEW_HEAD = "1e313038a9865a099b8799d50eea0c3f166939de"
G2_REVIEW_HEAD = "6f282e141728d74d65f126886fb6bc03c2f60ae0"
G2_PLAN_REVIEW_HEAD = "a0a6a0ff68da5b5ed6911f59358b219a1b481ec8"
G1_FOCUS_HEAD = "c3e513199e7d895f111c5fd67ce19a79fc17483c"
G2_COMMON_ANCESTOR = "dd92aca4d711da73dc53395804454f0f32230dc4"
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
    "g2_acceptance": {
        "common_ancestor": G2_COMMON_ANCESTOR,
        "path": PREFIX+"test_acceptance.py",
        "base_blob": "9b928252da6b9df3d76f60493a19ad0e1c4c7993",
        "head_blob": "0c5790beef0ca7c6d0c99374fec65da9066f3688",
    },
    "g1_review_handoff": G1_REVIEW_HEAD,
    "g1_review_patch": {
        "path": PREFIX+"runtime.py",
        "base_blob": "d1211743f298ba32414542bf34c8a9d19cded40e",
        "patch": PREFIX+"integration_preflight/goal1_review_scope_alignment_handoff_v2.patch",
        "patch_blob": "6b66d8751bf18d6cb2db821d64b1a568412911e7",
        "patch_sha256": "2297047e33b54a7e4cde87fe8d70f90ee47c15f4dacac0d040703a3db3abae2c",
        "projected_runtime_blob": "1f00bd3c845d7cce277099fe97ed2e09f30e6390",
        "test": PREFIX+"test_goal1_review_scope_alignment.py",
        "test_blob": "77bbb08e476493a652d2d7cbfd10918603035dc9",
    },
    "g2_review_handoff": G2_REVIEW_HEAD,
    "g2_review_patch": {
        "path": PREFIX+"plan_integration.py",
        "base_blob": "cdb96bc22e6732754276708fcd8685e79b63dbae",
        "patch": PREFIX+"integration_preflight/goal2_candidate_review_set_hold_handoff.patch",
        "patch_blob": "2c9eb672d6677b877f91d056fda9c8fe5fc0f12d",
        "patch_sha256": "c99d898bd0860f27562b735f035c133c744e069c43212dd96c47796aca09adbd",
        "projected_plan_blob": "afed1eb15be2331a1da0c49d71d233672d757642",
        "test": PREFIX+"test_candidate_review_set_alignment.py",
        "test_blob": "18ddf3a170d9cef356119f01c483fc0df290e1c1",
    },
    "g2_plan_review_handoff": G2_PLAN_REVIEW_HEAD,
    "g2_plan_review_patch": {
        "path": PREFIX+"plan_integration.py",
        "base_blob": "afed1eb15be2331a1da0c49d71d233672d757642",
        "patch": PREFIX+"integration_preflight/goal2_plan_review_set_hold_handoff.patch",
        "patch_blob": "7ce3623fe55cf567853d56ad38898e58385ac605",
        "patch_sha256": "4e1527cc646298d65af2b00858621de8716c3a3edb678e40df1ab2a1a6f4dc11",
        "projected_plan_blob": "883131a80c2bd705a670d4ada091922c2c227cdd",
        "test": PREFIX+"test_plan_review_set_alignment.py",
        "test_blob": "a0735e8cc320994f13a9e2c7efd678b025ee8be9",
    },
    "g1_focus_handoff": G1_FOCUS_HEAD,
    "g1_focus_patch": {
        "path": PREFIX+"research_preflight.py",
        "base_blob": "468956a550a49729ad3b69b99293c8b464ed54c2",
        "patch": PREFIX+"integration_preflight/goal1_focus_variant_scope_handoff_v2.patch",
        "patch_blob": "a2be2c59f2f15a9b8e66c972c99e66ded982cc98",
        "patch_sha256": "b2017f675f90027f99c897eb99468fd56206fdec340170c99f720c27720d3fcb",
        "projected_preflight_blob": "06a6bf15a54c3c63b0ee156b3fd996d81182268d",
        "test": PREFIX+"test_goal1_focus_variant_scope.py",
        "test_blob": "376099f29e7e083150c5218ba2240d9b126a99cb",
    },
    "g4_patch": PREFIX+"goal4_unknown_coverage_bind_handoff.patch",
    "g4_path": PREFIX+"investigation.py",
    "g4_patch_blob": "d087575ac458177e54a9cf3c38582f09201c6449",
    "g4_patch_sha256": "2bdb289943bb69ede118dfa12b774d0de16a11444b7266ebd0011dd0d6cf0da4",
    "g4_base_blob": "0e11387d3d9967d1fc831f4a3c7460faf5a14c67",
    "g4_projection_blob": "b12d83242b2581a90f92a29b6e16c4eb3d4d82d5",
    "g1_scope_handoff": G1_SCOPE_HEAD,
    "g1_scope_patches": [
        {
            "patch": PREFIX+"integration_preflight/goal1_source_metric_terms_handoff_v2.patch",
            "patch_blob": "66066c937c33e7ae8fd04975f3c47b6fef947699",
            "patch_sha256": "f392f0e5c1a954461dcae03244be0cf46120b2965e993f0a64027dc86cff7245",
            "projected_investigation_blob": "553ceb22c54f91984e8c812b8d35a561f00bbf96",
            "test": PREFIX+"test_goal1_roadie_scope.py",
            "test_blob": "1b13405b6a0e6d9afd27086fe3d2d34dbe30ea8b",
        },
        {
            "patch": PREFIX+"integration_preflight/goal1_explicit_other_payee_handoff.patch",
            "patch_blob": "1f3ccb307fbbc68f106fc7098caf4780f6442b01",
            "patch_sha256": "4b6e95bf9651a980a97dbb1e2cb87de66c4e6bb0672f73584481fa6fd957955c",
            "projected_investigation_blob": "47add4409e65394c98a1d6cfc3bdaf0287eba7db",
            "test": PREFIX+"test_goal1_payer_role_scope.py",
            "test_blob": "226925990c1caa077d507b7692ea64363e056d88",
        },
    ],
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


def project_scope_stack(path, g4_projected, stages):
    """Apply ordered exact owner handoffs to a disposable G4 projection.
    Neither the original bundle nor any input repository is the patch target.
    Each stage pins its scoped patch, complete output, and earlier test files.
    """
    outputs = {path: g4_projected}
    receipts = []
    with tempfile.TemporaryDirectory(prefix="brain-g1-scope-projection-") as directory:
        root = Path(directory)
        dst = root/path
        dst.parent.mkdir(parents=True)
        dst.write_bytes(g4_projected)
        for spec, patch in stages:
            test = spec["test"]
            if test in outputs:
                raise ValueError("scope stage duplicates projected path "+test)
            pin(spec["patch"]+" git blob", blob(patch), spec["patch_blob"])
            pin(spec["patch"]+" SHA256", hashlib.sha256(patch).hexdigest(), spec["patch_sha256"])
            before = re.findall(br"^--- (.*?)$", patch, re.M)
            after = re.findall(br"^\+\+\+ (.*?)$", patch, re.M)
            pin(spec["patch"]+" exact before scope", before, [b"a/"+path.encode(), b"/dev/null"])
            pin(spec["patch"]+" exact after scope", after, [b"b/"+path.encode(), b"b/"+test.encode()])
            git(directory, "apply", "--check", "-", data=patch)
            git(directory, "apply", "-", data=patch)
            expected = set(outputs) | {test}
            actual = {str(f.relative_to(root)) for f in root.rglob("*") if f.is_file() or f.is_symlink()}
            pin(spec["patch"]+" output paths", actual, expected)
            for name in sorted(expected):
                f = root/name
                if f.is_symlink() or not f.is_file():
                    raise ValueError("unexpected scope projection file type "+name)
                data = f.read_bytes()
                sha = (spec["projected_investigation_blob"] if name == path else
                       spec["test_blob"] if name == test else blob(outputs[name]))
                pin(spec["patch"]+" output "+name, blob(data), sha)
                outputs[name] = data
            receipts.append({"patch":spec["patch"], "patch_blob":spec["patch_blob"],
                             "patch_sha256":spec["patch_sha256"],
                             "projected_investigation_blob":blob(outputs[path]),
                             "test":test, "test_blob":blob(outputs[test])})
    return outputs, receipts


def project_runtime_handoff(spec, base, patch):
    """Project the two-file runtime handoff onto exact G1, not integration.

    Reuse the existing scoped patch and output-blob checks. The runtime and
    test are then ordinary three-way merge inputs; the integrated CLI/receipt
    gates are never overwritten with the G1 projection.
    """
    path=spec["path"]
    pin("review runtime exact G1 base", blob(base), spec["base_blob"])
    stage=dict(spec, projected_investigation_blob=spec["projected_runtime_blob"])
    outputs, receipts=project_scope_stack(path,base,[(stage,patch)])
    receipt=dict(receipts[0], base_runtime_blob=blob(base))
    receipt["projected_runtime_blob"]=receipt.pop("projected_investigation_blob")
    return outputs,receipt


def project_focus_handoff(spec, base, patch):
    """Project focus-variant scope guard only against exact G1 preflight."""
    path=spec["path"]
    pin("focus preflight exact G1 base",blob(base),spec["base_blob"])
    stage=dict(spec,projected_investigation_blob=spec["projected_preflight_blob"])
    outputs,receipts=project_scope_stack(path,base,[(stage,patch)])
    receipt=dict(receipts[0],base_preflight_blob=blob(base))
    receipt["projected_preflight_blob"]=receipt.pop("projected_investigation_blob")
    return outputs,receipt


def project_g2_review_stack(spec, base, patch, plan_stage=None):
    """Project candidate-set then plan-set guards in exact order on G2 head.

    The eventual merge uses the direct G2 parent as common input, retaining
    the payer-route delta. Both added tests survive sequential projection;
    the prior stage is pinned before extending it with the successor patch.
    """
    path=spec["path"]
    pin("review plan exact G2 head",blob(base),spec["base_blob"])
    stages=[(dict(spec,projected_investigation_blob=spec["projected_plan_blob"]),patch)]
    base_blobs=[blob(base)]
    if plan_stage is not None:
        next_spec,next_patch=plan_stage
        pin("G2 plan-set extends candidate-set file",next_spec["path"],path)
        pin("G2 plan-set exact predecessor",next_spec["base_blob"],spec["projected_plan_blob"])
        stages.append((dict(next_spec,projected_investigation_blob=next_spec["projected_plan_blob"]),next_patch))
        base_blobs.append(next_spec["base_blob"])
    outputs,receipts=project_scope_stack(path,base,stages)
    for receipt,base_blob in zip(receipts,base_blobs):
        receipt["base_plan_blob"]=base_blob
        receipt["projected_plan_blob"]=receipt.pop("projected_investigation_blob")
    return outputs,receipts


def project_g2_review_handoff(spec, base, patch):
    # Backward-compatible single-stage helper for prior synthetic acceptance.
    outputs,receipts=project_g2_review_stack(spec,base,patch)
    return outputs,receipts[0]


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
        # Older synthetic plans have no scope stages; the production PLAN
        # above always requires both pinned stages and their artifact commit.
        if ("g1_scope_handoff" in plan) != ("g1_scope_patches" in plan):
            raise ValueError("incomplete scope stack pin set")
        if "g1_scope_handoff" in plan:
            if len(plan["g1_scope_patches"]) != 2:
                raise ValueError("scope stack must contain both ordered owner handoffs")
            report["refs"]["g1_scope_handoff"] = plan["g1_scope_handoff"]
        if ("g1_review_handoff" in plan) != ("g1_review_patch" in plan):
            raise ValueError("incomplete review runtime handoff pin set")
        if "g1_review_handoff" in plan:
            if not isinstance(plan["g1_review_handoff"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g1_review_handoff"]):
                raise ValueError("exact published review runtime handoff commit required")
            report["refs"]["g1_review_handoff"]=plan["g1_review_handoff"]
        if ("g2_review_handoff" in plan) != ("g2_review_patch" in plan):
            raise ValueError("incomplete G2 candidate-set handoff pin set")
        if "g2_review_handoff" in plan:
            if not isinstance(plan["g2_review_handoff"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g2_review_handoff"]):
                raise ValueError("exact published G2 candidate-set handoff commit required")
            report["refs"]["g2_review_handoff"]=plan["g2_review_handoff"]
        if ("g2_plan_review_handoff" in plan) != ("g2_plan_review_patch" in plan):
            raise ValueError("incomplete G2 plan-set handoff pin set")
        if "g2_plan_review_handoff" in plan:
            if "g2_review_handoff" not in plan:
                raise ValueError("G2 plan-set requires exact preceding candidate-set handoff")
            if not isinstance(plan["g2_plan_review_handoff"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g2_plan_review_handoff"]):
                raise ValueError("exact published G2 plan-set handoff commit required")
            report["refs"]["g2_plan_review_handoff"]=plan["g2_plan_review_handoff"]
        if ("g1_focus_handoff" in plan) != ("g1_focus_patch" in plan):
            raise ValueError("incomplete G1 focus-variant handoff pin set")
        if "g1_focus_handoff" in plan:
            if not isinstance(plan["g1_focus_handoff"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g1_focus_handoff"]):
                raise ValueError("exact published G1 focus-variant handoff commit required")
            report["refs"]["g1_focus_handoff"]=plan["g1_focus_handoff"]
        if "g2_acceptance" in plan:
            report["refs"]["g2_common_ancestor"]=plan["g2_acceptance"]["common_ancestor"]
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
        if "g1_scope_handoff" in plan:
            stages = []
            for spec in plan["g1_scope_patches"]:
                test = spec["test"]
                if test == path or test in triples:
                    raise ValueError("scope test overlaps an existing projection "+test)
                pin("scope test absent on exact G1 "+test,
                    blob(read(repo, plan["g1"], test)), None)
                stages.append((spec, read(repo, plan["g1_scope_handoff"], spec["patch"])))
            outputs, scope_receipts = project_scope_stack(path, theirs, stages)
            report["scope_stack"] = scope_receipts
            theirs = outputs.pop(path)
            for test, data in outputs.items():
                triples[test] = (None, read(repo, plan["integration"], test), data)
        triples[path] = (base, read(repo, plan["integration"], path), theirs)

        # The acceptance regression predates the direct G2 payer-route
        # delta. Reconcile it independently from the exact common ancestor,
        # confirmed byte-identical to G1, rather than pretending it changed
        # in the direct payer-route commit. No silent overwrite of newer tests.
        if "g2_acceptance" in plan:
            spec=plan["g2_acceptance"]; apath=spec["path"]
            if apath in triples:raise ValueError("acceptance test overlaps existing projection")
            pin("G1/G2 unique common ancestor",git(repo,"merge-base","--all",plan["g1"],plan["g2_head"]).stdout.decode().split(),[spec["common_ancestor"]])
            ancestor=read(repo,spec["common_ancestor"],apath)
            acceptance=read(repo,plan["g2_head"],apath)
            pin("G2 acceptance common ancestor",blob(ancestor),spec["base_blob"])
            pin("G2 acceptance exact G1",blob(read(repo,plan["g1"],apath)),spec["base_blob"])
            pin("G2 acceptance head",blob(acceptance),spec["head_blob"])
            triples[apath]=(ancestor,read(repo,plan["integration"],apath),acceptance)
        if "g1_review_handoff" in plan:
            spec=plan["g1_review_patch"]; rpath=spec["path"]; test=spec["test"]
            if rpath==test or rpath in triples or test in triples:
                raise ValueError("review runtime or test overlaps existing projection")
            rbase=read(repo,plan["g1"],rpath)
            pin("review scope test absent on exact G1",blob(read(repo,plan["g1"],test)),None)
            patch=read(repo,plan["g1_review_handoff"],spec["patch"])
            outputs,receipt=project_runtime_handoff(spec,rbase,patch)
            report["review_runtime_handoff"]=receipt
            triples[rpath]=(rbase,read(repo,plan["integration"],rpath),outputs[rpath])
            triples[test]=(None,read(repo,plan["integration"],test),outputs[test])
        if "g2_review_handoff" in plan:
            spec=plan["g2_review_patch"]; ppath=spec["path"]; test=spec["test"]
            if ppath not in plan["g2_files"] or test in triples or test==ppath:
                raise ValueError("G2 candidate-set projection must extend exact pinned G2 file")
            pbase,pours,phead=triples[ppath]
            pin("G2 set test absent on exact G2 base",blob(read(repo,plan["g2_base"],test)),None)
            pin("G2 set test absent on exact G2 head",blob(read(repo,plan["g2_head"],test)),None)
            patch=read(repo,plan["g2_review_handoff"],spec["patch"])
            plan_stage=None
            if "g2_plan_review_handoff" in plan:
                next_spec=plan["g2_plan_review_patch"]; next_test=next_spec["test"]
                if next_test in triples or next_test in (test,ppath):
                    raise ValueError("G2 plan-set test overlaps existing projection")
                pin("G2 plan-set test absent on exact G2 base",blob(read(repo,plan["g2_base"],next_test)),None)
                pin("G2 plan-set test absent on exact G2 head",blob(read(repo,plan["g2_head"],next_test)),None)
                plan_stage=(next_spec,read(repo,plan["g2_plan_review_handoff"],next_spec["patch"]))
            outputs,receipts=project_g2_review_stack(spec,phead,patch,plan_stage)
            report["review_plan_handoff"]=receipts[0]
            if plan_stage is not None:
                report["review_plan_set_handoff"]=receipts[1]
            triples[ppath]=(pbase,pours,outputs.pop(ppath))
            for test,data in outputs.items():
                triples[test]=(None,read(repo,plan["integration"],test),data)

        if "g1_focus_handoff" in plan:
            spec=plan["g1_focus_patch"]; fpath=spec["path"]; test=spec["test"]
            if fpath==test or fpath in triples or test in triples:
                raise ValueError("focus scope preflight or test overlaps existing projection")
            fbase=read(repo,plan["g1"],fpath)
            pin("focus variant test absent on exact G1",blob(read(repo,plan["g1"],test)),None)
            patch=read(repo,plan["g1_focus_handoff"],spec["patch"])
            outputs,receipt=project_focus_handoff(spec,fbase,patch)
            report["focus_variant_handoff"]=receipt
            triples[fpath]=(fbase,read(repo,plan["integration"],fpath),outputs[fpath])
            triples[test]=(None,read(repo,plan["integration"],test),outputs[test])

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
