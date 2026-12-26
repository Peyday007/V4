"""PROPOSAL ONLY: protected V5 canonical native continuation boundary.

No dispatch, mutation, payment, model access or review authority. Run with
V5's read-only token and trusted approved producer set/bootstrap supplied by
reviewed workflow code, not by dispatch inputs or untrusted artifact content.
Reuse the exact original authenticator for accepted source/frame evidence.
"""
from datetime import datetime,timezone
from urllib.parse import urlencode
import hashlib
import json

MARKER='Resolve protected native continuation predecessor'
CPU='CPU evidence preparation before any GPU is rented'
EXPORT='Export native transport checkpoint before review'
UPLOAD='Every receipt, failures included'
NO_RENT=('Rent the card','GB2 uses it','Give the card back')
NO_WORK=(CPU,EXPORT,*NO_RENT,'The ledger the next run starts from',
         'Export bounded unscoped native framing request (free hypothesis only)',
         'Native CPU-only independent source review (no rental authority)',
         'Native CPU-only reassert real independent source receipt',
         'Prepare native selected tasks from exact protected originals (CPU only)')
JOB='GB2 on a self-hosted model'
MAX_RUNS=500
MAX_OVERLAY=16*1024*1024
CONTEXT_PROTOCOL='gb2_protected_native_continuation_context_v1'
CONTEXT_FIELDS={'protocol','context','selection_at','base_fingerprint','catalog_fingerprint',
                'ledger_fingerprint','bundle_fingerprint','transport_checkpoint_fingerprint',
                'starting_overlay_fingerprint','starting_overlay_sha256','generation','previous_origin',
                'commercial_qualification','rental_authorized','paid_ready'}
OVERLAY_FIELDS={'protocol','authority','base_sha256','catalog_sha256','state_sha256','generation',
                'previous_checkpoint_sha256','previous_state_sha256','origin','selection_at','maps',
                'commercial_qualification','rental_authorized','paid_ready'}
PRIVATE_ORIGIN_FIELDS={'run_id','run_attempt','producer_sha','artifact_id','artifact_sha256','completed_at'}

def require(ok,msg):
    if not ok:raise ValueError(msg)

def noauthority(obj):
    return obj.get('commercial_qualification') is False and obj.get('rental_authorized') is False and type(obj.get('paid_ready')) is int and obj['paid_ready']==0

def _canonical(auth,run):
    require(isinstance(run,dict) and auth.positive(run.get('id')) and auth.positive(run.get('run_attempt'))
            and auth.sha40(run.get('head_sha')) and run.get('head_branch')=='production'
            and run.get('workflow_id')==auth.WORKFLOW_ID and run.get('path')==auth.WORKFLOW
            and (run.get('repository') or {}).get('id')==auth.REPO_ID
            and (run.get('head_repository') or {}).get('id')==auth.REPO_ID,
            'foreign canonical workflow listing entry')

def _jobs(auth,run,fetch,token):
    rid,attempt=run['id'],run['run_attempt']
    jobs=auth._list(fetch,token,f'{auth.ROOT}/actions/runs/{rid}/attempts/{attempt}/jobs?per_page=100','jobs')
    for j in jobs:
        require(j.get('run_id')==rid and j.get('run_attempt')==attempt and j.get('head_sha')==run['head_sha'],
                'foreign job in native predecessor census')
    session=[j for j in jobs if j.get('name')==JOB]
    require(len(session)<=1,'multiple native session jobs')
    if not session:
        require(not jobs,'unrecognized canonical job structure; reconcile before continuation')
        return None
    return session[0]

def _step(job,name,conclusion=None):
    rows=[s for s in job.get('steps',[]) if s.get('name')==name]
    require(len(rows)==1,'missing or ambiguous protected step: '+name)
    s=rows[0]
    if conclusion is not None:require(s.get('conclusion')==conclusion,'protected step not '+conclusion+': '+name)
    return s

def _provably_no_work(job):
    # Only a known independently approved producer can use this exclusion.
    # The protected marker/earlier operations are read-only. Do not infer no
    # transport from an absent receipt or a failed/started CPU step.
    try:
        _step(job,MARKER)
        return all(_step(job,name).get('conclusion')=='skipped' and _step(job,name).get('started_at')==_step(job,name).get('completed_at') for name in NO_WORK)
    except ValueError:return False

def _window(auth,row):
    begin=auth.stamp(row['started_at']);end=auth.stamp(row['completed_at'])
    require(begin<=end,'invalid protected job/step window')
    return begin,end

def _list_runs(auth,fetch,token):
    # Include failed/cancelled/queued runs and push-triggered runs. The API
    # sorts dispatch time, NOT execution time. Full bounded census prevents
    # silent fallback when a newer attempted run has no artifact.
    out=[];total=None
    for page in range(1,MAX_RUNS//100+1):
        query=urlencode({'branch':'production','per_page':100,'page':page})
        response=fetch(f'{auth.ROOT}/actions/workflows/{auth.WORKFLOW_ID}/runs?'+query,token)
        rows=response.get('workflow_runs');count=response.get('total_count')
        require(isinstance(rows,list) and len(rows)<=100 and type(count) is int and 0<count<=MAX_RUNS,
                'unbounded or missing canonical run census; reviewed re-anchor required')
        if total is None:total=count
        require(total==count,'canonical run census changed during pagination')
        out.extend(rows)
        if len(out)==total:break
        require(len(rows)==100 and len(out)<total,'incomplete canonical run census')
    require(len(out)==total and len({r.get('id') for r in out})==total,'ambiguous canonical run census')
    for r in out:_canonical(auth,r)
    return out

def resolve_predecessor(auth,current_context,bootstrap_identity,approved_producers,*,fetch,token,verify_producer=None):
    """Return the immediate actual session predecessor or hold.

    Bootstrap identity and approved producer set are protected code policy.
    New run IDs can be smaller than a preceding run ID due to concurrency
    queues. Do not filter successful outcomes before ordering actual jobs.
    """
    require(isinstance(approved_producers,(set,frozenset)) and approved_producers and all(auth.sha40(x) for x in approved_producers),
            'explicit independently approved producer identities required')
    require(set(bootstrap_identity)=={'run_id','run_attempt','producer_sha'} and bootstrap_identity['run_attempt']==1
            and auth.positive(bootstrap_identity['run_id']) and auth.sha40(bootstrap_identity['producer_sha']),
            'exact protected bootstrap identity required')
    require(set(current_context)=={'GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA'}
            and str(current_context['GITHUB_RUN_ATTEMPT'])=='1' and current_context['GITHUB_SHA'] in approved_producers,
            'generic native reattempt or unapproved current producer')
    current_id=int(current_context['GITHUB_RUN_ID'])
    runs={r['id']:r for r in _list_runs(auth,fetch,token)}
    require(current_id in runs and bootstrap_identity['run_id'] in runs,'current/bootstrap missing from complete census')
    current=fetch(f'{auth.ROOT}/actions/runs/{current_id}',token);_canonical(auth,current)
    require(current['id']==current_id and current['head_sha']==current_context['GITHUB_SHA']
            and current['run_attempt']==1 and current['status']=='in_progress' and current['event']=='workflow_dispatch',
            'current protected session not active')
    require(runs[current_id]['head_sha']==current['head_sha'] and runs[current_id]['run_attempt']==1,
            'current run census changed')
    current_job=_jobs(auth,current,fetch,token)
    require(current_job is not None and current_job.get('status')=='in_progress','current protected session job missing')
    current_start=auth.stamp(current_job['started_at'])
    anchor_id=bootstrap_identity['run_id']
    anchor=fetch(f'{auth.ROOT}/actions/runs/{anchor_id}',token);_canonical(auth,anchor)
    auth.run_context(anchor,anchor_id,1,bootstrap_identity['producer_sha'])
    require(runs[anchor_id]['run_attempt']==1 and runs[anchor_id]['head_sha']==anchor['head_sha'],'bootstrap census changed')
    anchor_job=_jobs(auth,anchor,fetch,token)
    require(anchor_job is not None and anchor_job.get('status')=='completed','bootstrap job absent')
    anchor_start,anchor_end=_window(auth,anchor_job)
    require(anchor_end<=current_start,'bootstrap concurrency overlap')
    candidates=[(anchor_start,anchor_end,anchor,anchor_job,True)]
    for info in runs.values():
        if info['id'] in (current_id,anchor_id):continue
        # A completed run whose last update was strictly before the bootstrap
        # job's completion cannot have executed after the bootstrap. Do NOT
        # use dispatch creation time to exclude previously queued jobs.
        if info.get('status')=='completed' and auth.stamp(info['updated_at'])<anchor_end:continue
        run=fetch(f'{auth.ROOT}/actions/runs/{info["id"]}',token);_canonical(auth,run)
        require(run['id']==info['id'] and run['head_sha']==info['head_sha'] and run['run_attempt']==info['run_attempt'],
                'canonical run changed during predecessor resolution')
        if run.get('status')=='completed' and auth.stamp(run['updated_at'])<anchor_end:continue
        require(run['run_attempt']==1,'possible native reattempt after bootstrap; reconcile exact attempt')
        job=_jobs(auth,run,fetch,token)
        if job is None:
            require(run.get('status') in ('queued','requested','waiting','pending','completed'),
                    'unknown active canonical job')
            continue # no executed job; no research work to retain
        if not job.get('started_at'):
            require(job.get('status') in ('queued','waiting','pending'),'ambiguous missing execution start')
            continue
        start=auth.stamp(job['started_at'])
        require(job.get('status')=='completed' and run.get('status')=='completed','another canonical session active')
        _,end=_window(auth,job)
        if end<=anchor_end:continue
        require(start>=anchor_end and end<=current_start,'overlapping canonical session; reconcile')
        require(run.get('event')=='workflow_dispatch' and (run['head_sha'] in approved_producers or (verify_producer is not None and verify_producer(run['head_sha']))),
                'intervening unapproved or non-native canonical execution; reconcile ledger')
        # A completed attempt that reached the job but failed the exact route
        # must not be silently discarded, even if receipt upload is absent.
        if _provably_no_work(job):continue
        _step(job,MARKER,'success')
        candidates.append((start,end,run,job,False))
    candidates.sort(key=lambda x:x[0])
    for previous,following in zip(candidates,candidates[1:]):
        require(previous[1]<=following[0] and previous[0]!=following[0],'ambiguous or overlapping predecessor sessions')
    _,_,run,job,is_bootstrap=candidates[-1]
    return {'run_id':run['id'],'run_attempt':run['run_attempt'],'producer_sha':run['head_sha'],
            'is_bootstrap':is_bootstrap,'session_started_at':job['started_at'],'session_completed_at':job['completed_at']}

def _same_origin(auth,o):
    return isinstance(o,dict) and set(o)==PRIVATE_ORIGIN_FIELDS and all(isinstance(o[k],str) and o[k].isdigit() and int(o[k])>0 for k in ('run_id','run_attempt')) and auth.sha40(o['producer_sha']) and auth.positive(o['artifact_id']) and auth.hash64(o['artifact_sha256']) and isinstance(o['completed_at'],str)

def authenticate_predecessor(auth,gate,identity,*,fetch,download,token,expected_base,expected_catalog,now=None):
    """Authenticate completed generic predecessor and exact starting overlay.

    If a required review is pending, original auth raises: retain the
    predecessor as the blocker and never fall back to an earlier success.
    """
    require(identity.get('is_bootstrap') is False and auth.hash64(expected_base) and auth.hash64(expected_catalog),
            'legacy bootstrap must use separately reviewed exact original path')
    run_id,attempt,producer=identity['run_id'],identity['run_attempt'],identity['producer_sha']
    require(attempt==1,'generic replay does not accept rerun artifacts')
    now=now or datetime.now(timezone.utc)
    run=fetch(f'{auth.ROOT}/actions/runs/{run_id}',token)
    ctx,start,end=auth.run_context(run,run_id,attempt,producer)
    job=_jobs(auth,run,fetch,token);job_start,job_end=_window(auth,job)
    require(job['status']=='completed' and job_start==auth.stamp(identity['session_started_at'])
            and job_end==auth.stamp(identity['session_completed_at']) and start<=job_start<=job_end<=end,
            'selected predecessor session changed')
    marker_start,marker_end=_window(auth,_step(job,MARKER,'success'))
    cpu_start,cpu_end=_window(auth,_step(job,CPU,'success'))
    export_start,export_end=_window(auth,_step(job,EXPORT,'success'))
    upload_start,upload_end=_window(auth,_step(job,UPLOAD,'success'))
    require(job_start<=marker_start<=marker_end<=cpu_start<=cpu_end<=export_start<=export_end<=upload_start<=upload_end<=job_end,
            'native clock/transport/export step order mismatch')
    for step in NO_RENT:_step(job,step,'skipped')
    cache={}
    def cached(ident,secret):
        if ident not in cache:cache[ident]=download(ident,secret)
        return cache[ident]
    artifacts=auth.artifact_index(fetch,token,run_id,producer,start,end,now)
    require(auth.RECEIPTS in artifacts,'missing predecessor protected receipt')
    art=artifacts[auth.RECEIPTS]
    require(upload_start<=auth.stamp(art['created_at'])<=upload_end,'receipt archive outside actual upload step')
    pre=auth.original_files(art,cached,token,{'preflight-summary.json':auth.MAX_SUMMARY})['preflight-summary.json']
    context=pre.get('native_continuation_context')
    require(isinstance(context,dict) and set(context)==CONTEXT_FIELDS and context['protocol']==CONTEXT_PROTOCOL
            and noauthority(context) and context['context']==ctx and context['base_fingerprint']==expected_base
            and context['catalog_fingerprint']==expected_catalog and pre.get('native_only') is True
            and context['ledger_fingerprint']==pre.get('ledger_fingerprint')
            and context['transport_checkpoint_fingerprint']==pre.get('native_transport_checkpoint_fingerprint')
            and all(auth.hash64(context[k]) for k in ('ledger_fingerprint','bundle_fingerprint','transport_checkpoint_fingerprint'))
            and type(context['generation']) is int and context['generation']>=0,'invalid protected native selection context')
    selected=auth.stamp(context['selection_at'])
    require(selected.strftime('%Y-%m-%dT%H:%M:%SZ')==context['selection_at'] and cpu_start<=selected<=cpu_end,'original selection clock outside actual CPU step')
    packet=auth.authenticate(gate,run_id,attempt,producer,token,fetch=fetch,download=cached,now=now,require_transport=True,allow_pending=True)
    receipt=packet['transport']['receipt']
    require(receipt['ledger_fingerprint']==context['ledger_fingerprint'] and receipt['catalog_fingerprint']==expected_catalog
            and receipt['bundle_fingerprint']==context['bundle_fingerprint'],'transport and starting context disagree')
    for lane in ('source','frame'):
        if packet[lane] is not None:require(selected<=auth.stamp(packet[lane]['request']['issued_at']),
                                             'review request predates selection')
    for hold in packet.get('pending_reviews',[]):
        if hold['request_issued_at'] is not None:require(selected<=auth.stamp(hold['request_issued_at']),'pending request predates selection')
    if context['generation']==0:
        require(context['starting_overlay_fingerprint'] is None and context['starting_overlay_sha256'] is None
                and context['previous_origin'] is None and context['ledger_fingerprint']==expected_base,
                'invalid reviewed bootstrap starting state')
        previous=None
    else:
        previous=auth.original_files(art,cached,token,{'starting-overlay.json':MAX_OVERLAY})['starting-overlay.json']
        require(isinstance(previous,dict) and set(previous)==OVERLAY_FIELDS
                and previous['protocol']=='gb2_native_scheduling_overlay_v1'
                and previous['authority']=='SCHEDULING_ONLY_REQUIRES_PROTECTED_CANONICAL_PREDECESSOR'
                and noauthority(previous) and previous['generation']==context['generation']
                and previous['base_sha256']==expected_base and previous['catalog_sha256']==expected_catalog
                and previous['state_sha256']==context['ledger_fingerprint'] and _same_origin(auth,previous['origin'])
                and previous['origin']==context['previous_origin'] and previous['origin']['run_id']!=ctx['GITHUB_RUN_ID']
                and auth.stamp(previous['origin']['completed_at'])<=selected
                and gate.fingerprint(previous)==context['starting_overlay_fingerprint']
                and hashlib.sha256(json.dumps(previous,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()==context['starting_overlay_sha256'],
                'starting overlay and exact protected input mismatch')
    return {'packet':packet,'starting_overlay':previous,'starting_state_fingerprint':context['ledger_fingerprint'],
            'starting_overlay_fingerprint':context['starting_overlay_fingerprint'],
            'starting_overlay_sha256':context['starting_overlay_sha256'],'selection_at':context['selection_at'],
            'origin':packet['transport']['origin']}
