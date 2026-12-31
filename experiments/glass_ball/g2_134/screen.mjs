// Controlled native screen + selection replay: exact source functions; arrangement conversion and population validation adapters use deterministic fixture rows (no market receipt).
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
const [path, planPath]=process.argv.slice(2), s=readFileSync(path,'utf8'), plan=readFileSync(planPath,'utf8');
const hash=p=>{const b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
const fn=n=>{const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(s);if(!m)throw Error('missing fn '+n);const j=s.indexOf('\n}\n',m.index);return s.slice(m.index,j+3).replace(/^export /,'')};
const con=n=>s.match(new RegExp('^(?:export )?const '+n+'[^\\n]+','m'))[0].replace('export ','');
const names=['shareWithin','middle','losesMoneyPerDeal','unfavourableHigh','conservative','sellingDays','measuredReachTimingBounds','screenArrangement','cutReasonClass','samePopulationOfferKey','modelledTwinKey','designDifference','selectEstimatedArrangements'];
if(s.includes('function hardScreenMisfit('))names.splice(names.indexOf('screenArrangement'),0,'hardScreenMisfit');
const body=stripTypeScriptTypes([...['SCREEN_QUANTILE','TIER_PRICE_POSITION','EXPOSURE_WEIGHT','TIER_RANK','EXPOSURE_RANK','UPSIDE_SLOTS','LEADER_SLOTS','DESIGNS_PER_POPULATION','RESERVE_ARRANGEMENTS','CUT_RECORDED','designKey','paidKey','populationMarket'].map(con),...names.map(fn)].join('\n'));
const adapters={MAX_ESTIMATED_ARRANGEMENTS:12, CONTACTS_PER_DAY_BOUNDS:{low:20}, ARRANGEMENT_ID_PREFIX:'arr:', namesABuyerPopulation:n=>!!n,excludedBy:()=>false,breaksOperatingModel:()=>false,operatingFit:()=>({}),estimatedFromArrangement:a=>a.model, STRUCTURES:{PRODUCE:{needsSupply:false,label:'produce'},BROKER:{needsSupply:true,label:'broker'}}};
const {selectEstimatedArrangements,screenArrangement}=Function(...Object.keys(adapters),body+'\nreturn {selectEstimatedArrangements,screenArrangement}')(...Object.values(adapters));
const ref={kind:'CLAIM',ref:'controlled-source'};
const fixed=(v,provenance='ASSUMPTION',source=null,patch={})=>({value:v,low:v,high:v,provenance,source,note:'controlled',...patch});
const range=(low,high,provenance='UNKNOWN',source=null,patch={})=>({value:null,low,high,provenance,source,note:'controlled',...patch});
function arr(key, patch={}, options={}) {
 const value={tier:'DIRECT',p10:1000,p50:2000,p90:3000,observations:4};
 const {population=key,leader=false,design={},...rest}=options;
 const model={opportunity:{id:'arr:'+key,mechanism:'OTHER',industry:'fixture',currency:'USD',projectId:'controlled'},tier:'ESTIMATE',repeatable:false,price:range(1000,3000,'ASSUMPTION'),capital:fixed(0),hours:fixed(0),daysToCash:fixed(3),close:fixed(.5),respond:fixed(1),directCost:fixed(100),volume:fixed(1),agreed:false,agreedValue:0,agreedDeals:0,commission:null,competitiveAward:false,estimated:{arrangementKey:key,tier:'DIRECT',observations:4},...patch};
 return {key,label:'Controlled '+key,demand:{ref:population,name:'controlled buyers '+population},sector:'fixture',design:{base:'PRODUCE',funding:'ON_DELIVERY',aggregation:'INDIVIDUAL',repeat:'ONE_OFF',...design},leader,value,stress:{exposure:'BOUNDED'},model,...rest};
}
const goal={projectId:'controlled',currency:'USD',beforeProofCents:10000,remaining:10000,daysLeft:10,hoursAvailable:1,capitalAvailable:100,contactsPerDay:20,exclusions:[],limit:1};
const positive=arr('positive');
const modelTiming=arr('modeled-late',{daysToCash:fixed(14,'ASSUMPTION')},{leader:true});
const interval=arr('direct-interval',{daysToCash:fixed(14,'EVIDENCE',ref,{settlementBounds:{low:7,high:14}})});
const provedLate=arr('proved-late',{daysToCash:fixed(14,'EVIDENCE',ref,{settlementBounds:{low:11,high:14}})});
const missingSource=arr('unbound-timing',{daysToCash:fixed(14,'EVIDENCE')});
const modelHours=arr('modeled-hours',{hours:range(2,40)});
const provedHours=arr('proved-hours',{hours:range(2,4,'EVIDENCE',ref)});
const modelFund=arr('modeled-funding',{capital:range(110,250,'ASSUMPTION')});
const hardFund=arr('proved-minimum',{capital:range(110,250,'ASSUMPTION',ref,{fundingMinimum:{amount:110,field:'requiredCapital',sourceKind:'CLAIM',sourceRef:'controlled-source'}})});
const detached=arr('detached-minimum',{capital:range(110,250,'ASSUMPTION',ref,{fundingMinimum:{amount:110,field:'requiredCapital',sourceKind:'CLAIM',sourceRef:'wrong'}})});
const modelLoss=arr('modeled-loss',{directCost:fixed(4000,'ASSUMPTION')});
const intervalMargin=arr('interval-margin',{directCost:range(1000,6000,'EVIDENCE',ref),price:range(1000,3000,'EVIDENCE',ref)});
const hardLoss=arr('proved-loss',{directCost:range(3500,6000,'EVIDENCE',ref),price:range(1000,3000,'EVIDENCE',ref)});
const contested=arr('contested',{hours:range(2,4,'EVIDENCE',ref,{contested:{card:2,stated:0}})});
const rows=[];
function single(a,expected) {
 const result=selectEstimatedArrangements([positive,a],goal);
 const actual={picked:result.openings.map(r=>r.opportunity.id),reserve:result.reserve.map(r=>r.opportunity.id),cut:result.selection.cut.find(r=>r.arrangementKey===a.key),conversions:result.conversions.size,screen:screenArrangement(a.model,a,{remaining:goal.remaining,daysLeft:goal.daysLeft,contactsPerDay:goal.contactsPerDay,capital:goal.capitalAvailable,hours:goal.hoursAvailable})};
 const check={retained:actual.reserve.includes('arr:'+a.key)===expected,picked:actual.picked.join()==='arr:positive',noNumericalPromotion:actual.cut?.screen===0&&actual.cut?.upside===0&&actual.screen.value===0&&actual.screen.upside===0,reason:expected?/conditional fit/i.test(actual.cut?.reason):!/conditional fit/i.test(actual.cut?.reason),count:result.selection.cutCount===1&&actual.conversions===2};
 rows.push({name:a.key,expectedRetained:expected,actual,checks:check,pass:Object.values(check).every(Boolean)});
}
for(const a of [modelTiming,interval,missingSource,modelHours,modelFund,detached,modelLoss,intervalMargin,contested])single(a,true);
for(const a of [provedLate,provedHours,hardFund,hardLoss])single(a,false);
const peers=Array.from({length:9},(_,i)=>arr('peer-'+i));
let result=selectEstimatedArrangements([positive,...peers,modelTiming],goal);
rows.push({name:'positive reserve kept first, fixed limit',reserve:result.reserve.map(x=>x.opportunity.id),pass:result.reserve.length===6&&result.reserve.every(x=>x.opportunity.id.startsWith('arr:peer-'))});
const uncertain=Array.from({length:9},(_,i)=>arr('held-'+i,{daysToCash:fixed(14)}));
result=selectEstimatedArrangements([positive,...uncertain],goal);
rows.push({name:'conditional reserve bounded',reserve:result.reserve.map(x=>x.opportunity.id),pass:result.reserve.length===6&&result.openings.length===1&&result.selection.cutCount===9});
const duplicate=arr('duplicate',{daysToCash:fixed(14)},{population:'modeled-late'});
result=selectEstimatedArrangements([positive,modelTiming,duplicate],goal);
rows.push({name:'same population/design held once',reserve:result.reserve.map(x=>x.opportunity.id),pass:result.reserve.length===1&&result.openings.length===1&&result.selection.cutCount===2});
const reject=arr('excluded-stress',{}, {stress:{exposure:'EXCEEDS'}});
result=selectEstimatedArrangements([positive,reject],goal);
rows.push({name:'known stress exceeds remains hard',reserve:result.reserve.map(x=>x.opportunity.id),pass:result.reserve.length===0&&result.openings.length===1&&result.selection.cutCount===1});
// Actual refused-branch qualifier and lead declaration, extracted from the exact native consumer.
const planFn=(n)=>{const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(plan);if(!m)throw Error('missing fn '+n);return plan.slice(m.index,plan.indexOf('\n}\n',m.index)+3).replace(/^export /,'')};
const statements=plan.split('\n').filter(l=>/^    const (heldFit|qualify|refusedLead) =/.test(l)).join('\n');
const decide=Function('namesABuyerPopulation','isArrangementId','ARRANGEMENT_ID_PREFIX','inGoalScope',stripTypeScriptTypes([
  planFn('qualifyTest'),planFn('arrangementContribution'),planFn('leadingArrangement'),...(plan.includes('function conditionalFitTest(')?[planFn('conditionalFitTest')]:[]),
  'function chosen(arrangements, model, refusedAcceptance = {}) {',statements,
  'return {qualify, refusedLead, arrangementStepsAllowed: !!refusedLead};}'
].join('\n'))+'\nreturn chosen;')(n=>!!n,id=>id.startsWith('arr:'),'arr:',(a,m)=>a.filter(x=>(m.arrangementsInScope??a.map(y=>y.key)).includes(x.key)));
function decision(xs, opts={}) {
 const selected=selectEstimatedArrangements(xs,goal);
 const portfolio=opts.portfolio??null;
 const actual=decide(xs,{portfolio,arrangementSelection:selected.selection,arrangementsInScope:xs.map(x=>x.key),liveOpenings:0,excluded:[]},opts.acceptance);
 return {actual,selected};
}
function checkScoped(name,xs,key,link,condCount=1) {
 const {actual,selected}=decision(xs);
 const q=actual.qualify;
 const cond=selected.selection.conditionalFits??[];
 rows.push({name,decision:actual,selected:{picked:selected.openings.map(x=>x.opportunity.id),reserve:selected.reserve.map(x=>x.opportunity.id),conditionals:cond},pass:selected.openings.length===0&&cond.length===condCount&&cond[0]?.arrangementKey===key&&q.link===link&&q.test.includes('Controlled '+key)&&q.test.includes(cond[0].reason)&&q.test.includes('no sale or spend is authorized')&&q.by==='BRAIN'&&q.blocker===null&&!actual.arrangementStepsAllowed});
}
checkScoped('all-conditional timing with hard cut first',[provedLate,modelTiming],'modeled-late','SETTLES_IN_TIME');
checkScoped('all-conditional funding',[hardFund,modelFund],'modeled-funding','ECONOMICS');
checkScoped('all-conditional owner hours',[provedHours,modelHours],'modeled-hours','FULFILMENT');
checkScoped('all-conditional middle loss',[hardLoss,modelLoss],'modeled-loss','ECONOMICS');
checkScoped('condition precedence timing before funding',[arr('multi',{daysToCash:fixed(14),capital:range(110,250,'ASSUMPTION')})],'multi','SETTLES_IN_TIME');
checkScoped('condition precedence funding before labour',[arr('multi2',{hours:range(2,40),capital:range(110,250,'ASSUMPTION')})],'multi2','ECONOMICS');
checkScoped('bounded conditional reserve including identical duplicates',[modelTiming,duplicate,...uncertain],'modeled-late','SETTLES_IN_TIME',6);
let onlyHard=decision([provedLate,provedHours,hardFund,hardLoss]);
rows.push({name:'only hard cuts: no false conditional promotion',decision:onlyHard.actual,pass:!onlyHard.selected.selection.conditionalFits?.length&&onlyHard.actual.qualify.link==='REACHABLE_BUYER'&&onlyHard.selected.reserve.length===0});
let positiveBaseline=decision([positive,modelTiming],{portfolio:{best:{members:[{opportunityId:'arr:positive'}]},demand:[]}});
rows.push({name:'positive baseline continues original lead and generic qualifier',decision:positiveBaseline.actual,pass:positiveBaseline.actual.qualify.link==='REACHABLE_BUYER'&&positiveBaseline.actual.refusedLead?.key==='positive'&&positiveBaseline.selected.openings.map(x=>x.opportunity.id).join()==='arr:positive'});
let fullPositive=selectEstimatedArrangements([positive,...peers,modelTiming],goal);
rows.push({name:'positive reserve still fills first; no conditional metadata for discarded item',pass:!fullPositive.selection.conditionalFits?.length&&fullPositive.reserve.length===6&&fullPositive.reserve.every(x=>x.opportunity.id.startsWith('arr:peer-'))});
console.log(JSON.stringify({classification:'CONTROLLED_NATIVE_SCREEN_SELECTION, converted model fixture adapter; not market evidence or commercial approval',scenarioBlob:hash(path),planBlob:hash(planPath),passed:rows.filter(x=>x.pass).length,total:rows.length,rows},null,2));
if(rows.some(r=>!r.pass))process.exitCode=1;
