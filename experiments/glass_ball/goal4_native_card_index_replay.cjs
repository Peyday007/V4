const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto'), ts=require('typescript');
const [tree,logFile,mode]=process.argv.slice(2);
const log=fs.readFileSync(logFile,'utf8');
assert.equal(crypto.createHash('sha256').update(log).digest('hex'),'918f52212c6340db0082a622a4c2725e2d4d6b624206c7ad7efac9317e8d2c05');
const read=rel=>fs.readFileSync(path.join(tree,rel),'utf8');
const source=read('server/repos/cashCardFacts.ts'), scope=read('server/repos/readScope.ts');
const ast=ts.createSourceFile('cashCardFacts.ts',source,ts.ScriptTarget.Latest,true);
const names=new Set(['mapFact','cardFactList','cardFactMap','cardFactsFor','cardFactsForProject']);
const extracted=ast.statements.filter(s=>ts.isFunctionDeclaration(s)&&s.name&&names.has(s.name.text)).map(s=>s.getText(ast));
assert.equal(extracted.length,names.size);
const compile=(src)=>ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true}).outputText;
const sm={exports:{}};
new Function('require','exports','module',compile(scope))(require,sm.exports,sm);
const {withReadScope,scopedRead,inReadScope}=sm.exports;
let rows=[], visits=0, queries=[], fail=false;
const getDb=()=>({all:async(sql,params)=>{
 queries.push({sql,params});
 if(fail){fail=false;throw Error('controlled transport failure');}
 return rows.filter(r=>sql.includes('WHERE project_id')?r.project_id===params[0]:r.opportunity_id===params[0]).sort((a,b)=>a.opportunity_id.localeCompare(b.opportunity_id)||a.field.localeCompare(b.field));
}});
const m={exports:{}};
new Function('exports','module','getDb','scopedRead','inReadScope','track',compile(extracted.join('\n').replace('function mapFact(row','function rawMapFact(row')+'\nfunction mapFact(row) { return track(rawMapFact(row)); }'))(m.exports,m,getDb,scopedRead,inReadScope,f=>{
 const id=f.opportunityId;Object.defineProperty(f,'opportunityId',{enumerable:true,get(){visits++;return id;}});return f;
});
const {cardFactList,cardFactMap}=m.exports;
const row=(id,field,project='p1',kind='EVIDENCE',value='controlled only')=>({id:id+':'+field,project_id:project,opportunity_id:id,field,kind,value,claim_id:null,need_id:null,basis:null,assumptions:null,uncertainty:null,decided_by:null,created_at:'2026-12-01',updated_at:'2026-12-01'});
const groups=[...log.matchAll(/trace compose \+\d+ms \(\d+ms\) live openings: (\d+)/g)].map(m=>{
 const tail=log.slice(m.index+m[0].length), end=tail.match(/^INTEGRITY (\S+) (OK|ERROR|INCOMPLETE)/m);assert(end);
 const ids=[...tail.slice(0,end.index).matchAll(/trace compose .* modelled (cop_[a-f0-9]+)/g)].map(x=>x[1]);
 return {count:+m[1],goal:end[1],verdict:end[2],ids};
});
assert.deepEqual(groups.map(g=>g.count),[38,79,91,109,852,85]);
assert.deepEqual(groups.map(g=>g.ids.length),[37,76,85,83,17,77]);
async function main(){
 let receipt=[],baselineTotal=0,observedTotal=0;
 for(const {count,goal,verdict,ids} of groups){
   const unique=[...new Set(ids)];assert(unique.length<=count);
   // Only identifiers and counts are actual; all fact contents and unprinted IDs are controlled diagnostics.
   const other=Array.from({length:count-unique.length},(_,i)=>'unprinted-controlled-'+i), live=[...unique,...other];
   rows=live.flatMap(id=>['price','buyerVolume','timeToFirstCash','scope'].map((field,i)=>row(id,field,'p1',i===1?'PERSON':'EVIDENCE',field)));
   rows.push(row('foreign','price','p2'),row('nonlive','price'));
   queries=[];visits=0;
   const start=process.hrtime.bigint();
   await withReadScope(async()=>{
     for(const id of live){const f=await cardFactMap(id,'p1');assert.equal(f('price').value,'price');assert.equal(f('buyerVolume').kind,'PERSON');assert.equal(f('missing'),null);}
     for(const id of ids){const list=await cardFactList(id,'p1');assert.deepEqual(list.map(x=>x.field),['buyerVolume','price','scope','timeToFirstCash']);}
   });
   const elapsedMs=Number(process.hrtime.bigint()-start)/1e6;
   const scanned=visits, rowsInScope=count*4+1, baseline=rowsInScope*(count+ids.length);
   assert.equal(queries.length,1);
   assert.equal(scanned,mode==='green'?rowsInScope:baseline);
   baselineTotal+=baseline;observedTotal+=scanned;
   receipt.push({goal,verdict,live:count,actualModelledTraces:ids.length,controlledRows:rowsInScope,propertyVisits:scanned,queryCount:queries.length,elapsedMs});
 }
 // Same array order and row identity, independent list copies, duplicate same-field last-wins, no cross-project fact.
 rows=[row('same','a','p1','EVIDENCE','p1'),row('same','b','p1'),row('same','a','p2','PERSON','p2')];
 queries=[];visits=0;
 await withReadScope(async()=>{
   const [a,b]=await Promise.all([cardFactList('same','p1'),cardFactList('same','p1')]);
   assert.notEqual(a,b);assert.equal(a[0],b[0]);a.reverse();a.pop();assert.equal((await cardFactList('same','p1')).length,2);
   assert.equal((await cardFactMap('same','p2'))('a').value,'p2');assert.equal((await cardFactList('none','p1')).length,0);
   assert.equal(queries.length,2);
 });
 // Outside a read scope, every query sees new rows; a new scope sees mutation too.
 const first=await cardFactList('same');rows.push(row('new','price','p1'));
 assert(first.length===3);assert.equal((await cardFactList('new')).length,1);
 await withReadScope(async()=>assert.equal((await cardFactList('new','p1')).length,1));
 // Failed initial query is not held: retry in the same scope. Concurrent callers never conceal errors.
 queries=[];fail=true;
 await withReadScope(async()=>{
   await assert.rejects(cardFactList('same','p1'),/controlled transport failure/);
   assert.equal((await cardFactList('same','p1')).length,2);
   assert.equal(queries.length,2);
 });
 console.log(JSON.stringify({mode,receipt,baselineTotal,observedTotal,controls:['same ordered fields and fact identities','fresh array copy','project isolation','empty card','concurrent coalescence','unscoped fresh read','new scope fresh read','transport failure evicted; retry succeeds']},null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1});
