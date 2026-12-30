// Offline only. Run against an isolated, locally trusted G2-91 source projection.
// Native TS functions, ordinary need with explicit scope. All data and IO are controlled fixtures.
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { test } from 'node:test';
const base = process.argv[2] || '.';
const file = p => readFileSync(base + '/server/' + p + '.ts', 'utf8');
const slice = (s, first, last) => {
  const a = s.indexOf(first), b = s.indexOf(last, a);
  assert(a >= 0 && b > a, first);
  return s.slice(a, b);
};
const model = file('services/planning/revisionModel'), answers = file('services/cash/answers');
const code = [
  file('domain/executionAskTransport').replace(/^import .*;$/gm, ''),
  slice(model, 'const integer = ', '/** Existing component reconstruction'),
  slice(model, 'function sourceValidity(', '/** Exact arrangement inputs'),
  slice(answers, 'function sameExecutionRefreshScope(', '/** `writeEvidenceAnswer`'),
  slice(file('services/russell/roundMissions'), 'export function roundOutcome(', '/**\n * Every row a paged read'),
].join('\n').replace('export { EXECUTION_EVIDENCE_FIELDS };','').replace(/^export /gm,'');
const js = stripTypeScriptTypes(code, { mode:'transform' }).replace(/\bimport\(/g, 'readModule(');
const field = 'paymentFees', common = { projectId: 'p', opportunityId: 'o' };
const iso = () => new Date().toISOString();
const day = delta => new Date(Date.now() + 86400000 * delta).toISOString();
function scenario() {
  const need = { ...common, id:'need', requestKey:'question:o:' + field, state:'OPEN' };
  const missions = new Map(), candidates = new Map(), fragments = new Map(), claims = new Map();
  const events = [], edges = [];
  let card = null, opening;
  const list = async (_, kind) => kind === 'CASH_EXECUTION_ASK_RESCOPED' ? edges : events.filter(e => e.kind === kind);
  const deps = {
    createHash, BRAIN:'BRAIN', PATHWAY_ROUND_ASKED:'CASH_PATHWAY_ROUND_ASKED', ANY_NAMED_MARKET:'the market this question names',
    getDb: () => ({ dialect:'sqlite', transaction: async fn => fn() }),
    getClaim: async id => claims.get(id), getFragment: async id => fragments.get(id),
    getOpportunity: async () => opening, getCandidates: async () => candidates,
    candidateStates: async () => new Map(), missionsForCandidates: async () => missions,
    citableClaims: async id => [...claims.values()].filter(c => c.orchestrationId === id),
    listNeeds: async () => [need], questionKey: () => need.requestKey,
    executionForecastEvidenceAuthority: async () => ({}),
    cashEventsOfKindInProject: list, cashEventsOfKind: list,
    cardFact: async () => card,
    recordEvidenceFact: async ({value,claimId,needId}) => {
      assert.equal(card, null);
      card = { ...common, field, kind:'EVIDENCE', id:'fact', decidedBy:'BRAIN', value, claimId, needId, updatedAt:iso() };
      return true;
    },
    replaceEvidenceFactIfStill: async ({previous,value,claimId,needId}) => {
      assert.deepEqual(previous, card);
      card = { ...card, value, claimId, needId, updatedAt:iso() };
      return true;
    },
    recordCashEvent: async e => events.push({ ...structuredClone(e), id:'receipt-' + events.length, createdAt:iso() }),
    readModule: async () => ({ ...deps, ...api }),
  };
  const api = new Function(...Object.keys(deps), js + '\nreturn {scopeExecutionAsk, executionDimensionsDeclaration, executionAskWitnesses, executionReadConflicts, writeExecutionEvidenceAnswer};')(...Object.values(deps));
  function add(id, payer, basisPoints) {
    opening = {id:'o', projectId:'p', payer, currency:'USD', offerScope:'Per online order'};
    const dimensions = {geography:'Michigan', timeframe:'December sample', population:payer, definitions:opening.offerScope};
    if (need.candidateId) edges.push({ ...common, id:'edge-' + id, kind:'CASH_EXECUTION_ASK_RESCOPED', actorRef:'BRAIN', createdAt:iso(),
      detail:{needId:need.id, requestKey:need.requestKey, previousCandidateId:need.candidateId, candidateId:id} });
    need.candidateId = id;
    need.nextStep = 'Processing fee?' + api.executionDimensionsDeclaration(dimensions);
    const statement = api.scopeExecutionAsk(need.nextStep, opening, field, need);
    const orchestrationId = 'round-' + id, fragmentId = 'fragment-' + id;
    candidates.set(id, {id, projectId:'p', statement});
    fragments.set(fragmentId, { ...dimensions, id:fragmentId, question:statement, orchestrationId, projectId:'p' });
    missions.set(id, [{projectId:'p', candidateId:id, state:'DONE', id:'mission-' + id, orchestrationId}]);
    claims.set(id, { id, orchestrationId, fragmentId, sourceUrl:'https://fixture.invalid/' + id, sourceDate:day(-2),
      claim:JSON.stringify({basisPoints, fixedCents:30}), evidenceExcerpt:'Processing fee: ' + basisPoints + ' bps + 30 cents per order.',
      retrievalState:'RETRIEVED', accepted:true, sourced:true, derived:false, claimType:'SOURCED_FACT',
      validationState:'SOURCED', contradictionState:'UNCHALLENGED', geography:dimensions.geography,
      timeframe:dimensions.timeframe, population:payer, definition:dimensions.definitions,
      scopeMatch: {geography:'MATCH', timeframe:'MATCH', population:'MATCH', definitions:'MATCH', basis:dimensions} });
  }
  const write = id => api.writeExecutionEvidenceAnswer({ opportunity:opening, field, claim:claims.get(id), needId:need.id }, claims.get(id).claim);
  const witness = async (id, mode = 'READ_CURRENT') => (await api.executionAskWitnesses('p', [{
    ...common, field, needId:need.id, claimId:id, orchestrationId:'round-' + id, fragmentId:'fragment-' + id,
  }], mode))[0];
  return { add, write, witness, claims, missions, events, edges, card:() => card };
}

async function chain(lastRate=300) {
  const s = scenario();
  for (const [id, payer, rate] of [['A1','Alpha buyer',300], ['B','Bravo buyer',400], ['C','Charlie buyer',300]]) {
    s.add(id,payer,rate);
    assert.equal(await s.write(id),true,id);
    assert.equal((await s.witness(id))?.candidateId,id);
  }
  // B ages out. C will be proved out-of-scope by its own receipt. A1 is applicable again.
  s.claims.get('B').validUntil = day(-1);
  s.add('A2','Alpha buyer',lastRate);
  assert.equal(await s.witness('A1'),null);
  assert.equal(await s.witness('A1','DIFFERENT_OPENING'),null);
  assert.equal(await s.witness('C'),null);
  assert.deepEqual((await s.witness('C','DIFFERENT_OPENING')).eventIds,['edge-A2']);
  return s;
}
test('returning to A requires a new candidate, exact C exclusion and no duplicate write',async()=>{
  const s=await chain();
  assert.equal(await s.write('A1'),'EXECUTION_SOURCE_NOT_CURRENT');
  assert.equal(await s.write('A2'),true);
  assert.equal((await s.witness('A2')).candidateId,'A2');
  const count=s.events.length;
  assert.equal(await s.write('A2'),true);
  assert.equal(s.events.length,count);
  s.edges[1].actorRef='PERSON';
  assert.equal(await s.witness('A2'),null);
});
for (const state of ['DONE','RUNNING','FAILED','CANCELLED']) {
  test('A1 contradiction survives latest '+state+' on write',async()=>{
    const s=await chain(500);
    s.missions.get('A1').push({id:'retry', candidateId:'A1', projectId:'p', state, orchestrationId:'retry-round'});
    const count=s.events.length;
    assert.equal(await s.write('A2'),'OUTRANKED');
    assert.equal(s.card().claimId,'C');
    assert.equal(s.events.length,count);
  });
  test('A1 contradiction survives latest '+state+' on read and settlement',async()=>{
    const s=await chain();
    assert.equal(await s.write('A2'),true);
    // New citable disagreement discovered in the original completed attempt.
    s.claims.set('rival',{...s.claims.get('A1'), id:'rival', claim:JSON.stringify({basisPoints:450,fixedCents:30}),
      evidenceExcerpt:'Processing fee: 450 bps + 30 cents per order.'});
    s.missions.get('A1').push({id:'retry', candidateId:'A1', projectId:'p', state, orchestrationId:'retry-round'});
    assert.equal(await s.witness('A2'),null);
    assert.equal(await s.write('A2'),'OUTRANKED');
  });
}

test('without proof for every older divergent witness C must hold',async()=>{
  const s=scenario();
  s.add('A1','Alpha buyer',300);
  assert.equal(await s.write('A1'),true);
  s.add('B','Bravo buyer',400);
  assert.equal(await s.write('B'),true);
  s.add('C','Charlie buyer',550);
  assert.equal(await s.write('C'),'OUTRANKED');
  assert.equal(s.card().claimId,'B');
  assert.equal(await s.witness('B'),null);
  assert.deepEqual((await s.witness('A1','DIFFERENT_OPENING')).eventIds,['edge-B','edge-C']);
});
test('expired A1 stays expired; exclusion of different C requires its intact correction',async()=>{
  const s=await chain(500);
  s.claims.get('A1').validUntil=day(-1);
  assert.equal(await s.write('A2'),true);
  assert.equal((await s.witness('A2')).candidateId,'A2');
  const correction=s.events.find(e => e.kind==='CASH_CARD_FACT_WITHDRAWN' && e.detail.replacingClaimId==='A2');
  assert.equal(correction.detail.claimId,'C');
  correction.detail.priorAnswerEventId='other';
  assert.equal(await s.witness('A2'),null);
  assert.equal(await s.write('A2'),'OUTRANKED');
});
test('a pending current round is never positive evidence',async()=>{
  const s=await chain();
  s.missions.get('A2')[0].state='RUNNING';
  assert.equal(await s.write('A2'),'EXECUTION_SOURCE_NOT_CURRENT');
  assert.equal(s.card().claimId,'C');
});
