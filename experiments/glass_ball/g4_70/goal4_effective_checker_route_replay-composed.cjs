/** Exact native admit closure; captured aggregate is a risk input, NOT per-item lineage. */
const fs=require('node:fs'),crypto=require('node:crypto'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict');
const [sourcePath,obsPath,mode,standingPath,freshPath]=process.argv.slice(2);
assert(['canonical','red','green'].includes(mode));
const source=fs.readFileSync(sourcePath,'utf8'), raw=fs.readFileSync(obsPath);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0').update(x).digest('hex');
assert.equal(sha(raw),'50d8a63109b2b085ef67144088cb0387da52c4ab6bf6c3f96d5ca1e5cc692c75');
if(mode==='canonical')assert.equal(blob(source),'b5754a0b3845d55470aeb55669711338db3a945b');
if(mode==='red')assert.equal(blob(source),'e838c9b6c04147bd9ce927cbad54ebb94d06b7d7');
if(mode==='green')assert.equal(blob(source),'6b8e073e3e3e85be8a36778634035b02065266f6');
const observed=JSON.parse(raw), lines=observed.rows.map(r=>r.text);
const standingRaw=fs.readFileSync(standingPath);
assert.equal(sha(standingRaw),'0efb49e2e46818ca4478ca0bdd163656ee4320b09335139860d626d95299c0e8');
const standingRows=JSON.parse(standingRaw);
assert.equal(standingRows.length,6);
const find=(str)=>{const l=lines.find(l=>l.includes(str));assert(l,str);return l;};
const counts={
 availabilityReleases:Number(find('795 ×').match(/(\d+) ×/)[1]),
 emptyFailed:Number(find('127 ×').match(/(\d+) ×/)[1]),
 emptyReleased:Number(find('81 ×').match(/(\d+) ×/)[1]),
 routeSubmitted:Number(find('groq/openai/gpt-oss-120b                 submitted').match(/submitted (\d+)/)[1]),
 routeNotAccepted:Number(find('groq/openai/gpt-oss-120b                 submitted').match(/not accepted (\d+)/)[1]),
 verifyArrivals:Number(find('RESEARCH_VERIFY            arrived').match(/arrived\s+(\d+)/)[1]),
 verifyFinished:Number(find('RESEARCH_VERIFY            arrived').match(/finished\s+(\d+)/)[1]),
 verifySucceeded:Number(find('RESEARCH_VERIFY            arrived').match(/succeeded (\d+)/)[1]),
 verifyFailed:Number(find('RESEARCH_VERIFY            arrived').match(/failed (\d+)/)[1]),
 verifyRescued:Number(find('RESEARCH_VERIFY            arrived').match(/rescued (\d+)/)[1])
};
assert.deepEqual(counts,{availabilityReleases:795,emptyFailed:127,emptyReleased:81,routeSubmitted:14,routeNotAccepted:1056,verifyArrivals:147,verifyFinished:137,verifySucceeded:70,verifyFailed:67,verifyRescued:4});
assert(find('HELD BACK groq').includes('RESEARCH_VERIFY'));
const sf=ts.createSourceFile('worker.ts',source,ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
function decl(name){
 const nodes=sf.statements.filter(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name));
 assert.equal(nodes.length,1,name);return nodes[0].getText(sf);
}
let matches=[];function visit(n){if(ts.isVariableDeclaration(n)&&n.name.getText(sf)==='admit'&&ts.isArrowFunction(n.initializer)&&n.initializer.getText(sf).includes('standingProducerRoutes'))matches.push(n.initializer);ts.forEachChild(n,visit);}
visit(sf);assert.equal(matches.length,1);
const assembled=['checkingRole','checkingRoute','heldBackFor'].map(decl).join('\n')+'\nthis.admit='+matches[0].getText(sf)+';';
const tr=ts.transpileModule(assembled,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(tr.diagnostics.length,0);
const producer='runpod/openai/gpt-oss-20b', alt='groq/openai/gpt-oss-120b', peer='auto/best-coding', key=(m,t='RESEARCH_VERIFY')=>m+'|'+t;
async function run(label,spec){
 const held=new Set(spec.held||[]),cooled=new Set(spec.cooled||[]),unfit=new Set(spec.unfit||[]),failed=new Set(spec.failed||[]);
 const routeProbes=[],pairProbes=[],audit=[],routes=new Map(), routeCooled=new Set(), cooldown=new Map();
 for(const m of cooled)cooldown.set(m+'\ni',Number.MAX_SAFE_INTEGER);
 const slot=spec.slot||producer, models=spec.models||[producer,alt,peer];
 const pairDue=new Set(spec.pairDue||[]);
 const item={id:'i',project_id:spec.standing?'standing-only':'ordinary-control',work_type:spec.type||'RESEARCH_VERIFY',payload:{},fragment_id:'f',orchestration_id:'o'};
 const worker={model:slot,workerId:'controlled-worker'};
 const producers=spec.producers===null?null:new Set(spec.producers||[producer]);
 const sandbox={exports:{},Date,Map,Set,
  input:{spillover:false},reading:null,SYSTEM_COMMERCIAL_PROJECT_ID:'standing-only',workers:models.map(model=>({model})),
  index:0,worker,config:{models,alternateModel:spec.alternate===null?null:spec.alternate||alt},
  getDb:()=>({get:async()=>spec.missingHistory?undefined:({preferred_empty:spec.lineageEmpty?1:0,alternate_empty:spec.alternateLineageEmpty?1:0})}), STANDING_PRODUCER_EXACT_FAILURE_SQL:"CONTROLLED EXACT LINEAGE", chargedFailureDetail:()=>null, workerModels:models,freeModels:models,standingRoles:spec.standing?{verifyRoute:peer}:null,canResearchStanding:!!spec.standing,
  routeHold:m=>held.has(m)?'controlled route held':null,cooldown,cooldownKey:(m,i)=>m+'\n'+i,routeCooled,
  unfit,producerModels:async()=>producers,producersOf:new Map(),servedRoute:(_cfg,m)=>({model:spec.alias?.[m]||m}),
  auditRole:()=>spec.auditRole||'PRIMARY',isRunpodSlot:m=>m.startsWith('runpod/'),workerFor:()=>0,
  pairProbeDue:m=>pairDue.has(m),failedHereBefore:async(_i,m)=>failed.has(m),
  freeLaneAdmits:async()=>spec.notAdmissible!==true,
  routes,session:null,lineage:new Map(),owners:new Map(),owningBin:async()=>null,sessionFor:()=>null,
  auditAdmission:()=>async()=>{audit.push('audit');
   if(spec.lateHold)held.add(spec.lateHold);
   if(spec.lateCooldown)cooldown.set(spec.lateCooldown+'\ni',Number.MAX_SAFE_INTEGER);
   if(spec.latePair)pairDue.delete(spec.latePair);
   return {ok:spec.auditRefused!==true,...(spec.auditRefused?{reason:'CONTROLLED_AUDIT_REFUSAL'}:{})};},
  takeRouteProbe:m=>routeProbes.push(m),takePairProbe:m=>{pairProbes.push(m);pairDue.delete(m);},
  noteStandingAdmission:()=>{if(!spec.standing)throw Error('not standing');},systemCommercialWorkGrant:async()=>{if(!spec.standing)throw Error('not standing');return 'controlled-grant';},
  systemCommercialGrants:new Map(),standingProducerRoutes:new Map(),standingVerifierReadings:new Map(),standingProducerReadings:new Map(),
  systemCommercialFreeLaneRoute:(_cfg,m)=>{if(!spec.standing)throw Error('not standing');return m;},standingFragmentOpportunity:null,fragmentAdmissible:()=>true,fragmentsInFlight:0,fragmentSearchRoom:()=>1,fragmentSlot:{held:false}
 };
 vm.createContext(sandbox);vm.runInContext(tr.outputText,sandbox);
 const result=await sandbox.admit(item,()=>{});
 return {label,ok:result.ok,route:result.ok?(routes.get('i')||slot):null,routeProbes,pairProbes,auditCount:audit.length,reason:result.reason??null,standingRoute:sandbox.standingProducerRoutes.get('i')??null};
}
const cases=[
 ['redirected item cooling',{cooled:[alt]},false,null,[]],
 ['redirected route globally held',{held:[alt]},false,null,[]],
 ['redirected healthy',{ },true,alt,[alt]],
 ['nominal producer cooling selected healthy',{cooled:[producer]},true,alt,[alt]],
 ['redirected unfit independent peer ready',{unfit:[key(alt)]},false,null,[]],
 ['redirected unfit probe due',{unfit:[key(alt)],pairDue:[alt]},true,alt,[alt],[alt]],
 ['redirected previous failure with independent peer',{failed:[alt]},false,null,[]],
 ['no independent peer available',{failed:[alt],models:[producer,alt]},true,alt,[alt]],
 ['no alternate producer independent',{producers:[producer,alt]},false,null,[]],
 ['healthy unchanged',{slot:peer},true,peer,[peer]],
 ['unchanged cooling',{slot:peer,cooled:[peer]},false,null,[]],
 ['ordinary nonchecking unaffected',{type:'RESEARCH_AUDIT',auditRole:'ADVERSARIAL'},true,producer,[producer]],
 ['external audit refusal',{auditRefused:true},false,null,[]],
 ['late alternate held during audit',{lateHold:alt},false,null,[]],
 ['late alternate cooldown during audit',{lateCooldown:alt},false,null,[]],
 ['late pair probe taken during audit',{unfit:[key(alt)],pairDue:[alt],latePair:alt},false,null,[]],
 ['not free lane',{notAdmissible:true},false,null,[]],
 ['alternate remains safe after nominal route held',{held:[producer]},true,alt,[alt]],
 ['fallback alias of producer is not an independent peer',{failed:[alt],alias:{[peer]:producer}},true,alt,[alt]],
 ['fallback alias of selected checker is not another peer',{failed:[alt],alias:{[peer]:alt}},true,alt,[alt]],
 ['primary audit uses actual checker',{type:'RESEARCH_AUDIT'},true,alt,[alt]],
 ['single-model ordinary check unchanged',{models:[producer],alternate:null},true,producer,[producer]],
 ['ordinary check with no recorded producer unchanged',{producers:null},true,producer,[producer]],
 ['no alternate configured, independent peer selected',{alternate:null},true,alt,[alt]]
];
(async()=>{
 const results=[];
 for(const [label,spec,ok,route,routeProbes,pairProbes=[]] of cases){
   const r=await run(label,spec);const pass=r.ok===ok&&r.route===route&&JSON.stringify(r.routeProbes)===JSON.stringify(routeProbes)&&JSON.stringify(r.pairProbes)===JSON.stringify(pairProbes);
   results.push({...r,expected:{ok,route,routeProbes,pairProbes},pass});
 }
 const standingNegative=[];
 for(const row of standingRows){
   const actual=JSON.parse(row.measures).standingProducerRoute;
   const r=await run('actual standing route projection', {standing:true,type:'RESEARCH_FRAGMENT',slot:actual.preferred,models:[actual.preferred,actual.alternate],unfit:[key(actual.preferred)]});
   const expected={preferred:actual.preferred,alternate:actual.alternate,selected:actual.selected,reason:actual.reason};
   const pass=r.ok&&r.route===actual.selected&&JSON.stringify(r.standingRoute)===JSON.stringify(expected);
   standingNegative.push({generation:actual.leaseGeneration,actualOutcome:row.outcome,expected,projected:r.standingRoute,pass});
 }
 // Fresh native receipt: latest same-fragment replacements lost route history.
 const freshRaw=fs.readFileSync(freshPath);
 assert.equal(sha(freshRaw),'0007d7215fd76835bc8bf08874e00fe42ecde7c15a0caa4535cfb0a8e88e23be');
 const fresh=JSON.parse(freshRaw);
 assert.equal(fresh.calls.length,18);assert.equal(fresh.calls.reduce((n,x)=>n+x.completion.total,0),49);
 assert.equal(new Set(fresh.calls.map(x=>x.event)).size,18);
 const allCalls=fresh.calls.flatMap(x=>x.completion.calls);
 assert.equal(allCalls.filter(x=>x.phase==='standing claims extraction'&&x.result==='empty'&&x.metadata?.finishReason==='length'&&x.metadata?.completionTokens===4096&&x.metadata?.maxTokens===8000).length,25);
 const pairs=[
   {prior:'wki_5664cd2cdd8840519868',replacement:'wki_c9c2ad818c3b410dae00',fragment:'frg_7bba27876b7d410cb625'},
   {prior:'wki_96ac1d29c38948cf815f',replacement:'wki_25379ddcf54446d1b1a5',fragment:'frg_9d0e2bc013d7432a897e'},
 ];
 const freshCases=[];
 for(const pair of pairs){
   assert(fresh.rows.some(x=>x.includes(pair.prior+' FAILED attempt 2/2')&&x.includes('free lane (groq/openai/gpt-oss-120b)')&&x.includes('no JSON in a 0-character reply: empty')));
   for(const id of [pair.prior,pair.replacement]){
     const q=fresh.rows.findIndex(x=>x.includes('producer queue '+id+' '));assert(q>=0);
     assert(fresh.rows[q+1].includes('fragment '+pair.fragment));
   }
   const historical=fresh.calls.find(x=>x.item===pair.replacement&&x.route.leaseGeneration===1);
   assert(historical);assert.equal(historical.route.reason,'PREFERRED_NO_ITEM_FAILURE');assert.equal(historical.route.selected,alt);
   // Exact route/history and earlier failed work IDs are recorded; admission's route
   // health/state is not recorded. Explicit controlled healthy and adverse alternatives.
   const base={standing:true,type:'RESEARCH_FRAGMENT',slot:alt,models:[alt,peer],lineageEmpty:true};
   for(const [name,extra,expected,reason] of [
     ['healthy alternate',{ },peer,'PREFERRED_PREVIOUS_LINEAGE_EMPTY'],
     ['alternate held',{held:[peer]},alt,'ALTERNATE_HELD_OR_COOLING'],
     ['both lineage routes empty',{alternateLineageEmpty:true},alt,'ALTERNATE_PREVIOUS_LINEAGE_EMPTY'],
     ['healthy no lineage',{lineageEmpty:false},alt,'PREFERRED_NO_ITEM_FAILURE'],
   ]){
     const r=await run(name,{...base,...extra});
     const pass=r.ok&&r.route===expected&&r.standingRoute?.reason===reason;
     freshCases.push({pair,historical:historical.route,name,expected,reason,result:r,pass});
   }
 }
 console.log(JSON.stringify({freshObservationSha256:sha(freshRaw),freshCases,freshPassed:freshCases.filter(r=>r.pass).length,sourceBlob:blob(source),observationSha256:sha(raw),standingSourceSha256:sha(standingRaw),actualAggregate:counts,controlledCases:results,actualStandingRouteNegative:standingNegative,passed:results.filter(r=>r.pass).length,total:results.length,actualRouteProjectionPassed:standingNegative.filter(r=>r.pass).length},null,2));
 if(results.some(r=>!r.pass)||standingNegative.some(r=>!r.pass)||freshCases.some(r=>!r.pass))process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=2;});
