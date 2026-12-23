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
             'priority_review':1.0,'hypothesis':1.0,'established_refinement':1.6}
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
        elif kind=='priority_review':value=2.8+(.8 if a.get('uncertain') else 0)
        elif kind=='hypothesis':value=2.5
        elif kind=='source_search':value+=.5 # removes a blocked evidence gate; not evidence
        elif kind=='scope_reuse':value+=1.0
        if a.get('correction'):value+=3
        if kind not in {'candidate_review','priority_review','hypothesis'}:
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

def select(actions,history,limit=2):
    ranked=rank(actions,history)
    chosen=[];used=set();used_models=set();used_targets=set()
    # Exploration debt is a maximum starvation bound, not a fixed allocation.
    recent=history[-5:]
    debt=len(recent)>=5 and not any(r.get('kind') in EXPLORATORY for r in recent)
    eligible=[a for a in ranked if a['kind'] in EXPLORATORY and (not a.get('anchored') or a['kind'] in {'hypothesis','source_search','scope_reuse'})]
    # Avoid search-only churn when newly discovered sources await examination.
    evidence_kinds={'direct_probe','direct_deep','linked_probe','linked_deep','scope_reuse','candidate_review','established_refinement'}
    evidence=[a for a in ranked if a['kind'] in evidence_kinds]
    evidence_debt=len(history)>=3 and not any(r.get('kind') in evidence_kinds for r in history[-3:]) and evidence
    breadth=[a for a in ranked if a['kind']=='hypothesis']
    breadth_debt=len(history)>=12 and not any(r.get('kind')=='hypothesis' for r in history[-12:]) and breadth
    if evidence_debt or breadth_debt:
        a=dict((evidence if evidence_debt else breadth)[0],selection_reason='prevent discovery-only churn' if evidence_debt else 'bounded mechanism-breadth debt')
        chosen.append(a);used.add(a['decision_id']);used_models.add(a.get('model'));used_targets.add((a.get('model'),a.get('facet')))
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
    return chosen,ranked
