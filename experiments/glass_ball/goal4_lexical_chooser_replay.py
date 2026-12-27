"""Actual captured chooser replies against exact current chooser and three retained ledger books.
Both lanes use the same reply, current policy and deterministic fixed clock.
No assertion that these are the original historical prompts or a live operation.
"""
import argparse, copy, json
from pathlib import Path
from unittest.mock import patch
import investigation
from goal4_lexical_inventory_replay import PINS, blob, digest, load, sha

def main(parent,after,calls,ledgers):
    assert blob(Path(investigation.__file__).read_bytes())=='05c4bdd67bd9f3ab9c58c02154afe84f4efacc32'
    assert blob(parent.read_bytes())=='d73318a9103ae6a92306a9f6ee0f5cfb7f11d8b9'
    old,new=load('prior_screen',parent),load('cached_screen',after)
    raw=calls.read_bytes();assert sha(raw)=='f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275'
    capture=[json.loads(line) for line in raw.splitlines()]
    out=[]
    for path in ledgers:
        data=path.read_bytes();h=sha(data);assert h==PINS[path.name]
        book=json.loads(data)['investigations'];start=digest(book)
        new._inventory_lexical.cache_clear()
        for idx in (0,50):
            retained=capture[idx];response=json.loads(retained['content'])
            assert 'chosen' in response
            lanes=[]
            for screen in (old,new):
                view={'investigations':copy.deepcopy(book)};asks=[]
                def ask(step,instruction,payload,tokens):
                    assert step=='choose'
                    asks.append((step,instruction,copy.deepcopy(payload),tokens))
                    return copy.deepcopy(response)
                with patch.object(investigation,'commercial_screen',screen),patch.object(investigation,'now',return_value='2026-12-26T00:00:00Z'):
                    selected=investigation.choose(view,ask,9,busy=(),facts={},prepared={})
                assert len(asks)==1
                lanes.append((asks,selected,view['investigations']))
            assert lanes[0]==lanes[1]
            ask,selected,updated=lanes[1]
            out.append({'ledger_sha256':h,'captured_call_line':idx+1,'response_sha256':sha(retained['content'].encode()),
                        'request_sha256':digest(ask),'selection':selected,'eligible':len(ask[0][2]['candidates']),
                        'settled':len(ask[0][2]['settled']),'result_book_sha256':digest(updated),'exact_equal':True,
                        'cache':new._inventory_lexical.cache_info()._asdict()})
        assert digest(book)==start and path.read_bytes()==data
    return {'protocol':'goal4_lexical_chooser_replay_v1','classification':__doc__,
            'chooser_blob':blob(Path(investigation.__file__).read_bytes()),'parent_screen_blob':blob(parent.read_bytes()),
            'after_screen_blob':blob(after.read_bytes()),'calls_sha256':sha(raw),'pairs':out}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('parent',type=Path);p.add_argument('after',type=Path)
    p.add_argument('calls',type=Path);p.add_argument('ledgers',type=Path,nargs=3)
    a=p.parse_args();print(json.dumps(main(a.parent,a.after,a.calls,a.ledgers),sort_keys=True,indent=2))
