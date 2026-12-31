import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [knowledgePath,figuresPath,scenarioPath,modules,mode='before']=process.argv.slice(2);
const imp=p=>import(pathToFileURL(resolve(p)).href);
const {readSettlementDays}=await imp(figuresPath);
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
const {inferCashQuantity}=Function('readSettlementDays','reconstruct',stripTypeScriptTypes(knowledgeSlice)+'\nreturn {inferCashQuantity}')(readSettlementDays,reconstruct);
const start=scenario.indexOf("  const ttc = fact('timeToFirstCash');"),end2=scenario.indexOf("  const costFact = fact('directCosts');",start);
const scenarioSlice=['known','unknown','kindToProvenance','inferOr','estimateInput','selectedObservationEvidence','selectedEvidenceFields','sellingDays'].map(n=>fn(scenario,n)).join('\n')+'\nfunction fixture(row,readSettlementDays,knowledge,opportunity,now){const fact=()=>row;\n'+scenario.slice(start,end2)+'return daysToCash;}';
const {fixture,sellingDays}=Function('inferCashQuantity','toScenarioInputScaled','inputSample',stripTypeScriptTypes(scenarioSlice)+'\nreturn {fixture,sellingDays}')(inferCashQuantity,toScenarioInputScaled,inputSample);
const cases=[
['Lugg historical exact wording','Lugg pays out at the end of every workday, plus tips.',null],
['Lead Smart historical exact wording','Lead Smart pays monthly, around the 10th, for the previous month.',null],
['invoice historical exact wording','Dispatch fees are invoiced weekly.',null],
['business held direct','Payouts arrive in 7 business days.',null],
['business range held direct','Payouts arrive in 7–14 business days.',null],
['invoice relative','Payment due in 30 days after invoice.',null],
['delivery held','Payouts arrive in 7 days after delivery.',null],
['conditional held','Payouts arrive in 7 days if approved.',null],
['outgoing held','Outgoing payments arrive in 7 days.',null],
['explicit point control','Payouts arrive in 14 days.',14],
['explicit range control','Payouts arrive in 7–14 days.',14],
];
const now=new Date('2026-12-30T12:00:00Z');
const rows=cases.map(([label,text,expected],i)=>{
  const id='controlled-opening',claim='controlled-source',opportunity={id,title:'Controlled timing card',mechanism:'EXPLICIT_PAID_REQUEST',industry:'controlled',priceCents:1000,opportunitySignal:'controlled',duplicateOfId:null};
  const fact={id:'fact-'+i,opportunityId:id,field:'timeToFirstCash',value:text,kind:'EVIDENCE',claimId:claim,createdAt:'2026-12-30T00:00:00.000Z'};
  const k={facts:[fact],opportunities:new Map([[id,opportunity]]),sources:new Map([[claim,{sourceUrl:'https://example.test/terms',sourcePublisher:'controlled'}]]),routeMoney:new Map(),estimates:new Map(),lessons:[]};
  const est=inferCashQuantity(k,'daysToCash',opportunity,now);
  const m=fixture(fact,readSettlementDays,k,opportunity,now);
  const valid=expected===null?m.value===null&&m.provenance==='UNKNOWN'&&!m.inferred&&m.low===3&&m.high===60:m.value===expected&&m.provenance==='EVIDENCE';
  return {label,text,expected,directReader:readSettlementDays(text),est:est?{tier:est.tier,used:est.used,p05:est.p05,p50:est.p50,p95:est.p95}:null,model:{value:m.value,low:m.low,high:m.high,provenance:m.provenance,source:m.source,inferred:m.inferred?{tier:m.inferred.tier,justified:m.inferred.justified}:null},deadline:sellingDays(m,8),pass:valid};
});
const blob=(p)=>{let b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
console.log(JSON.stringify({classification:'Controlled exact native source slices, native G2-70 projected reconstruction and pool; no actual market observations.',mode,node:process.version,knowledgeBlob:blob(knowledgePath),figuresBlob:blob(figuresPath),scenarioBlob:blob(scenarioPath),moduleHashes:Object.fromEntries(['quant/reconstruct','quant/pool','quant/export','scenario/expr','scenario/random'].map(p=>[p,blob(modules+'/server/services/'+p+'.ts')])),pass:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));if(rows.some(r=>!r.pass))process.exitCode=1;
