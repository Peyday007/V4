'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),ts=require('typescript'),{DatabaseSync}=require('node:sqlite');
const root=process.argv[2],read=p=>fs.readFileSync(root+'/'+p,'utf8');
const validation='server/services/cash/validation.ts',repo='server/repos/cashCardFacts.ts',figures='server/services/cash/figures.ts';
function extract(p,ns=[],cs=[],optional=[]){const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);const selected=sf.statements.filter(x=>(ts.isFunctionDeclaration(x)&&[...ns,...optional].includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>cs.includes(d.name.getText(sf))))).map(x=>x.getText(sf).replace(/^export /,''));assert(selected.length>=ns.length+cs.length);return selected.join('\n')}
const s=[extract(validation,['applyValidationAnswers','clampText','statesExclusion'],['FIELD_BY_LANE','WRITER_FIELD_BY_LANE','ALSO_ANSWERS_BY_LANE','DISQUALIFIER_LANE','RULED_OUT_LANE','ABSENCE_IS_NOT_AN_ANSWER'],['applyPlainValidationFact']),extract(repo,['mapFact','recordEvidenceFact','cardFact','cardFactMap','cardFactList','cardFactsFor','mayReplace']),extract(figures,['readMoneyFigures','escape','amountOf'],['SYMBOLS','UNIT_STOP','UNIT_NAMED','SCALE_WORD','PER_PERIOD','PER_UNIT','PER_PARTICIPANT','PER_MEASURE']),'return {applyValidationAnswers};'].join('\n');
const tr=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const cases=[['payer','payer','payer','CONTROLLED buyer','CONTROLLED buyer'],['fulfiller','fulfillment','fulfillment_owner','CONTROLLED supplier','CONTROLLED supplier'],['current_demand','buyingEvidence','buying_signal','CONTROLLED dated request','CONTROLLED dated request'],['price_evidence','price','price_cents','USD 90 whole purchase',9000],['delivery_requirements','laborNeeds',null,'CONTROLLED deliverable',null]];
const COLUMN={payer:'payer',fulfillment:'fulfillment_owner',access:'reachable_channel',price:'price_cents'};
async function fixture(c,opts={}){
 const [lane,field,column,body,raw]=c;const q=new DatabaseSync(':memory:');
 q.exec(`CREATE TABLE cash_card_facts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,opportunity_id TEXT NOT NULL,field TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,claim_id TEXT,need_id TEXT,basis TEXT,assumptions TEXT,uncertainty TEXT,decided_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(opportunity_id,field));
 CREATE TABLE cash_opportunities(id TEXT PRIMARY KEY,project_id TEXT,currency TEXT,price_cents INTEGER,payer TEXT,fulfillment_owner TEXT,reachable_channel TEXT,buying_signal TEXT,signal_observed_at TEXT);
 INSERT INTO cash_opportunities(id,project_id,currency) VALUES('o','p','USD');CREATE TABLE events(kind TEXT,detail TEXT);`);
 const snapshot={id:'clm',orchestrationId:'round',fragmentId:'fragment',claim:body,sourceUrl:'https://controlled.invalid/source',sourceDate:'2026-12-29',claimType:'SOURCED_FACT',accepted:true,evidenceLane:lane,...opts.snapshot};
 const current=opts.current===null?null:{...snapshot,...opts.current};
 const fragment=opts.fragment===null?null:{id:'fragment',orchestrationId:'round',projectId:'p',status:'ACCEPTED',...opts.fragment};
 const seed=(kind,project='p',value='old',claimId='old-claim')=>{q.prepare('INSERT OR REPLACE INTO cash_card_facts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run('prior',project,'o',field,kind,value,claimId,null,null,null,null,kind==='PERSON'?'owner':'BRAIN','old','old');if(column)q.prepare('UPDATE cash_opportunities SET '+column+'=?').run(column==='price_cents'?77:column==='buying_signal'&&kind==='RECOMMENDATION'?null:value)};
 if(opts.prior)seed(opts.prior,opts.priorProject);
 // The routing plain-loop also emits revenueRange before route price; stub ordinary writer to prove it remains delegated.
 let race=opts.race,lockRace=opts.lockRace,depth=0,locks=[],writes=0,outside=0,refresh=0;
 const getOp=()=>{const r=q.prepare('SELECT * FROM cash_opportunities').get();return {id:r.id,projectId:r.project_id,currency:r.currency,priceCents:r.price_cents,buyingSignal:r.buying_signal,payer:r.payer}};
 const db={dialect:opts.postgres?'postgres':'sqlite',all:async(sql,args)=>{if(sql.includes('FOR UPDATE')){locks.push([sql,args,depth]);return []}return q.prepare(sql).all(...args)},run:async(sql,args)=>{if(race&&sql.includes('INSERT INTO cash_card_facts')){seed(race);race=null}return {changes:Number(q.prepare(sql).run(...args).changes)}},transaction:async fn=>{q.exec('BEGIN');depth++;if(lockRace){seed(lockRace);lockRace=null}try{const v=await fn();q.exec('COMMIT');return v}catch(e){q.exec('ROLLBACK');throw e}finally{depth--}}};
 const initial=getOp();if(opts.foreign)q.prepare('UPDATE cash_opportunities SET project_id=?').run('foreign');if(opts.currency)q.prepare('UPDATE cash_opportunities SET currency=?').run('EUR');if(opts.signal)q.prepare('UPDATE cash_opportunities SET buying_signal=?').run('retained');
 const dep={getDb:()=>db,newId:()=>crypto.randomUUID(),nowIso:()=> 'new',inReadScope:()=>false,scopedRead:()=>{throw Error('unexpected scope')},getCashMode:async()=>({}),listOpportunities:async()=>[initial],getOpportunity:async()=>getOp(),finishedDivePackets:async()=>['round'],citableClaims:async()=>[snapshot],getClaim:async()=>current,getFragment:async()=>fragment,declaresRuledOut:async()=>false,
 isRouteOpening:()=>lane==='price_evidence',ordinaryEconomicField:f=>f==='revenueRange',writeEvidenceAnswer:async()=>false,COMPARABLE_DEMAND_FIELD:'comparableDemand',DISQUALIFIED_FIELD:'disqualified',RULED_OUT_CLEARED_FIELD:'ruledOutCleared',UNCLASSIFIED_DISQUALIFIER_FIELD:'possibleDisqualifier',COLUMN,MAX_COLUMN_CENTS:2147483647,
 updateOpportunity:async(id,cols)=>{writes++;if(!depth)outside++;for(const [k,v] of Object.entries(cols))q.prepare('UPDATE cash_opportunities SET '+k+'=? WHERE id=?').run(v,id);if(opts.rawThrows)throw Error('controlled raw failure');return opts.rawMissing?null:getOp()},
 recordCashEvent:async e=>{if(!depth)outside++;if(opts.eventThrows)throw Error('controlled receipt failure');q.prepare('INSERT INTO events VALUES(?,?)').run(e.kind,JSON.stringify(e.detail))},
 withdrawAbsencesWrittenAsAnswers:async()=>{},withdrawPricesReadFromARate:async()=>{},refreshPositionEvidence:async()=>{refresh++}};
 const a=new Function(...Object.keys(dep),tr.outputText)(...Object.values(dep));
 try{let error=null,out;try{out=await a.applyValidationAnswers('p')}catch(e){error=e.message;out=[]}if(opts.replay&&!error)assert.deepEqual(await a.applyValidationAnswers('p'),[]);
 const currentRaw=column?q.prepare('SELECT '+column+' AS x FROM cash_opportunities').get().x:null;
 return {out,error,fact:q.prepare('SELECT * FROM cash_card_facts WHERE field=?').get(field),events:q.prepare('SELECT * FROM events').all(),raw:currentRaw,date:q.prepare('SELECT signal_observed_at FROM cash_opportunities').get().signal_observed_at,writes,outside,refresh,locks};
 }finally{q.close()}
}
let pass=0,fail=0;async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
const held=(r)=>{assert.deepEqual(r.out,[]);assert.equal(r.events.length,0);assert.equal(r.refresh,0);assert.equal(r.writes,0)};
(async()=>{
for(const c of cases){const [lane,field,column,body,raw]=c;
 for(const status of ['ACCEPTED','BLOCKED'])await test(field+' current '+status+' actual atomic write and replay',async()=>{let r=await fixture(c,{fragment:{status},replay:true});assert.equal(r.out.length,1);assert.equal(r.fact.kind,'EVIDENCE');assert.equal(r.fact.claim_id,'clm');assert.equal(r.events.length,1);assert.equal(r.outside,0);assert.equal(r.raw,raw);assert.equal(r.refresh,1);if(field==='buyingEvidence')assert.equal(r.date,'2026-12-29T00:00:00.000Z')});
 for(const kind of ['PERSON','EVIDENCE']){await test(field+' held '+kind,async()=>{const r=await fixture(c,{prior:kind});held(r);assert.equal(r.fact.kind,kind)});
 await test(field+' raced '+kind+' at actual upsert',async()=>{const r=await fixture(c,{race:kind});held(r);assert.equal(r.fact.kind,kind)});
 await test(field+' raced '+kind+' before lock',async()=>{const r=await fixture(c,{lockRace:kind});held(r);assert.equal(r.fact.kind,kind)})}
 for(const [name,opts] of [['foreign opening',{foreign:true}],['currency changed',{currency:true}],['foreign fact',{prior:'RECOMMENDATION',priorProject:'foreign'}],['withdrawn claim',{current:{accepted:false}}],['changed claim',{current:{claim:'other'}}],['changed date',{current:{sourceDate:'2026-12-30'}}],['foreign fragment',{fragment:{projectId:'foreign'}}],['rejected fragment',{fragment:{status:'REJECTED'}}],['wrong packet',{fragment:{orchestrationId:'other'}}]])await test(field+' '+name,async()=>held(await fixture(c,opts)));
 await test(field+' audit receipt failure rollback',async()=>{const r=await fixture(c,{prior:'RECOMMENDATION',eventThrows:true});assert.match(r.error,/receipt failure/);assert.equal(r.fact.kind,'RECOMMENDATION');assert.equal(r.events.length,0);assert.equal(r.outside,0);if(column)assert.equal(r.raw,column==='price_cents'?77:column==='buying_signal'?null:'old')});
 if(column)for(const option of ['rawThrows','rawMissing'])await test(field+' '+option+' rollback',async()=>{const r=await fixture(c,{prior:'RECOMMENDATION',[option]:true});assert(r.error);assert.equal(r.fact.kind,'RECOMMENDATION');assert.equal(r.raw,column==='price_cents'?77:column==='buying_signal'?null:'old');assert.equal(r.events.length,0);assert.equal(r.outside,0)});
 await test(field+' PG lock order shape',async()=>{const r=await fixture(c,{postgres:true});assert.equal(r.out.length,1);assert.deepEqual(r.locks.map(x=>[x[1],x[2]]),[[['o','p'],1],[['clm'],1]])});
}
await test('actual Nov25 $0.01 to $0.05 per email remains no whole price',async()=>held(await fixture(cases[3],{snapshot:{claim:'$0.01 to $0.05 per email'}})));
await test('actual historical no payer finding remains unknown',async()=>held(await fixture(cases[0],{snapshot:{claim:'No payer was found',claimType:'NEGATIVE_EXISTENCE'}})));
await test('newer raw buying signal untouched',async()=>held(await fixture(cases[2],{signal:true})));
await test('missing source date never projects current demand',async()=>held(await fixture(cases[2],{snapshot:{sourceDate:null}})));
console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
