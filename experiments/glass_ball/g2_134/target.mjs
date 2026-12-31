import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
import {DatabaseSync} from 'node:sqlite';
const [planPath,targetPath,ledgerPath]=process.argv.slice(2);
const [plan,targetSource,ledgerSource]=[planPath,targetPath,ledgerPath].map(p=>readFileSync(p,'utf8'));
const blob=s=>createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
const strip=s=>stripTypeScriptTypes(s.replace(/^export /gm,''),{mode:'transform'});
const extract=(s,a,b)=>{const i=s.indexOf(a),j=s.indexOf(b,i+1);if(i<0||j<0)throw Error('missing '+a);return s.slice(i,j)};
const sql=new DatabaseSync(':memory:');
sql.exec('CREATE TABLE cash_money_entries (id TEXT,opportunity_id TEXT,project_id TEXT,currency TEXT,occurred_at TEXT,kind TEXT,amount_cents INTEGER)');
let queries=[];
const query={all:async(q,p)=>{queries.push({q,p});return sql.prepare(q).all(...p);}};
const totalsByKind=Function('getDb',strip(extract(ledgerSource,'export async function totalsByKind','/**\n * Payments a person'))+'\nreturn totalsByKind')(()=>query);
const source=extract(targetSource,'export const GOAL_METRIC_LABEL','export type SetTargetResult');
const {readTarget,achievedFrom}=Function('totalsByKind','readObjective','workstreamEventsOfKind','daysLeftOf',strip(source)+'\nreturn {readTarget,achievedFrom}')(
 totalsByKind,
 words=>({recurring:words==='monthly'?'MONTHLY':null,industry:null,hoursPerWeek:null,capitalAssumed:null,capitalCeiling:null}),
 async()=>[],
 ()=>10
);
const readOpeningLedger=Function('achievedFrom','getDb',strip(extract(plan,'const EXECUTED_KINDS','export interface Continuation'))+'\nreturn readOpeningLedger')(achievedFrom,()=>query);
const NOW='2026-12-18T15:00:00.000Z', START='2026-12-01T00:00:00.000Z', BEFORE='2026-12-18T14:59:59.999Z', AFTER='2026-12-18T15:00:00.001Z';
const row=(kind,cents,at=BEFORE,cur='USD',project='p',opportunity='a')=>({kind,cents,at,cur,project,opportunity});
const cases=[
 {name:'future payment cannot reach target or prove first cash',rows:[row('CUSTOMER_PAYMENT',15000,AFTER)],expected:0,achieved:false,proven:false,observed:0,collected:false,executed:false},
 {name:'payment exactly at as-of boundary is included',rows:[row('CUSTOMER_PAYMENT',15000,NOW)],expected:15000,achieved:true,proven:true,observed:150,collected:true,executed:true},
 {name:'payment exactly at goal start is included',rows:[row('CUSTOMER_PAYMENT',9000,START)],expected:9000,achieved:false,proven:true,observed:90,collected:true},
 {name:'pre-start and post-as-of receipt excluded; other currency and project excluded',rows:[row('CUSTOMER_PAYMENT',4000),row('CUSTOMER_PAYMENT',11111,'2026-11-30T23:59:59.999Z'),row('CUSTOMER_PAYMENT',22222,AFTER),row('CUSTOMER_PAYMENT',33333,BEFORE,'EUR'),row('CUSTOMER_PAYMENT',44444,BEFORE,'USD','x')],expected:4000,achieved:false,proven:true,observed:40,collected:true},
 {name:'future refund not applied early',rows:[row('CUSTOMER_PAYMENT',15000),row('REFUND',15000,AFTER)],expected:15000,achieved:true,proven:true,observed:150,collected:true},
 {name:'refund at boundary fully reverses balance but not prior arrival',rows:[row('CUSTOMER_PAYMENT',15000),row('REFUND',15000,NOW)],expected:0,achieved:false,proven:false,observed:0,collected:true},
 {name:'future settlement does not make funds available now',metric:'SETTLED_CASH',rows:[row('CUSTOMER_PAYMENT',15000),row('SETTLEMENT',15000,AFTER)],expected:0,achieved:false,proven:true,observed:0,collected:true,notCounted:15000},
 {name:'settlement at boundary counts against settled target',metric:'SETTLED_CASH',rows:[row('CUSTOMER_PAYMENT',15000),row('SETTLEMENT',15000,NOW)],expected:15000,achieved:true,proven:true,observed:150,collected:true,notCounted:0},
 {name:'future cost does not reduce historical contribution',metric:'CONTRIBUTION',rows:[row('CUSTOMER_PAYMENT',15000),row('COST',2000,AFTER)],expected:15000,achieved:true,proven:true,observed:150},
 {name:'future commitment release cannot release existing commitment early',metric:'CONTRIBUTION',rows:[row('CUSTOMER_PAYMENT',15000),row('UNPAID_COMMITMENT',8000),row('COMMITMENT_RELEASED',8000,AFTER)],expected:7000,achieved:false,proven:true,observed:70},
 {name:'commitment released exactly at boundary',metric:'CONTRIBUTION',rows:[row('CUSTOMER_PAYMENT',15000),row('UNPAID_COMMITMENT',8000),row('COMMITMENT_RELEASED',8000,NOW)],expected:15000,achieved:true,proven:true,observed:150},
 {name:'future pipeline agreement not executed or shown in historical pipeline',rows:[row('PIPELINE_AGREED',10000,AFTER)],expected:0,achieved:false,proven:false,observed:0,collected:false,executed:false,notCounted:0},
 {name:'pipeline agreement at boundary executed but not actual first cash',rows:[row('PIPELINE_AGREED',10000,NOW)],expected:0,achieved:false,proven:false,observed:0,collected:false,executed:true,notCounted:10000},
 {name:'trailing month excludes old cash and after-as-of cash',monthly:true,setAt:'2026-10-01T00:00:00.000Z',rows:[row('CUSTOMER_PAYMENT',5000,'2026-11-18T15:00:00.000Z'),row('CUSTOMER_PAYMENT',7000,'2026-11-18T14:59:59.999Z'),row('CUSTOMER_PAYMENT',9000,AFTER)],expected:5000,achieved:false,proven:true,observed:50},
 {name:'project-level receipt included in target but not opening',rows:[row('CUSTOMER_PAYMENT',5000,BEFORE,'USD','p',null),row('CUSTOMER_PAYMENT',6000)],expected:11000,achieved:true,proven:true,observed:60},
 {name:'as-of preceding future target start leaves empty interval',setAt:AFTER,rows:[row('CUSTOMER_PAYMENT',15000,AFTER)],expected:0,achieved:false,proven:false,observed:0,collected:false},
 {name:'after-cutoff rows deliberately appear before wall-clock now yet unavailable historically',rows:[row('CUSTOMER_PAYMENT',15000,'2026-12-19T00:00:00.000Z')],expected:0,achieved:false,proven:false,observed:0,collected:false},
 {name:'future signed reversal cannot prematurely invalidate achieved target',rows:[row('CUSTOMER_PAYMENT',15000,NOW),row('REFUND',25000,AFTER)],expected:15000,achieved:true,proven:true,observed:150}
];
const goalFor=f=>({id:'g',intent:f.monthly?'monthly':'cash',outcome:'',target:{metric:f.metric??'COLLECTED_CASH',projectId:'p',currency:'USD',amountCents:10000,setAt:f.setAt??START,capitalCeilingCents:1000,hoursCeiling:null,resources:null,capitalBeforeProofCents:100,capitalPerWeekCents:null}});
function insert(rows){sql.exec('DELETE FROM cash_money_entries');rows.forEach((r,i)=>sql.prepare('INSERT INTO cash_money_entries VALUES (?,?,?,?,?,?,?)').run(String(i),r.opportunity,r.project,r.cur,r.at,r.kind,r.cents))}
const results=[];
for(const f of cases){
 insert(f.rows);queries=[];const target=await readTarget(goalFor(f),new Date(NOW));const ledger=await readOpeningLedger(target),entry=ledger.get('a')??{observed:0,collected:false,executed:false};
 const actual={achievedCents:target.achievedCents,remainingCents:target.remainingCents,achieved:target.achieved,proven:target.proven,asOf:target.asOf,...entry,notCounted:target.notCounted.reduce((n,r)=>n+r.cents,0)};
 const expected={achievedCents:f.expected,remainingCents:Math.max(0,10000-f.expected),achieved:f.achieved,proven:f.proven,observed:f.observed,...(f.collected===undefined?{}:{collected:f.collected}),...(f.executed===undefined?{}:{executed:f.executed}),...(f.notCounted===undefined?{}:{notCounted:f.notCounted})};
 results.push({name:f.name,expected,actual,queries:queries.map(r=>r.p),pass:Object.entries(expected).every(([k,v])=>actual[k]===v)});
}
insert([row('CUSTOMER_PAYMENT',15000,AFTER)]);queries=[];
const target=await readTarget(goalFor({}),new Date(NOW));await readOpeningLedger(target);
results.push({name:'both native grouped queries carry same inclusive snapshot instant',actual:{asOf:target.asOf,params:queries.map(r=>r.p)},expected:{asOf:NOW,params:['p','USD',START,NOW]},pass:target.asOf===NOW&&queries.length===2&&queries.every(r=>r.p.join('|')===['p','USD',START,NOW].join('|'))});
queries=[];
const generic=await totalsByKind({projectId:'p',currency:'USD',since:START});results.push({name:'generic ledger callers with no upper constraint retain previous semantics',actual:generic.CUSTOMER_PAYMENT,expected:15000,pass:generic.CUSTOMER_PAYMENT===15000&&queries[0].p.length===3});
const out={classification:'Controlled native readTarget -> totalsByKind and opening grouped ledger, SQLite fixtures; occurred_at only, not historic knowledge or real market outcome. Exact as-of, scoped currency/project/lower and upper, reported versus paid/settled separately.',blobs:{plan:blob(plan),target:blob(targetSource),cashLedger:blob(ledgerSource)},total:results.length,passed:results.filter(r=>r.pass).length,results};
console.log(JSON.stringify(out,null,2));if(out.passed!==out.total)process.exitCode=1;
