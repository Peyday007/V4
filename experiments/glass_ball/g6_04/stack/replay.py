"""Offline G2-92 / G6-01 / G3-03r integration replay. Only disposable files are changed."""
import argparse
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

PINS = 'de9094cf6ef7ec8c56309ff06946354d297cbe05efd47d935d6f865067132962'
PATCHES = ('g2-92-direct.patch', 'g2-91-g3-overlap.patch', 'g3-03r-held-target.patch')
PLAN = 'server/services/goals/plan.ts'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def blob(data):
    return sha1(b'blob %d\0' % len(data) + data).hexdigest()


def verified(root, name, pin, digest=blob):
    path = root / name
    require(not root.is_symlink() and root.is_dir(), f'bad root {root}')
    require(path.resolve().is_relative_to(root.resolve()), f'unsafe path {path}')
    current = root
    for part in Path(name).parts[:-1]:
        current /= part
        require(current.is_dir() and not current.is_symlink(), f'unsafe parent {current}')
    require(not path.is_symlink(), f'unsafe path {path}')
    if pin is None:
        require(not path.exists(), f'expected absent {path}')
        return None
    require(path.is_file(), f'missing input {path}')
    data = path.read_bytes()
    require(digest(data) == pin, f'content mismatch {path}')
    return data


def digest(data):
    return sha256(data).hexdigest()


def stage(cache, fixtures, tree, tools):
    pins = json.loads(verified(Path(__file__).parent, 'pins.json', PINS, digest))
    for group, sources in pins['input'].items():
        for path, pin in sources.items():
            data = verified(cache, group + '/' + path, pin)
            # The separate G3 branch is a provenance check. Never copy it over G2.
            if group != 'g3over' and data is not None:
                (tree / path).parent.mkdir(parents=True, exist_ok=True)
                (tree / path).write_bytes(data)
    tools.mkdir()
    for path, pin in (pins['digests'] | pins['harness']).items():
        (tools / path).write_bytes(verified(fixtures, path, pin, digest))
    initial = {p: b for key, group in pins['input'].items() if key != 'g3over'
               for p, b in group.items() if b is not None}
    return [initial, pins['final'] | pins['g2_shared'],
            pins['final'] | {PLAN: pins['g6_plan']}, pins['final']]


def check_tree(tree, expected):
    files = [p for p in tree.rglob('*') if p.is_symlink() or not p.is_dir()]
    require({p.relative_to(tree).as_posix() for p in files} == set(expected), 'unexpected file set')
    for path, pin in expected.items():
        verified(tree, path, pin)


def apply(tree, tools, states, reverse=False):
    check_tree(tree, states[-1 if reverse else 0])
    order = range(len(PATCHES))
    for i in reversed(order) if reverse else order:
        flags = ['-R'] if reverse else []
        subprocess.run(['git', 'apply', '--no-index', *flags, tools / PATCHES[i]], cwd=tree,
                       env={**os.environ, 'GIT_CEILING_DIRECTORIES': str(tree.parent)}, check=True)
        check_tree(tree, states[i if reverse else i + 1])


PARSE = """
const {stripTypeScriptTypes}=require('node:module'), fs=require('node:fs');
const {SourceTextModule}=require('node:vm');
for (const name of process.argv.slice(1))
  new SourceTextModule(stripTypeScriptTypes(fs.readFileSync(name,'utf8'),{mode:'transform'}));
"""


def replay(cache, fixtures, challenge=False):
    with tempfile.TemporaryDirectory(prefix='g6-replay-') as tmp:
        work = Path(tmp).resolve()
        tree, tools = work / 'projection', work / 'tools'
        states = stage(cache, fixtures, tree, tools)
        apply(tree, tools, states)
        node = ['node', '--no-warnings']
        suites = {
            'parse': node + ['--experimental-vm-modules', '-e', PARSE, *states[-1]],
            'g2': node + [tools / 'replay.mjs', tree],
            'g2_sql': [sys.executable, tools / 'sql-replay.py', tree, tree / 'server/repos'],
            'overlap': node + [tools / 'verify.mjs', tree],
            'g3': node + [tools / 'g3-03r-held-target.mjs', tree],
        }
        for command in suites.values():
            subprocess.run(command, cwd=tree, check=True, stdout=sys.stderr)
        if challenge:
            program = verified(Path(__file__).parent, 'challenge.mjs',
                               '440608cfab0955cc50831c1e979c058bd521c9dde503ff3a780412284c140c71', digest)
            (tools / 'challenge.mjs').write_bytes(program)
            subprocess.run(node + [tools / 'challenge.mjs',
                                   tools / 'g3-03r-held-target.mjs',
                                   (cache / 'g3over' / PLAN).resolve(), tree], cwd=tree,
                           check=True, stdout=sys.stderr)
        apply(tree, tools, states, reverse=True)
        apply(tree, tools, states)
        return {'suites': list(suites), 'challenge_reproduced': challenge, 'rollback': True, 'reapplied': True,
                'files': len(states[-1]), 'final_sha256': digest(
                    json.dumps(states[-1], sort_keys=True, separators=(',', ':')).encode())}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cache', type=Path, help='snapshot groups canon, g2deps, g3deps, g3over')
    cli.add_argument('fixtures', type=Path, help='pinned patches and original replay programs')
    cli.add_argument('--challenge', action='store_true', help='also reproduce G3 regression and local correction')
    args = cli.parse_args()
    try:
        print(json.dumps(replay(args.cache, args.fixtures, args.challenge)))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f'REFUSED: {exc}')
