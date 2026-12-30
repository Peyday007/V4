'use strict';
const fs=require('fs'),assert=require('node:assert/strict'),ts=require('typescript'),{DatabaseSync}=require('node:sqlite');
const root=process.argv[2];const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(p,names){const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);return sf.statements.filter(x=>ts.isFunctionDeclaration(x)&&names.includes(x.name?.text)).map(x=>x.getText(sf).replace(/^export /,'')).join('\n')}
const source=[read('server/services/cash/figures.ts').replace(/^export /gm,''),extract('server/services/cash/validation.ts',['applyValidationAnswers','withdrawAbsencesWrittenAsAnswers','withdrawPricesReadFromARate','withdrawLegacyProjection','clampText']),extract('server/repos/cashCardFacts.ts',['mapFact','cardFactsFor','withdrawEvidenceFact','withdrawRecommendationsResting','clearColumnIfStill']), 'return {applyValidationAnswers,withdrawAbsencesWrittenAsAnswers,withdrawPricesReadFromARate,readMoneyFigures}'].join('\n');
const tr=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
function fixture(field='price',opts={}){
 const dbs=new DatabaseSync(':memory:');
 dbs.exec(`CREATE TABLE cash_card_facts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,opportunity_id TEXT NOT NULL,field TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,claim_id TEXT,need_id TEXT,basis TEXT,assumptions TEXT,uncertainty TEXT,decided_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(opportunity_id,field));
 CREATE TABLE cash_opportunities(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,currency TEXT,price_cents INTEGER,payer TEXT);
 INSERT INTO cash_opportunities VALUES('o','p','USD',1,'No payer was found');
 CREATE TABLE events(kind TEXT,detail TEXT);`);
 const typed=field==='price'?1:'No payer was found',col=field==='price'?'price_cents':'payer';
 const claim={id:'claim_legacy',claim:field==='price'?(opts.claim??'$0.01 to $0.05 per email'):'No payer was found',claimType:field==='price'?'FACT':'NEGATIVE_EXISTENCE'};
 const baseVal=field==='price'?claim.claim:claim.claim;
 const seed=(f,kind,value,basis=null,p='p',owner=kind==='PERSON'?'person':'BRAIN',updated='old')=>dbs.prepare('INSERT OR REPLACE INTO cash_card_facts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run('fact_'+f,p,'o',f,kind,value,kind==='EVIDENCE'?claim.id:null,null,basis,null,null,owner,'old',updated);
 seed(field,opts.initialKind??'EVIDENCE',baseVal,null,opts.foreignFact?'other':'p');
 if(opts.dependent)seed(opts.dependent,'RECOMMENDATION','earlier recommendation','claim_legacy',opts.foreignDependent?'other':'p');
 let race=opts.race,locks=[],depth=0,refreshes=0;
 const opening=()=>{const row=dbs.prepare('SELECT * FROM cash_opportunities').get();return {id:row.id,projectId:row.project_id,currency:row.currency,priceCents:row.price_cents,payer:row.payer}};
 const db={dialect:opts.pg?'postgres':'sqlite',all:async(sql,args=[])=>{if(sql.includes('FOR UPDATE')){locks.push({sql,args,depth});return []}return dbs.prepare(sql).all(...args)},run:async(sql,args=[])=>{
   if(opts.lostClear&&sql.startsWith('UPDATE cash_opportunities'))return {changes:0};
   if(opts.casRace&&sql.includes('DELETE FROM cash_card_facts')&&sql.includes("kind = 'EVIDENCE'")){
     seed(field,'EVIDENCE',baseVal+' correction',null,'p','BRAIN','new');
   }
   return {changes:Number(dbs.prepare(sql).run(...args).changes)};
 },transaction:async fn=>{if(race){if(race==='person')seed(field,'PERSON',String(typed));if(race==='newer')seed(field,'EVIDENCE',baseVal+' corrected',null,'p','BRAIN','new');if(race==='currency')dbs.prepare('UPDATE cash_opportunities SET currency=?').run('EUR');if(race==='project')dbs.prepare('UPDATE cash_opportunities SET project_id=?').run('other');if(race==='differentRaw')dbs.prepare('UPDATE cash_opportunities SET '+col+'=?').run(field==='price'?8:'Other payer');if(race==='nullRaw')dbs.exec('UPDATE cash_opportunities SET '+col+'=NULL');if(race==='sameRateChanged'){claim.claim=field==='price'?'$0.01 to $0.05 per item':'No buyer was found'}if(race==='claimChanged'){claim.claim=field==='price'?'$0.01 total':'Buyer found';claim.claimType='FACT'}race=null}dbs.exec('BEGIN');depth++;try{const v=await fn();dbs.exec('COMMIT');return v}catch(e){dbs.exec('ROLLBACK');throw e}finally{depth--}}};
 const deps={getCashMode:async()=>({}),listOpportunities:async()=>[opening()],finishedDivePackets:async()=>[],refreshPositionEvidence:async()=>{refreshes++},getDb:()=>db,getOpportunity:async()=>opening(),getClaim:async()=>({...claim}),recordCashEvent:async e=>{if(opts.failEvent)throw Error('receipt failure');dbs.prepare('INSERT INTO events VALUES(?,?)').run(e.kind,JSON.stringify(e.detail))},ABSENCE_IS_NOT_AN_ANSWER:new Set(['payer']),FIELD_BY_LANE:{payer:'payer'},COLUMN:{payer:'payer',price:'price_cents',offer:'offer_scope',exposure:'peak_funding_cents'}};
 const api=new Function(...Object.keys(deps),tr.outputText)(...Object.values(deps));
 const snapshot=opening();return {apply:()=>api.applyValidationAnswers('p'),refreshes:()=>refreshes,call:()=>field==='price'?api.withdrawPricesReadFromARate('p',snapshot):api.withdrawAbsencesWrittenAsAnswers('p',snapshot),fact:(f=field)=>dbs.prepare('SELECT * FROM cash_card_facts WHERE field=?').get(f),raw:()=>dbs.prepare('SELECT '+col+' AS raw FROM cash_opportunities').get().raw,events:()=>dbs.prepare('SELECT * FROM events').all(),typed,locks,close:()=>dbs.close()};
}
let pass=0,fail=0;async function test(name,field,opts,fn){const h=fixture(field,opts);try{await fn(h);console.log('PASS',name);pass++}catch(e){console.log('FAIL',name,e.message);fail++}finally{h.close()}}
const held=async h=>{await h.call();assert(h.fact());assert.equal(h.events().length,0)};
(async()=>{
 for(const f of ['price','payer']){
  await test(f+' actual application loop refreshes exactly once after withdrawal, without fake answer',f,{},async h=>{assert.deepEqual(await h.apply(),[]);assert.equal(h.fact(),undefined);assert.equal(h.events().length,1);assert.equal(h.refreshes(),1);assert.deepEqual(await h.apply(),[]);assert.equal(h.refreshes(),1)});
  await test(f+' application loop held withdrawal does not refresh',f,{dependent:'offer'},async h=>{assert.deepEqual(await h.apply(),[]);assert(h.fact());assert.equal(h.refreshes(),0);assert.equal(h.events().length,0)});
  await test(f+' exact documented false answer + dependent card-only removal/replay',f,{dependent:'captureMechanism'},async h=>{await h.call();assert.equal(h.fact(),undefined);assert.equal(h.fact('captureMechanism'),undefined);assert.equal(h.raw(),null);assert.equal(h.events().length,1);await h.call();assert.equal(h.events().length,1)});
  await test(f+' same-value PERSON after observation',f,{race:'person'},async h=>{await held(h);assert.equal(h.fact().kind,'PERSON');assert.equal(h.raw(),h.typed)});
  for(const race of ['newer','currency','project','differentRaw','claimChanged','sameRateChanged'])await test(f+' held '+race,f,{race},held);
  await test(f+' owner explicit null remains null',f,{race:'nullRaw'},async h=>{await h.call();assert.equal(h.raw(),null);assert.equal(h.fact(),undefined);assert.equal(h.events().length,1)});
  await test(f+' wrong fact project held',f,{foreignFact:true},held);
  await test(f+' dependent projected recommendation held',f,{dependent:'offer'},async h=>{await held(h);assert(h.fact('offer'))});
  await test(f+' foreign dependent untouched',f,{dependent:'captureMechanism',foreignDependent:true},async h=>{await h.call();assert(!h.fact());assert(h.fact('captureMechanism'));assert.equal(h.events().length,1)});
  await test(f+' exact fact snapshot CAS',f,{casRace:true},held);
  await test(f+' failed receipt rollback',f,{failEvent:true,dependent:'captureMechanism'},async h=>{await assert.rejects(h.call(),/receipt failure/);assert(h.fact());assert(h.fact('captureMechanism'));assert.equal(h.raw(),h.typed);assert.equal(h.events().length,0)});
  await test(f+' guarded raw CAS fails closed',f,{lostClear:true},async h=>{await assert.rejects(h.call(),/guarded projection/);assert(h.fact());assert.equal(h.raw(),h.typed);assert.equal(h.events().length,0)});
  await test(f+' opening then claim PG lock shape',f,{pg:true},async h=>{await h.call();assert.deepEqual(h.locks.map(a=>[a.args,a.depth]),[[['o','p'],1],[['claim_legacy'],1]]);assert.equal(h.events().length,1)});
 }
 await test('genuine whole price preserved','price',{claim:'$0.01 total'},held);
 await test('genuine period price preserved','price',{claim:'$0.01/month'},held);
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
