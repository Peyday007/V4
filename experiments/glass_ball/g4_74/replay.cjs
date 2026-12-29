'use strict';
// Replay actual packet titles and missing demand lane against the exact current
// SCAN question builder and worker query planner. Historical discovery phrases,
// full subject paths and market labels were not captured; those inputs are
// controlled counterfactuals. No web/model IO or commercial admission.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript'),crypto=require('node:crypto');
const root=__dirname, workerPath=process.argv[2], obs=JSON.parse(fs.readFileSync(path.join(root,'observations.json'),'utf8'));
function pick(file,names){
  const ast=ts.createSourceFile(file,fs.readFileSync(file,'utf8'),ts.ScriptTarget.Latest,true);
  const out=ast.statements.filter(n=>(ts.isFunctionDeclaration(n)&&names.includes(n.name?.text))||(ts.isVariableStatement(n)&&n.declarationList.declarations.some(d=>names.includes(d.name.getText(ast))))).map(n=>n.getText(ast).replace(/^export /,''));
  assert.equal(out.length,names.length,file+' exact declarations');return out.join('\n');
}
function compile(code,ret){
  const tr=ts.transpileModule(code+'\nreturn '+ret,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
  assert.equal(tr.diagnostics.length,0);return new Function(tr.outputText)();
}
const worker=fs.readFileSync(workerPath,'utf8'),ast=ts.createSourceFile('worker.ts',worker,ts.ScriptTarget.Latest,true);
const queryApi=file=>compile(pick(file,['STOP','stem','focusTerms','ASK_WORDS','GENERIC_WORDS','subjectTerms','SEARCH_QUERY_CHARS','searchQueries']),'searchQueries;');
const searchQueries=queryApi(workerPath);
const {scanQuestion,bucket}=compile([
  pick(path.join(root,'discovery.ts'),['QUICK_WINDOW_ASK','QUICK_PLAY_BUCKETS']),
  pick(path.join(root,'discoveryDeepening.ts'),['MAX_CARRIED_GAPS','marketSentence','carriedGapsSentence']),
  pick(path.join(root,'questions.ts'),['STANDING_CONTEXT_LINE','STANDING_SCAN_LINE','contextLine','scanQuestion']),
].join('\n'),"{scanQuestion,bucket:QUICK_PLAY_BUCKETS.find(x=>x.id==='quick-new-rule')};");
let checks=0,failed=[],rows=[];
function check(label,actual,expected){checks++;try{assert.deepEqual(actual,expected)}catch(e){failed.push({label,actual,expected})}}
const modelPhrases={
  'Wholesale Trade':['wholesale trade new compliance rule','wholesale trade compliance services open requests'],
  'Public Administration':['public administration new reporting rule','public administration reporting services procurement notices'],
  'Real estate':['residential real estate reporting rule','real estate reporting services open requests']
};
function qFor(o,overrides={}){return scanQuestion({bucket,path:[o.scopeLeaf],objective:null,round:o.round,foundSoFar:0,market:null,gaps:[],...overrides})}
for(const o of obs){
 const q=qFor(o),phrases=modelPhrases[o.scopeLeaf],ordinary=searchQueries(q,phrases),standing=searchQueries(q,phrases,true);
 check(o.run+' exact title bucket and leaf',o.title.startsWith(bucket.title+' — in '+o.scopeLeaf),true);
 check(o.run+' real demand missing',o.coverage.includes('coverage MISSING')&&o.demandLane.includes('specific published request'),true);
 check(o.run+' original fallback actual mechanism template',ordinary[1],q.split(/(?<=[.?!])\s/)[0].slice(0,120));
 check(o.run+' first original phrase retained',standing[0],ordinary[0]);
 check(o.run+' requested demand phrase no longer discarded',standing[1],phrases[1]);
 check(o.run+' no additional search',standing.length,ordinary.length);
 check(o.run+' conditional/no explicit required unchanged',searchQueries(q,phrases,false),ordinary);
 rows.push({run:o.run,scopeLeaf:o.scopeLeaf,sourceBoundBase:ordinary,revised:standing,modelPhrasesControlled:true});
}
const o=obs.at(-1),q=qFor(o),first=modelPhrases[o.scopeLeaf][0],second=modelPhrases[o.scopeLeaf][1];
for(const [label,phrases] of [
 ['no model phrases',null],['only one',[first]],['malformed',[first,{},null]],
 ['duplicate',[first,first.toUpperCase()]],['not scope-bearing',[first,'real reporting services requests']],
 ['wrong industry',[first,'public administration procurement notice']],
 ['same sector no demand cue',[first,'real estate filing requirements guide'.replace('filing','compliance')]],
 ['scope first incomplete',['reporting rule',second]],
 ['overlong',[first,'real estate '+ 'procurement '.repeat(15)]],
 ['quoted or plain ordinary without explicit Within',[first,second]]
]){
 const question=label.startsWith('quoted')?'What are reporting costs in "Real estate"?':q;
 check(label+' fallback',searchQueries(question,phrases,true),searchQueries(question,phrases,false));
}
check('bad second then good third',searchQueries(q,[first,'public administration procurement notice',second],true),[first,second]);
check('whitespace normalized',searchQueries(q,[first,' real estate   reporting services open requests '],true),[first,second]);
const nested=qFor(o,{path:['Real estate','Property Management']});
const nestedFirst='real estate property management compliance rule';
const wrongParent='healthcare property management procurement notices';
const correct='real estate property management procurement notices';
check('same leaf different parent does not replace fallback',searchQueries(nested,[nestedFirst,wrongParent],true),searchQueries(nested,[nestedFirst,wrongParent],false));
check('whole named path preserved',searchQueries(nested,[nestedFirst,correct],true),[nestedFirst,correct]);
const quotedGap=qFor(o,{gaps:['No open request from "Named exact buyer" was established.']});
check('specific quoted buyer fallback preserved',searchQueries(quotedGap,[first,second],true),searchQueries(quotedGap,[first,second],false));
const namedMarket=qFor(o,{market:{code:'US-MI',label:'Michigan'}});
check('explicit named market fallback preserved',searchQueries(namedMarket,[first,second],true),searchQueries(namedMarket,[first,second],false));

const ordinaryQ='What is the price of a "medical courier" in Ohio?';
check('non-standing ordinary original',searchQueries(ordinaryQ,['medical courier rates Ohio','medical courier bids Ohio'],false),['medical courier rates Ohio','medical courier']);
const frag=ast.statements.find(n=>ts.isFunctionDeclaration(n)&&n.name?.text==='fragment');
const callNodes=[];function walk(n){if(ts.isCallExpression(n)&&n.expression.getText(ast)==='searchQueries')callNodes.push(n);n.forEachChild(walk)};walk(frag);
check('one actual planner invocation',callNodes.length,1);
check('native caller uses standing AND explicit required demand lane',callNodes[0]?.arguments[2]?.getText(ast).includes("standingBrief?.lanes.some((lane) => lane.id === 'demand_signal' && lane.necessity === 'REQUIRED') === true")??false,true);
check('actual fragment still sends two selected queries through existing search',frag.getText(ast).includes('Promise.all(queries.map((q) => ctx.search(q)))'),true);
const [baselinePath,ledgerPath]=process.argv.slice(3);
const corpus={rows:0,nonemptyRows:0,groups:0};
if(baselinePath&&ledgerPath){
 const base=queryApi(baselinePath),raw=fs.readFileSync(ledgerPath);
 assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');
 const ledger=JSON.parse(raw),groups=new Map();
 for(const [id,r] of Object.entries(ledger.search_receipts)){
  const question=ledger.research_decisions[r.decision_index]?.question,phrase=r.query;
  assert.equal(typeof question,'string');assert.equal(typeof phrase,'string');
  const expected=base(question,[phrase]);corpus.rows++;corpus.nonemptyRows+=+(r.lead_ids.length>0);
  check('D9 original one-phrase '+id,searchQueries(question,[phrase],false),expected);
  check('D9 single phrase with required flag '+id,searchQueries(question,[phrase],true),expected);
  if(!groups.has(r.decision_index))groups.set(r.decision_index,{question,phrases:[]});
  groups.get(r.decision_index).phrases.push(phrase);
 }
 for(const [id,{question,phrases}] of groups){
  corpus.groups++;
  check('D9 ordinary question group '+id,searchQueries(question,phrases,false),base(question,phrases));
 }
}
console.log(JSON.stringify({checks,passed:checks-failed.length,failed,realPacketScopes:obs.length,rows,corpus,limits:'Controlled model phrases and reconstructed paths; no historical queries or retrieval outcomes; no claim of commercial qualification, search recall or time savings.'},null,2));
process.exitCode=failed.length?1:0;
