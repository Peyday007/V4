import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [knowledgePath,figuresPath,scenarioPath,modules,deadlinePath,planPath,towardPath]=process.argv.slice(2);
const imp=p=>import(pathToFileURL(resolve(p)).href);
const figures=await imp(figuresPath);
const {readSettlementDays}=figures;
const sourceFit=await imp('g2-69-owned/after/server/services/cash/sourceFit.ts');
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
const sourceConstants=[scenario.match(/^const SHAPE_FIELDS = .*$/m)[0],scenario.match(/^const SUPPLIER_PRICE_CUE = .*$/m)[0],scenario.match(/^export const CARD_COLUMN_FACT = .*$/m)[0].replace('export ','')].join('\n');
const scenarioSlice=sourceConstants+'\n'+['contestedCard','supplierPriceContests',...(scenario.includes('function admittedSettlementDays(')?['admittedSettlementDays']:[]),'known','unknown','kindToProvenance','inferOr',...(scenario.includes('function inferRejectedSettlement(')?['inferRejectedSettlement']:[]),'estimateInput','selectedObservationEvidence','selectedEvidenceFields','sellingDays'].map(n=>fn(scenario,n)).join('\n')+'\nfunction fixture(row,readSettlementDays,knowledge,opportunity,now,others=[]){const {fact,contests}=contestedCard([...(row?[row]:[]),...others],opportunity,now);\n'+scenario.slice(start,end2)+'return daysToCash;}';
const {fixture,sellingDays}=Function('inferCashQuantity','toScenarioInputScaled','inputSample','readSettlementDays','ageOf','observationChronologyIssue','CASH_QUANTITIES',...Object.keys(sourceFit),...Object.keys(figures).filter(k=>k!=='readSettlementDays'),stripTypeScriptTypes(scenarioSlice)+'\nreturn {fixture,sellingDays}')(inferCashQuantity,toScenarioInputScaled,inputSample,readSettlementDays,ageOf,observationChronologyIssue,Function(stripTypeScriptTypes(constants)+'\nreturn CASH_QUANTITIES')(),...Object.values(sourceFit),...Object.entries(figures).filter(([k])=>k!=='readSettlementDays').map(([,v])=>v));


const now=new Date('2026-12-30T12:00:00Z');
const o=(id,mechanism='EXPLICIT_PAID_REQUEST',more={})=>({id,title:'Controlled timing card '+id,mechanism,industry:'controlled',priceCents:1000,opportunitySignal:'controlled',duplicateOfId:null,currency:'USD',...more});
const fact=(id,opportunityId,value)=>({id,opportunityId,field:'timeToFirstCash',value,kind:'EVIDENCE',claimId:'claim-'+id,createdAt:'2026-12-30T00:00:00.000Z'});
const own=o('target'), a=o('a'), b=o('b'), other=o('z','OTHER_MECHANISM');
const money=(routeKey,stages=[2,3,1])=>({routeKey,daysLeadToCommitment:stages[0],daysCommitmentToFunds:stages[1],daysFundsToUsableCash:stages[2],supplierOutlays:[{at:'2026-12-30T00:00:00Z',amount:1}],supplierLiabilityOutstanding:0,customerFundedSpend:1,selfFundedSpend:0,unattributedSpend:0,refundsAndChargebacks:0,receivables:0,peakWorkingCapital:1,restrictedCash:0,usableCash:5,identities:Object.fromEntries(CASH_IDENTITIES.map(k=>[k,null]))});
const invalid=fact('bad','target','Payouts arrive in 7 business days.');
const one=fact('first','a','Payouts arrive in 14 days.'),two=fact('second','b','Payouts arrive in 10 days.');
const hold=m=>m.value===null&&m.provenance==='UNKNOWN'&&!m.inferred&&m.low===3&&m.high===60&&m.source===null;
const ownLedger=m=>m.value===null&&m.provenance==='EVIDENCE'&&m.inferred?.tier==='DIRECT'&&m.source?.kind==='LEDGER_ENTRY'&&m.source.ref==='target';

// Controlled composition with the exact native scenario direct model,
// adverse screening, and the actual held-market proof/settled agreement gates.
const ps=readFileSync(planPath,'utf8'), ts=readFileSync(towardPath,'utf8');
const fs=[...['priceSupported','volumeEstablished','buyersLeft','modelledTwinKey','variable'].map(n=>fn(scenario,n)),...['agreedCostUnits','costedDeals','costPerDeal','perDealToward','agreedToward'].map(n=>fn(ts,n)),...['agreedLots','agreedInReach','heldCeiling','judgeHeldMarkets','notSupported','measuredHeldFloor','optimisticHeldCost'].map(n=>fn(ps,n)),ps.match(/^const moneyOf = .*$/m)[0]];
const native=Function(stripTypeScriptTypes(fs.join('\n'))+'\nreturn {heldCeiling,judgeHeldMarkets,notSupported,agreedInReach,modelledTwinKey,variable}')();
const input=(value,provenance='EVIDENCE')=>({value,low:value,high:value,provenance,source:null,note:'CONTROLLED'});
const base={opportunity:own,competitiveAward:false,price:input(100),volume:input(100),repeatable:true,prospects:100,agreedDeals:0,agreedValue:0,capital:input(0),directCost:input(0),tier:'CONTROLLED'};
const cases=[
  {name:'prior G2-125 saved interval may settle in 10-day goal',term:'Payouts arrive in 7–14 days.',high:14,floor:7,deadline:10,ceiling:10000,decision:null},
  {name:'same interval cannot settle in six-day goal',term:'Payouts arrive in 7–14 days.',high:14,floor:7,deadline:6,ceiling:0,decision:'NOT_SUPPORTED'},
  {name:'same interval adverse endpoint in-window',term:'Payouts arrive in 7–14 days.',high:14,floor:7,deadline:14,ceiling:10000,decision:null},
  {name:'zero-inclusive calendar interval',term:'Payouts arrive in 0–7 days.',high:7,floor:0,deadline:1,ceiling:10000,decision:null},
  {name:'calendar weeks interval',term:'Payouts arrive in 1–2 weeks.',high:14,floor:7,deadline:10,ceiling:10000,decision:null},
  {name:'within implies zero lower floor',term:'Payouts arrive within 14 days.',high:14,floor:0,deadline:1,ceiling:10000,decision:null},
  {name:'exact fourteen-day term genuinely late',term:'Payouts arrive in 14 days.',high:14,deadline:10,ceiling:0,decision:'NOT_SUPPORTED'},
  {name:'exact same-day receipt term',term:'Same-day payouts.',high:0,deadline:1,ceiling:10000,decision:null},
  {name:'capital recycling uses actual favorable time floor',term:'Payouts arrive in 2–14 days.',high:14,floor:2,deadline:10,capital:100,budget:100,remaining:500,ceiling:500,decision:null},
  {name:'capital recycling genuine bound below target',term:'Payouts arrive in 2–14 days.',high:14,floor:2,deadline:10,capital:100,budget:100,remaining:600,ceiling:500,decision:'NOT_SUPPORTED'},
  {name:'zero-floor interval must not divide by zero in lot bound',term:'Payouts arrive in 0–7 days.',high:7,floor:0,deadline:1,capital:100,budget:100,ceiling:10000,decision:null},
  {name:'existing agreement on stated interval might settle',term:'Payouts arrive in 7–14 days.',high:14,floor:7,deadline:10,agreed:true,ceiling:10000,decision:null},
  {name:'existing agreement with definite late term cannot settle',term:'Payouts arrive in 14 days.',high:14,deadline:10,agreed:true,ceiling:0,decision:'NOT_SUPPORTED'},
  {name:'proposed interval does not supply measured authority',term:'Payouts arrive in 7–14 days.',kind:'RECOMMENDATION',high:14,deadline:10,ceiling:10000,decision:null},
  {name:'invalidated interval holds unknown',term:'Payouts arrive in 7–14 days.',invalidated:true,high:null,deadline:10,ceiling:10000,decision:null},
  {name:'contradicted interval holds unknown',term:'Payouts arrive in 7–14 days.',contradict:true,high:null,deadline:10,ceiling:10000,decision:null},
  {name:'incomplete business-day interval holds unknown',term:'Payouts arrive in 7–14 business days.',high:null,deadline:10,ceiling:10000,decision:null},
];
const rows=[];
for(const c of cases){
 const row={...fact('current-clock','target',c.term),kind:c.kind??'EVIDENCE'};
 const sources=new Map([[row.claimId,{sourceUrl:'https://example.invalid/control',sourceDate:'2026-12-29',...(c.invalidated?{invalidationMetAt:'2026-12-30T00:00:00Z'}:{})}]]);
 const knowledge={facts:[row],opportunities:new Map([[own.id,own]]),sources,routeMoney:new Map(),routeScores:new Map(),estimates:new Map(),lessons:[]};
 const others=c.contradict?[{...row,field:'offer',id:'other',claimId:'other',value:'The source is not the proposed one-time fixed-price pack.',kind:'RECOMMENDATION'}]:[];
 const model=fixture(row,readSettlementDays,knowledge,own,now,others);
 const opening={...base,daysToCash:model,capital:input(c.capital??0),agreedValue:c.agreed?1200:0,agreedDeals:c.agreed?12:0};
 const limits={daysLeft:c.deadline,capitalCeiling:c.budget??100}, remaining=c.remaining??1000;
 const ceiling=native.heldCeiling(opening,false,limits);
 const proof=native.judgeHeldMarkets({openings:[opening],remaining,net:false,limits,required:0.8});
 const decision=proof?native.notSupported({status:'CANDIDATE_ONLY',shortfalls:[]},proof).status:null;
 const a=native.agreedInReach([opening],c.deadline,false);
 const expectedAgreed=c.agreed&&(c.floor??c.high)<=c.deadline?1200:0;
 const expectedBounds=c.floor===undefined?null:{low:c.floor,high:c.high};
 const actualBounds=model.settlementBounds??null;
 const fixed=c.high===null?null:native.variable('days','controlled days','days',model).spec;
 const selling=sellingDays(model,c.deadline);
 const checks={sourceAdverse:model.value===c.high,
  envelope:JSON.stringify(actualBounds)===JSON.stringify(expectedBounds),
  adverseUnchanged:c.high===null||model.low===c.high&&model.high===c.high&&fixed.kind==='FIXED'&&fixed.value===c.high&&selling.selling===Math.max(0,c.deadline-c.high)&&selling.inTime===(c.deadline>=c.high?1:0),
  ceiling:ceiling===c.ceiling,verdict:decision===c.decision,agreed:a===expectedAgreed};
 rows.push({name:c.name,term:c.term,classification:'CONTROLLED; retained grammar is not a real market outcome',model,ceiling,expectedCeiling:c.ceiling,decision,expectedDecision:c.decision,agreed:a,expectedAgreed,fixed,selling,checks,pass:Object.values(checks).every(Boolean)});
}
// Same conservative point and source role do not establish the same favorable
// bound; the economic twin key must distinguish these model inputs now.
const knownFor=term=>fixture(fact('current-clock','target',term),readSettlementDays,null,own,now);
const key7=native.modelledTwinKey({...base,daysToCash:knownFor('Payouts arrive in 7–14 days.')});
const key2=native.modelledTwinKey({...base,daysToCash:knownFor('Payouts arrive in 2–14 days.')});
rows.push({name:'same adverse endpoint/different lower bound not merged',pass:key7!==key2});
for(const [name,model] of [
 ['malformed source interval does not imply measured impossibility',{...input(14),settlementBounds:{low:-1,high:14}}],
 ['detached source interval does not imply measured impossibility',{...input(14),settlementBounds:{low:7,high:15}}],
 ['mutated fixed envelope does not imply measured impossibility',{...input(14),low:12,settlementBounds:{low:7,high:14}}],
]){const ceiling=native.heldCeiling({...base,daysToCash:model},false,{daysLeft:10,capitalCeiling:100});rows.push({name,model,ceiling,expected:10000,pass:ceiling===10000});}

const blob=p=>{const b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
console.log(JSON.stringify({classification:'Controlled exact native production source-slice replay. No market receipts.',scenario:blob(scenarioPath),plan:blob(planPath),figures:blob(figuresPath),knowledge:blob(knowledgePath),towardTarget:blob(towardPath),pass:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));
if(rows.some(r=>!r.pass))process.exitCode=1;
