import {createHash} from 'node:crypto';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawnSync} from 'node:child_process';
const root=path.join(import.meta.dirname,'..');
const sha=text=>createHash('sha256').update(text).digest('hex');

function fixture(t,{status='ACTIVE',supervised=true,registered=true,targetProof='fixture evidence'}={}) {
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'v4-terminal-gate-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const carrier=path.join(dir,'carrier'), target=path.join(dir,'target'), records=path.join(dir,'records');
  fs.mkdirSync(carrier); fs.mkdirSync(target);
  for(const name of ['.claude','.codex','scripts','server']) fs.cpSync(path.join(root,name),path.join(carrier,name),{recursive:true});
  const env={PATH:process.env.PATH,HOME:dir,FINISH_JOB_ROOT:carrier,FINISH_JOB_STOP_DRIVER:'codex',
    CODEX_THREAD_ID:'fixture-worker',ENGINEERING_TRIAL_CHECKPOINTS:supervised?'1':'0',ENGINEERING_TRIAL_STORE:records,
    ENGINEERING_TRIAL_OFFLINE:'1',GIT_ALLOW_PROTOCOL:'file',ENGINEERING_TRIAL_TARGET_ROOT:path.join(dir,'missing-target')};
  const git=(...args)=>{const r=spawnSync('git',args,{cwd:target,env,encoding:'utf8'});assert.equal(r.status,0,r.stderr);return r.stdout.trim()};
  const external=path.join(dir,'external-proof.txt'),marker=path.join(dir,'executed');
  fs.writeFileSync(external,'live');
  const probe=`import assert from 'node:assert/strict';import fs from 'node:fs';
    fs.writeFileSync(process.env.HOME+'/executed',process.cwd());
    assert.equal(fs.readFileSync('fixture-proof.txt','utf8'),'fixture evidence');
    assert.equal(fs.readFileSync(process.env.HOME+'/external-proof.txt','utf8'),'live');`;
  for(const cwd of [carrier,target]){
    fs.writeFileSync(path.join(cwd,'verify-fixture.mjs'),probe);
    fs.writeFileSync(path.join(cwd,'fixture-proof.txt'),cwd===target?targetProof:'fixture evidence');
  }
  fs.writeFileSync(path.join(target,'replacement-proof.txt'),'fixture evidence');
  fs.mkdirSync(path.join(target,'.github'));
  fs.writeFileSync(path.join(target,'.github/CANONICAL_BRANCH'),'production\n');
  git('init','-b','production');git('add','.');
  git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-m','fixture');
  git('remote','add','origin','https://github.com/fixture/V5.git'); const head=git('rev-parse','HEAD');
  git('update-ref','refs/remotes/origin/production',head);
  const now=Date.now(), at=new Date(now).toISOString(), owner=[{at,text:'Fixture owner assignment'}];
  const requirements=[{id:'R1',text:owner[0].text,source:'owner '+at}];
  const checkpoint={id:'saved-checkpoint',at,owner,requirements,repo:'fixture/V5',branch:'production',headSha:head,...(registered?{sourceRecord:{canonicalHead:head}}:{})};
  const record={origin:'fixture-origin',checkpoint,leases:[{session:'fixture-worker',at,until:new Date(now+5*3600000).toISOString(),checkpointId:checkpoint.id,checkpointVersion:sha(JSON.stringify(checkpoint))}]};
  const rec=path.join(records,'continuations','fixture-origin.json'); fs.mkdirSync(path.dirname(rec),{recursive:true});fs.writeFileSync(rec,JSON.stringify(record));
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
  return {env,target,carrier,rec,read,write,run,claims,records,now,external,marker,git,head};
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
  f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  const original=fs.readFileSync(f.rec), stale=JSON.parse(original);
  // Valid checkout, but the writer must refuse an unexpected previous terminal.
  stale.terminalClaim={id:'fixture-prior',session:'fixture-worker',at:stale.leases[0].at};
  fs.writeFileSync(f.rec,JSON.stringify(stale));
  for(let i=0;i<5;i++) assert.equal(JSON.parse(f.run('stop').stdout).decision,'block');
  assert.equal(f.read().status,'ACTIVE');assert.deepEqual(f.claims(),[]);
  assert.equal(Object.values(f.read().trial.attempts)[0],3);
  fs.writeFileSync(f.rec,original);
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
  const ledger=f.read(); ledger.requirements[0].evidence[0].path='replacement-proof.txt'; f.write(ledger);
  const changed=f.run('stop');
  assert.equal(JSON.parse(changed.stdout).decision,'block');
  assert.equal(f.read().status,'ACTIVE');assert.equal(f.claims().length,1);
  assert.deepEqual(fs.readFileSync(claim),prior);
});

test('old locally DONE candidate cannot mint a first claim from proof that no longer passes',t=>{
  const f=fixture(t,{status:'DONE',targetProof:'absent'});f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  const stopped=f.run('stop');assert.equal(JSON.parse(stopped.stdout).decision,'block');
  assert.equal(f.read().status,'ACTIVE');assert.deepEqual(f.claims(),[]);
});
test('unchanged command proof revalidates its exact durable receipt, while disappeared command proof cannot release',t=>{
  const f=fixture(t);f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  const ledger=f.read();ledger.requirements[0].evidence=[{kind:'cmd',run:'node verify-fixture.mjs'}];f.write(ledger);
  const first=f.run('stop');assert.deepEqual(JSON.parse(first.stdout),{},first.stdout+first.stderr);
  const claim=path.join(f.records,'claims',f.claims()[0],'claim.json'), prior=fs.readFileSync(claim);
  const second=f.run('stop');assert.deepEqual(JSON.parse(second.stdout),{},second.stdout+second.stderr);
  assert.equal(f.read().status,'DONE');assert.deepEqual(fs.readFileSync(claim),prior);
  assert.equal(fs.readFileSync(f.marker,'utf8'),fs.realpathSync(f.target));
  fs.unlinkSync(f.external);
  const stale=f.run('stop');assert.equal(JSON.parse(stale.stdout).decision,'block',stale.stdout+stale.stderr);
  assert.equal(f.read().status,'ACTIVE');assert.equal(f.claims().length,1);assert.deepEqual(fs.readFileSync(claim),prior);
});

test('carrier file and command cannot satisfy the same failing target evidence',t=>{
  const f=fixture(t,{targetProof:'unmet'});f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  const before=fs.readFileSync(f.rec);
  for(const ev of [{kind:'file',path:'fixture-proof.txt',contains:'fixture evidence'},{kind:'cmd',run:'node verify-fixture.mjs'}]){
    const ledger=f.read();ledger.requirements[0].evidence=[ev];f.write(ledger);
    const r=f.run('check');assert.equal(r.status,1,r.stdout+r.stderr);
    assert.equal(f.read().status,'ACTIVE');assert.deepEqual(f.claims(),[]);
    assert.deepEqual(fs.readFileSync(f.rec),before);
  }
  assert.equal(fs.readFileSync(f.marker,'utf8'),fs.realpathSync(f.target));
});

test('no evidence command runs on an absent, dirty or wrong repository checkout',t=>{
  const f=fixture(t);
  const ledger=f.read();ledger.requirements[0].evidence=[{kind:'cmd',run:'node verify-fixture.mjs'}];f.write(ledger);
  const refuse=()=>{
    const r=f.run('stop');assert.equal(JSON.parse(r.stdout).decision,'block',r.stdout+r.stderr);
    assert.equal(fs.existsSync(f.marker),false);assert.deepEqual(f.claims(),[]);
  };
  refuse();
  f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  const original=fs.readFileSync(f.rec), bad=JSON.parse(original);
  bad.leases[0].checkpointVersion='0'.repeat(64);
  fs.writeFileSync(f.rec,JSON.stringify(bad));refuse();fs.writeFileSync(f.rec,original);
  const dirty=path.join(f.target,'untracked');fs.writeFileSync(dirty,'dirty');refuse();fs.unlinkSync(dirty);
  f.git('remote','set-url','origin','https://github.com/fixture/V4.git');refuse();
  f.git('remote','set-url','origin','https://github.com/fixture/V5.git');
  const ok=f.run('stop');assert.deepEqual(JSON.parse(ok.stdout),{},ok.stdout+ok.stderr);
  assert.equal(fs.readFileSync(f.marker,'utf8'),fs.realpathSync(f.target));
});

test('same-number PR evidence follows the verified repository and its production branch',t=>{
  const f=fixture(t);f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  const dir=f.env.HOME, log=path.join(dir,'requests');
  f.env.PATH=dir+path.delimiter+f.env.PATH;
  f.env.FINISH_JOB_REPO='fixture/V4';
  const ledger=f.read();ledger.requirements[0].evidence=[{kind:'pr',pr:12}];f.write(ledger);
  fs.writeFileSync(path.join(dir,'gh'),'#!'+process.execPath+'\n'+`
    const fs=require('node:fs'), req=process.argv.at(-1);
    fs.appendFileSync(process.env.HOME+'/requests',req+'\\n');
    const merged=req==='repos/fixture/V4/pulls/12'||(req==='repos/fixture/V5/pulls/12'&&process.env.TARGET_MERGED==='1');
    console.log(JSON.stringify({number:12,state:merged?'closed':'open',merged_at:merged?'2026-01-01T00:00:00Z':null,
      base:{ref:'production'},merge_commit_sha:process.env.TARGET_MERGE_SHA||'${f.head}'}));`,{mode:0o700});
  const open=f.run('check');assert.equal(open.status,1,open.stdout+open.stderr);assert.deepEqual(f.claims(),[]);
  assert.match(fs.readFileSync(log,'utf8'),/^repos\/fixture\/V5\/pulls\/12$/m);
  f.env.TARGET_MERGED='1';
  // The remote advanced after admission. The later merge is on production
  // but absent from the assigned checkout, even with the same PR number.
  const later=f.git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
    'commit-tree','HEAD^{tree}','-p',f.head,'-m','later merge');
  f.git('update-ref','refs/remotes/origin/production',later);
  f.env.TARGET_MERGE_SHA=later;
  const wrong=f.run('check');assert.equal(wrong.status,1,wrong.stdout+wrong.stderr);
  assert.deepEqual(f.claims(),[]);
  delete f.env.TARGET_MERGE_SHA;
  const merged=f.run('check');assert.equal(merged.status,0,merged.stdout+merged.stderr);
  assert.equal(f.claims().length,1);assert.doesNotMatch(fs.readFileSync(log,'utf8'),/repos\/fixture\/V4\/pulls\/12/);
});

test('workflow evidence requires a successful target release job even when the run succeeded',t=>{
  const f=fixture(t);f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  const dir=f.env.HOME;
  f.env.PATH=dir+path.delimiter+f.env.PATH;
  f.env.FINISH_JOB_REPO='fixture/V4';
  const ledger=f.read();ledger.requirements[0].evidence=[{kind:'workflow',workflow:'deploy.yml',sha:f.head}];f.write(ledger);
  fs.writeFileSync(path.join(dir,'gh'),'#!'+process.execPath+'\n'+`
    const request=process.argv.at(-1);
    if(request==='repos/fixture/V5/actions/workflows/deploy.yml/runs?branch=production&per_page=30&head_sha=${f.head}' ||
       request==='repos/fixture/V5/actions/workflows/deploy.yml/runs?branch=production&per_page=30')
      console.log(JSON.stringify({workflow_runs:[33,32].map(id=>({id,head_sha:'${f.head}',head_branch:'production',
        path:'.github/workflows/deploy.yml',status:'completed',conclusion:'success'}))}));
    else if(request==='repos/fixture/V5/actions/runs/32/jobs')
      console.log(JSON.stringify({jobs:[{name:'Deploy to Fly',conclusion:'success'}]}));
    else if(request==='repos/fixture/V5/actions/runs/33/jobs')
      console.log(JSON.stringify({jobs:[{name:'Deploy to Fly',conclusion:process.env.RELEASE_RESULT||'skipped'}]}));
    else process.exit(1);`,{mode:0o700});
  const skipped=f.run('check');assert.equal(skipped.status,1,skipped.stdout+skipped.stderr);assert.deepEqual(f.claims(),[]);
  f.env.RELEASE_RESULT='success';
  const passed=f.run('check');assert.equal(passed.status,0,passed.stdout+passed.stderr);
  assert.equal(f.claims().length,1);
});

test('registered deployment proof cannot borrow a descendant release or select another SHA',t=>{
  const f=fixture(t); f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
  f.git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-m','later');
  const later=f.git('rev-parse','HEAD');
  f.git('reset','--hard',f.head);
  const dir=f.env.HOME;
  f.env.PATH=dir+path.delimiter+f.env.PATH;
  fs.writeFileSync(path.join(dir,'gh'),'#!'+process.execPath+'\n'+`
    const request=process.argv.at(-1);
    if(request==='repos/fixture/V5/actions/workflows/deploy.yml/runs?branch=production&per_page=30&head_sha=${f.head}' ||
       request==='repos/fixture/V5/actions/workflows/deploy.yml/runs?branch=production&per_page=30')
      console.log(JSON.stringify({workflow_runs:[{id:44,head_sha:'${later}',head_branch:'production',
        path:'.github/workflows/deploy.yml',status:'completed',conclusion:'success'}]}));
    else if(request==='repos/fixture/V5/actions/runs/44/jobs')
      console.log(JSON.stringify({jobs:[{name:'Deploy to Fly',conclusion:'success'}]}));
    else process.exit(1);`,{mode:0o700});
  for(const sha of [f.head,later]){
    const ledger=f.read();
    ledger.requirements[0].evidence=[{kind:'workflow',workflow:'deploy.yml',sha}];
    f.write(ledger);
    const check=f.run('check');
    assert.equal(check.status,1,check.stdout+check.stderr);
    assert.deepEqual(f.claims(),[]);
  }
});

test('supervised BLOCKED cannot release Stop without a durable receipt, including old locally BLOCKED ledgers',t=>{
  for(const status of ['ACTIVE','BLOCKED']){
    const f=fixture(t,{status});f.env.ENGINEERING_TRIAL_TARGET_ROOT=f.target;
    const ledger=f.read();ledger.requirements[0].evidence=[];
    ledger.requirements[0].block={code:'LEGAL_RISK',detail:'Fixture legal risk'};
    if(status==='BLOCKED') ledger.lastCheck={word:'BLOCKED',rows:[{id:'R1',status:'blocked',detail:'Fixture legal risk'}]};
    f.write(ledger);
    const original=fs.readFileSync(f.rec), prior=JSON.parse(original);
    prior.terminalClaim={id:'fixture-prior',session:'fixture-worker',at:prior.leases[0].at};
    fs.writeFileSync(f.rec,JSON.stringify(prior));const before=fs.readFileSync(f.rec);
    const failed=f.run('stop');assert.equal(JSON.parse(failed.stdout).decision,'block',failed.stdout+failed.stderr);
    const checked=f.run('check');assert.equal(checked.status,1,checked.stdout+checked.stderr);
    assert.match(checked.stdout,/^FINISH-JOB CONTINUE/);assert.match(checked.stdout,/TRIAL-CAPTURE.*NOT DONE/);
    assert.equal(f.read().status,'ACTIVE');assert.deepEqual(f.claims(),[]);
    assert.deepEqual(f.read().trial.captured,[]);assert.deepEqual(fs.readFileSync(f.rec),before);
    assert.match(f.read().trial.failed.why,/registered correction does not match/);
    fs.writeFileSync(f.rec,original);
    const repaired=f.run('stop');assert.deepEqual(JSON.parse(repaired.stdout),{},repaired.stdout+repaired.stderr);
    assert.equal(f.read().status,'BLOCKED');assert.equal(f.read().lastCheck.word,'BLOCKED');
    assert.equal(f.claims().length,1);
    const claim=path.join(f.records,'claims',f.claims()[0],'claim.json'), saved=fs.readFileSync(claim);
    assert.equal(JSON.parse(saved).word,'BLOCKED');
    const repeat=f.run('stop');assert.deepEqual(JSON.parse(repeat.stdout),{},repeat.stdout+repeat.stderr);
    assert.equal(f.read().status,'BLOCKED');assert.equal(f.claims().length,1);assert.deepEqual(fs.readFileSync(claim),saved);
    const expired=JSON.parse(fs.readFileSync(f.rec));expired.leases[0].checkpointVersion='0'.repeat(64);
    fs.writeFileSync(f.rec,JSON.stringify(expired));
    const stale=f.run('stop');assert.equal(JSON.parse(stale.stdout).decision,'block',stale.stdout+stale.stderr);
    assert.equal(f.read().status,'ACTIVE');assert.equal(f.claims().length,1);assert.deepEqual(fs.readFileSync(claim),saved);
  }
});
test('ordinary checkpoint-disabled BLOCKED retains its NOT DONE report and native inactivity',t=>{
  const f=fixture(t,{supervised:false});const ledger=f.read();ledger.requirements[0].evidence=[];
  ledger.requirements[0].block={code:'LEGAL_RISK',detail:'Fixture legal risk'};f.write(ledger);
  const check=f.run('check');assert.equal(check.status,1,check.stdout+check.stderr);
  assert.match(check.stdout,/^FINISH-JOB BLOCKED/);assert.equal(f.read().status,'BLOCKED');
  assert.deepEqual(f.claims(),[]);assert.equal(f.run('stop').stdout,'');
});
