import {createHash} from 'node:crypto';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {assignmentStatus, dirStore, gitStore, takeLease, unfinished, freshScheduledLedger} from '../scripts/engineering-trial.mts';
import {ADJUDICATION_DELAY_MS} from '../server/domain/engineeringTrial.mts';
const root=path.join(import.meta.dirname,'..');
test('requires private storage and an untouched scheduled ledger',()=>{
  const result=spawnSync(process.execPath,['scripts/engineering-trial.mts','status'],{cwd:root,encoding:'utf8',env:{PATH:process.env.PATH}});
  assert.equal(result.status,1);
  assert.match(result.stdout,/requires verified private/);
  assert.equal(freshScheduledLedger(null),false);
  assert.equal(freshScheduledLedger({ownerDigests:['test'],requirements:[{text:'ordinary work'}]}),false);
  assert.equal(ADJUDICATION_DELAY_MS,86400000);
});
test('one V4 carrier recovers an expired legacy checkpoint and rejects a replaced version',t=>{
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'v4-recovery-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const work=path.join(dir,'work'), remote=path.join(dir,'records.git');
  fs.mkdirSync(work);
  const env={PATH:process.env.PATH,HOME:dir,FINISH_JOB_ROOT:work,CODEX_THREAD_ID:'test-carrier',
    FINISH_JOB_STOP_DRIVER:'codex',GIT_AUTHOR_NAME:'test',GIT_AUTHOR_EMAIL:'test@example.invalid',
    GIT_COMMITTER_NAME:'test',GIT_COMMITTER_EMAIL:'test@example.invalid'};
  const git=(...args)=>{const r=spawnSync('git',args,{cwd:work,env,encoding:'utf8'});assert.equal(r.status,0,r.stderr)};
  git('init','--bare',remote);git('init','-b','v4');git('remote','add','origin',remote);git('commit','--allow-empty','-m','fixture');
  const s=gitStore(work),now=Date.now(),at=new Date(now-10000).toISOString();
  const key='continuations/test-origin.json';
  const checkpoint={id:'saved',at,owner:[{at,text:'Complete test assignment'}],repo:'fixture/legacy',
    requirements:[{id:'R1',text:'Complete test assignment',source:'owner test'}]};
  s.put(key,JSON.stringify({origin:'test-origin',checkpoint,leases:[{session:'test-origin',at,until:new Date(now-500).toISOString()}]}),'fixture');
  assert.equal(assignmentStatus(s,now)[0].state,'INTERRUPTED');
  const [job]=unfinished(s,now);
  const acquire=session=>takeLease(s,job.origin,session,now,new Date(now).toISOString(),undefined,job.claimId,job.recordVersion);
  assert.ok(acquire('test-carrier'));
  assert.equal(acquire('other'),null);
  const init=()=>spawnSync(process.execPath,[path.join(root,'.claude/hooks/finish-job.mjs'),'init','--continuation'],{cwd:work,env,encoding:'utf8'});
  const r=init();assert.equal(r.status,0,r.stdout+r.stderr);
  const l=JSON.parse(fs.readFileSync(path.join(work,'.claude/finish-job/test-carrier.json')));
  assert.equal(l.continuation.origin,job.origin);
  assert.equal(l.continuation.claimId,checkpoint.id);
  assert.equal(l.requirements[0].id,'R1');
  const changed=JSON.parse(s.get(key));changed.checkpoint.owner[0].text='replaced';
  s.put(key,JSON.stringify(changed),'simulate change');
  const stale=init();assert.equal(stale.status,1);assert.match(stale.stdout,/version is no longer available/);
});
test('ordinary V4 sessions stay untouched and a mismatched Codex session cannot finish',()=>{
  const hook=path.join(root,'.codex/hooks/finish-job.mjs');
  const event=JSON.stringify({hook_event_name:'Stop',session_id:'other'});
  const run=enabled=>spawnSync(process.execPath,[hook],{cwd:root,encoding:'utf8',input:event,
    env:{PATH:process.env.PATH,CODEX_THREAD_ID:'fixture',ENGINEERING_TRIAL_CHECKPOINTS:enabled}});
  assert.equal(run('0').stdout,'');
  assert.equal(JSON.parse(run('1').stdout).decision,'block');
});

test('continue refuses a mismatched or expired interrupted renewal before changing the lease', t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'renewal-test-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const records = path.join(dir, 'records');
  const s = dirStore(records);
  const key = 'continuations/origin.json';
  const at = new Date(Date.now() - 1000).toISOString();
  const checkpoint = { id: 'saved', at, owner: [{ at, text: 'Task' }], requirements: [] };
  const lease = { session: 'worker', at, until: new Date(Date.now() + 3600000).toISOString(),
    checkpointId: checkpoint.id, checkpointVersion: createHash('sha256').update(JSON.stringify(checkpoint)).digest('hex') };
  const ledgerFile = path.join(dir, '.claude/finish-job/worker.json');
  fs.mkdirSync(path.dirname(ledgerFile), { recursive: true });
  const run = (claimId, until, checkpointVersion = lease.checkpointVersion) => {
    fs.writeFileSync(ledgerFile, JSON.stringify({ continuation: { origin: 'origin', claimId } }));
    const raw = JSON.stringify({ origin: 'origin', checkpoint, leases: [{ ...lease, until, checkpointVersion }] });
    s.put(key, raw, 'fixture');
    const result = spawnSync(process.execPath, ['--input-type=module', '-e',
      `import {main} from ${JSON.stringify(path.join(root, 'scripts/engineering-trial.mts'))};
       const result = main(['continue', 'origin']);
       console.log(result.out);
       process.exitCode = result.code;`], {
      cwd: dir, encoding: 'utf8',
      env: { PATH: process.env.PATH, HOME: dir, CODEX_THREAD_ID: 'worker', ENGINEERING_TRIAL_STORE: records },
    });
    return { result, raw };
  };
  for (const [id, until] of [['wrong', lease.until], ['saved', at], ['saved', 'invalid']]) {
    const { result, raw } = run(id, until);
    assert.equal(result.status, 1, result.stdout + result.stderr);
    assert.match(result.stdout, /renewal requires the live lease/);
    assert.equal(s.get(key), raw);
  }
  const stale = run('saved', lease.until, 'replaced');
  assert.equal(stale.result.status, 1, stale.result.stdout + stale.result.stderr);
  assert.equal(s.get(key), stale.raw);
  const { result } = run('saved', lease.until);
  assert.equal(result.status, 0, result.stdout + result.stderr);
  const saved = JSON.parse(s.get(key));
  assert.deepEqual(saved.checkpoint, checkpoint);
  assert.equal(saved.leases.length, 1);
  assert.equal(saved.leases[0].at, at);
  assert.ok(Date.parse(saved.leases[0].until) > Date.parse(lease.until));
});

test('heartbeat preserves rejected-claim lineage separately from the checkpoint ID', async t => {
  const { writeCheckpoint } = await import('../scripts/engineering-trial.mts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'rejected-renewal-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const s = dirStore(dir);
  const key = 'continuations/origin.json';
  const at = new Date().toISOString();
  const owner = [{ at, text: 'Fix rejection' }];
  const requirements = [{ id: 'R1', text: owner[0].text, source: 'owner fixture' }];
  assert.ok(writeCheckpoint(s, { sessionId: 'origin', requirements }, owner, null, at));
  const record = JSON.parse(s.get(key));
  record.leases.push({ session: 'worker', at, until: new Date(Date.parse(at) + 3600000).toISOString(),
    rejectedClaimId: 'rejected' });
  const raw = JSON.stringify(record);
  s.put(key, raw, 'fixture');
  const later = new Date(Date.parse(at) + 1000).toISOString();
  const ledger = claimId => ({ sessionId: 'worker', continuation: { origin: 'origin', claimId }, requirements });
  assert.equal(writeCheckpoint(s, ledger(record.checkpoint.id), owner, null, later), false);
  assert.equal(s.get(key), raw);
  assert.ok(writeCheckpoint(s, ledger('rejected'), owner, null, later));
  const saved = JSON.parse(s.get(key));
  assert.equal(saved.checkpoint.id, record.checkpoint.id);
  assert.equal(saved.leases.at(-1).rejectedClaimId, 'rejected');
});
for(const checkpointId of ['origin-checkpoint','saved']) test(checkpointId+' V4 heartbeat preserves the assigned repository and only accepts its exact terminal target',async t=>{
  const {dirStore,writeCheckpoint,claimFrom,admitClaim}=await import('../scripts/engineering-trial.mts');
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'target-test-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const s=dirStore(dir),key='continuations/origin.json',at=new Date().toISOString();
  const owner=[{at,text:'Verify original target'}],requirements=[{id:'R1',text:owner[0].text,source:'owner fixture'}];
  const target={repo:'fixture/V5',branch:'goal-v5',headSha:'a'.repeat(40)};
  const checkpoint={id:checkpointId,at,owner,requirements,...target};
  s.put(key,JSON.stringify({origin:'origin',checkpoint,leases:[{session:'worker',at,until:new Date(Date.now()+3600000).toISOString(),checkpointId:checkpoint.id,checkpointVersion:createHash('sha256').update(JSON.stringify(checkpoint)).digest('hex')}]}),'fixture');
  const ledger={sessionId:'worker',continuation:{origin:'origin',claimId:checkpoint.id},requirements,lastCheck:{word:'DONE'}};
  const carrier={repo:'fixture/V4',branch:'supervisor-v4',head:'b'.repeat(40),canonical:'main',canonicalHead:null};
  assert.ok(writeCheckpoint(s,ledger,owner,carrier,at));
  const beforeRenewal = s.get(key);
  const later=new Date(Date.parse(at)+1000).toISOString();
  assert.ok(writeCheckpoint(s,ledger,owner,carrier,later));
  const current = s.get(key);
  const intermediate = new Date(Date.parse(at) + 500).toISOString();
  const retry = {
    ...s,
    update(_path, _message, next) {
      assert.ok(next(beforeRenewal));
      return s.update(key, 'retry delayed checkpoint', next);
    },
  };
  assert.equal(writeCheckpoint(retry,ledger,owner,carrier,intermediate),false);
  assert.equal(s.get(key),current);
  const future = new Date(Date.parse(at) + 2000).toISOString();
  assert.equal(writeCheckpoint(s,{...ledger,continuation:{origin:'origin',claimId:'wrong'}},owner,carrier,future),false);
  assert.equal(s.get(key),current);
  const expiry = JSON.parse(current).leases.at(-1).until;
  assert.equal(writeCheckpoint(s,ledger,owner,carrier,future,()=>expiry),false);
  assert.equal(s.get(key),current);
  const {checkpoint:saved,leases}=JSON.parse(s.get(key));
  assert.equal(saved.id,checkpointId);
  assert.equal(leases.at(-1).checkpointId,checkpointId);
  assert.equal(leases.at(-1).checkpointVersion,createHash('sha256').update(JSON.stringify(saved)).digest('hex'));
  for(const [k,v] of Object.entries(target))assert.equal(saved[k],v);
  const claim=claimFrom(ledger,owner,carrier,later);
  const admit=c=>admitClaim(s,c,[],null,()=>later,true);
  for(const wrong of [claim,{...claim,...target,branch:'other'},{...claim,...target,headSha:carrier.head}])
    assert.equal(admit(wrong),null);
  assert.equal(s.get('claims/'+claim.id+'/claim.json'),null);
  assert.ok(admit({...claim,...target,canonicalBranch:'production'}));
  assert.equal(JSON.parse(s.get('claims/'+claim.id+'/claim.json')).repo,target.repo);
});

test('capture opens the assigned checkout and ignores the target tuple in stdin',async t=>{
  const {dirStore,evidenceCheckout}=await import('../scripts/engineering-trial.mts');
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'v4-checkout-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const cwd=path.join(dir,'target');
  fs.mkdirSync(cwd);
  const git=(...args)=>{
    const r=spawnSync('git',args,{cwd,encoding:'utf8',env:{PATH:process.env.PATH,HOME:dir}});
    assert.equal(r.status,0,r.stderr);
    return r.stdout.trim();
  };
  git('init','-b','production');
  git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-m','target');
  const head=git('rev-parse','HEAD');
  git('remote','add','origin','https://github.com/fixture/V4.git');
  const env={PATH:process.env.PATH,HOME:dir,ENGINEERING_TRIAL_STORE:path.join(dir,'records'),
    ENGINEERING_TRIAL_TARGET_ROOT:cwd,CODEX_THREAD_ID:'fixture-worker',ENGINEERING_TRIAL_CHECKPOINTS:'1'};
  const s=dirStore(env.ENGINEERING_TRIAL_STORE);
  const at=new Date().toISOString(),owner=[{at,text:'Check fixture'}];
  const requirements=[{id:'R1',source:'owner fixture',text:owner[0].text}];
  const target={repo:'fixture/V5',branch:'production',headSha:head};
  const checkpoint={id:'saved',at,owner,requirements,...target,sourceRecord:{canonicalHead:head}};
  const key='continuations/fixture-origin.json';
  s.put(key,JSON.stringify({origin:'fixture-origin',checkpoint,leases:[{session:'fixture-worker',at,
    until:new Date(Date.now()+3600000).toISOString(),checkpointId:'saved',
    checkpointVersion:createHash('sha256').update(JSON.stringify(checkpoint)).digest('hex')}]}),'fixture');
  const capture=(gitInfo,returned=null,revision=git('rev-parse','HEAD'))=>spawnSync(process.execPath,['scripts/engineering-trial.mts','capture','--ledger','-',...(returned?[]:['--no-readings'])],
    {cwd:root,env,encoding:'utf8',input:JSON.stringify({sessionId:'fixture-worker',owner,requirements,
      continuation:{origin:'fixture-origin',claimId:'saved'},trial:{returned},lastCheck:{word:'DONE',revision,rows:[]},git:gitInfo})});
  const spoof={...target,head};
  const refused=()=>{const r=capture(spoof);assert.equal(r.status,1);assert.match(r.stdout,/claim refused:/);assert.deepEqual(s.list('claims'),[])};
  refused();
  git('remote','set-url','origin','git@github.com:fixture/V5.git');
  git('switch','-c','other');
  refused();
  git('switch','production');
  fs.writeFileSync(path.join(cwd,'dirty'),'x');
  refused();
  fs.unlinkSync(path.join(cwd,'dirty'));
  git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-m','unreviewed');
  refused();
  git('reset','--soft',head);
  const originalRoot=process.env.ENGINEERING_TRIAL_TARGET_ROOT;
  try {
    process.env.ENGINEERING_TRIAL_TARGET_ROOT=cwd;
    const original=JSON.parse(s.get(key));
    const inspect=(record,session='fixture-worker')=>evidenceCheckout(record,session,()=>null);
    assert.equal(inspect(original).head,head);
    assert.equal(inspect(original,'other'),null);
    assert.equal(inspect({...original,leases:[]}),null);
    assert.equal(inspect({...original,checkpoint:{...checkpoint,id:'changed'}}),null);
    assert.equal(inspect({...original,checkpoint:{...checkpoint,requirements:[]}}),null);
    assert.equal(inspect({...original,leases:[{...original.leases[0],until:at}]}),null);
  } finally {
    if(originalRoot===undefined) delete process.env.ENGINEERING_TRIAL_TARGET_ROOT;
    else process.env.ENGINEERING_TRIAL_TARGET_ROOT=originalRoot;
  }
  for(const revision of [null,'a'.repeat(40)]) {
    assert.match(capture(null,null,revision).stdout,/evidence revision differs/);
    assert.deepEqual(s.list('claims'),[]);
  }
  const r=capture({repo:'fixture/V4',branch:'carrier',head:'b'.repeat(40)});
  assert.equal(r.status,0,r.stdout+r.stderr);
  const [id]=s.list('claims');
  assert.equal(JSON.parse(s.get('claims/'+id+'/claim.json')).repo,target.repo);
  assert.equal(JSON.parse(s.get(key)).checkpoint.headSha,head);
  assert.equal(capture(null).status,0);
  assert.deepEqual(s.list('claims'),[id]);
  const readings=spawnSync(process.execPath,['scripts/engineering-trial.mts','readings',id],
    {cwd:root,encoding:'utf8',env:{...env,CODEX_THREAD_ID:'fixture-reader',ENGINEERING_TRIAL_TARGET_ROOT:dir}});
  assert.match(readings.stdout,/readings refused: claim checkout mismatch/);
  assert.deepEqual(JSON.parse(s.get('claims/'+id+'/readings.json')),[]);

  // Separate temporary registered fixture. Neither git nor gh contacts a remote.
  env.ENGINEERING_TRIAL_STORE=path.join(dir,'correction');
  const store=dirStore(env.ENGINEERING_TRIAL_STORE);
  const repo={full_name:'Peyday007/V5'};
  git('remote','set-url','origin','https://github.com/'+repo.full_name+'.git');
  const registered={...checkpoint,repo:repo.full_name};
  const lease={session:'fixture-worker',at,until:new Date(Date.now()+3600000).toISOString(),checkpointId:'saved',
    checkpointVersion:createHash('sha256').update(JSON.stringify(registered)).digest('hex')};
  store.put(key,JSON.stringify({origin:'fixture-origin',checkpoint:registered,leases:[lease]}),'fixture');
  assert.equal(capture(null).status,0);
  const [prior]=store.list('claims');
  const returned={claimId:prior};
  const verdict={...returned,word:'REJECT',judgeSession:'fixture-reader',at:new Date().toISOString()};
  const commit=(...args)=>git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid',...args);
  git('switch','-c','correction');
  commit('commit','--allow-empty','-m','correction');
  const feature=git('rev-parse','HEAD');
  git('switch','production');
  commit('merge','--no-ff','-m','merge','correction');
  const merge=git('rev-parse','HEAD');
  const merged_at=new Date().toISOString();
  const responses={
    ['compare/'+head+'...'+merge]:{status:'ahead',base_commit:{sha:head},merge_base_commit:{sha:head}},
    ['commits/'+merge]:{sha:merge,parents:[{sha:head},{sha:feature}]},
    'pulls/12':{number:12,merged:true,merged_at,merge_commit_sha:merge,user:{login:'fixture'},
      base:{repo,ref:'production'},head:{repo,sha:feature}},
    'pulls/12/reviews?per_page=100':[{id:1,user:{login:'tonycapecod'},commit_id:feature,state:'APPROVED',submitted_at:merged_at}],
    'branches/production':{name:'production',protected:true,commit:{sha:merge}}};
  env.PATH=dir;
  env.ENGINEERING_TRIAL_CORRECTION_PR='12';
  fs.symlinkSync(spawnSync('which',['git'],{encoding:'utf8'}).stdout.trim(),path.join(dir,'git'));
  const stub=path.join(dir,'gh');
  // The first branch response belongs to review verification. Change only the
  // later branch reading to simulate a production move while capturing evidence.
  const counter=path.join(dir,'branch-read');
  const installStub=(later)=>{
    fs.rmSync(counter,{force:true});
    fs.writeFileSync(stub,'#!'+process.execPath+'\n'+
      'const fs=require("node:fs"), data='+JSON.stringify(responses)+', counter='+JSON.stringify(counter)+';'+
      'const key=process.argv.at(-1).slice("repos/Peyday007/V5/".length);'+
      'if(key==="branches/production"){'+
        'if(fs.existsSync(counter)) data[key]='+JSON.stringify(later)+';'+
        'else fs.writeFileSync(counter,"read");}'+
      'console.log(JSON.stringify(data[key]??{}))',{mode:0o700});
  };
  const tip=responses['branches/production'];
  installStub(tip);
  assert.equal(capture(null,returned).status,1);
  assert.deepEqual(store.list('claims'),[prior]);
  store.put('claims/'+prior+'/verdict.json',JSON.stringify(verdict),'fixture');
  const before=store.get(key);
  for(const later of [{...tip,commit:{sha:feature}},{...tip,protected:false},{...tip,name:'other'},{}]){
    installStub(later);
    const failed=capture(null,returned);
    assert.equal(failed.status,1,failed.stdout+failed.stderr);
    assert.match(failed.stdout,/protected production tip/);
    assert.equal(store.get(key),before);
    assert.deepEqual(store.list('claims'),[prior]);
  }
  installStub(tip);
  const corrected=capture(null,returned);
  assert.equal(corrected.status,0,corrected.stdout+corrected.stderr);
  const published=store.get(key);
  const next=JSON.parse(published).terminalClaim.id;
  assert.equal(JSON.parse(store.get('claims/'+next+'/claim.json')).headSha,merge);
  assert.equal(JSON.parse(store.get('claims/'+next+'/readings.json')).at(-1).value.reviewedHead,feature);
  fs.unlinkSync(stub);
  assert.equal(capture(null,returned).status,0);
  assert.equal(store.get(key),published);
  assert.equal(store.list('claims').length,2);
});

test('review must cover the actual second parent of the protected production merge',async()=>{
  const {reviewedMerge}=await import('../scripts/engineering-trial-target.mjs');
  const base='a'.repeat(40),head='b'.repeat(40),feature='c'.repeat(40);
  const target={repo:'Peyday007/V5',branch:'production',headSha:base,sourceRecord:{canonicalHead:base}};
  const repo={full_name:target.repo};
  const data={branch:{name:'production',protected:true,commit:{sha:head}},
    compare:{status:'ahead',base_commit:{sha:base},merge_base_commit:{sha:base}},
    commit:{sha:head,parents:[{sha:base},{sha:feature}]},
    pr:{number:12,merged:true,merged_at:'2026-01-01T02:00:00Z',merge_commit_sha:head,user:{login:'author'},
      base:{ref:'production',repo},head:{repo,sha:feature}},
    reviews:[{id:1,user:{login:'tonycapecod'},state:'APPROVED',commit_id:feature,submitted_at:'2026-01-01T01:00:00Z'}]};
  assert.equal(reviewedMerge(target,head,12,data).reviewedHead,feature);
  for(const edit of [
    d=>d.branch.protected=false,d=>d.branch.commit.sha=feature,d=>d.compare.status='diverged',
    d=>d.compare.merge_base_commit.sha=feature,d=>d.pr.merged=false,d=>d.pr.number=14,
    d=>d.pr.base.ref='main',d=>d.pr.head.repo={full_name:'other/V5'},d=>d.pr.merge_commit_sha=feature,
    d=>d.commit.parents[1].sha=base,d=>d.reviews[0].commit_id=head,d=>d.reviews[0].user.login='author',
    d=>d.reviews[0].state='DISMISSED',d=>d.reviews.push({...d.reviews[0],state:'CHANGES_REQUESTED'}),
    d=>d.reviews=[],d=>d.reviews=Array(100).fill(d.reviews[0]),d=>d.pr.user.login='tonycapecod'
  ]){
    const d=structuredClone(data);
    edit(d);
    assert.equal(reviewedMerge(target,head,12,d),null,String(edit));
  }
});
