'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const [root,ledgerPath,nativeReport]=process.argv.slice(2);
if(!root||!ledgerPath)throw Error('usage: node replay.cjs source-root actual-ledger.json');
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(path,names,constants=[]){
 const src=ts.createSourceFile(path,read(path),ts.ScriptTarget.Latest,true);
 assert.equal(src.parseDiagnostics.length,0);
 const selected=src.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(src))))).map(x=>x.getText(src).replace(/^export /,''));
 for(const name of names)assert(selected.some(x=>x.includes('function '+name+'(')),'missing '+name);
 return selected.join('\n');
}
function compile(src){const r=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText;}
const path='server/services/planning/revisionModel.ts';
const names=['validExecutionEvidence','executionEvidenceValue','operationalEstimate','loadRevisionModel','revisionEvidenceFingerprint','claimStates'];
for(const n of ['canonicalExecutionRecord','boundExecutionRecord','sourceValidity','arrangementAggregate','assessedExecutionRecord','currentExecutionClaim','executionClaimEligible'])if(read(path).includes('function '+n+'('))names.push(n);
const modelCode=extract(path,names,['integer','EXECUTION_EVIDENCE_FIELDS','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS']).replace(/\bimport\(/g,'readModule(');
const writerCode=extract('server/services/cash/answers.ts',['writeEvidenceAnswerOrWhy']);
const observationCode=extract('server/services/quant/knowledge.ts',['factObservations','lineageOf'],['CASH_QUANTITIES','factObservationCache']);
const factObservations=new Function(compile(observationCode+'\nreturn factObservations;'))();
const scopePath='server/domain/sessionPlanning.ts';
const executionOutcomeScope=fs.existsSync(root+'/'+scopePath)?new Function(compile(extract(scopePath,['executionOutcomeScope'])+'\nreturn executionOutcomeScope;'))():undefined;
const source=compile(modelCode+'\n'+writerCode+'\nreturn {executionEvidenceValue,loadRevisionModel,revisionEvidenceFingerprint,writeEvidenceAnswerOrWhy,EXECUTION_EVIDENCE_FIELDS};');
const priceModel=Object.fromEntries(['price','capital','hours','daysToCash','directCost','volume','respond','close'].map(f=>[f,{source:null,provenance:'ASSUMPTION'}]));
const records={
 deliveryCapacity:{orders:10,withinDays:5,ownerHoursPerOrder:0,recurringCostAfterWindowCents:0,recurringPayer:'NONE'},
 paymentFees:{basisPoints:290,fixedCents:30},
 executionFixedCosts:{costCents:10000,maxContacts:2000,windowDays:30},
 executionSuccess:{successes:99,trials:100,unit:'ORDER',definition:'DELIVERED_ACCEPTED_SETTLED_NO_REFUND',withinDays:10,refundDays:30},
 executionDelivery:{successes:99,trials:100,unit:'ORDER',definition:'DELIVERED_ACCEPTED_ON_TIME',withinDays:10},
 executionPayment:{successes:99,trials:100,unit:'ORDER',definition:'SETTLED_ON_TIME',withinDays:10},
 executionRefund:{successes:99,trials:100,unit:'ORDER',definition:'NO_REFUND',refundDays:30}
};
const rec=f=>JSON.stringify(records[f]);
const date=new Date(Date.now()-86400000).toISOString(), status={accepted:1,sourced:1,derived:0,claim_type:'SOURCED_FACT',validation_state:'SOURCED',contradiction_state:'UNCHALLENGED'}, mappedStatus={accepted:true,sourced:true,derived:false,claimType:'SOURCED_FACT',validationState:'SOURCED',contradictionState:'UNCHALLENGED'}, opportunity={id:'o',projectId:'p',title:'Controlled opening',humanHours:null};
const revision={goalId:'g',strategy:{opportunityIds:['o']},execution:{legs:[{opportunityId:'o',lastContactDay:1,deliveryDay:11,settlesDay:11}]}};
const contract={digest:'controlled',terms:{windowDays:30}};
function fixture(){
 const facts=[],sources=new Map(),states=new Map(),writes=[],events=[],observations=[];
 const knowledge={facts,sources,opportunities:new Map([['o',opportunity]]),estimates:new Map(),watermark:'controlled'};
 const digestOf=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
 const readModule=async p=>{
 switch(p){
 case '../../repos/register.ts':return {getWorkstream:async()=>({intent:'controlled'})};
 case '../goals/target.ts':return {readTarget:async()=>({projectId:'p',daysLeft:30,resources:'x'})};
 case '../cash/goalScenario.ts':return {composeGoalModel:async()=>({considered:[{opportunity,...priceModel}],estimates:[]})};
 case '../quant/knowledge.ts':return {loadCashKnowledge:async()=>knowledge,forgetKnowledge:()=>{}};
 case '../../db/database.ts':return {getDb:()=>({all:async(q,ids)=>ids.flatMap(id=>states.has(id)?[Object.fromEntries(Object.entries(states.get(id)).filter(([key])=>new RegExp('\\b'+key+'\\b').test(q.split('FROM')[0])))]:[])})};
 case '../cash/providers/instantly.ts':return {instantlyCapacity:async()=>({perDay:20}),instantlyMeasuredRates:async()=>null};
 case '../goals/portfolio.ts':return {statedContactsPerDay:()=>20,measuredReplyInterval:()=>null,withMeasuredReply:()=>{throw Error('unexpected outreach')}};
 case '../goals/evidenceAuthority.ts':return {assessOutreachRecord:()=>{throw Error('unexpected outreach')}};
 case '../goals/plan.ts':return {missingPermissions:async()=>[]};
 case '../../repos/cashCardFacts.ts':return {cardFactsForProject:async()=>facts};
 case '../../repos/research.ts':return {claimSources:async ids=>new Map(ids.filter(id=>sources.has(id)).map(id=>[id,sources.get(id)]))};
 case '../../repos/construction.ts':return {listProjectConstructionFacts:async()=>[]};
 case '../../repos/cashPortfolio.ts':return {listOpportunities:async()=>[]};
 case '../../repos/industry.ts':return {listNodes:async()=>[]};
 default: throw Error('unexpected import '+p);
 }};
 // Keep production factObservations at the exact input boundary; quant posterior and
 // surrounding provider/repo effects are controlled doubles. Count actual admitted observations.
 const inferCashQuantity=(k,q)=>{const o=factObservations(k,q);observations.push([q,o.map(x=>x.obs)]);return o.length?{distributionJustified:true,contested:false,used:o.map(x=>x.obs),sources:o.map(x=>x.obs.source)}:null};
 const nodeFor=(k,q)=>{const o=factObservations(k,q);observations.push([q,o.map(x=>x.obs)]);return {key:q,observations:o}};
 const reconstruct=({nodes},key)=>({estimates:Object.fromEntries(nodes.map(x=>[x.key,{distributionJustified:false,samples:[]}]))});
 const deps={readModule,digestOf,executionOutcomeScope,grounded:(kind,detail)=>({kind,detail}),inferCashQuantity,nodeFor,reconstruct,COLUMN:{},MONEY_FIELD:{},COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:[],cardFact:async()=>null,mayReplace:()=>true,recordCardFact:async x=>{writes.push(x);facts.push({...x,id:x.field,createdAt:date,updatedAt:date})},recordCashEvent:async x=>events.push(x),BRAIN:'BRAIN',clamp:(s,n)=>s.slice(0,n),ageOf:()=>{throw Error('unexpected graph observation')}};
 const api=new Function(...Object.keys(deps),source)(...Object.values(deps));
 function add(field,text=rec(field),value=rec(field),kind='EVIDENCE'){
  states.set(field,{id:field,...status,claim:text});
  sources.set(field,{sourceUrl:'https://controlled.invalid/'+field,sourceDate:date});
  facts.push({id:field,opportunityId:'o',projectId:'p',field,kind,value,claimId:field,createdAt:date,updatedAt:date});
 }
 async function write(field,claimText){
  states.set(field,{id:field,...status,claim:claimText});sources.set(field,{sourceUrl:'https://controlled.invalid/'+field,sourceDate:date});
  return api.writeEvidenceAnswerOrWhy({opportunity,field,needId:null,claim:{id:field,claim:claimText,...mappedStatus,sourceUrl:'https://controlled.invalid/'+field,sourceDate:date}});
 }
 return {api,facts,sources,states,writes,events,observations,add,write,load:()=>api.loadRevisionModel(revision,contract),fingerprint:()=>api.revisionEvidenceFingerprint('p')};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
async function writerReject(field,claimText){const h=fixture();assert.equal(await h.write(field,claimText),'NO_EXECUTION_RECORD');assert.equal(h.writes.length,0);assert.equal(h.events.length,0)}
(async()=>{
 const fee=rec('paymentFees');
 await test('actual writer rejects two incompatible fee records',()=>writerReject('paymentFees',fee+' then {"basisPoints":350,"fixedCents":40}'));
 await test('actual writer rejects a nested illustrative fee record',()=>writerReject('paymentFees','{"example":'+fee+'}'));
 await test('actual writer rejects an array of example records',()=>writerReject('paymentFees','['+fee+']'));
 await test('actual writer rejects duplicate JSON keys (last wins before)',()=>writerReject('paymentFees','{"basisPoints":100,"basisPoints":290,"fixedCents":30}'));
 await test('actual writer rejects escaped duplicate JSON key',()=>writerReject('paymentFees','{"basisPoints":100,"basis\\u0050oints":290,"fixedCents":30}'));
 await test('actual writer rejects partial contradictory record following valid one',()=>writerReject('paymentFees',fee+' then {"basisPoints":800}'));
 await test('actual writer rejects malformed contradictory record following valid one',()=>writerReject('paymentFees',fee+' then {"basisPoints":800,}'));
 await test('actual writer rejects partial contradictory timing record',()=>writerReject('executionSuccess',rec('executionSuccess')+' {"withinDays":60}'));
 await test('actual writer rejects partial same-outcome definition record',()=>writerReject('executionSuccess',rec('executionSuccess')+' {"definition":"DELIVERED_ACCEPTED_SETTLED_NO_REFUND"}'));
 await test('actual writer rejects extra context keys not in requested structure',()=>writerReject('paymentFees','{"basisPoints":290,"fixedCents":30,"example":true}'));
 for(const field of Object.keys(records))await test('actual writer preserves explicit '+field,async()=>{const h=fixture();assert.equal(await h.write(field,'Source states '+rec(field)),true);assert.deepEqual(JSON.parse(h.writes[0].value),records[field]);assert.equal(h.events.length,1)});
 await test('same fee twice in opposite key ordering is valid',async()=>{const h=fixture();assert.equal(await h.write('paymentFees','{"fixedCents":30,"basisPoints":290} '+fee),true);assert.deepEqual(JSON.parse(h.writes[0].value),records.paymentFees)});
 await test('distinct execution field and unrelated generic JSON do not block a valid outcome',async()=>{const h=fixture();assert.equal(await h.write('executionSuccess','{"unit":"hour"} '+rec('executionPayment')+' '+rec('executionSuccess')),true)});
 await test('writer-to-loader fee, costs, capacity and actual quant observation preserved',async()=>{const h=fixture();for(const f of ['paymentFees','deliveryCapacity','executionFixedCosts','executionSuccess'])assert.equal(await h.write(f,rec(f)),true);const result=await h.load(),l=result.legs[0];assert.deepEqual(l.fees,records.paymentFees);assert.deepEqual(l.capacity,records.deliveryCapacity);assert.deepEqual(l.fixedCosts,records.executionFixedCosts);assert.equal(l.executionSuccess.distributionJustified,true);assert.deepEqual(h.observations[0][1][0].value,{kind:'COUNT',successes:99,trials:100})});
 await test('loader rejects persisted valid but altered fee under same accepted claim',async()=>{const h=fixture();h.add('paymentFees',fee,'{"basisPoints":0,"fixedCents":0}');const l=(await h.load()).legs[0];assert.equal(l.fees,null);assert(!l.sources.includes('paymentFees'))});
 await test('loader rejects old first-record fee against ambiguous claim',async()=>{const h=fixture();h.add('paymentFees',fee+' and {"basisPoints":900,"fixedCents":30}',fee);assert.equal((await h.load()).legs[0].fees,null)});
 await test('loader rejects structured capacity under unrelated source text',async()=>{const h=fixture();h.add('deliveryCapacity','Supplier terms unspecified');assert.equal((await h.load()).legs[0].capacity,null)});
 await test('loader rejects altered success count before actual quant observation',async()=>{const h=fixture();h.add('executionSuccess',rec('executionSuccess'),JSON.stringify({...records.executionSuccess,successes:100}));const l=(await h.load()).legs[0];assert.equal(l.executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0)});
 await test('loader rejects recommendation with current sourced claim before quant observation',async()=>{const h=fixture();h.add('executionSuccess',rec('executionSuccess'),rec('executionSuccess'),'RECOMMENDATION');assert.equal((await h.load()).legs[0].executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0)});
 await test('loader rejects duplicate-key stored fee even if last value matches claim',async()=>{const h=fixture();h.add('paymentFees',fee,'{"basisPoints":999,"basisPoints":290,"fixedCents":30}');assert.equal((await h.load()).legs[0].fees,null)});
 await test('loader permits canonical key reordering and retains accepted claim',async()=>{const h=fixture();h.add('paymentFees',fee,'{"fixedCents":30,"basisPoints":290}');const l=(await h.load()).legs[0];assert.deepEqual(l.fees,records.paymentFees);assert(l.sources.includes('paymentFees'))});
 await test('claim-only contradiction changes review identity and retained fingerprint',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();h.states.get('paymentFees').claim+=' conflicting {"basisPoints":0,"fixedCents":0}';const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('withdrawn source still rejects previously exact record',async()=>{const h=fixture();h.add('paymentFees');h.states.get('paymentFees').accepted=0;assert.equal((await h.load()).legs[0].fees,null)});
 for(const [label,change] of [['contested',{contradiction_state:'CONTESTED'}],['refuted',{contradiction_state:'REFUTED'}],['unverified',{validation_state:'NO_EVIDENCE'}],['derived',{derived:1}],['forecast',{claim_type:'FORECAST'}],['missing derived status',{derived:null}]])await test('loader rejects still accepted '+label+' operational claim and changes both identities',async()=>{const h=fixture();h.add('paymentFees');h.add('executionSuccess');const a=await h.load(),af=await h.fingerprint();Object.assign(h.states.get('paymentFees'),change);Object.assign(h.states.get('executionSuccess'),change);h.observations.length=0;const b=await h.load();assert.equal(b.legs[0].fees,null);assert.equal(b.legs[0].executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('loader accepts current exact quotation with supported status',async()=>{const h=fixture();h.add('paymentFees');Object.assign(h.states.get('paymentFees'),{claim_type:'QUOTATION',contradiction_state:'SUPPORTED'});assert.deepEqual((await h.load()).legs[0].fees,records.paymentFees)});
 await test('source expires without any card or claim text change and changes both identities',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();h.sources.get('paymentFees').validUntil=new Date(Date.now()-1000).toISOString();const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 const ledger=JSON.parse(fs.readFileSync(ledgerPath,'utf8')),sha=crypto.createHash('sha256').update(fs.readFileSync(ledgerPath)).digest('hex');
 await test('actual unqualified D9 statements and source quotes cannot be execution records',async()=>{
  assert.equal(sha,'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');
  let attempted=0,written=0;const positive=[];
  const h=fixture();
  for(const c of Object.values(ledger.claims))for(const kind of ['statement','quote'])if(typeof c[kind]==='string')for(const field of h.api.EXECUTION_EVIDENCE_FIELDS){attempted++;const r=await h.write(field,c[kind]);if(r===true){written++;positive.push([c.id,kind,field])}}
  console.log('D9_ACTUAL',JSON.stringify({sha,claims:Object.keys(ledger.claims).length,attempted,written,positive}));assert.equal(written,0);
 });
 if(nativeReport)await test('actual newly audited native packet economics display snippets cannot become execution records',async()=>{
  const raw=fs.readFileSync(nativeReport,'utf8');
  assert.match(raw,/SERVING_REVISION 56b95c53e2ce08a266beea23020175855351e2ff/);
  assert.match(raw,/COMPLETE_WITH_GAPS/);assert.match(raw,/aud_1ab09d6ad88c4962962b.*REDO/);
  const rows=[...raw.matchAll(/^\s+claim\s+(clm_[0-9a-f]+) economics signal — · (.+)$/gm)];
  assert.equal(rows.length,2);
  const h=fixture();let attempted=0,written=0;
  for(const [,id,displayText] of rows)for(const field of h.api.EXECUTION_EVIDENCE_FIELDS){attempted++;if(await h.write(field,displayText)===true)written++}
  console.log('NATIVE_DISPLAY_ACTUAL',JSON.stringify({sha:crypto.createHash('sha256').update(raw).digest('hex'),claims:rows.map(r=>r[1]),attempted,written,scope:'display snippets only, not full claim bodies'}));assert.equal(written,0);
 });
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
