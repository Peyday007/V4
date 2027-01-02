import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {setTimeout as delay} from 'node:timers/promises';
const src=readFileSync('scripts/v4-native-launch.mjs','utf8');
const fn=src.match(/export function childHasNotExited\(child\) \{([\s\S]+?)\n\}/)[1];
const childHasNotExited=Function('child',fn);
const timeout=src.match(/const startupTimeout = setTimeout\((\(\) => child.kill\(\)), 120000\);/)[1];
const clean=src.match(/if \(!granted && (.*?)\) child.kill\(\);/)[1];
const callback=Function('child','return '+timeout);
const cleanup=Function('child','childHasNotExited','granted','if (!granted && '+clean+') child.kill();');
const child=spawn(process.execPath,['-e','process.on("SIGTERM",()=>console.error("IGNORED_SIGTERM"));console.error("READY");setInterval(()=>{},1000)'],{stdio:['ignore','pipe','pipe']});
let errtext='';child.stderr.on('data',chunk=>errtext+=chunk);
let ended=false;let exit=new Promise(resolve=>child.once('exit',(code,signal)=>{ended=true;resolve({code,signal});}));
let loopEnded=false, lineCount=0, grants=0;
try{
 for(let i=0;i<40&&!errtext.includes('READY');i++)await delay(20);
 assert.ok(errtext.includes('READY'));
 let startupTimeout=setTimeout(callback(child),40);
 // Exact iteration form; no thread/event/ledger or grant code executes, since child writes no stdout.
 let boundedSlice=(async()=>{try{for await(const line of createInterface({input:child.stdout})){lineCount++;throw Error('unexpected stdout: abort without grant');}}finally{clearTimeout(startupTimeout);cleanup(child,childHasNotExited,false);loopEnded=true;}})();
 for(let i=0;i<40&&!errtext.includes('IGNORED_SIGTERM');i++)await delay(20);
 assert.ok(errtext.includes('IGNORED_SIGTERM'));
 await delay(180);
 assert.equal(child.killed,true);assert.equal(child.exitCode,null);assert.equal(child.signalCode,null);
 assert.equal(childHasNotExited(child),false);assert.equal(ended,false);assert.equal(loopEnded,false);assert.equal(lineCount,0);assert.equal(grants,0);
 console.log('OBSERVED timeout callback sent SIGTERM; hostile disposable child ignored it; no stdout; exact read loop still pending and finally unreachable after 180ms; grant veto false eligibility, no grant attempted');
 process.kill(child.pid,'SIGKILL');
 let result=await exit;await boundedSlice;assert.equal(result.signal,'SIGKILL');assert.equal(loopEnded,true);
 console.log('External test-only SIGKILL made stdout loop return and disposed child. Full launcher not run. Narrow signal patch prevents grant after requested termination, but not timeout/cleanup liveness.');
}finally{if(!ended){try{process.kill(child.pid,'SIGKILL')}catch{} await exit;}}
