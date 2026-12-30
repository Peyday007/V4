'use strict';
const fs=require('node:fs');
function replay(s,f){
const fn=(src,name)=>{let m=new RegExp('^(?:export )?function '+name+'\\(','m').exec(src);if(!m)throw Error('missing '+name);return src.slice(m.index,src.indexOf('\n}\n',m.index)+3).replace(/^export /,'')};
const sig=(src,name,args)=>fn(src,name).replace(new RegExp('^function '+name+'\\([\\s\\S]*?\\{(?=\\n)'),'function '+name+'('+args+') {');
const con=(src,name)=>{const m=new RegExp('^const '+name+' = .*;$','m').exec(src);if(!m)throw Error('missing '+name);return m[0]};
let figures=f.slice(0,f.indexOf('\n}\n',f.indexOf('export function readMoneyFigures'))+3).replace(/^export interface MoneyFigure \{[\s\S]*?^\}/m,'').replace('const SYMBOLS: Record<string, string[]> =','const SYMBOLS =').replace('function escape(value: string): string {','function escape(value) {').replace('function amountOf(raw: string): number | null {','function amountOf(raw) {').replace('export function readMoneyFigures(text: string, currency: string): MoneyFigure[] {','function readMoneyFigures(text, currency) {').replace('const found: MoneyFigure[] =','const found =').replace('new Set<number>()','new Set()').replace('cleaned[last]!','cleaned[last]');
figures+='\n'+['EXAMPLE_BASE','ONE_TIME_COST','PER_DEAL_COST'].map(n=>con(f,n)).join('\n')+'\n'+sig(f,'withoutExampleBases','text')+'\n'+sig(f,'isOneTimeCost','text')+'\n'+sig(f,'perDealCostFigures','text,currency');
let native=['kindToProvenance','known','unknown','ownMechanismCapital','statesNoCost'].map((n,i)=>sig(s,n,['fact','value,provenance,source,note','low,high,note','inferred,top','text'][i])).join('\n');
if(s.includes('export function statesZeroDirectCost'))native+='\n'+sig(s,'statesZeroDirectCost','text,currency').replaceAll('figures[0]!','figures[0]');
const read=(a,b)=>{const i=s.indexOf(a,s.indexOf('export async function modelOpportunity'));const j=s.indexOf(b,i);if(i<0||j<0)throw Error(a);return s.slice(i,j)};
const capital=read("  const exposure = fact('exposure');","  const hoursFact = fact('hours');").replace('let capital: ModelInput =','let capital =');
const cost=read("  const costFact = fact('directCosts');","  const agreements =");
native+='\n'+sig(s,'shareWithin','x,limit,slack=0.01')+'\n'+sig(s,'evidenceCount','one');
const api=new Function(figures+'\n'+native+'\nfunction inferOr(knowledge, quantity, opportunity, now, fallback){return knowledge?.[quantity]??fallback;}\nfunction model(opportunity,facts,supplierFloor,knowledge){const fact=k=>facts[k]??null, top=590,currency="USD",now=new Date("2026-12-30T17:00:00Z"),ref={kind:"CARD_FACT",ref:"controlled"};'+capital+cost+'\nconst missing=unknown(0,1,"controlled missing");return {directCost,capital,fit:[0,100,590].map(n=>shareWithin(capital,n)),sourceCount:evidenceCount({price:missing,close:missing,daysToCash:missing,directCost,capital,hours:missing}),participation:costFact?statesNoCost(costFact.value):false};}\nreturn model;')();
const ev=(value,kind='EVIDENCE')=>({value,kind,claimId:'historical/controlled',id:'controlled'});
const historic='Lugg charges fleets no lead fees and no bidding; jobs are first come, first served.';
const fields=(cost,capital,exposure,kind='EVIDENCE')=>({...cost===null?{}:{directCosts:ev(cost,kind)},...capital===null?{}:{requiredCapital:ev(capital)},...exposure===null?{}:{exposure:ev(exposure)}});
const c=[
['actual historical Lugg literal',historic,null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['controlled $0 lead fee','$0 lead fees',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['free join','free to join',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['no upfront payment is not operating cost','no upfront payment',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['partial zero direct statement','No direct costs except fuel.',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['unknown other currency','Total direct costs are €0',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['genuine bare zero','$0',null,null,null,0,0,'EVIDENCE',null,'UNKNOWN'],
['explicit total direct zero','All direct costs are zero.',null,null,null,0,0,'EVIDENCE',null,'UNKNOWN'],
['explicit total numeric cost zero','Total direct costs: $0.',null,null,null,0,0,'EVIDENCE',null,'UNKNOWN'],
['explicit total zero per deal','$0 total direct costs per deal',null,null,null,0,0,'EVIDENCE',null,'UNKNOWN'],
['direct zero is no capital proof','No direct costs.',null,null,null,0,0,'EVIDENCE',null,'UNKNOWN'],
['explicit independent zero cash',historic,'$0 goes out before the customer pays',null,null,0,null,'UNKNOWN',0,'EVIDENCE'],
['explicit independent positive cash',historic,'$100 goes out before the customer pays',null,null,0,null,'UNKNOWN',100,'EVIDENCE'],
['raw exposure preserved',historic,null,'$100',10000,0,null,'UNKNOWN',100,'EVIDENCE'],
['positive direct costs','$150',null,null,null,0,150,'EVIDENCE',null,'UNKNOWN'],
['zero setup fee','$0 one-time setup fee',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['explicit total operating zero','$0 total direct operating costs per deal',null,null,null,0,0,'EVIDENCE',null,'UNKNOWN'],
['explicit per-deal total zero','Direct costs are $0 per deal',null,null,null,0,0,'EVIDENCE',null,'UNKNOWN'],
['disclosed is not zero','No direct costs are disclosed',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['zero fee with per-mile obligation','$0 lead fee plus $2 per mile',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['explicit zero total plus per-mile','Total direct costs are $0; fuel $2 per mile',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['one-time setup cost','$1500 one-time setup cost',null,null,null,0,null,'UNKNOWN',1500,'EVIDENCE'],
['supplier floor over zero','No direct costs.',null,null,null,400,400,'ASSUMPTION',null,'UNKNOWN'],
['unknown registration','Registration requires a company name and address.',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['paid tier beside free','A free Limited Access registration; paid tiers cost $108 a year.',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN'],
['word-only recommendation','No direct costs.',null,null,null,0,null,'UNKNOWN',null,'UNKNOWN','RECOMMENDATION'],
['bare zero recommendation','$0',null,null,null,0,0,'ASSUMPTION',null,'UNKNOWN','RECOMMENDATION'],
['inferred own capital retained',historic,null,null,null,0,null,'UNKNOWN',null,'ASSUMPTION','EVIDENCE',{capitalShare:{value:null,low:45,high:180,provenance:'ASSUMPTION',inferred:{tier:'OPENING'}}}],
['foreign inference stays unknown',historic,null,null,null,0,null,'UNKNOWN',null,'UNKNOWN','EVIDENCE',{capitalShare:{value:null,low:45,high:180,provenance:'ASSUMPTION',inferred:{tier:'MECHANISM'}}}]
];
return c.map(([name,cost,cap,exp,raw,floor,dv,dp,cv,cp,kind,knowledge])=>{let out=api({peakFundingCents:raw},fields(cost,cap,exp,kind),floor||null,knowledge??null);const actual=[out.directCost.value,out.directCost.provenance,out.capital.value,out.capital.provenance];const expected=[dv,dp,cv,cp];return {name,actual,expected,pass:JSON.stringify(actual)===JSON.stringify(expected),participation:out.participation,capitalBounds:[out.capital.low,out.capital.high],fit:out.fit,supportedCostFundingCount:out.sourceCount};});
}
if(require.main===module){const [source,figures]=process.argv.slice(2);const result=replay(fs.readFileSync(source,'utf8'),fs.readFileSync(figures,'utf8')); console.log(JSON.stringify(result,null,2)); if(result.some(x=>!x.pass))process.exitCode=1;}
module.exports={replay};
