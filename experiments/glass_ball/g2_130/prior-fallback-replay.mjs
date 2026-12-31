import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [knowledgePath,figuresPath,scenarioPath,modules,deadlinePath]=process.argv.slice(2);
const imp=p=>import(pathToFileURL(resolve(p)).href);
const figures=await imp(figuresPath);
const {readSettlementDays}=figures;
const {reconstruct}=await imp(modules+'/server/services/quant/reconstruct.ts');
const {ageOf,observationChronologyIssue}=await imp(modules+'/server/services/quant/pool.ts');
const {DISTRIBUTION_TIERS}=await imp(modules+'/server/domain/quant.ts');
const exportCode=readFileSync(modules+'/server/services/quant/export.ts','utf8').split('\n').filter(l=>!l.startsWith('import ')&&!/^export \{[^}]+\} from /.test(l)).join('\n').replace(/^export /gm,'');
const {inputSample,toScenarioInputScaled}=Function('DISTRIBUTION_TIERS',stripTypeScriptTypes(exportCode)+'\nreturn {inputSample,toScenarioInputScaled}')(DISTRIBUTION_TIERS);
const source=readFileSync(knowledgePath,'utf8'), scenario=readFileSync(scenarioPath,'utf8');
const fn=(src,n)=>{let m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(src);if(!m)throw Error(n);const j=src.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return src.slice(m.index,j+3).replace(/^export /,'')};
const begin=source.indexOf('export const CASH_QUANTITIES = {'),end=source.indexOf('} as const;',begin);
const constants=source.slice(begin,end+'} as const;'.length).replace(/^export /,'');
const cache=source.match(/^const factObservationCache = .*$/m)?.[0];
let factsFn=fn(source,'factObservations');
const deadline=readFileSync(deadlinePath,'utf8');
const idStart=deadline.indexOf('export const CASH_IDENTITIES = ['),idEnd=deadline.indexOf('] as const;',idStart)+'] as const;'.length;
const {routeMoneyStatement,CASH_IDENTITIES}=Function(stripTypeScriptTypes([deadline.slice(idStart,idEnd).replace(/^export /,''),fn(deadline,'sum'),fn(deadline,'routeMoneyStatement')].join('\n'))+'\nreturn {routeMoneyStatement,CASH_IDENTITIES}')();
const knowledgeSlice=[constants,cache,factsFn,...['readDayRange','lineageOf','priceBand','contextOf','contextFor','executionContext','ledgerValue','ledgerObservations','holdsOwnEvidence','observationsFor','nodeFor','inferCashQuantity'].map(n=>fn(source,n))].join('\n');
const {inferCashQuantity,factObservations,observationsFor}=Function(...Object.keys(figures),'reconstruct','routeMoneyStatement',stripTypeScriptTypes(knowledgeSlice)+'\nreturn {inferCashQuantity,factObservations,observationsFor}')(...Object.values(figures),reconstruct,routeMoneyStatement);
const start=scenario.indexOf("  const ttc = fact('timeToFirstCash');"),end2=scenario.indexOf("  const costFact = fact('directCosts');",start);
const scenarioSlice=['known','unknown','kindToProvenance','inferOr',...(scenario.includes('function inferRejectedSettlement(')?['inferRejectedSettlement']:[]),...(scenario.includes('function admittedSettlementDays(')?['admittedSettlementDays']:[]),'estimateInput','selectedObservationEvidence','selectedEvidenceFields','sellingDays'].map(n=>fn(scenario,n)).join('\n')+'\nfunction fixture(row,readSettlementDays,knowledge,opportunity,now){const fact=()=>row, contests=[];\n'+scenario.slice(start,end2)+'return daysToCash;}';
const {fixture,sellingDays}=Function('inferCashQuantity','toScenarioInputScaled','inputSample','ageOf','observationChronologyIssue','readSettlementDays','readSettlementBounds','CASH_QUANTITIES',stripTypeScriptTypes(scenarioSlice)+'\nreturn {fixture,sellingDays}')(inferCashQuantity,toScenarioInputScaled,inputSample,ageOf,observationChronologyIssue,readSettlementDays,figures.readSettlementBounds,{daysToCash:{freshDays:365}});


const now=new Date('2026-12-30T12:00:00Z');
const o=(id,mechanism='EXPLICIT_PAID_REQUEST',more={})=>({id,title:'Controlled timing card '+id,mechanism,industry:'controlled',priceCents:1000,opportunitySignal:'controlled',duplicateOfId:null,currency:'USD',...more});
const fact=(id,opportunityId,value)=>({id,opportunityId,field:'timeToFirstCash',value,kind:'EVIDENCE',claimId:'claim-'+id,createdAt:'2026-12-30T00:00:00.000Z'});
const own=o('target'), a=o('a'), b=o('b'), other=o('z','OTHER_MECHANISM');
const money=(routeKey,stages=[2,3,1])=>({routeKey,daysLeadToCommitment:stages[0],daysCommitmentToFunds:stages[1],daysFundsToUsableCash:stages[2],supplierOutlays:[{at:'2026-12-30T00:00:00Z',amount:1}],supplierLiabilityOutstanding:0,customerFundedSpend:1,selfFundedSpend:0,unattributedSpend:0,refundsAndChargebacks:0,receivables:0,peakWorkingCapital:1,restrictedCash:0,usableCash:5,identities:Object.fromEntries(CASH_IDENTITIES.map(k=>[k,null]))});
const invalid=fact('bad','target','Payouts arrive in 7 business days.');
const one=fact('first','a','Payouts arrive in 14 days.'),two=fact('second','b','Payouts arrive in 10 days.');
const hold=m=>m.value===null&&m.provenance==='UNKNOWN'&&!m.inferred&&m.low===3&&m.high===60&&m.source===null;
const ownLedger=m=>m.value===null&&m.provenance==='EVIDENCE'&&m.inferred?.tier==='DIRECT'&&m.source?.kind==='LEDGER_ENTRY'&&m.source.ref==='target';
const snapshot=(label,target,pop,facts,row,moneys,selector)=>{
 const k={facts,opportunities:new Map(pop.map(x=>[x.id,x])),sources:new Map(facts.map(f=>[f.claimId,{sourceUrl:'https://example.test/terms/'+f.id,sourcePublisher:'controlled '+f.id}])),routeMoney:new Map(moneys),routeScores:new Map(),estimates:new Map(),lessons:[]};
 const obs=observationsFor(k,'daysToCash',target).map(x=>({id:x.id,value:x.value,source:x.source,context:x.context}));
 const m=fixture(row,readSettlementDays,k,target,now);
 const est=inferCashQuantity(k,'daysToCash',target,now);
 return {label,observations:obs,pass:selector(m,est),model:{value:m.value,low:m.low,high:m.high,provenance:m.provenance,source:m.source,inferred:m.inferred?{tier:m.inferred.tier,justified:m.inferred.justified}:null},unrestricted:est?{tier:est.tier,used:est.used}:null};
};
const fixtures=[
 snapshot('explicit rejected with lone valid peer',own,[own,a],[invalid,one],invalid,[],hold),
 snapshot('explicit rejected with two valid peers',own,[own,a,b],[invalid,one,two],invalid,[],hold),
 snapshot('explicit rejected with same buyer valid peer',{...own,sameBuyer:['a']},[own,a],[invalid,one],invalid,[],hold),
 snapshot('explicit rejected with foreign ledger',{...own,sameBuyer:['a']},[own,a],[invalid],invalid,[['a',money('a')]],hold),
 snapshot('explicit rejected with exact complete own ledger',own,[own],[invalid],invalid,[['target',money('target')]],ownLedger),
 snapshot('explicit rejected with own and two valid peers',own,[own,a,b],[invalid,one,two],invalid,[['target',money('target')]],ownLedger),
 snapshot('explicit rejected with incomplete own and foreign ledger',{...own,sameBuyer:['a']},[own,a],[invalid],invalid,[['target',money('target',[2,null,1])],['a',money('a')]],hold),
 snapshot('explicit rejected with mismatched ledger route key',own,[own],[invalid],invalid,[['target',money('other')]],hold),
 snapshot('explicit rejected with mismatched opening currency',own,[{...own,currency:'EUR'}],[invalid],invalid,[['target',money('target')]],hold),
 snapshot('explicit rejected with negative own stage',own,[own],[invalid],invalid,[['target',money('target',[-1,3,1])]],hold),
 snapshot('explicit rejected with nonfinite own stage',own,[own],[invalid],invalid,[['target',money('target',[2,Infinity,1])]],hold),
 snapshot('explicit rejected with duplicated opening',own,[{...own,duplicateOfId:'a'},a],[invalid],invalid,[['target',money('target')]],hold),
 snapshot('explicit rejected with mismatched opening mechanism',own,[{...own,mechanism:'OTHER_MECHANISM'}],[invalid],invalid,[['target',money('target')]],hold),
 snapshot('explicit rejected with overbound total timing',own,[own],[invalid],invalid,[['target',money('target',[2000,2000,1])]],hold),
 snapshot('no own card with two valid comparable terms',own,[own,a,b],[one,two],null,[],m=>m.provenance==='EVIDENCE'&&m.inferred?.tier==='COMPARABLE'),
 snapshot('no own card with one valid comparable term',own,[own,a],[one],null,[],m=>m.provenance==='UNKNOWN'&&m.inferred?.tier==='COMPARABLE'),
 snapshot('valid target direct interval remains adverse',own,[own],[],fact('valid','target','Payouts arrive in 7–14 days.'),[],m=>m.value===14&&m.provenance==='EVIDENCE'&&m.source?.ref==='claim-valid'),
 snapshot('valid target zero direct remains immediate',own,[own],[],fact('valid','target','Paid at checkout.'),[],m=>m.value===0&&m.provenance==='EVIDENCE'&&m.source?.ref==='claim-valid'),
];
const blob=p=>{const b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
console.log(JSON.stringify({classification:'Controlled native exact source-slice regression; ledger rows synthetic, not market receipts.',knowledgeBlob:blob(knowledgePath),figuresBlob:blob(figuresPath),scenarioBlob:blob(scenarioPath),deadlineBlob:blob(deadlinePath),moduleHashes:Object.fromEntries(['quant/reconstruct','quant/pool','quant/export','scenario/expr','scenario/random'].map(p=>[p,blob(modules+'/server/services/'+p+'.ts')])),node:process.version,pass:fixtures.filter(r=>r.pass).length,total:fixtures.length,fixtures},null,2));
if(fixtures.some(r=>!r.pass))process.exitCode=1;
