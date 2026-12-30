"""Replay the pinned five-file G2/G3 handoff in a disposable directory only."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / 'manifest.json').read_text())
OVERLAP = MANIFEST['overlap']
RESOLUTION = HERE / 'g2-91-g3-overlap.patch'
HARNESS = HERE / 'verify.mjs'


def require(condition, reason):
    if not condition:
        raise SystemExit('REFUSED: ' + reason)


def run(*args, root, data=None):
    return subprocess.run(args, cwd=root, input=data, check=True, stdout=subprocess.PIPE).stdout


def verify_file(path, key):
    body = path.read_bytes()
    require(hashlib.sha256(body).hexdigest() == MANIFEST[key], 'SHA-256 mismatch for ' + path.name)
    return body


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def check(root, path, pin):
    file = root / path
    require(file.is_file() and not file.is_symlink(), f'missing file or symlink {file}')
    raw = file.read_bytes()
    require(blob(raw) == pin, f'unexpected blob {file}')
    return raw


def overlap(stage):
    return {path: states[stage] for path, states in OVERLAP.items()}


def copy_verified(source, pins, dest):
    for path, pin in pins.items():
        raw = check(source, path, pin)
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        (dest / path).write_bytes(raw)


def apply(root, data, includes=(), reverse=False):
    flags = ['-R'] if reverse else []
    flags.extend('--include=' + path for path in includes)
    for mode in (['--check'], []):
        run('git', 'apply', '--no-index', *flags, *mode, '-', root=root, data=data)


def verify_tree(root, pins):
    actual = {str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
    require(actual == set(pins), 'different file set from manifest')
    for path, pin in pins.items():
        check(root, path, pin)


PARSE = """
const {stripTypeScriptTypes} = require('node:module');
const {readFileSync} = require('node:fs');
const {SourceTextModule} = require('node:vm');
for (const path of process.argv.slice(1)) {
  new SourceTextModule(stripTypeScriptTypes(readFileSync(path,'utf8'),{mode:'transform'}));
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('canonical', type=Path, help='V5 canonical snapshot')
    parser.add_argument('goal3', type=Path, help='G3 historical snapshot')
    parser.add_argument('g2_patch', type=Path, help='G2-91 direct patch from V4')
    parser.add_argument('--check-target', type=Path, help='Also check the five destination files after G2 and before this patch')
    args = parser.parse_args()
    g2 = verify_file(args.g2_patch, 'g2_sha256')
    delta = verify_file(RESOLUTION, 'resolution_sha256')
    verify_file(HARNESS, 'harness_sha256')
    expected = overlap('g2') | MANIFEST['domain_after'] | MANIFEST['policy']
    realized = overlap('merged') | MANIFEST['domain_after'] | MANIFEST['policy']
    for path, pin in overlap('g3').items():
        check(args.goal3, path, pin)
    require(overlap('can') == overlap('base'), 'G3 ancestor no longer matches canonical on shared files')
    if args.check_target:
        for path, pin in overlap('g2').items():
            check(args.check_target, path, pin)
    with tempfile.TemporaryDirectory(prefix='goal23-replay-') as td:
        work = Path(td)
        copy_verified(args.canonical, overlap('can') | MANIFEST['domain_before'], work)
        copy_verified(args.goal3, MANIFEST['policy'], work)
        apply(work, g2, [*OVERLAP, *MANIFEST['domain_after']])
        verify_tree(work, expected)
        for path in OVERLAP:
            if path.endswith('/revisionModel.ts'):
                continue
            automatic = run('git', 'merge-file', '-p', path, str((args.canonical / path).resolve()),
                            str((args.goal3 / path).resolve()), root=work)
            require(blob(automatic) == realized[path], 'three-way merge mismatch for ' + path)
        apply(work, delta)
        verify_tree(work, realized)
        run('node', '--no-warnings', '--experimental-vm-modules', '-e', PARSE, *realized, root=work)
        print(run('node', HARNESS, str(work), root=work).decode().strip())
        apply(work, delta, reverse=True)
        verify_tree(work, expected)
        apply(work, delta)
        verify_tree(work, realized)
        print('PASS: 5 shared files, 3 dependencies, 4 clean merges, SHA checks, parse, reverse and reapply.')


if __name__ == '__main__':
    main()
