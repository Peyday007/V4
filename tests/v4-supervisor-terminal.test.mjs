import {createHash} from 'node:crypto';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
const root=path.join(import.meta.dirname,'..');
const sha=text=>createHash('sha256').update(text).digest('hex');

function fixture(t,{status='ACTIVE',supervised=true,registered=true}={}) {
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'v4-terminal-gate-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const carrier=path.join(dir,'carrier'), target=path.join(dir,'target'), records=path.join(dir,'records');
  fs.mkdirSync(carrier); fs.mkdirSync(target);
  for(const name of ['.claude','.codex','scripts','server']) fs.cpSync(path.join(root,name),path.join(carrier,name),{recursive:true});
  const env={PATH:process.env.PATH,HOME:dir,FINISH_JOB_ROOT:carrier,FINISH_JOB_STOP_DRIVER:'codex',
    CODEX_THREAD_ID:'fixture-worker',ENGINEERING_TRIAL_CHECKPOINTS:supervised?'1':'0',ENGINEERING_TRIAL_STORE:records,
    ENGINEERING_TRIAL_OFFLINE:'1',ENGINEERING_TRIAL_TARGET_ROOT:path.join(dir,'missing-target')};
  const git=(...args)=>{const r=spawnSync('git',args,{cwd:target,env,encoding:'utf8'});assert.equal(r.status,0,r.stderr);return r.stdout.trim()};
  git('init','-b','production');git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-m','fixture');
  git('remote','add','origin','https://github.com/fixture/V5.git'); const head=git('rev-parse','HEAD');
  const now=Date.now(), at=new Date(now).toISOString(), owner=[{at,text:'Fixture owner assignment'}];
  const requirements=[{id:'R1',text:owner[0].text,source:'owner '+at}];
  const checkpoint={id:'saved-checkpoint',at,owner,requirements,repo:'fixture/V5',branch:'production',headSha:head,...(registered?{sourceRecord:{canonicalHead:head}}:{})};
  const record={origin:'fixture-origin',checkpoint,leases:[{session:'fixture-worker',at,until:new Date(now+5*3600000).toISOString(),checkpointId:checkpoint.id,checkpointVersion:sha(JSON.stringify(checkpoint))}]};
  const rec=path.join(records,'continuations','fixture-origin.json'); fs.mkdirSync(path.dirname(rec),{recursive:true});fs.writeFileSync(rec,JSON.stringify(record));
  fs.writeFileSync(path.join(carrier,'fixture-proof.txt'),'fixture evidence');
  const ledgerPath=path.join(carrier,'.claude/finish-job/fixture-worker.json');fs.mkdirSync(path.dirname(ledgerPath),{recursive:true});
  const ledger={version:1,sessionId:'fixture-worker',createdAt:at,status,checks:0,cache:{},autoMarks:{},same:0,
    ...(supervised?{continuation:{origin:'fixture-origin',claimId:checkpoint.id,owner}}:{}),ownerDigests:[sha(owner[0].text)],
    requirements:[{...requirements[0],evidence:[{kind:'file',path:'fixture-proof.txt',contains:'fixture evidence'}],wait:null,block:null}],
    lastCheck:{word:'DONE',at,rows:[{id:'R1',status:'done',detail:'fixture-proof.txt present'}]},trial:{captured:[]}};
  const read=()=>JSON.parse(fs.readFileSync(ledgerPath));
  const write=x=>fs.writeFileSync(ledgerPath,JSON.stringify(x));
  write(ledger);
  const run=(mode)=>spawnSync(process.execPath,mode==='check'?['.claude/hooks/finish-job.mjs','check']:['.codex/hooks/finish-job.mjs'],
    {cwd:carrier,env,encoding:'utf8',input:mode==='stop'?JSON.stringify({hook_event_name:'Stop',session_id:'fixture-worker'}):undefined});
  const claims=()=>fs.existsSync(path.join(records,'claims'))?fs.readdirSync(path.join(records,'claims')):[];
  return {env,target,carrier,rec,read,write,run,claims,records,now};
}
test('explicit CLI candidate DONE remains ACTIVE and nonzero when terminal publication fails; recovers once target is valid',t=>{
  const f=fixture(t); const before=fs.readFileSync(f.rec);
  const failed=f.run('check');assert.equal(failed.status,1,failed.stdout+failed.stderr);
  assert.match(failed.stdout,/^FINISH-JOB CONTINUE/);assert.match(failed.stdout,/TRIAL-CAPTURE.*NOT DONE/);
  assert.equal(f.read().status,'ACTIVE');assert.deepEqual(f.claims(),[]);assert.deepEqual(fs.readFileSync(f.rec),before);
  f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  const repaired=f.run('check');assert.equal(repaired.status,0,repaired.stdout+repaired.stderr);
  assert.match(repaired.stdout,/^FINISH-JOB DONE/);assert.equal(f.read().status,'DONE');assert.equal(f.claims().length,1);
  const claimPath=path.join(f.records,'claims',f.claims()[0],'claim.json'), saved=fs.readFileSync(claimPath);
  const again=f.run('check');assert.equal(again.status,0,again.stdout+again.stderr);
  assert.equal(f.claims().length,1);assert.deepEqual(fs.readFileSync(claimPath),saved);
});
test('normal native Stop and old locally DONE fast path refuse an absent durable capture',t=>{
  for(const status of ['ACTIVE','DONE']){
    const f=fixture(t,{status});const r=f.run('stop');
    assert.equal(r.status,0,r.stderr);const got=JSON.parse(r.stdout);
    assert.equal(got.decision,'block');assert.match(got.reason,/NOT DONE/);
    assert.equal(f.read().status,'ACTIVE');assert.deepEqual(f.claims(),[]);
    f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
    const repaired=f.run('stop');assert.deepEqual(JSON.parse(repaired.stdout),{},repaired.stdout+repaired.stderr);
    assert.deepEqual(f.read().status,'DONE');assert.equal(f.claims().length,1);
  }
});
test('capped capture failures cannot release a stop; after cooldown one attempt recovers and stale local receipt cannot mask failed re-read',t=>{
  const f=fixture(t);
  for(let i=0;i<5;i++) assert.equal(JSON.parse(f.run('stop').stdout).decision,'block');
  assert.equal(f.read().status,'ACTIVE');assert.deepEqual(f.claims(),[]);
  assert.equal(Object.values(f.read().trial.attempts)[0],3);
  f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  assert.equal(JSON.parse(f.run('stop').stdout).decision,'block');assert.deepEqual(f.claims(),[]);
  f.env.FINISH_JOB_NOW=new Date(f.now+11*60000).toISOString();
  const r=f.run('stop');assert.deepEqual(JSON.parse(r.stdout),{},r.stdout+r.stderr);
  assert.equal(f.read().status,'DONE');assert.equal(f.claims().length,1);
  const claim=path.join(f.records,'claims',f.claims()[0],'claim.json');
  const saved=fs.readFileSync(claim);
  const repeat=f.run('stop');assert.deepEqual(JSON.parse(repeat.stdout),{});assert.deepEqual(fs.readFileSync(claim),saved);assert.equal(f.claims().length,1);
  f.env.ENGINEERING_TRIAL_TARGET_ROOT=path.join(f.target,'missing');
  const cached=f.run('stop');assert.equal(JSON.parse(cached.stdout).decision,'block');
  assert.equal(f.read().status,'ACTIVE');assert.equal(f.claims().length,1);assert.deepEqual(fs.readFileSync(claim),saved);
});
test('ordinary checkpoint-disabled native Stop remains inactive',t=>{
  const f=fixture(t,{status:'DONE',supervised:false});
  assert.equal(f.run('stop').stdout,'');assert.equal(f.read().status,'DONE');
});

test('stale closed continuation missing a terminal check is reclassified ACTIVE and refused',t=>{
  for(const invalid of [null,{word:'CONTINUE',rows:[]},{word:'BLOCKED',rows:[]}]){
    const f=fixture(t,{status:'DONE'});
    const ledger=f.read(); ledger.lastCheck=invalid; f.write(ledger);
    assert.equal(JSON.parse(f.run('stop').stdout).decision,'block');
    assert.equal(f.read().status,'ACTIVE');
    assert.deepEqual(f.claims(),[]);
  }
});

test('opted-in legacy continuation terminal re-read cannot move its claim time or replace evidence',t=>{
  const f=fixture(t,{registered:false});
  f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  assert.deepEqual(JSON.parse(f.run('stop').stdout),{});
  const claim=path.join(f.records,'claims',f.claims()[0],'claim.json');
  const prior=fs.readFileSync(claim);
  assert.deepEqual(JSON.parse(f.run('stop').stdout),{});
  assert.deepEqual(fs.readFileSync(claim),prior);
  fs.writeFileSync(path.join(f.carrier,'replacement-proof.txt'),'fixture evidence');
  const ledger=f.read(); ledger.requirements[0].evidence[0].path='replacement-proof.txt'; f.write(ledger);
  const changed=f.run('stop');
  assert.equal(JSON.parse(changed.stdout).decision,'block');
  assert.equal(f.read().status,'ACTIVE');assert.equal(f.claims().length,1);
  assert.deepEqual(fs.readFileSync(claim),prior);
});

test('old locally DONE candidate cannot mint a first claim from proof that no longer passes',t=>{
  const f=fixture(t,{status:'DONE'});f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  fs.unlinkSync(path.join(f.carrier,'fixture-proof.txt'));
  const stopped=f.run('stop');assert.equal(JSON.parse(stopped.stdout).decision,'block');
  assert.equal(f.read().status,'ACTIVE');assert.deepEqual(f.claims(),[]);
});
test('unchanged command proof revalidates its exact durable receipt, while disappeared command proof cannot release',t=>{
  const f=fixture(t);f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  fs.writeFileSync(path.join(f.carrier,'verify-fixture.mjs'),"import assert from 'node:assert/strict';import fs from 'node:fs';assert.equal(fs.readFileSync('fixture-proof.txt','utf8'),'fixture evidence');");
  const ledger=f.read();ledger.requirements[0].evidence=[{kind:'cmd',run:'node verify-fixture.mjs'}];f.write(ledger);
  const first=f.run('stop');assert.deepEqual(JSON.parse(first.stdout),{},first.stdout+first.stderr);
  const claim=path.join(f.records,'claims',f.claims()[0],'claim.json'), prior=fs.readFileSync(claim);
  const second=f.run('stop');assert.deepEqual(JSON.parse(second.stdout),{},second.stdout+second.stderr);
  assert.equal(f.read().status,'DONE');assert.deepEqual(fs.readFileSync(claim),prior);
  fs.unlinkSync(path.join(f.carrier,'fixture-proof.txt'));
  const stale=f.run('stop');assert.equal(JSON.parse(stale.stdout).decision,'block',stale.stdout+stale.stderr);
  assert.equal(f.read().status,'ACTIVE');assert.equal(f.claims().length,1);assert.deepEqual(fs.readFileSync(claim),prior);
});
