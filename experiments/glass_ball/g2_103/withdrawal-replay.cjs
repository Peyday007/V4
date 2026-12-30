'use strict';
const fs=require('fs'),assert=require('node:assert/strict'),ts=require('typescript'),{DatabaseSync}=require('node:sqlite');
const root=process.argv[2];const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(p,names,constants=[]){const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);return sf.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(sf))))).map(x=>x.getText(sf).replace(/^export /,'')).join('\n')}
const source=[read('server/services/cash/figures.ts').replace(/^export /gm,''),extract('server/services/cash/validation.ts',['applyValidationAnswers','withdrawAbsencesWrittenAsAnswers','withdrawPricesReadFromARate','withdrawLegacyProjection','clampText']),extract('server/repos/cashCardFacts.ts',['mapFact','cardFactsFor','withdrawEvidenceFact','withdrawRecommendationsResting','clearColumnIfStill','ownedRecommendationProjection','withdrawOwnedRecommendationProjection']),extract('server/repos/cashPortfolio.ts',['updateOpportunity','transitionOpportunity','rawProjectionEditIds','noteRawProjectionEdit'],['RAW_PROJECTION_COLUMNS']), 'return {applyValidationAnswers,withdrawAbsencesWrittenAsAnswers,withdrawPricesReadFromARate,readMoneyFigures,updateOpportunity,transitionOpportunity}'].join('\n');
const tr=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
function fixture(field='price',opts={}){
 const dbs=new DatabaseSync(':memory:');
 dbs.exec(`CREATE TABLE cash_card_facts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,opportunity_id TEXT NOT NULL,field TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,claim_id TEXT,need_id TEXT,basis TEXT,assumptions TEXT,uncertainty TEXT,decided_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(opportunity_id,field));
 CREATE TABLE cash_opportunities(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,currency TEXT,price_cents INTEGER,payer TEXT,offer_scope TEXT,next_action TEXT,state TEXT,updated_at TEXT);
 INSERT INTO cash_opportunities VALUES('o','p','USD',1,'No payer was found','earlier recommendation','earlier recommendation','DISCOVERED','fixed-clock');
 CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,detail TEXT);`);
 const typed=field==='price'?1:'No payer was found',col=field==='price'?'price_cents':'payer';
 const claim={id:'claim_legacy',claim:field==='price'?(opts.claim??'$0.01 to $0.05 per email'):'No payer was found',claimType:field==='price'?'FACT':'NEGATIVE_EXISTENCE'};
 const baseVal=field==='price'?claim.claim:claim.claim;
 const seed=(f,kind,value,basis=null,p='p',owner=kind==='PERSON'?'person':'BRAIN',updated='old')=>dbs.prepare('INSERT OR REPLACE INTO cash_card_facts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run('fact_'+f,p,'o',f,kind,value,kind==='EVIDENCE'?claim.id:null,null,basis,null,null,owner,'old',updated);
 seed(field,opts.initialKind??'EVIDENCE',baseVal,null,opts.foreignFact?'other':'p');
 if(opts.dependent)seed(opts.dependent,'RECOMMENDATION','earlier recommendation','claim_legacy',opts.foreignDependent?'other':'p');
 if(opts.proof && opts.dependent){
   const rec=dbs.prepare('SELECT * FROM cash_card_facts WHERE field=?').get(opts.dependent);
   const fact={id:rec.id,projectId:rec.project_id,opportunityId:rec.opportunity_id,field:rec.field,kind:rec.kind,value:rec.value,claimId:rec.claim_id,needId:rec.need_id,basis:rec.basis,assumptions:rec.assumptions,uncertainty:rec.uncertainty,decidedBy:rec.decided_by,createdAt:rec.created_at,updatedAt:rec.updated_at};
   const detail={projectionOwnership:opts.legacy?'OLD':'RAW_EDIT_EVENT_V1',rawEditIds:[],projections:[{fact,column:opts.dependent==='nextAction'?'next_action':'offer_scope',value:opts.badRaw?'different':'earlier recommendation'}]};
   for(let i=0;i<(opts.duplicate?2:1);i++)dbs.prepare('INSERT INTO events(kind,detail) VALUES(?,?)').run('CASH_TERMS_PROPOSED',JSON.stringify(detail));
 }
 let race=opts.race,locks=[],depth=0,refreshes=0;
 const opening=()=>{const row=dbs.prepare('SELECT * FROM cash_opportunities').get();return {id:row.id,projectId:row.project_id,currency:row.currency,priceCents:row.price_cents,payer:row.payer,state:row.state}};
 const db={dialect:opts.pg?'postgres':'sqlite',all:async(sql,args=[])=>{if(sql.includes('FOR UPDATE')){locks.push({sql,args,depth});return []}return dbs.prepare(sql).all(...args)},run:async(sql,args=[])=>{
   if(opts.lostClear&&sql.startsWith('UPDATE cash_opportunities'))return {changes:0};
   if(opts.casRace&&sql.includes('DELETE FROM cash_card_facts')&&sql.includes("kind = 'EVIDENCE'")){
     seed(field,'EVIDENCE',baseVal+' correction',null,'p','BRAIN','new');
   }
   return {changes:Number(dbs.prepare(sql).run(...args).changes)};
 },transaction:async fn=>{if(race){if(race==='person')seed(field,'PERSON',String(typed));if(race==='newer')seed(field,'EVIDENCE',baseVal+' corrected',null,'p','BRAIN','new');if(race==='currency')dbs.prepare('UPDATE cash_opportunities SET currency=?').run('EUR');if(race==='project')dbs.prepare('UPDATE cash_opportunities SET project_id=?').run('other');if(race==='differentRaw')dbs.prepare('UPDATE cash_opportunities SET '+col+'=?').run(field==='price'?8:'Other payer');if(race==='nullRaw')dbs.exec('UPDATE cash_opportunities SET '+col+'=NULL');if(race==='sameRateChanged'){claim.claim=field==='price'?'$0.01 to $0.05 per item':'No buyer was found'}if(race==='claimChanged'){claim.claim=field==='price'?'$0.01 total':'Buyer found';claim.claimType='FACT'}race=null}dbs.exec('BEGIN');depth++;try{const v=await fn();dbs.exec('COMMIT');return v}catch(e){dbs.exec('ROLLBACK');throw e}finally{depth--}}};
 const deps={getCashMode:async()=>({}),listOpportunities:async()=>[opening()],finishedDivePackets:async()=>[],refreshPositionEvidence:async()=>{refreshes++},getDb:()=>db,getOpportunity:async()=>opening(),getClaim:async()=>({...claim}),recordCashEvent:async e=>{if(opts.failEvent)throw Error('receipt failure');dbs.prepare('INSERT INTO events(kind,detail) VALUES(?,?)').run(e.kind,JSON.stringify(e.detail))},
 cashEventsOfKind:async(id,kind)=>dbs.prepare('SELECT * FROM events WHERE kind=?').all(kind).map(e=>({id:String(e.id),projectId:'p',opportunityId:'o',actorRef:'BRAIN',detail:JSON.parse(e.detail)})),
 portfolioNow:()=> 'fixed-clock',buildUpdate:patch=>{const keys=Object.keys(patch).filter(k=>patch[k]!==undefined);return {clause:keys.map(k=>k+' = ?').join(', '),values:keys.map(k=>patch[k])}},ABSENCE_IS_NOT_AN_ANSWER:new Set(['payer']),FIELD_BY_LANE:{payer:'payer'},COLUMN:{payer:'payer',price:'price_cents',offer:'offer_scope',exposure:'peak_funding_cents',nextAction:'next_action'}};
 const api=new Function(...Object.keys(deps),tr.outputText)(...Object.values(deps));
 const snapshot=opening();return {update:patch=>api.updateOpportunity('o',patch),transition:nextAction=>api.transitionOpportunity({id:'o',from:['DISCOVERED'],to:'EVIDENCE_CARD',nextAction}),offerRaw:()=>dbs.prepare('SELECT offer_scope AS v FROM cash_opportunities').get().v,apply:()=>api.applyValidationAnswers('p'),refreshes:()=>refreshes,call:()=>field==='price'?api.withdrawPricesReadFromARate('p',snapshot):api.withdrawAbsencesWrittenAsAnswers('p',snapshot),fact:(f=field)=>dbs.prepare('SELECT * FROM cash_card_facts WHERE field=?').get(f),raw:()=>dbs.prepare('SELECT '+col+' AS raw FROM cash_opportunities').get().raw,events:()=>dbs.prepare('SELECT * FROM events').all(),withdrawals:()=>dbs.prepare("SELECT * FROM events WHERE kind='CASH_CARD_FACT_WITHDRAWN'").all(),typed,locks,close:()=>dbs.close()};
}
let pass=0,fail=0;async function test(name,field,opts,fn){const h=fixture(field,opts);try{await fn(h);console.log('PASS',name);pass++}catch(e){console.log('FAIL',name,e.message);fail++}finally{h.close()}}
const held=async h=>{await h.call();assert(h.fact());assert.equal(h.events().length,0)};
(async()=>{
 for(const field of ['price','payer']){
  await test(field+' actual false-answer correction with uniquely owned dependent',field,{dependent:'offer',proof:true},async h=>{await h.call();assert(!h.fact());assert(!h.fact('offer'));assert.equal(h.offerRaw(),null);assert.equal(h.withdrawals().length,1);assert.equal(JSON.parse(h.withdrawals()[0].detail).withdrawnProjections[0].receiptId,'1');await h.call();assert.equal(h.withdrawals().length,1)});
  for(const flag of ['legacy','badRaw','duplicate'])await test(field+' holds '+flag,field,{dependent:'offer',proof:true,[flag]:true},async h=>{await h.call();assert(h.fact());assert(h.fact('offer'));assert.equal(h.offerRaw(),'earlier recommendation');assert.equal(h.withdrawals().length,0)});
  await test(field+' identical generic raw setter invalidates unique receipt',field,{dependent:'offer',proof:true},async h=>{await h.update({offer_scope:'earlier recommendation'});assert.equal(h.events().filter(e=>e.kind==='CASH_PROJECTION_RAW_EDITED').length,1);await h.call();assert(h.fact());assert(h.fact('offer'));assert.equal(h.withdrawals().length,0)});
  await test(field+' away then back generic raw setter',field,{dependent:'offer',proof:true},async h=>{await h.update({offer_scope:'other'});await h.update({offer_scope:'earlier recommendation'});assert.equal(h.events().filter(e=>e.kind==='CASH_PROJECTION_RAW_EDITED').length,2);await h.call();assert(h.fact());assert.equal(h.withdrawals().length,0)});
  await test(field+' identical transition nextAction invalidates receipt',field,{dependent:'nextAction',proof:true},async h=>{assert(await h.transition('earlier recommendation'));assert.equal(h.events().filter(e=>e.kind==='CASH_PROJECTION_RAW_EDITED').length,1);await h.call();assert(h.fact());assert.equal(h.withdrawals().length,0)});
  await test(field+' unrelated nonprojected write preserves proof',field,{dependent:'offer',proof:true},async h=>{await h.update({state:'EVIDENCE_CARD'});await h.call();assert(!h.fact());assert.equal(h.withdrawals().length,1)});
  await test(field+' marker append fails and transaction rolls back',field,{dependent:'offer',proof:true,failEvent:true},async h=>{await assert.rejects(h.update({offer_scope:'other'}),/receipt failure/);assert.equal(h.offerRaw(),'earlier recommendation');assert.equal(h.events().length,1)});
  await test(field+' withdrawal append failure rolls back both primary/dependent',field,{dependent:'offer',proof:true,failEvent:true},async h=>{await assert.rejects(h.call(),/receipt failure/);assert(h.fact());assert(h.fact('offer'));assert.equal(h.offerRaw(),'earlier recommendation');assert.equal(h.raw(),h.typed)});
 }
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
