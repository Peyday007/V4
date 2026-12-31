import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
import assert from 'node:assert/strict';
// Controlled source-projection test. The actual producer planSteps and its
// consuming late-cash predicate execute unmodified other than TS stripping.
// No providers, ledger records, prospect actions or market evidence.
const path=process.argv[2], source=readFileSync(path,'utf8');
const fn=n=>{const m=new RegExp('^(?:export )?(?:async )?function '+n+'\\(','m').exec(source);assert(m,n);return source.slice(m.index,source.indexOf('\n}\n',m.index)+3).replace(/^export /,'');};
const part=(a,b)=>{const i=source.indexOf(a),j=source.indexOf(b,i);assert(i>=0&&j>i,a);return source.slice(i,j);};
const decl=n=>{const m=source.match(new RegExp('^const '+n+' = .*$', 'm'));assert(m,n);return m[0];};
const code=[
  decl('pctOf'),decl('replyPctOf'),decl('SENDS'),decl('spanText'),
  part('const CHANGE_STAGE:', 'type Span ='),
  ...['openingOfMember','resolveMember','membersOf','changeOpenings','changeBelongs','movesOfChanges','replyKill','namedMembers','inDayOrder','distinguishTransactionLabels','missingTransactionStages','collectsOutsideWindow','planSteps'].map(fn),
  ...(source.includes('function missingScopedTransactionStages(')?['missingScopedTransactionStages','transactionScopes','transactionStageGaps'].map(fn):[])
].join('\n');
const fail=()=>{throw Error('unexpected unrelated dependency');};
let effects=0;
// Interfaces only; selected fixture uses no arrangement, changes, or whole
// known member chains. All actual scoped schedule decisions are native code.
const deps={COLLECTION_COST:'controlled fixture: collection cost note',stepExecutor:({operation})=>({operation}),internalKeyIn:s=>/^cop_/.test(s),stepLabelKey:s=>s.toLowerCase(),titleOfChange:fail,spokenScope:fail,openingSteps:fail,arrangementSteps:fail,ownerOf:fail,killFor:fail,changeOperation:fail};
const {planSteps,collectsOutsideWindow}=Function(...Object.keys(deps),stripTypeScriptTypes(code,{mode:'transform'})+'\nreturn {planSteps,collectsOutsideWindow}')(...Object.values(deps));
const row=(low,high,standing='proven')=>({span:{low,high},standing});
const fixtures=[
  {name:'known late clock does not prove unknown member late',clocks:{A:row(15,20)},remaining:10,cut:false,stage:'NO_MODEL_DAYS',basis:'ASSUMPTION',start:null,limit:null,partial:true},
  {name:'known early clock does not prove unknown member fits',clocks:{A:row(2,4)},remaining:10,cut:false,stage:'NO_MODEL_DAYS',basis:'ASSUMPTION',start:null,limit:null,partial:true},
  {name:'partial estimated late clock remains unresolved',clocks:{B:row(14,18,'estimated')},remaining:10,cut:false,stage:'NO_MODEL_DAYS',basis:'ASSUMPTION',start:null,limit:null,partial:true},
  {name:'partial known clock no deadline remains unresolved',clocks:{A:row(2,4)},remaining:null,cut:false,stage:'NO_MODEL_DAYS',basis:'ASSUMPTION',start:null,limit:null,partial:true},
  {name:'all proven members after deadline still excluded',clocks:{A:row(15,20),B:row(16,23)},remaining:10,cut:true,stage:'AFTER_DEADLINE',basis:'EVIDENCE',start:null,limit:false,partial:false},
  {name:'all proven timely members remain scheduled',clocks:{A:row(2,4),B:row(4,6)},remaining:10,cut:false,stage:null,basis:'EVIDENCE',start:{low:2,high:6},limit:true,partial:false},
  {name:'known mixed timing keeps candidate and reports limit',clocks:{A:row(2,4),B:row(15,17)},remaining:10,cut:false,stage:null,basis:'EVIDENCE',start:{low:2,high:17},limit:false,partial:false},
  {name:'complete modeled clock is not EVIDENCE',clocks:{A:row(2,4),B:row(4,6,'estimated')},remaining:10,cut:false,stage:null,basis:'ASSUMPTION',start:{low:2,high:6},limit:true,partial:false},
  {name:'fully missing clocks remain unknown',clocks:{},remaining:10,cut:false,stage:'NO_MODEL_DAYS',basis:'ASSUMPTION',start:null,limit:null,partial:false},
  {name:'exact deadline included',clocks:{A:row(10,10),B:row(10,10)},remaining:10,cut:false,stage:null,basis:'EVIDENCE',start:{low:10,high:10},limit:true,partial:false},
];
const results=[];
for(const f of fixtures){
 const steps=planSteps({adoption:{source:'RECONSTRUCTED',hypothetical:false,reason:'controlled diagnostic'},reconstruction:{best:{members:['Opening A','Opening B'],memberIds:['A','B'],changes:[]}},sales:[],nextTest:null,permissionsMissing:[],titles:new Map([['A','Opening A'],['B','Opening B']]),cashDays:new Map(Object.entries(f.clocks)),members:new Map(),daysLeft:f.remaining});
 const collect=steps.find(s=>s.stage?.stage==='COLLECT');
 const reason=collectsOutsideWindow(steps,f.remaining);
 const actual={cut:!!reason,stage:collect.stage.unscheduled??null,basis:collect.basis,start:collect.startDay,limit:collect.withinLimits??null,partial:collect.detail.includes('1 of 2 openings')};
 const expected={cut:f.cut,stage:f.stage,basis:f.basis,start:f.start,limit:f.limit,partial:f.partial};
 results.push({name:f.name,expected,actual,detail:collect.detail,when:collect.when,reason,pass:JSON.stringify(actual)===JSON.stringify(expected)});
}
const out={classification:'Controlled native planSteps reconstruction-fallback and late-cash consumer source slice; fixture opening IDs / timings only, no actual market evidence or permission',sourceBlob:createHash('sha1').update('blob '+Buffer.byteLength(source)+'\0').update(source).digest('hex'),total:results.length,passed:results.filter(x=>x.pass).length,results};console.log(JSON.stringify(out,null,2));if(out.passed!==out.total)process.exitCode=1;
