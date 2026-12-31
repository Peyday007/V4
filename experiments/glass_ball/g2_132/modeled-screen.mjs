// Exact controlled native screen slice; no market/transaction evidence.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
const [candidate,baseline]=process.argv.slice(2);
const blob=p=>{const b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
function read(p) {
 const s=readFileSync(p,'utf8');
 const fn=n=>{const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(s);const j=s.indexOf('\n}\n',m.index);return s.slice(m.index,j+3).replace(/^export /,'')};
 const con=n=>s.match(new RegExp('^export const '+n+'[^\\n]+','m'))[0].replace('export ','');
 return Function(stripTypeScriptTypes([...['SCREEN_QUANTILE','TIER_PRICE_POSITION','EXPOSURE_WEIGHT'].map(con),...['shareWithin','middle','losesMoneyPerDeal','unfavourableHigh','conservative','sellingDays','screenArrangement'].map(fn)].join('\n'))+'\nreturn screenArrangement')();
}
const run=read(candidate),prior=read(baseline);
const range=(low,high,provenance='UNKNOWN',patch={})=>({value:null,low,high,provenance,source:null,note:'controlled modeled sweep',...patch});
const fix=(v,provenance='ASSUMPTION')=>({value:v,low:v,high:v,provenance,source:null,note:'controlled'});
const base={price:fix(2000),close:fix(0.5),respond:fix(1),daysToCash:fix(3),directCost:fix(100),hours:fix(1),volume:fix(1),repeatable:false,agreedValue:0,agreedDeals:0,commission:null};
const goal={remaining:4000,daysLeft:30,contactsPerDay:20,capital:2000,hours:40};
const cases=[
 ['historical Lugg no-lead-fee negative: projected UNKNOWN sweep',range(0,2000),{},'BOUNDED',{},1,true,false],
 ['assumed bounded',range(100,500,'ASSUMPTION'),{capital:500},'BOUNDED',{},1,true,false],
 ['partial',range(0,2000),{capital:500},'BOUNDED',{},0.25,false,false],
 ['unknown exposure full fit',range(0,500),{capital:500},'UNKNOWN',{},1,true,false],
 ['zero limit',range(100,500),{capital:0},'BOUNDED',{},0,false,true],
 ['missing bound',range(100,500),{capital:null},'BOUNDED',{},1,false,false],
 ['source-bound minimum only',range(1500,2000,'ASSUMPTION',{source:{kind:'CLAIM',ref:'fixture'},fundingMinimum:{amount:1500,field:'exposure',sourceKind:'CLAIM',sourceRef:'fixture'}}),{},'BOUNDED',{},1,true,false],
 ['exact evidence no permission',fix(1500,'EVIDENCE'),{capital:1500},'BOUNDED',{},1,true,false],
 ['modeled capital cut',range(20,50,'ASSUMPTION'),{capital:10},'BOUNDED',{},0,false,true],
 ['modeled hours cut',range(0,10),{hours:1},'SAFE',{hours:range(2,5)},1,false,true],
 ['modeled hours fit',range(0,10),{hours:40},'SAFE',{hours:range(2,5)},1,false,false],
 ['safe no permission',range(0,.01,'ASSUMPTION'),{capital:0},'SAFE',{},1,false,false],
 ['adverse economics',range(0,100),{},'BOUNDED',{directCost:fix(3000)},1,true,true],
 ['adverse timing',range(0,100),{daysLeft:1},'BOUNDED',{},1,true,true],
 ['cent tolerance',range(0,100.005,'ASSUMPTION'),{capital:100},'BOUNDED',{},1,true,false],
];
const rows=cases.map(([label,capital,terms,exposure,patch,fit,uses,misfit])=>{
 const one={...base,...patch,capital};const arr={value:{p10:2000,p50:2000,p90:2000,tier:'DIRECT'},stress:{exposure}};const input={...goal,...terms},a=run(one,arr,input),b=prior(one,arr,input);
 const checks={numerical:['value','upside','capitalFit','usesCapital','flag'].every(k=>Object.is(a[k],b[k])),expected:a.capitalFit===fit&&a.usesCapital===uses&&Boolean(a.misfit)===misfit&&Boolean(a.misfit)===Boolean(b.misfit),scope:/ranking only; actual funding coverage and spending authorization are not established/.test(a.basis)&&!/worst case covered|\ballowed\b/.test(a.basis),capital:input.capital==null?/no stated capital limit/.test(a.basis):/modeled up-front funding fit/.test(a.basis)&&/stated limit/.test(a.basis),hours:/modeled owner hours/.test(a.basis),cut:a.capitalFit>0||input.capital==null||/modeled up-front funding/.test(a.misfit??''),hourCut:label!=='modeled hours cut'||/modeled owner hours/.test(a.misfit??'')};
 return {label,prior:b,actual:a,checks,pass:Object.values(checks).every(Boolean)};
});
console.log(JSON.stringify({classification:'CONTROLLED_NATIVE_SCREEN_PROJECTION_NOT_REAL_OUTCOME',candidateBlob:blob(candidate),precedingBlob:blob(baseline),passed:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));
if(rows.some(r=>!r.pass))process.exitCode=1;
