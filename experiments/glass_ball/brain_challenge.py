"""Offline fault experiments. Run python -B brain_challenge.py --seed N in a disposable checkout.

Only in-memory functions change. A survivor is a question to investigate, never
a reason by itself to block a merge or weaken an acceptance requirement.
"""
import argparse
import ast
from collections import Counter
import inspect
import json
import random
import unittest
from unittest.mock import patch

import research_preflight as pf
import step2_public_prepare as step
from test_receipt_boundaries import Admission

REVIEW = pf.validate_decision_readiness
CASES = {
    'missing_digest': (step.readable_queries, " if valid_digest(r.get('text_sha256'))", ""),
    'foreign_history': (step.prepare, "last.get('ledger_sha256') == published_digest", "True"),
    'catalog': (step.prepare, "if status.get('source_catalog_sha256') !=", "if False and status.get('source_catalog_sha256') !="),
    'review_context': (REVIEW, " or response.get('bundle_fingerprint')!=fingerprint(bundle)", ""),
    'one_candidate_is_one_slot': (REVIEW, "return len({k[0] for k in accepted})", "return len(accepted)"),
    'shared_source_not_own_question': (REVIEW, "if r.get('own_question') and r.get('decision_target')}", "if r.get('decision_target')}"),
    'source_unlinked': (REVIEW, " or key[-2] not in bundle['candidate_pages'][key[0]]", ""),
    'unsupported_decision': (REVIEW, "r.get('decision') not in ('ANSWERS_QUESTION','CONTRADICTS_ASSUMPTION','INSUFFICIENT')", "not r.get('decision')"),
    'exact_minimum': (pf.require_decision_readiness, "if count<minimum:", "if count<=minimum:"),
    'negative_evidence_preserved': (REVIEW, "if r['decision']!='INSUFFICIENT':", "if r['decision']=='ANSWERS_QUESTION':"),
    'truncated_quote': (REVIEW, "len(quote.split())<4", "len(quote.split())<1"),
}


def classify(result):
    if result.errors and all('<offline variant>' in trace for _,trace in result.errors):
        return 'variant_exception'
    if (not result.testsRun or result.errors or result.skipped or
            result.unexpectedSuccesses or result.expectedFailures):
        return 'invalid'
    return 'caught' if result.failures else 'survived'


def run_cases(name=None):
    suite = (unittest.defaultTestLoader.loadTestsFromTestCase(Admission) if not name
             else unittest.TestSuite([Admission('test_'+name)]))
    result = unittest.TestResult()
    suite.run(result)
    return classify(result)


def experiment(fn, old, new, check):
    src = inspect.getsource(fn)
    if src.count(old) != 1 or old == new:
        return 'stale'
    scope = dict(fn.__globals__)
    try:
        exec(compile(src.replace(old,new), '<offline variant>', 'exec'),scope)
        with patch.object(inspect.getmodule(fn),fn.__name__,scope[fn.__name__]):
            return check()
    except Exception:
        return 'invalid'


def self_test():
    def check():
        class Example(unittest.TestCase):
            def test_value(self):
                self.assertEqual(_identity(1),1)
        return classify(Example('test_value').run())
    return [experiment(_identity,old,new,check) for old,new in [
        ('return value','return 0'), ('return value','return value+0'),
        ('removed','return value'), ('return value','return (')]]


def _identity(value):
    return value


def explore():
    # Remove one predicate at a time from the current implementation.
    for fn in (REVIEW, pf.require_decision_readiness, step.readable_queries, step.prepare):
        src = inspect.getsource(fn)
        for node in ast.walk(ast.parse(src)):
            if isinstance(node,ast.Compare) and len(node.ops)==1:
                expr = ast.get_source_segment(src,node)
                flips = {ast.Lt:ast.LtE,ast.Gt:ast.GtE,ast.Eq:ast.NotEq,ast.NotEq:ast.Eq,
                         ast.In:ast.NotIn,ast.NotIn:ast.In,ast.Is:ast.IsNot,ast.IsNot:ast.Is}
                operator = flips.get(type(node.ops[0]))
                if operator and src.count(expr)==1:
                    yield fn,expr,'('+ast.unparse(ast.Compare(node.left,[operator()],node.comparators))+')'
            if isinstance(node,ast.BoolOp):
                for item in node.values:
                    expr = ast.get_source_segment(src,item)
                    if src.count(expr)==1 and isinstance(item,(ast.Compare,ast.Call,ast.UnaryOp)):
                        yield fn,expr,('False' if isinstance(node.op,ast.Or) else 'True')
            elif isinstance(node,ast.If) and isinstance(node.test,ast.Compare):
                expr = ast.get_source_segment(src,node.test)
                if src.count(expr)==1:
                    yield fn,expr,'False'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed',type=int,default=0)
    parser.add_argument('--limit',type=int,default=12,choices=range(129))
    args = parser.parse_args()
    if run_cases() != 'survived':
        raise SystemExit('Clean controls failed. Stop before mutation.')
    known = {name:experiment(*case,lambda:run_cases(name)) for name,case in CASES.items()}
    variants = list(explore())
    random.Random(args.seed).shuffle(variants)
    sample = [{'function':fn.__name__,'predicate':expr,'replacement':value,
               'result':experiment(fn,expr,value,run_cases)}
              for fn,expr,value in variants[:args.limit]]
    print(json.dumps(dict(seed=args.seed,known=known,available=len(variants),
                          totals=Counter(x['result'] for x in sample),sample=sample),indent=2))
    if run_cases() != 'survived' or set(known.values()) != {'caught'}:
        raise SystemExit('Investigate changed anchors or controls. Do not claim a pass.')


if __name__ == '__main__':
    main()
