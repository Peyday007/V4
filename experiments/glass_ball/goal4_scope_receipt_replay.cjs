/** Actual aggregate Closeout receipt + exact prospective native report and workflow.
 * No actual claim rows, provider, DB, remote command, or commercial verdict. */
const fs=require('node:fs'),crypto=require('node:crypto'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict'),os=require('node:os'),path=require('node:path'),cp=require('node:child_process');
const [sourceFile,workflowFile,actualFile,mode='green']=process.argv.slice(2);
const source=fs.readFileSync(sourceFile,'utf8'),workflow=fs.readFileSync(workflowFile,'utf8'),actual=fs.readFileSync(actualFile,'utf8');
const sha=x=>crypto.createHash('sha256').update(x,'utf8').digest('hex');
const blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0'+x).digest('hex');
assert.match(actual,/rejected\s+5 × Scope does not match on geography \(mismatch vs "the market this questio…/);
assert.match(actual,/claims\s+5 stored, 0 accepted/);
const sf=ts.createSourceFile('packet-report.ts',source,ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
const found=sf.statements.some(n=>n.name?.text==='printScopeReceipts');
const packet='orc_d4fae6294c9249f69f8a', project='prj_10cb43246ad64cc1acaf', revision='a'.repeat(40);
const actualResult={aggregate:{stored:5,accepted:0,geographyRejected:5,individualRowsAvailable:0,digest:sha(actual)},base:blob(source),workflow:blob(workflow)};
const report=workflow.split('      - name: Report\n')[1].split('      # Annotations')[0];
const shell=report.slice(report.indexOf('        run: |\n')+'        run: |\n'.length).replace(/^ {10}/gm,'');
function runReport(lines,env={},scope=true){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'g4-scope-'));
 try{
  fs.writeFileSync(path.join(dir,'fly.toml'),'app = "brain-fixture"\n');
  fs.writeFileSync(path.join(dir,'record.txt'),lines.join('\n')+'\n');
  fs.writeFileSync(path.join(dir,'packet.sh'),['echo PACKET_READ','echo "SERVING_REVISION $BRAIN_REVISION"','cat record.txt','echo "PACKET-REPORT: OK status=NEEDS_HUMAN claimable=0 synth=0 audits=0 bytes=0"'].join('\n'));
  const fly='flyctl() { bash -c "$(printf \'%s\' "$6" | sed \'s|/app/scripts/packet-report.sh|./packet.sh|\')"; }';
  const key=sha((scope?'closeout-packet-scope-v1':'closeout-packet-v1')+'\n'+revision+'\n'+packet+'\n');
  return cp.spawnSync('bash',['-e','-c',fly+'\n'+shell],{cwd:dir,encoding:'utf8',env:{...process.env,IN_WHAT:'packet',IN_REF:packet,IN_PROJECT:'',IN_CAMPAIGN:'',EXPECTED_REVISION:revision,OBSERVATION_KEY:key,SCOPE_RECEIPTS:scope?'true':'false',BRAIN_REVISION:revision,GITHUB_REF:'refs/heads/production',GITHUB_RUN_ID:'42',GITHUB_RUN_ATTEMPT:'1',...env}});
 }finally{fs.rmSync(dir,{recursive:true,force:true});}
}
if(!found){
 console.log(JSON.stringify({...actualResult,red:'no exact stored claim/verdict receipt in current report',ordinary:runReport([],{},false).status,requested:runReport([]).status}));
 assert.fail('Five actual rejected claims cannot be individually checked using the current receipt');
}
const nodes=sf.statements.filter(n=>['scopeRecord','receiptText','receiptUrl','receiptScope','receiptBasis','printScopeReceipts'].includes(n.name?.text) || n.declarationList?.declarations.some(d=>['SCOPE_RECEIPT_LIMIT','RECEIPT_DIMS','SCOPE_VALUES'].includes(d.name?.text)));
assert.equal(nodes.length,9);
const compiled=ts.transpileModule(nodes.map(n=>n.getText(sf)).join('\n')+'\nthis.fn=printScopeReceipts',{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(compiled.diagnostics.length,0);
const diagnostics=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true}).diagnostics;
assert.equal(diagnostics.length,0);
let lines=[];const sandbox={Buffer,URL,createHash:crypto.createHash,SYSTEM_COMMERCIAL_PROJECT_ID:project,console:{log:x=>lines.push(x)}};
vm.runInNewContext(compiled.outputText,sandbox);
const frag={id:'frg_fixture',projectId:project,orchestrationId:packet,attempt:2,question:'controlled question: any market',geography:'the market this question names',timeframe:'this week',population:null,definitions:null};
const claims=Array.from({length:5},(_,i)=>({id:'clm_fixture'+i,orchestrationId:packet,fragmentId:frag.id,claim:'controlled market '+i,evidenceExcerpt:'controlled evidence '+i,sourceUrl:'https://example.test/listing'+i,sourceGroup:'example.test',sourceDate:'2026-12-27',retrievedAt:'2026-12-28T04:00:00Z',geography:'Michigan',timeframe:'this week',population:null,definition:null,evidenceLane:'demand_signal',contentHash:sha('controlled'+i),passId:'producer',scopeMatch:{geography:'MISMATCH',timeframe:'MATCH'},accepted:false,rejectionReason:'Scope does not match on geography (mismatch vs "the market this question names"), distinct controlled cause '+i}));
const verdicts=claims.map((c,i)=>({claimId:c.id,supportsClaim:true,scopeMatch:{geography:'MISMATCH',timeframe:'MATCH',population:'NOT_APPLICABLE',definitions:'UNKNOWN'},scopeBasis:{geography:'controlled basis '+i},note:'controlled note '+i,extra:'DO_NOT_EXPORT'}));
const pass={id:'pass_fixture',orchestrationId:packet,fragmentId:frag.id,attempt:2,passKey:'VERIFICATION',status:'COMPLETE',completedAt:'2026-12-28T04:01:00Z',durationMs:200,parsed:{verdicts},rawResponse:'DO_NOT_EXPORT',prompt:'DO_NOT_EXPORT'};
function print(cs=claims,ps=[pass],fs=[frag],p={id:packet,projectId:project}){
 lines=[];sandbox.fn(p,fs,cs,ps);
 return {lines:[...lines],h:JSON.parse(lines[0].slice('SCOPE-RECEIPTS '.length)),r:lines.slice(1).map(x=>JSON.parse(x.slice('SCOPE-CLAIM '.length)))};
}
let checks=[];
function test(name,f){f();checks.push(name);}
const all=print();
test('five controlled original rows retain unique exact rejection/scope/claim/receipt hashes',()=>{
 assert.equal(all.h.total,5);assert.equal(all.h.shown,5);assert.equal(all.h.omitted,0);assert.equal(all.r.length,5);
 for(let i=0;i<5;i++){const r=all.r[i],c=claims[i];assert.equal(r.claimId,c.id);assert.equal(r.accepted,false);assert.equal(r.rejectionReason.text,c.rejectionReason);assert.equal(r.evidenceExcerpt.sha256,sha(c.evidenceExcerpt));assert.equal(r.verification.scopeBasis.geography.text,'controlled basis '+i);assert.equal(r.verification.passId,pass.id);assert.equal(r.verification.scopeMatch.geography,'MISMATCH');}
 assert(!all.lines.join('\n').includes('DO_NOT_EXPORT'));
});
test('stale and cross packet/fragment pass ignored; missing verdict explicitly unavailable',()=>{
 const r=print(claims,[{...pass,attempt:1},{...pass,orchestrationId:'other'},{...pass,fragmentId:'other'}, {...pass,status:'FAILED'}]).r;
 assert(r.every(x=>x.verification.state==='UNAVAILABLE'&&x.verification.passId===null));
});
test('ambiguous repeat or duplicate verdict is not selected',()=>{
 for(const ps of [[pass,{...pass,id:'other-pass'}],[{...pass,parsed:{verdicts:[...verdicts,verdicts[0]]}}]]){
  const r=print(claims,ps).r[0];assert.equal(r.verification.state,'AMBIGUOUS');assert.equal(r.verification.passId,null);assert.equal(r.verification.scopeBasis,null);
 }
});
test('cross packet claim/control, accepted, other failure omitted; unrelated scope cannot hijack current row',()=>{
 const r=print([...claims,{...claims[0],id:'other',orchestrationId:'outside'},{...claims[0],id:'accepted',accepted:true},{...claims[0],id:'other-cause',rejectionReason:'no proof'}],[pass],[{...frag,projectId:'outside'}]);
 assert.equal(r.h.total,5);assert(r.r.every(x=>x.fragment===null&&x.verification.state==='UNAVAILABLE'));
 assert.throws(()=>print(claims,[pass],[frag],{id:packet,projectId:'outside'}),/reserved standing/);
 assert.throws(()=>print([...claims,claims[0]]),/Duplicate scope claim/);
});
test('exact string bounds, quote hash and secret-bearing locator withheld; line framing survives',()=>{
 const quote='a'.repeat(1801), c={...claims[0],evidenceExcerpt:quote,sourceUrl:'https://user:SECRET@example.test/?token=SECRET',claim:'controlled\n::notice title=forge::f\u0085\u2028\u2029'};
 const x=print([c]);assert.equal(x.r[0].evidenceExcerpt.text,null);assert.equal(x.r[0].evidenceExcerpt.sha256,sha(quote));assert.equal(x.r[0].sourceUrl.text,null);assert.equal(x.r[0].sourceUrl.sha256,sha(c.sourceUrl));assert(!x.lines.join('').includes('SECRET'));assert.equal(x.r[0].claim.text,c.claim);assert(!/[\u0085\u2028\u2029]/.test(x.lines.join('')));
});
test('row cap and honest unavailable empty report',()=>{
 const x=print(Array.from({length:17},(_,i)=>({...claims[0],id:'unique'+i})));
 assert.equal(x.h.total,17);assert.equal(x.h.shown,12);assert.equal(x.h.omitted,5);assert.equal(x.r.length,12);
 const empty=print([]);assert.equal(empty.h.total,0);assert.equal(empty.h.shown,0);
});
test('existing ordinary exact correlation unchanged; opt-in exact receipt passes',()=>{
 let a=runReport([],{},false);assert.equal(a.status,0,a.stdout+a.stderr);
 let b=runReport(all.lines);assert.equal(b.status,0,b.stdout+b.stderr);
 assert.match(b.stdout,/CLOSEOUT-OBSERVATION: OK/);
});
test('old report, missing/duplicate/truncated/cross packet/accepted claim refuse scope observation',()=>{
 for(const bad of [[],all.lines.slice(0,-1),[...all.lines,all.lines[1]],[...all.lines,all.lines[0]],
  all.lines.map((x,i)=>i===1?x.replace('"accepted":false','"accepted":true'):x),
  all.lines.map((x,i)=>i===1?x.replace(packet,'other_packet'):x),['SCOPE-RECEIPTS {}']]){
   const b=runReport(bad);assert.notEqual(b.status,0);assert.doesNotMatch(b.stdout,/CLOSEOUT-OBSERVATION: OK/);
 }
});
test('scope mode requires exact protected packet, mode-specific key and pinned revision',()=>{
 const ordinaryKey=sha('closeout-packet-v1\n'+revision+'\n'+packet+'\n');
 for(const env of [{OBSERVATION_KEY:ordinaryKey},{OBSERVATION_KEY:''},{GITHUB_REF:'refs/heads/feature'},
  {BRAIN_REVISION:'b'.repeat(40)},{IN_WHAT:'standing-yield'},{IN_REF:'orc_wrong'}]){
   const r=runReport(all.lines,env);assert.notEqual(r.status,0);assert.doesNotMatch(r.stdout,/PACKET_READ|CLOSEOUT-OBSERVATION: OK/);
 }
});
test('actual existing loaded arrays used by optional path, no added DB read or change to gate',()=>{
 assert.match(source,/if \(scopeReceipts\) printScopeReceipts\(packet, fragments, claims, passes\)/);
 assert.match(source,/packet\.projectId !== SYSTEM_COMMERCIAL_PROJECT_ID/);
 assert(!nodes.map(n=>n.getText(sf)).join('\n').includes('getDb('));
 assert.match(workflow,/closeout-packet-scope-v1/);
 assert.match(workflow,/not line\.startswith\('SCOPE-CLAIM '\)/);
});
console.log(JSON.stringify({...actualResult,controlledChecks:checks,actualRowsRecovered:0,controlledRows:all.r.length,syntaxDiagnostics:diagnostics.length,outputBytes:Buffer.byteLength(all.lines.join('\n'))},null,2));
