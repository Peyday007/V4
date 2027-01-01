'use strict';
const fs=require('node:fs');
function replay(timing,nature,goal,construct,reconstruction,portfolio){
 const f=(s,n)=>{const m=new RegExp("^(?:export )?function "+n+"\\(","m").exec(s);if(!m)throw Error(n);return s.slice(m.index,s.indexOf("\n}\n",m.index)+3).replace(/^export /,"")};
 const rx=nature.split("\n").filter(l=>/^const [A-Z_]+ = \/.*;$/ .test(l)).join("\n");
 const nat=f(nature,"paymentNatureOf").replace("text: string | null | undefined): PaymentNatureReading","text)").replace("(re: RegExp): string | null =>","(re) =>");
 const code=timing.replace(/^import .*$/m,"").replace(/^export type PaymentTiming = .*$/m,"").replace(/^export interface \w+ \{[\s\S]*?^\}/gm,"").replace(/\bexport /g,"")
   .replace("const UNKNOWN_READING: PaymentTimingReading","const UNKNOWN_READING")
   .replace("function statedPrepaidShare(text: string): number | null","function statedPrepaidShare(text)")
   .replace("function timingOfText(text: string | null | undefined, basis: string, award = true): PaymentTimingReading","function timingOfText(text,basis,award=true)")
   .replace("function combineTimings(readings: readonly PaymentTimingReading[]): PaymentTimingReading","function combineTimings(readings)")
   .replace("function openingTiming(o: TimingFields, basis: string): PaymentTimingReading","function openingTiming(o,basis)")
   .replace(/function modelledTiming\([^\n]+\): PaymentTimingReading/,"function modelledTiming(one)")
   .replace("function competitiveAwardCue(text: string): string | null","function competitiveAwardCue(text)")
   .replace(/function isCompetitiveAward\([^\n]+\): boolean/,"function isCompetitiveAward(o)");
 const origClassifier=timing.includes("function competitiveAwardCue")?"":goal.match(/^const AWARD_SERVICE = .*;$/m)[0]+"\n"+f(goal,"isCompetitiveAward").replace(/function isCompetitiveAward\([^\n]+\): boolean/,"function isCompetitiveAward(o)");
 const basis=f(construct,"openingBasis").replace("o: Pick<CashOpportunity, 'title'>): string","o)");
 const buyer=f(construct,"buyerTermsOf").replace(/function buyerTermsOf\([^\n]+\): \{ buyerTerms\?: PaymentTimingReading \}/,"function buyerTermsOf(demand,related)").replace("(one): one is PaymentTimingReading =>","(one) =>");
 const inherit=f(goal,"inheritedTerms").replace(/function inheritedTerms\([^\n]+\): string \| null/,"function inheritedTerms(one)");
 const eligible=f(reconstruction,"prepaymentEligible").replace(/function prepaymentEligible\([^\n]+\): \{ eligible: boolean; reading: PaymentTimingReading \}/,"function prepaymentEligible(one)");
 const offset=f(portfolio,"statedPrepayment").replace(/function statedPrepayment\([^\n]+\): \{ share: number; offset: number; basis: string \} \| null/,"function statedPrepayment(one)");
 const api=new Function(rx+"\n"+nat+"\n"+code+"\n"+origClassifier+"\n"+basis+"\n"+buyer+"\n"+inherit+"\n"+eligible+"\n"+offset+"\nreturn {timingOfText,openingTiming,modelledTiming,isCompetitiveAward,buyerTermsOf,inheritedTerms,prepaymentEligible,statedPrepayment};")();
 const claim="The Pennsylvania PUC Bureau of Technical Utility Services issued an RFP (2026) for technical utility review services.";
 const rfp={title:"RFP: utility review services",source:claim,buyingSignal:null,id:"record"};
 // Historical source and documented cost/limit; modified terms and price are controlled diagnostics, not source facts.
 const model=(op,award,price=1000000)=>({opportunity:op,competitiveAward:award,price:{low:price,value:null},directCost:{value:881310,low:881310,high:881310},capital:{low:0,high:881310}});
 const cases=[];const check=(name,actual,expected)=>cases.push({name,actual,expected,pass:JSON.stringify(actual)===JSON.stringify(expected)});
 const value=x=>[x.timing,x.share??null];
 const combined=(op,flag)=>{const m=model(op,flag);return [value(api.openingTiming(op,"opening")),value(api.modelledTiming(m)),api.prepaymentEligible(m).eligible,api.statedPrepayment(m)?.offset??null]};
 for(const [name,terms] of [["original unknown",null],["asserted full","100% paid in advance"],["asserted before award share","25% deposit before award"],["possible advance","payment may be made in advance"],["arrears","net 30 after acceptance"]]) {
   const op={...rfp,paymentTerms:terms};
   check("award "+name,combined(op,true),[["ARREARS",null],["ARREARS",null],false,null]);
   const inherited=api.buyerTermsOf({name:"bureaus"},[op]);
   check("construction "+name,[inherited.buyerTerms?.timing??null,api.modelledTiming(model({id:"arr",title:"Constructed: state technical utility services bureaus",paymentTerms:api.inheritedTerms(inherited)},false)).timing],["ARREARS","ARREARS"]);
 }
 for (const [name,title,terms,expected] of [
  ["ordinary full","Corporate gifts, supplier drop-ships","paid in full at checkout before the supplier ships",1],
  ["ordinary deposit","Corporate gifts","75% deposit at order, balance on delivery",0.75],
  ["paid bid preparation","RFP response writing","50% deposit at signing, balance on delivery",0.5],
  ["paid grant writer","grant application writing","50% deposit, balance on delivery",0.5],
 ]) {
  const op={id:"sale",title,paymentTerms:terms,source:null,buyingSignal:null};
  check(name,[api.isCompetitiveAward(op),...combined(op,false)],[false,["PREPAID",expected],["PREPAID",expected],true,expected*1000000]);
 }
 check("source-only RFP claim",value(api.timingOfText(claim,"claim")),["ARREARS",null]);
 check("source-only paid service",value(api.timingOfText("RFP response writing, 50% deposit at signing, balance on delivery","claim")),["PREPAID",0.5]);
 check("contingent reward opening with asserted advance",value(api.openingTiming({title:"Bug bounty program",paymentTerms:"paid in full at checkout"},"opening")),["ARREARS",null]);
 check("post-award native flag false controlled terms only",value(api.modelledTiming(model({...rfp,paymentTerms:"15% paid in advance, balance on acceptance"},false))),["PREPAID",0.15]);
 for(const t of ["no prepayment required","prepayment optional","150% upfront","1000% upfront","150% up front","not paid in full at checkout","payment may be made in advance"]){
  const x=api.timingOfText(t,"terms",false);
  check("G2-54 "+t,x.share??null,null);
 }
 check("explicit spaced full prepayment",value(api.timingOfText("Paid in full up front at checkout","terms",false)),["PREPAID",1]);
 check("explicit spaced partial",value(api.timingOfText("50% up front, balance on delivery","terms",false)),["PREPAID",0.5]);
 return {classification:"controlled diagnostic on exact source slices; historical RFP original retained; modified terms/price not real receipts; no native DB/portfolio/reconstruction integration",passed:cases.filter(c=>c.pass).length,total:cases.length,cases};
}
module.exports={replay};
if(require.main===module){const args=process.argv.slice(2),r=replay(...args.map(s=>fs.readFileSync(s,"utf8")));console.log(JSON.stringify(r,null,2));if(r.passed!==r.total)process.exitCode=1;}
