"""Paired local warmed chooser CPU on actual retained books and captured chooser replies.
No model, fetch, independent qualification, publication, or live time/cost claim.
"""
import argparse,copy,json,statistics,time
from pathlib import Path
from unittest.mock import patch
import investigation
from goal4_lexical_inventory_replay import PINS,blob,digest,load,sha

PARENT='9fc2d81576afe9abfb4dba5beda8416aca59fd87'
CHOOSER='05c4bdd67bd9f3ab9c58c02154afe84f4efacc32'
def main(parent,after,calls,ledgers):
    assert blob(Path(investigation.__file__).read_bytes())==CHOOSER
    assert blob(parent.read_bytes())==PARENT
    old,new=load('signal_parent',parent),load('signal_reuse',after)
    raw=calls.read_bytes();assert sha(raw)=='f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275'
    rows=[json.loads(line) for line in raw.splitlines()]
    all_results=[]
    for path in ledgers:
        data=path.read_bytes();h=sha(data);assert h==PINS[path.name]
        book=json.loads(data)['investigations'];start=digest(book)
        for screen in (old,new):screen._inventory_lexical.cache_clear()
        new._explicit_doubt_matches.cache_clear()
        def run(screen,reply,base=book):
            view={'investigations':copy.deepcopy(base)};asks=[]
            def ask(step,instruction,payload,tokens):
                assert step=='choose';asks.append((step,instruction,copy.deepcopy(payload),tokens))
                return copy.deepcopy(reply)
            with patch.object(investigation,'commercial_screen',screen),patch.object(investigation,'now',return_value='2026-12-26T00:00:00Z'):
                t=time.monotonic_ns();c=time.process_time_ns()
                chosen=investigation.choose(view,ask,9,busy=(),facts={},prepared={})
                dt={'wall_ns':time.monotonic_ns()-t,'cpu_ns':time.process_time_ns()-c}
            assert len(asks)==1
            return (asks,chosen,view['investigations']),dt
        result=[]
        for idx in (0,50):
            retained=rows[idx];reply=json.loads(retained['content'])
            assert 'chosen' in reply
            a,cold_old=run(old,reply);b,cold_new=run(new,reply);assert a==b
            pairs=[]
            for k in range(4):
                values={};timing={}
                for name in (('old','new') if k%2==0 else ('new','old')):
                    values[name],timing[name]=run(old if name=='old' else new,reply)
                assert values['old']==values['new']==a
                pairs.append(timing)
            med={n:{m:statistics.median(p[n][m] for p in pairs) for m in ('wall_ns','cpu_ns')} for n in ('old','new')}
            ask,selected,updated=a
            result.append({'captured_line':idx+1,'response_sha256':sha(retained['content'].encode()),
                           'request_sha256':digest(ask),'selection':selected,'eligible':len(ask[0][2]['candidates']),
                           'settled':len(ask[0][2]['settled']),'result_book_sha256':digest(updated),
                           'cold':{'old':cold_old,'new':cold_new},'pairs':pairs,'median':med,
                           'warm_wall_wins':sum(p['new']['wall_ns']<p['old']['wall_ns'] for p in pairs),
                           'cache_info':new._explicit_doubt_matches.cache_info()._asdict(),'exact_equal':True})
        # Controlled change to one real candidate's latest doubt tags/terms;
        # not an actual market event. Ensure the previous cache is not reused
        # as a candidate verdict and the original restoration is exact.
        changed=copy.deepcopy(book)
        name=next(n for n in changed['candidates'] if changed['dossiers'].get(n))
        changed['candidates'][name]['biggest_doubt']='controlled platform permissions and refund policy'
        reply=json.loads(rows[0]['content'])
        a,_=run(old,reply,changed);b,_=run(new,reply,changed);assert a==b
        after_change=digest(b)
        a,_=run(old,reply);b,_=run(new,reply);assert a==b
        assert digest(book)==start and path.read_bytes()==data
        all_results.append({'ledger':path.name,'ledger_sha256':h,'candidate_count':len(book['candidates']),
                            'dossier_count':sum(map(len,book['dossiers'].values())), 'captures':result,
                            'controlled_changed_scope_output_sha256':after_change,'restored_equal':True})
    return {'protocol':'goal4_explicit_doubt_chooser_replay_v1','classification':__doc__,
            'chooser_blob':CHOOSER,'parent_screen_blob':PARENT,'after_screen_blob':blob(after.read_bytes()),
            'calls_sha256':sha(raw),'ledgers':all_results}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('parent',type=Path);p.add_argument('after',type=Path)
    p.add_argument('calls',type=Path);p.add_argument('ledgers',type=Path,nargs=3)
    a=p.parse_args();print(json.dumps(main(a.parent,a.after,a.calls,a.ledgers),indent=2,sort_keys=True))
