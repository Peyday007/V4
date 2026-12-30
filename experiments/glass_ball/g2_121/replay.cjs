'use strict';
function replay(source,timingSource,natureSource) {
  const fn=(src,n)=>{const m=new RegExp("^(?:export )?function "+n+"\\(","m").exec(src);if(!m)throw Error(n);return src.slice(m.index,src.indexOf("\n}\n",m.index)+3).replace(/^export /,"")};
  const constants=(src,names)=>names.map(n=>{const m=new RegExp("^(?:export )?const "+n+"\\s*[:=]","m").exec(src);if(!m)throw Error(n);return src.slice(m.index,src.indexOf(";\n",m.index)+1).replace(/^export /,"").replace(": PaymentTimingReading","")}).join("\n");
  const nature=constants(natureSource,["REWARD_PROGRAM","REWARD_FOR","GRANT_MONEY","GRANT_ACT","AWARD_MONEY","CONTRACT_AWARD","AWARD_PRICED","TRANSFER","CLAIM_PAYOUT","TRANSFER_ACT","PRIZE","NO_EXCHANGE","SUPPLIER_PRICE_FRAME","RECEIPT","COMPENSATION","EMPLOYMENT","PURCHASE"])+"\n"+fn(natureSource,"paymentNatureOf").replace("(text: string | null | undefined): PaymentNatureReading","(text)").replace("(re: RegExp): string | null","(re)");
  const timing=constants(timingSource,["COMPETITIVE_AWARD","AWARD_SERVICE","PREPAID_TERMS","PART_BEFORE_DELIVERY","AFTER_DELIVERY_TERMS","SHARE_BEFORE_DELIVERY","PART_ONLY","UNKNOWN_READING","NON_BINDING_ADVANCE"])+"\n"+fn(timingSource,"competitiveAwardCue").replace("(text: string): string | null","(text)")+"\n"+fn(timingSource,"statedPrepaidShare").replace("(text: string): number | null","(text)")+"\n"+fn(timingSource,"timingOfText").replace("(text: string | null | undefined, basis: string, award = true): PaymentTimingReading","(text,basis,award=true)");
  let code=constants(source,["NOT_OPEN","SUPPLIER_TERM_DAYS"])+"\n";
  if(source.includes("function boundBuyerAdvance(")){
    code+=constants(source,["SUPPLIER_ROLE","BUYER_PAYER","BUYER_PASSIVE","SUPPLIER_ISSUER","SUPPLIER_PAYABLE","BUYER_OTHER_PAYMENT","SEPARATE_CLAUSE","SUPPLIER_PARTIAL"])+"\n"+fn(source,"boundBuyerAdvance").replace("(text: string, share: number): boolean","(text,share)")+"\n"+fn(source,"boundSupplierTerms").replace("(text: string): number | null","(text)")+"\n";
  }
  code+=fn(source,"restructureAnswerOf").replace(/\(claim: Pick<ResearchClaim,[^\n]+?mechanism: RestructureMechanism\): RestructureEvidence \| \{ refused: string \}/,"(claim,mechanism)");
  code=code.replace(/([A-Za-z0-9_$\]\)])!(?=[.\[;,\s)\]}<])/g,"$1");
  const api=new Function(nature+"\n"+timing+"\n"+code+"\nconst mechanismWords=x=>x.toLowerCase();return restructureAnswerOf;")();
  const P="PREPAYMENT",S="SUPPLIER_TERMS";
  const cases=[
    [S,"Restaurant equipment distributors invoice new commercial accounts on net 30 terms.",30],
    [S,"Distributors invoice on net 5 terms.",5],[S,"Suppliers invoice net 60.",60],
    [P,"Buyers of commercial kitchen installs pay a 50% deposit at order, the balance on completion.",.5],
    [P,"Buyers pay a 10% deposit at order.",.1],
    [S,"Suppliers offer net 30 to new customers.",30],[S,"Suppliers invoice customers on net 30 terms.",30],
    [P,"Customers are required to pay a 30% deposit at order.",.3],
    [P,"A 50% deposit is paid by buyers at order.",.5],
    [S,"Supplier invoices are payable net 30.",30],
    [S,"Buyers pay net 30 after delivery.",null],[P,"Suppliers require a 50% deposit at order.",null],
    [P,"Buyers pay suppliers a 50% deposit at order.",null],
    [S,"Customers are invoiced net 30. Suppliers require payment at order.",null],
    [P,"Buyers pay net 30 after delivery. Suppliers require a 50% deposit at order.",null],
    [S,"Net 30 terms.",null],[P,"50% deposit at order.",null],
    [S,"Suppliers are invoiced net 30 after delivery.",null],
    [S,"Suppliers require a 50% deposit at ordering, with the balance invoiced on net 30 terms.",null],
    [S,"Distributors offer a choice of net 30 and net 5.",null],
    [S,"Suppliers offer furniture, and buyers are invoiced net 30.",null],
    [P,"Buyers pay for a 20% deposit insurance product.",null],
    [P,"Buyers pay a 50% deposit at order; suppliers require 70% upfront.",null],
    [P,"Buyers are invoiced net 30 after delivery.",null],
    [S,"Net 30 terms are offered only to established accounts.",null],
    [P,"Buyers pay a deposit at order.",null],
    [P,"Buyers pay a 50% deposit at order.",null,{accepted:false}],
    [S,"Suppliers invoice net 30.",null,{sourceUrl:null}],
    [P,"Buyers pay a 50% deposit at order; deposit optional.",null],
    [P,"Buyers may pay in advance.",null],
    [P,"Buyers pay a 150% deposit at order.",null],
    [P,"Buyers pay a 50% deposit at order for an RFP.",null],
    [P,"A 20% deposit insurance fee is charged, and a 50% deposit is paid by buyers at order.",null],
    [P,"Buyers pay a 20% deposit insurance fee.",null]
  ];
  const readings=cases.map(([m,claim,expected,extra],i)=>{
    const row=api({id:"controlled-"+i,claim,accepted:true,sourceUrl:"https://example.org/terms",...extra},m);
    const actual="refused" in row?null:row.termDays??row.share??null;
    return {i,m,claim,expected,actual,pass:actual===expected,reason:row.refused??null};
  });
  return {pass:readings.filter(r=>r.pass).length,total:readings.length,readings};
}

async function routeReplay(source, timingSource, natureSource) {
  // Reuse exact parser from replay rather than substitute decisions. Capture its
  // output per actual answer, then exercise the production scope reader on that same input.
  const readings=replay(source,timingSource,natureSource).readings;
  const raw=source.slice(source.indexOf("export async function restructureEvidenceOf"),source.indexOf("\n}\n",source.indexOf("export async function restructureEvidenceOf"))+3)
    .replace("export async function","async function")
    .replace(/projectId: string,\n  goalId: string,\n  deps: \{ claimsAnsweringScope\?: typeof claimsAnsweringScope \} = \{\},\n\): Promise<Map<string, RestructureEvidence\[\]>>/,"projectId,goalId,deps={})")
    .replace("new Map<string, RestructureEvidence[]>()","new Map()");
  const q=source.slice(source.indexOf("export function restructureQuestionOf"),source.indexOf("\n}\n",source.indexOf("export function restructureQuestionOf"))+3)
    .replace("export function","function")
    .replace(/\(goalId: string, idea: \{ title: string; statement: string \}\): \{ opportunityId: string; mechanism: RestructureMechanism \} \| null/,"(goalId,idea)");
  const definitions=source.slice(source.indexOf("const RESTRUCTURE_MECHANISMS:"),source.indexOf("/** Words that say a mechanism")).replace(": readonly RestructureMechanism[]","").replace(": Record<RestructureMechanism, RegExp>","");
  const scope=source.slice(source.indexOf("export function goalGraphScope"),source.indexOf("\n}\n",source.indexOf("export function goalGraphScope"))+3).replace("export function","function").replace("(goalId: string, opportunityId: string): string","(goalId,opportunityId)");
  const run=new Function("restructureAnswerOf",definitions+"\n"+scope+"\nconst mechanismWords=m=>m.toLowerCase().replace(/_/g,' ');\n"+q+"\n"+raw+"\nreturn restructureEvidenceOf;")((claim,m)=>{
    const x=readings.find(r=>r.i===claim.fixtureIndex&&r.m===m);if(!x)throw Error("missing exact parser output");
    return x.actual===null?{refused:x.reason}:{mechanism:m,claimId:claim.id,basis:x.claim,sourceUrl:"https://example.org/terms",...(m==="PREPAYMENT"?{share:x.actual}:{termDays:x.actual})};
  });
  const mk=(i,op="kitchen",goal="plan")=>{let x=readings.find(r=>r.i===i);return {claim:{id:"c"+i,fixtureIndex:i},idea:{title:'Causal unknown: whether "Kitchen install" can be restructured within the goal\'s limit: '+x.m.toLowerCase().replace(/_/g," "),statement:"For causal graph goal:"+goal+":opening:"+op+", establish from sourced evidence: targeted claim"}}};
  const rows=[mk(10),mk(11),mk(18),mk(12),mk(0,"control"),mk(3,"control"),mk(0,"foreign","other")];
  const result=await run("project","plan",{claimsAnsweringScope:async(project,scope)=>{if(project!=="project"||scope!=="goal:plan:opening:")throw Error("scope");return rows}});
  const check=[{name:"crossed/mixed answers do not land",pass:!result.has("kitchen"),landed:result.get("kitchen")?.length??0},{name:"original accepted roles land",pass:result.get("control")?.length===2,landed:result.get("control")?.length??0},{name:"foreign goal held",pass:!result.has("foreign")}];
  return {pass:check.filter(x=>x.pass).length,total:check.length,check};
}

if(typeof module!=="undefined")module.exports={replay,routeReplay};
if(typeof require!=="undefined"&&require.main===module){const fs=require("node:fs");const a=process.argv.slice(2).map(p=>fs.readFileSync(p,"utf8"));routeReplay(...a).then(route=>console.log(JSON.stringify({...replay(...a),route},null,2)))}
