'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto'),ts=require('typescript');
const {evaluateRevision,fixture,revisionDigest}=require('./commercial_slice.cjs');
const [root,mode]=process.argv.slice(2);
const text=fs.readFileSync(root+'/server/services/planning/revisionModel.ts','utf8');
const source=ts.createSourceFile('revisionModel.ts',text,ts.ScriptTarget.Latest,true);
const selected=source.statements.filter(s=>ts.isFunctionDeclaration(s)&&s.name?.text==='loadRevisionModel'||ts.isFunctionDeclaration(s)&&['sourceValidity','arrangementAggregate'].includes(s.name?.text));
assert(selected.some(s=>s.name.text==='loadRevisionModel'));
const code=selected.map(s=>s.getText(source).replace(/^export /,'')).join('\n').replace(/\bimport\(/g,'readModule(')+'\nreturn loadRevisionModel;';
const js=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(js.diagnostics.length,0);
const old=fs.readFileSync(process.env.G2_DEFECT_PATH||'../g2-native-proof-owned/evidence/defectInjection.ts','utf8');
assert.equal(crypto.createHash('sha256').update(old).digest('hex'),'2e5aa132af1060b38ac8ceb60e659ac73abf15454525e525bfeb17fbcf377533');assert(old.includes("a future-dated source"));
const now=Date.now(), date=days=>new Date(now+days*86400000).toISOString();
const claim=(over={})=>({sourceUrl:'https://fixture.example/price',sourceDate:date(-5),...over});
async function run({src=claim(),field='price',accepted=1,sourced=1,inferred=false,card=false,unknown=false,assumption=false}={}){
 const f=fixture(),one=f.model.legs[0].model,leg=f.model.legs[0];
 const ref={kind:card?'CARD_FACT':'CLAIM',ref:'price-input'};
 if(inferred)one[field].inferred={...one[field].inferred,sources:[ref]};
 else {one[field].source=ref;one[field].provenance=assumption?'ASSUMPTION':'EVIDENCE'}
 const values={deliveryCapacity:leg.capacity,paymentFees:leg.fees,executionFixedCosts:leg.fixedCosts};
 const facts=Object.entries(values).map(([field,v])=>({id:field,opportunityId:'o',kind:'EVIDENCE',claimId:field,field,value:JSON.stringify(v)}));
 const sources=new Map(facts.map(x=>[x.claimId,claim()]));if(!unknown&&!card)sources.set(ref.ref,src);
 const knowledge={facts,sources,watermark:'controlled',estimates:new Map()};
 const rows=[...facts.map(x=>({id:x.claimId,accepted:1,sourced:1})),{id:ref.ref,accepted,sourced}];
 const modules={
  '../../repos/register.ts':{getWorkstream:async()=>({intent:'controlled'})},
  '../goals/target.ts':{readTarget:async()=>({projectId:'p',resources:'200 contacts a day',daysLeft:30})},
  '../cash/goalScenario.ts':{composeGoalModel:async()=>({considered:[one],estimates:[]})},
  '../quant/knowledge.ts':{loadCashKnowledge:async()=>knowledge,forgetKnowledge:()=>{}},
  '../cash/providers/instantly.ts':{instantlyCapacity:async()=>({perDay:200}),instantlyMeasuredRates:async()=>null},
  '../goals/portfolio.ts':{statedContactsPerDay:()=>f.model.contactsPerDay,measuredReplyInterval:()=>null,withMeasuredReply:x=>x},
  '../goals/evidenceAuthority.ts':{assessOutreachRecord:()=>null},
  '../goals/plan.ts':{missingPermissions:async()=>[]}
 };
 const read=async name=>{assert(modules[name],name);return modules[name]};
 const load=new Function('readModule','claimStates','grounded','digestOf','validExecutionEvidence','operationalEstimate','executionOutcomeScope',js.outputText)(read,async ids=>rows.filter(x=>ids.includes(x.id)),(basis,detail)=>({basis,detail,evidence:[]}),v=>JSON.stringify(v),()=>true,()=>leg.executionSuccess,()=>leg.operationalScope);
 const model=await load(f.r,f.contract);
 // Preserve the exact producer's real gaps and use actual native forecast closure;
 // setup/operational profiles are controlled stubs, never real qualification.
 const ev=evaluateRevision({revision:f.r,digest:revisionDigest(f.r),contract:f.contract,model,required:null,worlds:500});
 return {gaps:model.gaps,forecast:ev.financial.status,acceptedIds:ev.financial.acceptedIds};
}
const cases=[
 ['current accepted direct claim',{},false],
 ['future dated direct price (historical UM-4 defect class)',{src:claim({sourceDate:date(10)})},true],
 ['expired vendor cost',{field:'directCost',src:claim({validUntil:date(-1)})},true],
 ['invalidated acquisition inference',{field:'respond',inferred:true,src:claim({invalidationMetAt:date(-1)})},true],
 ['malformed claim date',{src:claim({sourceDate:'unknown'})},true],
 ['missing claim date',{src:claim({sourceDate:null})},true],
 ['missing claim URL',{src:claim({sourceUrl:null})},true],
 ['invalid expiry',{src:claim({validUntil:'unknown'})},true],
 ['unverified claim',{accepted:0},true],
 ['unsourced claim',{sourced:0},true],
 ['missing claim record',{unknown:true},true],
 ['unlinked evidence card',{card:true},true],
 ['person proposal not misclassified as evidence',{card:true,assumption:true},false],
 ['long-horizon direct price older than existing structural three-year bar',{src:claim({sourceDate:date(-1100)})},true],
 ['historical inferred input preserves quantitative recency policy',{inferred:true,src:claim({sourceDate:date(-800)})},false],
 ];
(async()=>{let passed=0,failed=[],receipts=[];for(const [name,change,expected] of cases){try{const x=await run(change);receipts.push({name,...x});assert.equal(x.gaps.length>0,expected,JSON.stringify(x));if(expected)assert.equal(x.forecast,'CANDIDATE_ONLY');passed++;console.log('PASS',name)}catch(e){failed.push(name);console.log('FAIL',name,e.message)}}console.log(JSON.stringify({mode,passed,failed,receipts}));assert.equal(failed.length,mode==='red'?9:0)})().catch(e=>{console.error(e);process.exitCode=1});
