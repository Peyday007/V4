"""The plan tests only collection. The base separately requires delivery."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GATE = Path(__file__).resolve().parents[2] / '.github/scripts/brain_gate.py'
DIR = 'experiments/glass_ball'
COLLECT = """import unittest
from market_sources import words
class Producer(unittest.TestCase):
    def test_collect(self):
        self.assertEqual(words('SOURCE'), ['source'])
"""
DELIVER = """import unittest
from market_sources import consume
class Receiver(unittest.TestCase):
    def test_deliver(self):
        self.assertEqual(consume(), ['source'], 'lost downstream delivery')
"""
TARGET = 'test_delivery.Receiver.test_deliver'


def trial(working=False, quick=False, policy=TARGET, change=None, receiver=DELIVER):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        app = root / DIR
        app.mkdir(parents=True)
        def git(*args):
            return subprocess.check_output(['git',*args],cwd=d,text=True).strip()
        def commit():
            git('add','.')
            git('-c','user.name=Fixture','-c','user.email=test@example.invalid','commit','-qm','fixture')
            return git('rev-parse','HEAD')
        git('init','-q')
        src = app/'market_sources.py'
        src.write_text("def words(s): return s.split()\ndef consume(): return " +
                       ("words('SOURCE')" if working else 'None') + '\n')
        obj = root/'.github/brain-objectives.json'
        obj.parent.mkdir()
        if policy is not None:
            obj.write_text(json.dumps({'delivery':policy} if policy else {}))
        consumer = app/'test_delivery.py'
        consumer.write_text(receiver)
        base = commit()
        name = 'test_quick_words.py' if quick else 'test_contract_delivery.py'
        (app/name).write_text(COLLECT)
        if not quick:
            files = [DIR+'/market_sources.py']
            if change:
                files.append(str((obj if change=='policy' else consumer).relative_to(root)))
            plan = dict(outcome='Collect a source and deliver it to the reviewer.',
                        producer='The collector produces the required source.',
                        consumer='The reviewer must receive that exact source.',
                        failure='The reviewer receives no source.',
                        proof='Verify collection and delivery to the reviewer.',
                        rollback='Revert the collector and reader together.',
                        test=name,files=files,checks={'Producer.test_collect':'Collector returns the source.'})
            (app/'integration-plan.json').write_text(json.dumps(plan))
            commit()
        src.write_text(src.read_text().replace('s.split()', 's.lower().split()'))
        if change=='policy':
            obj.write_text('{}')
        elif change=='test':
            consumer.write_text(receiver.replace("self.assertEqual(consume(), ['source'], 'lost downstream delivery')", "self.assertTrue(True)"))
        return subprocess.run([sys.executable,str(GATE),base,commit()],cwd=d,
                              text=True,capture_output=True,timeout=25)


class Required(unittest.TestCase):
    def test_omitted(self):
        result = trial()
        self.assertNotEqual(result.returncode,0)
        self.assertIn('lost downstream delivery',result.stdout+result.stderr)

    def test_quick(self):
        self.assertNotEqual(trial(quick=True).returncode,0)
        self.assertEqual(trial(working=True,quick=True).returncode,0)

    def test_missing(self):
        for policy in (None,'','test_delivery.Receiver.test_unknown'):
            self.assertNotEqual(trial(working=True,policy=policy).returncode,0)

    def test_weakened(self):
        for change in ('policy','test'):
            self.assertNotEqual(trial(working=True,change=change).returncode,0)

    def test_working(self):
        r = trial(working=True)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
