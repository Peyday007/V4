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
G2_OWNER_HEAD = "77a91738c85b9b981d1db1dca73be701e1e19fad"
G2_CURRENT_HEAD = "d9fdead9e4a2477cc73d83eccaf2b8ecb5d1aee9"
G2_RECEIPT_HEAD = "3921dc3a93ed195cdf9c13fee67851bdc70213dc"
G4_HEAD = "d1885894c2b10637d38d9fe80edc724db308c5e6"
G1_SCOPE_HEAD = "5dfe7d87c526d653af3bff9f5b9dd3005c3dec41"
G1_REVIEW_HEAD = "1e313038a9865a099b8799d50eea0c3f166939de"
G2_REVIEW_HEAD = "6f282e141728d74d65f126886fb6bc03c2f60ae0"
G2_PLAN_REVIEW_HEAD = "a0a6a0ff68da5b5ed6911f59358b219a1b481ec8"
G1_FOCUS_HEAD = "c3e513199e7d895f111c5fd67ce19a79fc17483c"
G4_PREFLIGHT_RECOVERY_HEAD = "b7d57ef7e2d145b81d94ad63ef7245bcc594250c"
G4_SOURCE_TRACE_HEAD = "72510f63eff1ab714c7519ad62d3800dd0a3f5de"
G1_TASK_HANDOFF = "ca39bd4d78ca2f58d1ba29c96091dd1eb1260bb8"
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
    "g2_owner_head": G2_OWNER_HEAD,
    "g2_owner_adoption": {
        "checkpoint": PREFIX+"GOAL_2_CHECKPOINT.md",
        "files": {
            PREFIX+"GOAL_2_CHECKPOINT.md": ("1188f707db8c9c69472354f95356c7291cce5827","b84f496d39c371f42bb032fa4566b44ec2d85efa"),
            PREFIX+"plan_integration.py": ("cdb96bc22e6732754276708fcd8685e79b63dbae","883131a80c2bd705a670d4ada091922c2c227cdd"),
            PREFIX+"test_candidate_review_set_alignment.py": (None,"e39b8150135dbc734918e80ff1dcf8d9a2e79664"),
            PREFIX+"test_plan_review_set_alignment.py": (None,"c69b276a32ddf81720cfa9a122fb60b3dfe71eb3"),
        },
    },
    "g2_current_head": G2_CURRENT_HEAD,
    "g2_current_files": {
        PREFIX+"GOAL_2_CHECKPOINT.md": ("b84f496d39c371f42bb032fa4566b44ec2d85efa","7bfb4b2c58c8b8f05e076e5c181a46ba25a0a0a2"),
        PREFIX+"planning.py": ("a70717e6303e16be5b8910495b068211253aa70c","1621b73b57dd018e1e9b5726cd24cdd1e13a8eb6"),
        PREFIX+"goal2_payer_fixed_pilot_replay.py": (None,"ef48af7f12c19f5a6bedde3b70620fba020fad8d"),
        PREFIX+"goal2_payer_fixed_pilot_replay_receipt.json": (None,"a404387d8adaddd79e2fe03024d2f3ced061c26b"),
        PREFIX+"test_payer_fixed_pilot.py": (None,"1a18d1b71e576ac657f59cb3e04bbb69e45a49e9"),
    },
    "g2_receipt_head": G2_RECEIPT_HEAD,
    "g2_receipt_files": {
        PREFIX+"GOAL_2_CHECKPOINT.md": ("7bfb4b2c58c8b8f05e076e5c181a46ba25a0a0a2","39f86979074ddc5081a18fadd72f43b788459773"),
        PREFIX+"plan_integration.py": ("883131a80c2bd705a670d4ada091922c2c227cdd","3bbb1e662d06f62f6dd23bf44645054acbb58d42"),
        PREFIX+"goal2_payer_receipt_binding_replay.py": (None,"392e4d8353249b0b5edb15858b8352cc63d007e8"),
        PREFIX+"goal2_payer_receipt_binding_replay_receipt.json": (None,"6c50d98a4c55c352668c51ffe9d07bee913f44be"),
        PREFIX+"test_payer_receipt_binding.py": (None,"4a2c48bbae9f392e0c193976069b321f9e018366"),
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
    "g4_preflight_recovery_handoff": G4_PREFLIGHT_RECOVERY_HEAD,
    "g4_preflight_recovery_patch": {
        "path": PREFIX+"research_preflight.py",
        "base_blob": "06a6bf15a54c3c63b0ee156b3fd996d81182268d",
        "patch": PREFIX+"integration_preflight/goal4_preflight_recovery_peer_handoff.patch",
        "patch_blob": "107712a2e4248f396bdf007c8c0965d0b7cced87",
        "patch_sha256": "38c1e5be12e9dfd3a515b03ea091c829f21c19fcbcf55182f8d3ea8cb81a56de",
        "projected_preflight_blob": "574afa3a6fadf7ab8f97ff7fa64e7e091406f51a",
        # Existing authoritative G4 regression and its import dependency,
        # exactly absent in pinned G1. No other G4 replay/history is added.
        "g4_files": {
            PREFIX+"test_goal4_preflight_recovery_handoff.py":"9344c4cb8dc6f2b39de59c971b3440bb52537951",
            PREFIX+"goal4_review_scope_replay.py":"e2bbaa07636e5489540ee10a1eb8dfacaeac3bf1",
        },
    },
    "g4_source_trace_handoff": G4_SOURCE_TRACE_HEAD,
    "g4_source_trace_patch": {
        "patch": PREFIX+"integration_preflight/goal4_source_trace_peer_handoff.patch",
        "patch_blob": "6f4da2a0595ee1b27d0ca2746025d7c88e015b36",
        "patch_sha256": "4f3f7c98d03d9638b0a667bd3ff7a2084e27f689a055f41028f2c4e79c11e38f",
        "files": {
            PREFIX+"goal4_attempt_attribution.py": (None,"ce1c6366c239797bfa6703f6c8745b1c58508e73"),
            PREFIX+"gpu_session.py": ("4f5de05722e957ccd99d422b05aaa45d7ab5c346","2da49df7954fa528b0d808791ddf609b25a8b956"),
            PREFIX+"market_sources.py": ("1567d5dc8a0f201f81a7f7c12d219123acfd38ce","ef4d2158f13718f23ddedf05a6a4553a3beb91ba"),
            PREFIX+"self_hosted.py": ("5283c698ed52e50de8ad5000f9d2857d6a2a7c61","85b7dfe5b7f8ee591856a8e90e363f0fa0667efd"),
            PREFIX+"test_goal4_attempt_attribution.py": (None,"89ad8f3487f79609f5b10cdb5cd1e907f9934dcf"),
            PREFIX+"test_goal4_source_snapshots.py": (None,"2eefa3e493254fcfd7f67d982de9c7e5695b0ad6"),
            PREFIX+"test_peer_g4_source_trace.py": (None,"80b7811e2bbad56d2700aa2f82b193667a07f231"),
        },
    },
    "g1_task_handoff": G1_TASK_HANDOFF,
    "g1_task_patch": {
        "patch": PREFIX+"integration_preflight/goal1_exclusive_task_replay_cli_handoff_v3.patch",
        "patch_blob": "ae94c3a9479bc2af2d397064195a3f5aa8093590",
        "patch_sha256": "23e5d37b36c302c60823cc082ac6914af6232acee5e7ebb0277130daef346c1a",
        "files": {
            PREFIX+"exclusive_task_review.py": ("fa9345f2cce3fedc044fb49516fae54e0e23030b","67cdd630e62a4dc5a36db4e56a5993897147a7b3"),
            PREFIX+"exclusive_task_replay.py": (None,"1986f3527c8130678695911a3dcf7a24a5c2e025"),
            PREFIX+"test_exclusive_task_review.py": ("55ca961f5194f35c3ed1e131a65137cdc019a06f","d5e8d58f3fcd20d52abe80a2b51a70ebbe58bf1c"),
            PREFIX+"test_exclusive_task_replay.py": (None,"0fb7ac08e1a935f301b88af68dc04561f42d3cef"),
        },
        "dependencies": {
            PREFIX+"reviewed_source_priority.py": "a6d0402f189cc42e4ef66a436458cb2f486c76eb",
        },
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


def project_preflight_recovery(spec, focus_spec, focus_projected, patch):
    """Preserve the earlier exact focus scope; append only bounded read recovery."""
    pin("preflight recovery exact focus path",spec["path"],focus_spec["path"])
    pin("preflight recovery exact focus predecessor",spec["base_blob"],focus_spec["projected_preflight_blob"])
    pin("preflight recovery exact predecessor bytes",blob(focus_projected),spec["base_blob"])
    pin(spec["patch"]+" git blob",blob(patch),spec["patch_blob"])
    pin(spec["patch"]+" SHA256",hashlib.sha256(patch).hexdigest(),spec["patch_sha256"])
    data=project(spec["path"],focus_projected,patch)
    pin("preflight recovery projected bytes",blob(data),spec["projected_preflight_blob"])
    receipt={"patch":spec["patch"],"patch_blob":spec["patch_blob"],"patch_sha256":spec["patch_sha256"],
             "base_preflight_blob":spec["base_blob"],"projected_preflight_blob":blob(data)}
    return data,receipt


def project_source_trace_handoff(spec, bases, patch):
    return project_exact_handoff(spec, bases, patch, "source trace")


def project_exact_handoff(spec, bases, patch, label):
    """Apply scoped pinned files only on disposable exact G1 inputs.

    Existing files and additions are independently merged against af2065
    later; never apply this handoff directly to a partially merged tree.
    """
    paths = sorted(spec["files"])
    pin(label+" exact base paths", sorted(bases), paths)
    pin(spec["patch"]+" git blob", blob(patch), spec["patch_blob"])
    pin(spec["patch"]+" SHA256", hashlib.sha256(patch).hexdigest(), spec["patch_sha256"])
    for name in paths:
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or str(path) != name:
            raise ValueError("invalid "+label+" path "+name)
        pin(label+" exact G1 base "+name,blob(bases[name]),spec["files"][name][0])
    before=[b"/dev/null" if bases[name] is None else b"a/"+name.encode() for name in paths]
    after=[b"b/"+name.encode() for name in paths]
    pin(spec["patch"]+" exact before scope",re.findall(br"^--- (.*?)$",patch,re.M),before)
    pin(spec["patch"]+" exact after scope",re.findall(br"^\+\+\+ (.*?)$",patch,re.M),after)
    with tempfile.TemporaryDirectory(prefix="brain-exact-handoff-projection-") as directory:
        root=Path(directory)
        for name,data in bases.items():
            if data is not None:
                dst = root/name
                dst.parent.mkdir(parents=True,exist_ok=True)
                dst.write_bytes(data)
        git(directory,"apply","--check","--whitespace=error","-",data=patch)
        git(directory,"apply","--whitespace=error","-",data=patch)
        actual={str(f.relative_to(root)) for f in root.rglob("*") if f.is_file() or f.is_symlink()}
        pin(spec["patch"]+" output paths",actual,set(paths))
        outputs={}
        for name in paths:
            f=root/name
            if f.is_symlink() or not f.is_file():
                raise ValueError("unexpected "+label+" projection file type "+name)
            outputs[name]=f.read_bytes()
            pin(spec["patch"]+" output "+name,blob(outputs[name]),spec["files"][name][1])
    receipt={"patch":spec["patch"],"patch_blob":spec["patch_blob"],"patch_sha256":spec["patch_sha256"],
             "files":{name:{"base_blob":blob(bases[name]),"projected_blob":blob(outputs[name])} for name in paths}}
    return outputs,receipt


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
        if ("g2_owner_head" in plan) != ("g2_owner_adoption" in plan):
            raise ValueError("incomplete current G2 owner adoption pin set")
        if "g2_owner_head" in plan:
            if "g2_plan_review_handoff" not in plan:
                raise ValueError("G2 owner adoption needs exact predecessor review-set handoffs")
            if not isinstance(plan["g2_owner_head"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g2_owner_head"]):
                raise ValueError("exact current G2 owner commit required")
            report["refs"]["g2_owner_head"]=plan["g2_owner_head"]
        if ("g2_current_head" in plan) != ("g2_current_files" in plan):
            raise ValueError("incomplete latest G2 direct-successor pin set")
        if "g2_current_head" in plan:
            if "g2_owner_head" not in plan:
                raise ValueError("latest G2 head requires exact owner review adoption predecessor")
            if not isinstance(plan["g2_current_head"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g2_current_head"]):
                raise ValueError("exact latest G2 current commit required")
            report["refs"]["g2_current_head"]=plan["g2_current_head"]
        if ("g2_receipt_head" in plan) != ("g2_receipt_files" in plan):
            raise ValueError("incomplete payer-receipt G2 direct-successor pin set")
        if "g2_receipt_head" in plan:
            if "g2_current_head" not in plan:
                raise ValueError("payer-receipt G2 head requires exact fixed-pilot predecessor")
            if not isinstance(plan["g2_receipt_head"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g2_receipt_head"]):
                raise ValueError("exact payer-receipt G2 current commit required")
            report["refs"]["g2_receipt_head"]=plan["g2_receipt_head"]
        if ("g1_focus_handoff" in plan) != ("g1_focus_patch" in plan):
            raise ValueError("incomplete G1 focus-variant handoff pin set")
        if "g1_focus_handoff" in plan:
            if not isinstance(plan["g1_focus_handoff"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g1_focus_handoff"]):
                raise ValueError("exact published G1 focus-variant handoff commit required")
            report["refs"]["g1_focus_handoff"]=plan["g1_focus_handoff"]
        if ("g4_preflight_recovery_handoff" in plan) != ("g4_preflight_recovery_patch" in plan):
            raise ValueError("incomplete G4 preflight recovery handoff pin set")
        if "g4_preflight_recovery_handoff" in plan:
            if "g1_focus_handoff" not in plan:
                raise ValueError("G4 preflight recovery requires exact focus-variant predecessor")
            if not isinstance(plan["g4_preflight_recovery_handoff"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g4_preflight_recovery_handoff"]):
                raise ValueError("exact published G4 preflight recovery handoff commit required")
            report["refs"]["g4_preflight_recovery_handoff"]=plan["g4_preflight_recovery_handoff"]
        if ("g4_source_trace_handoff" in plan) != ("g4_source_trace_patch" in plan):
            raise ValueError("incomplete G4 source-trace handoff pin set")
        if "g4_source_trace_handoff" in plan:
            if not isinstance(plan["g4_source_trace_handoff"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g4_source_trace_handoff"]):
                raise ValueError("exact published G4 source-trace handoff commit required")
            report["refs"]["g4_source_trace_handoff"]=plan["g4_source_trace_handoff"]
        if ("g1_task_handoff" in plan) != ("g1_task_patch" in plan):
            raise ValueError("incomplete G1 exclusive task handoff pin set")
        if "g1_task_handoff" in plan:
            if not isinstance(plan["g1_task_handoff"],str) or not re.fullmatch(r"[0-9a-f]{40}",plan["g1_task_handoff"]):
                raise ValueError("exact published G1 exclusive task handoff required")
            report["refs"]["g1_task_handoff"]=plan["g1_task_handoff"]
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
            if "g2_owner_head" in plan:
                owner=plan["g2_owner_adoption"]; checkpoint=owner["checkpoint"]
                # Owner has adopted the two worker handoffs in successor to
                # exact G2 payer-route head. Verify actual owner objects and
                # use them, not a re-application of worker patches to that head.
                expected=set(outputs)|{checkpoint}
                pin("current G2 owner exact changed paths",set(owner["files"]),expected)
                pin("current G2 owner direct parent",
                    git(repo,"rev-list","--parents","-n","1",plan["g2_owner_head"]).stdout.decode().split()[1:],
                    [plan["g2_head"]])
                changed=set(git(repo,"diff","--name-only","-z",plan["g2_head"],plan["g2_owner_head"],"--").stdout.decode().rstrip("\0").split("\0"))
                pin("current G2 owner actual changed paths",changed,expected)
                latest={}
                for name,(old,new) in owner["files"].items():
                    pin("current G2 owner parent blob "+name,blob(read(repo,plan["g2_head"],name)),old)
                    actual=read(repo,plan["g2_owner_head"],name)
                    pin("current G2 owner head blob "+name,blob(actual),new)
                    latest[name]=actual
                pin("current G2 owner plan matches exact projected worker runtime",
                    blob(latest[ppath]),blob(outputs[ppath]))
                triples[ppath]=(pbase,pours,latest.pop(ppath))
                cpbase,cpours,cphead=triples[checkpoint]
                pin("current G2 owner checkpoint parent",blob(cphead),owner["files"][checkpoint][0])
                cp_merge_base=cphead if cpours == cphead else cpbase
                triples[checkpoint]=(cp_merge_base,cpours,latest.pop(checkpoint))
                outputs.pop(ppath)
                rtest_bases={}
                for name,data in latest.items():
                    ours=read(repo,plan["integration"],name)
                    # If absent, adopt the authoritative owner test exactly.
                    # If old worker test or a local variant exists, merge from
                    # the exact worker version to preserve compatible coverage.
                    # Divergent overlapping content fails closed below.
                    base=outputs[name] if ours is not None else None
                    triples[name]=(base,ours,data)
                    rtest_bases[name]={"worker_blob":blob(outputs[name]),"chosen_merge_base":blob(base),
                                       "owner_blob":blob(data)}
                report["g2_owner_adoption"]={"checkpoint":checkpoint,"checkpoint_merge_base":blob(cp_merge_base),"files":owner["files"],
                                               "test_merge_bases":rtest_bases,
                                               "authority":"EXACT_OWNER_FILES_NOT_PATCH_REAPPLY_TO_OWNER_HEAD"}
            else:
                triples[ppath]=(pbase,pours,outputs.pop(ppath))
                for test,data in outputs.items():
                    triples[test]=(None,read(repo,plan["integration"],test),data)

        stages=[]
        if "g2_current_head" in plan:
            stages.append(("latest G2","g2_current_rollforward",plan["g2_owner_head"],
                           plan["g2_current_head"],plan["g2_current_files"]))
        if "g2_receipt_head" in plan:
            stages.append(("payer-receipt G2","g2_receipt_rollforward",plan["g2_current_head"],
                           plan["g2_receipt_head"],plan["g2_receipt_files"]))
        for label,report_key,parent,head,files in stages:
            pin(label+" direct parent",
                git(repo,"rev-list","--parents","-n","1",head).stdout.decode().split()[1:],
                [parent])
            changed=set(git(repo,"diff","--name-only","-z",parent,head,"--").stdout.decode().rstrip("\0").split("\0"))
            pin(label+" direct changed paths",changed,set(files))
            current_receipt={}
            for name,(old_pin,new_pin) in files.items():
                previous=read(repo,parent,name)
                latest=read(repo,head,name)
                pin(label+" predecessor blob "+name,blob(previous),old_pin)
                pin(label+" current blob "+name,blob(latest),new_pin)
                if name in triples:
                    base,ours,existing=triples[name]
                    pin(label+" exact prior upstream "+name,blob(existing),old_pin)
                    # Already integrated exact previous upstream is a safe
                    # merge base; do not replay its delta twice.
                    merge_base=previous if ours==previous else base
                else:
                    pin(label+" newly added path "+name,blob(previous),None)
                    merge_base=None
                    ours=read(repo,plan["integration"],name)
                triples[name]=(merge_base,ours,latest)
                current_receipt[name]={"predecessor_blob":old_pin,"current_blob":new_pin,"chosen_merge_base":blob(merge_base)}
            report[report_key]={"authority":"DIRECT_OWNER_SUCCESSOR_EXACT_CURRENT_FILES","files":current_receipt}

        if "g1_focus_handoff" in plan:
            spec=plan["g1_focus_patch"]; fpath=spec["path"]; test=spec["test"]
            if fpath==test or fpath in triples or test in triples:
                raise ValueError("focus scope preflight or test overlaps existing projection")
            fbase=read(repo,plan["g1"],fpath)
            pin("focus variant test absent on exact G1",blob(read(repo,plan["g1"],test)),None)
            patch=read(repo,plan["g1_focus_handoff"],spec["patch"])
            outputs,receipt=project_focus_handoff(spec,fbase,patch)
            report["focus_variant_handoff"]=receipt
            if "g4_preflight_recovery_handoff" in plan:
                recovery=plan["g4_preflight_recovery_patch"]
                patch=read(repo,plan["g4_preflight_recovery_handoff"],recovery["patch"])
                outputs[fpath],recovered_receipt=project_preflight_recovery(recovery,spec,outputs[fpath],patch)
                regression_files={}
                for name,expected in recovery["g4_files"].items():
                    if name in triples or name in outputs:
                        raise ValueError("preflight recovery regression overlaps existing projection "+name)
                    pin("preflight recovery regression absent on exact G1 "+name,
                        blob(read(repo,plan["g1"],name)),None)
                    data=read(repo,plan["g4_head"],name)
                    pin("preflight recovery exact G4 regression "+name,blob(data),expected)
                    regression_files[name]=blob(data)
                    triples[name]=(None,read(repo,plan["integration"],name),data)
                report["preflight_recovery_handoff"]=dict(recovered_receipt,regression_files=regression_files)
            triples[fpath]=(fbase,read(repo,plan["integration"],fpath),outputs[fpath])
            triples[test]=(None,read(repo,plan["integration"],test),outputs[test])

        if "g4_source_trace_handoff" in plan:
            spec=plan["g4_source_trace_patch"]
            if set(spec["files"]) & set(triples):
                raise ValueError("source trace handoff overlaps existing projection")
            bases={name:read(repo,plan["g1"],name) for name in spec["files"]}
            patch=read(repo,plan["g4_source_trace_handoff"],spec["patch"])
            outputs,receipt=project_source_trace_handoff(spec,bases,patch)
            report["source_trace_handoff"]=receipt
            for name,data in outputs.items():
                triples[name]=(bases[name],read(repo,plan["integration"],name),data)

        if "g1_task_handoff" in plan:
            spec=plan["g1_task_patch"]
            if set(spec["files"]) & set(triples):
                raise ValueError("exclusive task handoff overlaps existing projection")
            if not spec.get("dependencies") or (set(spec["dependencies"]) & (set(triples)|set(spec["files"]))):
                raise ValueError("exclusive task dependency set missing or overlaps projection")
            dependencies={}
            for name,expected in spec["dependencies"].items():
                pin("exclusive task exact G1 dependency "+name,blob(read(repo,plan["g1"],name)),expected)
                # This is the source-scope implementation used by the
                # stage and replay. No proven compatibility with arbitrary
                # variants. Do not overwrite it or silently run across drift.
                pin("exclusive task integration dependency "+name,blob(read(repo,plan["integration"],name)),expected)
                dependencies[name]=expected
            bases={name:read(repo,plan["g1"],name) for name in spec["files"]}
            patch=read(repo,plan["g1_task_handoff"],spec["patch"])
            outputs,receipt=project_exact_handoff(spec,bases,patch,"exclusive task")
            report["exclusive_task_handoff"]=dict(receipt,unchanged_dependencies=dependencies,
                authority="OWNER_REVIEW_ONLY_NOT_AUTHENTICATED_NOT_RENTAL")
            for name,data in outputs.items():
                triples[name]=(bases[name],read(repo,plan["integration"],name),data)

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
