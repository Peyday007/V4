"""Synthetic scoped deadline grouping; no provider or commercial claims."""
import copy
import unittest
from unittest.mock import patch

from execution_intelligence import _fingerprint
from execution_workbench_cli import dispatch
from execution_workbench_round import complete
from execution_workbench_round_deadlines import preview_round_deadlines
from execution_workbench_scope_adjudication import (
    prepare_scope_research_round, start_scope_research_round, complete_scope_research_round,
)
from test_execution_workbench_scope_replay_cost import CASES,inputs,retrieval,Reader,URL,BODY,OPTIONS

SHORT="2027-01-01T00:00:00Z"
LONG="2027-01-02T00:00:00Z"


def collected(case,failed=False):
    args,a=inputs(case,"retrieve")
    opts=retrieval(args,a)
    root=args[1][0]["collection"]["pages"][0]["url"]
    opts["directives"][0]["urls"]=[root,URL]
    opts["max_urls_per_association"]=opts["max_unique_urls"]=2
    p=prepare_scope_research_round(*args,a,**opts)
    reader=Reader({URL:None if failed else BODY})
    r=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                 source_reader=reader,**opts)["round"]
    bodies={x["url"]:x["text"] for x in r["collection"]["pages"]}
    notes=[dict(review_id=x["review_id"],quote=bodies[x["url"]],classification="UNKNOWN",
                claim="Synthetic scope unresolved",decision_effect="No scope promotion")
           for x in r["collection"]["review_items"]]
    env=dict(operation="complete_scope_research_round",**dict(zip(
        ("request","waves","task_id","criteria","mappings"),args)),assessments=a,
        options=opts,expected_fingerprint=p["scope_research_fingerprint"],
        expected_round_fingerprint=r["round_fingerprint"],round=r,notes=notes,recheck_by=LONG)
    return args,a,opts,p,r,notes,env,reader


class ScopeDeadlineTests(unittest.TestCase):
    def test_mixed_retained_fresh_and_failed_preserve_links(self):
        for case in CASES:
            for failed in (False,True):
                with self.subTest(case=case[0],failed=failed):
                    args,a,opts,p,r,notes,env,reader=collected(case,failed)
                    self.assertEqual(reader.reads,[URL])
                    with self.assertRaisesRegex(ValueError,"original retained body, scope or cutoff"):
                        dispatch(env)
                    pre=preview_round_deadlines(r,expected_round_fingerprint=r["round_fingerprint"],recheck_by=LONG)
                    self.assertFalse(pre["legacy_deadline_compatible"])
                    expected=complete(r,notes,recheck_by=LONG,separate_deadlines=True)
                    with patch("execution_workbench_round._collect_prepared",side_effect=AssertionError("no capture")),\
                         patch("execution_workbench_round._search_prepared",side_effect=AssertionError("no search")):
                        out=dispatch(dict(env,**pre["completion_arguments"]))
                        direct=complete_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                            expected_round_fingerprint=r["round_fingerprint"],round_=r,notes=notes,recheck_by=LONG,
                            separate_deadlines=True,**opts)
                    self.assertEqual(out,direct)
                    self.assertEqual(out["completed"],expected)
                    self.assertEqual(out["protocol"],"goal5_scope_research_completion_v2")
                    self.assertEqual(out["completion_fingerprint"],_fingerprint({k:v for k,v in out.items() if k!="completion_fingerprint"}))
                    self.assertEqual(out["completed"]["deadline_partition"]["review_mappings"],pre["review_mappings"])
                    link=out["criterion_review_links"][0]
                    self.assertEqual({k:v for k,v in link.items() if k not in ("review_ids","deadline_group_links")},p["criterion_links"][0])
                    self.assertEqual(link["review_ids"],[x["review_id"] for x in r["collection"]["review_items"]])
                    added=expected["waves"][len(args[1]):]
                    self.assertEqual([g["recheck_by"] for g in link["deadline_group_links"]],[SHORT,LONG])
                    self.assertEqual(link["deadline_group_links"],[
                        dict(collection_fingerprint=w["collection"]["collection_fingerprint"],recheck_by=w["recheck_by"],
                             review_ids=[x["review_id"] for x in w["collection"]["review_items"]],
                             missing_reads=w["collection"]["missing_reads"]) for w in added])
                    self.assertEqual(bool(link["deadline_group_links"][-1]["missing_reads"]),failed)
                    self.assertEqual(reader.reads,[URL])
                    self.assertFalse(out["execution_authorized"])
                    self.assertFalse(out["scope_context_authenticated"])
                    self.assertFalse(out["independent_review_authenticated"])
                    if failed:
                        # A downstream consumer editing derived metadata must
                        # not silently mutate the original canonical wave.
                        wave=copy.deepcopy(out["completed"]["waves"][-1])
                        link["deadline_group_links"][-1]["missing_reads"][0]["url"]="https://fixture.example/modified"
                        self.assertEqual(out["completed"]["waves"][-1],wave)

    def test_multi_association_shared_and_failed_sources(self):
        failed_url="https://failed-fixture.example/docs"
        for case in CASES:
            with self.subTest(case=case[0]):
                args,a=inputs(case,"retrieve")
                links=prepare_scope_research_round(*args,a,**OPTIONS)["criterion_links"]
                roots=[p["url"] for p in args[1][0]["collection"]["pages"]]
                opts=dict(OPTIONS,max_urls_per_association=2,max_unique_urls=4,
                    cell_ids=[l["cell_id"] for l in links],directives=[
                        dict(task_id=l["task_id"],alternative=l["alternative"],urls=urls)
                        for l,urls in zip(links,([roots[0],URL],[URL,failed_url],[roots[1],failed_url]))])
                p=prepare_scope_research_round(*args,a,**opts)
                reader=Reader({URL:BODY,failed_url:None})
                r=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                    source_reader=reader,**opts)["round"]
                out=complete_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                    expected_round_fingerprint=r["round_fingerprint"],round_=r,notes=[],recheck_by=LONG,
                    separate_deadlines=True,**opts)
                self.assertEqual(reader.reads,[URL,failed_url])
                self.assertEqual([len(l["deadline_group_links"]) for l in out["criterion_review_links"]],[2,1,2,0])
                self.assertEqual(len(r["collection"]["review_items"]),4)
                self.assertEqual(len(r["collection"]["missing_reads"]),2)
                added=out["completed"]["waves"][len(args[1]):]
                for link in out["criterion_review_links"]:
                    assoc=(link["task_id"],link["alternative"])
                    def matches(row):return (row["task_id"],row["alternative"])==assoc
                    self.assertEqual(link["review_ids"],[x["review_id"] for x in r["collection"]["review_items"] if matches(x)])
                    self.assertEqual(link["deadline_group_links"],[
                        dict(collection_fingerprint=w["collection"]["collection_fingerprint"],recheck_by=w["recheck_by"],
                             review_ids=[x["review_id"] for x in w["collection"]["review_items"] if matches(x)],
                             missing_reads=[x for x in w["collection"]["missing_reads"] if matches(x)])
                        for w in added if any(matches(x) for x in w["directives"])])
                self.assertFalse(out["execution_authorized"])

    def test_opt_in_single_group_and_invalid_lineage(self):
        args,a,opts,p,r,notes,env,_=collected(CASES[0])
        legacy=dispatch(dict(env,recheck_by=SHORT))
        self.assertEqual(legacy["protocol"],"goal5_scope_research_completion_v1")
        self.assertNotIn("deadline_group_links",legacy["criterion_review_links"][0])
        self.assertEqual(legacy,dispatch(dict(env,recheck_by=SHORT,separate_deadlines=False)))
        grouped=dispatch(dict(env,recheck_by=SHORT,separate_deadlines=True))
        self.assertEqual(len(grouped["criterion_review_links"][0]["deadline_group_links"]),1)
        self.assertEqual(grouped["criterion_review_links"][0]["review_ids"],
                         grouped["criterion_review_links"][0]["deadline_group_links"][0]["review_ids"])
        for v in (1,"true",None):
            with self.assertRaises(ValueError):dispatch(dict(env,separate_deadlines=v))
        for key in ("expected_fingerprint","expected_round_fingerprint"):
            with self.assertRaises(ValueError):dispatch(dict(env,separate_deadlines=True,**{key:"0"*64}))
        bad=copy.deepcopy(r);bad["unresolved"]=[]
        bad["round_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="round_fingerprint"})
        with self.assertRaises(ValueError):dispatch(dict(env,separate_deadlines=True,round=bad,
            expected_round_fingerprint=bad["round_fingerprint"]))


if __name__=="__main__":
    unittest.main()
