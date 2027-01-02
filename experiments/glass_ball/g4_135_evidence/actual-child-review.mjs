import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';
import net from 'node:net';
const src=readFileSync('scripts/v4-native-launch.mjs','utf8');
const orig=readFileSync('baseline.mjs','utf8');
const body=src.match(/export function childHasNotExited\(child\) \{([\s\S]+?)\n\}/)[1];
const childHasNotExited=Function('child',body);
const oldWait=orig.match(/while \(!first && (.*?) && Date.now\(\) < deadline\)/)[1];
const newWait=src.match(/while \(!first && (.*?) && Date.now\(\) < deadline\)/)[1];
const oldVeto=orig.match(/if \((.*) \|\| !freshNativeLedger\(first, origin, session\)\)/)[1];
const newVeto=src.match(/if \((.*) \|\| !freshNativeLedger\(first, origin, session\)\)/)[1];
const oldCleanup=orig.match(/if \(!granted && (.*?)\) child.kill\(\);/)[1];
const newCleanup=src.match(/if \(!granted && (.*?)\) child.kill\(\);/)[1];
const old={wait:Function('child', 'return '+oldWait),veto:Function('child','return '+oldVeto),cleanup:Function('child','return '+oldCleanup)};
const patched={wait:Function('child','childHasNotExited','return '+newWait),veto:Function('child','childHasNotExited','return '+newVeto),cleanup:Function('child','childHasNotExited','return '+newCleanup)};
const caseCheck=(name,child,oldWant,newWant)=>{
 const before=[old.wait(child),old.veto(child),old.cleanup(child)];
 const after=[patched.wait(child,childHasNotExited),patched.veto(child,childHasNotExited),patched.cleanup(child,childHasNotExited)];
 assert.deepEqual(before,oldWant);assert.deepEqual(after,newWant);
 console.log(name,JSON.stringify({exitCode:child.exitCode,signalCode:child.signalCode,killed:child.killed,before,after}));
};
const alive=[true,false,true],dead=[false,true,false];
function exitPromise(child) { return new Promise(resolve=>{child.once('exit',(code,signal)=>resolve({code,signal}));child.once('error',error=>resolve({error}));});}
async function tidy(child,done) {
 if(child.exitCode===null && child.signalCode===null && child.pid) {
  try{process.kill(child.pid,'SIGKILL');}catch(e){if(e.code!=='ESRCH')throw e;}
 }
 await Promise.race([done,delay(1000).then(()=>{throw Error('cleanup timeout')})]);
}
let err=await new Promise(resolve=>{let sock=net.createConnection({host:'127.0.0.1',port:9});sock.once('error',resolve);});
assert.equal(err.code,'EPERM');console.log('network denied (seccomp)',err.code);
let child=spawn(process.execPath,['-e','setInterval(()=>{},1000)'],{stdio:'ignore'});
let done=exitPromise(child);
try{
 caseCheck('running child',child,alive,alive);
 process.kill(child.pid,'SIGTERM');let result=await done;
 assert.deepEqual(result,{code:null,signal:'SIGTERM'});
 caseCheck('externally signal-terminated before grant',child,alive,dead);
}finally{await tidy(child,done);}
for(const code of [0,2]){
 child=spawn(process.execPath,['-e','process.exit('+code+')'],{stdio:'ignore'});done=exitPromise(child);
 try{assert.equal((await done).code,code);caseCheck('normal exit '+code,child,dead,dead);}finally{await tidy(child,done);}
}
child=spawn('/nonexistent-v4-disposable-executable',[],{stdio:'ignore'});done=exitPromise(child);
try{let result=await done;assert.equal(result.error.code,'ENOENT');caseCheck('spawn error ENOENT',child,dead,dead);}finally{await tidy(child,done);}
child=spawn(process.execPath,['-e','process.on("SIGTERM",()=>console.log("TERM_RECEIVED"));console.log("READY");setInterval(()=>{},1000)'],{stdio:['ignore','pipe','ignore']});
done=exitPromise(child);
try{
 let out='';child.stdout.on('data',chunk=>out+=chunk);
 for(let i=0;i<30&&!out.includes('READY');i++)await delay(20);
 assert.ok(out.includes('READY'));
 caseCheck('ready resistant child',child,alive,alive);
 // Same callback as launch startupTimeout, shortened for disposable process.
 let shortened=setTimeout(()=>child.kill(),30);
 for(let i=0;i<40&&!out.includes('TERM_RECEIVED');i++)await delay(20);
 clearTimeout(shortened);
 assert.ok(out.includes('TERM_RECEIVED'));
 assert.equal(child.exitCode,null);assert.equal(child.signalCode,null);assert.equal(child.killed,true);
 caseCheck('requested termination but child still alive',child,alive,dead);
 // Exact cleanup predicates applied only to determine whether launcher would try again.
 // Patch chooses no repeat SIGTERM; explicit SIGKILL below is test-only cleanup.
 assert.equal(patched.cleanup(child,childHasNotExited),false);
 console.log('resistant child still alive after timeout; patch blocks grant, does not force exit; no full-launch timeout claim');
}finally{await tidy(child,done);}
console.log('PASS source-slice predicates: 7 observed process states; external SIGTERM and requested timeout state now vetoed; controls preserved; all test children disposed');
