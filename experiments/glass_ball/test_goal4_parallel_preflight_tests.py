"""Controlled checker tests; no production or real market assertions."""
import tempfile,unittest
from pathlib import Path
import goal4_parallel_preflight_tests as p

class ParallelParityTest(unittest.TestCase):
    def source(self,folder,files):
        root=Path(folder)/'source';root.mkdir()
        for name,body in files.items():(root/name).write_text(body)
        ledger=Path(folder)/'ledger.json';ledger.write_text('{"fixture":true}')
        return root,ledger

    def test_partition_module_boundaries_and_duplicate_occurrences(self):
        ids=['000000|test_a.C.test_1','000001|test_b.D.test_1','000002|test_a.C.test_1',
             '000003|test_b.D.test_2','000004|test_c.E.test_1']
        with self.assertRaisesRegex(ValueError,'re-entering'):p.partition(ids,2)
        self.assertEqual(p.partition(ids,1),[ids])
        ids=['000000|test_a.C.test_1','000001|test_a.C.test_2','000002|test_b.D.test_1','000003|test_b.D.test_2','000004|test_c.E.test_1']
        groups=p.partition(ids,2)
        self.assertEqual(sorted(ids),sorted(sum(groups,[])))
        for mod in ('test_a','test_b','test_c'):
            self.assertEqual(sum(any(f'|{mod}.' in i for i in g) for g in groups),1)
        self.assertTrue(all(g==[t for t in ids if t in g] for g in groups))
        with self.assertRaises(ValueError):p.partition(ids,0)

    def test_actual_processes_preserve_duplicate_occurrences_and_module_fixtures(self):
        with tempfile.TemporaryDirectory() as d:
            root,ledger=self.source(d,{
                'test_a.py':'''import unittest
active=False
def setUpModule():
 global active
 active=True
def tearDownModule():
 global active
 active=False
class A(unittest.TestCase):
 def test_one(self): self.assertTrue(active)
 def test_two(self): self.assertTrue(active)
''',
                'test_b.py':'''import unittest
from test_a import A
class B(unittest.TestCase):
 def test_one(self): self.assertTrue(True)
'''})
            a=p.run(root,ledger,1)
            self.assertTrue(a['ok'])
            self.assertEqual(a['test_count'],5);self.assertEqual(a['unique_test_count'],3)
            with self.assertRaisesRegex(ValueError,'re-entering'):p.run(root,ledger,2)
            pth=root/'test_b.py';pth.write_text(pth.read_text().replace('from test_a import A','import test_a'))
            c=p.run(root,ledger,1);b=p.run(root,ledger,2)
            self.assertTrue(c['ok'] and b['ok'])
            self.assertEqual(c['test_count'],3)
            self.assertEqual(a['unique_test_inventory_sha256'],b['unique_test_inventory_sha256'])
            self.assertEqual(c['test_inventory_sha256'],b['test_inventory_sha256'])
            self.assertEqual(c['result_sha256'],b['result_sha256'])
            self.assertEqual(b['status_counts'],{'PASS':3})

    def test_no_pass_from_skip_expected_failure_subtest_failure_or_module_error(self):
        cases={
            'skip':'@unittest.skip("fixture")\n def test_bad(self): pass',
            'expected':'@unittest.expectedFailure\n def test_bad(self): self.fail("fixture")',
            'subtest':'def test_bad(self):\n  with self.subTest(x=1): self.fail("fixture")',
            'failure':'def test_bad(self): self.fail("fixture")'}
        for label,method in cases.items():
            with self.subTest(label=label),tempfile.TemporaryDirectory() as d:
                root,ledger=self.source(d,{'test_a.py':'import unittest\nclass A(unittest.TestCase):\n '+method+'\n',
                                          'test_b.py':'import unittest\nclass B(unittest.TestCase):\n def test_ok(self): pass\n'})
                self.assertFalse(p.run(root,ledger,2)['ok'])
        with tempfile.TemporaryDirectory() as d:
            root,ledger=self.source(d,{'test_a.py':'import unittest\ndef setUpModule(): raise RuntimeError("fixture")\nclass A(unittest.TestCase):\n def test_bad(self): pass\n',
                                      'test_b.py':'import unittest\nclass B(unittest.TestCase):\n def test_ok(self): pass\n'})
            self.assertFalse(p.run(root,ledger,2)['ok'])

    def test_invalid_discovery_and_abrupt_exit_fail_closed(self):
        for src in ['raise ImportError("fixture")','import os,unittest\nclass A(unittest.TestCase):\n def test_bad(self): os._exit(0)\n']:
            with tempfile.TemporaryDirectory() as d:
                root,ledger=self.source(d,{'test_a.py':src})
                with self.assertRaises(ValueError):p.run(root,ledger,1)

if __name__=='__main__':unittest.main()
