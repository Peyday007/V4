/** Native Node controlled slice replay of exact model and scope functions.
 * No private records or app/DB, and no observed cash. Both inputs are the
 * same range-corrected values; only the wording delta is compared.
 */
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [figures,before,after]=process.argv.slice(2);
if(!figures||!before||!after) throw new Error('usage: node wording-replay.mjs figures.ts before/goalScenario.ts after/goalScenario.ts');
const {readSettlementDays}=await import(pathToFileURL(resolve(figures)).href);
const blob = b => createHash('sha1').update('blob '+Buffer.byteLength(b)+'\0').update(b).digest('hex');
const sources={before:readFileSync(before,'utf8'),after:readFileSync(after,'utf8')};
function api(source) {
 const fn=n=>{let m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(source); if(!m)throw Error(n);const j=source.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return source.slice(m.index,j+3).replace(/^export /,'')};
 const a=source.indexOf("  const ttc = fact('timeToFirstCash');"),b=source.indexOf("  const costFact = fact('directCosts');",a);
 if(a<0||b<a)throw Error('ttc');
 const body=source.slice(a,b);
 const snippet=['known','unknown','kindToProvenance','inferOr','sellingDays','evidenceCount','arrangementOutOfScope'].map(fn).join('\n')+
   '\nfunction fixture(row,readSettlementDays){const fact=()=>row;const knowledge=null,opportunity={},now=new Date();\n'+body+'return daysToCash;\n}';
 return Function(stripTypeScriptTypes(snippet)+'\nreturn {fixture,sellingDays,evidenceCount,arrangementOutOfScope};')();
}
const cases=[
 ['en-dash interval, EVIDENCE, inside', 'Payouts arrive in 7–14 days.', 'EVIDENCE', 10],
 ['same interval, exact bound deadline', 'Payouts arrive in 7–14 days.', 'EVIDENCE', 14],
 ['same interval, late deadline', 'Payouts arrive in 7–14 days.', 'EVIDENCE', 20],
 ['zero-lower interval inside', 'Payouts arrive in 0–7 days.', 'EVIDENCE', 3],
 ['person proposal, inside', 'Payouts arrive in 7–14 days.', 'PERSON', 10],
 ['Brain proposal, inside', 'Payouts arrive in 7–14 days.', 'RECOMMENDATION', 10],
 ['held contradictory ranges', 'Payouts arrive in 7–14 days or 21–28 days.', 'EVIDENCE', 10],
 ['prior invoice hold', 'Dispatch fees are invoiced weekly.', 'EVIDENCE', 7],
 ['prior historical Lugg', 'Lugg pays out at the end of every workday, plus tips.', 'EVIDENCE', 7],
 ['prior historical Lead Smart', 'Lead Smart pays monthly, around the 10th, for the previous month.', 'EVIDENCE', 30],
 ['prior customer checkout', 'Customer invoices are paid at checkout.', 'EVIDENCE', 1],
];
function run(source){
 const one=api(source);
 return cases.map(([name,text,kind,objectiveDays])=>{
  const model=one.fixture({id:'controlled-card',kind,claimId:'controlled-source',value:text},readSettlementDays);
  const deadline=one.sellingDays(model,objectiveDays);
  const unknownOther={value:null,provenance:'UNKNOWN'};
  const evidence=one.evidenceCount({price:unknownOther,close:unknownOther,daysToCash:model,directCost:unknownOther,capital:unknownOther,hours:unknownOther});
  const arr={need:{from:'OPENING',ref:'opening'}}, terms=new Map([['opening',{title:'controlled route',days:readSettlementDays(text),capital:null}]]);
  const exclusion=one.arrangementOutOfScope(null,arr,terms,objectiveDays,null);
  const noteOkay=model.value===null?model.provenance==='UNKNOWN'&&/nobody has established/.test(model.note):model.note.includes('stated timing used for planning (adverse endpoint for bounded intervals)')&&model.note.includes('not an observed receipt date');
  const scopeOkay=exclusion===null||exclusion.includes('modeled timing')&&exclusion.includes('receipt within the')&&exclusion.includes('is not established')&&!/\btakes\b/.test(exclusion);
  return {name,text,kind,objectiveDays,model,deadline,evidence,exclusion,noteOkay,scopeOkay,pass:noteOkay&&scopeOkay};
 });
}
const b=run(sources.before),a=run(sources.after);
function omitNote(m){const {note,...rest}=m;return rest}
const semanticChecks=a.map((r,i)=>{
 const old=b[i];return {name:r.name,pass:JSON.stringify({model:omitNote(r.model),deadline:r.deadline,evidence:r.evidence,held:!!r.exclusion})===JSON.stringify({model:omitNote(old.model),deadline:old.deadline,evidence:old.evidence,held:!!old.exclusion})};
});
const receipt={classification:'controlled exact model/scope source-slice, no market proof, compare wording only',node:process.version,figuresBlob:blob(readFileSync(figures,'utf8')),goalScenarioBlobs:Object.fromEntries(Object.entries(sources).map(([k,v])=>[k,blob(v)])),before:{pass:b.filter(r=>r.pass).length,total:b.length,rows:b},after:{pass:a.filter(r=>r.pass).length,total:a.length,rows:a},semanticParity:{pass:semanticChecks.filter(r=>r.pass).length,total:semanticChecks.length,checks:semanticChecks}};
console.log(JSON.stringify(receipt,null,2));if(receipt.after.pass!==a.length||receipt.semanticParity.pass!==a.length)process.exitCode=1;
