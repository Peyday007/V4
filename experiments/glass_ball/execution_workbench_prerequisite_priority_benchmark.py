"""Four complete controlled mechanism replays, same bounded source budget.

A manual comparator uses independently listed stage frontiers, not the
implementation's priority metadata. No source is real or externally fetched.
"""
import hashlib,json
from execution_workbench import build
from execution_workbench_round import start,complete

POLICY='INHERIT_BLOCKING_PREREQUISITES'
CASE1=("Fixture equipment access","Crew","Equipment loan",[
    ('right_gate','permissions','LATER',[]),('cash_gate','payment','MATERIAL',[]),
    ('bridge','fulfillment','MATERIAL',['right_gate','cash_gate']),('decisive','sales','BLOCKING',['bridge'])],
    [('right_gate','cash_gate'),('bridge',),('decisive',)])
CASE2=("Fixture asset licensing","Studio","Usage license",[
    ('license_terms','tooling','LATER',[]),('decisive','price','BLOCKING',['permissions','license_terms'])],
    [('permissions','license_terms'),('decisive',)])
CASE3=("Fixture field service","Operator","Site service",[
    ('availability','fulfillment','LATER',[]),('delivery_match','trust','MATERIAL',['availability']),
    ('decisive','onboarding','BLOCKING',['buyer','permissions','delivery_match'])],
    [('buyer','permissions'),('availability',),('delivery_match',),('decisive',)])
CASE4=("Fixture reporting subscription","Team","Monthly report",[
    ('data_rights','permissions','LATER',[]),('settlement_rule','payment','LATER',[]),
    ('side_check','tooling','LATER',[]),('data_scope','trust','MATERIAL',['data_rights']),
    ('cash_scope','price','MATERIAL',['settlement_rule']),('decisive','retention','BLOCKING',['data_scope','cash_scope'])],
    [('data_rights','settlement_rule'),('data_scope','cash_scope'),('decisive',)])
CASES=(CASE1,CASE2,CASE3,CASE4)

def task_key(t):return t.get('key',t['lever'])

def fixture(case):
    name,buyer,offer,specs,_=case
    return dict(origin='FIXTURE',scope=dict(plan_id=name,business=name,buyer=buyer,offer=offer,
        geography='Fixture',channel='Fixture',fulfillment='Fixture',payment='Fixture',objective='Controlled decisive prerequisite coverage'),
        as_of='2027-01-04T09:00:00Z',focus={},findings=[],supplemental=[dict(key=key,lever=lever,priority=priority,
        depends_on=deps,question='Verify '+key.replace('_',' ')+' terms',alternatives=[],decision='Retain unknown '+key,
        evidence_needed='Exact fixture source terms') for key,lever,priority,deps in specs])

class Transport:
    def __init__(self):self.searches=[];self.reads=[]
    def search(self,q):
        self.searches.append(q['phrase']);return [dict(kind='web',url='https://fixture.example/'+hashlib.sha256(q['phrase'].encode()).hexdigest()[:16])]
    def read(self,item,parse):
        self.reads.append(item['url']);return 'Controlled exact fixture context for '+item['url']

def _anchors(q,tasks):
    return [dict(task_id=t['task_id'],alternative=None,scope_anchor=q['scope']['business'],alternative_anchor=None,
        intent=t['question'].split('\n')[0] if t.get('key') else t['question'].split()[0]+' '+t['question'].split()[1])
        for t in tasks]

def _run(case,arm,cap=7):
    q=fixture(case); history=[];t=Transport();records=[];critical_wave=None
    if arm=='inherited':q['priority_policy']=POLICY
    for wave in range(1,cap+1):
        work=build(q);ready={task_key(x) for x in work['review_queue']}
        if 'decisive' in ready:critical_wave=wave-1;break
        tasks=work['next_tasks'];lookup={x['task_id']:task_key(x) for x in work['tasks']}
        all_={x['task_id'] for x in tasks}
        # Reference uses deliberately specified staged frontiers and fills any
        # spare budget in ordinary task order (same budget, no extra authority).
        defer=[]
        if arm=='reference':
            stage=case[-1][wave-1]
            urgent=[x for key in stage for x in tasks if task_key(x)==key]
            assert len(urgent)==len(stage),(case[0],wave,stage,ready)
            chosen=urgent+[x for x in tasks if x not in urgent][:2-len(urgent)]
            defer=[dict(task_id=x['task_id'],alternative=None) for x in tasks if x not in chosen]
        r=start(q,history,[],max_queries=2,max_urls_per_association=1,max_unique_urls=2,
            anchors=_anchors(q,tasks),defer_associations=defer,query_policy='BOUNDED_PRIORITY_TASK_COVERAGE',
            lead_policy='BOUNDED_PRIORITY_COVERAGE',max_fresh_reads=2,search_reader=t,source_reader=t)
        qp=r['query_plan'];chosen={a['task_id'] for item in qp['queries'] for a in item['associations']}
        unsel={a['task_id'] for a in qp['deferred_associations']}
        assert chosen|unsel==all_ and not chosen&unsel,(case[0],wave)
        collected=r['collection'];keys=[lookup[x['task_id']] for x in collected['review_items']]
        notes=[dict(review_id=x['review_id'],quote=next(p['text'] for p in collected['pages'] if p['url']==x['url']),
                    classification='SUPPORTS_CONTEXT',claim='Controlled fixture context only',decision_effect='Retain competing uncertainty')
               for x in collected['review_items']]
        records.append(dict(wave=wave,reviewed=keys,critical_coverage=len(set(keys)&set(case[-1][0])) if wave==1 else None,
            pending=len(tasks),preserved_scope_tasks=len(work['tasks'])))
        out=complete(r,notes,recheck_by='2027-01-04T12:00:00Z');q=out['next_request'];history=out['waves']
        assert not out['execution_authorized'] and not r['execution_authorized']
        if 'decisive' in {task_key(x) for x in build(q)['review_queue']}:critical_wave=wave;break
    return dict(critical_ready_wave=critical_wave,first_critical_coverage=records[0]['critical_coverage'],
        query_calls=len(t.searches),read_calls=len(t.reads),waves=records,retained_waves=len(history),
        all_scope_tasks=len(build(q)['tasks']),execution_authorized=False)

def run_case(case):
    return dict(fixture=case[0],legacy=_run(case,'legacy'),inherited=_run(case,'inherited'),reference=_run(case,'reference'),
        external_calls=0,actual_superiority_proven=False)

def evaluate():
    return dict(protocol='goal5_prerequisite_priority_fixture_v1',cases=[run_case(c) for c in CASES],
        external_calls=0,actual_superiority_proven=False,execution_authorized=False,
        limitation='Controlled exact work scheduling only; fixture quotes do not establish commercial feasibility or actual market superiority.')

if __name__=='__main__':print(json.dumps(evaluate(),indent=2,sort_keys=True))
