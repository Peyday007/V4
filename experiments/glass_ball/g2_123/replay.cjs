function parser(source,timingSource,natureSource) {
  const fn=(src,n)=>{const m=new RegExp("^(?:export )?function "+n+"\\(","m").exec(src);if(!m)throw Error(n);return src.slice(m.index,src.indexOf("\n}\n",m.index)+3).replace(/^export /,"")};
  const constants=(src,names)=>names.map(n=>{const m=new RegExp("^(?:export )?const "+n+"\\s*[:=]","m").exec(src);if(!m)throw Error(n);return src.slice(m.index,src.indexOf(";\n",m.index)+1).replace(/^export /,"").replace(": PaymentTimingReading","")}).join("\n");
  const nature=constants(natureSource,["REWARD_PROGRAM","REWARD_FOR","GRANT_MONEY","GRANT_ACT","AWARD_MONEY","CONTRACT_AWARD","AWARD_PRICED","TRANSFER","CLAIM_PAYOUT","TRANSFER_ACT","PRIZE","NO_EXCHANGE","SUPPLIER_PRICE_FRAME","RECEIPT","COMPENSATION","EMPLOYMENT","PURCHASE"])+"\n"+fn(natureSource,"paymentNatureOf").replace("(text: string | null | undefined): PaymentNatureReading","(text)").replace("(re: RegExp): string | null","(re)");
  const timing=constants(timingSource,["COMPETITIVE_AWARD","AWARD_SERVICE","PREPAID_TERMS","PART_BEFORE_DELIVERY","AFTER_DELIVERY_TERMS","SHARE_BEFORE_DELIVERY","PART_ONLY","UNKNOWN_READING","NON_BINDING_ADVANCE"].filter(n=>new RegExp("^(?:export )?const "+n+"\\s*[:=]","m").test(timingSource)))+"\n"+(timingSource.includes("function competitiveAwardCue(")?fn(timingSource,"competitiveAwardCue").replace("(text: string): string | null","(text)"):"")+"\n"+fn(timingSource,"statedPrepaidShare").replace("(text: string): number | null","(text)")+"\n"+fn(timingSource,"timingOfText").replace("(text: string | null | undefined, basis: string, award = true): PaymentTimingReading","(text,basis,award=true)");
  let code=constants(source,["NOT_OPEN","SUPPLIER_TERM_DAYS"])+"\n";
  if(source.includes("function boundBuyerAdvance(")){
    code+=constants(source,["SUPPLIER_ROLE","BUYER_PAYER","BUYER_PASSIVE","SUPPLIER_ISSUER","SUPPLIER_PAYABLE","BUYER_OTHER_PAYMENT","SEPARATE_CLAUSE","SUPPLIER_PARTIAL"])+"\n"+fn(source,"boundBuyerAdvance").replace("(text: string, share: number): boolean","(text,share)")+"\n"+fn(source,"boundSupplierTerms").replace("(text: string): number | null","(text)")+"\n";
  }
  code+=fn(source,"restructureAnswerOf").replace(/\(claim: Pick<ResearchClaim,[^\n]+?mechanism: RestructureMechanism\): RestructureEvidence \| \{ refused: string \}/,"(claim,mechanism)");
  if(source.includes("function restructureDenialOf(")) code+="\n"+constants(source,["SUPPLIER_TERMS_DENIAL","BUYER_ADVANCE_DENIAL","BUYER_DEPOSIT_DENIAL"])+"\n"+fn(source,"restructureDenialOf").replace(/\(claim: Pick<ResearchClaim,[^\n]+?mechanism: RestructureMechanism\): RestructureEvidence \| null/,"(claim,mechanism)").replace("'DEPOSIT' as const","'DEPOSIT'");
  code=code.replace(/([A-Za-z0-9_$\]\)])!(?=[.\[;,\s)\]}<])/g,"$1");
  const api=new Function(nature+"\n"+timing+"\n"+code+"\nconst mechanismWords=x=>x.toLowerCase();return {restructureAnswerOf,restructureDenialOf:typeof restructureDenialOf==='function'?restructureDenialOf:()=>null};")();

  return api;
}

function routeAPI(source, timingSource, natureSource) {
  // Reuse exact parser from replay rather than substitute decisions. Capture its
  // output per actual answer, then exercise the production scope reader on that same input.
  const raw=source.slice(source.indexOf("export async function restructureEvidenceOf"),source.indexOf("\n}\n",source.indexOf("export async function restructureEvidenceOf"))+3)
    .replace("export async function","async function")
    .replace(/projectId: string,\n  goalId: string,\n  deps: \{ claimsAnsweringScope\?: typeof claimsAnsweringScope \} = \{\},\n\): Promise<Map<string, RestructureEvidence\[\]>>/,"projectId,goalId,deps={})")
    .replace("new Map<string, RestructureEvidence[]>()","new Map()");
  const q=source.slice(source.indexOf("export function restructureQuestionOf"),source.indexOf("\n}\n",source.indexOf("export function restructureQuestionOf"))+3)
    .replace("export function","function")
    .replace(/\(goalId: string, idea: \{ title: string; statement: string \}\): \{ opportunityId: string; mechanism: RestructureMechanism \} \| null/,"(goalId,idea)");
  const definitions=source.slice(source.indexOf("const RESTRUCTURE_MECHANISMS:"),source.indexOf("/** Words that say a mechanism")).replace(": readonly RestructureMechanism[]","").replace(": Record<RestructureMechanism, RegExp>","");
  const scope=source.slice(source.indexOf("export function goalGraphScope"),source.indexOf("\n}\n",source.indexOf("export function goalGraphScope"))+3).replace("export function","function").replace("(goalId: string, opportunityId: string): string","(goalId,opportunityId)");
  const api=parser(source,timingSource,natureSource);
  const run=new Function("restructureAnswerOf","restructureDenialOf",definitions+"\n"+scope+"\nconst mechanismWords=m=>m.toLowerCase().replace(/_/g,' ');\n"+q+"\n"+raw+"\nreturn {restructureEvidenceOf,restructureQuestionOf};")(api.restructureAnswerOf,api.restructureDenialOf);
  return run;
}

'use strict';
function consumer(source,extra=[]){
 const fn=n=>{const m=new RegExp("^(?:export )?function "+n+"\\(","m").exec(source);if(!m)throw Error(n);return source.slice(m.index,source.indexOf("\n}\n",m.index)+3).replace(/^export /,"")};
 const nn=s=>s.replace(/([A-Za-z0-9_$\]\)])!(?=[.\[;,\s)\]}])/g,"$1");
 const held=["capitalHeldOf","costHeldOf"].map(n=>fn(n).replace(/\(one: ModelledOpportunity\): \{ low: number; high: number; own: boolean \} \| null/,"(one)")).join("\n");
 const edge=fn("fundingEdge").replace("(input: ModelInput, side: 'LOW' | 'HIGH'): number | null","(input, side)").replace("const values: number[]","const values");
 const full=fn("fullAdvanceCovers").replace("(one: ModelledOpportunity, allExposure: boolean): boolean","(one, allExposure)");
 const stated=fn("statedPrepayment").replace(/\(one: ModelledOpportunity\): \{ share: number; offset: number; basis: string \} \| null/,"(one)");
 const answered=fn("evidencedRestructuring").replace(/\(one: PlannedOpening\): \{[^\n]+\} \| null/,"(one)").replace("let share: number | null","let share").replace("let termDays: number | null","let termDays").replace("const parts: string[]","const parts");
 const alloc=source.includes("function allocateFundingOffsets(")?fn("allocateFundingOffsets").replace(/function allocateFundingOffsets\(input: \{[\s\S]*?\}\): \{ capitalOffset: number; costOffset: number \}/,"function allocateFundingOffsets(input)"):"";
 const at=source.indexOf("    const heldCapital = capitalHeldOf(one);");
 let gate=source.slice(at,source.indexOf("    /*\n     * The same for what one deal costs",at)).replace(/    type Held = [^\n]+\n/,"").replace(" as Array<[number | null, string]>","").replace("(l): l is [number, string]","(l)").replace(/let (heldOut|cashStructure): string \| null/g,"let $1").replace("let floorHeld: Held","let floorHeld").replace(/let restructureFor: [^\n]+ = null;/,"let restructureFor = null;").replace("(h: Held, offset: number): Held","(h, offset)").replace("(h: Held): Held","(h)").replace(/\(h: Held\)/g,"(h)");
 const den=source.includes("function deniedRestructuringMechanisms(")?fn("deniedRestructuringMechanisms").replace("(answers: readonly RestructureEvidence[]): Set<RestructureMechanism>","(answers)"):"";
 const code=nn(den+"\n"+held+"\n"+edge+"\n"+full+"\n"+stated+"\n"+answered+"\n"+alloc+"\nreturn {statedPrepayment,evidencedRestructuring,gate:(one,input,capital)=>{let refused=null,stakeFunded=false,spendCeiling=input.capitalCeiling===null?null:Math.max(0,input.capitalCeiling-(input.committed?.spend??0)),unestablished=[];"+gate+"return {held:!!heldOut,capital:capital.amount,floor:floorHeld?.low??null,funded:!!one.fundedByBuyer};}};");
 const api=new Function("modelledTiming","established","capitalOwnEvidence","whole","percentOf","BUYER_FUNDED","overLimit","overSpend",code)(o=>o.timing??{timing:"UNKNOWN",share:null,basis:"fixture unknown"},o=>o.provenance==="EVIDENCE",o=>o.capital.provenance==="EVIDENCE",n=>String(Math.round(n)),s=>String(s*100)+"%","assumption",()=>"held capital",()=>"held cost");
 const fixed=value=>({value,low:value,high:value,provenance:"EVIDENCE",source:null,note:""});
 const inferred=(low,high,note="inferred from comparable openings")=>({value:null,low,high,provenance:"UNKNOWN",source:null,note,inferred:{tier:"COMPARABLE",justified:false,p10:low,p50:(low+high)/2,p90:high,observations:3}});
 const dep=share=>({mechanism:"PREPAYMENT",share,claimId:"fixture",sourceUrl:"https://example.org/terms",basis:"Buyers of commercial kitchen installs pay a "+(share*100)+"% deposit at order"});
 const terms=termDays=>({mechanism:"SUPPLIER_TERMS",termDays,claimId:"fixture",sourceUrl:"https://example.org/terms",basis:"Restaurant equipment distributors invoice new commercial accounts on net "+termDays+" terms."});
 const base={opportunity:{id:"cop_install",title:"Commercial kitchen equipment install",paymentTerms:null},price:fixed(4000),capital:inferred(4000,4200),directCost:fixed(2500),daysToCash:fixed(7),agreedValue:0,competitiveAward:false};
 const cases=[];const check=(name,actual,expected)=>cases.push({name,actual,expected,pass:JSON.stringify(actual)===JSON.stringify(expected)});
 const read=(over={},beforeProof=null,ceiling=3000,committed=0)=>{const o={...base,...over};const r=api.gate(o,{capitalCeiling:ceiling,beforeProof,committed:{spend:committed}},{amount:o.capital.high});return [r.held,r.capital,r.floor,r.funded];};
 check("native accepted deposit 50%",read({restructureEvidence:[dep(.5)]}),[false,2200,2000,false]);
 check("native accepted net30",read({restructureEvidence:[terms(30)]}),[false,1700,1500,false]);
 check("native insufficient deposit/net5 held",read({restructureEvidence:[dep(.1),terms(5)]}),[true,4200,4000,false]);
 check("no answer stays held",read(),[true,4200,4000,false]);
 check("native own stated 75%",read({timing:{timing:"PREPAID",share:.75,basis:"75% at order"}}),[false,1200,1000,false]);
 check("native own stated full only residual capital",read({timing:{timing:"PREPAID",share:1,basis:"full at order"}}),[false,200,0,false]);
 const dual={directCost:inferred(3800,3900),restructureEvidence:[dep(.5)]};
 check("one 2000 advance cannot meet separate 1500+800 gaps",read(dual,2500),[true,4200,4000,false]);
 check("exact dual lower gap 1200+800 can be covered once",read(dual,2800),[false,3000,2800,false]);
 check("separate 1000+1500 needs more than 2000",read({directCost:inferred(2500,2600),restructureEvidence:[dep(.5)]},null,3000,2000),[true,4200,4000,false]);
 check("single cost limit does not reuse advance in capital",read({capital:inferred(500,600),directCost:inferred(3800,3900),restructureEvidence:[dep(.5)]}),[false,600,500,false]);
 check("supplier bill relief reserved for cost on dual gate",read({directCost:inferred(3800,3900),restructureEvidence:[terms(30)]},2500),[true,4200,4000,false]);
 check("combined advance/deferral cap remaining price",api.evidencedRestructuring({...base,restructureEvidence:[dep(.5),terms(30)]})?.offset,4000);
 check("stated advance plus later term uses balance not full bill",api.evidencedRestructuring({...base,timing:{timing:"PREPAID",share:.75,basis:"75%"},restructureEvidence:[terms(30)]})?.offset,1000);
 check("full advance has no further unallocated buyer balance",api.evidencedRestructuring({...base,timing:{timing:"PREPAID",share:1,basis:"full"},restructureEvidence:[terms(30)]})?.offset??null,null);
 check("one-time pre-deal setup not paid by later supplier terms",read({capital:inferred(4000,4200,"a one-time setup cost paid before the first deal"),restructureEvidence:[terms(30)]}),[true,4200,4000,false]);
 check("price draw lower tail bounds deposit",api.statedPrepayment({...base,price:{...fixed(4000),distribution:{kind:"RANGE",min:2000,max:4000}},timing:{timing:"PREPAID",share:.5,basis:"50%"}})?.offset,1000);
 check("supplier terms without finite price hold",api.evidencedRestructuring({...base,price:{value:null,low:null,high:null},restructureEvidence:[terms(30)]})?.offset??null,null);
 check("short supplier timing never credits",api.evidencedRestructuring({...base,restructureEvidence:[terms(5)]})?.offset??null,null);
 check("small deposit native gate remains held",read({restructureEvidence:[dep(.1)]}),[true,4200,4000,false]);
 check("distinct later buyer balance covers supplier due then remaining advance cap",read({directCost:inferred(3800,3900),restructureEvidence:[dep(.5),terms(30)]},2500),[false,2200,2000,false]);
 for(const x of extra)check(x.name,read({restructureEvidence:x.answers}),x.expected);
 return {classification:"controlled exact source-slice gate replay on retained native fixture and adversarial variations; explicit TS erasure and typed timing/established adapters; not native portfolio/PG or market acceptance",passed:cases.filter(c=>c.pass).length,total:cases.length,cases};
}


async function run(source,portfolio,timing,nature) {
 const {restructureEvidenceOf,restructureQuestionOf}=routeAPI(source,timing,nature);
 const P="PREPAYMENT",S="SUPPLIER_TERMS",goal="plan",op="cop_install";
 const posS="Restaurant equipment distributors invoice new commercial accounts on net 30 terms.", negS="Suppliers do not extend terms to new accounts.", posP="Buyers of commercial kitchen installs pay a 50% deposit at order, the balance on completion.", negP="Buyers pay only after delivery.", noDep="Buyers pay no deposit.", posFull="Buyers prepay 100% of the price before delivery.";
 let serial=0;
 const mk=(mechanism,claim,opts={})=>({claim:{id:"c"+(++serial),claim,accepted:true,sourceUrl:"https://example.org/terms",...opts.claim},idea:{title:'Causal unknown: whether "Kitchen install" can be restructured within the goal\'s limit: '+mechanism.toLowerCase().replace(/_/g," "),statement:"For causal graph goal:"+(opts.goal??goal)+":opening:"+(opts.op??op)+", establish from sourced evidence: targeted claim"}});
 const cases=[
 ["supplier positive",[mk(S,posS)],1,[false,1700,1500,false]],
 ["supplier contradictory",[mk(S,posS),mk(S,negS)],2,[true,4200,4000,false]],
 ["same contradiction reversed",[mk(S,negS),mk(S,posS)],2,[true,4200,4000,false]],
 ["buyer positive",[mk(P,posP)],1,[false,2200,2000,false]],
 ["buyer contradictory",[mk(P,posP),mk(P,negP)],2,[true,4200,4000,false]],
 ["deposit specific contradictory",[mk(P,posP),mk(P,noDep)],2,[true,4200,4000,false]],
 ["supplier contradicted, buyer alone remains",[mk(S,posS),mk(S,negS),mk(P,posP)],3,[false,2200,2000,false]],
 ["buyer contradicted, supplier alone remains",[mk(P,posP),mk(P,negP),mk(S,posS)],3,[false,1700,1500,false]],
 ["both denied",[mk(P,posP),mk(P,negP),mk(S,posS),mk(S,negS)],4,[true,4200,4000,false]],
 ["negative only",[mk(S,negS)],1,[true,4200,4000,false]],
 ["unaccepted contrary",[mk(S,posS),mk(S,negS,{claim:{accepted:false}})],1,[false,1700,1500,false]],
 ["unsourced contrary",[mk(S,posS),mk(S,negS,{claim:{sourceUrl:null}})],1,[false,1700,1500,false]],
 ["wrong role denial",[mk(S,posS),mk(S,negP)],1,[false,1700,1500,false]],
 ["foreign scope denial",[mk(S,posS),mk(S,negS,{goal:"other"})],1,[false,1700,1500,false]],
 ["foreign opening denial",[mk(S,posS),mk(S,negS,{op:"other"})],1,[false,1700,1500,false]],
 ["exact term restricted to established accounts",[mk(S,posS),mk(S,"Suppliers offer net 30 only to established accounts.")],2,[true,4200,4000,false]],
 ["bare no number not denial",[mk(S,posS),mk(S,"Net terms may be available.")],1,[false,1700,1500,false]],
 ["two positive lower",[mk(S,posS),mk(S,"Distributors invoice on net 5 terms.")],2,[true,4200,4000,false]],
 ["two positive higher",[mk(S,posS),mk(S,"Suppliers invoice net 45.")],2,[false,1700,1500,false]],
 ["distinct full advance and no deposit",[mk(P,posFull),mk(P,noDep)],2,[false,200,0,false]],
 ["refuted positive grants nothing",[mk(S,posS,{claim:{contradictionState:"REFUTED"}})],0,[true,4200,4000,false]],
 ["refuted denial leaves supported terms",[mk(S,posS,{claim:{contradictionState:"SUPPORTED"}}),mk(S,negS,{claim:{contradictionState:"REFUTED"}})],1,[false,1700,1500,false]],
 ["refuted both",[mk(S,posS,{claim:{contradictionState:"REFUTED"}}),mk(S,negS,{claim:{contradictionState:"REFUTED"}})],0,[true,4200,4000,false]],
 ["invalidation removes positive",[mk(S,posS,{claim:{invalidationMetAt:"2026-12-30T20:00:00Z"}})],0,[true,4200,4000,false]],
 ["invalidation removes denial",[mk(S,posS),mk(S,negS,{claim:{invalidationMetAt:"2026-12-30T20:00:00Z"}})],1,[false,1700,1500,false]],
 ["distinct net45 vs net30 restriction",[mk(S,"Suppliers invoice new accounts on net 45 terms."),mk(S,"Suppliers offer net 30 only to established accounts.")],2,[false,1700,1500,false]],
 ["restricted supplier plus buyer deposit",[mk(S,posS),mk(S,"Suppliers offer net 30 only to established accounts."),mk(P,posP)],3,[false,2200,2000,false]],
 ["foreign restriction ignored",[mk(S,posS),mk(S,"Suppliers offer net 30 only to established accounts.",{op:"other"})],1,[false,1700,1500,false]],
 ["compound condition not categorical",[mk(S,posS),mk(S,"Suppliers offer net 30 only to established accounts, or new accounts with approval.")],1,[false,1700,1500,false]]
 ];
 const checks=[],extras=[];
 for(const [name,rows,count,expected] of cases){
  const result=await restructureEvidenceOf("fixture-project",goal,{claimsAnsweringScope:async(p,s)=>{if(p!=="fixture-project"||s!=="goal:plan:opening:")throw Error("scope mismatch");return rows}});
  const answers=result.get(op)??[];
  checks.push({name,expected:count,actual:answers.length,pass:answers.length===count,answers});
  extras.push({name,answers,expected});
 }
 // Existing code's scope resolver and actual question generation; no send/effect.
 const f=(src,n)=>{const pos=src.indexOf("function "+n+"(");if(pos<0)throw Error(n);return src.slice(pos,src.indexOf("\n}\n",pos)+3)};
 let q=f(portfolio,"restructuringOf").replace(/function restructuringOf\([\s\S]*?\): Restructuring \{/,"function restructuringOf(one,input) {").replace("const mechanisms: Restructuring['mechanisms']","const mechanisms").replace(/ as const/g,"").replace(/([A-Za-z0-9_$\]\)])!(?=[.\[;,\s)\]}])/g,"$1");
 const den=portfolio.includes("function deniedRestructuringMechanisms(")?f(portfolio,"deniedRestructuringMechanisms").replace("(answers: readonly RestructureEvidence[]): Set<RestructureMechanism>","(answers)"):"";
 const question=new Function("modelledTiming","MIN_SHARE_WORTH_RESEARCHING","whole","percentOf",den+"\n"+q+"\nreturn restructuringOf;")(()=>({timing:"UNKNOWN"}),0.1,String,x=>String(Math.ceil(100*x))+"%");
 const needs=new Function("mechanismWords",f(source,"restructureNeedsOf").replace("(d: Pick<DemandEstimate, 'title' | 'restructure'>): Need[]","(d)")+"\nreturn restructureNeedsOf;")(x=>x.toLowerCase().replace(/_/g," "));
 const qcase=(name,answers,mechanism,contested,exists)=>{const model={opportunity:{title:"Commercial kitchen equipment install"},price:{low:4000},directCost:{high:2500},repeatable:false,restructureEvidence:answers};const restruct=question(model,{kind:"CAPITAL",exposure:{low:4000,high:4200},limit:3000,potential:4000,remaining:10000});const m=restruct.mechanisms.find(m=>m.mechanism===mechanism);const ask=needs({title:model.opportunity.title,restructure:restruct}).find(v=>v.subject.endsWith(mechanism.toLowerCase().replace(/_/g," ")));let correct=!!m===exists&&!!m?.contested===contested;if(ask){correct=correct&&ask.subject.includes("conflicting evidence")===contested&&ask.question.includes("Reconcile the conflicting accepted sources")===contested;const route=restructureQuestionOf(goal,{title:"Causal unknown: "+ask.subject,statement:"For causal graph goal:plan:opening:cop_install, establish from sourced evidence: "+ask.question});correct=correct&&route?.mechanism===mechanism&&route?.opportunityId===op;} checks.push({name,pass:correct,subject:ask?.subject??null,marked:!!m?.contested});};
 qcase("supplier conflict clarification",extras[1].answers,S,true,true);
 qcase("buyer conflict clarification",extras[4].answers,P,true,true);
 qcase("positive remains settled",extras[0].answers,S,false,false);
 qcase("negative alone ordinary question",extras[9].answers,S,false,true);
 qcase("separate full advance remains settled",extras[19].answers,P,false,false);
 const outcome=consumer(portfolio,extras);
 return {classification:"Controlled exact source slices; native retained kitchen fixture + adversarial input transport, stub scope DB and capital adapters; not native PG/CI or actual market proof",readerAndQuestions:{passed:checks.filter(x=>x.pass).length,total:checks.length,checks},consumer:outcome};
}
if(typeof module!=="undefined")module.exports={run};
if(typeof require!=="undefined"&&require.main===module){const fs=require("node:fs");run(...process.argv.slice(2).map(p=>fs.readFileSync(p,"utf8"))).then(r=>console.log(JSON.stringify(r,null,2)))}
