const fs=require('node:fs'),ts=require('typescript'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const [workerPath,schemaPath,typesPath,obsPath]=process.argv.slice(2);
const read=p=>fs.readFileSync(p,'utf8'), hash=s=>crypto.createHash('sha256').update(s).digest('hex');
const worker=read(workerPath), schema=read(schemaPath), types=read(typesPath), observations=JSON.parse(read(obsPath));
const source=(name,s)=>ts.createSourceFile(name,s,ts.ScriptTarget.Latest,true);
const transpile=(s,module=ts.ModuleKind.None)=>{const out=ts.transpileModule(s,{reportDiagnostics:true,compilerOptions:{target:ts.ScriptTarget.ES2022,module}});assert.equal(out.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);return out.outputText;};
const constants=['ASSIGNMENT_VERDICTS','AUDIT_VERDICTS','CONSISTENCY_RELATIONS','GAP_CLASSIFICATIONS'];
const tf=source('types.ts',types);
const enumText=tf.statements.filter(s=>ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>constants.includes(d.name.getText(tf)))).map(s=>s.getText(tf).replace(/^export /,'')).join('\n')+'\n({'+constants.join(',')+'});';
const domain=vm.runInNewContext(transpile(enumText),{});
const exportsObject={};
vm.runInNewContext(transpile(schema,ts.ModuleKind.CommonJS),{exports:exportsObject,require:(p)=>{assert.equal(p,'../../domain/types.ts');return domain;}});
const {parseAdversarialPass,parsePrimaryPass,parseJudgePass}=exportsObject;
const parser=(role)=>role==='ADVERSARIAL'?parseAdversarialPass:role==='PRIMARY'?parsePrimaryPass:parseJudgePass;
const exactRefusal=(role,args)=>{const parsed=parser(role)(JSON.stringify(args[role.toLowerCase()]));return parsed.ok?null:'The '+role+' output is not valid: '+parsed.error;};
const wf=source('worker.ts',worker);
const promptConstant=wf.statements.find(s=>ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(wf)==='AUDIT_CONCRETE_ANSWER'));
const code=(promptConstant?promptConstant.getText(wf)+'\n':'')+['submitWithRepair','auditPayloadRefusal','audit'].map(n=>wf.statements.find(s=>ts.isFunctionDeclaration(s)&&s.name?.text===n)).filter(Boolean).map(n=>n.getText(wf).replace(/^export /,'')).join('\n')+'\naudit;';
const compiled=transpile(code);
const adv={attacks:[{attack:'Controlled buyer quote expired before observation.',assessment:'VALID',reasoning:'The brief has no subsequent written quote.'}],strongest_reason_not_to_advance:'No current buyer commitment.'};
const placeholder={...adv,attacks:[{...adv.attacks[0],attack:'...'}]};
const primary={assignment_satisfied:'PARTIAL',notes:'Controlled missing payment evidence.'};
const primaryBad={...primary,assignment_satisfied:'YES or NO'};
const judge={verdict:'BLOCKED',summary:'Controlled cash receipt unavailable.',next_action:'Obtain original settlement.',gap_classifications:[],blocking_dependencies:['Original settlement'],foundational_gap_count:0,targeted_research_runs_required:0};
const judgeBad={...judge,foundational_gap_count:1};
const output=[];
const raw=(role,value)=>({[role.toLowerCase()]:value});
async function scenario(name,role,answers,expected,opts={}){
  const prompts=[],submissions=[],serverRefusals=[],reads=[],ctx={claimed:{workItemId:'controlled-item'},why:'',usage:{modelCallsAvoided:0}};
  const audit=vm.runInNewContext(compiled,{
    parseAdversarialPass,parsePrimaryPass,parseJudgePass,transientStrikes:new Map(opts.struck?[['controlled-item',1]]:[]),
    schemaForModel:()=>({type:'object'}), BRAIN_UNAVAILABLE:/never-match-this-control/,workFenceRefused:()=>false,
    call:async (_ctx,name,args)=>{reads.push({name,args});return {brief:'controlled audit brief, not market evidence'};},
    askFor:async (_ctx,prompt)=>{prompts.push(prompt);return answers[prompts.length-1]??null;},
    submitDroppingRefusedClaims:async (_ctx,name,args)=>{
      submissions.push(JSON.parse(JSON.stringify({name,args})));
      const refusal=exactRefusal(role,args);
      if(refusal){serverRefusals.push(refusal);throw Error(refusal);}
      if(opts.serverRefusal){serverRefusals.push(opts.serverRefusal);throw Error(opts.serverRefusal);}
    },
  });
  const ok=await audit(ctx,role);
  let pass=true,error;
  try{
    assert.equal(ok,expected.ok);assert.equal(prompts.length,expected.asks);assert.equal(submissions.length,expected.submits);
    assert.equal(reads.length,1);assert.equal(reads[0].name,'brain_get_audit_brief');
    if(expected.original)assert.deepEqual(submissions.at(-1).args,raw(role,expected.original));
    if(expected.refusal)assert.ok(prompts[1].includes(expected.refusal));
    if(expected.instruct)assert.ok(prompts[0].includes('Do not echo schema placeholders'));
    if(expected.held)assert.match(ctx.why,/did not survive Brain's own checks|refused/);
  }catch(e){pass=false;error=e.message;}
  output.push({name,pass,error,ok,asks:prompts.length,submits:submissions.length,serverRefusals,finalWhy:ctx.why,reads:reads.length});
}
(async()=>{
  assert.equal(observations.reported_group_count,2);
  assert.ok(observations.observed_lines.some(l=>l.includes('attacks[N].attack')&&l.includes('templa')));
  const actualReason=exactRefusal('ADVERSARIAL',raw('ADVERSARIAL',placeholder));
  assert.match(actualReason,/attacks\[0\]\.attack.*template placeholder/);
  output.push({name:'actual normalized refusal reason -> exact server parser controlled projection',pass:true,exactControlledReason:actualReason});
  await scenario('placeholder then concrete recovery','ADVERSARIAL',[raw('ADVERSARIAL',placeholder),raw('ADVERSARIAL',adv)],{ok:true,asks:2,submits:1,original:adv,refusal:actualReason,instruct:true});
  await scenario('persistent placeholder holds','ADVERSARIAL',[placeholder,placeholder],{ok:false,asks:2,submits:0,held:true,refusal:actualReason});
  await scenario('placeholder then no answer','ADVERSARIAL',[placeholder,null],{ok:false,asks:2,submits:0});
  await scenario('placeholder then valid but authoritative server refusal','ADVERSARIAL',[placeholder,adv],{ok:false,asks:2,submits:1},{serverRefusal:'audit context changed'});
  await scenario('valid adversarial wrapped unchanged','ADVERSARIAL',[raw('ADVERSARIAL',adv)],{ok:true,asks:1,submits:1,original:adv});
  await scenario('valid adversarial unwrapped unchanged','ADVERSARIAL',[adv],{ok:true,asks:1,submits:1,original:adv});
  await scenario('valid negative attack list unchanged','ADVERSARIAL',[{attacks:[],strongest_reason_not_to_advance:'No material objection identified in controlled brief.'}],{ok:true,asks:1,submits:1,original:{attacks:[],strongest_reason_not_to_advance:'No material objection identified in controlled brief.'}});
  await scenario('primary invalid enum then unchanged valid','PRIMARY',[primaryBad,primary],{ok:true,asks:2,submits:1,original:primary,refusal:exactRefusal('PRIMARY',raw('PRIMARY',primaryBad))});
  await scenario('judge conflicting declared count then valid hold','JUDGE',[judgeBad,judge],{ok:true,asks:2,submits:1,original:judge,refusal:exactRefusal('JUDGE',raw('JUDGE',judgeBad))});
  await scenario('judge repeated invalid count stays held','JUDGE',[judgeBad,judgeBad],{ok:false,asks:2,submits:0,held:true});
  await scenario('valid shape server rejects context both attempts','JUDGE',[judge,judge],{ok:false,asks:2,submits:2},{serverRefusal:'evidence changed after assignment'});
  await scenario('no model output remains no submission','PRIMARY',[null],{ok:false,asks:1,submits:0});
  await scenario('struck compact audit still preflights same parser','ADVERSARIAL',[placeholder,adv],{ok:true,asks:2,submits:1,original:adv,refusal:actualReason,instruct:true},{struck:true});
  const result={worker_sha256:hash(worker),schema_sha256:hash(schema),types_sha256:hash(types),observation_sha256:hash(read(obsPath)),results:output,passed:output.filter(x=>x.pass).length,total:output.length,controlled_asks:output.reduce((a,r)=>a+(r.asks||0),0),controlled_submits:output.reduce((a,r)=>a+(r.submits||0),0),limits:'Actual normalized report group only. Exact shared server parser, controlled payloads, mock transport/context; no claimed real attack text, restored market qualification or measured production savings.'};
  console.log(JSON.stringify(result,null,2));process.exitCode=result.passed===result.total?0:1;
})();
