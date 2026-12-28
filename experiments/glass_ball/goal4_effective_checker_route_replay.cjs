/** Exact native admit closure; captured aggregate is a risk input, NOT per-item lineage. */
const fs=require('node:fs'),crypto=require('node:crypto'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict');
const [sourcePath,obsPath,mode,standingPath]=process.argv.slice(2);
assert(['red','green'].includes(mode));
const source=fs.readFileSync(sourcePath,'utf8'), raw=fs.readFileSync(obsPath);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0').update(x).digest('hex');
assert.equal(sha(raw),'50d8a63109b2b085ef67144088cb0387da52c4ab6bf6c3f96d5ca1e5cc692c75');
if(mode==='red')assert.equal(blob(source),'96288d830f85a6ccaa22052864544372b2ace0b7');
if(mode==='green')assert.equal(blob(source),'3ca8520ef7391509a08791e88575d229e08cf997');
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
  workerModels:models,freeModels:models,standingRoles:spec.standing?{verifyRoute:peer}:null,canResearchStanding:!!spec.standing,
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
 console.log(JSON.stringify({sourceBlob:blob(source),observationSha256:sha(raw),standingSourceSha256:sha(standingRaw),actualAggregate:counts,controlledCases:results,actualStandingRouteNegative:standingNegative,passed:results.filter(r=>r.pass).length,total:results.length,actualRouteProjectionPassed:standingNegative.filter(r=>r.pass).length},null,2));
 if(results.some(r=>!r.pass)||standingNegative.some(r=>!r.pass))process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=2;});
