import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
import assert from 'node:assert/strict';
// Actual native planSteps, missingTransactionStages, openingSteps and
// fulfilmentStep; controlled fixture cards only; capability execution stub.
const [planPath,chainPath]=process.argv.slice(2);
const source=readFileSync(planPath,'utf8'), chain=readFileSync(chainPath,'utf8');
const fn=(s,n)=>{const m=new RegExp('^(?:export )?(?:async )?function '+n+'\\(','m').exec(s);assert(m,n);return s.slice(m.index,s.indexOf('\n}\n',m.index)+3).replace(/^export /,'');};
const part=(s,a,b)=>{const i=s.indexOf(a),j=s.indexOf(b,i);assert(i>=0&&j>i,a);return s.slice(i,j);};
const decl=(s,n)=>{const m=s.match(new RegExp('^(?:export )?const '+n+' = .*$', 'm'));assert(m,n);return m[0].replace(/^export /,'');};
const chaincode=[...['money','range','dayText','COLLECTION_COST'].map(n=>decl(chain,n)),...['fulfilmentStep','openingSteps'].map(n=>fn(chain,n))].join('\n');
const code=[
 ...['pctOf','replyPctOf','SENDS','spanText'].map(n=>decl(source,n)),
 part(source,'const CHANGE_STAGE:', 'type Span ='),
 ...['openingOfMember','resolveMember','membersOf','changeOpenings','changeBelongs','movesOfChanges','replyKill','namedMembers','inDayOrder','distinguishTransactionLabels','missingTransactionStages','collectsOutsideWindow','saleStep','planSteps'].map(n=>fn(source,n)),
 ...(source.includes('function missingScopedTransactionStages(')?['missingScopedTransactionStages','transactionScopes','transactionStageGaps'].map(n=>fn(source,n)):[])
].join('\n');
const fail=()=>{throw Error('unexpected unrelated dependency');};
const deps={stepExecutor:({operation})=>({operation}),internalKeyIn:s=>/^cop_/.test(s),stepLabelKey:s=>s.toLowerCase(),titleOfChange:fail,spokenScope:fail,arrangementSteps:fail,ownerOf:fail,killFor:fail,changeOperation:fail};
const {planSteps,missingTransactionStages}=Function(...Object.keys(deps),stripTypeScriptTypes(chaincode+'\n'+code,{mode:'transform'})+'\nreturn {planSteps,missingTransactionStages}')(...Object.values(deps));
const member=id=>({id,title:'Opening '+id,fulfils:{by:'BRAIN',capability:'controlled'},price:100,directCost:null,reachCost:null,cash:{span:{low:2,high:3},standing:'proven'},evidence:{offer:[],deliver:[],collect:[]}});
const sale=id=>({opportunityId:id,title:'Opening '+id,potentialReach:null,test:{link:'CONVERSION',test:'controlled offer '+id,by:'BRAIN',blocker:null}});
const fixtures=[
 {name:'complete B cannot mask A without delivery and collection',sales:['B','A'],known:['B'],gaps:['deliver','collect payment'],warn:['A'],scoped:['A','B']},
 {name:'same outcome independent of sale order',sales:['A','B'],known:['B'],gaps:['deliver','collect payment'],warn:['A'],scoped:['A','B']},
 {name:'single incomplete sale reports both stages',sales:['A'],known:[],gaps:['deliver','collect payment'],warn:['A'],scoped:['A']},
 {name:'both complete chains preserved',sales:['A','B'],known:['A','B'],gaps:[],warn:[],scoped:['A','B']},
 {name:'single complete preserved',sales:['B'],known:['B'],gaps:[],warn:[],scoped:['B']},
];
const rs=[];
for(const f of fixtures){
 const steps=planSteps({adoption:{source:'BASELINE',hypothetical:false,reason:'controlled diagnostic'},reconstruction:null,sales:f.sales.map(sale),nextTest:null,permissionsMissing:[],members:new Map(f.known.map(id=>[id,member(id)])),daysLeft:10});
 const sells=steps.filter(s=>s.stage?.stage==='OFFER');
 const actual={gaps:missingTransactionStages(steps),warn:sells.filter(s=>s.detail.includes('Not yet a whole transaction')).map(s=>s.label.slice(-2,-1)).sort(),scoped:sells.flatMap(s=>s.openings??[]).sort()};
 const expected={gaps:f.gaps,warn:f.warn,scoped:f.scoped};
 rs.push({name:f.name,actual,expected,steps:sells.map(s=>({label:s.label,detail:s.detail,openings:s.openings??null})),pass:JSON.stringify(actual)===JSON.stringify(expected)});
}
const step=(stage,opening,operation)=>({stage:{stage,costSource:'NONE_HELD'},openings:[opening],executor:{operation}});
const aoffer=step('OFFER','A','SEND_OFFER'), boffer=step('OFFER','B','SEND_OFFER'), adeliver=step('DELIVER','A','BRAIN_PRODUCES'), bdeliver=step('DELIVER','B','BRAIN_PRODUCES'), acollect=step('COLLECT','A','COLLECT_PAYMENT'), bcollect=step('COLLECT','B','COLLECT_PAYMENT');
const arrangement=(stage,key,operation)=>({arrangement:{stage,key,costSource:'NONE_HELD'},executor:{operation}});
const completeArr=[arrangement('OFFER','R','SEND_OFFER'),arrangement('DELIVER','R','BRAIN_PRODUCES'),arrangement('COLLECT','R','COLLECT_PAYMENT')];
for(const [name,steps,expected] of [
 ['cross-opening deliver and collect do not complete A', [aoffer,bdeliver,bcollect], ['deliver','collect payment']],
 ['cross-opening collection does not complete A', [aoffer,adeliver,bcollect], ['collect payment']],
 ['cross-opening delivery does not complete A', [aoffer,bdeliver,acollect], ['deliver']],
 ['two complete scopes', [aoffer,adeliver,acollect,boffer,bdeliver,bcollect], []],
 ['arrangement cannot complete unrelated card sale',[aoffer,...completeArr],['deliver','collect payment']],
 ['complete arrangement retained', [...completeArr], []],
 ['separate arrangements cannot complete each other',[arrangement('OFFER','A','SEND_OFFER'),...completeArr],['deliver','collect payment']],
 ['setup on different scope cannot fabricate second missing transaction',[step('REACH','C','BUY_SENDING_CAPACITY'),aoffer,adeliver,acollect],[]],
 ['research-only no transaction',[step('RESEARCH','C','RESEARCH')],[]],
 ['legacy unscoped full transaction reporting preserved',[{executor:{operation:'SEND_OFFER'}},{executor:{operation:'BRAIN_PRODUCES'}},{executor:{operation:'COLLECT_PAYMENT'}}],[]],
]){
 const actual=missingTransactionStages(steps);rs.push({name,actual,expected,pass:JSON.stringify(actual)===JSON.stringify(expected)});
}
const hash=s=>createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
const out={classification:'Controlled exact native planSteps and openingSteps transaction scope with operation adapter; no marketed sale, actual outcome or accepted plan',blobs:{plan:hash(source),arrangement:hash(chain)},total:rs.length,passed:rs.filter(x=>x.pass).length,results:rs};console.log(JSON.stringify(out,null,2));if(out.passed!==out.total)process.exitCode=1;
