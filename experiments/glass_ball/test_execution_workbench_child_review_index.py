"""Offline retained child-association review lookup: preserve exact scopes."""
import unittest
from execution_workbench import build
from execution_workbench_decisions import _challenge,challenge,criterion_task
from execution_workbench_retention import _validate_history,_project_history
from test_execution_workbench import request
from test_execution_workbench_pending_decisions import SCOPES,capture

class CountingNote(dict):
    task_reads=0
    def __getitem__(self,key):
        if key=="task_id":type(self).task_reads+=1
        return super().__getitem__(key)


def fixture(scope,count=16):
    req=request(*scope)
    req["focus"]["permissions"]=dict(question="Compare explicit permitted paths",
        alternatives=["Path one","Path two"],decision="Hold uncertain access")
    parent=next(t for t in build(req)["tasks"] if t["lever"]=="permissions")
    criteria=[dict(key=f"criterion_{i}",question=f"Check declared condition {i}",
        matched_basis="Same assigned eligible unit",decision_consequence=f"Hold unknown condition {i}")
        for i in range(count)]
    req["supplemental"]=[criterion_task(parent,c) for c in criteria]
    tasks={t.get("key"):t for t in build(req)["tasks"] if t.get("key")}
    directives=[];bodies={}
    for i,spec in enumerate(req["supplemental"]):
        child=tasks[spec["key"]]
        for j,alt in enumerate(child["alternatives"]):
            url=f"https://controlled.example/criterion-{i}-{j}"
            bodies[url]=f"Controlled exact context {i}-{j}"
            directives.append(dict(task_id=child["task_id"],alternative=alt,urls=[url]))
    wave=capture(req,directives,bodies)
    return req,[wave],parent["task_id"],criteria,[]


class ChildReviewIndex(unittest.TestCase):
    def test_many_refined_cells_do_not_rescan_all_active_reviews(self):
        for scope in SCOPES:
            with self.subTest(scope=scope[0]):
                req,waves,tid,criteria,mappings=fixture(scope)
                validated=_validate_history(waves)
                retained=_project_history(req,validated)
                entries=retained["history"]
                count=0
                for entry in entries:
                    entry["review"]["reviewed"]=[CountingNote(n) for n in entry["review"]["reviewed"]]
                    count+=len(entry["review"]["reviewed"])
                CountingNote.task_reads=0
                out=_challenge(req,validated,tid,criteria,mappings,retained=retained)
                lookups=CountingNote.task_reads
                self.assertEqual(count,32)
                self.assertEqual(len(out["cells"]),32)
                self.assertLessEqual(lookups,12*count)
                for cell in out["cells"]:
                    matching=sorted({n["review_id"] for e in entries if e["status"]=="ACTIVE"
                        for n in e["review"]["reviewed"] if n["task_id"]==cell["criterion_task_id"]
                        and n["alternative"]==cell["alternative"]})
                    self.assertEqual(cell["available_child_review_ids"],matching)
                    self.assertEqual(len(matching),1)
                    self.assertEqual(cell["status"],"UNMAPPED_ACTIVE_CHILD_CONTEXT")
                self.assertFalse(out["execution_authorized"])

    def test_public_challenge_keeps_exact_mappings_and_inactive_child_context(self):
        for scope in SCOPES:
            req,waves,tid,criteria,mappings=fixture(scope,3)
            initial=challenge(req,waves,tid,criteria,mappings)
            initial_cell=initial["cells"][0]
            mapping=dict(criterion=criteria[0]["key"],alternative=initial_cell["alternative"],
                         review_ids=initial_cell["available_child_review_ids"],scope_match="MATCHED_CONTEXT")
            resolved=challenge(req,waves,tid,criteria,[mapping])
            self.assertEqual(resolved["cells"][0]["available_child_review_ids"],mapping["review_ids"])
            self.assertNotEqual(resolved["cells"][0]["status"],"UNMAPPED_ACTIVE_CHILD_CONTEXT")
            self.assertEqual(resolved["cells"][1:],initial["cells"][1:])
            self.assertFalse(resolved["execution_authorized"])
            expired=challenge(dict(req,as_of="2027-01-02T00:00:00Z"),waves,tid,criteria,[mapping])
            self.assertEqual(expired["cells"][0]["inactive_review_ids"],mapping["review_ids"])
            self.assertEqual(expired["cells"][0]["available_child_review_ids"],[])
            self.assertFalse(expired["execution_authorized"])

if __name__=="__main__":unittest.main()
