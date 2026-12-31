/** Controlled source-slice replay, exact projected G2-125 functions. No market
 * observations, no private records, no live app/PG. Historical literals replayed
 * on fabricated card holder/claim IDs and independent controlled objective.
 */
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [figures,scenario,toward]=process.argv.slice(2);
if(!figures||!scenario||!toward)throw Error('usage: node replay.mjs figures.ts goalScenario.ts towardTarget.ts');
const {readSettlementDays:read}=await import(pathToFileURL(resolve(figures)).href);
const s=readFileSync(scenario,'utf8'),t=readFileSync(toward,'utf8');
const blob=(p)=>{const b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
const extract=(src,n)=>{const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(src);if(!m)throw Error(n);const j=src.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return src.slice(m.index,j+3).replace(/^export /,'')};
const constants=['SCREEN_QUANTILE','TIER_PRICE_POSITION','EXPOSURE_WEIGHT','MAX_BUYERS_OFFERED'].map(n=>s.match(new RegExp('^export const '+n+'[^\n]+','m'))[0].replace('export ','')).join('\n');
const a=s.indexOf("  const ttc = fact('timeToFirstCash');"),b=s.indexOf("  const costFact = fact('directCosts');",a);
if(a<0||b<a)throw Error('ttc');
const snippet=constants+'\n'+['known','unknown','kindToProvenance','inferOr','sellingDays','evidenceCount','arrangementOutOfScope','shareWithin','middle','losesMoneyPerDeal','unfavourableHigh','conservative','screenArrangement','offerCeiling','volumeEstablished','buyersLeft','bestCaseReach','variable'].map(n=>extract(s,n)).join('\n')+'\n'+['agreedCostUnits','costedDeals','costPerDeal','perDealToward','agreedToward'].map(n=>extract(t,n)).join('\n')+'\nfunction fixture(row,readSettlementDays){const fact=()=>row;const knowledge=null,opportunity={},now=new Date();\n'+s.slice(a,b)+'return daysToCash;\n}';
const api=Function(stripTypeScriptTypes(snippet)+'\nreturn {known,unknown,fixture,sellingDays,evidenceCount,arrangementOutOfScope,screenArrangement,bestCaseReach,variable};')();
const cases=[
['historical Lead Smart, 30d','Lead Smart pays monthly, around the 10th, for the previous month.',null,30,'EVIDENCE','historical public test literal'],
['historical Lead Smart, 40d','Lead Smart pays monthly, around the 10th, for the previous month.',null,40,'EVIDENCE','historical public test literal'],
['historical Lugg schedule, 1d','Lugg pays out at the end of every workday, plus tips.',null,1,'EVIDENCE','historical public test literal; schedule only; current contract considers a term'],
['business day point, 5d','Payouts arrive in 5 business days.',null,5,'EVIDENCE','controlled clock'],
['business day point, 7d','Payouts arrive in 5 business days.',null,7,'EVIDENCE','controlled clock'],
['working day point, 5d','Payouts arrive in 5 working days.',null,5,'EVIDENCE','controlled clock'],
['calendar day point','Payouts arrive within 7 calendar days after sale.',7,7,'EVIDENCE','controlled explicit complete calendar clock'],
['approximate point','Payouts arrive approximately 30 days after sale.',null,30,'EVIDENCE','controlled clock'],
['delivery clock','Payouts arrive in 3 days after delivery.',null,3,'EVIDENCE','controlled unbounded stage'],
['approval clock','Payouts arrive in 3 days once approved.',null,3,'EVIDENCE','controlled unbounded stage'],
['due date not funds','Payment is due in 30 days.',null,30,'EVIDENCE','controlled role'],
['denial not receipt','No payouts arrive in 3 days.',null,3,'EVIDENCE','controlled denial'],
['exact day point','Payouts arrive in 14 days.',14,10,'EVIDENCE','controlled prior positive'],
['explicit sale to payout','Payouts arrive in 3 days after the sale.',3,5,'EVIDENCE','controlled positive'],
['prior range adverse','Payouts arrive in 7–14 days.',14,10,'EVIDENCE','controlled prior G2-125'],
['prior range exact bound','Payouts arrive in 7–14 days.',14,14,'EVIDENCE','controlled prior G2-125'],
['prior invoice-only negative','Dispatch fees are invoiced weekly.',null,7,'EVIDENCE','historical public test literal'],
['unknown sweep earlier than lower bound','Payment terms are not published.',null,1,'EVIDENCE','controlled unknown wording'],
['prior checkout positive','Customer invoices are paid at checkout.',0,1,'EVIDENCE','controlled prior positive'],
['business day person','Payouts arrive in 5 business days.',null,5,'PERSON','controlled authority'],
['approximate proposal','Payouts arrive approximately 30 days after sale.',null,30,'RECOMMENDATION','controlled authority']
];
const rows=cases.map(([name,text,expected,deadline,kind,classification])=>{
 const model=api.fixture({id:'fixture-card',kind,claimId:'fixture-source',value:text},read);
 const fixed=(value)=>api.known(value,'ASSUMPTION',null,'controlled');
 const unknownOther=api.unknown(0,1,'controlled');
 const one={price:fixed(1000),close:fixed(1),respond:fixed(1),daysToCash:model,directCost:fixed(100),capital:fixed(100),hours:fixed(1),repeatable:false,agreedDeals:0,agreedValue:0,competitiveAward:false,volume:fixed(1),commission:null};
 const evidence=api.evidenceCount({...one,price:unknownOther,close:unknownOther,directCost:unknownOther,capital:unknownOther,hours:unknownOther});
 const timing=api.sellingDays(model,deadline);
 const variable=api.variable('settled','Days to usable cash','days',model);
 const arrangement={need:{from:'OPENING',ref:'fixture-opening'},value:{p10:1000,p50:1000,p90:1000,tier:'DIRECT'},stress:{exposure:'SAFE'}};
 const terms=new Map([['fixture-opening',{title:'controlled route',days:read(text),capital:null}]]);
 const prefilter=api.arrangementOutOfScope(null,arrangement,terms,deadline,null);
 const screen=api.screenArrangement(one,arrangement,{remaining:1000,daysLeft:deadline,contactsPerDay:10,capital:1000,hours:40});
 const reach=api.bestCaseReach(one,1000,deadline,true,false);
 const expectedInTime=expected===null ? deadline<=3?0:deadline>=60?1:(deadline-3)/57 : Number(deadline>=expected);
 const expectedSelling=expected===null ? deadline<=3?0:deadline>=60?deadline-31.5:(deadline-3)**2/114 : Math.max(0,deadline-expected);
 const sourceOkay=expected===null ? model.provenance==='UNKNOWN'&&model.source===null&&model.low===3&&model.high===60 : model.provenance===(kind==='EVIDENCE'?'EVIDENCE':'ASSUMPTION')&&model.source?.ref===(kind==='EVIDENCE'?'fixture-source':'fixture-card')&&model.low===expected&&model.high===expected;
 const expectedCut=expected!==null&&deadline<expected;
 const expectedScreenCut=(expected===null?3:expected)>deadline;
 const checks={
  reader:read(text)===expected,
  source:sourceOkay,
  evidence:evidence===Number(expected!==null&&kind==='EVIDENCE'),
  variable:variable.spec.kind===(expected===null?'RANGE':'FIXED')&&variable.provenance===model.provenance,
  modeledDeadline:Math.abs(timing.inTime-expectedInTime)<1e-10&&Math.abs(timing.selling-expectedSelling)<1e-10,
  prefilter:Boolean(prefilter)===expectedCut,
  variableValue:expected===null ? variable.spec.min===3&&variable.spec.max===60 : variable.spec.value===expected,
  screen:Math.abs(screen.value-1000*expectedInTime)<1e-8&&Boolean(screen.misfit)===expectedScreenCut,
  bestCaseReach:reach===(expectedCut?0:1000)
 };
 return {name,text,classification,expected,deadline,kind,reader:read(text),model,evidence,timing,variable,prefilter,screen:{value:screen.value,misfit:screen.misfit,basis:screen.basis},reach,checks,pass:Object.values(checks).every(Boolean)};
});
console.log(JSON.stringify({classification:'controlled exact source projection; UNKNOWN model sweep not observed probability, reach conditional not qualification; historical statements identify cadence, not transaction outcomes',runtime:process.version,figuresBlob:blob(figures),scenarioBlob:blob(scenario),towardBlob:blob(toward),pass:rows.filter(x=>x.pass).length,total:rows.length,rows},null,2));
if(rows.some(x=>!x.pass))process.exitCode=1;
