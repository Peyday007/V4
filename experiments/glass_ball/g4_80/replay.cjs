'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),cp=require('node:child_process'),ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [workerPath,extract,ledgerZip,nativeReport]=process.argv.slice(2);
const source=fs.readFileSync(workerPath,'utf8'),ast=ts.createSourceFile('worker.ts',source,ts.ScriptTarget.Latest,true);
let schemaSource=fs.readFileSync(extract,'utf8');
const marker=schemaSource.indexOf("name: 'brain_submit_claims'");
if(marker>=0){
 const start=schemaSource.indexOf('  inputSchema:',marker),end=schemaSource.indexOf('\n  annotations:',start);
 schemaSource='const schemaDefinition = {\n'+schemaSource.slice(start,end)+'\n};\n';
}
assert.equal(crypto.createHash('sha256').update(schemaSource).digest('hex'),'b23d845a0ef7d4d399caf4607feb85fba90eb6af02ba6e6de1b9745ee15e06c7');
const schemaAst=ts.createSourceFile('schema.ts',schemaSource,ts.ScriptTarget.Latest,true);
const claimSchema=schemaAst.statements[0].declarationList.declarations[0].initializer.properties.find(x=>x.name.getText(schemaAst)==='inputSchema').initializer;
const prop=(node,name)=>node.properties.find(x=>x.name.getText(schemaAst)===name).initializer;
const claims=prop(prop(claimSchema,'properties'),'claims'),items=prop(claims,'items'),schemaProps=prop(items,'properties');
// Exact declared property expressions as immutable descriptors. Dynamic enum
// expressions are deliberately NOT evaluated; all semantic expressions must
// remain byte-exact. Literal generated fields are real source definitions.
const actualFieldDescriptors=Object.fromEntries(schemaProps.properties.map(p=>[p.name.getText(schemaAst),p.initializer.getText(schemaAst)]));
const schema={type:'array',items:{type:'object',properties:actualFieldDescriptors,required:['claim'],additionalProperties:false}};
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const rawLedger=cp.execFileSync('unzip',['-p',ledgerZip],{maxBuffer:50*1024*1024});
assert.equal(sha(rawLedger),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');
const report=fs.readFileSync(nativeReport,'utf8');
assert.equal(sha(report),'139289de98495540f3365185fcce1352c8a4827c56088e596cdf91aed28b7600');
const ledger=JSON.parse(rawLedger);
const eventRecords=report.split('\n').filter(x=>x.includes(' producer metadata ')&&x.includes(' event=')).map(x=>JSON.parse(x.slice(x.indexOf('{'))));
assert.equal(eventRecords.length,14);
const exactEmptyRows=eventRecords.flatMap(e=>e.completion.calls.filter(c=>e.route.selected==='groq/openai/gpt-oss-120b'&&c.phase==='standing claims extraction'&&c.result==='empty'&&c.metadata?.finishReason==='length'&&c.metadata?.maxTokens===8000&&c.metadata?.completionTokens===4096));
const names=['standingExtractionSchema','citedExcerpt','resolveCitation','referencesIn','sourceNumber','citationValue'];
const constants=['REF','SFORM','CITATION_KEYS'];
const selected=ast.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(ast))))).map(x=>x.getText(ast).replace(/^export /,'')).join('\n');
const code=selected+'\nreturn {project: typeof standingExtractionSchema==="function" ? standingExtractionSchema : s=>s, citedExcerpt};';
const tr=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const api=new Function(tr.outputText)();
const fragment=ast.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text==='fragment');
const frag=fragment.getText(ast);
let selectedVar=(name)=>{
 const node=fragment.body.statements.find(s=>ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(ast)===name));
 return node?.getText(ast);
};
const promptGlue=selectedVar('prompt'),numberedGlue=selectedVar('numbered'),sourcesGlue=selectedVar('sources');
const asReadGlue=selectedVar('asRead'),finalizeGlue=selectedVar('finalize');
const allOwned=['source_url','evidence_excerpt','evidence_locator','retrieval_state'];
const projected=api.project(schema);
let checks=0,failed=[];
function check(label,a,b){checks++;try{assert.deepEqual(a,b)}catch(e){failed.push({label,actual:a,expected:b})}}
check('actual native receipt metadata rows',eventRecords.length,14);
check('actual native exact empty tuples',exactEmptyRows.length,18);
check('current same generation exact plain/JSON recurrence',eventRecords[0].completion.calls.slice(1).map(c=>[c.result,c.metadata.finishReason,c.metadata.completionTokens,c.metadata.wireResponseFormat]),[['empty','length',4096,'plain'],['empty','length',4096,'json_object']]);
check('native expected demand missing',/coverage MISSING/.test(report),true);
check('native nonqualified result',report.includes('1 stored, 0 accepted'),true);
for(const key of allOwned)check('generated field removed '+key,Object.hasOwn(projected.items.properties,key),false);
for(const [key,desc] of Object.entries(actualFieldDescriptors).filter(([k])=>!allOwned.includes(k)))check('unchanged semantic field '+key,projected.items.properties[key],desc);
check('source and sentence schema required',projected.items.required,['claim','source','sentences']);
check('original server fields retained',allOwned.every(k=>k in schema.items.properties),true);
check('additionalProperties false preserved',projected.items.additionalProperties,false);
check('actual new prompt wiring',frag.includes("const extractionSchema = standing ? standingExtractionSchema(claimSchema) : claimSchema;"),true);
check('actual prompt only projection',promptGlue.includes('JSON.stringify(extractionSchema)'),true);
check('actual prompt clarifies deterministic fields',promptGlue.includes('Brain fills source_url, evidence_excerpt, evidence_locator and retrieval_state'),true);
check('actual finalizer still full server schema',frag.includes('Object.keys((claimSchema as'),true);
check('all original sourced text used',numberedGlue.includes('pageSentences(one.text, focus)')&&sourcesGlue.includes('one.sentences.map'),true);
check('actual native old finalizer copy ownership',finalizeGlue.includes("source_url: cited.url, evidence_excerpt: cited.excerpt, evidence_locator: cited.locator")&&asReadGlue.includes("out['retrieval_state'] = 'RETRIEVED'"),true);
for(const altered of [null,{}, {type:'array',items:[]},{type:'object',items:schema.items},{...schema,items:{...schema.items,required:undefined}},{...schema,items:{...schema.items,required:[1]}},{...schema,items:{...schema.items,properties:{...schema.items.properties,source:{type:'string'}}}},{...schema,items:{...schema.items,properties:Object.fromEntries(Object.entries(schema.items.properties).filter(([k])=>k!=='retrieval_state'))}}])check('unexpected schema unmodified',api.project(altered),altered);
// Exercise the exact actual citation resolver with archived literal excerpts.
// The model response and source sentence segmentation here are controlled:
// D9 is not the original V5 standing source payload and has no new verdict.
let count=0,bytesOld=0,bytesNew=0,quotes=[];
for(const [id,c] of Object.entries(ledger.claims)){
 if(typeof c.url!=='string'||typeof c.quote!=='string'||!c.quote.trim()||c.quote.length>800||!/^https?:\/\//.test(c.url))continue;
 const rows=[{url:c.url,sentences:[c.quote]}],compact={claim:'archived source receipt '+id,source:1,sentences:[1]};
 const full={...compact,source_url:c.url,evidence_excerpt:c.quote,evidence_locator:'sentence 1',retrieval_state:'RETRIEVED'};
 const resolved=api.citedExcerpt(compact,rows);
 check('real literal projected '+id,resolved,{url:c.url,excerpt:c.quote,locator:'sentence 1'});
 check('same full reference '+id,api.citedExcerpt(full,rows),resolved);
 check('no invented source '+id,api.citedExcerpt({...compact,source:2},rows),null);
 check('no invented sentence '+id,api.citedExcerpt({...compact,sentences:[2]},rows),null);
 bytesOld+=Buffer.byteLength(JSON.stringify(full));
 bytesNew+=Buffer.byteLength(JSON.stringify(compact));
 quotes.push({id,urlSha:sha(c.url),quoteSha:sha(c.quote)});
 count++;
}
const answer={checks,passed:checks-failed.length,failed,native:{eventCount:eventRecords.length,lengthEmpty:exactEmptyRows.length,reportedResponseTokens:exactEmptyRows.reduce((a,c)=>a+c.metadata.completionTokens,0)},controlledD9:{count,fullResponseJSONBytes:bytesOld,compactResponseJSONBytes:bytesNew,omittableBytes:bytesOld-bytesNew,identitiesDigest:sha(JSON.stringify(quotes))},source:{declaredFieldCount:Object.keys(actualFieldDescriptors).length,semanticFieldCount:Object.keys(actualFieldDescriptors).length-allOwned.length,numberedGlueSha:sha(numberedGlue),sourcesGlueSha:sha(sourcesGlue),asReadGlueSha:sha(asReadGlue),finalizeGlueSha:sha(finalizeGlue)}};
console.log(JSON.stringify(answer,null,2));process.exitCode=failed.length?1:0;
