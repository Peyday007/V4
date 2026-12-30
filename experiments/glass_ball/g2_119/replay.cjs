'use strict';
function replay(reconstruction, portfolio) {
 const fn=(s,n)=>{const m=new RegExp("^(?:export )?function "+n+"\\(","m").exec(s);if(!m)throw Error(n);return s.slice(m.index,s.indexOf("\n}\n",m.index)+3).replace(/^export /,"")};
 const held=["capitalHeldOf","costHeldOf"].map(n=>fn(portfolio,n).replace(/\(one: ModelledOpportunity\): \{ low: number; high: number; own: boolean \} \| null/,"(one)")).join("\n");
 const extra=portfolio.includes("function fundingEdge")?[
 fn(portfolio,"fundingEdge").replace("(input: ModelInput, side: 'LOW' | 'HIGH'): number | null","(input, side)").replace("const values: number[]","const values"),
 fn(portfolio,"fullAdvanceCovers").replace("(one: ModelledOpportunity, allExposure: boolean): boolean","(one, allExposure)"),
 fn(portfolio,"conditionalBuyerFunding").replace("(one: ModelledOpportunity): boolean","(one)")].join("\n"):"";
 const eligible=fn(reconstruction,"prepaymentEligible").replace("(one: ModelledOpportunity): { eligible: boolean; reading: PaymentTimingReading }","(one)");
 const start=reconstruction.indexOf("key: 'capital:prepaid-fulfilment'");
 const expr=reconstruction.slice(start).match(/const touched = s\.openings\.filter\(([^\n]+)\);/)[1];
 const consumerStart=portfolio.indexOf("    const history = knowledge ?");
 const consumer=portfolio.slice(consumerStart,portfolio.indexOf("    const id = held.opportunity.id;",consumerStart)).split("\n").slice(1).join("\n");
 const auto=portfolio.slice(portfolio.indexOf("          const share = prepaid?.share"),portfolio.indexOf("\n        } else {",portfolio.indexOf("          const share = prepaid?.share")));
 const code=held+"\n"+extra+"\n"+eligible+"\nreturn {select:o=>[o].filter("+expr+").length===1, current:replied=>{const history=null;"+consumer+"return !!held.fundedByBuyer;}, auto:(one,costAfter,prepaid,answered)=>{"+auto+";return !!one.fundedByBuyer;}};";
 const api=new Function("modelledTiming","established","capitalOwnEvidence","withHistoryClose",code)(o=>({timing:o.timing,share:o.share,basis:"controlled typed timing"}),i=>i.provenance==="EVIDENCE",o=>o.capital.provenance==="EVIDENCE",o=>o);
 const fixed=v=>({value:v,low:v,high:v,provenance:"EVIDENCE"});
 const swept=(low,high)=>({value:null,low,high,provenance:"UNKNOWN"});
 const inf=(low,high)=>({...swept(low,high),inferred:{tier:"ESTIMATE",p10:low,p90:high}});
 const make=(price,cost,cap,other={})=>({price,directCost:cost,capital:cap,agreedValue:0,timing:"PREPAID",share:1,...other});
 const good=make(fixed(1800),fixed(1100),fixed(600));
 const cases=[];const check=(name,actual,expected)=>cases.push({name,actual,expected,pass:JSON.stringify(actual)===JSON.stringify(expected)});
 for(const [n,o,expected] of [
 ["bounded full",good,true],["conditional conversion of stated deposit",{...good,share:.5},true],["exact combined coverage",make(fixed(1700),fixed(1100),fixed(600)),true],
 ["historical native gifts overlapping swept",make(swept(690,3450),swept(550,3000),swept(0,300)),false],
 ["price below cost",make(fixed(800),fixed(900),fixed(0)),false],["price below capital",make(fixed(1000),fixed(950),fixed(1500)),false],
 ["two separately due upper exposures",make(fixed(1500),fixed(1100),fixed(600)),false],
 ["unknown cost",make(fixed(2000),swept(0,600),fixed(0)),false],["unknown capital",make(fixed(2000),fixed(500),swept(0,1000)),false],
 ["no bounds",make(fixed(2000),{value:null,low:null,high:null},fixed(0)),false],
 ["nonfinite capital",make(fixed(2000),fixed(500),fixed(Infinity)),false],
 ["unknown timing",{...good,timing:"UNKNOWN"},false],["arrears award",{...good,timing:"ARREARS"},false],["existing agreement",{...good,agreedValue:100},false],
 ["inferred bounded",make(swept(2000,2500),inf(600,1100),inf(20,600)),true],
 ["distribution extends cost beyond summary",make(fixed(1800),{...inf(600,1100),distribution:{kind:"RANGE",min:600,max:2000}},fixed(600)),false],
 ["empirical price downside",make({...swept(1800,2500),distribution:{kind:"EMPIRICAL",values:[900,2500]}},fixed(1100),fixed(600)),false],
 ["established no direct cost",make(fixed(1800),fixed(0),fixed(0)),false]
 ]) check("lever "+n,api.select(o),expected);
 for(const [n,o,expected] of [["unchanged",good,true],["reprice after funding", {...good,price:fixed(1000)},false],["partner discount", {...good,price:fixed(1500)},false],["bundle cost", {...good,directCost:fixed(1800)},false],["terms invalidated",{...good,timing:"ARREARS"},false],["original never flagged",good,false]]) {
  check("portfolio "+n,api.current({...o,fundedByBuyer:n!=="original never flagged"}),expected);
 }
 for(const [n,o,costAfter,share,expected] of [
 ["unknown cost",make(fixed(1000),swept(0,8000),inf(4000,5000)),null,1,false],
 ["actual partial",make(fixed(1000),fixed(900),inf(4000,5000)),{high:0},.5,false],
 ["full cost-only offset with residual capital",make(fixed(1000),fixed(900),inf(4000,5000)),{high:0},1,true],
 ["cost exceeds price despite supplier offset",make(fixed(1000),fixed(1500),fixed(0)),{high:0},1,false],
 ["distribution costs exceed actual advance",make(fixed(1000),{...inf(600,900),distribution:{kind:"RANGE",min:600,max:1600}},fixed(0)),{high:0},1,false],
 ["nonzero cost remainder",good,{high:1},1,false]
 ]) check("automatic "+n,api.auto(o,costAfter,{share},null),expected);
 return {classification:"controlled native source slices; typed timing and evidence predicates injected; historical original gift fixture amounts retained; actual market receipt not claimed; no native CI",passed:cases.filter(c=>c.pass).length,total:cases.length,cases};
}
if(typeof module!=="undefined")module.exports={replay};
if(typeof require!=="undefined" && require.main===module){const fs=require("node:fs"),result=replay(...process.argv.slice(2).map(x=>fs.readFileSync(x,"utf8")));console.log(JSON.stringify(result,null,2));if(result.passed!==result.total)process.exitCode=1;}
