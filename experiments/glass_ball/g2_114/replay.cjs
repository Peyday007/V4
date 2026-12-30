'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),ts=require('typescript'),assert=require('node:assert/strict');
const scenario=process.argv[2]??'g2-70-owned/after/server/services/cash/goalScenario.ts';
const figures=process.argv[3]??'g2-70-owned/after/server/services/cash/figures.ts';
const file=fs.readFileSync(scenario,'utf8');
const raw=(p)=>fs.readFileSync(p,'utf8');
const compile=(s)=>{const x=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(x.diagnostics.length,0);return x.outputText;};
const mod=(p)=>{const m={exports:{}};new Function('exports','module','require',compile(raw(p)))(m.exports,m,require);return m.exports};
const inputs={...mod(figures),...mod(__dirname+'/paymentNature.ts'),...mod(__dirname+'/sourceFit.ts'),...mod(__dirname+'/towardTarget.ts')};
const src=ts.createSourceFile(scenario,file,ts.ScriptTarget.Latest,true);assert.equal(src.parseDiagnostics.length,0);
const names=['contestedCard','supplierPriceContests','kindToProvenance','known','restates','priceContradiction','priceMeasure','recurringRevenue','priceSupported','bestCaseReach','offerCeiling','volumeEstablished','buyersLeft'];
const constants=['SHAPE_FIELDS','SUPPLIER_PRICE_CUE','CARD_COLUMN_FACT','PRICE_CONTRADICTION_RATIO','PRICE_HEDGE','RECURRING_PRICE','PER_HELD_PER_PERIOD','MAX_BUYERS_OFFERED'];
let expr=src.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(src))))).map(x=>x.getText(src).replace(/^export /,'')).join('\n');
const m=src.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text==='modelOpportunity');
const body=m.body.getText(src);const end=body.indexOf('const top = price.high ?? price.value ?? 0;');assert(end>0);
expr+='\nasync function readPrice(opportunity,cardFactList,currency,now,twinPrices=[]){'+body.slice(1,end)+'return {price, priceNature, supported:priceSupported({price}), reach:bestCaseReach({price,daysToCash:{value:1,provenance:"EVIDENCE"},competitiveAward:false,directCost:{value:0},agreedValue:0,agreedDeals:0,repeatable:false},10000,30),contests};}\nreturn {readPrice,priceSupported};';
const api=new Function(...Object.keys(inputs),compile(expr))(...Object.values(inputs));
const scope={id:'controlled',projectId:'controlled-project',title:'Local mailer edition advertising',payer:'local advertisers',offerScope:'mailer edition advertising',currency:'USD',priceCents:null};
const cases=[
['documented mailer asks, controlled range-field mapping','Other mailer edition operators list ad slots for $150–$300 on their own websites.',scope,false],
['same ask with existing raw card price','Other mailer edition operators list ad slots for $150–$300 on their own websites.',{...scope,priceCents:15000},false],
['documented Nov23 critical bug bounty, verbatim audited source','GitHub Inc pays $10,000 per slot for a critical finding in its public bug bounty program',{...scope,title:'GitHub spreadsheet service',payer:'GitHub Inc',offerScope:'Spreadsheet deliverable'},false],
['test literal for same Nov23 payout without per-slot','GitHub\'s own bug bounty program page states the program pays researchers $10,000 for a valid critical vulnerability via HackerOne.',{...scope,title:'GitHub spreadsheet service',payer:'GitHub Inc',offerScope:'Spreadsheet deliverable'},false],
['controlled seller fee','Mailer edition sellers pay a listing fee of $150.',scope,false],
['controlled no exchange shown','The mailer edition advertising project mentions $150 in a planning document.',scope,false],
['controlled off market','The homeowners paid $1200 for small roof repairs.',scope,false],
['controlled supplier cost','Printers pay $200 for ink supplies.',scope,false],
['documented real aggregate literal, controlled field mapping','with a stated annual worth of $4,500,000',{...scope,title:'Washington cooperative contract',payer:'Washington buyers',offerScope:'cooperative contract services'},false],
['controlled paid range with two sold figures','Local advertisers paid $150 to $300 for mailer edition advertising.',scope,true],
['controlled seller is buyer of another service','Etsy sellers pay $20 for product photos.',{...scope,title:'Etsy product photos',payer:'Etsy sellers',offerScope:'product photos'},true],
['controlled per-held periodic sale','Carriers paid $29 per truck per month for fleet tracking.',{...scope,title:'Fleet tracking subscription',payer:'carriers',offerScope:'fleet tracking'},true],
['controlled valid stated complete paid price only as recommendation','Local advertisers paid $150 for mailer edition advertising.',{...scope,controlledKind:'RECOMMENDATION'},false],
['controlled valid recurring per-period sale','Local advertisers paid $150 per month for mailer edition advertising.',scope,true],
['controlled established sale price','Local advertisers paid $150 for mailer edition advertising.',scope,true],
['controlled same-scope planning price proposal, no observed payment','Local mailer edition advertising project proposes $150 to $300 for local advertisers.',{...scope,controlledKind:'RECOMMENDATION',expectedHypothetical:true},false],
['controlled another deliverable cost offered as recommendation','Printers pay $200 for ink supplies.',{...scope,controlledKind:'RECOMMENDATION'},false],
['controlled contested evidence is not an explicit proposal','The mailer edition advertising project mentions $99999 in a planning document, but this source does not match the proposed offer.',scope,false],
['controlled proposal built on explicit mismatch','We propose $99999 for mailer edition advertising, but this source does not match the proposed offer.',{...scope,controlledKind:'RECOMMENDATION'},false],
['controlled established sale price raw','Local advertisers paid $150 for mailer edition advertising.',{...scope,priceCents:15000},true],
];
(async()=>{
const results=[];
for(const [name,value,op,expected] of cases){
 const fields=op.priceCents===null?'revenueRange':'price';
 const f={id:'controlled-fact',kind:op.controlledKind??'EVIDENCE',claimId:'controlled-claim',field:fields,value};
 const reading=inputs.readPriceEvidence(value,op);
 const result=await api.readPrice(op,async()=>[f],'USD',new Date('2026-12-30T12:00Z'));
 const observed=result?.supported===true;
 const mustHold=op.priceCents===null&&!reading.counts&&!op.expectedHypothetical;
 const holdCorrect=!mustHold||(!result.price||result.price.low===null&&result.price.high===null&&result.price.value===null&&result.price.provenance==='UNKNOWN'&&result.reach===0);
 const hypotheticalCorrect=!op.expectedHypothetical||(result.price?.provenance==='ASSUMPTION'&&result.price.high===300&&result.reach===300);
 results.push({name,expected,observed,pass:observed===expected&&holdCorrect&&hypotheticalCorrect,holdCorrect,hypotheticalCorrect,reading,figures:inputs.readMoneyFigures(value,'USD'),result});
}
console.log(JSON.stringify({classification:'CONTROLLED card field transport of documented historical audit literals or labeled controls, exact native source price branch and priceSupported, no real new plan or action',source:crypto.createHash('sha1').update('blob '+Buffer.byteLength(file)+'\0'+file).digest('hex'),passed:results.filter(r=>r.pass).length,total:results.length,results},null,2));if(results.some(r=>!r.pass))process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
