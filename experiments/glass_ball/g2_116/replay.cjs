'use strict';
const fs=require('node:fs'),crypto=require('node:crypto');
function replay(s,v,f,p,q) {
  function nativeVolume(v){let t=v.slice(0,v.indexOf("export interface QuantityReading"))
    .replace(/^(?:export )?interface\s+\w+\s*\{[\s\S]*?^\}/gm,"")
    .replace(/^(?:export )?function (\w+)\((.*?)\)(?::.*?)? \{/gm,(_line,n,params)=>`function ${n}(${params.replace(/(\w+)\s*:\s*\{[^}]+\}/g,"$1").replace(/(\w+)\s*:\s*[^,=]+(?=[,=]|$)/g,"$1")}) {`)
    .replace(/^(\s*(?:const|let)\s+\w+)\s*:\s*[^=\n]+(?=\s*=)/gm,"$1 ").replace(/^(\s*let\s+\w+)\s*:\s*[^;=\n]+;/gm,"$1;")
    .replace(/\((\w+): string\) =>/g,"($1) =>").replace(/new Set<string>\(/g,"new Set(").replace(/new Map<string, number>\(/g,"new Map(").replace(/([A-Za-z0-9_$\]\)])!(?=[.\[;,\s)\]}])/g,"$1").replace(/\bas const\b/g,"");
    for(const [a,b] of [
["function sharedAmong(text, at) { n: number; word: string } | null {","function sharedAmong(text, at) {"],
["function sentenceAt(text, at) { start: number; text: string } {","function sentenceAt(text, at) {"],
["new Map<number, StatedRate>()","new Map()"],
["(at: number, rate: StatedRate) =>","(at, rate) =>"],
["(n: number, period: string, units: number | null): StatedRate =>","(n, period, units) =>"],
["(m: RegExpMatchArray, n: number, period: string, unitWord: string) =>","(m, n, period, unitWord) =>"],
["(rateText: string, period: string, units: number | null): StatedRate =>","(rateText, period, units) =>"],
["(_, n: string, unit: string) =>","(_, n, unit) =>"],
["(at: number): boolean =>","(at) =>"]]) {if(!t.includes(a))throw Error("missing type erasure "+a);t=t.split(a).join(b)}
    return new Function(t+"\nreturn {readVolume,readTrialVolume};")();
  }
  function nativeFigures(f){
    let end=f.indexOf("\n}\n",f.indexOf("export function readMoneyFigures"))+3;
    let t=f.slice(0,end).replace(/^export interface MoneyFigure \{[\s\S]*?^\}/m,"")
      .replace("const SYMBOLS: Record<string, string[]> =", "const SYMBOLS =")
      .replace("function escape(value: string): string {","function escape(value) {")
      .replace("function amountOf(raw: string): number | null {","function amountOf(raw) {")
      .replace("export function readMoneyFigures(text: string, currency: string): MoneyFigure[] {","function readMoneyFigures(text, currency) {")
      .replace("const found: MoneyFigure[] =","const found =").replace("new Set<number>()","new Set()").replace("cleaned[last]!","cleaned[last]");
    return new Function(t+"\nreturn readMoneyFigures;")();
  }

  const fn=(name)=>{const re=new RegExp("^(?:export )?(?:async )?function "+name+"\\(", "m");const m=re.exec(s);if(!m)throw Error("missing "+name);return s.slice(m.index,s.indexOf("\n}\n",m.index)+3).replace(/^export /,"")};
  const con=(name)=>{const m=new RegExp("^const "+name+" = .*;$","m").exec(s);if(!m)throw Error("missing "+name);return m[0]};
  const stripFn=(t,name,args)=>t.replace(new RegExp("^function "+name+"\\([\\s\\S]*?\\{(?=\\n)"),"function "+name+"("+args+") {");
  const removeNonNull=t=>t.replace(/([A-Za-z0-9_$\]\)])!(?=[.\[;,\s)\]}])/g,"$1");
  let pt=p.replace(/^export type PriceDirection =[\s\S]*?;\n/m,"").replace(/^export type .*;\n/gm,"").replace(/^export interface \w+\s*\{[\s\S]*?^\}\n/gm,"").replace(/^const REQUESTED: ReadonlyArray<\[Exclude<PaymentNature, 'PURCHASE'>, RegExp\]> =/m,"const REQUESTED =").replace(/^(?:export )?function (\w+)\((.*?)\)(?::[^\n{]*)? \{/gm,(_line,n,params)=>"function "+n+"("+params.replace(/(\w+): [^,=]+(?=[,=]|$)/g,"$1")+") {").replace(/\((\w+): [^,)]+(,\s*\w+: [^,)]+)*\)(?:: [\w<>\[\] |]+)? =>/g,(m)=>m.replace(/(\w+): [^,)]+(?=[,)])/g,"$1").replace(/\): [\w<>\[\] |]+ =>/,") =>")).replace(/\bnew Set<PaymentNature>/g,"new Set").replace("(direction: Exclude<PriceDirection, 'SALE'>, cue: string, why: string): PriceReading =>","(direction, cue, why) =>").replace("const sale: PriceReading =","const sale =").replace("const what: Record<Exclude<PaymentNature, 'PURCHASE'>, string> =","const what =");
  const payment=new Function(pt+"\nreturn {paymentNatureOf,readPriceEvidence}")();
  let qt=q.slice(0,q.indexOf("const PERFORMER =")).replace(/^export type .*;\n/gm,"").replace(/^export interface \w+\s*\{[\s\S]*?^\}\n/gm,"").replace(/^(\s*const \w+): readonly RegExp\[\] =/gm,"$1 =").replace(/^(?:export )?function (\w+)\((.*?)\)(?::[^\n{]*)? \{/gm,(_line,n,params)=>"function "+n+"("+params.replace(/(\w+): [^,=]+(?=[,=]|$)/g,"$1")+") {").replace("(res: readonly RegExp[]): RegExpExecArray | null =>","(res) =>").replace("const out: SourceContradiction[] =","const out =").replace("m as RegExpExecArray","m");
  const fit=new Function(removeNonNull(qt)+"\nreturn {sourceContradictions,marketMismatch,offerShapeContradiction}")();
  const {readVolume}=nativeVolume(v),readMoneyFigures=nativeFigures(f);
  const inputs={...payment,...fit,readVolume,readMoneyFigures,
    withoutExampleBases:()=>{throw Error("unexpected supplier branch")},isOneTimeCost:()=>{throw Error("unexpected supplier branch")},perDealCostFigures:()=>{throw Error("unexpected supplier branch")},readSettlementDays:()=>{throw Error("unexpected settlement branch")}};
  let source=[con("RECURRING_PRICE"),con("REPEAT_PURCHASE"),con("PER_HELD_PER_PERIOD"),con("SHAPE_FIELDS"),con("SUPPLIER_PRICE_CUE"),s.match(/^export const CARD_COLUMN_FACT = .*;$/m)[0].replace(/^export /,"").replace(" as const","")].join("\n");
  source+="\n"+stripFn(fn("recurringRevenue"),"recurringRevenue","priceStatement,title")+"\n"+stripFn(fn("priceMeasure"),"priceMeasure","reading,nature,text,title,currency")+"\n"+stripFn(fn("repeatsForRunRate"),"repeatsForRunRate","opportunity,price,volume")+"\n"+stripFn(fn("kindToProvenance"),"kindToProvenance","fact");
  source+="\n"+stripFn(fn("contestedCard"),"contestedCard","facts,opening=null,now=null").replace("const contests: CardContest[] =","const contests =").replace("(field: string, c: SourceContradiction | null) =>","(field, c) =>").replace("const said: { field: string; text: string }[] =","const said =").replace(" as CardColumn[]","").replace(" as const","");
  source+="\n"+stripFn(fn("supplierPriceContests"),"supplierPriceContests","facts,opening").replace("(t): t is string =>","(t) =>").replace("const contests: SourceContradiction[] =","const contests =");
  // Check selected price parity via the old verbatim range block or factored new one.
  if(s.includes("function selectedRangePrice(")){
    source+="\n"+stripFn(fn("selectedRangePrice"),"selectedRangePrice","opportunity,currency,fact,contests");
    source+="\n"+stripFn(fn("rangePriceRepeats"),"rangePriceRepeats","opportunity,facts,currency,now");
  }else{
    const start=s.indexOf("  } else {\n    const range = fact('revenueRange');",s.indexOf("export async function modelOpportunity")),end=s.indexOf("\n  if (!price) return",start);
    if(start<0||end<0)throw Error("missing old selector");
    source+="\nfunction selectedRangePrice(opportunity,currency,fact,contests){let price=null,priceNature=null;\n"+s.slice(start+"  } else {\n".length,end-4)+"\nreturn {price,priceNature};}";
  }
  source=removeNonNull(source.replace("let price: ModelInput | null =","let price =").replace("let priceNature: ReturnType<typeof paymentNatureOf> | null =","let priceNature =").replace(/\(one\): one is NonNullable<typeof one> =>/g,"(one) =>"));
  source+="\n"+stripFn(fn("outOfGoalScope"),"outOfGoalScope","scope,opening,recurring").replace(/^[^\n]*\{ industry: string[^\n]*\n/m,"");
  source+="\n"+stripFn(fn("arrangementOutOfScope"),"arrangementOutOfScope","scope,arrangement,openings,daysLeft=null,upFront=null").replace(/\((p|o)\): \1 is NonNullable<typeof \1> =>/g,"($1) =>").replace("scope.industry!","scope.industry");
  const mapStart=s.indexOf("  const scope = target.scope;",s.indexOf("export async function composeGoalModel")),mapEnd=s.indexOf("  for (const opportunity of ordered)",mapStart);
  const scopedBlock=s.slice(mapStart,mapEnd).replace("new Map<string, HeldTerms>()","new Map()").replace("(field: string) =>","(field) =>");
  source+="\nasync function scopeMap(input,target,live,cardFactList,cardFactMap){"+scopedBlock+"\nreturn scoped;}\nreturn {scopeMap,outOfGoalScope,arrangementOutOfScope,selectedRangePrice,contestedCard};";
  // TS type erasure of a multiline object-typed argument: exact outOfGoalScope signature handling.
  source=source.replace(/function outOfGoalScope\(scope,opening,recurring\) \{\n  recurring: boolean,\n\): string \| null \{/,"function outOfGoalScope(scope,opening,recurring) {");
  const api=new Function(...Object.keys(inputs),source)(...Object.values(inputs));
  const historic="140 dental offices in the county each need their filters changed weekly.";
  const base={id:"controlled",projectId:"controlled",title:"Filter replacement",payer:"Dental offices",offerScope:"filter replacement",priceCents:null,industry:null,currency:"USD",peakFundingCents:null};
  const cases=[
    ["historical 140 filters; controlled admitted range","Dental offices paid $90 a month for filter replacement.","EVIDENCE",{},historic,true],
    ["periodic parser abbreviation","Dental offices paid $90/mo for filter replacement.","EVIDENCE",{},historic,true],
    ["per-held periodic $29 fixture","Carriers paid $29 per truck per month for fleet tracking.","EVIDENCE",{title:"Fleet tracking",payer:"Carriers",offerScope:"fleet tracking"}, "40 carriers need tracking weekly.",true],
    ["same-scope proposal is conditional only","We propose $90/mo for filter replacement.","RECOMMENDATION",{},historic,true],
    ["no exchange EVIDENCE does not establish recurring","We propose $90/mo for filter replacement.","EVIDENCE",{},historic,false],
    ["seller asks monthly","Other sellers list filter replacement for $90/month on their own websites.","EVIDENCE",{},historic,false],
    ["supplier cost per month","Printers pay $90 a month for ink supplies.","EVIDENCE",{},historic,false],
    ["off market range per month","The homeowners paid $90 a month for small roof repairs.","EVIDENCE",{},historic,false],
    ["contested even though SALE","Dental offices paid $90 a month for filter replacement, but this source does not match the proposed offer.","EVIDENCE",{},historic,false],
    ["contested recommendation","We propose $90/mo for filter replacement, but this source does not match the proposed offer.","RECOMMENDATION",{},historic,false],
    ["actual one-time paid price","Dental offices paid $90 for filter replacement.","EVIDENCE",{},historic,false],
    ["existing raw monthly","$90 a month","EVIDENCE",{priceCents:9000,raw:true},historic,true],
    ["existing title monthly","Dental offices paid $90 for filter replacement.","EVIDENCE",{title:"Monthly filters"},historic,true],
    ["existing explicit repeat purchase","Dental offices paid $90 for filter replacement.","EVIDENCE",{},"140 dental offices each pay monthly.",true],
    ["no range or repeat",null,"EVIDENCE",{},historic,false],
    ["no-positive raw zero","Dental offices paid $90 a month for filter replacement.","EVIDENCE",{priceCents:0},historic,true],
    ["positive raw card not overridden by range","Dental offices paid $90 a month for filter replacement.","EVIDENCE",{priceCents:9000},historic,false],
    ["unscoped goal unaffected","Dental offices paid $90 a month for filter replacement.","EVIDENCE",{unscoped:true},historic,true]
  ];
  return (async()=>{const results=[];for(const [name,value,kind,overrides,volume,expected] of cases){
    const op={...base,...overrides};const rows=[{field:"buyerVolume",kind:"EVIDENCE",value:volume,id:"volume",claimId:"fixture"}];
    if(value)rows.push({field:op.raw?"price":"revenueRange",kind,value,id:"price",claimId:"fixture"});
    const now=new Date("2026-12-30T15:00:00Z"),scope=op.unscoped?null:{recurring:"MONTHLY"};
    const cardFactList=async()=>rows,cardFactMap=async()=>{const m=new Map(rows.map(f=>[f.field,f]));return k=>m.get(k)??null};
    const map=await api.scopeMap({now},{scope,currency:"USD"},[op],cardFactList,cardFactMap);
    const direct=api.outOfGoalScope(scope,op,map.get(op.id).recurring),arrangement=api.arrangementOutOfScope(scope,{need:{from:"OPENING",ref:op.id},demand:{name:"controlled"},design:{repeat:"SUBSCRIPTION"}},map);
    const {fact,contests}=api.contestedCard(rows,op,now);
    const selected=op.priceCents<=0?api.selectedRangePrice(op,"USD",fact,contests):null;
    const admitted=direct===null&&arrangement===null;
    const pass=admitted===expected&&(direct===null)===(arrangement===null)&&(!name.startsWith("same-scope")||selected?.price?.provenance==="ASSUMPTION");
    results.push({name,expected,admitted,pass,direct,arrangement,recurring:map.get(op.id).recurring,selected,contests,reading:value?payment.readPriceEvidence(value,op):null});
  }return {classification:"Controlled historical regression transport and adversarial controls. Exact native source scope-map, both scope consumers, range selection, native volume/money/price-role and contradiction readers with type-only erasure; repository reads controlled, supplier and settlement branches not exercised. No native compiler, DB or market qualification.",passed:results.filter(x=>x.pass).length,total:results.length,results};})();
}
const paths=process.argv.slice(2);if(paths.length!==5)throw Error("Pass exact goalScenario.ts, volume.ts, figures.ts, paymentNature.ts, sourceFit.ts");const data=paths.map(p=>fs.readFileSync(p,'utf8'));const blob=t=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(t)+'\0'+t).digest('hex');replay(...data).then(out=>{console.log(JSON.stringify({...out,sources:data.map(blob)},null,2));if(out.passed!==out.total)process.exitCode=1}).catch(e=>{console.error(e);process.exitCode=1});
