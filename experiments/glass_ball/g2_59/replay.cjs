'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('typescript'),crypto=require('node:crypto');
const {evaluateRevision,fixture,revisionDigest}=require('./commercial_slice.cjs');
const [root,mode]=process.argv.slice(2);
const funcs=(path,names,extra='')=>{const src=ts.createSourceFile(path,fs.readFileSync(root+'/'+path,'utf8'),ts.ScriptTarget.Latest,true);assert.equal(src.parseDiagnostics.length,0);const statements=src.statements.filter(s=>ts.isFunctionDeclaration(s)&&names.includes(s.name?.text));const out=ts.transpileModule(statements.map(s=>s.getText(src).replace(/^export /,'')).join('\n').replace(/\bimport\(/g,'readModule(')+extra,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(out.diagnostics.length,0);return out.outputText;};
const p=funcs('server/services/cash/goalScenario.ts',['estimatedFromArrangement','reconstructedSupplyCostPerDeal','arrangementClose','commissionRevenue','gridOver','thinned','productQuantiles','scaledSpec','arrangementLineageRefs'],'\nreturn {estimatedFromArrangement,reconstructedSupplyCostPerDeal,arrangementClose,commissionRevenue};');
const producer=new Function('transferOf','arrangementOpening','priceAsVariable','SPREAD_FLOOR','Z90','LOG_GRID_POINTS','COMMISSION_SWEEP',p)(()=>null,(_a,_b,price)=>price,()=>null,{COMPARABLE:0.1},1.28,64,{low:.05,high:.2});
const code=funcs('server/services/planning/revisionModel.ts',['loadRevisionModel','sourceValidity','arrangementAggregate','numericClaimRefs'],'\nreturn loadRevisionModel;');
const now=Date.now(),date=days=>new Date(now+days*86400000).toISOString(),claim=(over={})=>({sourceUrl:'https://fixture.example/price',sourceDate:date(-5),...over});
const refs=(x)=>x.inferred?.sources?.map(s=>s.kind+':'+s.ref)??[];
const estimate=(v,sources)=>({tier:'DIRECT',p10:v,p50:v,p90:v,observations:3,sources,evidence:{values:[v,v,v],low:v,high:v,events:10000,observations:3}});
const design=(sources=['claim:price'],other={})=>({key:'abc',stress:{exposure:'SAFE'},design:{aggregation:'SINGLE_BUYER',base:'SUBCONTRACT'},value:estimate(1000,sources),supplyCost:estimate(20,['claim:cost']),conversion:estimate(.5,['claim:close']),...other});
const prior=fs.readFileSync(process.env.G2_ACTUAL_GOALS||'../g2-native-dec28-524128-owned/evidence/goals.txt');assert.equal(crypto.createHash('sha256').update(prior).digest('hex'),'50e5759664abf9afcc83a756eaebcf6bfecceccc737472a879fcebd2b3db1d95');
async function run({field='price',lineage=['claim:price'],changes={},commission=false,priceLineage=['claim:price'],legacy=false}={}){
 const f=fixture(),one=f.model.legs[0].model,leg=f.model.legs[0],id='arr_abc';
 f.r.strategy.opportunityIds=[id];f.r.execution.legs[0].opportunityId=id;f.r.chain[0].opportunityId=id;one.opportunity.id=id;
 const a=design(field==='price'&&!commission?lineage:priceLineage,{supplyCost:estimate(20,field==='directCost'?lineage:['claim:cost']),conversion:estimate(.5,field==='close'?lineage:['claim:close']),...(commission?{design:{aggregation:'SINGLE_BUYER',base:'BROKER'},commission:estimate(.1,lineage),value:estimate(10000,priceLineage)}:{})});
 const price=producer.estimatedFromArrangement(a,{beforeProofCents:50000});
 let v=field==='price'?(commission?producer.commissionRevenue(a,price).revenue:price):field==='directCost'?producer.reconstructedSupplyCostPerDeal(a):producer.arrangementClose(a,price.source);
 assert(v&&v.provenance==='EVIDENCE');if(legacy)delete v.inferred.sources;one[field]=v;
 const values={deliveryCapacity:leg.capacity,paymentFees:leg.fees,executionFixedCosts:leg.fixedCosts};
 const facts=Object.entries(values).map(([field,v])=>({id:field,opportunityId:id,kind:'EVIDENCE',claimId:field,field,value:JSON.stringify(v)}));
 const sources=new Map(facts.map(x=>[x.claimId,claim()]));
 const direct=new Map(['price','cost','close','take','fifth','sixth','seventh'].map(n=>[n,{src:claim(),accepted:1,sourced:1,...changes[n]}]));
 const rows=[...facts.map(x=>({id:x.claimId,accepted:1,sourced:1})),...Array.from(direct,([id,v])=>({id,accepted:v.accepted,sourced:v.sourced}))];
 const requested=[];
 const knowledge={facts,sources,watermark:'controlled',estimates:new Map()};
 const modules={
  '../../repos/register.ts':{getWorkstream:async()=>({intent:'controlled'})},
  '../goals/target.ts':{readTarget:async()=>({projectId:'p',resources:'200 contacts a day',daysLeft:30})},
  '../cash/goalScenario.ts':{composeGoalModel:async()=>({considered:[],estimates:[one]})},
  '../quant/knowledge.ts':{loadCashKnowledge:async()=>knowledge,forgetKnowledge:()=>{}},
  '../../repos/research.ts':{claimSources:async ids=>{requested.push(...ids);return new Map(ids.filter(id=>direct.has(id)&&direct.get(id).src).map(id=>[id,direct.get(id).src]));}},
  '../cash/providers/instantly.ts':{instantlyCapacity:async()=>({perDay:200}),instantlyMeasuredRates:async()=>null},
  '../goals/portfolio.ts':{statedContactsPerDay:()=>f.model.contactsPerDay,measuredReplyInterval:()=>null,withMeasuredReply:x=>x},
  '../goals/evidenceAuthority.ts':{assessOutreachRecord:()=>null},
  '../goals/plan.ts':{missingPermissions:async()=>[],goalArrangements:async()=>[a]}
 };
 const load=new Function('readModule','claimStates','grounded','digestOf','validExecutionEvidence','operationalEstimate','executionOutcomeScope',code)(async n=>{assert(modules[n],n);return modules[n]},async ids=>rows.filter(x=>ids.includes(x.id)),(basis,detail,evidence=[])=>({basis,detail,evidence}),v=>JSON.stringify(v),()=>true,()=>leg.executionSuccess,()=>leg.operationalScope);
 const model=await load(f.r,f.contract);
 const ev=evaluateRevision({revision:f.r,digest:revisionDigest(f.r),contract:f.contract,model,required:null,worlds:500});
 return {refs:refs(v),requested,gaps:model.gaps,forecast:ev.financial.status,acceptedIds:ev.financial.acceptedIds};
}
const cases=[
 ['valid reconstructed price outside card graph',{lineage:['claim:price']},false,['CLAIM:price']],
 ['withdrawn reconstructed cost',{field:'directCost',lineage:['claim:cost'],changes:{cost:{accepted:0}}},true,['CLAIM:cost']],
 ['expired close study',{field:'close',lineage:['claim:close'],changes:{close:{src:claim({validUntil:date(-1)})}}},true,['CLAIM:close']],
 ['missing source claim',{lineage:['claim:absent']},true,['CLAIM:absent']],
 ['future source',{changes:{price:{src:claim({sourceDate:date(2)})}}},true,['CLAIM:price']],
 ['non-claim construction fact',{lineage:['fact:private']},true,['OTHER:fact:private']],
 ['unverified opportunity price',{lineage:['opp:private']},true,['OTHER:opp:private']],
 ['aftercare signal not settled receipt',{lineage:['cash_event:private']},true,['OTHER:cash_event:private']],
 ['empty lineage',{lineage:[]},true,['OTHER:arrangement-lineage-missing']],
 ['legacy collapsed OTHER no usable lineage',{legacy:true},true,[]],
 ['mixed current price and unverified commission',{commission:true,lineage:['claim:take'],changes:{take:{sourced:0}}},true,['CLAIM:price','CLAIM:take']],
 ['missing price lineage must not be masked by current commission',{commission:true,priceLineage:[],lineage:['claim:take']},true,['OTHER:arrangement-lineage-missing','CLAIM:take']],
 ['missing take lineage must not be masked by current price',{commission:true,lineage:[]},true,['CLAIM:price','OTHER:arrangement-lineage-missing']],
 ['both current commission sources',{commission:true,lineage:['claim:take']},false,['CLAIM:price','CLAIM:take']],
 ['multiple claims incl seventh not skipped',{lineage:['claim:price','claim:cost','claim:close','claim:take','claim:fifth','claim:sixth','claim:seventh'],changes:{seventh:{accepted:0}}},true,['CLAIM:price','CLAIM:cost','CLAIM:close','CLAIM:take','CLAIM:fifth','CLAIM:sixth','CLAIM:seventh']],
 ['valid close claim',{field:'close',lineage:['claim:close']},false,['CLAIM:close']],
 ];
(async()=>{let passed=0,failed=[],rows=[];for(const [name,input,hold,lineage] of cases){try{const x=await run(input);rows.push({name,...x});assert.deepEqual([...new Set(x.refs)],lineage);assert.equal(x.gaps.length>0,hold,JSON.stringify(x));if(hold){assert.equal(x.forecast,'CANDIDATE_ONLY');assert.equal(x.acceptedIds,null)}if(name==='valid close claim'){assert.equal(x.forecast,'ACCEPTED');assert.deepEqual(x.acceptedIds,['arr_abc'])}passed++;console.log('PASS',name)}catch(e){failed.push(name);console.log('FAIL',name,e.message)}}console.log(JSON.stringify({mode,passed,failed,rows}));if(mode==='green')assert.equal(failed.length,0);else assert(failed.length>=12)})().catch(e=>{console.error(e);process.exitCode=1})
