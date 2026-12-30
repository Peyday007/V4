"""Run the historical no-write challenge entirely in a disposable G6 projection."""
from pathlib import Path
import argparse
import json
import sys
import subprocess
import tempfile

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / 'g6_04' / 'stack'))
from replay import apply, stage, require, verified, digest

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('cache', type=Path)
cli.add_argument('fixtures', type=Path)
cli.add_argument('cash', type=Path)
cli.add_argument('event_graph', type=Path)
args = cli.parse_args()
with tempfile.TemporaryDirectory(prefix='g6-05-') as name:
    root = Path(name).resolve()
    tree, tools = root / 'projection', root / 'tools'
    states = stage(args.cache, args.fixtures, tree, tools)
    apply(tree, tools, states)
    program = verified(here, 'chain.mjs', '1ac34a302850eb69bf1b6a0c5f2bdb86e4b41b19525077d43da8ff73da4b9adf', digest)
    (tools / 'chain.mjs').write_bytes(program)
    output = subprocess.check_output(['node', '--no-warnings', tools / 'chain.mjs', tree,
                                      args.cash.resolve(), args.event_graph.resolve()], cwd=root)
    require(json.loads(output) == json.loads((here / 'chain.json').read_text()), 'unexpected regression')
    apply(tree, tools, states, reverse=True)
    print(output.decode().strip())
