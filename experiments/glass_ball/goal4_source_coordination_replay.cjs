// Offline paired replay. Usage: node this.cjs EXACT_BASE EXACT_PATCHED PRIOR_G4_ARTIFACT_DIR OUTPUT_DIR
// Prior receipts/scripts are immutable. Only these explicit compatibility adaptations
// add the now-present drain helper or update source hash/standing phase stubs.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto'),{spawnSync}=require('node:child_process');
const [br,pr,rr,orr]=process.argv.slice(2);assert(br&&pr&&rr&&orr);
const [base,patched,receipts,out]=[br,pr,rr,orr].map(x=>path.resolve(x));fs.mkdirSync(out,{recursive:true});
const sha=(s)=>crypto.createHash('sha256').update(s).digest('hex');
const blob=(s)=>crypto.createHash('sha1').update('blob '+s.length+'\0').update(s).digest('hex');
const w='server/services/freeLane/worker.ts',d='server/services/sources/discover.ts';
const bw='6ae2e8a5735f0bc57ae4323aec362ab2b17bc6e6',gw='26fabf9971400a6b152ca07e1ffc3e65e0325df0',bd='c07899b7e08d8c65000710f351ab808a9d1e3c5d',gd='740de18215b3a669ec67b0d521c0ee0d7f64f309';
for(const [root,file,hash] of [[base,w,bw],[base,d,bd],[patched,w,gw],[patched,d,gd]])assert.equal(blob(fs.readFileSync(path.join(root,file))),hash);
const pinned={
 'goal4_negative_memory_replay.cjs':'2fd78600b0125cec858ceaf2b872dab7ea64a61f582119d917031f7358cf921b',
 'goal4_negative_memory_receipt.json':'9025ac871b680bf0b337b2b5986a045db9694924dc07237991ba2ac16e412c4b',
 'goal4_search_queue_replay.cjs':'bc10b27281b83eb2f2e36366b6e60bd61091ec3a43b2ef6bc63bf80a05da33c8',
 'goal4_search_queue_receipt.json':'16350b8f85c439dc761cf3e38c7d0883cdf3c0fb0b507f2e804c4b7b2a71bc82',
 'goal4_source_alias_replay.cjs':'86ed3abbb28bd2d198558e7983b42b3d3079b82f357beeececb1352502ab3e6e',
 'goal4_source_alias_receipt.json':'ddb5e1ae531aa7d5a062f151f4ecbf1c75d24161b07508c7a50ab63cd3ad4c80',
 'goal4_source_availability_replay.cjs':'c906f04e07e0837585cef9217151c244778550d464cd78965d6333287a139bb5',
 'goal4_source_availability_receipt.json':'6e5d8c28155cb70de6ec9dfbc67775c6af923177208a6ac78c4fe51b01333690',
 'goal4_native_source_wave_replay.cjs':'a13177d1f714e70e4a55f52c32703e4e261aa3b7428c2ec855e2053fc4051598',
 'goal4_native_source_wave_receipt.json':'6b1032926bbec6c40ade6f417161a96e2953836a7dcb6523682a21ecb88857a9'
};
for(const [f,h] of Object.entries(pinned))assert.equal(sha(fs.readFileSync(path.join(receipts,f))),h,f);
const read=f=>fs.readFileSync(path.join(receipts,f),'utf8');
const stage=(name,s)=>{const p=path.join(out,name+'.cjs');fs.writeFileSync(p,s);return p;};
const alias=stage('alias-adapt',read('goal4_source_alias_replay.cjs').replace('const names=[',"const names=[...(mode==='green'?['drainSourceWave']:[]),"));
const avail=stage('availability-adapt',read('goal4_source_availability_replay.cjs')
 .replace("'7c98e649cb1e5ca0ecce729f908e0c1555df2d7f','dee3859c21f33d184a28168d74bf77a17356a2ff','07428819e765941f20b29673b487259bd2fcaa14'",JSON.stringify(bw)+','+JSON.stringify(gw))
 .replace("'6630bfe8eaa5877f064cf04930e41531c0d141a4'",JSON.stringify(gd))
 .replace("W.hash==='07428819e765941f20b29673b487259bd2fcaa14'","W.hash==="+JSON.stringify(gw))
 .replace("SYSTEM_COMMERCIAL_PROJECT_ID:'standing', MAX_SOURCES","standingAskOptions:(_ctx,phase)=>({standingResearchPhase:phase}), SYSTEM_COMMERCIAL_PROJECT_ID:'standing', MAX_SOURCES"));
const wave=stage('wave-adapt',read('goal4_native_source_wave_replay.cjs')
 .replace('7c98e649cb1e5ca0ecce729f908e0c1555df2d7f',bw).replace('8959c335bf72d78b18d79334166190971366287a',gw)
 .replace("SYSTEM_COMMERCIAL_PROJECT_ID:'standing', MAX_SOURCES","standingAskOptions:(_ctx,phase)=>({standingResearchPhase:phase}), SYSTEM_COMMERCIAL_PROJECT_ID:'standing', MAX_SOURCES")
 .replace("rememberReadWithoutAnswer:()=>{}, webSearchRefusing","rememberReadWithoutAnswer:()=>{}, isEncyclopediaPage:()=>false, webSearchRefusing"));
let outputs={};
for(const [root,m] of [[base,'red'],[patched,'green']]){
 const worker=path.join(root,w),discover=path.join(root,d);
 const rs=(n)=>path.join(receipts,n);
 for(const [name,script,args] of [
  ['queue',rs('goal4_search_queue_replay.cjs'),[discover,m,rs('goal4_search_queue_receipt.json')]],
  ['negative',rs('goal4_negative_memory_replay.cjs'),[discover,worker,m,rs('goal4_negative_memory_receipt.json')]],
  ['alias',alias,[worker,m,rs('goal4_source_alias_receipt.json')]],
  ['availability',avail,[worker,discover,m,rs('goal4_source_availability_receipt.json')]],
  ['wave',wave,[worker,m,rs('goal4_native_source_wave_receipt.json')]],
  ['boundary',path.join(__dirname,'goal4_source_coordination_boundary_replay.cjs'),[discover,worker,m,rs('goal4_source_alias_receipt.json')]]
 ]){
   const result=spawnSync(process.execPath,[script,...args],{encoding:'utf8',env:process.env,maxBuffer:10*1024*1024});
   assert.equal(result.status,0,result.stderr);
   const id=name+'-'+m;fs.writeFileSync(path.join(out,id+'.json'),result.stdout);outputs[id]={sha256:sha(result.stdout),result:JSON.parse(result.stdout)};
 }
}
const a=outputs['queue-red'].result,b=outputs['queue-green'].result;
assert.equal(a.transportCalls,66);assert.equal(b.transportCalls,60);
assert.deepEqual(a.results.map(x=>x.returned),b.results.map(x=>x.returned));
const n0=outputs['negative-red'].result,n1=outputs['negative-green'].result;
const al0=outputs['alias-red'].result,al1=outputs['alias-green'].result;
const w0=outputs['wave-red'].result,w1=outputs['wave-green'].result;
assert.deepEqual(w0.normal,w1.normal);
const summary={authority:'controlled offline native source composition only, no actual cost or qualification',baseWorker:bw,baseDiscover:bd,proposedWorker:gw,proposedDiscover:gd,
 results:Object.fromEntries(Object.entries(outputs).map(([id,o])=>[id,o.sha256])),
 comparison:{queue:{casesPerArm:a.cases,transportCalls:[a.transportCalls,b.transportCalls],listsEqual:true},negative:{cohorts:n0.cohorts,freshSuppressed:[n0.controlledFreshSuppressed,n1.controlledFreshSuppressed],agedSuppressed:[n0.controlledAgedSuppressed,n1.controlledAgedSuppressed],recordedRawPositiveLinesReachable:[n0.recordedPositiveLineReachable,n1.recordedPositiveLineReachable]},alias:{casesPerArm:al0.cases.length,redirectPromptBytes:[al0.cases[1].bytes,al1.cases[1].bytes],sixSlotBytes:[al0.cases[3].bytes,al1.cases[3].bytes]},availability:{casesPerArm:outputs['availability-red'].result.results.length,refunds:[outputs['availability-red'].result.results.map(x=>x.refund),outputs['availability-green'].result.results.map(x=>x.refund)]},wave:{failureCasesPerArm:w0.cases.length,prematureAdmission:[w0.cases.filter(x=>x.before.thirdAdmissible).length,w1.cases.filter(x=>x.before.thirdAdmissible).length],normalParity:true},boundary:{casesPerArm:outputs['boundary-green'].result.cases.length}}};
console.log(JSON.stringify(summary,null,2));
