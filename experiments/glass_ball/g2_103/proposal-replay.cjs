'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto'),{DatabaseSync}=require('node:sqlite');
const [root,repoRoot]=process.argv.slice(2),read=p=>fs.readFileSync(p,'utf8');
function extract(p,ns=[],cs=[]){const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);const selected=sf.statements.filter(x=>(ts.isFunctionDeclaration(x)&&ns.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>cs.includes(d.name.getText(sf))))).map(x=>x.getText(sf).replace(/^export /,''));return selected.join('\n')}
const source=[extract(root+'/server/services/cash/answers.ts',['applyProposal'],['COLUMN','BRAIN','MONEY_FIELD','MAX_COLUMN_CENTS']),extract(repoRoot+'/server/repos/cashCardFacts.ts',['mapFact','recordCardFact','recordRecommendationFact','cardFact','cardFactMap','cardFactList','cardFactsFor','mayReplace','withdrawRecommendationValue','clearColumnIfStill','ownedRecommendationProjection','withdrawOwnedRecommendationProjection']), 'return applyProposal;'].join('\n');
const tr=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const term=(field,extra={})=>({field,value:'CONTROLLED proposed '+field,basis:'CONTROLLED source clm_source',assumptions:'CONTROLLED',uncertainty:'unvalidated',...(field==='price'||field==='exposure'?{cents:1234}:{}),...extra});
const columns={price:'price_cents',exposure:'peak_funding_cents',offer:'offer_scope',delivery:'delivery_method',fulfillment:'fulfillment_owner',economics:'economics_note'};
function fixture(field,opts={}){
 const q=new DatabaseSync(':memory:');q.exec(`CREATE TABLE cash_card_facts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,opportunity_id TEXT NOT NULL,field TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,claim_id TEXT,need_id TEXT,basis TEXT,assumptions TEXT,uncertainty TEXT,decided_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(opportunity_id,field));
 CREATE TABLE cash_opportunities(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,price_cents INTEGER,peak_funding_cents INTEGER,offer_scope TEXT,delivery_method TEXT,fulfillment_owner TEXT,economics_note TEXT,updated_at TEXT);
 INSERT INTO cash_opportunities VALUES('o','p',NULL,NULL,NULL,NULL,NULL,NULL,'old'); CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,detail TEXT);`);
 const column=columns[field],t=term(field,opts.term),priorValue=opts.value??null;
 if(column&&priorValue!==null)q.prepare('UPDATE cash_opportunities SET '+column+'=?').run(priorValue);
 const seed=(kind,val='owner',cval=priorValue)=>{q.prepare('INSERT OR REPLACE INTO cash_card_facts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run('owner','p','o',field,kind,val,kind==='EVIDENCE'?'claim':null,null,null,null,null,kind==='PERSON'?'user':'BRAIN','old','old');if(column&&cval!==null)q.prepare('UPDATE cash_opportunities SET '+column+'=?').run(cval)};
 if(opts.prior)seed(opts.prior,opts.priorText??'owner');
 const original={opportunityId:opts.wrongProposal?'other':'o',terms:opts.retract?[]:[t],withheld:opts.retract?[{field,because:'CONTROLLED withheld',retracts:[opts.priorText]}]:[]};
 let current={opportunityId:'o',terms:opts.retract?[]:opts.changed?[term(field,{value:'CONTROLLED changed evidence',...(t.cents?{cents:999}: {})})]:[t],withheld:opts.retract?[{field,because:'CONTROLLED withheld',retracts:[opts.priorText]}]:[]};
 const opening={id:'o',projectId:'p',state:'DISCOVERED',duplicateOfId:null,...opts.opening};
 let race=opts.race, updateCount=0;
 const db={dialect:'sqlite',all:async(sql,args)=>q.prepare(sql).all(...args),run:async(sql,args)=>{
  if(race&&sql.includes('INSERT INTO cash_card_facts')){seed(race,'CONTROLLED stronger owner term',column?(typeof t.cents==='number'?999:'owner column'):null);race=null}
  if(opts.columnRace&&sql.includes('UPDATE cash_opportunities SET')&&sql.includes('IS NULL'))return {changes:0};
  return {changes:Number(q.prepare(sql).run(...args).changes)}},transaction:async fn=>{q.exec('BEGIN');try{const r=await fn();q.exec('COMMIT');return r}catch(e){q.exec('ROLLBACK');throw e}}};
 const api=new Function('getDb','getOpportunity','proposeTerms','portfolioNow','updateOpportunity','recordCashEvent','newId','nowIso','inReadScope','scopedRead','rawProjectionEditIds','RAW_PROJECTION_COLUMNS','cashEventsOfKind',tr.outputText)(()=>db,async()=>opening,async()=>current,()=> 'now',async(id,cols)=>{updateCount++;for(const [k,v] of Object.entries(cols))q.prepare('UPDATE cash_opportunities SET '+k+'=?').run(v)},async e=>{if(opts.eventFail)throw Error('controlled receipt failure');q.prepare('INSERT INTO events(kind,detail) VALUES(?,?)').run(e.kind,JSON.stringify(e.detail))},()=>crypto.randomUUID(),()=> 'now',()=>false,()=>{throw Error('unexpected scopedRead')},async()=>[],new Set(Object.values(columns)),async(id,kind)=>q.prepare('SELECT * FROM events WHERE kind=?').all(kind).map(e=>({id:String(e.id),projectId:'p',opportunityId:'o',actorRef:'BRAIN',detail:JSON.parse(e.detail)})));
 return {retract:()=>{current={opportunityId:'o',terms:[],withheld:[{field,because:'CONTROLLED withheld',retracts:[t.value]}]};return api({opportunity:opening,proposal:current})},apply:()=>api({opportunity:{...opening,projectId:'p'},proposal:original}),fact:()=>q.prepare('SELECT * FROM cash_card_facts WHERE field=?').get(field),value:()=>column?q.prepare('SELECT '+column+' AS v FROM cash_opportunities').get().v:null,events:()=>q.prepare('SELECT * FROM events').all().map(e=>({...e,detail:JSON.parse(e.detail)})),close:()=>q.close(),t};
}
let pass=0,fail=0;async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
async function withF(f,opts,cb){const h=fixture(f,opts);try{await cb(h)}finally{h.close()}}
const held=async h=>{assert.deepEqual(await h.apply(),[]);assert.equal(h.fact(),undefined);assert.equal(h.events().length,0)};
(async()=>{
for(const field of ['price','exposure','offer','delivery','economics','cashDates']){
 await test(field+' atomic valid projection and exact receipt',()=>withF(field,{},async h=>{assert.deepEqual(await h.apply(),[field]);assert.equal(h.fact().kind,'RECOMMENDATION');assert.equal(h.value(),columns[field]?h.t.cents??h.t.value:null);const event=h.events()[0];assert.equal(event.detail.projectionOwnership,'RAW_EDIT_EVENT_V1');assert.deepEqual(event.detail.rawEditIds,[]);assert.equal(event.detail.projections[0].fact.id,h.fact().id);assert.equal(event.detail.projections[0].value,h.value());assert.deepEqual(await h.apply(),[]);assert.equal(h.events().length,1)}));
 for(const kind of ['PERSON','EVIDENCE','RECOMMENDATION'])await test(field+' existing authority '+kind,()=>withF(field,{prior:kind},async h=>{assert.deepEqual(await h.apply(),[]);assert.equal(h.fact().kind,kind);assert.equal(h.events().length,0)}));
 for(const race of ['PERSON','EVIDENCE'])await test(field+' race '+race,()=>withF(field,{race},async h=>{assert.deepEqual(await h.apply(),[]);assert.equal(h.fact().kind,race);assert.equal(h.events().length,0);if(columns[field])assert.equal(h.value(),typeof h.t.cents==='number'?999:'owner column')}));
 await test(field+' stale proposal no overwrite',()=>withF(field,{changed:true},held));
 await test(field+' foreign opportunity',()=>withF(field,{opening:{projectId:'foreign'}},held));
 await test(field+' duplicate opportunity',()=>withF(field,{opening:{duplicateOfId:'other'}},held));
 await test(field+' wrong proposal',()=>withF(field,{wrongProposal:true},held));
 await test(field+' blank uncertainty',()=>withF(field,{term:{uncertainty:''}},held));
 await test(field+' event failure rolls back',()=>withF(field,{eventFail:true},async h=>{await assert.rejects(h.apply(),/controlled receipt failure/);assert.equal(h.fact(),undefined);assert.equal(h.value(),null);assert.equal(h.events().length,0)}));
 if(columns[field]) {
  await test(field+' non-null unowned raw column',()=>withF(field,{value:hyp(field)},async h=>{await held(h);assert.equal(h.value(),hyp(field))}));
  await test(field+' failed projection CAS rollback',()=>withF(field,{columnRace:true},held));
 }
}
for(const [field,text] of [['delivery','Researched and assembled by Brain, reviewed before it is sent.'],['fulfillment','Brain, with a person reviewing']]){
 await test(field+' historical RES-6 literal without ownership receipt now held',()=>withF(field,{retract:true,prior:'RECOMMENDATION',priorText:text,value:text},async h=>{assert.deepEqual(await h.apply(),[]);assert.equal(h.fact().kind,'RECOMMENDATION');assert.equal(h.value(),text);assert.equal(h.events().length,0);await h.apply();assert.equal(h.events().length,0)}));
 await test(field+' historical literal PERSON protected',()=>withF(field,{retract:true,prior:'PERSON',priorText:text,value:text},async h=>{assert.deepEqual(await h.apply(),[]);assert.equal(h.fact().kind,'PERSON');assert.equal(h.value(),text);assert.equal(h.events().length,0)}));
}
for(const f of ['price','offer','delivery'])await test(f+' producer receipt then guarded retraction',()=>withF(f,{},async h=>{assert.deepEqual(await h.apply(),[f]);await h.retract();assert(!h.fact());assert.equal(h.value(),null);assert.equal(h.events()[1].kind,'CASH_TERMS_WITHDRAWN');assert.equal(h.events()[1].detail.withdrawnProjections[0].receiptId,'1')}));
for(const cents of [undefined,-1,2_147_483_648,1.25])await test('price malformed cents '+cents,()=>withF('price',{term:{cents}},held));
console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
function hyp(f){return f==='price'||f==='exposure'?888:'CONTROLLED pre-existing column'}
