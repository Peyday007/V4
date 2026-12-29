'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),ts=require('typescript'),crypto=require('node:crypto');
const [root,ledgerPath]=process.argv.slice(2); if(!root||!ledgerPath)throw Error('usage: node replay.cjs <native-source-root> <D9-ledger>');
const options={target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS};
const read=p=>fs.readFileSync(path.join(root,p),'utf8');
function compile(src){const r=ts.transpileModule(src,{compilerOptions:options,reportDiagnostics:true});assert.deepEqual(r.diagnostics,[]);return r.outputText}
const cache=new Map();
function load(p){p=path.normalize(p);if(cache.has(p))return cache.get(p);const m={exports:{}};cache.set(p,m.exports);new Function('exports','require',compile(read(p)))(m.exports,f=>f.startsWith('.')?load(path.join(path.dirname(p),f)):require(f));return m.exports}
function parse(p){const src=read(p),sf=ts.createSourceFile(p,src,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);compile(src);return sf}
function findNode(sf,matcher){let seen;function visit(n){if(seen)return;if(matcher(n)){seen=n;return;}ts.forEachChild(n,visit);}visit(sf);return seen}
function functions(p,names,constants=[]){const sf=parse(p);return sf.statements.filter(x=>ts.isFunctionDeclaration(x)&&names.includes(x.name?.text)||ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(sf)))).map(x=>x.getText(sf).replace(/^export /,''))}
function closure(code, deps, returns){return new Function(...Object.keys(deps),compile(code+'\nreturn '+returns+';'))(...Object.values(deps))}
const constructPath='server/services/cash/construct.ts',scenarioPath='server/services/cash/goalScenario.ts',planPath='server/services/goals/plan.ts';
const pool=load('server/services/quant/pool.ts'),reconstruct=load('server/services/quant/reconstruct.ts').reconstruct;
// Test only actual pure export functions; do not load unrelated DB/effect re-exports.
const exportModule={exports:{}};new Function('exports','require',compile(read('server/services/quant/export.ts').split('\n').filter(x=>!/^export \{.*from '\./.test(x)).join('\n')))(exportModule.exports,f=>load(path.join('server/services/quant',f)));const quantExport=exportModule.exports;
const raw=fs.readFileSync(ledgerPath);assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');
const ledger=JSON.parse(raw);
function recorded(name,id){for(const d of ledger.investigations.dossiers[name])for(const f of d.findings??[])if(f.id===id)return f;throw Error(id)}
const hvacIds=['ff97ea14f73','faa51b7cbc7'],hvac=hvacIds.map(id=>recorded('commercial_hvac_filter_replacement',id));
assert.equal(hvac[0].low,30);assert.equal(hvac[1].low,30);assert.equal(hvac[0].url.replace('://www.', '://'),hvac[1].url.replace('://www.', '://'));
assert(hvac[0].quote.includes(hvac[1].quote));
const grease=recorded('grease_trap_quarterly_cleaning','f6622532c8d');assert.equal(grease.low,200);assert(grease.quote.includes('pump $150 + dump $50'));
console.log('ACTUAL inputs',JSON.stringify({ledger:'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295',duplicateFindings:hvacIds,otherFinding:grease.id,fixtureAuthority:'CONTROLLED_ID_LINEAGE_MAPPING_NOT_QUALIFICATION'}));
const ctx={payer:'controlled retained source population',arrangement:'held'};
const controlledObs=(id,value,lineage,kind='POINT')=>({id,value:kind==='COUNT'?{kind:'COUNT',successes:value,trials:100}:{kind:'POINT',value,exact:true},context:ctx,lineage:[lineage],source:{kind:'OTHER',ref:lineage},observedAt:'2026-11-18T00:00:00Z'});
const priceObs=hvac.map(f=>controlledObs('fixture-fact:'+f.id,f.low,'fixture-lineage:common-hvac-offer'));
const runCostObs=[controlledObs('fixture-fact:op-p4657',4675,'fixture-lineage:oppizi-run-total')];
const unitCostObs=[controlledObs('fixture-fact:postage',.259,'fixture-lineage:recorded-postage')];
const conversionObs=[controlledObs('fixture-fact:sample',12,'fixture-lineage:controlled-sample','COUNT')];
const commissionObs=[controlledObs('fixture-fact:take',15,'fixture-lineage:controlled-take','COUNT')];
const riskObs=[],buyersObs=[],volumeObs=[controlledObs('fixture-fact:volume',20,'fixture-lineage:controlled-volume')];
function est(obs,kind='POSITIVE'){return reconstruct({nodes:[{key:'e',label:'controlled retained source mapping',unit:kind==='RATE'?'share':'USD',kind,context:ctx,material:[],observations:obs}]},'e',new Date('2026-12-29T07:00:00Z')).estimates.e}
const e1=est(priceObs),e2=est([...priceObs].reverse()),allCostObs=[...unitCostObs];
assert.equal(e1.used.length,1);assert.equal(e2.used.length,1);assert.notEqual(e1.used[0],e2.used[0]);assert.deepEqual([e1.p10,e1.p50,e1.p90],[e2.p10,e2.p50,e2.p90]);assert.equal(e1.collapsed.length,1);
const eRun=est(runCostObs),eSupply=est(allCostObs),eClose=est(conversionObs,'RATE'),eCommission=est(commissionObs,'RATE'),eVolume=est(volumeObs);
const eGrease=est([controlledObs('fixture-fact:'+grease.id,grease.low,'fixture-lineage:grease-source')]);
const sf=parse(constructPath);const arr=findNode(sf,n=>ts.isVariableDeclaration(n)&&n.name.getText(sf)==='arrangement'&&n.initializer&&ts.isObjectLiteralExpression(n.initializer)&&n.initializer.properties.some(p=>p.name?.getText(sf)==='value'&&p.getText(sf).includes('valueSources')));assert(arr);
const picked=arr.initializer.properties.filter(p=>p.name?.getText(sf)==='value'||ts.isSpreadAssignment(p)&&/\b(?:conversion|fixedCost|supplyCost|commission): \{ tier:/.test(p.getText(sf)));
assert.equal(picked.length,5);
const selectors=functions(constructPath,['valueSources','valueObservationIds','valueEvidence','participantOnly','priceBasisOf']);
const common={...quantExport,toScenarioInput:quantExport.toScenarioInput,inputSample:quantExport.inputSample,design:{aggregation:'SINGLE_BUYER',base:'SUBCONTRACT'},valueObs:priceObs,riskObs,runCostObs,unitCostObs,supplyCostObs:allCostObs,conversionObs,commissionObs};
function arrangement(value){return closure(selectors.join('\n'),{...common,value,fixedCost:eRun,supplyCost:eSupply,conversion:eClose,commission:eCommission},'({'+picked.map(p=>p.getText(sf)).join(',')+'})')}
const a1=arrangement(e1),a2=arrangement(e2);
const digestNodes=['priorIds','addedIds','inputsDigestOf'].map(n=>findNode(sf,x=>ts.isVariableDeclaration(x)&&x.name.getText(sf)===n)).filter(Boolean);
const digestCode=digestNodes.map(n=>'const '+n.getText(sf)+';').join('\n');
function arrDigest(patch={}){return closure(digestCode,{...common,pooled:false,buyersObs,volumeObs,need:null,supply:null,demand:{ref:'controlled-payer',claimId:'control'},args:{precedent:null},digestOf:v=>crypto.createHash('sha256').update(JSON.stringify(v)).digest('hex'),...patch},'inputsDigestOf("controlled-design")')}
const scenarioNames=['selectedObservationEvidence','selectedEvidenceFields','estimatedFromArrangement','priceAsVariable','pooledRunCostPerDeal','reconstructedSupplyCostPerDeal','arrangementClose','commissionRevenue','gridOver','scaledSpec','thinned','productQuantiles','modelledTwinKey','samePopulationOfferKey','estimateInput'];
const scCode=functions(scenarioPath,scenarioNames,['RUN_SLOT_GRID','LOG_GRID_POINTS','MAX_BUYERS_OFFERED','COMMISSION_SWEEP']).join('\n');
const sc=closure(scCode,{...quantExport,...pool,Z90:1.2815515655446004,transferOf:()=>null,arrangementOpening:(one,input,price)=>({price})},'{estimatedFromArrangement,priceAsVariable,pooledRunCostPerDeal,reconstructedSupplyCostPerDeal,arrangementClose,commissionRevenue,modelledTwinKey,samePopulationOfferKey,estimateInput}');
const funcs=functions(planPath,['inferredInputs','inferenceEvidenceOf','planOpenings']);
const p=closure(funcs.join('\n'),{},'{inferredInputs,planOpenings,inferenceEvidenceOf:typeof inferenceEvidenceOf==="function"?inferenceEvidenceOf:null}');
const evKey=closure(functions('server/services/goals/portfolio.ts',['evaluationKey']).join('\n'),{createHash:crypto.createHash},'evaluationKey');
const make=(arr)=>({...arr,key:'control',label:'controlled arrangement',stress:{exposure:'SAFE'},design:{aggregation:'SINGLE_BUYER',base:'SUBCONTRACT'},demand:{ref:'control'}});
const input={currency:'USD',remaining:10000,beforeProofCents:30000};
const modelPrice1=sc.estimatedFromArrangement(make(a1),input).price,modelPrice2=sc.estimatedFromArrangement(make(a2),input).price;
const pooled=make(a1);pooled.design={aggregation:'POOLED_BUYERS',base:'POOL'};pooled.value={tier:'UNKNOWN',p10:0,p50:0,p90:0,observations:0};
const cost1=sc.pooledRunCostPerDeal(pooled);
const cost2=sc.reconstructedSupplyCostPerDeal(make(a1));
const close=sc.arrangementClose(make(a1),{kind:'OTHER',ref:'arrangement:control'});
const priceBound=sc.priceAsVariable(pooled,input).price;
const take=sc.commissionRevenue({...make(a1),design:{aggregation:'SINGLE_BUYER',base:'BROKER'}},modelPrice1).revenue;
const volume=sc.estimateInput(eVolume,2,' over window');
const moneyInput={value:null,low:0,high:1,provenance:'ASSUMPTION',source:null,note:'controlled'};
const model=(price,patch={})=>({opportunity:{id:'arr_control',title:'controlled',mechanism:'OTHER',industry:null,currency:'USD'},repeatable:true,tier:'ESTIMATE',price,capital:moneyInput,hours:moneyInput,daysToCash:moneyInput,close,respond:moneyInput,directCost:cost1,volume,agreed:false,agreedValue:0,agreedDeals:0,fulfilledBy:null,competitiveAward:false,marketKey:'controlled-market',...patch});
const m1=model(modelPrice1),m2=model(modelPrice2);
const ids=(x,role='QUANTITY')=>x.selectedEvidence?.find(z=>z.role===role)?.observationIds;
const group=(x,role='QUANTITY')=>x.selectedEvidence?.find(z=>z.role===role);
let pass=0,fail=0;function test(name,fn){try{fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
test('actual same-source HVAC findings collapse to one selected population under either input ordering',()=>{assert.equal(e1.used.length,1);assert.equal(e2.used.length,1);assert.equal(a1.value.observations,1);assert.deepEqual(a1.value.sources,a2.value.sources);assert.equal(a1.value.sources.length,1)});
for(const [field,e] of [['value',e1],['fixedCost',eRun],['supplyCost',eSupply],['conversion',eClose],['commission',eCommission]])test('arrangement carries exact selected '+field,()=>assert.deepEqual(a1[field].observationIds,[...e.used].sort()));
test('changing the selected duplicate preserves separate lineage while changing observation identity',()=>{assert.deepEqual(a1.value.sources,a2.value.sources);assert.notDeepEqual(a1.value.observationIds,a2.value.observationIds)});
test('price evidence remains bound to selected exact source',()=>assert.deepEqual(ids(modelPrice1),e1.used));
test('price retains upstream lineage independently',()=>assert.deepEqual(group(modelPrice1)?.lineageIds,a1.value.sources));
test('pooled run direct cost retains historical documented $4,675 run fact selection',()=>assert.deepEqual(ids(cost1),eRun.used));
test('nonpooled supplier cost retains historical postage $0.259 identity',()=>assert.deepEqual(ids(cost2),eSupply.used));
test('selected conversion source retained',()=>assert.deepEqual(ids(close),eClose.used));
test('price bound on run cost is explicitly not selected buyer price evidence',()=>{assert.deepEqual(ids(priceBound,'PRICE_BOUND_COST'),eRun.used);assert.equal(priceBound.provenance,'ASSUMPTION');assert.equal(priceBound.inferred.justified,false);assert.equal(ids(priceBound),undefined)});
test('commission revenue retains separate price and take selections',()=>{assert.deepEqual(ids(take),e1.used);assert.deepEqual(ids(take,'COMMISSION'),eCommission.used);assert.equal(take.inferred.observations,modelPrice1.inferred.observations)});
test('scaled volume retains exact selection and existing quantile calculation',()=>{assert.deepEqual(ids(volume),eVolume.used);assert.equal(volume.inferred.p50,eVolume.p50*2)});
test('actual distinct grease-trap source is carried without conflating it with HVAC duplicate lineages',()=>{const x=sc.estimateInput(eGrease);assert.deepEqual(ids(x),['fixture-fact:'+grease.id]);assert(Math.abs(x.inferred.p50-200)<1e-6);assert.notDeepEqual(ids(x),ids(modelPrice1))});
test('arithmetic model twin key and same population offer key do not split on provenance-only new selected ID',()=>{assert.equal(sc.modelledTwinKey(m1),sc.modelledTwinKey(m2));assert.equal(sc.samePopulationOfferKey(make(a1),m1),sc.samePopulationOfferKey(make(a2),m2))});
test('actual evaluationKey changes with selected fact identity even when amount and lineage are unchanged',()=>{const limits={remaining:10000,daysLeft:30,capitalCeiling:2000,beforeProof:300,perWeek:null,resources:null,knowledge:null};assert.notEqual(evKey({...limits,openings:[m1]}),evKey({...limits,openings:[m2]}))});
test('native same-fact arrangement digest changes on superseded nonpooled contractor rate',()=>assert.notEqual(arrDigest(),arrDigest({unitCostObs:[{...unitCostObs[0],id:'fixture-fact:postage-revised'}]})));
test('native same-fact arrangement digest changes on superseded nonpooled run cost',()=>assert.notEqual(arrDigest(),arrDigest({runCostObs:[{...runCostObs[0],id:'fixture-fact:run-revised'}]})));
test('native same-fact arrangement digest changes on superseded volume',()=>assert.notEqual(arrDigest(),arrDigest({volumeObs:[{...volumeObs[0],id:'fixture-fact:volume-revised'}]})));
test('additional evidence identity already held is not duplicated in arrangement digest',()=>assert.equal(arrDigest({unitCostObs:[],runCostObs:[],volumeObs:[]}),arrDigest({unitCostObs:[priceObs[0]],runCostObs:[],volumeObs:[]})));
test('same inference session fields retain selected cost and conversion identity without widening authority',()=>{const out=p.inferredInputs([m1]);assert.deepEqual(out.map(x=>x.field),['directCosts','close']);assert.deepEqual(out.find(x=>x.field==='directCosts')?.selectedEvidence,cost1.selectedEvidence);assert(out.find(x=>x.field==='directCosts')?.selectedEvidence?.length)});
test('audit includes actual portfolio and constructed price, volume and close; exact repeated rows collapse',()=>{const out=p.inferenceEvidenceOf(p.planOpenings({portfolioInput:{openings:[m1]},considered:[m1],estimates:[m2]}));assert.equal(out.filter(x=>x.field==='price').length,2);assert.equal(out.filter(x=>x.field==='volume').length,1);assert.equal(out.filter(x=>x.field==='close').length,1);assert(out.every(x=>x.selectedEvidence.length>0))});
test('legacy unselected arrangement does not invent a fact witness',()=>{const legacy=make({...a1,value:{...a1.value,observationIds:undefined}});assert.equal(sc.estimatedFromArrangement(legacy,input).price.selectedEvidence,undefined)});
test('unfiled commission never claims a selected commission witness',()=>{const rev=sc.commissionRevenue({...make(a1),commission:undefined,design:{aggregation:'SINGLE_BUYER',base:'BROKER'}},modelPrice1).revenue;assert.equal(ids(rev,'COMMISSION'),undefined);assert.equal(rev.inferred.justified,false)});
test('new witness IDs never appear in model price, cost, close, commission prose',()=>{for(const x of [modelPrice1,cost1,cost2,close,priceBound,take,volume]){assert(!JSON.stringify([x.note,x.source?.note]).includes('fixture-fact:'));}});
test('controlled price not presented as established transaction or qualified plan',()=>{assert.equal(modelPrice1.value,null);assert.equal(priceBound.provenance,'ASSUMPTION');assert(!('decision' in m1))});
console.log(JSON.stringify({pass,fail,actualLedgerFindings:3,selectedDuplicateCount:e1.used.length,originalLineage:a1.value.sources,originalBounds:[e1.p10,e1.p50,e1.p90],inputSelection:ids(modelPrice1),supersedingSelection:ids(modelPrice2)}));
if(fail)process.exitCode=1;
