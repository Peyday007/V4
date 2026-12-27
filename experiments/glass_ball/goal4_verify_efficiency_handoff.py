"""Read-only exact-base/result guard for the optional Goal 4 generic handoff.

Run on an isolated review checkout, before and after applying the manifest's
patch. Git apply alone can succeed against an unintended base. This verifies
the touched-file contract, not whole-tree provenance, code review or authority.
"""
import argparse
import hashlib
import json
from pathlib import Path


def verify(root, manifest_path, stage):
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text())
    if (manifest.get('protocol') != 'goal4_exact_generic_efficiency_handoff_v1'
            or stage not in ('before', 'after')):
        raise ValueError('unsupported handoff or stage')
    patch = manifest_path.parent / manifest['patch']
    if hashlib.sha256(patch.read_bytes()).hexdigest() != manifest['patch_sha256']:
        raise ValueError('patch fingerprint mismatch')
    rows = manifest['files']
    if len(rows) != 14 or len({row['path'] for row in rows}) != 14:
        raise ValueError('wrong touched-file denominator')
    refused = []
    for row in rows:
        rel = Path(row['path'])
        if (rel.is_absolute() or '..' in rel.parts
                or rel.parts[:2] != ('experiments', 'glass_ball') or len(rel.parts) != 3):
            raise ValueError('unexpected touched path')
        path = Path(root) / rel
        if path.is_symlink() or (path.exists() and not path.is_file()):
            refused.append(row['path'])
            continue
        data = path.read_bytes() if path.exists() else None
        observed = None if data is None else hashlib.sha1(
            b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
        if observed != row[stage]:
            refused.append(row['path'])
    if refused:
        raise ValueError('exact %s mismatch: %s' % (stage, ', '.join(refused)))
    return {'stage': stage, 'verified_files': len(rows),
            'base_commit': manifest['base_commit'], 'patch_sha256': manifest['patch_sha256'],
            'authority': 'TOUCHED_FILE_IDENTITY_ONLY_NOT_REVIEW_OR_RENTAL'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--stage', choices=('before', 'after'), required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.root, args.manifest, args.stage), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    main()
