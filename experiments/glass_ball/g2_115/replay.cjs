'use strict';
const fs=require('node:fs'),crypto=require('node:crypto');
function replay(s,v,f){
  function requireOne(src,from,to){if(src.split(from).length!==2)throw Error("expected exactly one "+from);return src.replace(from,to)}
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
  const {readVolume,readTrialVolume}=nativeVolume(v),readMoneyFigures=nativeFigures(f);
  let recurring=s.match(/^const RECURRING_PRICE = .*;\nexport function recurringRevenue\([^\n]*\) :? ?boolean \{[\s\S]*?^\}/m)?.[0];
  if(!recurring){const a=s.indexOf("const RECURRING_PRICE ="),b=s.indexOf("\n}\n",a)+3;recurring=s.slice(a,b);}
  recurring=recurring.replace("export function recurringRevenue(priceStatement: string | null | undefined, title: string | null | undefined): boolean {","function recurringRevenue(priceStatement,title) {");
  let a=s.indexOf("export function priceMeasure("),b=s.indexOf("\n}\n",a)+3;
  const priceMeasure=s.slice(a,b).replace(/^export function priceMeasure\([\s\S]*?\): QuantityMeasure \{/,"function priceMeasure(reading,nature,text,title,currency) {");
  let x=s.indexOf("  const perPeriodPrice ="),y=s.indexOf("  /*",x);
  const cap=s.slice(x,y);
  const decision=new Function("readMoneyFigures","fact","opportunity","price","counted",recurring+"\n"+priceMeasure+"\n"+cap+"\nreturn {volumeRead,measures:priceMeasure};");
  const measure=new Function("readMoneyFigures",recurring+"\n"+priceMeasure+"\nreturn priceMeasure;")(readMoneyFigures);
  const historic="140 dental offices in the county each need their filters changed weekly.";
  const data=[
    ["historical source benchmark raw monthly","$90 a month","raw",historic,60,"Property managers","Filter replacement", "EVIDENCE",140],
    ["historical benchmark range transport, same count","Dental offices paid $90 a month for filter replacement.","range",historic,60,"Dental offices","Filter replacement","EVIDENCE",140],
    ["historical $180 monthly weekly sharpening controlled transport","Shops paid $180 a month for weekly sharpening.","range","100 shops each need sharpening weekly.",30,"shops","Sharpening","EVIDENCE",100],
    ["historical $599/mo controlled range shape","Permit buyers paid $599/mo for permit data.","range","30 buyers each order data weekly.",30,"buyers","Permit data","EVIDENCE",30],
    ["parser-only periodic abbreviation wk","Stores paid $90/wk for delivery.","range","35 stores each need delivery daily.",30,"stores","Delivery","EVIDENCE",35],
    ["range proposal conservative cap","We propose $90 per month for filters.","range",historic,60,"Dental offices","Filter replacement","ASSUMPTION",140],
    ["paid per-job range preserve frequency","Dental offices paid $90 for filter replacement.","range",historic,60,"Dental offices","Filter replacement","EVIDENCE",1120],
    ["wrong-role held monthly price no bounds","Other sellers ask $90/month for supplies.","held",historic,60,"Dental offices","Filter replacement","UNKNOWN",1120],
    ["independent order count unchanged","Dental offices paid $90 a month.","range","80 orders per month",60,"Dental offices","Filter replacement","EVIDENCE",160],
    ["no cadence stays one per buyer","Dental offices paid $90 a month.","range","140 dental offices are listed",60,"Dental offices","Filter replacement","EVIDENCE",140],
    ["existing title monthly fallback","Dental offices paid $90 for filters.","range",historic,60,"Dental offices","Monthly filters","EVIDENCE",140],
    ["no volume remains unknown","Dental offices paid $90 a month.","range","Many offices need filters",60,"Dental offices","Filter replacement","EVIDENCE",null]
  ];
  const result=[];
  for(const [name,priceText,lane,volumeText,window,payer,title,provenance,expected]of data){
    const counted=readVolume(volumeText,window,payer,null);
    const figures=readMoneyFigures(priceText,"USD");
    const val=figures.length?figures[figures.length-1].cents/100:null;
    const price={value:lane==="raw"?val:null,high:lane==="held"?null:val,provenance,measures:measure({direction:lane==="held"?"ASKING_PRICE":"BUYER_PAYS"},null,priceText,title,"USD")};
    const read=decision(readMoneyFigures,k=>k==="price"&&lane==="raw"?{value:priceText}:null,{title},price,counted).volumeRead;
    const actual=read?.deals??null;
    result.push({name,priceText,lane,volumeText,window,payer,title,price,figures,counted,actual,expected,pass:actual===expected});
  }
  const trial=readTrialVolume("9000 forecast clicks",30,"clicks");
  const p={measures:"PER_PERIOD",value:null,high:90,provenance:"EVIDENCE"};
  const trialRead=decision(readMoneyFigures,()=>null,{title:"Filter replacement"},p,trial).volumeRead;
  result.push({name:"native trial count retained",trial,actual:trialRead?.deals??null,expected:trial?.deals??null,pass:!!trial&&trialRead?.deals===trial.deals});
  return {classification:"Controlled exact source slices with manual type-only erasure in hosted JS: genuine native volume parser and priceMeasure/readMoneyFigures plus actual model volume-cap block; card admission and resolved provenance controlled from prior G2-113/114, not whole modelOpportunity/DB or actual market receipt",passed:result.filter(x=>x.pass).length,total:result.length,result}
}
const [scenario,volume,figures]=process.argv.slice(2);if(!scenario||!volume||!figures)throw Error('Pass exact goalScenario.ts, volume.ts, figures.ts');const [s,v,f]=[scenario,volume,figures].map(p=>fs.readFileSync(p,'utf8'));const blob=t=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(t)+'\0'+t).digest('hex');console.log(JSON.stringify({...replay(s,v,f),source:blob(s),volumeSource:blob(v),figuresSource:blob(f)},null,2));
