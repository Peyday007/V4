"""Exercise automatic classification in real temporary Git histories."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

GATE = Path(__file__).resolve().parents[2] / '.github/scripts/brain_gate.py'
DIR = 'experiments/glass_ball'
OLD = 'def words(s):\n    return s.split()\n'
NEW = OLD.replace('s.split()', 's.lower().split()')
TEST = """import unittest
from market_sources import words

class Text(unittest.TestCase):
    def test_case(self):
        self.assertEqual(words('AAA'), ['aaa'])
    def test_spaces(self):
        self.assertEqual(words('a  b'), ['a','b'])
"""


class Paths(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(['git',*args],cwd=self.root,text=True).strip()

    def commit(self):
        self.git('add','.')
        self.git('-c','user.name=Fixture','-c','user.email=test@example.invalid','commit','-qm','test')
        return self.git('rev-parse','HEAD')

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.app = self.root/DIR
        self.app.mkdir(parents=True)
        self.git('init','-q')
        (self.root/'.github').mkdir()
        (self.root/'.github/brain-objectives.json').write_text(json.dumps(
            {'case folding':'test_delivery.Text.test_case'}))
        (self.app/'test_delivery.py').write_text(TEST)
        self.src = self.app/'market_sources.py'
        self.src.write_text(OLD)
        (self.app/'paid_workload.py').write_text(OLD)
        self.base = self.commit()

    def run_gate(self, ok):
        r = subprocess.run([sys.executable,str(GATE),self.base,self.commit()],
                           cwd=self.root,text=True,capture_output=True)
        self.assertEqual(r.returncode==0,ok,r.stdout+r.stderr)
        return r.stdout+r.stderr

    def test_small_fix(self):
        self.src.write_text(NEW)
        quick = self.app/'test_quick_words.py'
        quick.write_text(TEST.split('    def test_spaces')[0])
        self.run_gate(True)
        self.git('checkout','-q','--detach',self.base)
        (self.app/'paid_workload.py').write_text(NEW)
        quick.write_text(TEST.split('    def test_spaces')[0].replace('market_sources','paid_workload'))
        self.run_gate(False)
        self.git('checkout','-q','--detach',self.base)
        self.src.write_text(NEW.replace('words(s)', 'words(s, extra=None)'))
        quick.write_text(TEST.split('    def test_spaces')[0])
        self.run_gate(False)

    def planned(self, second, preserve=False):
        name = 'test_contract_words.py'
        checks = {'Text.test_case':'The caller receives folded words.'}
        controls = {}
        (controls if preserve else checks)[second] = 'The consumer receives correctly separated tokens.'
        plan = dict(outcome='Normalize each word before downstream use.',
                    producer='The search parser emits a word list.',
                    consumer='The matcher consumes normalized tokens.',
                    failure='Mixed case words escape the matcher.',
                    proof='Check case folding and token boundaries.',
                    rollback='Keep the current parser in place.',
                    test=name, files=[DIR+'/market_sources.py'], checks=checks, preserve=controls)
        (self.app/'integration-plan.json').write_text(json.dumps(plan))
        (self.app/name).write_text(TEST)
        self.commit()
        self.src.write_text(NEW)

    def test_missing(self):
        self.planned('Text.test_downstream')
        self.run_gate(False)

    def test_partial(self):
        self.planned('Text.test_spaces')
        self.run_gate(False)
        self.git('checkout','-q','--detach',self.base)
        self.planned('Text.test_spaces',preserve=True)
        self.run_gate(True)
