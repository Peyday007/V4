'use strict';
// Execute the unchanged archived G2-54 native test's inputs/expectations against
// exact statically selected pure native functions. This is not a full Vitest run.
const fs=require('node:fs'), path=require('node:path'), ts=require('typescript');
const root=process.argv[2];const native=require('./commercial_slice.cjs');
const testPath=path.join(root,'tests','revisionPaymentTerms.test.ts');
const src=fs.readFileSync(testPath,'utf8');
let current='',passed=0,total=0,groupPassed=0,groups=0;
function check(kind,actual,expected,ok){total++;if(ok)passed++;else groupPassed=0; console.log(JSON.stringify({case:current,kind,passed:ok,actual,expected}));}
function expect(actual){return {toBe(expected){check('toBe',actual,expected,Object.is(actual,expected));},toBeNull(){check('toBeNull',actual,null,actual===null);},toMatch(expected){check('toMatch',actual,String(expected),expected.test(actual));}}}
function describe(_name,f){f()}
function it(name,f){current=name;groupPassed=1;groups++;try{f()}catch(e){check('execution',String(e),'no error',false)}console.log(JSON.stringify({case:name,groupPassed:!!groupPassed}));}
const emitted=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});if(emitted.diagnostics.length)throw Error(emitted.diagnostics.map(x=>x.messageText).join('; '));
const m={exports:{}};new Function('require','module','exports',emitted.outputText)(name=>{
 if(name==='vitest')return {describe,expect,it};
 if(name==='../server/domain/sessionPlanning.ts'||name==='../server/services/planning/revisionForecast.ts'||name==='./fixtures/revisionForecast.ts')return native;
 throw Error('unrecognized import '+name);
},m,m.exports);
console.log(`RESULT ${passed}/${total} exact archived assertion inputs (${groups} groups); source-slice only`);if(passed!==total)process.exitCode=1;
