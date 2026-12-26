"""Run only known native selectors under one exact protected scheduling clock.
No authentication, network elevation, or action authority is conferred here.
"""
import argparse
import importlib
import sys
from native_selection_clock import at

ENTRIES=frozenset({'research_preflight','native_frame_packet','native_transport_replay',
                   'native_review_outcomes','exclusive_native_runner','native_positive_consumer'})

def run(entry,selection_at,args):
    if entry not in ENTRIES:raise ValueError('unsupported native clocked entry')
    with at(selection_at):
        old=sys.argv
        try:
            sys.argv=[entry+'.py',*args]
            return importlib.import_module(entry).main()
        finally:sys.argv=old

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--selection-at',required=True)
    p.add_argument('entry',choices=sorted(ENTRIES))
    p.add_argument('args',nargs=argparse.REMAINDER)
    a=p.parse_args()
    return run(a.entry,a.selection_at,a.args)

if __name__=='__main__':main()
