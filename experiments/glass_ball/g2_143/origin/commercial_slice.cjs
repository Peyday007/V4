'use strict';
// Static pure-call dependency closure of exact source, no substitute commercial arithmetic.
const fs=require('node:fs'),ts=require('typescript'),path=require('node:path');
const [root,mode]=process.argv.slice(2);
const posix=path.posix, files=new Map(), missing=new Set();
function index(file){
 if(files.has(file)) return files.get(file);
 const full=path.join(root,file);
 if(!fs.existsSync(full)){missing.add(file); return null;}
 const src=ts.createSourceFile(file,fs.readFileSync(full,'utf8'),ts.ScriptTarget.Latest,true);
 if(src.parseDiagnostics.length) throw Error('parse '+file);
 const decl=new Map(),imp=new Map(), selected=new Set(), deps=new Map();
 for(const st of src.statements){
  if(ts.isImportDeclaration(st)&&st.importClause&&!st.importClause.isTypeOnly){
   const m=st.moduleSpecifier.text, c=st.importClause;
   if(c.name)imp.set(c.name.text,{m,n:'default',st});
   if(c.namedBindings&&ts.isNamedImports(c.namedBindings)){for(const v of c.namedBindings.elements)if(!v.isTypeOnly)imp.set(v.name.text,{m,n:v.propertyName?.text??v.name.text,st});}
   else if(c.namedBindings&&ts.isNamespaceImport(c.namedBindings))imp.set(c.namedBindings.name.text,{m,n:'*',st});
  } else if(ts.isFunctionDeclaration(st)||ts.isClassDeclaration(st)||ts.isEnumDeclaration(st)){if(st.name)decl.set(st.name.text,st);}
  else if(ts.isVariableStatement(st)){for(const v of st.declarationList.declarations)if(ts.isIdentifier(v.name))decl.set(v.name.text,st);}
 }
 const info={src,decl,imp,selected,deps,asked:new Set(),named:new Set()};files.set(file,info);return info;
}
function resolve(file,mod){
 if(!mod.startsWith('.'))return null;
 let name=posix.normalize(posix.join(posix.dirname(file),mod));
 return name.endsWith('.js')?name.slice(0,-3)+'.ts':name.endsWith('.ts')?name:name+'.ts';
}
function need(file,name,exposed=true){
 const x=index(file);if(!x)return;if(exposed)x.asked.add(name);if(x.named.has(name))return;x.named.add(name);
 if(x.imp.has(name)){
  let {m,n,st}=x.imp.get(name);x.deps.set(name,{m,n,st});const f=resolve(file,m);
  if(f&&n!=='*')need(f,n);
  return;
 }
 const st=x.decl.get(name);
 if(!st)throw Error('missing declaration '+file+' '+name);
 if(x.selected.has(st))return;x.selected.add(st);
 const visit=node=>{
  if(ts.isTypeNode(node))return;
  if(ts.isImportTypeNode(node))return;
  if(ts.isCallExpression(node)&&node.expression.kind===ts.SyntaxKind.ImportKeyword)return;
  if(ts.isIdentifier(node)&&node!==st.name){
    if(x.decl.has(node.text)||x.imp.has(node.text))need(file,node.text,false);
  }
  ts.forEachChild(node,visit);
 };
 visit(st);
}
for(const [f,n] of [
 ['server/services/planning/revisionForecast.ts','evaluateRevision'],
 ['server/domain/sessionPlanning.ts','revisionDigest'],
 ['server/domain/sessionPlanning.ts','contractDigest'],
 ['server/domain/sessionPlanning.ts','checkRevision'],
 ['server/domain/sessionPlanning.ts','cashTrace'],
 ['server/domain/sessionPlanning.ts','financialQualification'],
 ['server/services/planning/revisionForecast.ts','meetsRequirement'],
 ['tests/fixtures/revisionForecast.ts','fixture'],
 ['tests/fixtures/revisionForecast.ts','fixed'],
 ['server/services/goals/committee.ts','reviewPlan'],
])need(f,n);
if(missing.size){console.log(JSON.stringify([...missing]));process.exit(2);}
if(mode==='scan'){console.log(JSON.stringify(Object.fromEntries([...files].map(([f,x])=>[f,[...x.named]]))));process.exit(0);}
const cache=new Map();
function native(file){
 if(cache.has(file))return cache.get(file).exports;
 const info=files.get(file);if(!info)throw Error('unknown module '+file);
 const {src,selected,deps,asked}=info;
 const groups=new Map();
 for(const [name,{m,n,st}] of deps){let g=groups.get(st);if(!g)groups.set(st,g=[]);g.push({name,m,n});}
 const imports=[...groups].map(([st,entries])=>{
   const m=st.moduleSpecifier.text;return entries.map(({name,n})=>n==='*'? `import * as ${name} from ${JSON.stringify(m)};`:n==='default'?`import ${name} from ${JSON.stringify(m)};`:`import { ${n}${n===name?'':' as '+name} } from ${JSON.stringify(m)};`).join('\n');
 });
 const statements=src.statements.filter(s=>selected.has(s)).map(s=>s.getText(src).replace(/^export\s+(default\s+)?/,''));
 const exportNames=[...asked].filter(n=>n!=='default');
 const code=[...imports,...statements,`export { ${exportNames.join(',')} };`].join('\n');
 const out=ts.transpileModule(code,{fileName:file,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 if(out.diagnostics.length)throw Error(file+': '+out.diagnostics.map(d=>d.messageText).join('; '));
 const m={exports:{}};cache.set(file,m);
 new Function('require','module','exports',out.outputText)(p=>{const resolved=resolve(file,p);return resolved?native(resolved):require(p)},m,m.exports);
 return m.exports;
}
const {evaluateRevision,meetsRequirement}=native('server/services/planning/revisionForecast.ts');
const {fixture,fixed}=native('tests/fixtures/revisionForecast.ts');
const {revisionDigest,financialQualification,contractDigest,checkRevision,cashTrace}=native('server/domain/sessionPlanning.ts');
const {reviewPlan}=native("server/services/goals/committee.ts");
module.exports={reviewPlan,evaluateRevision,fixture,fixed,revisionDigest,financialQualification,meetsRequirement,contractDigest,checkRevision,cashTrace};
