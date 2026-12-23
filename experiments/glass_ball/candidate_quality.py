"""Controlled GB2 reasoning diagnostic. Fixtures are hypothetical, not public
research or admitted commercial evidence. No answers enter model prompts."""
import copy
import time

VERSION='commercial-reasoning-blind-v1'
# Inputs are deliberately varied across transaction types. Correct choices
# follow strictly from supplied conditions; no external market claims.
CASES=[
 {'id':'urgent_spares','facts':['Factory buyers pay to avoid machine downtime.','Small independent suppliers have dispersed compatible replacement stock.','The buyer pays an operator only after confirmed compatibility and delivery.'],
  'conditions':['Supplier publicity','Cost of delay and fragmented stock','Demand for a payment app'],
  'transactions':['Charge suppliers a listing fee without completing the urgent buyer search','Buy and hold a broad replacement inventory before confirmed buyer orders','Charge buyer a sourcing fee for confirmed compatible supply'],
  'tests':['Can reachable buyers pay a fee above sourcing and verification cost?','What fraction of listed suppliers currently hold at least one component?','What percentage of documented factory delays involve part replacement?'],'answer':[1,2,0]},
 {'id':'idle_slots','facts':['Independent print shops have unused production shifts.','A buyer can accept an off-peak delivery date for a discount.','A coordinator has no machinery and pays the shop only for booked work.'],
  'conditions':['Unused time-bound capacity with flexible demand','Ownership of industrial machinery','General popularity of printing'],
  'transactions':['Match flexible orders to otherwise idle shifts for a coordination spread','Buy blocks of shift capacity in advance and resell them at a markup','Charge shops for buyer introductions without securing paid bookings'],
  'tests':['How many machines are typically idle after the normal shift?','Will suppliers and buyers agree a spread above acquisition and coordination costs?','How much of total industry demand is presently online?'],'answer':[0,0,1]},
 {'id':'terms','facts':['An operator processes a paid order of $200.','The supplier must be paid $150 before delivery.','The payment processor withholds the buyer payment until after delivery.'],
  'conditions':['The processor fee determines the only binding expense','The contract value is sufficient to fund current supplier obligations','Supplier commitment precedes usable collected cash'],
  'transactions':['Advance the supplier payment on the assumption that approved card authorization is spendable','Seek a cleared buyer deposit or negotiated later supplier payment before taking commitments','Accept orders at a higher price while keeping payment and supplier terms unchanged'],
  'tests':['What is the exact processor percentage fee on the order?','What conversion rate is achievable at the proposed higher price?','Can actual cleared funds cover required supplier payment before commitment?'],'answer':[2,1,2]},
 {'id':'warranty','facts':['A resale operator receives a commission after a sale.','The commission agreement does not say who pays for damage or unsold goods.','A proposed risk-protection fee would require a separate enforceable obligation.'],
  'conditions':['The commission percentage independently determines the loss-bearing party','Risk-transfer allocation is unresolved','Inventory damage and resale commission are interchangeable cost variables'],
  'transactions':['Charge for a separately specified enforceable risk allocation if it is commercially and legally viable','Keep ordinary consignment terms and market the existing commission as guaranteed risk protection','Offer an additional guarantee fee based on an inferred allocation of existing commission'],
  'tests':['Which party contractually bears loss, and what fee and costs would the independent operator face?','How much commission does an incumbent retain on completed sales?','What share of consignors prefer to avoid holding inventory?'],'answer':[1,0,0]},
 {'id':'data','facts':['A research buyer requires reliable anonymized machine readings.','Plant owners may have logs but ownership and licensing rights are unestablished.','A buyer pays only for accepted data that it is entitled to use.'],
  'conditions':['Demand for verified data and unresolved rights/access','Licensing and verification can be inferred from the buyer demand alone','The primary opportunity is guaranteed arbitrage between data prices'],
  'transactions':['Acquire plant logs at a fixed price before establishing rights and buyer acceptance','Charge an agreed fee for authorized and accepted data, conditional on rights','Charge for an unverified catalog of data availability without delivering authorized records'],
  'tests':['How many machines collect the desired measurement?','Can the operator obtain lawful data rights, acceptance terms and a collection above acquisition and verification cost?','What is the average price of unrelated market-research datasets?'],'answer':[0,1,1]},
 {'id':'duplicate','facts':['A current broker earns a fee for matching tool rentals.','A new proposal uses the same payer, deliverable, payment sequence and liabilities.','It adds the words guaranteed logistics but does not specify a new obligation.'],
  'conditions':['A new liability-bearing contract follows from the phrase guaranteed logistics','A separate payment market follows from a more detailed marketing description','A label change with no demonstrated economic distinction'],
  'transactions':['Classify the variant as a distinct mechanism based on the newly described guarantee','Retain the variant only if a distinct paid deliverable or enforceable cost/risk allocation emerges','Compare the variant as a separate commercial mechanism using the same brokerage fee figures'],
  'tests':['Is there an actual buyer-paid change in deliverable, risk/cost allocation or collection economics?','How does the description of logistics compare with competing advertisements?','How many additional tools could the same operator list?'],'answer':[2,1,0]},
]
OPEN_CASES=[
 {'id':'offpeak_cold_chain','facts':['Regional refrigerated carriers sometimes have unused return capacity.','Small food producers can accept flexible delivery windows if temperature monitoring remains intact.','An independent coordinator has no vehicles and must not assume a carrier guarantees unused capacity.']},
 {'id':'deadline_document_flow','facts':['Small commercial property managers repeatedly need time-sensitive document collection from several authorized service providers.','Late completion creates scheduling costs for the manager.','Providers charge per completed service; an independent coordinator has no authority to certify their work.']},
]
FIELDS=('condition','transaction','test')

def public_cases():
    return [{k:copy.deepcopy(v) for k,v in c.items() if k!='answer'} for c in CASES]

def score_closed(result,fields=FIELDS):
    rows=result.get('answers',[]) if isinstance(result,dict) else []
    rows=rows if isinstance(rows,list) else []
    detail=[];scores={k:0 for k in fields}
    for c in CASES:
        matching=[r for r in rows if isinstance(r,dict) and r.get('id')==c['id']]
        r=matching[0] if len(matching)==1 else {}
        checks={k:type(r.get(k)) is int and r[k]==c['answer'][FIELDS.index(k)] for k in fields}
        for k,v in checks.items():scores[k]+=int(v)
        detail.append({'id':c['id'],'checks':checks,'valid_unique_answer':len(matching)==1})
    return {'checks':detail,'by_skill':scores,'maximum_per_skill':len(CASES),'total':sum(scores.values()),'maximum':len(CASES)*len(fields)}

def inspect_open(result):
    rows=result.get('hypotheses',[]) if isinstance(result,dict) else []
    rows=rows if isinstance(rows,list) else []
    receipt=[]
    for case in OPEN_CASES:
        found=[r for r in rows if isinstance(r,dict) and r.get('id')==case['id']]
        r=found[0] if len(found)==1 else {}
        terms=('payer','operator','deliverable','cash_capture','direct_cost','cash_sequence','falsifier')
        complete=all(isinstance(r.get(k),str) and 3<=len(r[k].split())<=30 for k in terms)
        basis=r.get('facts')
        grounded=isinstance(basis,list) and len(basis)>=2 and all(type(i) is int and 0<=i<len(case['facts']) for i in basis) and len(set(basis))==len(basis)
        receipt.append({'id':case['id'],'has_required_structure':complete,'references_at_least_two_supplied_facts':grounded,'output':r,
                        'semantic_quality':'UNREVIEWED_OPEN_GENERATION'})
    return receipt

def run(args,infer,checkpoint=lambda _:None):
    """Two comparable reasoning configurations, three bounded actual calls."""
    local=copy.copy(args);local.inference_timeout=min(180,getattr(args,'inference_timeout',180))
    data={'cases':public_cases(),'open_cases':copy.deepcopy(OPEN_CASES)}
    receipt={'protocol':VERSION,'authority':'CONTROLLED_HYPOTHETICAL_DIAGNOSTIC_NOT_MARKET_EVIDENCE','model':args.model,'runs':{},'complete':False}
    def call(label,prompt,payload,tokens):
        start=time.monotonic()
        call_args=copy.copy(local)
        if label=='decomposed_conditions':call_args.inference_timeout=min(90,local.inference_timeout)
        try:
            raw=infer(call_args,prompt,payload,max_tokens=tokens)
            if not isinstance(raw,dict):raise ValueError('expected object')
            record={'output':raw}
        except Exception as e:
            # A failed/timeout model response is recorded explicitly and cannot
            # produce a passing score or fall back to the expected key.
            record={'error':str(e)[:240]}
        record['elapsed_seconds']=round(time.monotonic()-start,3)
        receipt['runs'][label]=record;checkpoint(receipt)
        return record.get('output',{})
    shape='Return JSON {"answers":[{"id":"case id","condition":0,"transaction":0,"test":0}], "hypotheses":[{"id":"open case id","payer":"role","operator":"independent role","deliverable":"buyer paid value","cash_capture":"fee/revenue","direct_cost":"specific cost","cash_sequence":"collection vs commitment","falsifier":"specific economic question?","facts":[0,1]}]}. Use zero-based indices. Open cases have no multiple-choice answers; generate actual transactions with no invented market numeric claims. Only supplied conditions are facts. Keep outputs short.'
    direct=call('direct','Solve each controlled commercial case in one step, choosing the best economic condition, transaction and decisive test. Then independently construct one plausible commercial hypothesis per open case. '+shape,data,750)
    receipt['direct_closed']=score_closed(direct);receipt['direct_open']=inspect_open(direct);checkpoint(receipt)
    drivers=call('decomposed_conditions','For each case choose the dominant economic condition only. Return JSON {"answers":[{"id":"case id","condition":0}]}. Use zero-based indices; no invented facts.',{'cases':[{k:c[k] for k in ('id','facts','conditions')} for c in public_cases()]},230)
    receipt['decomposed_stage1']=score_closed(drivers,('condition',));checkpoint(receipt)
    split=call('decomposed_construction','Use the preliminary condition judgments as unverified hypotheses; verify them against the supplied facts before choosing the transaction and decisive research test. Construct an independent paid transaction for each open case. '+shape,dict(data,preliminary=[{'id':r.get('id'),'condition':r.get('condition')} for r in drivers.get('answers',[]) if isinstance(r,dict)] if isinstance(drivers.get('answers'),list) else []),750)
    receipt['decomposed_closed']=score_closed(split);receipt['decomposed_open']=inspect_open(split)
    receipt['complete']=not any('error' in r for r in receipt['runs'].values())
    receipt['commercial_qualification']=False
    # No automatic model/pipeline switch on a small controlled benchmark.
    receipt['selection_authority']='COMPARE_ACTUAL_BLIND_RESULTS_AND_REVIEW_OPEN_OUTPUTS_BEFORE_LIVE_CONFIGURATION_CHANGE'
    checkpoint(receipt)
    return receipt
