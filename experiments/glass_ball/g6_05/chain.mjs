// Node 24. Exercise only the known joint projection. No database or external actions.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
const get=(name,expected)=>{
  const data=readFileSync(resolve(process.argv[2], 'server/services',name));
  assert.equal(createHash('sha1').update('blob '+data.length+'\0').update(data).digest('hex'), expected);
  return data.toString('utf8');
};
const plan=get('goals/plan.ts','4bafbaf304c3500d7acbeb3baed637b7cb1e6613');
const model=get('planning/revisionModel.ts','4586c62a0cba083b59389cc00321427edbabfba2');
function part(s,a,b) {
  const from=s.indexOf(a),to=s.indexOf(b,from+1);
  assert.ok(from>=0 && to>from);
  return s.slice(from,to);
}
const source=part(plan,'export function arrangementsFresh(', 'export function arrangementContribution(');
const call=part(model,'const arrangements = ids.some(', 'const model = await composeGoalModel(')
  .replace("await import('../goals/plan.ts')",'{goalArrangements}');
const code=stripTypeScriptTypes(source.replaceAll('export ','')+'\nasync function read(ids,goal,target){'+call+'return arrangements;}',{mode:'transform'});
const goal={id:'g'},target={daysLeft:3,remainingCents:10,projectId:'project'};
const active={demand:{name:'buyers'},precedent:{opportunityId:'owned'}};
const other={demand:{name:'other'},precedent:{opportunityId:'unrelated'}};
import {DatabaseSync} from 'node:sqlite';
function libraryFixture() {
const pins = { construct:'d1819a496629be7ee575ea090e9b593435b18ea3',
  arrangementLibrary:'5cbaf6d642be18f02a9678cd75fca94ce639a1c8', properties:'05da5acff639b9e1181a9548cf209772f75b98f0' };
function source(name) {
  const bytes=readFileSync(join(process.argv[3],name+'.ts'));
  assert.equal(createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex'),pins[name],name);
  return bytes.toString();
}
const c=source('construct'), l=source('arrangementLibrary'), p=source('properties');
const line=(src,key)=>{const found=src.split('\n').filter(x=>x.includes(key));assert.equal(found.length,1,key);return found[0]};
const fn=(src,name)=>{
  const start=src.indexOf(line(src,'function '+name));
  const end=src.indexOf('\n}',start);
  assert.ok(start>=0 && end>start);
  return src.slice(start,end+2);
};
const call=line(c,'await libraryFor(input.projectId, input.goalId);').trim();
const body=[line(c,'const norm ='),line(c,'export const BRAIN_CAPABILITY_PATH ='),
  fn(p,'defaultDesign('),fn(p,'designKey('),...['digestOf(','partPath(','legacyCapabilityPath(','identityPath(',
    'arrangementSignature(','canonicalSignature(','libraryFor('].map(x=>fn(c,x)),fn(l,'resignArrangements<')]
  .join('\n').replace(/^export /gm,'').replaceAll('await import(','await fixtureModule(');
const db=new DatabaseSync(':memory:');
db.exec('CREATE TABLE monetization_paths(id TEXT PRIMARY KEY, project_id TEXT, design_signature TEXT, updated_at TEXT);');
const written=[];
const getDb=()=>({run(sql,args){
  assert.match(sql,/^UPDATE monetization_paths SET design_signature = \?, updated_at = \?/);
  const result=db.prepare(sql).run(...args);
  written.push({id:args[2],changes:result.changes});
  return result;
}});
const fixed='2026-12-30T00:00:00.000Z', prior='2026-11-01T00:00:00.000Z';
class Clock extends Date {constructor(){super(fixed)}}
const row=id=>db.prepare('SELECT * FROM monetization_paths WHERE id=?').get(id);
const page=async(projectId,after)=>{
  assert.equal(after,null);
  return db.prepare('SELECT * FROM monetization_paths WHERE project_id=? ORDER BY id').all(projectId)
    .map(r=>({pathId:r.id,signature:r.design_signature,updatedAt:r.updated_at,verdict:{verdict:'CONFIRMED'},
      evaluatedCount:1,lastComposedAt:prior,design:{arrangement:stored.get(r.id)}}));
};
const fixtureModule=async name=>{
  if(name==='./arrangementLibrary.ts')return {resignArrangements:api.resignArrangements};
  assert.equal(name,'../../repos/monetization.ts');
  return {ARRANGEMENT_PAGE:100,constructedArrangementsPage:page,recentLeaderSignatures:async()=>[old]};
};
const api=Function('getDb','createHash','fixtureModule','Date',stripTypeScriptTypes(body,{mode:'transform'})+
  '\nreturn {libraryFor,resignArrangements,arrangementSignature,defaultDesign,digestOf,designKey,partPath,legacyCapabilityPath}')(getDb,createHash,fixtureModule,Clock);
const design=api.defaultDesign('PRODUCE'),demand={name:'Example buyers',from:'BUYER_TYPE',path:'BUYER_TYPE:example'},
  supply={name:'Example deliverable',from:'CAPABILITY'},need=null;
const canonical=api.arrangementSignature(design,demand,need,supply);
const old=api.digestOf(['arrangement/v1',api.designKey(design),api.partPath(demand),api.partPath(need),
  api.legacyCapabilityPath(['Example deliverable'])].join('|'));
assert.notEqual(old,canonical);
const stored=new Map();
function insert(id,project,signature) {
  db.prepare('INSERT INTO monetization_paths VALUES(?,?,?,?)').run(id,project,signature,prior);
  stored.set(id,{design,demand,need,supply,signature,composedUnder:'composition-'+id});
}
insert('legacy','project',old);
insert('other','elsewhere',old);
const before={...row('legacy')};

  return {api,db,written,row,old,canonical,before};
}
const lib=libraryFixture();
function graphFixture() {
function pin(path, oid) {
  const b = readFileSync(path);
  assert.equal(createHash('sha1').update('blob ' + b.length + '\0').update(b).digest('hex'), oid);
  return b.toString();
}
const construct = pin(join(process.argv[3],'construct.ts'), 'd1819a496629be7ee575ea090e9b593435b18ea3');
const graph = pin(process.argv[4], 'b8a29e69cd76eecd6b63cdb80a29b3e6acc5a33c');
const slice = (a,b) => construct.split('\n').slice(a-1,b).join('\n');
// Native constructArrangements, graph reports, graphPass, constructFromGraph and the entire graph implementation.
const source = [graph.replace(/^import .*;$/gm,''),slice(755,960),slice(1414,1431),slice(3480,3525)].join('\n').replace(/^export /gm,'');
const body = stripTypeScriptTypes(source,{mode:'transform'}).replace(/\bimport\(/g,'forbidImport(');
let pass = 0;
const reads = [], violations = [];
const now = new Date('2026-12-29T12:00:00.000Z');
const clock = n => new Date(now.getTime()+n*1000).toISOString();
function refuse(value) { violations.push(String(value)); throw Error('Unexpected external call'); }
const db = new Proxy({async all(sql, args) {
  if (!/^\s*SELECT\b/i.test(sql)) return refuse(sql);
  if (sql.includes('FROM feed_detections')) {
    reads.push('detections');
    assert.deepEqual(args, pass === 1 ? [] : [clock(pass-1),clock(pass-1),'d1']);
    return [{id:'d1',rule_id:'job',group_key:'one',label:'cluster',entity_key:'employer',category:'transport',
      member_ids:'["member"]',source_urls:'[]', mode:pass === 2 ? 'SHADOW' : 'ACTIVE', updated_at:clock(pass),
      window_from:clock(-100),window_to:clock(0)}];
  }
  if (sql.includes('SELECT id, source FROM feed_items')) {
    reads.push('sources'); return [{id:'member', source:'fixture'}];
  }
  if (sql.includes('FROM feed_items')) {
    reads.push('items');
    if (pass === 3) throw Error('fixture item read failed');
    return [];
  }
  return refuse(sql);
}}, {get: (t,k) => Object.hasOwn(t,k) ? t[k] : refuse(k)});
const empty = () => [], skip = () => {};
// Unrelated input/reconstruction services are held constant to exercise the memo path.
const deps = {
  createHash, getDb: () => db, CODE_SIGNAL_SOURCE:'derived', PARTNER_OFFER_WORDING:/test/,
  targetProperties:empty, listNodes:empty, listOpportunities:empty, cardFactsForProject:empty,
  shownWorkingIn:()=>new Set(), BRAIN_MAP_BELOW:3, brainMapNodes:()=>null, claimsByIds:empty,
  addSignalDemand:skip, heldPrecedents:()=>new Map(), heldEvidence:()=>({}), paidForParts:empty,
  libraryFor:lib.api.libraryFor, rotationWindow:()=>0,
  decisionOrder:()=>0, addGraphParts:skip, leverInputs:()=>({}), leverageConstraints:()=>({}),
  constructionMemo:new Map(), constructionReports:new Map(), CONSTRUCTION_MEMO_MS:1800000, CONSTRUCTION_MEMO_MAX:8,
  MAX_REVERSE:4, INLINE_COMPOSITIONS:24, YIELD_EVERY_MS:25, dropStale:skip, selectCandidates:()=>({considered:0,selected:[]}),
  reuseFor:empty, compositionPlan:empty, composeConstruction:empty, forbidImport:refuse,
};
const api = new Function(...Object.keys(deps),body+'\nreturn {constructArrangements,lastGraphConstruction,lastEventGraphSync,currentEventGraph,processGraph};')(...Object.values(deps));

  return {now,reads,violations,build:async input=>{pass++;return api.constructArrangements(input)}};
}
const graph=graphFixture();
const run=async (label,kind,ids=['arr_fixture'],daysLeft=3)=>{
  const log=[],cache=new Map(), priorWrites=lib.written.length;
  if(kind!=='cold')cache.set('g',{at:Date.now(),composedAt:Date.now()-(kind==='expired'?660000:0),arrangements:[active,other]});
  const deps={
    lastArrangements:cache, ARRANGEMENTS_FRESH_MS:600000, planTrace:()=>()=>{},
    goalRoutePrefix:id=>id,liveOpeningsWithRecordPrefix:async()=>1,
    opportunitiesWithRecordPrefix:async()=>[{id:'owned'}],namesABuyerPopulation:()=>true,
    constructionInputFor:async()=>({projectId:'project',goalId:'g',daysLeft:3,capitalCeilingCents:0,delivers:[],currency:'USD',now:graph.now}),
    constructArrangements:async input=>{log.push('construct');return graph.build(input)},
    rememberArrangements:async()=>log.push('remember'),notePlanEffects:async()=>log.push('effects'),
  };
  const fn=Function(...Object.keys(deps),code+'\nreturn read;')(...Object.values(deps));
  const rows=await fn(ids,goal,{...target,daysLeft});
  const eligible=ids[0].startsWith('arr_') && daysLeft>0;
  assert.deepEqual(rows,eligible&&kind==='fresh'?[active]:[]);
  assert.deepEqual(log,eligible && kind!=='fresh'?['construct','remember','effects']:[]);
  return {label,returned:rows.length,calls:log,sqlUpdates:lib.written.length-priorWrites};
};

const cold=await run('first legacy read','cold');
const after={...lib.row('legacy')};
assert.equal(cold.sqlUpdates,1);
assert.equal(after.design_signature,lib.canonical);
assert.notEqual(lib.before.updated_at,after.updated_at);
const expired=await run('expired after first read','expired');
const fresh=await run('fresh outer cache','fresh');
const ordinary=await run('ordinary opening','cold',['opening']);
const past=await run('past due','cold',['arr_fixture'],0);
assert.deepEqual(lib.written,[{id:'legacy',changes:1}]);
assert.equal(lib.row('other').design_signature,lib.old);
assert.equal(graph.reads.length,6);
assert.deepEqual(graph.violations,[]);
lib.db.close();
console.log(JSON.stringify({cases:[cold,expired,fresh,ordinary,past],
  signatureChanged:true,updatedTimeChanged:true,graphSelects:graph.reads.length,
  scope:'Exact caller expression, arrangements, constructor, library, graph and in-memory UPDATE. Controlled inputs, empty ranking, instrumented outer effects.'},null,2));
