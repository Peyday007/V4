"""Exercise the same executable that guards the merge, including a missing handoff."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / '.github/scripts/brain_gate.py'
DIR = 'experiments/glass_ball'
TEST = '''import subprocess, sys, tempfile, unittest
from pathlib import Path

class Transfer(unittest.TestCase):
    def test_transfer(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / 'packet'
            subprocess.run([sys.executable, 'collect.py', str(target)], check=True)
            self.assertTrue(target.exists(), 'collection succeeded but dropped packet')
            self.assertEqual(target.read_text(), 'evidence')
'''


class GateContract(unittest.TestCase):
    def test_before_merge(self):
        self.assertTrue(GATE.is_file(), 'missing enforceable merge gate')
        flow = (ROOT / '.github/workflows/v4-auto-merge.yml').read_text()
        self.assertIn('brain_gate.py', flow)
        self.assertIn('needs: test', flow)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            app = root / DIR
            app.mkdir(parents=True)

            def git(*args):
                return subprocess.check_output(['git', *args], cwd=d, text=True).strip()

            def commit():
                git('add', '.')
                git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                    'commit', '-qm', 'fixture')
                return git('rev-parse', 'HEAD')

            def check(expected):
                run = subprocess.run([sys.executable, str(GATE), base, git('rev-parse','HEAD')],
                                     cwd=d, text=True, capture_output=True)
                self.assertEqual(run.returncode == 0, expected, run.stdout + run.stderr)
                return run.stdout + run.stderr

            git('init','-q')
            (root/'.github').mkdir()
            (root/'.github/brain-objectives.json').write_text(json.dumps(
                {'saved evidence':'test_delivery.Transfer.test_transfer'}))
            (app/'test_delivery.py').write_text(TEST)
            producer = app / 'collect.py'
            producer.write_text("print('success')\n")
            base = commit()
            producer.write_text("print('still green')\n")
            commit()
            self.assertIn('plan', check(False))
            git('checkout','-q','--detach',base)
            plan = dict(outcome='A fresh receiver can reopen the exact saved evidence.',
                        producer='The collector writes the evidence packet to disk.',
                        consumer='A second process receives the evidence from disk.',
                        failure='Successful process drops the packet before handoff.',
                        proof='Check exact contents in a different process on reload.',
                        rollback='Hold the merge and keep the original collector.',
                        checks={'Transfer.test_transfer':'The consumer reopens exact evidence.'},
                        test='test_contract_packet.py', files=[DIR+'/collect.py'])
            (app / 'integration-plan.json').write_text(json.dumps(plan))
            test = app / plan['test']
            test.write_text(TEST)
            commit()
            producer.write_text("print('success without transfer')\n")
            commit()
            self.assertIn('dropped packet', check(False))
            producer.write_text("from pathlib import Path\nimport sys\nPath(sys.argv[1]).write_text('evidence')\n")
            good = commit()
            check(True)
            test.write_text(TEST + '# weakened after planning')
            commit()
            self.assertIn('contract', check(False))
            git('checkout','-q','--detach',good)
            (app / 'unplanned.py').write_text('pass')
            commit()
            self.assertIn('scope', check(False))

    def test_real_review_input(self):
        # Controlled transport only. The production planner, writer, ledger,
        # fresh-process loader and quote validator do the actual work.
        import step2_public_prepare as step

        class Source:
            def search(self, q):
                return [dict(kind='web', url='https://example.org/fixture',
                             title=q['phrase'], snippet=q['phrase'])]

            def read(self, page, parse):
                return 'Controlled evidence for review only. ' * 24

        with tempfile.TemporaryDirectory() as d:
            receipt = Path(d) / 'receipt.json'
            packet = Path(d) / 'packet.json'
            step.prepare('.', receipt, Source(), packet=packet)
            self.assertNotIn('Controlled evidence', receipt.read_text())
            self.assertTrue(packet.is_file(), 'review consumer lost the source packet')
            check = """
import json, sys
from pathlib import Path
import gpu_session, research_preflight as pf
ledger = json.loads(Path('public-research-state.json').read_bytes())
receipt = json.loads(Path(sys.argv[1]).read_bytes())
bundle = gpu_session.load_prepared(Path(sys.argv[2]), ledger)
if receipt['packet_sha256'] != pf.fingerprint(bundle) or bundle['decision_evidence_readiness'] != 'NOT_VERIFIED':
    raise ValueError('wrong packet or premature admission')
row = next(r for r in receipt['source_checks'] if r.get('decision_target'))
item = dict(row, quote='Controlled evidence for review only.',
            reason='A controlled input provides no commercial proof.', decision='INSUFFICIENT')
response = dict(protocol='gb2_decision_preflight_review_v1',
                bundle_fingerprint=receipt['packet_sha256'], decisions=[item])
if pf.validate_decision_readiness(bundle,response) != 0:
    raise ValueError('insufficient evidence was promoted')
for bad in [dict(item,candidate='unrelated'),dict(item,quote='This quote does not exist here.')]:
    try:
        pf.validate_decision_readiness(bundle, dict(response, decisions=[bad]))
    except ValueError:
        continue
    raise ValueError('mismatched review accepted')
"""
            subprocess.run([sys.executable, '-B', '-c', check, str(receipt), str(packet)], check=True)
