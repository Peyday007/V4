"""GB2 marginal research value policy. Scores are scheduling units, not
commercial probabilities or forecasts. No model or network dependencies."""
import hashlib
import json
import math
import statistics
import re
from collections import defaultdict

VERSION='marginal-action-v1'
# Prior work costs are explicit policy weights in relative time units. Replace
# them only with observed wall time from completed actions, never invented data.
COST_PRIORS={'direct_probe':1.0,'direct_deep':1.8,'linked_probe':1.5,'linked_deep':2.4,
             'source_search':1.0,'scope_reuse':0.8,'candidate_review':2.0,
             'priority_review':1.0,'unit_economics':1.0,'hypothesis':1.0,'established_refinement':1.6}
FACET_IMPORTANCE={'service_unit_economics':3,'brokerage_spread':3,'cash_timing':2.7,
                  'market_demand':2.9,'fulfillment_capacity':2.4,'acquisition':2.2,
                  'risk_and_obligations':2.2,'repeat_revenue':1.5}
EXPLORATORY={'direct_probe','linked_probe','source_search','hypothesis','scope_reuse'}

def action_id(action):
    fields=[action.get(k) for k in ('kind','model','facet','root','question','variant','claim_id','fingerprint')]
    return hashlib.sha256(json.dumps(fields,sort_keys=True).encode()).hexdigest()[:24]

def _observations(history):
    by_kind=defaultdict(list);by_facet=defaultdict(list);by_target=defaultdict(list)
    for row in history:
        if not isinstance(row,dict) or not isinstance(row.get('outcome'),dict):continue
        kind=row.get('kind');facet=row.get('facet')
        if kind not in COST_PRIORS:continue
        by_kind[kind].append(row);by_facet[kind,facet].append(row)
        by_target[row.get('model'),facet,kind].append(row)
    return by_kind,by_facet,by_target

def _useful(row):
    o=row['outcome']
    # A new claim by itself is a weak signal, a closed or repaired gate is
    # stronger. A search is useful only when its actual leads were later
    # examined successfully, not when the search returned lots of links.
    return (1.0 if (o.get('facet_progress') or o.get('review_resolved') or o.get('scoped_reuse') or o.get('refinement_progress') or o.get('lead_validated') or o.get('hypothesis_validated')) else .2 if o.get('new_claim_ids') else 0.0)

def _rate(rows):
    return (1+sum(_useful(r) for r in rows))/(2+len(rows))

def rank(actions,history):
    by_kind,by_facet,by_target=_observations(history)
    # Use observed timing relative to the median of completed actions; when
    # observations are sparse retain explicit priors. Cap influence of outliers.
    timings=[r['elapsed_seconds'] for rows in by_kind.values() for r in rows
             if isinstance(r.get('elapsed_seconds'),(int,float)) and 0<r['elapsed_seconds']<3600]
    scale=statistics.median(timings) if timings else None
    last_model={r.get('model'):i for i,r in enumerate(history) if isinstance(r,dict)}
    ranked=[]
    for original in actions:
        a=dict(original)
        kind=a['kind'];facet=a.get('facet');m=a.get('model')
        samples=by_facet[kind,facet];global_samples=by_kind[kind]
        # Hierarchical smoothing: local history is informative, but a single
        # lucky success or failed source cannot collapse the search frontier.
        local=_rate(samples);global_rate=_rate(global_samples)
        evidence_weight=len(samples)/(len(samples)+4)
        rate=max(.18,min(.9,evidence_weight*local+(1-evidence_weight)*global_rate))
        times=[r['elapsed_seconds'] for r in global_samples if isinstance(r.get('elapsed_seconds'),(int,float)) and 0<r['elapsed_seconds']<3600]
        prior=COST_PRIORS[kind]
        observed_cost=max(.35,min(6,statistics.median(times)/scale)) if len(times)>=3 and scale else None
        cost=(prior+observed_cost)/2 if observed_cost is not None else prior
        missing=max(1,a.get('missing_count',6))
        anchored=bool(a.get('anchored'))
        value=FACET_IMPORTANCE.get(facet,2)
        if kind=='candidate_review':value=12
        elif kind=='unit_economics':value=9 # says whether the candidate is worth any further question, and which
        elif kind=='priority_review':value=2.8+(.8 if a.get('uncertain') else 0)
        elif kind=='hypothesis':value=2.5
        elif kind=='source_search':value+=.5 # removes a blocked evidence gate; not evidence
        elif kind=='scope_reuse':value+=1.0
        if a.get('correction'):value+=3
        if kind not in {'candidate_review','priority_review','hypothesis','unit_economics'}:
            # The last real gate has high decision impact; an anchor can
            # eliminate an entire unproductive branch at low cost.
            value+=3.5/missing
            if not anchored and facet in {'service_unit_economics','brokerage_spread'}:value+=2
        assessment=max(-2,min(2,a.get('commercial_signal',0)))
        value*=1+0.12*assessment
        if kind=='source_search':value*=.65 # a lead is only a prerequisite
        if not a.get('targets_gap',True):value*=.35
        if a.get('transfer_degree'):value+=min(1.2,0.2*a['transfer_degree'])
        # Unknowns get exploration credit instead of a false negative. Age
        # is measured in actual decisions, not artificial wall-clock time.
        age=len(history)-last_model.get(m,-1)-1 if history else 0
        novelty=1+min(.7,math.log1p(max(0,age))/8)
        target=by_target[m,facet,kind]
        recent_failures=0
        for r in reversed(target):
            if _useful(r):break
            recent_failures+=1
        suppression=1/(1+.30*recent_failures)
        score=value*rate*novelty*suppression/max(.2,cost)
        # Preserve explicit, inspectable rationale instead of model-generated scores.
        a['decision_id']=action_id(a);a['score']=round(score,6)
        a['decision_components']={'gate_value':round(value,4),'empirical_proxy':round(rate,4),
                                  'method_observations':len(global_samples),'facet_observations':len(samples),
                                  'relative_cost':round(cost,4),'cost_is_observed':observed_cost is not None,
                                  'exploration_multiplier':round(novelty,4),'consecutive_target_failures':recent_failures}
        ranked.append(a)
    return sorted(ranked,key=lambda a:(-a['score'],a.get('last_attempt',-1),str(a.get('model')),str(a.get('facet')),str(a.get('root')),a['decision_id']))

def select(actions,history,limit=2,*,defer_ids=()):
    ranked_all=rank(actions,history)
    # Deferral is a single-round scheduling preference, not rejection.
    # Preserve the complete ranking and fill from deferred work if necessary.
    deferred=set(defer_ids)
    ranked=[a for a in ranked_all if a['decision_id'] not in deferred]
    if not ranked:ranked=ranked_all
    chosen=[];used=set();used_models=set();used_targets=set()
    # Exploration debt is a maximum starvation bound, not a fixed allocation.
    recent=history[-5:]
    debt=len(recent)>=5 and not any(r.get('kind') in EXPLORATORY for r in recent)
    eligible=[a for a in ranked if a['kind'] in EXPLORATORY and (not a.get('anchored') or a['kind'] in {'hypothesis','source_search','scope_reuse'})]
    # Avoid search-only churn when newly discovered sources await examination.
    evidence_kinds={'direct_probe','direct_deep','linked_probe','linked_deep','scope_reuse','candidate_review','established_refinement','unit_economics'}
    evidence=[a for a in ranked if a['kind'] in evidence_kinds]
    evidence_debt=len(history)>=3 and not any(r.get('kind') in evidence_kinds for r in history[-3:]) and evidence
    breadth=[a for a in ranked if a['kind']=='hypothesis']
    breadth_debt=len(history)>=12 and not any(r.get('kind')=='hypothesis' for r in history[-12:]) and breadth
    if evidence_debt or breadth_debt:
        a=dict((evidence if evidence_debt else breadth)[0],selection_reason='prevent discovery-only churn' if evidence_debt else 'bounded mechanism-breadth debt')
        chosen.append(a);used.add(a['decision_id']);used_models.add(a.get('model'));used_targets.add((a.get('model'),a.get('facet')))
    # Cold-start the new discovery method once, without displacing a
    # current whole-candidate review or the existing evidence starvation guard.
    trial=next((a for a in breadth if a.get('first_generation_trial')),None)
    if trial and trial['decision_id'] not in used and len(chosen)<limit:
        review=next((a for a in ranked if a['kind']=='candidate_review' and a['decision_id'] not in used),None)
        if review:
            chosen.append(dict(review,selection_reason='complete existing commercial review before discovery trial'))
            used.add(review['decision_id']);used_models.add(review.get('model'));used_targets.add((review.get('model'),review.get('facet')))
        if len(chosen)<limit:
            chosen.append(dict(trial,selection_reason='one bounded economic-condition discovery trial'))
            used.add(trial['decision_id']);used_models.add(trial.get('model'));used_targets.add((trial.get('model'),trial.get('facet')))
    if debt and any(x['decision_id'] not in used for x in eligible) and len(chosen)<limit:
        eligible=[x for x in eligible if x['decision_id'] not in used]
        a=max(eligible,key=lambda x:(x['decision_components']['exploration_multiplier'],x['score']))
        a=dict(a,selection_reason='bounded exploration debt')
        chosen.append(a);used.add(a['decision_id']);used_models.add(a.get('model'));used_targets.add((a.get('model'),a.get('facet')))
    for diversify in (True,False):
        for a in ranked:
            if len(chosen)>=limit:break
            if a['decision_id'] in used:continue
            if a.get('root') and any(x.get('root')==a['root'] for x in chosen):continue
            if diversify and a.get('model') in used_models:continue
            if (a.get('model'),a.get('facet')) in used_targets and diversify:continue
            chosen.append(dict(a,selection_reason='highest marginal decision value per relative cost'))
            used.add(a['decision_id']);used_models.add(a.get('model'));used_targets.add((a.get('model'),a.get('facet')))
        if len(chosen)>=limit:break
    if len(chosen)<limit:
        for a in ranked_all:
            if len(chosen)>=limit:break
            if a['decision_id'] in used:continue
            if a.get('root') and any(x.get('root')==a['root'] for x in chosen):continue
            chosen.append(dict(a,selection_reason='bounded retry fallback; no preferred action left'))
            used.add(a['decision_id'])
    return chosen,ranked_all

# Discovery strategies operate inside the existing hypothesis action. They
# compete on downstream outcomes, not a model's opinion of its own ideas.
DISCOVERY_VERSION='economic-conditions-v1'
DISCOVERY_METHODS={
    'friction':'Find an expensive, urgent or difficult buyer problem that an independent operator could monetize. Investigate the actual cost of the problem and access to its buyers.',
    'imbalance':'Find fragmented, underused, perishable or geographically mismatched supply and demand. Identify who bears the loss and how a new transaction could transfer part of the saved value.',
    'cash_structure':'Find a different allocation of collection, commitment, credit, refund or fulfillment risk. Identify the party willing to pay for that allocation, not just a payment provider feature.',
    'recombination':'Combine at least two distinct retained source relationships from different commercial scopes into a new transaction. Explicitly state how each relationship motivates the hypothesis and why transfer remains unverified.',
}

def condition_salience(quote):
    groups=(r'\b(urgent|emergency|downtime|shortage|delay|waiting|lead time|unavailable)\b',
            r'\b(idle|unused|excess|surplus|expir|capacity|backlog|fragment)\w*',
            r'\b(deposit|prepay|upfront|settlement|payment terms|credit|refund|working capital)\b',
            r'\b(avoid|loss|penalty|risk|dispute|liability|cancell|guarantee)\w*')
    return sum(bool(re.search(g,quote,re.I)) for g in groups)

def discovery_context(state,maps,limit=8):
    """Only exact currently scoped evidence; no inferred cross-sector facts."""
    pool=[]
    for model,m in sorted(maps.items()):
        for facet,f in sorted(m.get('facets',{}).items()):
            candidates=[]
            for cid in reversed(f.get('claim_ids',[])):
                c=state.get('claims',{}).get(cid,{})
                quote=c.get('quote')
                if isinstance(quote,str) and quote and len(quote)<=1200:
                    candidates.append((model,facet,cid,quote))
            if candidates:pool.append(max(candidates,key=lambda r:condition_salience(r[3])))
    # Round-robin across both economic facets and commercial scopes.
    chosen=[];seen=set();scopes=defaultdict(int);facets=defaultdict(int)
    while pool and len(chosen)<limit:
        item=min(pool,key=lambda r:(scopes[r[0]],facets[r[1]],-condition_salience(r[3]),r[0],r[1],r[2]))
        pool.remove(item);model,facet,cid,quote=item
        if cid in seen:continue
        seen.add(cid);scopes[model]+=1;facets[facet]+=1
        chosen.append({'index':len(chosen),'id':cid,'scope':model,'facet':facet,'quote':quote})
    return chosen

def discovery_feedback(state,maps,comparable,search_key):
    """Read-only delayed credit. Unexamined/transport-blocked is censored."""
    stats={m:{'batches':0,'proposals':0,'resolved':0,'anchored':0,'deepened':0,
              'comparable':0,'unresolved':0,'exhausted':0,'seconds':0.0,'validation_seconds':0.0} for m in DISCOVERY_METHODS}
    receipts=state.get('discovery_batches',[])
    hyps=state.get('research_hypotheses',{})
    search=state.get('search_receipts',{})
    validation=defaultdict(float)
    for d in state.get('research_decisions',[]):
        seconds=d.get('elapsed_seconds',0)
        if isinstance(seconds,(int,float)) and 0<seconds<3600:validation[d.get('model')]+=seconds
    for batch in receipts:
        method=batch.get('method')
        if method not in stats:continue
        s=stats[method];s['batches']+=1
        elapsed=batch.get('elapsed_seconds',0)
        if isinstance(elapsed,(int,float)) and 0<elapsed<1800:s['seconds']+=elapsed
        for name in batch.get('admitted',[]):
            h=hyps.get(name,{})
            if h.get('discovery_method')!=method:continue
            s['proposals']+=1;s['validation_seconds']+=validation[name]
            facets=maps.get(name,{}).get('facets',{})
            if h.get('anchor') in facets:
                s['anchored']+=1;s['resolved']+=1
                if len(facets)>=3:s['deepened']+=1
                if name in comparable:s['comparable']+=1
                continue
            attempts=[search.get(search_key(name,h.get('anchor'),v),{}) for v in range(3)]
            # Only three completed, clean public searches with no leads count
            # as a retrieval exhaustion; not a commercial disproof.
            if all(a and not a.get('provider_errors') and not a.get('lead_ids') for a in attempts):
                s['exhausted']+=1;s['resolved']+=1
            else:s['unresolved']+=1
    return stats

def choose_discovery_method(context,stats):
    eligible=[m for m in DISCOVERY_METHODS if m!='recombination' or len({x['scope'] for x in context})>=2]
    # Each method receives an initial trial; then delayed, smoothed gated
    # yield competes with an exploration bonus and generation wall time.
    total=sum(stats[m]['batches'] for m in eligible)
    scores={}
    for method in eligible:
        s=stats[method];b=s['batches'];r=s['resolved']
        # Rejected/empty generations cost time, but unresolved hypotheses do not
        # count as failed commercial validation. Reward depth and full review.
        quality=(1+s['anchored']+.5*s['deepened']+2*s['comparable'])/(2+r+max(0,b-s['proposals']))
        avg=s['seconds']/b+s['validation_seconds']/max(1,s['proposals']) if b else 0
        cost=1+min(2,avg/120)
        scores[method]=(quality+math.sqrt(2*math.log(total+2)/(b+1)))/cost
    # A never-tried strategy cannot be crowded out by an incumbent.
    untried=[m for m in eligible if not stats[m]['batches']]
    chosen=(('recombination' if total==0 and 'recombination' in untried else untried[0]) if untried else max(eligible,key=lambda m:(scores[m],-eligible.index(m))))
    return chosen,{m:round(scores[m],4) for m in eligible}
