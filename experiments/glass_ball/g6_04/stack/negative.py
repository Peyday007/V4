"""Controlled refusals, with edits confined to temporary copies of the pinned files."""
from pathlib import Path
import sys
import tempfile
import unittest
import replay

cache, fixtures = map(Path, sys.argv[1:])


class Guards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='g6-negative-')
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()

    def altered(self, path, fixtures_only=False, content=b'changed'):
        root = fixtures if fixtures_only else cache
        copy = self.base / 'altered'
        for name in self.names[fixtures_only]:
            if (root / name).exists():
                (copy / name).parent.mkdir(parents=True, exist_ok=True)
                (copy / name).write_bytes((root / name).read_bytes())
        file = copy / path
        if content is None:
            file.unlink()
        else:
            file.write_bytes(content)
        with self.assertRaisesRegex(ValueError, 'expected absent|content mismatch|missing input|unsafe parent'):
            replay.stage(cache if fixtures_only else copy, copy if fixtures_only else fixtures,
                         self.base / 'tree', self.base / 'tools')
        self.assertEqual(file.read_bytes() if file.exists() else None, content)

    def test_canonical_drift(self):
        self.altered('canon/' + replay.PLAN)

    def test_claimed_new_path_exists(self):
        self.altered('canon/server/domain/executionAskTransport.ts', content=b'')

    def test_missing_sql_dependency(self):
        self.altered('g2deps/server/repos/research.ts', content=None)

    def test_canonical_in_place_of_g3(self):
        self.altered('g3over/' + replay.PLAN, content=(cache / 'canon' / replay.PLAN).read_bytes())

    def test_g3_ledger_drift(self):
        self.altered('g3deps/server/repos/cashLedger.ts')

    def test_altered_patch(self):
        self.altered(replay.PATCHES[1], True)

    def test_altered_harness(self):
        self.altered('sql-replay.py', True)

    def test_non_directory_parent_is_not_absence(self):
        (self.base/'server').write_text('blocked')
        with self.assertRaisesRegex(ValueError, 'unsafe parent'):
            replay.verified(self.base, 'server/domain/executionAskTransport.ts', None)

    def test_link_under_input_is_refused(self):
        (self.base/'other').mkdir()
        (self.base/'server').symlink_to(self.base/'other')
        with self.assertRaisesRegex(ValueError, 'unsafe parent'):
            replay.verified(self.base, 'server/missing.ts', None)

    def test_wrong_intermediate(self):
        tree, tools = self.base / 'tree', self.base / 'tools'
        states = replay.stage(cache, fixtures, tree, tools)
        states[1][replay.PLAN] = states[-1][replay.PLAN]
        with self.assertRaisesRegex(ValueError, 'content mismatch'):
            replay.apply(tree, tools, states)

    def test_dirty_projection_refuses_rollback(self):
        tree, tools = self.base / 'tree', self.base / 'tools'
        states = replay.stage(cache, fixtures, tree, tools)
        replay.apply(tree, tools, states)
        (tree / replay.PLAN).write_bytes(b'my edit')
        with self.assertRaisesRegex(ValueError, 'content mismatch'):
            replay.apply(tree, tools, states, reverse=True)
        self.assertEqual((tree / replay.PLAN).read_bytes(), b'my edit')


if __name__ == '__main__':
    pins = replay.json.loads(replay.verified(Path(replay.__file__).parent, 'pins.json', replay.PINS, replay.digest))
    Guards.names = [[group + '/' + name for group, files in pins['input'].items() for name in files],
                    list(pins['digests'] | pins['harness'])]
    unittest.main(argv=[sys.argv[0]], verbosity=2)
