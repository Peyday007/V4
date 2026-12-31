import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [knowledgePath,figuresPath,scenarioPath,modules,mode='before']=process.argv.slice(2);
const imp=p=>import(pathToFileURL(resolve(p)).href);
const figures=await imp(figuresPath);
const {readSettlementDays}=figures;
const {reconstruct}=await imp(modules+'/server/services/quant/reconstruct.ts');
const {DISTRIBUTION_TIERS}=await imp(modules+'/server/domain/quant.ts');
const exportCode=readFileSync(modules+'/server/services/quant/export.ts','utf8').split('\n').filter(l=>!l.startsWith('import ')&&!/^export \{[^}]+\} from /.test(l)).join('\n').replace(/^export /gm,'');
const {inputSample,toScenarioInputScaled}=Function('DISTRIBUTION_TIERS',stripTypeScriptTypes(exportCode)+'\nreturn {inputSample,toScenarioInputScaled}')(DISTRIBUTION_TIERS);
const source=readFileSync(knowledgePath,'utf8'), scenario=readFileSync(scenarioPath,'utf8');
const fn=(src,n)=>{let m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(src);if(!m)throw Error(n);const j=src.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return src.slice(m.index,j+3).replace(/^export /,'')};
const begin=source.indexOf('export const CASH_QUANTITIES = {'),end=source.indexOf('} as const;',begin);
const constants=source.slice(begin,end+'} as const;'.length).replace(/^export /,'');
const cache=source.match(/^const factObservationCache = .*$/m)?.[0];
let factsFn=fn(source,'factObservations');
if(mode==='gate')factsFn=factsFn.replace('const days = readDayRange(fact.value);','const settlementUpper = readSettlementDays(fact.value); const stated = settlementUpper !== null ? readDayRange(fact.value) : null; const days = stated?.high === settlementUpper ? stated : null;');
const knowledgeSlice=[constants,cache,factsFn,...['readDayRange','lineageOf','priceBand','contextOf','contextFor','executionContext','ledgerValue','ledgerObservations','holdsOwnEvidence','observationsFor','nodeFor','inferCashQuantity'].map(n=>fn(source,n))].join('\n');
const {inferCashQuantity,factObservations,observationsFor}=Function(...Object.keys(figures),'reconstruct',stripTypeScriptTypes(knowledgeSlice)+'\nreturn {inferCashQuantity,factObservations,observationsFor}')(...Object.values(figures),reconstruct);
const start=scenario.indexOf("  const ttc = fact('timeToFirstCash');"),end2=scenario.indexOf("  const costFact = fact('directCosts');",start);
const scenarioSlice=['known','unknown','kindToProvenance','inferOr','estimateInput','selectedObservationEvidence','selectedEvidenceFields','sellingDays'].map(n=>fn(scenario,n)).join('\n')+'\nfunction fixture(row,readSettlementDays,knowledge,opportunity,now){const fact=()=>row;\n'+scenario.slice(start,end2)+'return daysToCash;}';
const {fixture,sellingDays}=Function('inferCashQuantity','toScenarioInputScaled','inputSample',stripTypeScriptTypes(scenarioSlice)+'\nreturn {fixture,sellingDays}')(inferCashQuantity,toScenarioInputScaled,inputSample);

const now=new Date('2026-12-30T12:00:00Z');
const o=(id,mechanism='EXPLICIT_PAID_REQUEST',more={})=>({id,title:'Controlled timing card '+id,mechanism,industry:'controlled',priceCents:1000,opportunitySignal:'controlled',duplicateOfId:null,...more});
const fact=(id,opportunityId,value)=>({id,opportunityId,field:'timeToFirstCash',value,kind:'EVIDENCE',claimId:'claim-'+id,createdAt:'2026-12-30T00:00:00.000Z'});
const own=o('target'), a=o('a'), b=o('b'), other=o('z','OTHER_MECHANISM');
const notTerm='Payouts arrive in 7 business days.';
const snapshot=(label,target,pop,facts,row,selector)=>{
 const k={facts,opportunities:new Map(pop.map(x=>[x.id,x])),sources:new Map(facts.map(f=>[f.claimId,{sourceUrl:'https://example.test/terms/'+f.id,sourcePublisher:'controlled '+f.id}])),routeMoney:new Map(),estimates:new Map(),lessons:[]};
 const obs=factObservations(k,'daysToCash').map(x=>({id:x.obs.id,value:x.obs.value,source:x.obs.source,observedAt:x.obs.observedAt}));
 const scoped=observationsFor(k,'daysToCash',target).map(x=>({id:x.id,context:x.context,broad:x.broad}));
 const est=inferCashQuantity(k,'daysToCash',target,now);
 const m=fixture(row,readSettlementDays,k,target,now);
 const r={label,own:row?.value??null,observations:obs,scoped,est:est?{tier:est.tier,used:est.used,p05:est.p05,p50:est.p50,p95:est.p95,distributionJustified:est.distributionJustified,sources:est.sources}:null,model:{value:m.value,low:m.low,high:m.high,provenance:m.provenance,source:m.source,inferred:m.inferred?{tier:m.inferred.tier,justified:m.inferred.justified}:null},deadline:sellingDays(m,8)};
 return {...r,pass:selector(r)};
};
const fallback=r=>r.observations.length===0&&r.est===null&&r.model.value===null&&r.model.provenance==='UNKNOWN'&&!r.model.inferred&&r.model.low===3&&r.model.high===60&&r.model.source===null;
const validObserved=(r,id,low,high)=>r.observations.some(x=>x.id==='fact:'+id&&x.source.ref==='claim-'+id&&(low===high?x.value.kind==='POINT'&&x.value.value===low:x.value.kind==='RANGE'&&x.value.low===low&&x.value.high===high));
const fixtures=[
 snapshot('invalid own fact',own,[own],[fact('1','target',notTerm)],fact('1','target',notTerm),fallback),
 snapshot('invalid same mechanism comparable',own,[own,a],[fact('2','a','Payment due in 30 days after invoice.')],null,fallback),
 snapshot('invalid broad other mechanism',own,[own,other],[fact('3','z','Payouts arrive in 7 days after delivery.')],null,fallback),
 snapshot('invalid two independent comparables',own,[own,a,b],[fact('4','a',notTerm),fact('5','b','Outgoing payments arrive in 7 days.')],null,fallback),
 snapshot('invalid sameBuyer constructed route',{...o('constructed'),sameBuyer:['a']},[a],[fact('6','a','Payouts arrive in 7 days if approved.')],null,fallback),
 snapshot('valid point + invalid alternate same mechanism',own,[own,a,b],[fact('7','a','Payouts arrive in 14 days.'),fact('8','b',notTerm)],null,r=>r.observations.length===1&&validObserved(r,'7',14,14)&&r.est?.used.length===1&&r.est?.used[0]==='fact:7'&&r.est?.tier==='COMPARABLE'&&r.model.provenance==='UNKNOWN'),
 snapshot('valid range raw and target adverse bound',own,[own],[fact('9','target','Payouts arrive in 7–14 days.')],fact('9','target','Payouts arrive in 7–14 days.'),r=>validObserved(r,'9',7,14)&&r.model.value===14&&r.model.provenance==='EVIDENCE'),
 snapshot('valid zero inclusive raw observation direct upper',own,[own],[fact('10','target','Payouts arrive in 0–7 days.')],fact('10','target','Payouts arrive in 0–7 days.'),r=>validObserved(r,'10',0,7)&&r.model.value===7&&r.model.provenance==='EVIDENCE'),
 snapshot('valid immediate raw observation direct zero',own,[own],[fact('11','target','Paid at checkout.')],fact('11','target','Paid at checkout.'),r=>validObserved(r,'11',0,0)&&r.model.value===0&&r.model.provenance==='EVIDENCE'),
 snapshot('historical exact negative Lugg',own,[own],[fact('12','target','Lugg pays out at the end of every workday, plus tips.')],fact('12','target','Lugg pays out at the end of every workday, plus tips.'),fallback),
 snapshot('historical exact negative Lead Smart',own,[own],[fact('13','target','Lead Smart pays monthly, around the 10th, for the previous month.')],fact('13','target','Lead Smart pays monthly, around the 10th, for the previous month.'),fallback),
 snapshot('historical invoice-only exact negative',own,[own],[fact('14','target','Dispatch fees are invoiced weekly.')],fact('14','target','Dispatch fees are invoiced weekly.'),fallback)
];
const alternate=[
 snapshot('target explicit incomplete with valid lone comparable',own,[own,a],[fact('15','target',notTerm),fact('16','a','Payouts arrive in 14 days.')],fact('15','target',notTerm),()=>true),
 snapshot('target explicit incomplete with two independent valid comparables',own,[own,a,b],[fact('17','target',notTerm),fact('18','a','Payouts arrive in 14 days.'),fact('19','b','Payouts arrive in 10 days.')],fact('17','target',notTerm),()=>true),
 snapshot('target explicit incomplete with sameBuyer valid term',{...o('constructed'),sameBuyer:['a']},[a],[fact('20','a','Payouts arrive in 14 days.')],fact('21','constructed',notTerm),()=>true),
 snapshot('zero interval valid comparable alone',own,[own,a],[fact('22','a','Payouts arrive in 0–7 days.')],null,()=>true),
 snapshot('zero immediate valid comparable alone',own,[own,a],[fact('23','a','Paid at checkout.')],null,()=>true)
];
const blob=(p)=>{let b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
console.log(JSON.stringify({classification:'Controlled native source-slice knowledge/consumer cases with project scope variants; alternate rows are diagnostic not acceptance criteria; no actual market evidence.',knowledgeBlob:blob(knowledgePath),figuresBlob:blob(figuresPath),scenarioBlob:blob(scenarioPath),moduleHashes:Object.fromEntries(['quant/reconstruct','quant/pool','quant/export','scenario/expr','scenario/random'].map(p=>[p,blob(modules+'/server/services/'+p+'.ts')])),node:process.version,pass:fixtures.filter(r=>r.pass).length,total:fixtures.length,fixtures,alternate},null,2));if(fixtures.some(r=>!r.pass))process.exitCode=1;
