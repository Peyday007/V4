/** Exact packet report read and render projection, against SQLite.
 * Usage: node runner report.ts workQueue.ts workflow.yml observations.json red|green
 * TYPESCRIPT_MODULE may name an installed TypeScript module. No network or DB writes outside memory.
 */
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {DatabaseSync}=require('node:sqlite');
const ts=require(process.env.TYPESCRIPT_MODULE || 'typescript');
const [reportFile,queueFile,workflowFile,obsFile,mode]=process.argv.slice(2);
const report=fs.readFileSync(reportFile,'utf8'), queue=fs.readFileSync(queueFile,'utf8'), workflow=fs.readFileSync(workflowFile,'utf8');
const input=JSON.parse(fs.readFileSync(obsFile,'utf8'));
const blob=s=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');
assert.equal(blob(queue),'c601485325616e8e2d8a7fe0752b13bb644f6a98');
assert.equal(blob(workflow),'e534c95d703b283a671da82b65cef8b351644a1c');
const base='925f597de6c915fae7bb657aa813fe6186f093bb', fixed='a967a34cff0318e638080138e6bb61b7a83050d7';
assert.ok([base,fixed].includes(blob(report)));
const isFixed=blob(report)===fixed;
const parse=(s,name)=>ts.createSourceFile(name,s,ts.ScriptTarget.Latest,true,ts.ScriptKind.TS);
const qAst=parse(queue,'workQueue.ts'), rAst=parse(report,'packet-report.ts');
assert.equal(rAst.parseDiagnostics.length,0);
function fn(ast,name){const n=ast.statements.find(n=>ts.isFunctionDeclaration(n)&&n.name?.text===name);assert.ok(n,name);return n.getText(ast).replace(/^export /,'');}
const claimableDecl=qAst.statements.find(s=>ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(qAst)==='CLAIMABLE_SQL'));
assert.ok(claimableDecl);
const claimable=claimableDecl.getText(qAst).replace(/^export /,'');
const begin=report.indexOf(isFixed?'  const workSampledAt = queueNow();':'  const items = await listWorkItemsForOrchestration(packet.id);');
const end=report.indexOf('  /*\n   * Why each finished item stopped',begin);
assert.ok(begin>=0&&end>begin);
const binStart=report.indexOf(isFixed?'    const stranded =':'    const deliverable =');
const binEnd=report.indexOf('\n  }\n\n  const claims',binStart);
assert.ok(binStart>=0&&binEnd>binStart);
const markerStart=report.lastIndexOf('  console.log(\n    `PACKET-REPORT: OK');
const markerEnd=report.indexOf('\n}',markerStart);
assert.ok(markerStart>=0&&markerEnd>markerStart);
const code=[claimable,fn(qAst,'mapWorkItem'),fn(qAst,'listWorkItemsForOrchestration'),
  'return (async()=>{',report.slice(begin,end),report.slice(binStart,binEnd),report.slice(markerStart,markerEnd),
  'return {live:live.length,ready:'+(isFixed?'queueReady':'live.length')+',ids:live.map(x=>x.id)};})();'].join('\n');
const transpiled=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.None},reportDiagnostics:true});
assert.equal((transpiled.diagnostics||[]).filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
const regex=workflow.match(/grep -Eq '([^']*\^PACKET-REPORT: OK[^']*)'/)?.[1];assert.ok(regex);
const guard=new RegExp(regex);
function actual(c){
 const l=c.lines.map(x=>x.slice(x.indexOf(' ')+1)), all=l.join('\n');
 assert.ok(all.includes('SERVING_REVISION '+c.serving_revision));
 const packet=l.find(x=>/^  id +orc_/.test(x)).match(/orc_\w+/)[0];
 const sample=l.find(x=>x.includes('producer queue receipts'));
 const now=sample.match(/sampled (\S+)$/)[1];
 assert.match(sample,/0 live omitted/);
 const terminal=l.find(x=>/^PACKET-REPORT: OK/.test(x));
 const marker=terminal.match(/^PACKET-REPORT: OK status=(\w+) claimable=(\d+) synth=(\d+) audits=(\d+) bytes=(\d+)$/);
 assert.ok(marker);
 const rows=[];
 for(let i=0;i<l.length;i++){
   const m=l[i].match(/^      producer queue (\w+) (\w+) · queue ready (yes|no) · created (\S+) · available (\S+)$/);
   if(!m)continue;
   const state=m[2]==='QUEUED_DELAYED'?'QUEUED':m[2]==='LEASED_EXPIRED'?'LEASED':m[2];
   if(!['QUEUED','LEASED'].includes(state)){assert.equal(m[3],'no');continue;}
   const visible=l.find(x=>x.startsWith('      RESEARCH_FRAGMENT '+m[1]+' '));
   const f=visible?.match(/attempt (\d+)\/(\d+)/);
   const lease=l.find(x=>x.startsWith('      producer lease '+m[1]+' item generation '))?.match(/expires (\S+)$/);
   assert.ok(f&&lease);
   rows.push({id:m[1],state,available_at:m[5],created_at:m[4],lease_expires_at:lease[1]==='—'?null:lease[1],attempt_count:Number(f[1]),max_attempts:Number(f[2]),orchestration_id:packet,expected_queue_ready:m[3]==='yes'});
 }
 assert.equal(rows.filter(r=>r.expected_queue_ready).length,c.expected_queue_ready);
 assert.equal(rows.filter(r=>['QUEUED','LEASED'].includes(r.state)).length,Number(marker[2]));
 return {name:'actual_'+c.run,packet,rows,now,status:marker[1],synth:Number(marker[3]),audits:Number(marker[4]),bytes:Number(marker[5]),expected:c.expected_queue_ready,live:Number(marker[2]),run:c.run};
}
const observations=input.map(actual);
const exemplar=observations.at(-1), p=exemplar.packet, t=exemplar.now;
const row={...exemplar.rows[0],expected_queue_ready:undefined};
const past='2026-12-27T19:00:00.000Z',future='2026-12-27T20:00:00.000Z';
function control(name,changes,ready,live,bin='READY'){
 return {...exemplar,name:'controlled_'+name,rows:[{...row,...changes}],expected:ready,live,bin,run:null};
}
const controls=[
 control('future_queued',{available_at:future},0,1),
 control('exhausted_queued',{attempt_count:2},0,1),
 control('active_lease',{state:'LEASED',lease_expires_at:future,attempt_count:1},0,1),
 control('expired_lease',{state:'LEASED',lease_expires_at:past,attempt_count:1},1,1),
 control('expired_exhausted_lease',{state:'LEASED',lease_expires_at:past,attempt_count:2},0,1),
 control('missing_lease_expiry',{state:'LEASED',lease_expires_at:null,attempt_count:1},0,1),
 control('terminal_succeeded',{state:'SUCCEEDED'},0,0),
 control('terminal_failed',{state:'FAILED'},0,0),
 control('ready_boundary',{available_at:t},1,1),
 control('lease_expiry_boundary',{state:'LEASED',lease_expires_at:t,attempt_count:1},1,1),
 control('wrong_packet',{orchestration_id:'orc_control_other'},0,0),
 control('terminal_bin_with_held_lease',{state:'LEASED',lease_expires_at:future,attempt_count:1},0,1,'COMPLETE'),
 control('terminal_bin_with_delayed_queue',{available_at:future},0,1,'FAILED'),
 {...exemplar,name:'controlled_mixed_packet',rows:[{...row},{...row,id:'controlled-delayed',available_at:future},{...row,id:'controlled-unrelated',orchestration_id:'orc_control_other'}],expected:1,live:2,run:null}
];
async function replay(c){
 const db=new DatabaseSync(':memory:');
 db.exec('CREATE TABLE work_items (id TEXT PRIMARY KEY, state TEXT, available_at TEXT, created_at TEXT, lease_expires_at TEXT, attempt_count INTEGER, max_attempts INTEGER, orchestration_id TEXT, priority INTEGER, work_type TEXT)');
 const ins=db.prepare('INSERT INTO work_items VALUES (?,?,?,?,?,?,?,?,?,?)');
 for(const r of c.rows)ins.run(r.id,r.state,r.available_at,r.created_at,r.lease_expires_at,r.attempt_count,r.max_attempts,r.orchestration_id,0,'RESEARCH_FRAGMENT');
 let queries=0;const logs=[];
 const read={all:async(sql,params)=>{queries++;assert.match(sql,/WHERE orchestration_id = \?/);return db.prepare(sql).all(...params)}};
 const parseJson=(x,fallback)=>{try{return JSON.parse(x)}catch{return fallback}};
 const packet={id:c.packet,status:c.status};
 const synth={length:c.synth},audits={length:c.audits},documentBytes=c.bytes,bin={state:c.bin||'READY'};
 const execute=new Function('getDb','queueNow','parseJson','packet','console','TERMINAL_BIN','bin','synth','audits','documentBytes',transpiled.outputText);
 let r;try{r=await execute(()=>read,()=>c.now,parseJson,packet,{log:s=>logs.push(String(s))},new Set(['COMPLETE','FAILED','CANCELLED']),bin,synth,audits,documentBytes)}finally{db.close()}
 const line=logs.find(x=>x.startsWith('  claimable now')), marker=logs.find(x=>x.startsWith('PACKET-REPORT: OK'));
 assert.equal(queries,1);assert.equal(r.live,c.live);assert.ok(guard.test(marker));
 assert.equal(Number(line.trim().split(/\s+/).at(-1)),r.ready);
 assert.equal(Number(marker.match(/claimable=(\d+)/)[1]),r.ready);
 const warn=logs.filter(x=>x.includes('nothing can be'));
 assert.equal(warn.length,['COMPLETE','FAILED','CANCELLED'].includes(c.bin)&&c.live>0?1:0);
 if(isFixed && warn.length)assert.match(warn[0],/unfinished item\(s\).*queue-ready/);
 return {name:c.name,actual_run:c.run,ready:r.ready,expected:c.expected,live:r.live,ids:r.ids,match:r.ready===c.expected,marker,warning:warn[0]||null,reads:queries};
}
(async()=>{
 const actual=await Promise.all(observations.map(replay)),controlled=await Promise.all(controls.map(replay));
 const result={report_blob:blob(report),queue_blob:blob(queue),workflow_blob:blob(workflow),observations_sha256:sha(fs.readFileSync(obsFile)),mode,actual,controlled,actual_matches:actual.filter(x=>x.match).length,controlled_matches:controlled.filter(x=>x.match).length,actual_scope:'complete observed producer live subset; no raw DB or commercial data',limitations:'controlled relational projection, not production read or full native integration. Queue readiness only, not claim/authority.'};
 console.log(JSON.stringify(result,null,2));
 if(mode==='green'){assert.ok([...actual,...controlled].every(x=>x.match));assert.ok(isFixed);}
 else if(mode==='red'){assert.ok(!isFixed);assert.equal(result.actual_matches,3);assert.ok(controlled.some(x=>!x.match));}
 else throw Error('red or green required');
})().catch(e=>{console.error(e);process.exitCode=1});
