// Controlled native call boundaries. This is diagnostic, not a proposed gate.
import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
const [scenarioPath,planPath]=process.argv.slice(2);
const scenario=readFileSync(scenarioPath,'utf8'),plan=readFileSync(planPath,'utf8');
const fn=(s,n)=>{const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(s);if(!m)throw Error(n);const j=s.indexOf('\n}\n',m.index);return s.slice(m.index,j+3).replace(/^export /,'')};
const blob=p=>{let b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
let modelCalls=0;
const api=Function('namesABuyerPopulation','cachedCashKnowledge','estimatedFromArrangement',stripTypeScriptTypes("const ARRANGEMENT_ID_PREFIX='arr_';\n"+fn(scenario,'isArrangementId')+'\n'+['arrangementContribution','leadingArrangement','inGoalScope','arrangementModels','collectsOutsideWindow'].map(n=>fn(plan,n)).join('\n'))+'\nreturn {leadingArrangement,inGoalScope,arrangementModels,collectsOutsideWindow}')(v=>v==='Law firms',()=>null,()=>{modelCalls++;return {opportunity:{id:'arr_fixture'},daysToCash:{value:null,low:1,high:6,provenance:'ASSUMPTION'}};});
const arr={key:'fixture',demand:{name:'Law firms'},need:{from:'OPENING',ref:'controlled-opening'}}, arrs=[arr];
const reading={portfolio:null,candidateIds:[]};
const oldLead=api.leadingArrangement(api.inGoalScope(arrs,{arrangementsInScope:[]}),reading);
const naiveLead=api.leadingArrangement(api.inGoalScope(arrs,{arrangementsInScope:['fixture']}),reading);
const scopedConversion={daysToCash:{value:14,low:14,high:14,provenance:'ASSUMPTION'}};
const same=api.arrangementModels(arrs,[],{},new Date('2026-12-30T00:00Z'),new Map([['fixture',scopedConversion]])).get('fixture');
const fallback=api.arrangementModels(arrs,[],{},new Date('2026-12-30T00:00Z'),new Map()).get('fixture');
const refusedStart=plan.indexOf('const refusedLead = leadingArrangement(');
const refusedEnd=plan.indexOf('const refusedReadings =',refusedStart);
const refusedBlock=plan.slice(refusedStart,refusedEnd);
const rows=[
 {name:'current excluded opening has no lead',pass:oldLead===null,got:oldLead},
 {name:'naive scope allowance offers fallback lead with no candidate/portfolio',pass:naiveLead===arr,got:naiveLead},
 {name:'exact scoped conversion is reused',pass:same===scopedConversion,got:same},
 {name:'absent conversion invokes unscoped model conversion',pass:modelCalls===1,got:fallback},
 {name:'refused branch constructs plan steps without local deadline collection rejection',pass:refusedBlock.includes('planSteps(')&&!refusedBlock.includes('collectsOutsideWindow'),got:refusedBlock.includes('planSteps(')},
 {name:'existing generic deadline filter excludes explicit after-deadline collection only',pass:!!api.collectsOutsideWindow([{label:'Collect',stage:{stage:'COLLECT',unscheduled:'AFTER_DEADLINE'}}],10)&&api.collectsOutsideWindow([{label:'Collect',stage:{stage:'COLLECT'}}],10)===null}
];
console.log(JSON.stringify({classification:'Controlled native lead, reuse and collection filter diagnostic; no actual market qualification. Conversion body mocked solely to detect unscoped recomputation; no claim of actual constructed clock.',scenario:blob(scenarioPath),plan:blob(planPath),pass:rows.filter(x=>x.pass).length,total:rows.length,rows},null,2));
if(rows.some(x=>!x.pass))process.exitCode=1;
