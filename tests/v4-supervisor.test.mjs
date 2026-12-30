import {createHash} from 'node:crypto';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
import {assignmentStatus, gitStore, takeLease, unfinished, freshScheduledLedger} from '../scripts/engineering-trial.mts';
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
  const later=new Date(Date.parse(at)+1000).toISOString();
  assert.ok(writeCheckpoint(s,ledger,owner,carrier,later));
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
