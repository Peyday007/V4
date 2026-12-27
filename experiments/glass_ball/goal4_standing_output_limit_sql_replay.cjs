const fs=require('fs'),ts=require('typescript'),assert=require('node:assert/strict');
const {DatabaseSync}=require('node:sqlite');
const [path,observations,mode]=process.argv.slice(2);
const raw=fs.readFileSync(path,'utf8'), rows=JSON.parse(fs.readFileSync(observations,'utf8'));
const tree=ts.createSourceFile('source.ts',raw,ts.ScriptTarget.Latest,true);
const wanted=new Set(['diagnoseThroughput','standingOutputLimits','routeOfReason','routeFailingNow','gpuPodReading','readPodRows']);
const source=tree.statements.filter(s=>ts.isFunctionDeclaration(s)&&wanted.has(s.name?.text)).map(s=>s.getText(tree)).join('\n');
const js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const db=new DatabaseSync(':memory:');
db.exec('CREATE TABLE bin_events (id TEXT PRIMARY KEY, event_type TEXT NOT NULL, at TEXT NOT NULL, workload_class TEXT, work_item_id TEXT, outcome TEXT, reason TEXT, measures TEXT NOT NULL)');
const insert=db.prepare('INSERT INTO bin_events VALUES (?,?,?,?,?,?,?,?)');
for(const [i,r] of rows.entries())insert.run('event-'+i,'FREE_LANE_ITEM',r.at,'RESEARCH_FRAGMENT',r.work_item_id,r.outcome,r.reason,r.measures);
// Exact real traces have only no-JSON reasons. Fail loudly if another cause
// slips into the paired test so the local minimal cause stub cannot lie.
const causeOfReason=reason=>{assert(!/model call failed/.test(reason??''));return null;};
const calls=[];const wrap={all:async(sql,args)=>{calls.push(sql);return db.prepare(sql).all(...args);},get:async(sql,args)=>{calls.push(sql);return db.prepare(sql).get(...args);}};
const moduleObj={exports:{}};
new Function('exports','module','getDb','n','isRunpodSlot','causeOfReason','ROUTE_RECENT_MS',js)(moduleObj.exports,moduleObj,()=>wrap,x=>Number(x??0)||0,()=>false,causeOfReason,1800000);
(async()=>{
 const now=Date.parse(rows[2].at),late=Date.parse('2026-12-27T22:02:04.121Z'), since='2026-12-27T16:00:00.000Z';
 const before=await moduleObj.exports.diagnoseThroughput(since,now);
 // Cross-workload and future copies are irrelevant to the new bounded read;
 // their no-JSON reason cannot manufacture an existing provider failure.
 for(let i=0;i<3;i++){const r=rows[i];insert.run('foreign-'+i,'FREE_LANE_ITEM',r.at,'RESEARCH_VERIFY',r.work_item_id+'-foreign',r.outcome,r.reason,r.measures);}
 const foreign=await moduleObj.exports.diagnoseThroughput(since,now);
 const after=await moduleObj.exports.diagnoseThroughput(since,late);
 const result={before:before.standingOutputLimits??[],foreign:foreign.standingOutputLimits??[],after:after.standingOutputLimits??[],ordinaryPrimary:[before.primary,foreign.primary,after.primary],boundedQueries:calls.filter(sql=>sql.includes('LIMIT 5001')).length};
 console.log(JSON.stringify(result,null,2));
 if(mode==='green'){
   assert.equal(result.before.length,1);assert.equal(result.before[0].generations,3);
   assert.deepEqual(result.foreign,result.before);assert.deepEqual(result.after,[]);
   assert.deepEqual(result.ordinaryPrimary,[null,null,null]);assert.equal(result.boundedQueries,3);
 }
})().catch(e=>{console.error(e);process.exitCode=1});
