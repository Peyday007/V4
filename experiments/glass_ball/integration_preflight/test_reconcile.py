"""Synthetic disposable repos only — no access to the unpublished real bundle."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from reconcile import blob, git, reconcile

PATH = "src/investigation.py"
G2_PATH = "src/planning.py"
G2_TEST = "src/test_route.py"
PATCH = "handoff.patch"
BASE = b"guard=old\n\nfirst\n\nthird\n\ncoverage=old\n\nx\n\ny\n\nrepair=old\n"
G1_INTEGRATED = BASE.replace(b"guard=old",b"guard=commission-only-deny")
G4_PROJECTED = BASE.replace(b"coverage=old",b"coverage=typed-diagnostic").replace(b"repair=old",b"repair=preserve-unknown-cost")
EXPECTED = G4_PROJECTED.replace(b"guard=old",b"guard=commission-only-deny")
G2_BASE = b"lineage=old\n\na\n\nb\n\npayer=old\n"
G2_INTEGRATED = b"lineage=receipt-bound\n\na\n\nb\n\npayer=old\n"
G2_HEAD = b"lineage=old\n\na\n\nb\n\npayer=dated-principal\n"
G2_EXPECT = b"lineage=receipt-bound\n\na\n\nb\n\npayer=dated-principal\n"
# Separate G2 review-set guard from the already pinned payer-route delta.
G2_REVIEW_SUFFIX = b"\n1\n\n2\n\n3\n\n4\n\nreview_set=old\n"
G2_BASE += G2_REVIEW_SUFFIX
G2_INTEGRATED += G2_REVIEW_SUFFIX
G2_HEAD += G2_REVIEW_SUFFIX
G2_EXPECT += G2_REVIEW_SUFFIX
G2_REVIEW_PROJECTED = G2_HEAD.replace(b"review_set=old",b"review_set=atomic-ref-set")
G2_REVIEW_EXPECT = G2_EXPECT.replace(b"review_set=old",b"review_set=atomic-ref-set")
G2_REVIEW_PATCH = "g2_review.patch"
G2_REVIEW_TEST = "src/test_candidate_review_set.py"
G2_REVIEW_TEST_BYTES = b"assert misplaced_candidate_review_holds_set()\n"
G2_PLAN_SUFFIX = b"\n5\n\n6\n\n7\n\n8\n\nplan_review_set=old\n"
G2_BASE += G2_PLAN_SUFFIX
G2_INTEGRATED += G2_PLAN_SUFFIX
G2_HEAD += G2_PLAN_SUFFIX
G2_EXPECT += G2_PLAN_SUFFIX
G2_REVIEW_PROJECTED += G2_PLAN_SUFFIX
G2_REVIEW_EXPECT += G2_PLAN_SUFFIX
G2_PLAN_REVIEW_PROJECTED = G2_REVIEW_PROJECTED.replace(b"plan_review_set=old",b"plan_review_set=atomic-claim-set")
G2_PLAN_REVIEW_EXPECT = G2_REVIEW_EXPECT.replace(b"plan_review_set=old",b"plan_review_set=atomic-claim-set")
G2_PLAN_REVIEW_PATCH = "g2_plan_review.patch"
G2_PLAN_REVIEW_TEST = "src/test_plan_review_set.py"
G2_PLAN_REVIEW_TEST_BYTES = b"assert unresolved_plan_reference_holds_claim_routing()\n"
NEW_TEST = b"assert pressure_guard_is_active()\n"
METRIC_PATCH = "metric.patch"
PAYER_PATCH = "payer.patch"
METRIC_TEST = "src/test_metric.py"
PAYER_TEST = "src/test_payer.py"
METRIC_BYTES = b"assert exact_scope_span_is_retained()\n"
PAYER_BYTES = b"assert other_payee_is_not_own_receipt()\n"
METRIC_PROJECTED = G4_PROJECTED.replace(b"\nfirst\n",b"\nmetric=span-preserving\n")
PAYER_PROJECTED = METRIC_PROJECTED.replace(b"\ny\n",b"\npayer=distinct-receipt\n")
SCOPE_EXPECT = PAYER_PROJECTED.replace(b"guard=old",b"guard=commission-only-deny")
RUNTIME_PATH = "src/runtime.py"
RUNTIME_TEST = "src/test_review_runtime.py"
RUNTIME_PATCH = "runtime.patch"
RUNTIME_BASE = b"cli=old\n\n1\n\n2\n\n3\n\n4\n\nreview_scope=old\n\n5\n\n6\n\n7\n\n8\n\nidentity=old\n"
RUNTIME_SCOPE = RUNTIME_BASE.replace(b"review_scope=old",b"review_scope=unique-current-packet")
RUNTIME_PROJECTED = RUNTIME_SCOPE.replace(b"identity=old",b"identity=exact-authority")
RUNTIME_PARTIAL = RUNTIME_SCOPE.replace(b"cli=old",b"cli=protected-integrated")
RUNTIME_EXPECT = RUNTIME_PROJECTED.replace(b"cli=old",b"cli=protected-integrated")
REVIEW_TEST_BYTES = b"assert conflicting_candidate_reviews_are_held()\n"
ACCEPTANCE_PATH = "src/test_acceptance.py"
ACCEPTANCE_BASE = b"receipt_guard=old\n\n1\n\n2\n\n3\n\n4\n\npreproof_cap=old\n"
ACCEPTANCE_HEAD = ACCEPTANCE_BASE.replace(b"preproof_cap=old",b"preproof_cap=bounded")
ACCEPTANCE_EXPECT = ACCEPTANCE_HEAD.replace(b"receipt_guard=old",b"receipt_guard=external-proof")
FOCUS_PATH = "src/research_preflight.py"
FOCUS_TEST = "src/test_focus_variant_scope.py"
FOCUS_PATCH = "focus.patch"
FOCUS_BASE = b"admission_recovery=old\n\n1\n\n2\n\n3\n\n4\n\nfocus_variant=old\n"
FOCUS_PROJECTED = FOCUS_BASE.replace(b"focus_variant=old",b"focus_variant=exact-ledger-frame")
FOCUS_INTEGRATED = FOCUS_BASE.replace(b"admission_recovery=old",b"admission_recovery=canonical-verified")
FOCUS_EXPECT = FOCUS_PROJECTED.replace(b"admission_recovery=old",b"admission_recovery=canonical-verified")
FOCUS_TEST_BYTES = b"assert explicit_focus_variant_never_inherits_old_scope()\n"


class ReconcileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root/"repo"
        self.repo.mkdir()
        git(self.repo,"init","--quiet")
        git(self.repo,"config","user.name","synthetic")
        git(self.repo,"config","user.email","synthetic@example.invalid")
        self.g1 = self.commit({PATH: BASE, G2_PATH: G2_BASE,RUNTIME_PATH:RUNTIME_BASE,ACCEPTANCE_PATH:ACCEPTANCE_BASE,FOCUS_PATH:FOCUS_BASE},"base")
        # Acceptance regression predates the direct G2 delta, as in the real graph.
        self.g2_base = self.commit({ACCEPTANCE_PATH:ACCEPTANCE_HEAD},"prior Goal2 acceptance")
        self.g2_head = self.commit({G2_PATH: G2_HEAD,G2_TEST: NEW_TEST},"Goal2")
        git(self.repo,"checkout","--detach",self.g1)
        self.write(PATH,G4_PROJECTED)
        patch = git(self.repo,"diff","--",PATH).stdout
        self.write(PATH,BASE)
        self.g4_head = self.commit({PATCH: patch},"Goal4")
        self.plan = {"g1":self.g1,"g2_base":self.g2_base,"g2_head":self.g2_head,
            "g4_head":self.g4_head,"g2_files":{G2_PATH:(blob(G2_BASE),blob(G2_HEAD)),
            G2_TEST:(None,blob(NEW_TEST))}, "g4_patch":PATCH,"g4_path":PATH,
            "g4_patch_blob":blob(patch),"g4_patch_sha256":hashlib.sha256(patch).hexdigest(),
            "g4_base_blob":blob(BASE),"g4_projection_blob":blob(G4_PROJECTED)}
        git(self.repo,"checkout","--detach",self.g1)
        self.output = self.root/"preview"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self,path,data):
        out = self.repo/path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)

    def commit(self,files,message):
        for path,data in files.items():
            self.write(path,data)
        git(self.repo,"add","--all")
        git(self.repo,"commit","--quiet","-m",message)
        return git(self.repo,"rev-parse","HEAD").stdout.decode().strip()

    def run_preview(self,files):
        self.plan["integration"] = self.commit(files,"integration")
        git(self.repo,"status","--porcelain")
        original_head = git(self.repo,"rev-parse","HEAD").stdout
        original_status = git(self.repo,"status","--porcelain").stdout
        result = reconcile(self.repo,self.plan,self.output)
        self.assertEqual(git(self.repo,"rev-parse","HEAD").stdout,original_head)
        self.assertEqual(git(self.repo,"status","--porcelain").stdout,original_status)
        return result

    def apply_preview(self):
        data = (self.output/"candidate.patch").read_bytes()
        if data:
            git(self.repo,"apply","--check","-",data=data)
            git(self.repo,"apply","-",data=data)

    def add_scope_stack(self):
        # Build two exact synthetic sequential patches over the G4 projection.
        self.commit({PATH:G4_PROJECTED},"synthetic G4 projection")
        self.write(PATH,METRIC_PROJECTED)
        self.write(METRIC_TEST,METRIC_BYTES)
        git(self.repo,"add","--all")
        metric=git(self.repo,"diff","--cached","--",PATH,METRIC_TEST).stdout
        git(self.repo,"commit","--quiet","-m","synthetic metric stage")
        self.write(PATH,PAYER_PROJECTED)
        self.write(PAYER_TEST,PAYER_BYTES)
        git(self.repo,"add","--all")
        payer=git(self.repo,"diff","--cached","--",PATH,PAYER_TEST).stdout
        git(self.repo,"commit","--quiet","-m","synthetic payer stage")
        handoff=self.commit({METRIC_PATCH:metric,PAYER_PATCH:payer},"owner handoff artifacts")
        git(self.repo,"checkout","--detach",self.g1)
        self.plan["g1_scope_handoff"]=handoff
        self.plan["g1_scope_patches"]=[
            {"patch":METRIC_PATCH,"patch_blob":blob(metric),"patch_sha256":hashlib.sha256(metric).hexdigest(),
             "projected_investigation_blob":blob(METRIC_PROJECTED),"test":METRIC_TEST,"test_blob":blob(METRIC_BYTES)},
            {"patch":PAYER_PATCH,"patch_blob":blob(payer),"patch_sha256":hashlib.sha256(payer).hexdigest(),
             "projected_investigation_blob":blob(PAYER_PROJECTED),"test":PAYER_TEST,"test_blob":blob(PAYER_BYTES)}
        ]

    def add_runtime_and_acceptance(self):
        self.write(RUNTIME_PATH,RUNTIME_PROJECTED)
        self.write(RUNTIME_TEST,REVIEW_TEST_BYTES)
        git(self.repo,"add","--all")
        patch_bytes=git(self.repo,"diff","--cached","--",RUNTIME_PATH,RUNTIME_TEST).stdout
        git(self.repo,"commit","--quiet","-m","synthetic G1 review scope stage")
        handoff=self.commit({RUNTIME_PATCH:patch_bytes},"synthetic review runtime handoff")
        git(self.repo,"checkout","--detach",self.g1)
        self.plan["g1_review_handoff"]=handoff
        self.plan["g1_review_patch"]={"path":RUNTIME_PATH,"base_blob":blob(RUNTIME_BASE),
            "patch":RUNTIME_PATCH,"patch_blob":blob(patch_bytes),"patch_sha256":hashlib.sha256(patch_bytes).hexdigest(),
            "projected_runtime_blob":blob(RUNTIME_PROJECTED),"test":RUNTIME_TEST,"test_blob":blob(REVIEW_TEST_BYTES)}
        self.plan["g2_acceptance"]={"common_ancestor":self.g1,"path":ACCEPTANCE_PATH,
            "base_blob":blob(ACCEPTANCE_BASE),"head_blob":blob(ACCEPTANCE_HEAD)}

    def add_g2_review_stack(self):
        git(self.repo,"checkout","--detach",self.g2_head)
        self.write(G2_PATH,G2_REVIEW_PROJECTED)
        self.write(G2_REVIEW_TEST,G2_REVIEW_TEST_BYTES)
        git(self.repo,"add","--all")
        patch_bytes=git(self.repo,"diff","--cached","--",G2_PATH,G2_REVIEW_TEST).stdout
        git(self.repo,"commit","--quiet","-m","synthetic G2 candidate-set stage")
        handoff=self.commit({G2_REVIEW_PATCH:patch_bytes},"synthetic G2 candidate-set handoff")
        git(self.repo,"checkout","--detach",self.g1)
        self.plan["g2_review_handoff"]=handoff
        self.plan["g2_review_patch"]={"path":G2_PATH,"base_blob":blob(G2_HEAD),
            "patch":G2_REVIEW_PATCH,"patch_blob":blob(patch_bytes),"patch_sha256":hashlib.sha256(patch_bytes).hexdigest(),
            "projected_plan_blob":blob(G2_REVIEW_PROJECTED),"test":G2_REVIEW_TEST,"test_blob":blob(G2_REVIEW_TEST_BYTES)}

    def add_focus_stack(self):
        self.write(FOCUS_PATH,FOCUS_PROJECTED)
        self.write(FOCUS_TEST,FOCUS_TEST_BYTES)
        git(self.repo,"add","--all")
        patch_bytes=git(self.repo,"diff","--cached","--",FOCUS_PATH,FOCUS_TEST).stdout
        git(self.repo,"commit","--quiet","-m","synthetic focus guard")
        handoff=self.commit({FOCUS_PATCH:patch_bytes},"synthetic G1 focus handoff")
        git(self.repo,"checkout","--detach",self.g1)
        self.plan["g1_focus_handoff"]=handoff
        self.plan["g1_focus_patch"]={"path":FOCUS_PATH,"base_blob":blob(FOCUS_BASE),
            "patch":FOCUS_PATCH,"patch_blob":blob(patch_bytes),"patch_sha256":hashlib.sha256(patch_bytes).hexdigest(),
            "projected_preflight_blob":blob(FOCUS_PROJECTED),"test":FOCUS_TEST,"test_blob":blob(FOCUS_TEST_BYTES)}

    def test_focus_guard_preserves_integrated_admission_recovery(self):
        self.add_focus_stack()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,FOCUS_PATH:FOCUS_INTEGRATED})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED",r)
        self.assertEqual(r["focus_variant_handoff"]["base_preflight_blob"],blob(FOCUS_BASE))
        self.assertEqual(r["focus_variant_handoff"]["projected_preflight_blob"],blob(FOCUS_PROJECTED))
        self.assertEqual(r["files"][FOCUS_PATH]["preview_blob"],blob(FOCUS_EXPECT))
        self.apply_preview()
        self.assertEqual((self.repo/FOCUS_PATH).read_bytes(),FOCUS_EXPECT)
        self.assertEqual((self.repo/FOCUS_TEST).read_bytes(),FOCUS_TEST_BYTES)

    def test_focus_guard_competing_scope_conflict_blocks_all_patch(self):
        self.add_focus_stack()
        competing=FOCUS_INTEGRATED.replace(b"focus_variant=old",b"focus_variant=inherit-unrelated-frame")
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,FOCUS_PATH:competing})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["conflicts"],[FOCUS_PATH])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_focus_guard_competing_added_test_conflict(self):
        self.add_focus_stack()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,FOCUS_TEST:b"conflicting test\n"})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["files"][FOCUS_TEST]["status"],"CONFLICT_ADD_DELETE")
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_focus_guard_wrong_projection_pin_blocks(self):
        self.add_focus_stack()
        self.plan["g1_focus_patch"]["projected_preflight_blob"]="0"*40
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertIn("focus.patch output "+FOCUS_PATH,r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def add_g2_plan_review_stack(self):
        self.add_g2_review_stack()
        git(self.repo,"checkout","--detach",self.g2_head)
        self.commit({G2_PATH:G2_REVIEW_PROJECTED,G2_REVIEW_TEST:G2_REVIEW_TEST_BYTES},"synthetic G2 candidate predecessor")
        self.write(G2_PATH,G2_PLAN_REVIEW_PROJECTED)
        self.write(G2_PLAN_REVIEW_TEST,G2_PLAN_REVIEW_TEST_BYTES)
        git(self.repo,"add","--all")
        patch_bytes=git(self.repo,"diff","--cached","--",G2_PATH,G2_PLAN_REVIEW_TEST).stdout
        git(self.repo,"commit","--quiet","-m","synthetic G2 plan-set stage")
        handoff=self.commit({G2_PLAN_REVIEW_PATCH:patch_bytes},"synthetic G2 plan-set handoff")
        git(self.repo,"checkout","--detach",self.g1)
        self.plan["g2_plan_review_handoff"]=handoff
        self.plan["g2_plan_review_patch"]={"path":G2_PATH,"base_blob":blob(G2_REVIEW_PROJECTED),
            "patch":G2_PLAN_REVIEW_PATCH,"patch_blob":blob(patch_bytes),"patch_sha256":hashlib.sha256(patch_bytes).hexdigest(),
            "projected_plan_blob":blob(G2_PLAN_REVIEW_PROJECTED),"test":G2_PLAN_REVIEW_TEST,"test_blob":blob(G2_PLAN_REVIEW_TEST_BYTES)}

    def test_plan_set_partial_previous_application_keeps_candidate_test_and_receipt_lineage(self):
        self.add_g2_plan_review_stack()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_REVIEW_EXPECT,G2_REVIEW_TEST:G2_REVIEW_TEST_BYTES})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED",r)
        self.assertEqual(r["files"][G2_PATH]["base_blob"],blob(G2_BASE))
        self.assertEqual(r["review_plan_handoff"]["projected_plan_blob"],blob(G2_REVIEW_PROJECTED))
        self.assertEqual(r["review_plan_set_handoff"]["base_plan_blob"],blob(G2_REVIEW_PROJECTED))
        self.assertEqual(r["review_plan_set_handoff"]["projected_plan_blob"],blob(G2_PLAN_REVIEW_PROJECTED))
        self.assertEqual(r["files"][G2_REVIEW_TEST]["status"],"ALREADY_PRESENT_OR_EQUAL")
        self.assertNotIn(b"diff --git a/"+G2_REVIEW_TEST.encode(),(self.output/"candidate.patch").read_bytes())
        self.apply_preview()
        self.assertEqual((self.repo/G2_PATH).read_bytes(),G2_PLAN_REVIEW_EXPECT)
        self.assertEqual((self.repo/G2_PLAN_REVIEW_TEST).read_bytes(),G2_PLAN_REVIEW_TEST_BYTES)
        self.assertEqual((self.repo/G2_PATH).read_bytes().count(b"review_set=atomic-ref-set"),1)

    def test_plan_set_conflicting_existing_claim_guard_fails_closed(self):
        self.add_g2_plan_review_stack()
        competing=G2_REVIEW_EXPECT.replace(b"plan_review_set=old",b"plan_review_set=favorable-subset")
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:competing})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["conflicts"],[G2_PATH])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_plan_set_conflicting_added_test_fails_closed(self):
        self.add_g2_plan_review_stack()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_REVIEW_EXPECT,G2_PLAN_REVIEW_TEST:b"conflicting added test\n"})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["files"][G2_PLAN_REVIEW_TEST]["status"],"CONFLICT_ADD_DELETE")
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_plan_set_wrong_predecessor_or_order_fails_closed(self):
        self.add_g2_plan_review_stack()
        self.plan["g2_review_patch"],self.plan["g2_plan_review_patch"]=self.plan["g2_plan_review_patch"],self.plan["g2_review_patch"]
        self.plan["g2_review_handoff"],self.plan["g2_plan_review_handoff"]=self.plan["g2_plan_review_handoff"],self.plan["g2_review_handoff"]
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_EXPECT})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertIn("review plan exact G2 head",r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_plan_set_missing_candidate_predecessor_fails_closed(self):
        self.add_g2_plan_review_stack()
        self.plan.pop("g2_review_patch");self.plan.pop("g2_review_handoff")
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_EXPECT})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertIn("requires exact preceding candidate-set handoff",r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_all_handoffs_partial_prior_application_merge_without_repeating_g2_payer(self):
        self.add_scope_stack();self.add_runtime_and_acceptance();self.add_g2_review_stack()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_EXPECT,RUNTIME_PATH:RUNTIME_PARTIAL,
                           ACCEPTANCE_PATH:ACCEPTANCE_EXPECT, RUNTIME_TEST:REVIEW_TEST_BYTES})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED",r)
        self.assertEqual(r["files"][G2_PATH]["base_blob"],blob(G2_BASE))
        self.assertEqual(r["review_plan_handoff"]["base_plan_blob"],blob(G2_HEAD))
        self.assertEqual(r["review_plan_handoff"]["projected_plan_blob"],blob(G2_REVIEW_PROJECTED))
        self.assertEqual(r["files"][G2_PATH]["preview_blob"],blob(G2_REVIEW_EXPECT))
        self.apply_preview()
        for name,expected in ((PATH,SCOPE_EXPECT),(G2_PATH,G2_REVIEW_EXPECT),(RUNTIME_PATH,RUNTIME_EXPECT),(RUNTIME_TEST,REVIEW_TEST_BYTES),
            (ACCEPTANCE_PATH,ACCEPTANCE_EXPECT),(G2_REVIEW_TEST,G2_REVIEW_TEST_BYTES)):
            self.assertEqual((self.repo/name).read_bytes(),expected)
        self.assertEqual((self.repo/G2_PATH).read_bytes().count(b"payer=dated-principal"),1)

    def test_g2_candidate_set_conflicting_guard_fails_closed(self):
        self.add_g2_review_stack()
        competing=G2_EXPECT.replace(b"review_set=old",b"review_set=choose-favorable-subset")
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:competing})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["conflicts"],[G2_PATH])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_g2_candidate_set_conflicting_test_fails_closed(self):
        self.add_g2_review_stack()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_EXPECT,G2_REVIEW_TEST:b"conflicting test\n"})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["files"][G2_REVIEW_TEST]["status"],"CONFLICT_ADD_DELETE")
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_g2_wrong_combined_projection_pin_blocks(self):
        self.add_g2_review_stack()
        self.plan["g2_review_patch"]["projected_plan_blob"]="0"*40
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_EXPECT})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertIn("g2_review.patch output "+G2_PATH,r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_runtime_partial_overlap_preserves_cli_and_acceptance_adds_missing_hunk(self):
        self.add_runtime_and_acceptance()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,RUNTIME_PATH:RUNTIME_PARTIAL,
             ACCEPTANCE_PATH:ACCEPTANCE_BASE.replace(b"receipt_guard=old",b"receipt_guard=external-proof")})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED",r)
        self.assertEqual(r["files"][RUNTIME_PATH]["base_blob"],blob(RUNTIME_BASE))
        self.assertEqual(r["files"][RUNTIME_PATH]["preview_blob"],blob(RUNTIME_EXPECT))
        self.assertEqual(r["review_runtime_handoff"]["projected_runtime_blob"],blob(RUNTIME_PROJECTED))
        self.assertEqual(r["files"][ACCEPTANCE_PATH]["preview_blob"],blob(ACCEPTANCE_EXPECT))
        self.apply_preview()
        self.assertEqual((self.repo/RUNTIME_PATH).read_bytes(),RUNTIME_EXPECT)
        self.assertEqual((self.repo/RUNTIME_TEST).read_bytes(),REVIEW_TEST_BYTES)
        self.assertEqual((self.repo/ACCEPTANCE_PATH).read_bytes(),ACCEPTANCE_EXPECT)
        self.assertEqual((self.repo/RUNTIME_PATH).read_bytes().count(b"review_scope=unique-current-packet"),1)

    def test_runtime_competing_scope_guard_fails_closed(self):
        self.add_runtime_and_acceptance()
        competing=RUNTIME_PARTIAL.replace(b"identity=old",b"identity=untrusted-transport")
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,RUNTIME_PATH:competing})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["conflicts"],[RUNTIME_PATH])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_runtime_added_test_competing_content_fails_closed(self):
        self.add_runtime_and_acceptance()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,RUNTIME_TEST:b"conflicting prior test\n"})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["files"][RUNTIME_TEST]["status"],"CONFLICT_ADD_DELETE")
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_existing_g2_acceptance_and_additional_receipt_test_is_preserved(self):
        self.add_runtime_and_acceptance()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,RUNTIME_PATH:RUNTIME_EXPECT,
                            RUNTIME_TEST:REVIEW_TEST_BYTES,ACCEPTANCE_PATH:ACCEPTANCE_EXPECT})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED",r)
        patch_bytes=(self.output/"candidate.patch").read_bytes()
        for path in (RUNTIME_PATH,RUNTIME_TEST,ACCEPTANCE_PATH):
            self.assertNotIn(b"diff --git a/"+path.encode(),patch_bytes)
        self.assertEqual(r["files"][ACCEPTANCE_PATH]["preview_blob"],blob(ACCEPTANCE_EXPECT))

    def test_competing_acceptance_edit_fails_closed(self):
        self.add_runtime_and_acceptance()
        competing=ACCEPTANCE_BASE.replace(b"preproof_cap=old",b"preproof_cap=unbounded")
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,ACCEPTANCE_PATH:competing})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["conflicts"],[ACCEPTANCE_PATH])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_wrong_runtime_patch_digest_blocks(self):
        self.add_runtime_and_acceptance()
        self.plan["g1_review_patch"]["patch_sha256"]="0"*64
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertIn("runtime.patch SHA256",r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_wrong_g2_acceptance_ancestor_blocks(self):
        self.add_runtime_and_acceptance()
        self.plan["g2_acceptance"]["common_ancestor"]=self.g2_base
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertIn("unique common ancestor",r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_scope_stack_and_g2_merge_preserve_guards(self):
        self.add_scope_stack()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED",r)
        self.assertEqual(len(r["scope_stack"]),2)
        self.assertEqual(r["scope_stack"][0]["projected_investigation_blob"],blob(METRIC_PROJECTED))
        self.assertEqual(r["scope_stack"][1]["projected_investigation_blob"],blob(PAYER_PROJECTED))
        self.assertEqual(r["files"][PATH]["base_blob"],blob(BASE))
        self.assertEqual(r["files"][PATH]["preview_blob"],blob(SCOPE_EXPECT))
        self.apply_preview()
        self.assertEqual((self.repo/PATH).read_bytes(),SCOPE_EXPECT)
        self.assertEqual((self.repo/G2_PATH).read_bytes(),G2_EXPECT)
        self.assertEqual((self.repo/G2_TEST).read_bytes(),NEW_TEST)
        self.assertEqual((self.repo/METRIC_TEST).read_bytes(),METRIC_BYTES)
        self.assertEqual((self.repo/PAYER_TEST).read_bytes(),PAYER_BYTES)

    def test_scope_partial_application_only_adds_missing_hunks_and_test(self):
        self.add_scope_stack()
        partial=G1_INTEGRATED.replace(b"\nfirst\n",b"\nmetric=span-preserving\n").replace(b"coverage=old",b"coverage=typed-diagnostic")
        r=self.run_preview({PATH:partial,G2_PATH:G2_INTEGRATED,METRIC_TEST:METRIC_BYTES})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED",r)
        self.assertEqual(r["files"][METRIC_TEST]["status"],"ALREADY_PRESENT_OR_EQUAL")
        self.assertNotIn(b"diff --git a/"+METRIC_TEST.encode(),(self.output/"candidate.patch").read_bytes())
        self.apply_preview()
        self.assertEqual((self.repo/PATH).read_bytes(),SCOPE_EXPECT)
        self.assertEqual((self.repo/PAYER_TEST).read_bytes(),PAYER_BYTES)
        self.assertEqual((self.repo/PATH).read_bytes().count(b"metric=span-preserving"),1)

    def test_complete_scope_stack_application_is_not_duplicated(self):
        self.add_scope_stack()
        r=self.run_preview({PATH:SCOPE_EXPECT,G2_PATH:G2_EXPECT,G2_TEST:NEW_TEST,
                            METRIC_TEST:METRIC_BYTES,PAYER_TEST:PAYER_BYTES})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED",r)
        self.assertEqual((self.output/"candidate.patch").read_bytes(),b"")

    def test_scope_conflict_in_existing_integration_fails_closed(self):
        self.add_scope_stack()
        competing=G1_INTEGRATED.replace(b"\nfirst\n",b"\nmetric=different-semantic-guard\n")
        r=self.run_preview({PATH:competing,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["conflicts"],[PATH])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_conflicting_added_scope_test_fails_closed(self):
        self.add_scope_stack()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,PAYER_TEST:b"wrong test\n"})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT",r)
        self.assertEqual(r["files"][PAYER_TEST]["status"],"CONFLICT_ADD_DELETE")
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_wrong_scope_patch_sha_fails_closed(self):
        self.add_scope_stack()
        self.plan["g1_scope_patches"][0]["patch_sha256"]="0"*64
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertIn("metric.patch SHA256",r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_wrong_scope_projection_or_test_pin_fails_closed(self):
        self.add_scope_stack()
        # Check the test pin specifically, not only the investigation file.
        self.plan["g1_scope_patches"][1]["test_blob"]="0"*40
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertIn("payer.patch output "+PAYER_TEST,r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_wrong_scope_stage_order_fails_closed(self):
        self.add_scope_stack()
        self.plan["g1_scope_patches"].reverse()
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT",r)
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_clean_three_way_preserves_both_guards(self):
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED")
        self.assertEqual(r["files"][PATH]["status"],"CLEAN_THREE_WAY_REVIEW_REQUIRED")
        self.apply_preview()
        self.assertEqual((self.repo/PATH).read_bytes(),EXPECTED)
        self.assertEqual((self.repo/G2_PATH).read_bytes(),G2_EXPECT)
        self.assertEqual((self.repo/G2_TEST).read_bytes(),NEW_TEST)

    def test_complete_previous_application_is_not_duplicated(self):
        r=self.run_preview({PATH:EXPECTED,G2_PATH:G2_EXPECT,G2_TEST:NEW_TEST})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED")
        self.assertEqual((self.output/"candidate.patch").read_bytes(),b"")

    def test_partial_application_only_adds_missing_hunk(self):
        partial=G1_INTEGRATED.replace(b"coverage=old",b"coverage=typed-diagnostic")
        r=self.run_preview({PATH:partial,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED")
        self.apply_preview()
        self.assertEqual((self.repo/PATH).read_bytes(),EXPECTED)
        self.assertEqual((self.repo/PATH).read_bytes().count(b"coverage=typed-diagnostic"),1)

    def test_overlapping_conflict_has_no_patch(self):
        competing=G1_INTEGRATED.replace(b"repair=old",b"repair=unsafe-overwrite")
        r=self.run_preview({PATH:competing,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT")
        self.assertEqual(r["conflicts"],[PATH])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_existing_different_addition_blocks(self):
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED,G2_TEST:b"different\n"})
        self.assertEqual(r["status"],"BLOCKED_CONFLICT")
        self.assertEqual(r["files"][G2_TEST]["status"],"CONFLICT_ADD_DELETE")
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_wrong_projection_pin_blocks(self):
        self.plan["g4_projection_blob"]="0"*40
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT")
        self.assertIn("G4 exact projected blob",r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_wrong_patch_hash_blocks(self):
        self.plan["g4_patch_sha256"]="0"*64
        r=self.run_preview({PATH:G1_INTEGRATED,G2_PATH:G2_INTEGRATED})
        self.assertEqual(r["status"],"BLOCKED_PIN_OR_ARTIFACT")
        self.assertIn("G4 patch SHA256",r["error"])
        self.assertFalse((self.output/"candidate.patch").exists())

    def test_replace_ref_cannot_substitute_pinned_integration(self):
        actual = self.commit({PATH:G1_INTEGRATED, G2_PATH:G2_INTEGRATED}, "integration")
        substituted_bytes = G1_INTEGRATED.replace(
            b"commission-only-deny", b"counterfeit-authorization")
        substitute = self.commit({PATH:substituted_bytes}, "substitution")
        self.plan["integration"] = actual
        git(self.repo, "replace", actual, substitute)
        # The requested commit exists and independently names the genuine data.
        pin = git(self.repo, "--no-replace-objects", "rev-parse", actual+"^{commit}").stdout.decode().strip()
        self.assertEqual(pin, actual)
        genuine = git(self.repo, "--no-replace-objects", "show", actual+":"+PATH).stdout
        self.assertEqual(genuine, G1_INTEGRATED)
        result = reconcile(self.repo, self.plan, self.output)
        self.assertEqual(result["status"], "PREVIEW_READY_REVIEW_AND_TEST_REQUIRED")
        self.assertEqual(result["files"][PATH]["integration_blob"], blob(genuine),
                         "Pinned commit read resolved a substituted tree")
        self.assertEqual(result["files"][PATH]["preview_blob"], blob(EXPECTED))
        self.assertNotIn(b"counterfeit-authorization", (self.output/"candidate.patch").read_bytes())


    def test_preview_does_not_inherit_input_git_object_directory(self):
        self.plan["integration"] = self.commit(
            {PATH:G1_INTEGRATED, G2_PATH:G2_INTEGRATED}, "integration")
        sha = blob(EXPECTED)
        self.assertNotEqual(
            git(self.repo,"cat-file","-e",sha,allowed=(0,1,128)).returncode, 0)
        with patch.dict("os.environ", {"GIT_OBJECT_DIRECTORY":str(self.repo/".git"/"objects")}):
            result = reconcile(self.repo,self.plan,self.output)
        self.assertEqual(result["status"],"PREVIEW_READY_REVIEW_AND_TEST_REQUIRED")
        self.assertNotEqual(
            git(self.repo,"cat-file","-e",sha,allowed=(0,1,128)).returncode, 0,
            "Preview object leaked into input Git object database")

if __name__=="__main__":
    unittest.main()
