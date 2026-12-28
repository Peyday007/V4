const fs=require('node:fs'),ts=require('typescript'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto'),path=require('node:path');
const [workerPath,toolPath,originalToolPath,domainDir,errorPath,obsPath]=process.argv.slice(2);
const read=p=>fs.readFileSync(p,'utf8'),hash=s=>crypto.createHash('sha256').update(s).digest('hex');
const worker=read(workerPath),tool=read(toolPath),old=read(originalToolPath),obs=JSON.parse(read(obsPath));
const ast=(n,s)=>ts.createSourceFile(n,s,ts.ScriptTarget.Latest,true);
const transpile=(s,module=ts.ModuleKind.None)=>{let out=ts.transpileModule(s,{reportDiagnostics:true,compilerOptions:{target:ts.ScriptTarget.ES2022,module}});assert.equal(out.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);return out.outputText;};
const mods={};
function load(p){p=path.resolve(p);if(mods[p])return mods[p];const e={};mods[p]=e;let src=read(p);if(p.endsWith('/types.ts')){const keys=['CLAIM_TYPES','RETRIEVAL_STATES','CAPITAL_MECHANISMS','CAPITAL_REQUIREMENTS','CONSTRAINT_KINDS','INDUSTRY_NODE_KINDS','STRUCTURAL_FINDINGS','HUMAN_NECESSITY_REASONS','LABOR_CHANNELS','LABOR_FINDINGS','NECESSITY_QUESTIONS','PRODUCTION_LAYERS','RATE_BASES','NON_HUMAN_LAYERS'];const f=ast('types.ts',src);src=f.statements.filter(ts.isVariableStatement).filter(s=>s.declarationList.declarations.some(d=>keys.includes(d.name.getText(f)))).map(s=>s.getText(f)).join('\n');}vm.runInNewContext(transpile(src,ts.ModuleKind.CommonJS),{exports:e,require:i=>load(path.join(path.dirname(p),i))});return e;}
const d=name=>load(path.join(domainDir,name+'.ts'));
const types=d('types'),industry=d('industry'),labor=d('labor'),errors=load(errorPath);
const sf=ast('researchTools.ts',tool), of=ast('researchTools-original.ts',old), wf=ast('worker.ts',worker);
const funcs=(file,names)=>names.map(name=>file.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text===name)).filter(Boolean).map(x=>x.getText(file).replace(/^export /,'')).join('\n');
const originalBlock=old.slice(old.indexOf("    const rows = objectArray(args, 'claims', MAX_CLAIMS_PER_SUBMISSION);",old.indexOf('const submitClaimsTool:')),old.indexOf('\n\n    /**\n     * The lanes, before anything is stored.'));
const oldFunction='function parseClaimSubmission(args: Record<string,unknown>) {\n'+originalBlock+'\nreturn claims;\n}';
const newFn=funcs(sf,['parseClaimSubmission']);
const normalize=s=>s.split('\n').map(l=>l.trim()).filter(Boolean).join('\n');
if(newFn){const body=newFn.slice(newFn.indexOf("const rows = objectArray"),newFn.lastIndexOf('return claims;'));assert.equal(normalize(body),normalize(originalBlock));assert.match(tool,/const claims = parseClaimSubmission\(args\);/);}
const property=(o,name)=>o.properties.find(p=>ts.isPropertyAssignment(p)&&p.name.getText().replace(/^['"]|['"]$/g,'')===name).initializer;
const decl=of.statements.filter(ts.isVariableStatement).flatMap(s=>[...s.declarationList.declarations]).find(d=>d.name.getText(of)==='submitClaimsTool');
const fields=new Set(property(property(property(property(property(decl.initializer,'inputSchema'),'properties'),'claims'),'items'),'properties').properties.map(p=>p.name.getText(of).replace(/^['"]|['"]$/g,'')));
const constants=of.statements.filter(ts.isVariableStatement).filter(s=>s.declarationList.declarations.some(d=>['MAX_CLAIMS_PER_SUBMISSION','MAX_CLAIM_CHARS','MAX_LIST_ITEM_CHARS','MAX_EXCERPT_CHARS','MAX_LIST_ITEMS'].includes(d.name.getText(of)))).map(s=>s.getText(of).replace(/^export /,'')).join('\n');
const helpers=funcs(of,['objectArray','str','maybeStr','strList','bool','confidence','oneOf','optionalSignal','structuralOf','laborOf','retrievalStateOf']);
const env={...types,claimFieldNames:()=>fields,invalidInput:errors.invalidInput,validateStructural:industry.validateStructural,validateLabor:labor.validateLabor,
  // Unrelated axes are neutral only when omitted in these controlled inputs;
  // a nonempty axis is not covered by this focused runner.
  routeName:v=>{assert.ok(v==null);return null;},optionalMethod:r=>{assert.ok(r.monetization_method==null);return null;},optionalClosesOn:r=>{assert.ok(r.closes_on==null);return null;},optionalMeasurement:r=>{assert.ok(r.method==null);return {};},capabilityOf:r=>{assert.ok(r.capability_finding==null);return {};},dealOf:r=>{assert.ok(r.deal_finding==null);return {};},puzzleOf:r=>{assert.ok(r.puzzle_finding==null);return {};}};
function parser(source){return vm.runInNewContext(transpile(constants+'\n'+helpers+'\n'+source+'\nparseClaimSubmission;'),{...env});}
const oldParser=parser(oldFunction),newParser=parser(newFn||oldFunction);
const code=transpile(funcs(wf,['submitDroppingRefusedClaims','submitWithRepair'])+'\nsubmitWithRepair;');
const base={claim:'Controlled source states this fact.',source_url:'https://example.invalid/controlled',evidence_excerpt:'Controlled source states this fact.',retrieval_state:'RETRIEVED'};
const laborGood={...base,labor_finding:'SOURCING_CHANNEL',labor_subject:types.LABOR_CHANNELS[0]};
const laborNoRate={...laborGood,labor_qualifier:'PER_HOUR'};
const structureBad={...base,structural_finding:'VALUE_CHAIN_LAYER',structural_subject:'Controlled layer',structural_amount_cents:100};
const laborBad={...laborGood,labor_subject:'Controlled invalid enum'};
const laborPaid={...laborGood,labor_qualifier:'PER_HOUR',labor_rate_cents:1750};
const structureGood={...base,structural_finding:'VALUE_CHAIN_LAYER',structural_subject:'Controlled layer'};
const reason=x=>{try{oldParser({claims:[x]});return null;}catch(e){return e.message;}};
const rows=x=>({claims:x});
let result=[];
for(const [claim,pattern] of [[laborNoRate,/labor_qualifier was given with no labor_rate_cents/],[structureBad,/VALUE_CHAIN_LAYER finding carries no figure/],[laborBad,/labor_subject for a SOURCING_CHANNEL finding must be one of/]]){assert.match(reason(claim),pattern);assert.ok(obs.observed_lines.some(l=>pattern.test(l)));result.push({name:'actual normalized reason / controlled exact parser',pass:true,reason:reason(claim)});}
assert.equal(obs.reported_group_count,4);
async function scenario(name,answers,expect,opts={}){
 const submits=[],accepted=[],asks=[],refusals=[],ctx={why:'',usage:{modelCallsAvoided:0},held:opts.held},fence=()=>Object.assign(Error('lease is no longer current'),{category:'FENCE_LOST'});
 const run=vm.runInNewContext(code,{parseClaimSubmission:newParser,proof:()=>({work_item_id:'controlled',lease_id:'controlled',lease_generation:1}),workFenceRefused:e=>e.category==='FENCE_LOST',BRAIN_UNAVAILABLE:/never-match-this-control/,
  call:async (_ctx,tool,args)=>{submits.push(JSON.parse(JSON.stringify(args.claims)));if(opts.held?.lost)throw fence();try{oldParser(args);}catch(e){refusals.push(e.message);throw e;}if(opts.context){refusals.push(opts.context);throw Error(opts.context);}accepted.push(JSON.parse(JSON.stringify(args.claims)));},
  askFor:async(_ctx,prompt)=>{asks.push(prompt);return answers[asks.length]??null;}});
 const ok=await run(ctx,'brain_submit_claims',rows(answers[0]),error=>error,undefined,undefined);
 // Replacement responses are the whole original response envelope, as in the worker.
 let pass=true,error;
 try {assert.equal(ok,expect.ok);assert.equal(submits.length,expect.submits);assert.equal(asks.length,expect.asks);assert.deepEqual(accepted,expect.accepted||[]);if(expect.reason)assert.match(asks[0],expect.reason);if(expect.drops!==undefined)assert.equal(ctx.usage.modelCallsAvoided,expect.drops);}
 catch(e){pass=false;error=e.message;}
 result.push({name,pass,error,ok,toolTrips:submits.length,repairAsks:asks.length,accepted,refusals,dropped:ctx.usage.modelCallsAvoided,why:ctx.why});
}
(async()=>{
 await scenario('singleton qualifier repaired',[[laborNoRate],rows([laborGood])],{ok:true,submits:1,asks:1,accepted:[[laborGood]],reason:/labor_qualifier was given/});
 await scenario('singleton remains invalid',[[structureBad],rows([structureBad])],{ok:false,submits:0,asks:1,reason:/VALUE_CHAIN_LAYER finding carries/});
 await scenario('singleton invalid subject no answer',[[laborBad]],{ok:false,submits:0,asks:1,reason:/labor_subject/});
 await scenario('mixed valid siblings preserved exact wire',[[laborNoRate,base,structureBad,laborPaid]],{ok:true,submits:1,asks:0,accepted:[[base,laborPaid]],drops:2});
 await scenario('valid unpriced channel remains useful, not zero',[[laborGood,structureGood,base,laborPaid]],{ok:true,submits:1,asks:0,accepted:[[laborGood,structureGood,base,laborPaid]],drops:0});
 await scenario('unrelated context refusal stays authoritative',[[laborGood],rows([laborGood])],{ok:false,submits:2,asks:1,reason:/lane changed/},{context:'lane changed'});
 await scenario('known lost lease is not converted into repair',[[laborNoRate],rows([laborGood])],{ok:false,submits:1,asks:0,drops:0},{held:{lost:true,state:'working'}});
 await scenario('shared drop limit stays five',[[...Array(6).fill(laborNoRate),base]],{ok:false,submits:0,asks:1,drops:5});
 await scenario('unknown field exact ordering retained',[[{...base,typo_field:'x'},laborNoRate,base]],{ok:true,submits:1,asks:0,accepted:[[base]],drops:2});
 await scenario('valid sibling remains exact after two rejections',[[structureBad,laborBad,structureGood]],{ok:true,submits:1,asks:0,accepted:[[structureGood]],drops:2});
 const out={worker_sha256:hash(worker),parser_sha256:hash(tool),original_parser_sha256:hash(old),observations_sha256:hash(read(obsPath)),results:result,passed:result.filter(x=>x.pass).length,total:result.length,controlled_tool_trips:result.reduce((a,x)=>a+(x.toolTrips||0),0),controlled_repair_asks:result.reduce((a,x)=>a+(x.repairAsks||0),0),limits:'Exact moved server parser, exact structural/labor/argument validators. Other axes neutral for fixtures only. Mock transport, not real claim record or live effects.'};console.log(JSON.stringify(out,null,2));process.exitCode=out.passed===out.total?0:1;
})();
