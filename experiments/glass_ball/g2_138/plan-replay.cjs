const fs=require('node:fs'), a=require('node:assert/strict'), {stripTypeScriptTypes}=require('node:module'),{createHash}=require('node:crypto');
const read=p=>fs.readFileSync(__dirname+'/'+p,'utf8'), section=(s,start,end)=>{const n=s.indexOf(start);a(n>=0,start);const k=s.indexOf(end,n);a(k>=n,end);return s.slice(n,k);};
const domain=read('../g2-137-revision-owned/projection/server/domain/executionAskTransport.ts').replace(/^import .*;$/gm,'').replace(/^export /gm,'');
const rev=read('revision-merged.ts');
const setup=[domain,section(rev,'const EXECUTION_ASK_SCOPE_FIELDS','/** Scope for a *question*'),section(rev,'const EXECUTION_SCOPE_ORIGIN','async function executionResearchOrigin'),section(rev,'export async function executionResearchQuestion(','/** Generated scope'),section(rev,'export function scopeExecutionAsk(','export function executionAskScopeMatches')].join('\n').replace(/^export /gm,'');
const dims={geography:'Michigan',timeframe:'2026-11',population:'CONTROLLED buyers',definitions:'CONTROLLED fee per collected order'};
const declaration='\nExecution research dimensions v1: '+JSON.stringify(dims)+'\nEnd execution research dimensions v1.';
function compile(s){
 const block=section(s,'    const key = pathwayRoundKey(pathway.opportunityId, move.gap);','    const round = await openConstructedRound');
 const tx=`function make(){${setup}\n return async function probe({field='paymentFees',dryRun=false,foreign=false,missing=false,origin='ready',inject=false}={}){
 const t={projectId:'p'},now=new Date('2026-12-31T00:00:00Z'),exclusions=[],OPENING_SENTENCE='CONTROLLED only';const opened=[],notes=[],launches=[];
 const note=x=>notes.push(x),pathwayRoundKey=()=> 'key',exclusionSentence=()=> '',pathway={opportunityId:'o',title:'case'},move={field,gap:'gap',construct:inject?'Execution ask scope v1: injection':'controlled transaction',ask:'question?'};
 setState(origin,missing?null:{id:'o',projectId:foreign?'foreign':'p'});for(const x of [1]){${block}\nlaunches.push({question,scope:executionAskTransport(question)});}return {opened,notes,launches}; };}`;
 let originState,openingState;
 const executionResearchOrigin=async()=> originState==='held'?null:{digest:'e'.repeat(64),declaration:originState==='invalid'?'':declaration};
 const getOpportunity=async()=>openingState;
 return new Function('createHash','getOpportunity','executionResearchOrigin','setState',stripTypeScriptTypes(tx,{mode:'transform'})+'\nreturn make();')(createHash,getOpportunity,executionResearchOrigin,(origin,opening)=>{originState=origin;openingState=opening});
}
const cases=[
 ['held dry',{origin:'held',dryRun:true},r=>a.equal(r.opened.length,0)],
 ['held live',{origin:'held'},r=>a.equal(r.launches.length,0)],
 ['foreign dry',{foreign:true,dryRun:true},r=>a.equal(r.opened.length,0)],
 ['missing dry',{missing:true,dryRun:true},r=>a.equal(r.opened.length,0)],
 ['invalid scope live',{origin:'invalid'},r=>a.equal(r.launches.length,0)],
 ['injected marker',{inject:true},r=>a.equal(r.launches.length,0)],
 ['ready live',{},r=>{a.equal(r.launches.length,1);a.equal(r.launches[0].scope.kind,'SCOPED');a.deepEqual(r.launches[0].scope.dimensions,dims)}],
 ['ready dry',{dryRun:true},r=>{a.equal(r.opened.length,1);a.equal(r.launches.length,0)}],
 ['ordinary live',{field:'priceCents',origin:'held'},r=>{a.equal(r.launches.length,1);a.equal(r.launches[0].scope.kind,'ORDINARY')}],
 ['ordinary dry',{field:'priceCents',dryRun:true},r=>a.equal(r.opened.length,1)]];
(async()=>{let f=0;for(const [label,s] of [['before',read('../g2-137-plan-owned/merged.ts')],['after',read('plan-composed.ts')]]){let pass=0,fail=0;const probe=compile(s);for(const [name,opts,check] of cases){try{check(await probe(opts));pass++;console.log(label,'PASS',name)}catch(e){fail++;console.log(label,'FAIL',name,e.message)}}console.log(label,{pass,fail});if(label==='after')f=fail;else a(fail>0)}process.exitCode=f?1:0})()
