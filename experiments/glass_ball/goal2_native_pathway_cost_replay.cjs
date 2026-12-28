'use strict';
// node replay.cjs TREE ORIGINAL_AUDIT red|green
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript');
const [root,auditFile,mode]=process.argv.slice(2);
const load=p=>fs.readFileSync(path.join(root,p),'utf8');
const audit=fs.readFileSync(auditFile);
assert.equal(crypto.createHash('sha1').update('blob '+audit.length+'\0').update(audit).digest('hex'),'c03b4d06a9f5c95681a79c25307bea2b281f465a');
const lines=audit.toString().split('\n');
const costs=lines.find(l=>l.includes('| 10 | Costs | $3.88 a deal.')&&l.includes('$0.47 a deal. No acquisition cost modelled.'));
const prices=lines.find(l=>l.includes('| 5 | Price | $75.')&&l.includes('$9 (the exact source claim'));
assert(costs&&prices);assert(audit.toString().includes('They do not deduct outreach cost or payment fees'));
console.log('Exact Nov23 audit: '+costs+'; actual $9 price (claim not isolated); projection, not raw original model rows.');
function extracted(src,names){const f=ts.createSourceFile('native.ts',src,ts.ScriptTarget.Latest,true);assert.equal(f.parseDiagnostics.length,0);return names.map(n=>{const s=f.statements.find(s=>(ts.isFunctionDeclaration(s)&&s.name?.text===n)||(ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(f)===n)));assert(s,n);return s.getText(f).replace(/^export /,'');}).join('\n')}
function compile(src,file){const r=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true,fileName:file});assert.equal(r.diagnostics.length,0);return r.outputText}
const cache=new Map();
function native(file){if(cache.has(file))return cache.get(file);let src=load(file);const m={exports:{}};cache.set(file,m.exports);
if(file==='server/domain/types.ts'){const names=['CAPITAL_MECHANISMS','CAPITAL_REQUIREMENTS','CONSTRAINT_KINDS','INDUSTRY_NODE_KINDS','STRUCTURAL_FINDINGS'];src=extracted(src,names)+'\nexport {'+names.join(',')+'};';}
if(file==='server/services/cash/goalScenario.ts') src="import {fulfillerParty} from '../../domain/operatingModel.ts';\n"+extracted(src,['OWNER_WORDS','fulfillerIsOwner'])+'\nexport {fulfillerIsOwner};';
const req=p=>p.startsWith('.')?native(path.posix.normalize(path.posix.join(path.posix.dirname(file),p))):require(p);
new Function('require','module','exports',compile(src,file))(req,m,m.exports);return m.exports;}
const {pathwayOf,legFeasibility,netCentreOf,informationValue}=native('server/services/goals/pathways.ts');
const {opening,modelled,evidence,unknown,assumed}=new Function(compile(extracted(load('tests/goalPathways.test.ts'),['unknown','evidence','assumed','opening','modelled'])+'\nreturn {opening,modelled,evidence,unknown,assumed};','fixture.ts'))();
const ctx={remaining:10000,daysLeft:16,currency:'USD',perArrangement:375,outreachPerDay:60,permissionsMissing:[],now:new Date('2026-11-23T00:00:00Z')};
const base=over=>modelled(opening({id:'audit_projection',title:'Spreadsheet template sold to small business buyers',payer:'Small businesses',offerScope:'One spreadsheet template',fulfillmentOwner:'Independent studio',reachableChannel:'Etsy listing',buyingSignal:'buyers purchase templates',...over}),{price:evidence(9),directCost:evidence(.47),daysToCash:evidence(3),capital:evidence(0),respond:evidence(1),close:evidence(.25)});
const fail=[];function test(n,f){try{f();console.log('PASS '+n)}catch(e){fail.push(n);console.log('FAIL '+n+': '+e.message)}}
const p=over=>pathwayOf(base(over),null,ctx);
test('actual audit, no channel or acquisition fee model: partial $8.53 not a proven net',()=>{const x=p({reachableChannel:null});assert.equal(x.net.status,'UNKNOWN');assert.equal(x.net.value,null);assert.equal(x.net.low,null);assert.equal(x.contribution.p50,0);assert(x.net.high>8.52);assert(x.contribution.p90>0)});
test('marketplace is not owned free outreach, and no uncosted SELL or supported leg',()=>{const x=p({});assert.equal(x.acquisitionCost.status,'UNKNOWN');assert.equal(x.net.status,'UNKNOWN');assert(!x.executable);assert(!x.moves.some(m=>m.action==='SELL'));assert(x.moves.some(m=>m.action==='RESEARCH'&&m.gap==='ACQUISITION_COST_UNKNOWN'));assert(legFeasibility('x',x).lacks.includes('ACQUISITION'));assert(x.contribution.p90>0)});
test('paid advertising, partner fee, and unclassified routes cannot imply zero cost',()=>{for(const c of ['Facebook advertising','partner program','sponsored placement','paid lead fee','a public listing','a web channel']){const x=p({reachableChannel:c});assert.equal(x.acquisitionCost.status,'UNKNOWN',c);assert.equal(x.net.value,null,c);assert.equal(x.contribution.p50,0,c)}});
test('explicit email keeps estimated zero as conditional screen, never proven net',()=>{const x=p({reachableChannel:'published email'});assert.equal(x.acquisitionCost.status,'ESTIMATED');assert.equal(x.net.status,'ESTIMATED');assert.equal(x.net.value,8.53);assert(x.contribution.p50>0)});
test('unknown delivery cost not magically established and unsupported bound not net point',()=>{const x=pathwayOf({...base({reachableChannel:'email'}),directCost:unknown(0,20)},null,ctx);assert.equal(x.net.status,'UNKNOWN');assert.equal(x.net.value,null);assert(x.net.low<0);assert(x.net.high>0)});
test('an unbounded acquisition cost has no net centre; bounded estimate is deducted',()=>{const f=(value,low,high,status='ESTIMATED')=>({value,low,high,status,basis:'controlled'});assert.equal(netCentreOf(f(9,9,9),f(.47,.47,.47),f(null,null,null,'UNKNOWN')),null);assert(Math.abs(netCentreOf(f(9,9,9),f(.47,.47,.47),f(null,2,4))-(8.53-Math.sqrt(8)))<1e-10)});
test('known loss remains a loss, not discarded just because acquisition unknown',()=>{const x=pathwayOf({...base({}),directCost:evidence(10)},null,ctx);assert(x.gaps.includes('NO_MARGIN'));assert.equal(x.contribution.p90,0)});
test('signed receipts remain separate from cost of acquiring future orders',()=>{const x=pathwayOf({...base({}),agreed:true,agreedValue:9,agreedDeals:1},null,ctx);assert(x.contribution.p50>=8.53);assert(x.gross.p50>=9)});
test('missing cost routes to existing structured execution evidence, not a new ledger or spend-per-contact inference',()=>{
 const source=load('server/services/goals/pathResearch.ts');
 const read=new Function(compile(extracted(source,['FIELDS_FOR','linkOfField'])+'\nreturn {FIELDS_FOR,linkOfField};','routing.ts'))();
 const rev=load('server/services/planning/revisionModel.ts');
 const evidenceRecord=new Function(compile(extracted(rev,['integer','EXECUTION_EVIDENCE_FIELDS','OUTCOME_DEFINITION','validExecutionEvidence','executionEvidenceValue'])+'\nreturn {executionEvidenceValue};','revision.ts'))();
 assert.equal(read.linkOfField('executionFixedCosts'),'ECONOMICS');
 const ask=read.FIELDS_FOR.ECONOMICS.find(x=>x.field==='executionFixedCosts').ask;
 for(const field of ['costCents','maxContacts','windowDays'])assert(ask.includes(field));
 assert.equal(evidenceRecord.executionEvidenceValue('executionFixedCosts','The route is free'),null);
 assert.equal(evidenceRecord.executionEvidenceValue('executionFixedCosts','{"costCents":100,"maxContacts":100}'),null);
 assert.deepEqual(JSON.parse(evidenceRecord.executionEvidenceValue('executionFixedCosts','{"costCents":100,"maxContacts":100,"windowDays":7}')),{costCents:100,maxContacts:100,windowDays:7});
});
console.log((9-fail.length)+'/9 pass, failures='+JSON.stringify(fail));process.exitCode=mode==='red'?(fail.length?0:1):(fail.length?1:0);
