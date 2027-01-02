import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {execFileSync, spawnSync} from 'node:child_process';
import {dirStore, unfinished, takeLease} from '../scripts/engineering-trial.mts';
import {newLedger} from '../.claude/hooks/finish-job.mjs';
import {grantStart} from '../scripts/v4-native-launch.mjs';
import {nativePrompt, eligible} from '../scripts/native-start.mjs';

const key = 'continuations/pilot.json';
const event = {type:'thread.started',thread_id:'worker'};
const revision = 'a'.repeat(40);
const at = '2026-01-01T00:00:00Z';
const record = {origin:'pilot',leases:[],checkpoint:{id:'saved',at,
  owner:[{at,text:'Original work'}],requirements:[{id:'R1',text:'Original work',source:'owner test'}]}};
function temp(t) {
  const d = fs.mkdtempSync(path.join(os.tmpdir(),'native-test-'));
  t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
  return d;
}
test('only the bound fresh native session can consume a private start once', t=>{
  const s = dirStore(temp(t));
  s.put(key,JSON.stringify(record),'fixture');
  const now = Date.now();
  const job = unfinished(s)[0];
  assert.equal(grantStart(s,job,{...event,type:'turn.started'},'1',revision),false);
  assert.equal(grantStart(s,job,event,'1',revision,()=>now),true);
  const pending = s.get(key);
  const [current] = unfinished(s);
  assert.equal(grantStart(s,current,{...event,thread_id:'other'},'1',revision),false);
  const ledger = newLedger('worker',[{at,text:nativePrompt('pilot')}]);
  ledger.nativeSession = 'worker';
  const env = {ENGINEERING_TRIAL_CHECKPOINTS:'1',CODEX_THREAD_ID:'worker'};
  const attempt = (l=ledger, e=env, time=now, dest='1', rev=revision) =>
    takeLease(s,'pilot','worker',now,new Date(now).toISOString(),undefined,'saved',
      current.recordVersion,undefined,undefined,g=>eligible(g,l,'pilot','worker',dest,rev,time,e));
  for(const args of [
    [{...ledger,nativeSession:null}], [{...ledger,sessionId:'other'}],
    [{...ledger,status:'DONE'}], [{...ledger,ownerDigests:['different']}],
    [{...ledger,requirements:[{...ledger.requirements[0],evidence:['work']}]}],
    [ledger,{...env,CLAUDE_CODE_SESSION_ID:'other'}], [ledger,{...env,CODEX_THREAD_ID:'other'}],
    [ledger,env,now-1], [ledger,env,now+300000], [ledger,env,now,'2'], [ledger,env,now,'1','b'.repeat(40)]
  ]) {
    assert.equal(attempt(...args),null);
    assert.equal(s.get(key),pending);
  }
  const changed = JSON.parse(pending);
  changed.checkpoint.owner[0].text='changed';
  s.put(key,JSON.stringify(changed),'fixture');
  assert.equal(attempt(),null);
  s.put(key,pending,'fixture');
  const taken = attempt();
  assert.equal(taken.leases.length,1);
  assert.equal(taken.nativeGrant,undefined);
  assert.equal(taken.leases[0].nativeStart.session,'worker');
  assert.equal(attempt(),null);
  assert.equal(takeLease(s,'pilot','other',now,at,undefined,'saved',current.recordVersion),null);
});

test('offline private Git fixture exercises launcher, hook, CLI and restored requirements', t=>{
  const dir=temp(t), root=path.join(dir,'carrier'), remote=path.join(dir,'records.git');
  fs.mkdirSync(root);
  for(const name of ['.claude/hooks','.codex/hooks','scripts','server/domain']) {
    fs.cpSync(path.resolve(import.meta.dirname,'..',name),path.join(root,name),{recursive:true});
  }
  const env={HOME:dir,PATH:dir+':'+process.env.PATH,TMPDIR:dir,GIT_ALLOW_PROTOCOL:'file',
    GIT_CONFIG_NOSYSTEM:'1',GIT_AUTHOR_NAME:'fixture',GIT_AUTHOR_EMAIL:'fixture@example.invalid',
    GIT_COMMITTER_NAME:'fixture',GIT_COMMITTER_EMAIL:'fixture@example.invalid',
    ENGINEERING_TRIAL_PRIVATE_REPO:'fixture/private',ENGINEERING_TRIAL_PRIVATE_REPO_ID:'1',
    ENGINEERING_TRIAL_CHECKPOINTS:'1',ENGINEERING_TRIAL_OFFLINE:'1',REMOTE:remote};
  const run=(...args)=>execFileSync('git',args,{cwd:root,env,encoding:'utf8'}).trim();
  run('init','-q','-b','fixture');
  run('init','--bare','-q',remote);
  run('add','.');run('commit','-qm','fixture');
  env.TIP=run('rev-parse','HEAD');
  fs.mkdirSync(path.join(root,'continuations'));
  fs.writeFileSync(path.join(root,key),JSON.stringify(record));
  run('add','continuations');run('commit','-qm','original');
  run('push','-q',remote,'HEAD:refs/heads/engineering-trial-records');
  run('reset','--hard',env.TIP);
  const bin=(name,body)=>fs.writeFileSync(path.join(dir,name),'#!/bin/bash\nset -eu\n'+body,{mode:0o700});
  bin('gh',`if [[ "$*" = *commits/* ]]; then echo "$TIP"; else
    echo '{"full_name":"fixture/private","id":1,"visibility":"private","private":true,"clone_url":"https://github.com/fixture/private.git","permissions":{"pull":true,"push":true}}'
  fi`);
  bin('git',`export PATH="$SYSTEM_PATH"
  if [[ " $* " =~ " fetch " || " $* " =~ " push " ]]; then
    args=()
    for arg; do args+=("\${arg/https:*private.git/$REMOTE}"); done
    exec git "\${args[@]}"
  fi
  exec git "$@"`);
  env.SYSTEM_PATH=process.env.PATH;
  bin('codex',`if [[ "$1" = login ]]; then echo 'Logged in using ChatGPT' >&2; exit; fi
    if [[ "$MODE" = overlap ]]; then
      echo exec >> "$HOME/starts"
      if [[ ! -v REENTERED ]]; then
        REENTERED=1 node scripts/v4-native-launch.mjs pilot "$TIP" 2>"$HOME/second" || true
      fi
      exit 1
    fi
    export CODEX_THREAD_ID=worker
    echo '{"type":"thread.started","thread_id":"worker"}'
    if [[ "$MODE" = nohook ]]; then exit 0; fi
    node -e 'console.log(JSON.stringify({hook_event_name:"UserPromptSubmit",session_id:"worker",prompt:process.argv[1]}))' "$3" | node .codex/hooks/finish-job.mjs > "$HOME/context"
    for i in 1 2 3; do
      node scripts/engineering-trial.mts continue pilot > "$HOME/result" && exit 0
      grep -q 'grant pending' "$HOME/result" || exit 1
      sleep 1
    done
    exit 1`);
  const invoke=()=>spawnSync(process.execPath,['scripts/v4-native-launch.mjs','pilot',env.TIP],
    {cwd:root,env,encoding:'utf8',timeout:30000});
  const read=()=>JSON.parse(run('--git-dir='+remote,'show','engineering-trial-records:'+key));
  // Re-enter before thread.started, when there is no private grant or lease yet.
  env.MODE='overlap';
  const first=invoke();
  assert.equal(first.status,1,first.stderr);
  assert.deepEqual(read(),record);
  assert.equal(fs.readFileSync(path.join(dir,'starts'),'utf8'),'exec\n');
  assert.match(fs.readFileSync(path.join(dir,'second'),'utf8'),/native launch lock/);
  env.MODE='nohook';
  assert.notEqual(invoke().status,0);
  assert.deepEqual(read(),record);
  env.MODE='normal';
  const result=invoke();
  const output=path.join(dir,'result');
  assert.equal(result.status,0,result.stderr+(fs.existsSync(output)?fs.readFileSync(output,'utf8'):''));
  const ledger=JSON.parse(fs.readFileSync(path.join(root,'.claude/finish-job/worker.json')));
  assert.equal(ledger.continuation.origin,'pilot');
  assert.equal(ledger.requirements[0].text,'Original work');
  const saved=read();
  assert.deepEqual(saved.checkpoint,record.checkpoint);
  assert.equal(saved.leases.length,1);
  assert.notEqual(invoke().status,0);
  assert.deepEqual(read(),saved);
});
