import datetime,json
from unittest.mock import patch
import execution_workbench_queries as q, execution_workbench_sources as s, execution_workbench_round as r
from test_execution_workbench_round import inputs, OPTIONS, A, B, Search, Reader,notes
class Frozen(datetime.datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2026,12,25,21,10,tzinfo=tz)
out=[]
req,ds=inputs()
with patch.object(q,'datetime',Frozen),patch.object(s,'datetime',Frozen):
    for mode in ('ORDERED','GREEDY_PRIORITY_COVERAGE','BOUNDED_PRIORITY_COVERAGE'):
        for qp in ('ORDERED','PRIORITY_TASK_COVERAGE'):
            op=dict(OPTIONS,lead_policy=mode,query_policy=qp)
            pre=r.preview(req,[],[],**op)
            rec=q.search(req,pre['query_plan'],reader=Search([{'kind':'web','url':A},{'kind':'web','url':B}]))
            session=r.ResearchRoundSession(req,[],[],**op); session.attach_search_result(rec)
            after=session.preview(); got=session.collect(source_reader=Reader({A:'Synthetic A',B:'Synthetic B'}))
            assert after==r.preview(req,[],[],**op,search_result=rec)
            direct=r.start(req,[],ds,**op,source_reader=Reader({A:'Synthetic A',B:'Synthetic B'}))
            done=r.complete(direct,notes(direct),recheck_by='2027-01-01T00:00:00Z')
            reuse=r.start(done['next_request'],done['waves'],[],**op,search_reader=Search([{'kind':'web','url':A}]),source_reader=Reader({A:'Synthetic A'}))
            out.append(dict(mode=mode,policy=qp,preview=pre,attached=after,collected=got,direct=direct,completed=done,reuse=reuse))
print(json.dumps(out,sort_keys=True,separators=(',',':')))
