/** Controlled exact native timing link, constraint loop slice, strategy reach and final verdict. Other limits/links and cautious result isolated: not full app or commercial proof. */
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const [planPath,scenarioPath,portfolioPath,towardPath,figuresPath]=process.argv.slice(2);
const files=[planPath,scenarioPath,portfolioPath,towardPath,figuresPath];
const [ps,ss,port,ts]=files.map(p=>readFileSync(p,'utf8'));
const {readSettlementBounds,readSettlementDays}=await import(pathToFileURL(resolve(figuresPath)).href);
const blob=p=>{const b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
function fn(s,n){const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(s);if(!m)throw Error(n);return s.slice(m.index,s.indexOf('\n}\n',m.index)+3).replace(/^export /,'')}
function slice(s,a,b){const i=s.indexOf(a),j=s.indexOf(b,i+1);if(i<0||j<0)throw Error(a);return s.slice(i,j)}
const timingPrefix=ps.includes('      // A late assumed or transferred clock')?'      // A late assumed or transferred clock':'      if (one.daysToCash.value !== null && one.daysToCash.provenance !==';
const timing=slice(ps,timingPrefix,'      if (one.price.value');
const reach=slice(ps,'    const reachOf =','    bestReach = Math.max');
const verdict=slice(ps,'    const missing = links.find((one) => !one.ok);','    /*\n     * A plan that needs money up front');
const rates=port.match(/^export const BEHAVIOURAL_RATES: .*$/m)[0];
const labels=port.match(/^const LABEL: [\s\S]+?^};$/m)[0];
const parts=[rates.replace(/^export /,''),labels,'const MIN_EVIDENCE_SAMPLE=30;',fn(port,'inputEvidence'),...['priceSupported','volumeEstablished','buyersLeft',...(ss.includes('function measuredReachTimingBounds(')?['measuredReachTimingBounds']:[])].map(n=>fn(ss,n)),...['agreedCostUnits','costedDeals','costPerDeal','agreedToward'].map(n=>fn(ts,n)),fn(ps,'settlesState'),fn(ps,'measuredHeldFloor'),fn(ps,'optimisticHeldCost'),
`function evaluate(members,target,net,cons){
const constraintsFailed=[];
const links=[{link:'MARKET_VOLUME',ok:true},{link:'SETTLES_IN_TIME',ok:members.every(({one})=>settlesState(one,target).ok)}];
for (const {one} of members) {
${timing}
}
const awaitingDive=[];
${reach}
${verdict}
return {best,verdict,constraintsFailed,links,settlement:members.map(({one})=>settlesState(one,target))};
}`];
const evalNative=Function(stripTypeScriptTypes(parts.join('\n'))+'\nreturn {evaluate}')().evaluate;
const f=(value,provenance='EVIDENCE',low=value,high=value,extra={})=>({value,provenance,low,high,source:null,note:'CONTROLLED',...extra});
const E=v=>f(v),A=v=>f(v,'ASSUMPTION'),U=()=>f(null,'UNKNOWN',3,60);
const target={currency:'USD',remainingCents:100000,daysLeft:10,capitalCeilingCents:null,hoursCeiling:null};
const good={opportunity:{id:'CONTROLLED',title:'controlled sale'},competitiveAward:false,price:E(100),volume:E(100),prospects:100,repeatable:true,agreedDeals:0,agreedValue:0,daysToCash:E(3),capital:E(0),directCost:E(0)};
const historical=[
 ['historical Lead Smart prior month cadence','Lead Smart pays monthly, around the 10th, for the previous month.'],
 ['historical Lugg payout cadence','Lugg pays out at the end of every workday, plus tips.'],
 ['historical weekly invoice','Dispatch fees are invoiced weekly.']
].map(([n,literal])=>[n,readSettlementDays(literal)===null?U():E(readSettlementDays(literal)),1000,'NEEDS_EVIDENCE',false,{},literal]);
const range=readSettlementBounds('Payouts arrive in 7–14 days.');if(range?.low!==7||range?.high!==14)throw Error(JSON.stringify(range));
const cases=[
 ...historical,
 ['recommendation late',A(readSettlementDays('Payouts arrive in 14 days.')),1000,'NEEDS_EVIDENCE',false],
 ['hypothetical late',f(30,'HYPOTHETICAL'),1000,'NEEDS_EVIDENCE',false],
 ['known late point',E(14),0,'NOT_VIABLE',false],
 ['known point at deadline',E(10),1000,'RECOMMENDABLE',true],
 ['known point inside',E(3),1000,'RECOMMENDABLE',true],
 ['known immediate zero',E(0),1000,'RECOMMENDABLE',true],
 ['historical measured late',f(14,'HISTORICAL'),0,'NOT_VIABLE',false],
 ['range may fit',f(14,'EVIDENCE',7,14),1000,'NEEDS_EVIDENCE',false,{},'Payouts arrive in 7–14 days.'],
 ['range all late',f(20,'EVIDENCE',11,20),0,'NOT_VIABLE',false],
 ['range all inside',f(9,'EVIDENCE',3,9),1000,'RECOMMENDABLE',true],
 ['unknown clock',U(),1000,'NEEDS_EVIDENCE',false],
 ['assumed clock inside',A(3),1000,'NEEDS_EVIDENCE',false],
 ['contested fixed late',f(14,'EVIDENCE',14,14,{contested:{card:14,stated:3}}),1000,'NEEDS_EVIDENCE',false],
 ['contested fixed inside',f(3,'EVIDENCE',3,3,{contested:{card:3,stated:14}}),1000,'NEEDS_EVIDENCE',false],
 ['inferred fixed late',f(14,'EVIDENCE',14,14,{inferred:{justified:true,p10:3,p90:20}}),1000,'NEEDS_EVIDENCE',false],
 ['transferred late p10',f(null,'EVIDENCE',12,20,{distribution:{kind:'LOGNORMAL'},inferred:{tier:'COMPARABLE',p10:12,p90:20,justified:true,events:100,populations:2,sizedPopulations:2,observations:2}}),1000,'NEEDS_EVIDENCE',false],
 ['transferred p90 inside',f(null,'EVIDENCE',2,9,{distribution:{kind:'LOGNORMAL'},inferred:{tier:'COMPARABLE',p10:2,p90:9,justified:true,events:100,populations:2,sizedPopulations:2,observations:2}}),1000,'RECOMMENDABLE',true],
 ['award timing unknown held',U(),0,'NOT_VIABLE',false,{competitiveAward:true}],
 ['award timing measured retained',E(3),1000,'RECOMMENDABLE',true,{competitiveAward:true}],
 ['award range not entirely timely',f(14,'EVIDENCE',7,14),0,'NOT_VIABLE',false,{competitiveAward:true}],
 ['agreements assumed late',A(30),1200,'NEEDS_EVIDENCE',false,{agreed:true,agreedValue:1200,agreedDeals:12,deals:0}],
 ['agreements measured late',E(30),0,'NOT_VIABLE',false,{agreed:true,agreedValue:1200,agreedDeals:12,deals:0}],
 ['limited measured volume still short',A(20),200,'NOT_VIABLE',false,{volume:E(2),prospects:2}],
 ['net retains measured cost',A(20),1080,'NEEDS_EVIDENCE',false,{directCost:E(10),deals:12,net:true}],
 ['adverse scalar original bound can fit',f(14,'EVIDENCE',14,14,{settlementBounds:{low:7,high:14}}),1000,'NEEDS_EVIDENCE',false],
 ['adverse scalar original bound all late',f(20,'EVIDENCE',20,20,{settlementBounds:{low:11,high:20}}),0,'NOT_VIABLE',false],
 ['inconsistent original source bound held',f(7,'EVIDENCE',7,7,{settlementBounds:{low:2,high:20}}),1000,'NEEDS_EVIDENCE',false],
];
const results=cases.map(([name,clock,best,verdict,link,over={},literal=null])=>{
 const {deals=10,net=false,...override}=over;
 const one={...good,...override,daysToCash:clock};
 const data=evalNative([{one,deals}],target,net,{settled:link?Math.max(1000,best):0,exposure:null,labour:null});
 const expected={best,verdict,link};
 const actual={best:data.best,verdict:data.verdict,link:data.links.find(x=>x.link==='SETTLES_IN_TIME').ok};
 return {name,literal,clock,expected,actual,constraintsFailed:data.constraintsFailed,settlement:data.settlement,pass:JSON.stringify(expected)===JSON.stringify(actual)};
});
console.log(JSON.stringify({classification:'CONTROLLED_NATIVE_STRATEGY_TIMING_REACH_NOT_COMMERCIAL_EVIDENCE',node:process.version,sources:Object.fromEntries(files.map(p=>[p,blob(p)])),passed:results.filter(x=>x.pass).length,total:results.length,results},null,2));
if(results.some(x=>!x.pass))process.exitCode=1;
