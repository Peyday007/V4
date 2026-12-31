import {readFileSync} from 'node:fs'; import {createHash} from 'node:crypto'; import {stripTypeScriptTypes} from 'node:module';
const files=process.argv.slice(2),[ps,ss,ts]=files.map(p=>readFileSync(p,'utf8'));
const blob=p=>{const b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
function fn(s,n){const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(s);if(!m)throw Error(n);return s.slice(m.index,s.indexOf('\n}\n',m.index)+3).replace(/^export /,'')}
function slice(s,a,b){const i=s.indexOf(a),j=s.indexOf(b,i+1);if(i<0||j<0)throw Error(a);return s.slice(i,j)}
const native=[...['priceSupported','volumeEstablished','buyersLeft','measuredReachTimingBounds'].map(n=>fn(ss,n)),...['agreedCostUnits','costedDeals','costPerDeal','agreedToward','perDealToward'].map(n=>fn(ts,n)),...['lotCycleDays','peakConcurrentLots','lotsUnderCeiling','agreedLots','measuredHeldFloor','optimisticHeldCost','heldCeiling','everyCaseInfeasible','dealsTaken'].map(n=>fn(ps,n)),
`function evaluate(members,target,net,cons,prior,unconstrainedValue,sweep,run){
const links=[{link:'MARKET_VOLUME',ok:true,basis:'volume'},{link:'ECONOMICS',ok:prior??true,basis:'cost'},{link:'FULFILMENT',ok:true,basis:'work'}];
const now=new Date('2026-12-30T00:00:00Z'); const conservative=(m,t)=>t.capitalCeilingCents===null?{settled:unconstrainedValue}:cons; const result={strategies:[{...run,key:'id'}]}, spec={key:'id'};
${slice(ps,'    const constraintsFailed: string[] = [];\n','    const sweep = sweepOf')}
const awaitingDive=[];
${slice(ps,'    const reachOf =','    bestReach = Math.max')}
${slice(ps,'    if (target.capitalBeforeProofCents !== null && !target.proven) {','    const cons = conservative')}
${slice(ps,'    if (target.capitalCeilingCents !== null && cons.settled !== null','    const missing = links.find')}
${slice(ps,'    const missing = links.find((one) => !one.ok);','    /*\n     * A plan that needs money up front')}
return {best,verdict,links,constraintsFailed}; }`];
const evaluate=Function(stripTypeScriptTypes(native.join('\n'))+'\nreturn evaluate')();
const f=(value,provenance='EVIDENCE',low=value,high=value,extra={})=>({value,provenance,low,high,...extra}), E=v=>f(v), A=v=>f(v,'ASSUMPTION'), C=v=>f(v,'EVIDENCE',v,v,{contested:{card:v,stated:0}}), I=v=>f(v,'EVIDENCE',v,v,{inferred:{justified:true,p10:0,p90:v}}), R=(v,l,h)=>f(v,'EVIDENCE',l,h);
const M=(v,extra={})=>f(null,'ASSUMPTION',v,Math.max(v,2000),{fundingMinimum:{amount:v,field:'requiredCapital',sourceKind:'CLAIM',sourceRef:'CONTROLLED-FLOOR'},source:{kind:'CLAIM',ref:'CONTROLLED-FLOOR'},...extra});
const good={opportunity:{id:'CONTROLLED',title:'controlled scoped sale'},competitiveAward:false,price:E(100),volume:E(100),prospects:100,repeatable:false,agreedDeals:0,agreedValue:0,daysToCash:E(3),capital:E(0),directCost:E(0),hours:E(0)};
const t={currency:'USD',remainingCents:100000,daysLeft:10,capitalCeilingCents:null,capitalBeforeProofCents:null,capitalPerWeekCents:null,proven:false,hoursCeiling:null}; const N='NEEDS_EVIDENCE',V='NOT_VIABLE',Y='RECOMMENDABLE';
const cases=[
 ['assumed capital limit',{capital:A(1500)},{capitalCeilingCents:100000},0,10,1000,N],
 ['contested capital limit',{capital:C(1500)},{capitalCeilingCents:100000},0,10,1000,N],
 ['inferred capital limit',{capital:I(1500)},{capitalCeilingCents:100000},0,10,1000,N],
 ['capital range may fit',{capital:R(1500,5,1500)},{capitalCeilingCents:100000},0,10,1000,N],
 ['measured capital over limit',{capital:E(1500)},{capitalCeilingCents:100000},0,10,1000,V],
 ['measured capital fits',{capital:E(10)},{capitalCeilingCents:100000},0,10,1000,Y],
 ['uncertain clock not simultaneous proof',{capital:E(500),daysToCash:A(30)},{capitalCeilingCents:100000},0,10,1000,N],
 ['assumed cost net',{directCost:A(120)}, {},1,10,1000,N],
 ['contested cost net',{directCost:C(120)}, {},1,10,1000,N],
 ['inferred cost net',{directCost:I(120)}, {},1,10,1000,N],
 ['cost range may reach',{directCost:R(120,0,120)}, {},1,10,1000,N],
 ['true measured loss',{directCost:E(120)}, {},1,10,-200,V],
 ['assumed moderate cost conditional',{directCost:A(10)}, {},1,10,1000,N,{prior:false}],
 ['known cost net shortfall',{directCost:E(10)}, {},1,10,900,V],
 ['before proof assumed',{capital:A(500)},{capitalBeforeProofCents:10000},0,10,1000,N],
 ['before proof measured',{capital:E(500)},{capitalBeforeProofCents:10000},0,10,1000,V],
 ['before proof range may fit',{capital:R(500,50,500)},{capitalBeforeProofCents:10000},0,10,1000,N],
 ['after proof control',{capital:A(500)},{capitalBeforeProofCents:10000,proven:true},0,10,1000,Y],
 ['agreed assumed hours',{agreedDeals:10,agreedValue:1000,hours:A(6)},{hoursCeiling:13},0,0,1000,N],
 ['agreed measured hours',{agreedDeals:10,agreedValue:1000,hours:E(6)},{hoursCeiling:13},0,0,1000,V],
 ['agreed range hours',{agreedDeals:10,agreedValue:1000,hours:R(6,1,6)},{hoursCeiling:13},0,0,1000,N],
 ['agreed hours fit',{agreedDeals:10,agreedValue:1000,hours:E(1)},{hoursCeiling:13},0,0,1000,Y],
 ['unknown total cost negative',{directCost:f(null,'UNKNOWN',0,590)}, {},1,10,1000,N,{prior:false}],
 ['weekly assumed exposure',{capital:A(500)},{capitalPerWeekCents:10000},0,10,1000,N,{cons:{exposure:500}}],
 ['weekly measured exposure',{capital:E(500)},{capitalPerWeekCents:10000},0,10,1000,V,{cons:{exposure:500}}],
 ['weekly exposure fits',{capital:E(100)},{capitalPerWeekCents:10000},0,10,1000,Y,{cons:{exposure:100}}],
 ['unanimous measured selected nonrepeatable hours',{hours:E(2)},{hoursCeiling:13},0,10,1000,V,{sweep:{infeasibleShare:1},run:{evaluated:10,violations:{hours:10}}}],
 ['unanimous uncertain selected nonrepeatable hours',{hours:A(2)},{hoursCeiling:13},0,10,1000,N,{sweep:{infeasibleShare:1},run:{evaluated:10,violations:{hours:10}}}],
 ['unanimous modeled hours',{hours:A(6)},{hoursCeiling:13},0,10,1000,N,{sweep:{infeasibleShare:1},run:{evaluated:10,violations:{hours:10}}}],
 ['unanimous modeled capital',{capital:A(500)},{capitalCeilingCents:100000},0,10,1000,N,{cons:{exposure:1200},sweep:{infeasibleShare:1},run:{evaluated:10,violations:{capital:10}}}],
 ['recycling uncertain terms',{capital:A(300),daysToCash:A(6)},{capitalCeilingCents:100000},0,10,1000,N,{cons:{settled:300},unconstrained:1000}],
 ['recycling measured ceiling',{capital:E(600),daysToCash:E(6)},{capitalCeilingCents:100000},0,10,1000,V,{cons:{settled:100},unconstrained:1000}],
];
cases.push(
 ['confirmed value-null minimum over hard capital',{capital:M(1500)},{capitalCeilingCents:100000},0,10,1000,V,{prior:false,cons:{settled:null,exposure:null}}],
 ['confirmed value-null minimum within hard capital remains held',{capital:M(500)},{capitalCeilingCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['confirmed value-null minimum equals cap remains held',{capital:M(1000)},{capitalCeilingCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['detached minimum is no proof',{capital:M(1500,{source:{kind:'CLAIM',ref:'OTHER'}})},{capitalCeilingCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['contested minimum is no proof',{capital:M(1500,{contested:{card:1500,stated:0}})},{capitalCeilingCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['valid lower bound over before proof',{capital:M(1500)},{capitalBeforeProofCents:100000},0,10,1000,V,{prior:false,cons:{settled:null,exposure:null}}],
 ['possible before proof (upper unknown)',{capital:M(500)},{capitalBeforeProofCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['before proof after proof no false refutation',{capital:M(1500)},{capitalBeforeProofCents:100000,proven:true},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['detached before proof lower bound no refutation',{capital:M(1500,{source:{kind:'CLAIM',ref:'OTHER'}})},{capitalBeforeProofCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['confirmed value-null weekly minimum over room',{capital:M(2500)},{capitalPerWeekCents:100000},0,10,1000,V,{prior:false,cons:{settled:null,exposure:null}}],
 ['weekly minimum within room remains held',{capital:M(1500)},{capitalPerWeekCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['detached weekly minimum no refutation',{capital:M(2500,{source:{kind:'CLAIM',ref:'OTHER'}})},{capitalPerWeekCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null}}],
 ['exact value-null cent over cap',{capital:M(1000.01)},{capitalCeilingCents:100000},0,10,1000,V,{prior:false,cons:{settled:null,exposure:null}}],
 ['measured lower cap but after-proof expensive permitted',{capital:M(1500)},{capitalBeforeProofCents:100000},0,10,1000,N,{prior:false,cons:{settled:null,exposure:null},extraMembers:[{one:{...good,opportunity:{id:'STARTER',title:'controlled second possible starter'},capital:E(100),price:E(100)},deals:10}]}],
 ['two source minimum blocked starters',{capital:M(1500)},{capitalBeforeProofCents:100000},0,10,1000,V,{prior:false,cons:{settled:null,exposure:null},extraMembers:[{one:{...good,opportunity:{id:'STARTER',title:'controlled second blocked starter'},capital:M(1500),price:E(100)},deals:10}]}]
);
const rows=cases.map(([name,override,target,net,deals,best,verdict,opts={}])=>{const data=evaluate([{one:{...good,...override},deals},...(opts.extraMembers??[])],{...t,...target},!!net,{settled:1000,exposure:0,labour:0,...opts.cons},opts.prior,opts.unconstrained??0,opts.sweep??{},opts.run??{});
const expected={best:best+(opts.extraMembers?.length??0)*1000,verdict},actual={best:data.best,verdict:data.verdict};return {name,expected,actual,constraintsFailed:data.constraintsFailed,links:data.links,pass:JSON.stringify(expected)===JSON.stringify(actual)};});
console.log(JSON.stringify({classification:'CONTROLLED_NATIVE_STRATEGY_HARD_LIMITS_NOT_MARKET_PROOF',node:process.version,sources:Object.fromEntries(files.map(p=>[p,blob(p)])),passed:rows.filter(x=>x.pass).length,total:rows.length,rows},null,2));if(rows.some(x=>!x.pass))process.exitCode=1;
