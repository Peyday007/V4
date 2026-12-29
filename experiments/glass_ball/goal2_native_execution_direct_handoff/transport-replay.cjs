'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),{createHash}=require('node:crypto');
const L=require('./lineage-fixture.cjs');
const root=process.argv[2], native=process.argv[3];
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(p,ns,cs=[]){const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);return sf.statements.filter(x=>(ts.isFunctionDeclaration(x)&&ns.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>cs.includes(d.name.getText(sf))))).map(x=>x.getText(sf).replace(/^export /,'')).join('\n')}
const has=fs.existsSync(root+'/server/domain/executionAskTransport.ts');
const domain=has?read('server/domain/executionAskTransport.ts').replace(/^import .*;$/gm,'').replace(/^export /gm,''):'';
const compiler='server/services/russell/compiler.ts',model='server/services/planning/revisionModel.ts',split='server/services/research/splitting.ts';
const modelConsts=['EXECUTION_ASK_SCOPE_FIELDS','MATERIAL_ASK_SCOPE_FIELDS','EXECUTION_SCOPE_ORIGIN','EXECUTION_EVIDENCE_FIELDS','EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END'].filter(n=>read(model).includes('const '+n));
const code=[
domain,
extract(compiler,['compileMission','tidy','clamp','refuse','jurisdictionFor','sourceClassesFor','lowerFirst'],['MISSION_COMPILER_VERSION']),
extract(model,['scopeExecutionAsk','executionAskScopeSuffix','executionAskScopeMatches','executionScopeTerm','executionScopeHasTerm','executionRescopeTerms','differentExecutionAskScope','historicalNeedCandidates','executionResearchQuestionCurrent','executionResearchOrigin','executionAskWitnesses'],modelConsts),
extract(split,['shouldSplit','splitFragment','recordDecline'],['MAX_SPLIT_PARTS','CONJUNCTIONS']),
extract('server/services/research/startPacket.ts',['placePlan']),
extract('server/services/research/repair.ts',['buildRepairPlan','narrower','ecosystemsTried','terminologyFromEvidence','words','rungsForAttempt','rungAuthorized'],['LADDER','DEFAULT_LADDER','STOP','CLASSIFICATIONS','ECOSYSTEMS','MIN_RUNGS_PER_ATTEMPT','MAX_RUNGS_PER_ATTEMPT','UNREADABLE_LADDER','RUNG_SOURCE_CLASS']),
extract('server/services/research/assignment.ts',['viewFragment']),
extract('server/services/research/prompts.ts',['fragmentBrief']),
'return {compileMission,scopeExecutionAsk,executionAskScopeMatches,executionAskWitnesses,shouldSplit,splitFragment,placePlan,viewFragment,fragmentBrief,buildRepairPlan};'
].join('\n').replace(/\bimport\(/g,'readModule(');
const out=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(out.diagnostics.length,0);
const fields=['deliveryCapacity','paymentFees','executionFixedCosts','executionSuccess','executionDelivery','executionPayment','executionRefund'];
const dimensions={geography:'Michigan',timeframe:'2026-11-01 to 2026-11-30',population:'CONTROLLED exact buyer cohort',definitions:'CONTROLLED paid accepted orders? exact unit'};
const declaration=d=>'\nExecution research dimensions v1: '+JSON.stringify(d)+'\nEnd execution research dimensions v1.';
const q='CONTROLLED  exact question?  Preserve  two  spaces and\nnew line. '+ 'x'.repeat(2300)+declaration(dimensions);
const opening={id:'o',projectId:'p',title:'Controlled  opening',payer:'CONTROLLED buyer? buyer',currency:'USD'};
const nj=(step=q)=>({id:'need',projectId:'p',opportunityId:'o',requestKey:L.key('o','paymentFees'),candidateId:'need-candidate',state:'OPEN',nextStep:step});
const envelope={assignmentTemplate:'Question: {QUESTION}\nPlace: {JURISDICTION}',jurisdiction:'Michigan',geography:/^Michigan$/,forbiddenScope:/Ohio/,allowedSourceTypes:/public/ ,minIndependentSourcesFloor:1};
const profile={id:'CONTROLLED',multipleJurisdictions:'REFUSE',proposedSources:['public'],fragmentKey:'exact',lanes:[],excludedSources:[],completionCriteria:()=>['exact question'],expectedClaimTypes:[],failureConditions:[],objective:({question})=>question,launchOrdinal:1};
function api(opts={}){
 const lineage={needs:[opts.need??nj()],events:[],rounds:new Map([['need-candidate',L.round('need-candidate','orc')]])};
 L.prepare(lineage,opening);
 const loaded=L.reads(lineage);
 let authorityCalls=0;
 const deps={untaggedAccepted:()=>0,createHash,isSystemCommercialDiscoveryProject:async()=>false,envelopeIdFor:async()=> 'approved',getApprovalEnvelope:()=>envelope,profileFor:()=>profile,personsRequest:async()=>opts.asked??null,subjectContextFor:async()=>opts.subject??{},statesNamedIn:s=>['Michigan','Ohio'].filter(x=>s.includes(x)),properName:s=>s,describeSource:s=>s,fillAssignmentTemplate:(template,fills)=>template.replace(/\{([A-Z_]+)\}/g,(whole,name)=>fills[name]??whole),
 listFragments:async()=>[],coverProposal:async()=>({decisions:[],archiveMarker:'controlled'}),createFragments:async rows=>rows.map((x,i)=>({...x,id:'frag'+i,attempt:1,status:'PENDING'})),laneIds:xs=>xs.map(x=>x.id),describeLane:x=>x.description,
 readModule:async p=>p.endsWith('/research.ts')?{getFragment:async()=>opts.fragment??null}:p.endsWith('/cash/needs.ts')?{executionForecastEvidenceAuthority:async(n,f)=>{authorityCalls++;assert.equal(n.id,'need');assert.equal(f,'paymentFees');return {}}}:loaded(p)};
 const a=new Function(...Object.keys(deps),out.outputText)(...Object.values(deps));
 const statement=opts.statement??a.scopeExecutionAsk(q,opening,'paymentFees',lineage.needs[0]);lineage.captured.set('need-candidate',{id:'need-candidate',projectId:'p',statement});
 return {...a,statement,authorityCalls:()=>authorityCalls,compile:(s=statement,p='p')=>a.compileMission({candidate:{id:'need-candidate',projectId:p,title:'CONTROLLED',statement:s},project:{id:'p',slug:'test'},archive:{claimsConsidered:0,contradicting:[]}}), witness:()=>a.executionAskWitnesses('p',[{projectId:'p',opportunityId:'o',field:'paymentFees',needId:'need',orchestrationId:'orc',fragmentId:opts.fragmentId===undefined?'frag0':opts.fragmentId}])};
}
let pass=0,fail=0;async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message.slice(0,240))}}
(async()=>{
 const a=api();
 for(const field of fields)await test('exact original through compiler placement and prompt '+field,async()=>{const s=a.scopeExecutionAsk(q,opening,field,nj());const r=await a.compile(s);assert.equal(r.ok,true);const [f]=await a.placePlan({id:'orc',projectId:'p',layerId:'l'},r.mission.fragments);assert.equal(f.question,s);assert.equal(a.viewFragment(f).question,s);assert(a.fragmentBrief(f).includes(s));assert(r.mission.spec.assignment.includes(s));for(const k in dimensions)assert.equal(f[k],dimensions[k]);assert(a.executionAskScopeMatches(f.question,opening,field,nj()));assert(r.mission.spec.objective.includes(createHash('sha256').update(s).digest('hex')));assert(r.mission.spec.objective.length<=1800)});
 await test('same bounded prefix distinct tail -> distinct spec',async()=>{const s=a.statement;const t=s.replace('CONTROLLED buyer? buyer','CONTROLLED buyer? other');const r=await a.compile(s),n=await a.compile(t);assert.equal(r.ok&&n.ok,true);assert.notEqual(r.mission.spec.objective,n.mission.spec.objective)});
 for(const [label,s] of [['no explicit dimensions',a.scopeExecutionAsk('CONTROLLED question',opening,'paymentFees',nj('CONTROLLED question'))],['dimensions disagree with need',a.scopeExecutionAsk(q,opening,'paymentFees',nj(q.replace('2026-11-30','2026-12-30')))],['missing end',a.statement.replace('End execution ask scope v1.','')],['duplicate scope',a.statement+a.statement],['trailing scope text',a.statement+' appended quantity'],['bad JSON',a.statement.replace('{"opening":','{BAD:')],['over cap',a.statement+'x'.repeat(16000)],['unknown dimension',a.scopeExecutionAsk(q.replace(dimensions.timeframe,'unknown'),opening,'paymentFees',nj(q.replace(dimensions.timeframe,'unknown')))]])await test('refuse '+label,async()=>assert.equal((await a.compile(s)).ok,false));
 await test('conflicting person question',async()=>assert.equal((await api({asked:'Other question'}).compile()).ok,false));
 await test('foreign project',async()=>assert.equal((await a.compile(a.statement,'foreign')).ok,false));
 await test('conflicting subject geography',async()=>assert.equal((await api({subject:{jurisdiction:{value:'Ohio',from:'test'}}}).compile()).ok,false));
 await test('immutable question never auto-split',async()=>{let gate={reasons:[]};assert.equal(a.shouldSplit({question:a.statement,requiredEvidence:[]},gate),null);assert(gate.reasons.length)});
 await test('direct split refusal prior to rows',async()=>assert.rejects(()=>a.splitFragment({fragment:{question:a.statement},signal:{questions:['one?','two?']},startIndex:0}),/immutable execution question/));
 const repairInput=question=>({fragment:{question,geography:'Michigan',timeframe:'2026-11',minIndependentSources:1,repairPlan:{strategies:['FIND_PRIMARY_DATA','TRY_DIFFERENT_REPOSITORIES','CHANGE_TERMINOLOGY']}},gate:{failedConditions:[],coverage:[],reasons:[],acceptedClaims:0,independentSources:0},claims:[],history:[],remainingBudget:3,splitRequired:false});
 await test('repair refuses rewrite when only narrowing remains',()=>{const p=a.buildRepairPlan(repairInput(a.statement));assert.deepEqual(p.strategies,['MARK_UNRESOLVED']);assert.equal(p.narrowerQuestion,null)});
 await test('ordinary repair keeps existing narrowing',()=>{const p=a.buildRepairPlan(repairInput('What is the cost?'));assert(p.strategies.includes('NARROW_THE_CLAIM'));assert(p.narrowerQuestion)});
 await test('ordinary question still splits',()=>assert.equal(a.shouldSplit({question:'first? second?',requiredEvidence:[]},null).questions.length,2));
 const nativeTitle=fs.readFileSync(native,'utf8').match(/^  title\s+(.+)$/m)[1];await test('actual historical native title ordinary compiler control',async()=>{let r=await a.compile(nativeTitle);assert.equal(r.ok,true);assert.equal(r.mission.fragments[0].question,nativeTitle);assert.equal(r.mission.fragments[0].timeframe,null)});
 const frag={id:'frag0',projectId:'p',orchestrationId:'orc',question:a.statement,...dimensions};
 await test('exact source fragment witness',async()=>{const h=api({fragment:frag});assert((await h.witness())[0]);assert.equal(h.authorityCalls(),1)});
 for(const [label,fragment] of [['missing',null],['rewrite',{...frag,question:frag.question.replace('two  spaces','two spaces')}],['clipped',{...frag,question:frag.question.slice(0,1800)}],['wrong project',{...frag,projectId:'other'}],['wrong orchestration',{...frag,orchestrationId:'other'}],['wrong fragment id',{...frag,id:'other'}],...Object.keys(dimensions).map(k=>['wrong '+k,{...frag,[k]:'different'}])])await test('source witness refuses '+label,async()=>assert.equal((await api({fragment}).witness())[0],null));
 await test('missing fragment id',async()=>assert.equal((await api({fragment:frag,fragmentId:null}).witness())[0],null));
 console.log({pass,fail});process.exitCode=fail?1:0;
})();
