import cProfile,pstats,json,hashlib,datetime
from unittest.mock import patch
import execution_workbench_heldout_context_benchmark as b
import execution_workbench_sources as sources
from execution_intelligence import _fingerprint
class Frozen(datetime.datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2026,12,26,5,9,0,tzinfo=tz)
rounds=[];completions=[]
real_start=b.start;real_complete=b.complete
def start(*args,**kwargs):
    r=real_start(*args,**kwargs);rounds.append(_fingerprint(r));return r
def complete(*args,**kwargs):
    r=real_complete(*args,**kwargs);completions.append(_fingerprint(r));return r
p=cProfile.Profile()
with patch.object(sources,'datetime',Frozen),patch.object(b,'start',start),patch.object(b,'complete',complete):
    p.enable();out=b.evaluate(repeats=1);p.disable()
s=pstats.Stats(p)
counts={f'{k[0].split("/")[-1]}:{k[2]}':v[1] for k,v in s.stats.items() if (k[0].endswith('/execution_workbench.py') and k[2]=='build') or (k[0].endswith('/execution_workbench_sources.py') and k[2]=='prepare') or (k[0].endswith('/execution_intelligence.py') and k[2]=='_fingerprint')}
print(json.dumps(dict(counts=counts,rounds=rounds,completions=completions,baseline_exact=out['baseline_exact'],workbench_exact=out['workbench_exact'],workbench_fresh_reads=out['workbench_fresh_reads'],workbench_associations=out['workbench_associations']),indent=2))
