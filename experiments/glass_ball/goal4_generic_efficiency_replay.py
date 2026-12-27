"""Verify one exact combined handoff against already pinned real replay receipts.

No model, network, source publication, candidate promotion or live timing.
The reply texts are historical captures evaluated on the current retained books.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

from goal4_verify_efficiency_handoff import verify


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(',', ':')).encode())


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def main(base, result, manifest, prior, calls, receipts, last_patch):
    verified = [verify(base, manifest, 'before'), verify(result, manifest, 'after')]
    raw_prior = prior.read_bytes()
    assert sha(raw_prior) == 'd188fbd044cb30489110741ad35b1db4857350a6fa866ede73176bdf08ed7db1'
    old = json.loads(raw_prior)
    raw_calls = calls.read_bytes()
    assert sha(raw_calls) == old['calls_sha256'] == 'f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275'
    captured = raw_calls.splitlines()
    sys.path.insert(0, str(result / 'experiments/glass_ball'))
    import investigation
    assert blob(Path(investigation.__file__).read_bytes()) == old['chooser_blob']
    assert blob(Path(investigation.commercial_screen.__file__).read_bytes()) == old['after_screen_blob']
    comparisons = []
    for recorded in old['ledgers']:
        path = receipts / recorded['ledger']
        raw = path.read_bytes()
        assert sha(raw) == recorded['ledger_sha256']
        book = json.loads(raw)['investigations']
        before = digest(book)
        for row in recorded['captures']:
            view = {'investigations':copy.deepcopy(book)}
            reply = json.loads(captured[row['captured_line']-1])['content']
            assert sha(reply.encode()) == row['response_sha256']
            asks = []
            def ask(step, instruction, payload, tokens):
                assert step == 'choose'
                asks.append((step, instruction, copy.deepcopy(payload), tokens))
                return json.loads(reply)
            with patch.object(investigation, 'now', return_value='2026-12-26T00:00:00Z'):
                selection = investigation.choose(view, ask, 9, busy=(), facts={}, prepared={})
            assert len(asks) == 1
            equal = {'request_sha256':digest(asks), 'result_book_sha256':digest(view['investigations']),
                     'selection':selection, 'eligible':len(asks[0][2]['candidates']),
                     'settled':len(asks[0][2]['settled'])}
            assert all(row[k] == value for k, value in equal.items()), recorded['ledger']
            comparisons.append({'ledger':path.name,'ledger_sha256':sha(raw),
                                'captured_line':row['captured_line'],**equal})
        assert digest(book) == before and path.read_bytes() == raw
    # Exact actual last-only patch applies successfully to the base, but must
    # not pass the full touched-file boundary on either side.
    controls = []
    spec = json.loads(manifest.read_text())
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        for item in spec['files']:
            source = base / item['path']
            if source.exists():
                target = work / item['path']
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source,target)
        verify(work,manifest,'before')
        subprocess.run(['git','apply','--check',str(last_patch.resolve())],cwd=work,check=True)
        subprocess.run(['git','apply',str(last_patch.resolve())],cwd=work,check=True)
        assert blob((work/'experiments/glass_ball/commercial_screen.py').read_bytes()) == spec['negative_control']['last_only_screen']
        for stage in ('before','after'):
            try: verify(work,manifest,stage)
            except ValueError: controls.append('partial_last_patch_refused_'+stage)
            else: raise AssertionError('partial handoff accepted')
        for item in spec['files']:
            source = result / item['path']
            target = work / item['path']
            shutil.copyfile(source,target)
        verify(work,manifest,'after')
        target = work / spec['files'][0]['path']
        target.write_bytes(target.read_bytes()+b'\n# controlled drift\n')
        try: verify(work,manifest,'after')
        except ValueError: controls.append('one_result_blob_changed_refused')
        else: raise AssertionError('changed result accepted')
        # A changed patch artifact is refused even if the checkout is exact.
        man = work / manifest.name
        shutil.copyfile(manifest,man)
        (work/spec['patch']).write_bytes((manifest.parent/spec['patch']).read_bytes()+b'\n')
        try: verify(result,man,'after')
        except ValueError as exc:
            assert 'patch fingerprint' in str(exc)
            controls.append('changed_patch_refused_on_exact_result')
        else: raise AssertionError('changed patch accepted')
    return {'protocol':'goal4_generic_efficiency_combined_replay_v1',
            'authority':'OFFLINE_EXACT_OUTPUT_REPLAY_NOT_INDEPENDENT_COMMERCIAL_QUALITY_OR_LIVE_SPEED',
            'prior_receipt_sha256':sha(raw_prior),'calls_sha256':sha(raw_calls),
            'manifest_sha256':sha(manifest.read_bytes()),'touched_contracts':verified,
            'paired_existing_result_matches':comparisons,'negative_controls':controls}


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('base','result','manifest','prior','calls','receipts','last_patch'):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    print(json.dumps(main(**vars(a)),indent=2,sort_keys=True))
