import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
import {DatabaseSync} from 'node:sqlite';
const [planPath, targetPath, setPath, ledgerPath]=process.argv.slice(2);
const [plan,target,set,ledger]=[planPath,targetPath,setPath,ledgerPath].map(p=>readFileSync(p,'utf8'));
const hash=s=>createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
const strip=s=>stripTypeScriptTypes(s.replace(/^export /gm,'').replace(/^import type .*;\n/gm,''),{mode:'transform'});
const extract=(s,a,b)=>s.slice(s.indexOf(a),s.indexOf(b,s.indexOf(a)));
const sql=new DatabaseSync(':memory:');sql.exec('CREATE TABLE cash_money_entries (opportunity_id TEXT,project_id TEXT,currency TEXT,occurred_at TEXT,kind TEXT,amount_cents INTEGER)');
const query={all:async(q,p)=>sql.prepare(q).all(...p)};
const metric=Function(strip(extract(target,'export const METRIC_RULES','/**\n * Whether the owner removed'))+'\nreturn achievedFrom')();
const totals=Function('getDb',strip(extract(ledger,'export async function totalsByKind','/**\n * Payments a person'))+'\nreturn totalsByKind')(()=>query);
const setApi=Function(strip(set)+'\nreturn {candidateFromPathway,candidateFromStrategy,candidateFromArrangement,buildPlanSet,rebuildAfter,calibrationFor}')();
const functions=extract(plan,'const EXECUTED_KINDS','export interface Continuation')+extract(plan,'export function composeGoalReadings','/** Compact readings');
const stubs={getDb:()=>query,achievedFrom:metric,planCalibration:()=>({calibrated:false,basis:'test',observations:0}),readTimelines:()=>null,heldDistribution:()=>null,legsOf:()=>null,outcomeSupport:()=>null,tradeOffs:()=>[],...setApi};
const {readOpeningLedger,composeGoalReadings}=Function(...Object.keys(stubs),strip(functions)+'\nreturn {readOpeningLedger,composeGoalReadings}')(...Object.values(stubs));
const f=value=>({value,status:'PROVEN',low:null,high:null,basis:'fixture'});
function p(id,group=id){
 return {opportunityId:id,title:id,origin:'CARD',producedBy:'manual',fulfiller:f('owned'),frequency:f('once'),acquisition:{method:'DIRECT',basis:'test'},correlationGroup:group,channel:f('direct'),buyer:f(group),acquisitionCost:f(1),fulfilmentCost:f(1),counts:{unknown:0,estimated:0,proven:7},permissionsMissing:[],rights:f('yes'),capital:f(1),daysToCash:f(1),contribution:{p10:0,p50:100,p90:200},executable:true,motivation:f('need'),moves:[],notExecutable:[]};
}
const fixtures=[
{label:'own payment and cost on different openings',metric:'CONTRIBUTION',rows:[['a','CUSTOMER_PAYMENT',20000],['b','COST',10000]],paths:[p('a'),p('b')],obs:100,residual:0,individual:{a:200,b:-100}},
{label:'negative adverse net only',metric:'CONTRIBUTION',rows:[['a','COST',7000]],paths:[p('a')],obs:-70,residual:0,individual:{a:-70}},
{label:'refund reverses previously paid receipts',metric:'COLLECTED_CASH',rows:[['a','CUSTOMER_PAYMENT',9000],['b','REFUND',12000]],paths:[p('a'),p('b')],obs:-30,residual:0,individual:{a:90,b:-120}},
{label:'same candidate shape does not hide two actual distinct own receipts',metric:'COLLECTED_CASH',rows:[['a','CUSTOMER_PAYMENT',9000],['b','CUSTOMER_PAYMENT',12000]],paths:[p('a','same'),p('b','same')],obs:210,residual:0,individual:{a:90,b:120}},
{label:'unrepresented project cost preserved signed residual',metric:'CONTRIBUTION',rows:[['a','CUSTOMER_PAYMENT',10000],['unrepresented','COST',2000]],paths:[p('a')],obs:100,residual:-20,individual:{a:100}},
{label:'unattributed signed cost / payment not silently credited',metric:'CONTRIBUTION',rows:[['a','CUSTOMER_PAYMENT',10000],[null,'COST',2500]],paths:[p('a')],obs:100,residual:-25,individual:{a:100}},
{label:'booked pipeline not first cash',metric:'COLLECTED_CASH',rows:[['a','PIPELINE_AGREED',50000]],paths:[p('a')],obs:0,residual:0,individual:{a:0}},
{label:'paid not settled for settled-cash goal',metric:'SETTLED_CASH',rows:[['a','CUSTOMER_PAYMENT',50000],['a','SETTLEMENT',12000]],paths:[p('a')],obs:120,residual:0,individual:{a:120}},
{label:'foreign currency, project and preceding period excluded',metric:'CONTRIBUTION',rows:[['a','CUSTOMER_PAYMENT',10000],['a','COST',3000,'EUR'],['a','REFUND',1000,'USD','foreign'],['a','REFUND',1000,'USD','p','2026-11-30']],paths:[p('a')],obs:100,residual:0,individual:{a:100}},
];
fixtures.push(
{label:'overlapping modeled alternatives never multiply one receipt',metric:'COLLECTED_CASH',rows:[['a','CUSTOMER_PAYMENT',10000],['b','CUSTOMER_PAYMENT',5000],['c','CUSTOMER_PAYMENT',2000]],paths:[p('a'),p('b'),p('c')],obs:170,residual:0,individual:{a:100,b:50,c:20},variants:[['a','b'],['a','c'],['a','a','b']]},
{label:'missing own ledger does not invent attribution',metric:'CONTRIBUTION',rows:[['a','COST',5000],['b','CUSTOMER_PAYMENT',1000]],paths:[p('a'),p('b')],obs:0,residual:-40,individual:{a:0,b:0},missing:true}
);
const results=[];
for(const fixture of fixtures){
 sql.exec('DELETE FROM cash_money_entries');for(const [id,k,c,cur='USD',pr='p',date='2026-12-03'] of fixture.rows)sql.prepare('INSERT INTO cash_money_entries VALUES (?,?,?,?,?,?)').run(id,pr,cur,date,k,c);
 const target={projectId:'p',currency:'USD',since:'2026-12-01',metric:fixture.metric,remainingCents:100000,daysLeft:10,capitalCeilingCents:10000};
 target.achievedCents=metric(fixture.metric,await totals(target));
 const own=fixture.missing?null:await readOpeningLedger(target);
 const variants=fixture.variants?.map((members,index)=>({key:String(index),members:members.map(id=>'title for '+id),memberIds:members,feasible:true,changes:[],settledP10:100,settledP50:200+index,settledP90:300,committed:100}));
 const {planSet}=composeGoalReadings({objective:{requiredConfidence:{value:null},targets:{upside:{source:'DEFAULT'},downsideProtection:{source:'DEFAULT'}}},target,portfolio:null,pathways:{pathways:fixture.paths},arrangements:[],reconstruction:variants?{baseline:variants[0],best:variants[1],rounds:[{tried:variants}]}:null,acceptance:{status:'CANDIDATE',candidate:null,accepted:null},ledger:own});
 const observations=Object.fromEntries(fixture.paths.map(x=>[x.opportunityId,own?.get(x.opportunityId)?.observed??0]));
 results.push({label:fixture.label,observed:planSet.collections.observed,unattributed:planSet.unattributedObserved,goal:target.achievedCents/100,observations,pass:planSet.collections.observed===fixture.obs&&planSet.unattributedObserved===fixture.residual&&Object.keys(fixture.individual).every(id=>observations[id]===fixture.individual[id])});
}
const out={classification:'Controlled native source-slice replay of real grouped SQLite ledger query, target metric and goal set builder; fixture receipt rows, not real market evidence',blobs:{plan:hash(plan),target:hash(target),planSet:hash(set),cashLedger:hash(ledger)},total:results.length,passed:results.filter(r=>r.pass).length,results};
console.log(JSON.stringify(out,null,2));if(out.passed!==out.total)process.exitCode=1;
