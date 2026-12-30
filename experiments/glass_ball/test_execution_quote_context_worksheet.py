"""Synthetic exact page context layout; individual quote judgments never merge."""
import copy
import json
import unittest
from unittest.mock import patch

import execution_evidence as e
from execution_intelligence import _fingerprint
from test_execution_intake import ledger,raw,sha
from test_execution_evidence import alternative,question
from test_execution_source_free_review import empty_fixture,definitions

AS_OF="2026-12-27T00:00:00Z"


def fixture():
    state=ledger()
    original=state["investigations"]["dossiers"]["venue"][0]
    ds=[]
    url="https://prior.example/terms"
    other="https://other.example/terms"
    for n,(u,versions) in enumerate(((url,["1"*64]),(url,["1"*64]),
                                     (url,["2"*64]),(url,["1"*64,"2"*64]),
                                     (url,[]),(other,["1"*64]))):
        d=copy.deepcopy(original)
        d["finished_at"]="2026-12-25T%02d:00:00Z"%(n+1)
        d["findings"][0].update(id="fixture-%d"%n,url=u,quote="distinct fixture quote %d"%n,scope="fixture context %d"%n)
        d["rounds"]=[{"pages":[{"url":u,"sha256":v} for v in versions]}]
        ds.append(d)
    state["investigations"]["dossiers"]["venue"]=ds
    alt=alternative("first","prior.example");alt["source_urls"]=[url,other]
    alts=[alt,dict(alternative("empty","prior.example"),source_urls=[])]
    qs=[question("first_permission","first","permissions"),question("empty_payment","empty","payment")]
    return raw(state),alts,qs


class QuoteContextWorksheet(unittest.TestCase):
    def test_exact_url_and_single_hash_group_but_all_occurrences_retained(self):
        b,alts,qs=fixture()
        req=e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=qs)
        with patch.object(json,"loads",wraps=json.loads) as parser:
            w=e.prepare_review_worksheet(b,req,expected_ledger_sha256=sha(b))
        self.assertEqual(sum(call.args[0] is b for call in parser.call_args_list),1)
        self.assertEqual(w["page_context_group_count"],5)
        self.assertEqual(w["quote_judgment_count"],6)
        self.assertEqual([len(g["occurrences"]) for g in w["groups"]],[2,1,1,1,1])
        self.assertEqual([g["context_status"] for g in w["groups"]],
                         ["EXACT_RECORDED_PAGE_CONTEXT","EXACT_RECORDED_PAGE_CONTEXT",
                          "AMBIGUOUS_PAGE_VERSION","UNVERSIONED_PAGE_CONTEXT","EXACT_RECORDED_PAGE_CONTEXT"])
        flattened=sorted((x for g in w["groups"] for x in g["occurrences"]),key=lambda x:x["ordinal"])
        self.assertEqual([x["ordinal"] for x in flattened],list(range(6)))
        self.assertEqual([x["source"] for x in flattened],req["sources"])
        self.assertTrue(all(g["candidate_alternative_ids"]==["first"] for g in w["groups"]))
        self.assertEqual(w["questions"],req["questions"])
        self.assertEqual(w["source_reads"],0)
        self.assertFalse(w["page_bodies_loaded"])
        self.assertFalse(w["source_admission_authenticated"])
        self.assertFalse(w["quote_judgment_reuse_authorized"])
        self.assertFalse(w["execution_authorized"])
        self.assertEqual(w["worksheet_fingerprint"],_fingerprint({k:v for k,v in w.items() if k!="worksheet_fingerprint"}))

    def test_group_is_not_a_shared_decision_and_external_rebuild_rejects_forgery(self):
        b,alts,qs=fixture()
        req=e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=qs)
        w=e.prepare_review_worksheet(b,req,expected_ledger_sha256=sha(b))
        refs=[x["source"]["reference_key"] for x in w["groups"][0]["occurrences"]]
        decisions=[dict(reference_key=ref,scope_status="ALTERNATIVE_CONTEXT",alternative_id="first",
                        reason="synthetic exact occurrence",recheck_at=None,
                        links=[dict(question_id="first_permission",relation=rel,evidence_kind="ADVERTISED_TERMS",reason="distinct fixture judgment")])
                   for ref,rel in zip(refs,["SUPPORTS","CONTRADICTS"],strict=True)]
        r=e.route_review(b,req,dict(request_fingerprint=req["request_fingerprint"],reviewed_at=AS_OF,decisions=decisions),
                         expected_ledger_sha256=sha(b),as_of=AS_OF)
        self.assertEqual(r["questions"][0]["status"],"CONFLICTING_CONTEXT")
        self.assertEqual(len(r["questions"][0]["references"]),2)
        self.assertEqual(sum(x["scope_status"]=="UNREVIEWED" for x in r["source_routing"]),4)
        self.assertFalse(r["questions"][0]["proven"])
        forged=copy.deepcopy(req);forged["sources"][0]["reference"]["page_sha256"]=["9"*64]
        forged["request_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="request_fingerprint"})
        with self.assertRaises(ValueError):
            e.prepare_review_worksheet(b,forged,expected_ledger_sha256=sha(b))
        with self.assertRaises(ValueError):
            e.prepare_review_worksheet(b+b" ",req,expected_ledger_sha256=sha(b))

    def test_opt_in_batch_preserves_original_request_and_mutable_views(self):
        b,alts,qs=fixture();cases=[dict(candidate="venue",alternatives=alts,questions=qs)]
        normal=e.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b))
        with patch.object(json,"loads",wraps=json.loads) as parser:
            grouped=e.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b),include_worksheets=True)
        self.assertEqual(sum(call.args[0] is b for call in parser.call_args_list),1)
        self.assertEqual(grouped["cases"][0]["request"],normal["cases"][0]["request"])
        self.assertEqual(grouped["cases"][0]["worksheet"],e.prepare_review_worksheet(
            b,normal["cases"][0]["request"],expected_ledger_sha256=sha(b)))
        saved=copy.deepcopy(grouped["cases"][0]["request"])
        grouped["cases"][0]["worksheet"]["groups"][0]["occurrences"][0]["source"]["quote"]="changed"
        grouped["cases"][0]["worksheet"]["questions"][0]["question"]="changed"
        self.assertEqual(grouped["cases"][0]["request"],saved)
        self.assertNotIn("worksheet",normal["cases"][0])
        with self.assertRaises(ValueError):
            e.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b),include_worksheets=1)

    def test_source_free_worksheet_keeps_all_unknown_questions(self):
        b=empty_fixture();alts,qs=definitions()
        r=e.prepare_review_batch(b,[dict(candidate="venue",alternatives=alts,questions=qs)],
                                  expected_ledger_sha256=sha(b),include_worksheets=True)
        w=r["cases"][0]["worksheet"]
        self.assertEqual(w["groups"],[])
        self.assertEqual(w["questions"],r["cases"][0]["request"]["questions"])
        self.assertEqual(w["quote_judgment_count"],0)
        self.assertEqual(len(w["all_levers"]),19)
        self.assertFalse(w["execution_authorized"])


if __name__=="__main__":
    unittest.main()
