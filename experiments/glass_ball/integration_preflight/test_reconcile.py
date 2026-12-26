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
NEW_TEST = b"assert pressure_guard_is_active()\n"


class ReconcileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root/"repo"
        self.repo.mkdir()
        git(self.repo,"init","--quiet")
        git(self.repo,"config","user.name","synthetic")
        git(self.repo,"config","user.email","synthetic@example.invalid")
        self.g1 = self.commit({PATH: BASE, G2_PATH: G2_BASE},"base")
        self.g2_base = self.g1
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
