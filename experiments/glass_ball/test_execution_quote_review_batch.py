"""Exact quote prep reuse controls, synthetic fixture only."""
import copy
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

import execution_evidence as e
from execution_intelligence import _fingerprint
from test_execution_intake import raw,sha
from test_execution_ledger_batch import fixture
from test_execution_evidence import alternative,question


def case(candidate):
    alts=[alternative("old","prior.example"),alternative("new","new.example")]
    qs=[question("old_access","old","permissions"),
        question("old_pay","old","payment",["old_access"]),
        question("new_access","new","permissions")]
    return dict(candidate=candidate,alternatives=alts,questions=qs)


class QuoteReviewBatch(unittest.TestCase):
    def test_exact_single_and_batch_requests_preserve_occurrences_and_order(self):
        b=fixture(); cases=[case("second"),case("venue")]
        expected=[e.prepare_review(b,**c,expected_ledger_sha256=sha(b)) for c in cases]
        with patch.object(json,"loads",wraps=json.loads) as parser:
            result=e.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b))
        self.assertEqual(sum(call.args[0] is b for call in parser.call_args_list),1)
        self.assertEqual([r["candidate"] for r in result["cases"]],["second","venue"])
        self.assertEqual([r["request"] for r in result["cases"]],expected)
        self.assertEqual(result["context_count"],2)
        self.assertIsNone(result["selection"])
        self.assertFalse(result["source_admission_authenticated"])
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(result["batch_fingerprint"],_fingerprint({k:v for k,v in result.items() if k!="batch_fingerprint"}))
        result["cases"][0]["request"]["sources"][0]["reference"]["scope"]="changed"
        result["cases"][0]["request"]["alternatives"][0]["source_urls"].append("https://example.com")
        self.assertEqual(result["cases"][1]["request"],expected[1])
        self.assertEqual(cases[0],case("second"))

    def test_shared_caller_definitions_do_not_alias_sibling_question_dependencies(self):
        b=fixture()
        one=case("venue");two=dict(one,candidate="second")
        original=copy.deepcopy(one)
        result=e.prepare_review_batch(b,[one,two],expected_ledger_sha256=sha(b))
        first,second=(r["request"] for r in result["cases"])
        saved=copy.deepcopy(second)
        first["questions"][1]["depends_on"].append("unexpected")
        self.assertEqual(one,original)
        self.assertEqual(second,saved)
        self.assertEqual(second["request_fingerprint"],
                         _fingerprint({k:v for k,v in second.items() if k!="request_fingerprint"}))

    def test_missing_or_malformed_case_returns_visible_error_not_candidate_rejection(self):
        b=fixture()
        missing=case("missing"); broken=case("broken")
        valid=case("venue")
        invalid=case("second");invalid["alternatives"][0]["source_urls"]=["not-a-url"]
        cases=[valid,invalid,broken,missing]
        result=e.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b))
        self.assertEqual(result["status"],"PARTIAL_INTAKE")
        self.assertEqual(result["context_count"],1)
        self.assertEqual(result["intake_error_count"],3)
        for c,r in zip(cases,result["cases"],strict=True):
            if r["status"]=="INTAKE_ERROR":
                self.assertIsNone(r["request"])
                with self.assertRaises(ValueError) as exc:
                    e.prepare_review(b,**c,expected_ledger_sha256=sha(b))
                self.assertEqual(r["error"],str(exc.exception))
        self.assertFalse(result["execution_authorized"])
        self.assertIsNone(result["selection"])

    def test_explicit_population_pinned_bytes_and_shared_index_required(self):
        b=fixture()
        for cases in ([],[case("venue"),case("venue")],[{}],[case(str(x)) for x in range(129)]):
            with self.subTest(count=len(cases)),self.assertRaises(ValueError):
                e.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b))
        with self.assertRaises(ValueError):
            e.prepare_review_batch(b+b" ",[case("venue")],expected_ledger_sha256=sha(b))
        changed=b'{"investigations":{}}'
        with self.assertRaises(ValueError):
            e.prepare_review_batch(changed,[case("venue")],expected_ledger_sha256=sha(changed))

    def test_external_route_rebuild_still_checks_exact_one_parse_and_refuses_forgery(self):
        b=fixture(); c=case("venue")
        with patch.object(json,"loads",wraps=json.loads) as parser:
            request=e.prepare_review(b,**c,expected_ledger_sha256=sha(b))
        self.assertEqual(sum(call.args[0] is b for call in parser.call_args_list),1)
        review=dict(request_fingerprint=request["request_fingerprint"],
                    reviewed_at="2026-12-25T23:00:00Z",decisions=[])
        with patch.object(json,"loads",wraps=json.loads) as parser:
            routed=e.route_review(b,request,review,expected_ledger_sha256=sha(b),
                                  as_of="2026-12-26T00:00:00Z")
        self.assertEqual(sum(call.args[0] is b for call in parser.call_args_list),1)
        self.assertFalse(routed["source_admission_authenticated"])
        forged=copy.deepcopy(request);forged["sources"][0]["quote"]="fake cash"
        forged["request_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="request_fingerprint"})
        with self.assertRaises(ValueError):
            e.route_review(b,forged,dict(review,request_fingerprint=forged["request_fingerprint"]),
                           expected_ledger_sha256=sha(b),as_of="2026-12-26T00:00:00Z")

    def test_ordinary_cli_reuses_internal_rebuild_with_same_route_and_private_output(self):
        b=fixture();c=case("venue")
        request=e.prepare_review(b,**c,expected_ledger_sha256=sha(b))
        review=dict(request_fingerprint=request["request_fingerprint"],
                    reviewed_at="2026-12-25T23:00:00Z",decisions=[])
        asof="2026-12-26T00:00:00Z"
        expected=e.route_review(b,request,review,expected_ledger_sha256=sha(b),as_of=asof)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lp=root/"ledger.json";lp.write_bytes(b)
            cp=root/"case.json";cp.write_bytes(raw(dict(alternatives=c["alternatives"],questions=c["questions"],review=review)))
            op=root/"result.json"
            argv=[e.__file__,"--ledger",str(lp),"--ledger-sha256",sha(b),"--candidate","venue",
                  "--case",str(cp),"--case-sha256",sha(cp.read_bytes()),"--as-of",asof,"--output",str(op)]
            with patch.object(sys,"argv",argv),patch.object(json,"loads",wraps=json.loads) as parser:
                with patch("builtins.print"):e.main()
            self.assertEqual(sum(call.args[0]==b for call in parser.call_args_list),1)
            self.assertEqual(json.loads(op.read_bytes()),expected)
            self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
            self.assertEqual(lp.read_bytes(),b)
            self.assertFalse(expected["execution_authorized"])


if __name__=="__main__":
    unittest.main()
