import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [knowledgePath,figuresPath]=process.argv.slice(2);
if(!knowledgePath||!figuresPath)throw Error('usage: node challenge.mjs knowledge.ts figures.ts');
const source=readFileSync(knowledgePath,'utf8');
const figures=await import(pathToFileURL(resolve(figuresPath)).href);
const {readSettlementDays,readSettlementBounds,readDays}=figures;
const fn=n=>{let m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(source);if(!m)throw Error(n);const j=source.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return source.slice(m.index,j+3).replace(/^export /,'')};
const begin=source.indexOf('export const CASH_QUANTITIES = {'),end=source.indexOf('} as const;',begin);
if(begin<0||end<begin) throw Error('quantities');
const constants=source.slice(begin,end+'} as const;'.length).replace(/^export /,'');
const cache=source.match(/^const factObservationCache = .*$/m)?.[0];
const snippet=[constants,cache,fn('readDayRange'),fn('lineageOf'),fn('factObservations')].join('\n');
const {factObservations}=Function('readSettlementDays','readSettlementBounds',stripTypeScriptTypes(snippet)+'\nreturn {factObservations}') (readSettlementDays,readSettlementBounds);
const P=v=>({kind:'POINT',value:v}),R=(low,high)=>({kind:'RANGE',low,high});
const cases=[
['fixed calendar point','Buyer payments arrive in 14 calendar days.',P(14)],
['fixed calendar week','Settlement takes 2 calendar weeks.',P(14)],
['lower zero','Payouts arrive in 0–7 calendar days.',R(0,7)],
['explicit week interval','Payouts arrive between 1 and 3 weeks.',R(7,21)],
['unit repeated','Cash arrives in 7 days to 14 days.',R(7,14)],
['checkout anchored range','Cash arrives in 7–14 days after the checkout.',R(7,14)],
['bounded calendar upper','Funds available within 2 weeks.',R(0,14)],
['within contact seller account','Funds clear into the seller’s account within 10 days of first contact.',R(0,10)],
['bounded upper point','Payouts arrive within 7 days.',R(0,7)],
['literal zero','0 days.',P(0)],
['zero buyer invoice checkout','Customer invoices paid at checkout.',P(0)],
['zero funds immediate','Funds available same day.',P(0)],
['zero payout immediate','Same-day payouts.',P(0)],
['zero sale anchored','Cash on the day of sale.',P(0)],
['days capped','Payouts arrive in 521 weeks.',P(3647)],
['converted calendar weeks over cap','Payouts arrive in 522 weeks.',null],
['delivery-relative','Payouts arrive 7–14 days after delivery.',null],
['work-week clock','Payouts arrive within 2 work weeks.',null],
['working day','Payouts arrive within 7 working days.',null],
['explicit business day range','Payouts arrive in 7–14 business days.',null],
['conditional','Payouts may arrive in 7 days.',null],
['held condition','Payouts arrive in 7 days unless held.',null],
['no lower-only','Payouts arrive no earlier than 7 days.',null],
['clearing additional','Payouts arrive within 7 days plus clearing.',null],
['denial','Not all payouts arrive in 7 days.',null],
['estimate','Payouts arrive in about 7 days.',null],
['eligible subset','Payouts arrive 7 days for approved accounts.',null],
['invoice clock','Payment arrives 7 days from invoice issue.',null],
['due only','Customer payments are due in 7 days.',null],
['supplier obligation','Supplier payments arrive in 7 days.',null],
['refund','Chargeback refunds arrive in 7 days.',null],
['reserve','Refund reserve releases cash in 14 days.',null],
['mixed multiple stages','Processing takes 1 day; payout in 7 days.',null],
['wrong first-contact role','Payouts arrive in 7–14 days after first contact.',null],
['reversed range','Payouts arrive in 14–7 days.',null],
['mixed calendar range','Payouts arrive in 3 days–2 weeks.',null],
['fraction range','Payouts arrive in 1.5–4 days.',null],
['open ended','Payouts arrive in 7–14+ days.',null],
['numeric seven-day cadence','Payouts every 7 days.',null],
['numeric each-day cadence','Payouts each 7 days.',null],
['numeric arrival cadence','Payouts arrive every 7 days.',null],
['numeric cadence range','Payouts arrive every 7–14 days.',null],
['literal malformed interval','Payouts arrive in 7 days–.',null],
['ambiguous alternative','Payouts arrive in 7 or 14 days.',null],
['explicit seller funds','Incoming payout settles in 3 days.',P(3)],
];
const sourceMeta={sourceUrl:'https://example.test/terms/',sourcePublisher:'controlled publisher',sourceDate:'2026-12-30',validUntil:'2027-01-15',measurementMethod:'published terms',invalidatedBy:'terms change',invalidationMetAt:'2026-12-30T02:00:00Z',invalidationNote:'controlled withdrawal'};
const rows=cases.map(([label,text,expected],i)=>{
  const id='opening',claim='claim',factId='fact-'+i;
  const k={facts:[{id:factId,opportunityId:id,field:'timeToFirstCash',value:text,kind:'EVIDENCE',claimId:claim,createdAt:'2026-12-30T00:00:00.000Z'}],opportunities:new Map([[id,{id,title:'Desk fixture',duplicateOfId:null}]]),sources:new Map([[claim,sourceMeta]])};
  const emitted=factObservations(k,'daysToCash');
  const obs=emitted[0]?.obs??null;
  const actual=obs?.value??null;
  const actualDirect=readSettlementDays(text);
  const expectDirect=expected===null?null:expected.kind==='POINT'?expected.value:expected.high;
  const valuePass=JSON.stringify(actual)===JSON.stringify(expected);
  const directPass=actualDirect===expectDirect;
  const lineagePass=!obs||(obs.source.kind==='CLAIM'&&obs.source.ref===claim&&obs.source.note===sourceMeta.sourcePublisher&&obs.lineage[0]==='url:example.test/terms'&&obs.observedAt==='2026-12-30T00:00:00.000Z'&&obs.validUntil===sourceMeta.validUntil&&obs.method===sourceMeta.measurementMethod&&obs.invalidation.condition===sourceMeta.invalidatedBy&&obs.invalidation.metAt===sourceMeta.invalidationMetAt&&obs.invalidation.note===sourceMeta.invalidationNote);
  return {label,text,expected,actual,expectDirect,actualDirect,valuePass,directPass,lineagePass,pass:valuePass&&directPass&&lineagePass};
});
const blob=p=>{let b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
const generic=[['seven business days',readDays('7 business days'),7],['two months',readDays('2 months'),60],['zero general unknown',readDays('0 days'),null]].map(([label,actual,expected])=>({label,actual,expected,pass:actual===expected}));
console.log(JSON.stringify({classification:'CONTROLLED exact native source slices; no real transaction, claim or market evidence. Invalidated source provenance test validates transport only, not admissibility by downstream reconstruction.',runtime:process.version,knowledgeBlob:blob(knowledgePath),figuresBlob:blob(figuresPath),knowledgePass:rows.filter(r=>r.valuePass).length,directPass:rows.filter(r=>r.directPass).length,provenancePass:rows.filter(r=>r.lineagePass).length,pass:rows.filter(r=>r.pass).length,total:rows.length,genericPass:generic.filter(r=>r.pass).length,genericTotal:generic.length,generic,rows},null,2));
if(rows.some(r=>!r.pass)||generic.some(r=>!r.pass))process.exitCode=1;
