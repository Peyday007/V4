/* Measured native receipt + controlled exact TS/SQLite replay. Not production rows or a PostgreSQL latency test. */
const fs=require('fs'),assert=require('node:assert/strict'),crypto=require('crypto'),ts=require('typescript'),{DatabaseSync}=require('node:sqlite');
const [baseC,baseR,nextC,nextR,research,payment,figures,domain,actual]=process.argv.slice(2).map(p=>fs.readFileSync(p,'utf8'));
const sha=s=>crypto.createHash('sha256').update(s).digest('hex'),blob=s=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
assert.equal(blob(baseC),'d1819a496629be7ee575ea090e9b593435b18ea3');
assert.equal(blob(baseR),'f59bed205220e34d9169558764f716248d7e21cd');
assert.equal(blob(payment),'b9cf9aa9438e573d3c0181222b14839a1bef033a');
assert.equal(blob(figures),'550b581bda62040046599dfbb5cccbd12bb07490');
assert.equal(blob(domain),'3302805ca525cbbe29904d82f14ea04c8cd1c1fb');
assert.equal(sha(actual),'7ff9531e97d5a5b916b880227c89fba3c251e5881fbdf7da59ddde3a531c97f4');
assert.match(actual,/trace construct \+85625ms \(96047ms\) construction evidence read/);
assert.match(actual,/INTEGRITY wst_a5329340d2314da7b898 ERROR the plan read did not finish within 360s/);
const stages=[...actual.matchAll(/trace construct \+(\d+)ms \(\d+ms\) construction evidence read/g)].map(m=>Number(m[1]));
function compile(s,p){const a=ts.createSourceFile(p,s,ts.ScriptTarget.Latest,true);assert.equal(a.parseDiagnostics.length,0,p);const b=ts.transpileModule(s,{fileName:p,compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});assert.equal(b.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0,p);return b.outputText}
function extract(s,names){const a=ts.createSourceFile('x.ts',s,ts.ScriptTarget.Latest,true);return a.statements.filter(n=>names.includes(n.name?.text)||n.declarationList?.declarations.some(d=>names.includes(d.name?.text))).map(n=>n.getText(a)).join('\n')}
function load(s,g={}){const e={};new Function('exports',...Object.keys(g),compile(s,'x.ts'))(e,...Object.values(g));return e}
for(const s of [baseC,baseR,nextC,nextR]) compile(s,'source.ts');
const paymentApi=load(payment),figuresApi=load(figures),domainApi=load(domain);
const db=new DatabaseSync(':memory:');
db.exec(`CREATE TABLE research_claims (id TEXT PRIMARY KEY, claim TEXT, evidence_excerpt TEXT);
CREATE TABLE construction_facts (id TEXT PRIMARY KEY, workstream_id TEXT, project_id TEXT, source_claim_id TEXT, supersedes_fact_id TEXT, fact_key TEXT, segment TEXT, low REAL, high REAL, status TEXT, measures TEXT, source_title TEXT, source_url TEXT, source_kind TEXT, observed_at TEXT, valid_until TEXT, role_id TEXT, occupant TEXT, node_id TEXT, recorded_by TEXT, created_at TEXT);
CREATE INDEX fact_proj ON construction_facts(project_id,workstream_id,created_at,id); CREATE INDEX fact_sup ON construction_facts(supersedes_fact_id);`);
const ci=db.prepare('INSERT INTO research_claims VALUES (?,?,?)');
const fi=db.prepare('INSERT INTO construction_facts VALUES ('+Array(21).fill('?').join(',')+')');
const date='2026-12-01T00:00:00Z';
function fact(id,more={}){let r={id,w:null,p:'project',c:id,sup:null,k:'price_per_unit',seg:'map_buyer',low:200,high:200,status:'OBSERVED',measures:'report',title:'source',url:'https://example.test',source:'PRIMARY',at:date,until:'2027-01-01T00:00:00Z',role:null,occupant:null,node:'buyer',by:'test',created:date,...more};fi.run(...Object.values(r));}
function claim(id,txt='A dental practice pays $200 for a compliance report'){ci.run(id,txt,'x'.repeat(15000));}
for(let i=0;i<421;i++){const id='price'+String(i).padStart(4,'0');claim(id);fact(id);}
for(let i=0;i<350;i++){const id='ignored'+i;claim(id);fact(id,{status:'ASSUMED'});}
for(const [id,x] of Object.entries({other:{p:'other'},private:{w:'private'},retired:{seg:'map_retired'},missingNode:{seg:'map_missing'},blocked:{seg:'map_blocked'},wrongCase:{seg:'Map_buyer'},wildcard:{seg:'mapXbuyer'},badtype:{seg:'map_supplier'},unseg:{seg:null},unknown:{k:'not_a_key'},old:{},superseder:{p:'other',sup:'old'},negative:{low:-1,high:-1},badShare:{k:'broker_take_rate',low:1.1,high:1.1},commission:{k:'broker_take_rate',seg:null,low:.1,high:.1},emptyCommission:{k:'broker_take_rate',seg:'',low:.2,high:.2},noCommissionNode:{k:'broker_take_rate',seg:null,node:null},volume:{k:'account_units_per_month',low:5,high:6},cost:{k:'contractor_rate_per_unit',low:80,high:80},buyers:{k:'accounts_reachable',low:5,high:5},conversion:{k:'account_win_rate',low:.2,high:.2},fixed:{k:'fixed_cost_per_run',low:20,high:20},missingClaim:{c:'missing'},emptyClaim:{c:''},rate:{low:.04,high:.04},reward:{low:10000,high:10000},attested:{status:'VERIFIED',c:null},share:{low:100,high:100}})){fact(id,x);if(!['missingClaim','attested','emptyClaim'].includes(id))claim(id,id==='rate'?'$0.04 per word':id==='reward'?'GitHub pays a $10,000 bug bounty reward':id==='share'?'Dental practices pay $100 per advertising slot':undefined);}
const nodes=[{id:'root',name:'Dentistry',kind:'INDUSTRY',parentId:null},{id:'buyer',name:'Dental practices',kind:'BUYER_TYPE',parentId:'root'},{id:'retired',name:'Retired clinics',kind:'BUYER_TYPE',parentId:'root',retiredAt:date},{id:'blocked',name:'Blocked buyers',kind:'BUYER_TYPE',parentId:'root'},{id:'supplier',name:'Suppliers',kind:'SUPPLIER',parentId:'root'}];
const names=['constructionObservations','FACT_EVIDENCE_KEYS','FACT_PRICE_KEYS','FACT_COST_KEYS','FACT_RUN_COST_KEYS','FACT_VOLUME_KEYS','FACT_CONVERSION_KEYS','FACT_BUYERS_KEYS','FACT_COMMISSION_KEYS','FACT_EVIDENCE_STATUSES','rootOf','norm','statesMeasuredRate','statesParticipantShare'];
function setup(c,r){
 const meter={calls:0,rows:0,bytes:0,claimBatches:0,queries:[]};
 const getDb=()=>({all:async(q,args)=>{meter.calls++;if(q.includes('SELECT * FROM research_claims'))meter.claimBatches++;meter.queries.push(q);const rows=db.prepare(q).all(...args);meter.rows+=rows.length;meter.bytes+=Buffer.byteLength(JSON.stringify(rows));return rows}});
 const repo=load(extract(r,['CURRENT','mapConstructionFact','sourceKindOf','listProjectConstructionFacts','listProjectBuyerConstructionEvidence']),{getDb,isFactKey:domainApi.isFactKey});
 // Exact rowsByIds / claimsByIds; mapClaim is projected to the only consumed properties.
 const claims=load(research,{getDb,mapClaim:r=>({id:r.id,claim:r.claim})});
 const api=load(extract(c,names),{...repo,...claims,...paymentApi,...figuresApi,listNodes:async()=>{meter.calls++;return nodes},safeBuyer:()=>true});
 return {api,meter};
}
(async()=>{
 const baseline=setup(baseC,baseR),next=setup(nextC,nextR);
 const input={projectId:'project',currency:'USD',daysLeft:60},allowed=s=>s!=='Blocked buyers';
 const a=await baseline.api.constructionObservations(input,allowed),b=await next.api.constructionObservations(input,allowed);
 assert.deepEqual(b,a);
 const ids=new Set(b.priced.map(o=>o.id));for(const id of ['other','private','retired','missingNode','blocked','wrongCase','wildcard','badtype','unseg','unknown','old','negative','rate','reward'])assert.ok(!ids.has('fact:'+id),id);
 for(const id of ['price0000','price0420','missingClaim','emptyClaim','attested','share'])assert.ok(ids.has('fact:'+id),id);
 assert.deepEqual(b.commission.map(o=>o.id).sort(),['fact:commission','fact:emptyCommission']);
 assert.deepEqual(b.volume[0].value,{kind:'RANGE',low:10,high:12});assert.equal(b.priced.find(o=>o.id==='fact:share').unit,'PARTICIPANT_SHARE');
 const aNon=await baseline.api.constructionObservations({...input,currency:'EUR'},allowed),bNon=await next.api.constructionObservations({...input,currency:'EUR'},allowed);
 assert.deepEqual(aNon,bNon);assert.equal(bNon.priced.length,0);assert.equal(bNon.unitCost.length,0);
 const aBlocked=await baseline.api.constructionObservations(input,()=>false),bBlocked=await next.api.constructionObservations(input,()=>false);assert.deepEqual(aBlocked,bBlocked);assert.equal(bBlocked.priced.length,0);
 const aEmpty=await baseline.api.constructionObservations({...input,projectId:'absent'}),bEmpty=await next.api.constructionObservations({...input,projectId:'absent'});assert.deepEqual(aEmpty,bEmpty);
 assert.ok(next.meter.calls<baseline.meter.calls);assert.equal(next.meter.claimBatches,0);assert.ok(next.meter.bytes<baseline.meter.bytes/10);
 const summary=m=>({calls:m.calls,rows:m.rows,bytes:m.bytes,claimBatches:m.claimBatches});
 console.log(JSON.stringify({protocol:'goal2_native_held_evidence_v1',actualReceiptSha256:sha(actual),actualStageMs:stages,actualAggregateMs:stages.reduce((a,b)=>a+b,0),failingGoal:'wst_a5329340d2314da7b898',actualTimeoutSec:360,fixtureMode:'controlled SQLite execution of actual repository SQL and exact consumer TS; live node IO and mapClaim projection controlled; no actual customer rows',outputs: Object.fromEntries(Object.entries(b).map(([k,v])=>[k,v.length])),controls:['cross-project','private workstream','superseded','unobserved','case-sensitive prefix','wildcard','wrong node','retired node','excluded buyer','nonpurchase reward','measured unit','participant share','missing source','unsegmented commission','invalid share','currency','empty project'],baseline:summary(baseline.meter),proposed:summary(next.meter),actualPostgresExecution:false,oldConstruct:blob(baseC),newConstruct:blob(nextC),oldRepo:blob(baseR),newRepo:blob(nextR)},null,2))
})().catch(e=>{console.error(e);process.exitCode=1})
