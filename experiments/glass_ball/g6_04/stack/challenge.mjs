// Controlled G3-03r regression extension. All candidate edits stay in a temporary directory.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync, writeFileSync, mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {spawnSync} from 'node:child_process';

const [harness, owner, projection] = process.argv.slice(2).map(x=>resolve(x));
const read=p=>readFileSync(p,'utf8');
const sha=s=>createHash('sha256').update(s).digest('hex');
const raw=read(harness);
assert.equal(sha(raw),'89f6604964fb51a1dad66d4c6af758e1a3002d54bfeaa27fdbc8eb822bf69038');
const replace=(body,anchor,change)=>{
  assert.equal(body.split(anchor).length,2,anchor);
  return body.replace(anchor,()=>change);
};
const cases=`
if(tests!==24 || failures.length) throw Error('Original G3 replay regressed: '+JSON.stringify(failures));
db.exec('DELETE FROM goal_outcomes; DELETE FROM cash_money_entries;');
goal.target.metric='COLLECTED_CASH';
goal.dueAt=stamp(50);
goal.monthly=true;
money('CUSTOMER_PAYMENT',1200,2);
money('SETTLEMENT',1200,2);
const samples=[];
async function tick(day,label,payment,settlement,evict){
  const before=lastReadings.get('g')?.target;
  const now=await readTarget(goal,at(day));
  const pair=t=>[t.recurringAttribution?.unclassifiedCustomerPaymentCents??null,
                 t.recurringAttribution?.unclassifiedSettlementCents??null];
  if(!before || JSON.stringify(pair(now))!==JSON.stringify([payment,settlement]) ||
      before.achievedCents!==0 || now.achievedCents!==0 || now.proven ||
      await check('g',at(day))!==0 || history()!=='') throw Error('Invalid fixture: '+label);
  if(label==='clock advances with unchanged monetary amounts'){
    if(before.since===now.since || JSON.stringify(pair(before))!==JSON.stringify(pair(now)))throw Error('Clock control did not isolate the moving window');
  }
  if(label==='settlement changes without payment change'){
    if(before.since!==now.since || pair(before)[0]!==pair(now)[0] || pair(before)[1]===pair(now)[1])throw Error('Settlement control lost isolation');
  }
  const held=lastReadings.has('g'), stampPresent=lastInputs.has('g');
  samples.push({label,before:pair(before),current:pair(now),since:[before.since,now.since],
                held,stampPresent,expectedHeld:!evict});
  test(held===!evict && stampPresent===!evict,label);
}
await hold(30);
await tick(31,'unchanged monthly amounts',1200,1200,false);
await hold(31);
await tick(33,'expired unclassified payment and settlement',0,0,true);
await hold(33);
money('CUSTOMER_PAYMENT',400,33);
await tick(34,'new unclassified payment',400,0,true);
// The month advances while both unclassified amounts stay unchanged. Keep the reading.
await hold(34);
await tick(35,'clock advances with unchanged monetary amounts',400,0,false);
// Freeze the clock. Settlement alone now changes. Evict without crediting revenue.
await hold(35);
money('SETTLEMENT',400,35);
await tick(35,'settlement changes without payment change',400,400,true);
db.exec('DELETE FROM cash_money_entries;');
goal.monthly=false;
await hold(7);
goal.target.setAt=stamp(4);
await tick(7,'ordinary target start changed',null,null,true);
db.close();
`;
const augmented=replace(replace(replace(raw,'goalScope:()=>({recurring:null})',
  "goalScope:()=>({recurring:goal.monthly?'MONTHLY':null})"),'db.close();',cases),
  'plan:hash(plan),passed','samples,plan:hash(plan),passed');
const status='prior.recurringAttribution?.status === current.recurringAttribution?.status';
const guard=status+` &&
      prior.recurringAttribution?.unclassifiedCustomerPaymentCents === current.recurringAttribution?.unclassifiedCustomerPaymentCents &&
      prior.recurringAttribution?.unclassifiedSettlementCents === current.recurringAttribution?.unclassifiedSettlementCents &&
      (current.recurringAttribution !== undefined || prior.since === current.since)`;
const work=mkdtempSync(join(tmpdir(),'g3-challenge-'));
const result={controlled:true,node:process.version,harness_sha256:sha(raw),augmented_sha256:sha(augmented),runs:[]};
try {
  const suite=join(work,'suite.mjs'),file=join(work,'plan.ts');
  writeFileSync(suite,augmented);
  for (const [scope,source,originalBlob] of [
    ['g3_owner',read(owner),'eeeea246282e981c84e2798b2fe2c2854496af02'],
    ['combined',read(join(projection,'server/services/goals/plan.ts')),'4bafbaf304c3500d7acbeb3baed637b7cb1e6613'],
  ]) {
    const candidate=replace(source,status,guard);
    for (const [variant,contents] of [['existing',source],['local_guard',candidate]]) {
      writeFileSync(file,contents);
      const r=spawnSync(process.execPath,['--no-warnings',suite,projection,file],{encoding:'utf8'});
      if(!r.stdout)throw Error(r.stderr);
      const row=JSON.parse(r.stdout);
      const prior=variant==='existing';
      if(prior)assert.equal(row.plan,originalBlob);
      assert.equal(row.tests,30);
      assert.deepEqual(row.failures,prior?row.samples.filter(x=>!x.expectedHeld).map(x=>x.label):[]);
      assert.equal(r.status,prior?1:0);
      result.runs.push({scope,variant,exit:r.status,...row});
    }
  }
  console.log(JSON.stringify(result,null,2));
} finally {
  rmSync(work,{recursive:true,force:true});
}
