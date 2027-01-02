import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';
import {constants,openSync,closeSync,mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import net from 'node:net';
import {guardStartup} from './exact-guard.mjs';
function nodeChild(expr,extra={}){return spawn(process.execPath,['-e',expr],{stdio:['ignore','pipe','pipe'],...extra})}
async function poll(fn,ms=1000){const end=performance.now()+ms;while(!fn()&&performance.now()<end)await delay(5);assert.equal(!!fn(),true);}
async function tidy(child,g){if(!g.granted)await g.finish();else if(child.exitCode===null&&child.signalCode===null){child.kill('SIGKILL');await g.exit;}}
test('network denied for disposable challenge',async()=>{
 const err=await new Promise(resolve=>net.createConnection({host:'127.0.0.1',port:9}).once('error',resolve));
 assert.equal(err.code,'EPERM');
});
test('EOF after startup line while ledger is pending vetoes before handler can grant',{timeout:5000},async()=>{
 const child=nodeChild(`console.log(JSON.stringify({type:'thread.started',thread_id:'dummy'}));process.stdin.once('data',()=>process.stdout.end());process.stdin.resume();setInterval(()=>{},1000);`,{stdio:['pipe','pipe','pipe']});
 const startup=guardStartup(child,3000,200);
 let seen=0;
 try{
   for await(const line of startup.lines){
     assert.equal(++seen,1);assert.equal(JSON.parse(line).type,'thread.started');assert.equal(startup.live(),true);
     child.stdin.end('EOF now');
     await poll(()=>child.stdout.readableEnded||child.stdout.destroyed);
     await delay(50); // delayed hypothetical ledger; actual grant never called
     console.log(JSON.stringify({case:'EOF-mid-handler',live:startup.live(),killed:child.killed,ended:child.stdout.readableEnded,destroyed:child.stdout.destroyed,signal:child.signalCode}));
     assert.equal(startup.live(),false,'must veto grant despite handler still awaiting ledger');
   }
   assert.equal(seen,1);
 }finally{await tidy(child,startup);}
});
test('spawn error ENOENT completes without waiting for nonexistent process',{timeout:5000},async()=>{
 const child=spawn('/nonexistent-g4-136-fixture',[],{stdio:['ignore','pipe','pipe']});
 const startup=guardStartup(child,3000,100);
 try {assert.equal(await startup.exit,1);assert.equal(startup.live(),false);}
 finally{await tidy(child,startup);}
});
test('early invalid first line exits via finally without grant',{timeout:5000},async()=>{
 const child=nodeChild('console.log("not-json");setInterval(()=>{},1000)');
 const startup=guardStartup(child,3000,100);
 try{
  await assert.rejects(async()=>{try{for await(const line of startup.lines) JSON.parse(line);}finally{await startup.finish();}},SyntaxError);
  assert.equal(startup.granted,false);assert.equal(child.signalCode,'SIGTERM');
 }finally{await tidy(child,startup);}
});
test('delay beyond monotonic startup deadline vetoes even before callback runs',{timeout:5000},async()=>{
 const child=nodeChild('console.log("ready");setInterval(()=>{},1000)');
 const startup=guardStartup(child,600,100);
 try{
  for await(const line of startup.lines){
   assert.equal(line,'ready'); const end=performance.now()+650;
   while(performance.now()<end) {} // block timer and exercise live deadline
   assert.equal(startup.live(),false);
   break;
  }
 }finally{await tidy(child,startup);}
});
test('normal zero and nonzero exit before grant vetoes',{timeout:5000},async()=>{
 for(const n of [0,2]){
  const child=nodeChild('process.exit('+n+')');const startup=guardStartup(child,3000,100);
  try{assert.equal(await startup.exit,n);assert.equal(startup.live(),false);assert.equal(startup.granted,false);}
  finally{await tidy(child,startup);}
 }
});
test('authorized control never signals foreground after reader EOF or deadline',{timeout:5000},async()=>{
 // Only local guard state, no authorization/grant operation outside this fixture.
 const child=nodeChild('console.log("ready");setTimeout(()=>process.stdout.end(),80);setTimeout(()=>process.exit(0),800)');
 const startup=guardStartup(child,500,100);
 try{
  for await(const line of startup.lines){assert.equal(line,'ready');assert.equal(startup.live(),true);startup.markGranted();}
  await delay(550);assert.equal(startup.granted,true);assert.equal(child.killed,false);
  assert.equal(await startup.exit,0);assert.equal(child.signalCode,null);await startup.finish();
 }finally{await tidy(child,startup);}
});
test('same inherited open file description holds exclusion during TERM and after observed exit until caller closes',{timeout:5000},async()=>{
 const dir=mkdtempSync(join(tmpdir(),'g4-136-lock-')); const lockPath=join(dir,'lock');
 let fd=openSync(lockPath,constants.O_RDONLY|constants.O_CREAT|constants.O_NOFOLLOW|constants.O_NONBLOCK,0o600);
 const contender=()=>spawnSync('flock',['-n',lockPath,'true'],{encoding:'utf8',timeout:1000}).status;
 let child,startup;
 try{
  assert.equal(spawnSync('flock',['-n','3'],{stdio:['ignore','ignore','ignore',fd],timeout:1000}).status,0);
  child=nodeChild(`process.on('SIGTERM',()=>process.stderr.write('caught'));process.stderr.write('ready');setInterval(()=>{},1000);`,{stdio:['ignore','pipe','pipe',fd]});
  let err='';child.stderr.on('data',x=>{err+=x});
  await poll(()=>err.includes('ready'));assert.equal(contender(),1);
  startup=guardStartup(child,50,250);
  let done=false;let finish=Promise.resolve().then(async()=>{for await(const line of startup.lines) assert.fail('unexpected');await startup.finish();done=true;});
  await poll(()=>err.includes('caught'));assert.equal(startup.live(),false);assert.equal(done,false);assert.equal(child.signalCode,null);assert.equal(contender(),1);
  await finish;assert.equal(child.signalCode,'SIGKILL');assert.equal(contender(),1);
  closeSync(fd);fd=null;assert.equal(contender(),0);
 }finally{if(startup)await tidy(child,startup);else if(child&&child.exitCode===null&&child.signalCode===null){const ended=once(child,'exit');child.kill('SIGKILL');await ended;}if(fd!==null)closeSync(fd);rmSync(dir,{recursive:true,force:true});}
});
