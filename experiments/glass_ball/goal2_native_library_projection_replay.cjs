/** Actual goal-read receipt plus exact TypeScript index path, with controlled
 * repository IO. PG SQL is inspected but not executed here; the native DB test
 * in the handoff must exercise both dialects before release. */
const fs=require('fs'),assert=require('assert/strict'),crypto=require('crypto'),ts=require('typescript');
const file=p=>fs.readFileSync(p,'utf8'),sha=s=>crypto.createHash('sha256').update(s).digest('hex'),blob=s=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
function compile(src,path){
 const tree=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);assert.equal(tree.parseDiagnostics.length,0,path);
 const out=ts.transpileModule(src,{fileName:path,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 assert.equal(out.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0,path);return out.outputText;
}
function extract(src,path,names,exportNames=[]){
 const sf=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);
 return sf.statements.filter(n=>names.includes(n.name?.text)||n.declarationList?.declarations.some(d=>names.includes(d.name?.text))).map(n=>n.getText(sf)).join('\n')+
 '\n'+exportNames.map(n=>'exports.'+n+'='+n+';').join('\n');
}
function load(src,path,globals={},deps={}){
 const e={};new Function('exports','require',...Object.keys(globals),compile(src,path))(e,p=>{assert.ok(p in deps,'unexpected '+p);return deps[p]},...Object.values(globals));return e;
}
const [baseM,baseC,nextM,nextC,properties,actual,nativeTest]=process.argv.slice(2).map(file);
assert.equal(blob(baseM),'fc66f4d0058b4f50f45c0aeafe79d8166ca46c7b');
assert.equal(blob(baseC),'d1819a496629be7ee575ea090e9b593435b18ea3');
assert.equal(blob(properties),'05da5acff639b9e1181a9548cf209772f75b98f0');
assert.equal(sha(actual),'f80afbf4699f2d5fc1d62ae716d00b3c7123175ef9aad1da2227fee49c6db5de');
assert.match(actual,/INTEGRITY wst_5e3a85b8ae854e2a9cc4 ERROR the plan read did not finish within 360s/);
const stages=[...actual.matchAll(/trace construct \+(\d+)ms \(\d+ms\) construction library indexed/g)].map(m=>Number(m[1]));
assert.ok(stages.includes(195441));
for(const [s,p] of [[baseM,'monetization.ts'],[baseC,'construct.ts'],[nextM,'monetization-new.ts'],[nextC,'construct-new.ts'],[nativeTest,'test-new.ts']])compile(s,p);
const prop=load(extract(properties,'properties.ts',['designKey']),'props.ts');
const fields=['signature','composedUnder','design','demand','need','supply'];
const size=x=>Buffer.byteLength(JSON.stringify(x));
const baseRows=[];
const row=(i,doc,extra={})=>({id:'mpx_'+String(i).padStart(6,'0'),project_id:'target',design_signature:'sig-'+i,created_at:'2026-11-'+String(1+Math.floor(i/500)).padStart(2,'0')+'T00:00:00Z',updated_at:'2026-12-01T00:00:00Z',last_composed_at:'2026-12-01T00:00:00Z',evaluated_count:i%8,research_verdict:i%17===0?'REFUTED':i%23===0?'CONFIRMED':null,verdict_inputs_digest:'digest-'+i,verdict_round_id:null,verdict_at:null,inputs_digest:'digest-'+i,design_json:doc,...extra});
const padding='x'.repeat(7360);
const design={base:'SERVICE_FEE',funding:'NONE',aggregation:'SINGLE',repeat:'ONCE'};
const part={from:'INDUSTRY_MAP',name:'Independent clinics',path:'BUYER_TYPE:clinic'};
for(let i=0;i<9908;i++){
 const d={version:1,arrangement:{signature:'sig-'+i,composedUnder:'under-'+i,label:padding,design,demand:part,supply:{from:'INDUSTRY_MAP',name:'supplier'},need:null}};
 if(i===6)d.arrangement.supply={from:'CAPABILITY',name:'old list',path:'CAPABILITY:old list'};
 if(i===7)d.arrangement.supply={from:'CAPABILITY',name:'other list'};
 if(i===8)d.arrangement.composedUnder='under-9'; // last reuse wins
 if(i===10)d.arrangement.composedUnder=17;
 if(i===11)delete d.arrangement.signature;
 const doc=i===507?'{bad json':i===508?'{"arrangement":{"signature":"wrong","signature":"sig-508","composedUnder":"dup"}}':i===509?'{"arrangement":{"signature":null,"composedUnder":null}}':i===510?'{"arrangement":{"signature":"sig-510","composedUnder":"\\u0000"}}':i===511?'{"arrangement":[1,2]}':JSON.stringify(d);
 baseRows.push(row(i,doc));
}
baseRows.push(row(9999,'{}',{project_id:'other'}),row(10000,'{}',{design_signature:null}));
const clean=x=>JSON.parse(JSON.stringify(x));
function make(m,c,{version='160000',dialect='postgres',failPage=false,empty=false}={}){
 const rows=baseRows.map(x=>({...x})),meter={calls:0,versionReads:0,pages:0,projected:0,bytes:0},leaders=['sig-4','sig-6','sig-4','unseen'];
 const db={dialect,
  get:async(sql)=>{assert.match(sql,/current_setting\('server_version_num'\)/);meter.versionReads++;return{version}},
  all:async(sql,params)=>{
   meter.calls++;meter.pages++;if(failPage)throw Error('controlled DB read failed');
   const proj=sql.includes('pg_input_is_valid');
   if(proj){
    meter.projected++;
    assert.match(sql,/WITH page AS MATERIALIZED/);assert.match(sql,/parsed AS MATERIALIZED/);
    assert.match(sql,/WHERE key IN \('signature', 'composedUnder', 'design', 'demand', 'need', 'supply'\)/);
    assert.match(sql,/ELSE design_json END AS design_json/);
   }
   assert.match(sql,/project_id = \? AND design_signature IS NOT NULL/);
   const tuple=sql.includes('(created_at, id) > (?, ?)');
   const p=params[0],limit=params.at(-1),after=params.length>2?[params[1],params[tuple?2:3]]:null;
   const page=(empty?[]:rows).filter(r=>r.project_id===p&&r.design_signature!==null&&(!after||r.created_at>after[0]||r.created_at===after[0]&&r.id>after[1])).sort((a,b)=>a.created_at.localeCompare(b.created_at)||a.id.localeCompare(b.id)).slice(0,limit).map(r=>({...r}));
   // Controlled driver: model the six-key SQL projection, including raw
   // fallback. No PG server or PG parser is involved.
   if(proj)for(const r of page){try{const d=JSON.parse(r.design_json),a=d?.arrangement;
    if(a&&typeof a==='object'&&!Array.isArray(a)&&!r.design_json.includes('\\u0000'))r.design_json=JSON.stringify({arrangement:Object.fromEntries(fields.filter(k=>Object.hasOwn(a,k)).map(k=>[k,a[k]]))});
   }catch{}}
   meter.bytes+=page.reduce((s,r)=>s+Buffer.byteLength(r.design_json),0);return page;
  }};
 const repo=load(extract(m,'m.ts',['parseDesign','parsePosition','mapArrangement','ARRANGEMENT_PAGE','constructedArrangementsPage','arrangementIndexReader']),'m.ts',{getDb:()=>db});
 repo.recentLeaderSignatures=async()=>leaders;
 const resign=async(projectId,all,target)=>{
  // Controlled repository behavior: no mutations on a collision, one
  // deterministic winner for each unoccupied signature, same on both sides.
  const held=new Set(all.map(x=>x.signature)),w=new Map(),groups=new Map();
  for(const r of all){const to=target(r);if(to===r.signature||held.has(to))continue;groups.set(to,[...(groups.get(to)||[]),r]);}
  for(const [to,group] of groups){const chosen=group.sort((a,b)=>Number(b.verdict!==null)-Number(a.verdict!==null)||b.evaluatedCount-a.evaluatedCount||b.updatedAt.localeCompare(a.updatedAt)||a.pathId.localeCompare(b.pathId))[0];w.set(chosen.pathId,to)}
  return w;
 };
 const con=load(extract(c,'c.ts',['norm','digestOf','partPath','identityPath','BRAIN_CAPABILITY_PATH','arrangementSignature','canonicalSignature','libraryFor'],['libraryFor']),'c.ts',{createHash:crypto.createHash,designKey:prop.designKey},{'../../repos/monetization.ts':repo,'./arrangementLibrary.ts':{resignArrangements:resign}});
 return {repo,con,meter};
}
(async()=>{
 const a=make(baseM,baseC),b=make(nextM,nextC);
 const old=await a.con.libraryFor('target','goal'),next=await b.con.libraryFor('target','goal');
 assert.deepEqual(next,old,'known/reuse/leader selection changes');
 assert.equal(old.reusable.get('under-9'),'mpx_000009');
 assert.equal(old.reusable.get('dup'),'mpx_000508');
 assert.equal(old.reusable.has('under-507'),false);
 assert.equal(old.reusable.has('under-10'),false);
 assert.equal(b.meter.pages,a.meter.pages);
 const controls=[];
 for(const opts of [{version:'150010'},{dialect:'sqlite'},{version:'malformed'},{empty:true}]){
  const x=make(baseM,baseC,opts),y=make(nextM,nextC,opts);
  assert.deepEqual(await x.con.libraryFor('target','goal'),await y.con.libraryFor('target','goal'));
  if(!opts.empty){assert.equal(x.meter.bytes,y.meter.bytes);assert.equal(y.meter.projected,0)}
  controls.push(opts);
 }
 await assert.rejects(make(nextM,nextC,{failPage:true}).con.libraryFor('target','goal'),/controlled DB read failed/);
 const receipt={protocol:'goal2_native_library_projection_replay_v1',mode:'controlled exact TS source and mocked repository IO, SQL projection emulation only',actualReceiptSha256:sha(actual),actualStageMs:stages,actualAggregateMs:stages.reduce((a,b)=>a+b,0),old:a.meter,next:b.meter,known:old.known.length,reusable:old.reusable.size,held:old.held,controls,actualPostgresExecution:false,baselineM:blob(baseM),baselineC:blob(baseC),proposedM:blob(nextM),proposedC:blob(nextC)};
 console.log(JSON.stringify(receipt,null,2));
 assert.ok(b.meter.bytes<a.meter.bytes/10,'whole-library design transport was not reduced by 90%');
 assert.equal(b.meter.versionReads,1);
 assert.equal(b.meter.projected,b.meter.pages);
})().catch(e=>{console.error(e);process.exitCode=1});
