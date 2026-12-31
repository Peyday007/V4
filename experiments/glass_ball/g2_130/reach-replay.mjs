import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
const [scenarioPath,towardPath] = process.argv.slice(2);
const s=readFileSync(scenarioPath,'utf8'),t=readFileSync(towardPath,'utf8');
function fn(src,n){const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(src);if(!m)throw Error(n);return src.slice(m.index,src.indexOf('\n}\n',m.index)+3).replace(/^export /,'')}
const methods=['volumeEstablished','buyersLeft','offerCeiling','bestCaseReach','measuredReachTimingBounds'].filter(n=>s.includes('function '+n));
const script=['const MAX_BUYERS_OFFERED=200;',...methods.map(n=>fn(s,n)),...['agreedCostUnits','costedDeals','costPerDeal','perDealToward','agreedToward'].map(n=>fn(t,n))].join('\n');
const api=Function(stripTypeScriptTypes(script)+'\nreturn {bestCaseReach}')();
const inp=(v,p='EVIDENCE',lo=v,hi=v,extra={})=>({value:v,low:lo,high:hi,provenance:p,note:'CONTROLLED',source:null,...extra});
const base={opportunity:{id:'CONTROLLED'},competitiveAward:false,price:inp(100),volume:inp(10),prospects:10,repeatable:true,agreedDeals:0,agreedValue:0,daysToCash:inp(3),capital:inp(0),directCost:inp(20)};
const cases=[
['assumed future delay',inp(40,'ASSUMPTION'),false,1000],
['unknown sweep',inp(null,'UNKNOWN',3,60),false,1000],
['measured point late',inp(14),false,0],
['measured point at deadline',inp(10),false,1000],
['measured favorable bound fits',inp(14,'EVIDENCE',7,14),false,1000],
['adverse modeled scalar, source range fits',inp(14,'EVIDENCE',14,14,{settlementBounds:{low:7,high:14}}),false,1000],
['adverse scalar, source floor late',inp(14,'EVIDENCE',14,14,{settlementBounds:{low:11,high:14}}),false,0],
['reconstructed timing not certain late',inp(40,'EVIDENCE',40,40,{inferred:{justified:true}}),false,1000],
['contested timing not certain late',inp(40,'EVIDENCE',40,40,{contested:{card:40,stated:3}}),false,1000],
['negative measured clock not authoritative',inp(-1),false,1000],
['award unknown stays unproven',inp(null,'UNKNOWN',3,60),true,0],
['award assumption stays unproven',inp(3,'ASSUMPTION'),true,0],
['award reconstructed stays unproven',inp(3,'EVIDENCE',3,3,{inferred:{justified:true}}),true,0],
['award contested stays unproven',inp(3,'EVIDENCE',3,3,{contested:{card:3,stated:40}}),true,0],
['award complete timing fits',inp(3),true,1000],
['award interval upper late not established',inp(14,'EVIDENCE',14,14,{settlementBounds:{low:7,high:14}}),true,0],
['award interval fully fits',inp(7,'EVIDENCE',7,7,{settlementBounds:{low:3,high:7}}),true,1000],
['award malformed bounds held',inp(7,'EVIDENCE',7,7,{settlementBounds:{low:8,high:7}}),true,0],
];
const rows=cases.map(([name,daysToCash,competitiveAward,expected])=>{const one={...base,daysToCash,competitiveAward};const actual=api.bestCaseReach(one,1000,10,true,false);return{name,expected,actual,pass:actual===expected}});
for(const [name,one,expected] of [['net retains per deal cost',base,800],['net actual late',{...base,daysToCash:inp(14)},0],['agreement potential remains',{...base,repeatable:false,agreedValue:100,agreedDeals:1,daysToCash:inp(40,'ASSUMPTION')},80]]){const actual=api.bestCaseReach(one,1000,10,true,true);rows.push({name,expected,actual,pass:actual===expected})}
const blob=x=>createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0').update(x).digest('hex');
console.log(JSON.stringify({classification:'CONTROLLED_NATIVE_REACH_NOT_MARKET_PROOF',sources:{scenario:blob(s),toward:blob(t)},passed:rows.filter(x=>x.pass).length,total:rows.length,rows},null,2));if(rows.some(x=>!x.pass))process.exitCode=1;
