"""Read-only GB2 dossier -> GB1 proposal boundary.

The existing qualification queue is the only candidate packet source. A packet
or a structurally valid review response is not an authenticated review. No
caller-supplied flag, fingerprint, or numerical agreement authorizes a plan.
"""
import ast
import base64
import binascii
import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from datetime import date, datetime
from urllib.parse import urlsplit

import qualification
from acquisition_cohort import EXPORT_CONTRACT as ACQUISITION_EXPORT_CONTRACT, audit_recovered as audit_acquisition_cohort_recovered, strict_plan_json
from unit_economics import names_in, states
from planning import FIELDS, STRUCTURAL_INPUTS, ACQUISITION_FIELDS, STANDING_FIELDS, LOCAL_SCOPE_FIELDS, OWNER_LABOR_FIELDS, ceil, contract, scope_match, peak_funding_terms, peak_funding_audit, candidate, pilot_design_audit, scalar_fixed_pilot_terminal_stages, scalar_fixed_path_outcome, owner_time_terms, owner_labor_terms, structural_guidance

PROTOCOL = 'gb2_gb1_plan_binding_v1'
FRAME_FIELDS = {'mechanism':'business', 'buyer':'customer', 'offer':'job',
                'acquisition':'reached_by'}
BINDING_KEYS = {'candidate','packet_fingerprint','transaction_unit','review_response','local_term_refs','work_event_receipt_claims'}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        allow_nan=False, separators=(',', ':')).encode('utf-8')).hexdigest()


def ledger_proposals(proposals):
    """Remove only the binding envelope; unknown financial terms still fail the existing audit."""
    if not isinstance(proposals,list):
        return proposals
    return [{k:v for k,v in p.items() if k!='gb2_binding'} if isinstance(p,dict) else p for p in proposals]


def normalized(s):
    return ' '.join(s.split()).casefold() if isinstance(s,str) else ''


def source_non_cash_basis(name,declared):
    """Recognize explicit financial dimensions, not a local equivalence.

    Some real dossiers label payment durations as rates and tied-up capital
    as quantity. Neither is a receipt or a charge. Use explicit term labels
    and declarations; do not assign a currency, amount, or loan facility.
    """
    meaning=normalized(declared.get("meaning")).replace("‑","-").replace("–","-")
    if name in ("working_capital_amount","working_capital_amount_per_load","working_capital_balance","loan_principal","borrowed_principal"):
        return "CAPITAL_BALANCE_NOT_INCOME_OR_EXPENSE"
    if name in ("working_capital","working_capital_need","working_capital_needed","working_capital_required"):
        # The balance required to bridge a lag is not an incurred expense,
        # even if the dossier put it into the direct-cost sum as a cost or
        # assumption. Preserve a genuinely described financing charge; it
        # still needs exact scope, calculation and local receipt review.
        charge=re.search(r"\b(?:interest (?:cost|expense|charge)|(?:financing|factoring) (?:cost|expense|fee|charge))\b",meaning)
        tied_up=re.search(r"\b(?:cash|funds|financing|capital) (?:required|needed|tied up)\b",meaning)
        if charge and not tied_up:return None
        return "CAPITAL_BALANCE_NOT_INCOME_OR_EXPENSE"
    if name in ("carrier_payment_days","supplier_payment_days","vendor_payment_days","accounts_payable_days"):
        return "SUPPLIER_PAYMENT_DURATION_NOT_MODELED_AS_COLLECTION"
    if name in ("cash_conversion_days","cash_conversion_cycle_days","cash_conversion_gap_days"):
        # A net payment gap is not total customer collection time. Only an
        # explicitly described remittance window may map to collection_days.
        if ("between" not in meaning and "gap" not in meaning and "carrier" not in meaning
                and re.search(r"\b(?:shipper|customer|buyer|payer) payment window\b",meaning)):
            return "CUSTOMER_COLLECTION_DURATION"
        return "CASH_CONVERSION_GAP_NOT_MODELED_AS_COLLECTION"
    if name in ("collection_days","customer_collection_days","customer_payment_days","accounts_receivable_days"):
        return "CUSTOMER_COLLECTION_DURATION"
    return None



def startup_non_cash_basis(row):
    """Recognize explicit startup declaration dimensions, not actual charges.

    A bond's stated face amount or a cash reserve is not a premium. A
    deposit/mixed launch amount needs its own funding, refund and expense
    decomposition. Do not invent that split or reject genuine named fees.
    """
    if not isinstance(row,dict):
        return None
    label=re.sub(r"[_\-‑–—]+"," ",normalized(row.get("what")))
    label=" ".join(label.split())
    charge=re.search(r"\b(?:fee|premium|interest (?:cost|expense|charge)|(?:financing|factoring) (?:cost|expense|fee|charge))s?\b",label)
    if re.search(r"\b(?:bond collateral|collateral|principal|face (?:amount|value)|credit facility|receivable advance)\b",label):
        # A mixed label still needs separate actual amount declarations.
        # A separate local premium can be reviewed as a different expense.
        return "STARTUP_CAPITAL_OR_COLLATERAL_NOT_EXPENSE"
    basis=source_non_cash_basis(label.replace(" ","_"),row)
    if basis=="CAPITAL_BALANCE_NOT_INCOME_OR_EXPENSE":
        return basis
    if re.search(r"\bworking capital\b",label):
        if not charge or re.search(r"\b(?:reserve|balance|needed|required|principal|collateral)\b",label):
            return "STARTUP_CAPITAL_OR_COLLATERAL_NOT_EXPENSE"
    if re.search(r"\b(?:financing|interest|factoring) rate\b",label):
        return "STARTUP_RATE_NOT_INCURRED_EXPENSE"
    if re.search(r"\b(?:surety|license|licensing|performance) bond\b",label) and not charge:
        return "STARTUP_BOND_AMOUNT_NOT_PREMIUM"
    if re.search(r"\bdeposits?\b",label):
        # Do not assume a refundable deposit, a credited installment, or a
        # mixed gross startup subtotal is an additional operating charge.
        if not (re.search(r"\bnon refundable\b",label) and charge and not re.search(r"\b(?:and|or|etc|mixed)\b",label)):
            return "STARTUP_DEPOSIT_OR_MIXED_CASH_REQUIRES_DECOMPOSITION"
    return None

def derived_source_contribution(name,expression):
    """A named rate/quantity must participate in an explicit scaling operation.

    This is only dimensional routing, not an assertion that the formula, unit,
    or other operand is economically valid. Those remain independent checks.
    """
    try:tree=ast.parse(expression.lower(),mode="eval")
    except (AttributeError,SyntaxError,TypeError,ValueError):return False
    for node in ast.walk(tree):
        if not isinstance(node,ast.BinOp) or not isinstance(node.op,(ast.Mult,ast.Div)):continue
        left={x.id for x in ast.walk(node.left) if isinstance(x,ast.Name)}
        right={x.id for x in ast.walk(node.right) if isinstance(x,ast.Name)}
        if name in left and right-{name} or name in right and left-{name}:return True
    return False


def acquisition_source_mapping(name,declared,source,local_cost_terms,formulas):
    """Named acquisition dimensions are not interchangeable local funnel stages.

    This is conservative semantic routing of declared terms, not admission of
    observed demand. In particular an answered-call booking benchmark is not
    paid orders among replies from a matched eligible-contact cohort.
    """
    key=re.sub(r"[^a-z0-9]","",name.casefold())
    rates={"closerate","conversionrate","replyrate","responserate","leadconversionrate",
           "bookingrate","purchaseconversionrate","paidconversionrate"}
    volumes={"demandassumption","demandestimate","marketdemand","potentialbuyers",
             "leadsperjob","jobspermonth","annualinspections","monthlyjobs","annualsales"}
    if key not in rates|volumes:return None
    meaning=normalized(declared.get("meaning"))
    allowed=[]
    # Only explicitly declared, compatible stage denominators can be direct
    # mapping candidates. Ambiguous rates, assumptions, booking and click
    # rates stay context. Independent local receipt proof remains mandatory.
    if declared.get("role")=="rate":
        if key in {"replyrate","responserate"} and (
            meaning in {"fraction of distinct eligible contacted prospects who replied",
                        "fraction of distinct eligible contacts who replied"}):
            allowed.append("reply_rate")
        if key in {"closerate","paidconversionrate"} and (
            meaning in {"fraction of replies with paid orders",
                        "fraction of distinct replying prospects with paid orders"}):
            allowed.append("close_rate")
    # A count or rate may enter an explicit source cost formula (e.g. leads
    # per booked job). This is not a direct contact or paid-conversion rate.
    if (declared.get("role") in ("rate","quantity") and
        "direct_costs" in source["expression_roles"] and
        derived_source_contribution(name,formulas.get("direct_costs"))):
        allowed.extend(local_cost_terms)
    return dict(source_mapping_basis="ACQUISITION_STAGE_OR_HORIZON_REQUIRES_EXACT_EQUIVALENCE",
                allowed_local_terms=sorted(set(allowed)),
                require_all_candidate_findings_addressed=True)

def restrict_source_mapping(descriptor,name,source,local_cost_terms,formulas):
    """Constrain claims, not costs; actual source/local receipts still required."""
    declared=source.get("declared_input") or {}
    basis=source_non_cash_basis(name,declared)
    if basis is not None:
        descriptor.update(source_mapping_basis=basis,
            allowed_local_terms=["collection_days"] if basis=="CUSTOMER_COLLECTION_DURATION" else [],
            require_all_candidate_findings_addressed=True)
        return
    acquisition=acquisition_source_mapping(name,declared,source,local_cost_terms,formulas)
    if acquisition is not None:
        descriptor.update(acquisition)
        return
    if declared.get("role") not in ("rate","quantity"):
        return
    # A rate or quantity may contribute to money through an explicit source
    # expression; its raw value is not itself a financial receipt. Preserve
    # nonfinancial mapping options, and constrain which monetary side an
    # independently proved derived contribution can support.
    monetary={"price","fee_rate","cost_per_sale","setup_cost","acquisition_cost_per_contact","standing_cost_contract",*local_cost_terms}
    roles=set(source["expression_roles"])
    allowed=[]
    if "revenue" in roles and derived_source_contribution(name,formulas.get("revenue")):allowed.append("price")
    if "direct_costs" in roles and derived_source_contribution(name,formulas.get("direct_costs")):allowed.extend(local_cost_terms)
    descriptor.update(source_mapping_basis="RATE_OR_QUANTITY_REQUIRES_EXPLICIT_DERIVED_CONTRIBUTION",
        forbidden_local_terms=sorted(monetary-set(allowed)),
        require_all_candidate_findings_addressed=True)


def scalar_components(packet):
    """One comparable source arithmetic shape for construction and reconciliation.

    Accept neither standing/ranged/multiplied costs nor repeated input names;
    a translation must preserve the original terms and prove equivalence.
    """
    model=packet['model']; price_name=model.get('revenue','').strip().lower()
    raw_cost=model.get('direct_costs','').strip().lower()
    pattern=r'[a-z][a-z0-9_]*'
    if packet.get('standing') is not None or not re.fullmatch(pattern,price_name) or not re.fullmatch(pattern+r'(?:\s*\+\s*'+pattern+r')*',raw_cost):
        return None
    cost_names=re.split(r'\s*\+\s*',raw_cost)
    input_rows=[row for row in model.get('inputs',[]) if isinstance(row,dict)]
    rows={str(row.get('name','')).lower():row for row in input_rows}
    known=packet['computed'].get('known',{})
    if (len(rows)!=len(input_rows) or price_name in cost_names or len(set(cost_names))!=len(cost_names)
            or rows.get(price_name,{}).get('role')!='revenue'
            or any(rows.get(name,{}).get('role')!='cost' for name in cost_names)):
        return None
    names=[price_name,*cost_names]
    if any(source_non_cash_basis(name,rows[name]) is not None or name not in known or len(known[name])!=2 or known[name][0]!=known[name][1] for name in names):
        return None
    vals={name:Decimal(str(known[name][0])) for name in names}
    if any(not v.is_finite() or v<0 for v in vals.values()):
        return None
    if vals[price_name]<=0:return None
    findings={name:rows[name].get('finding_ids',[]) for name in names}
    return price_name,cost_names,vals,findings


# Only recognize an explicit declaration. A "$" sign or a transaction
# label without a currency is not currency evidence. Unknown codes remain
# unresolved; the scope checker does not claim to validate ISO membership.
DECLARED_CURRENCY_CODES={"USD","CAD","EUR","GBP","JPY","AUD","NZD","CHF","CNY","HKD","SGD","INR","MXN","BRL","KRW","SEK","NOK","DKK","PLN","ZAR","AED","SAR","TRY","IDR","THB","MYR","PHP","VND","TWD"}


def declared_source_currency(packet):
    model=packet["model"]
    raw_field=model.get("currency")
    field=raw_field if isinstance(raw_field,str) and re.fullmatch(r"[A-Z]{3}",raw_field) else None
    prefix=re.match(r"^\s*([A-Z]{3})\s+(?:per|for)\b",str(model.get("unit","")))
    prefix=prefix.group(1) if prefix and prefix.group(1) in DECLARED_CURRENCY_CODES else None
    if field and prefix and field!=prefix:return None
    return field or prefix


def reconcile(packet, terms):
    """Exact source arithmetic comparison is not local offer proof."""
    out={'status':'TRANSLATION_REQUIRED','authority':'DOSSIER_ARITHMETIC_ONLY_NOT_LOCAL_OFFER_PROOF'}
    if terms.get("local_scope"):
        local=terms["local_scope"]["currency"];source=declared_source_currency(packet)
        if source!=local:
            return dict(out,reason="EXPLICIT_CURRENCY_MISMATCH_OR_UNDECLARED_SOURCE_CURRENCY_REQUIRES_TRANSLATION",
                        declared_source_currency=source,declared_local_currency=local)
        out.update(declared_source_currency=source,declared_local_currency=local,
                   currency_authority="MATCHED_DECLARATIONS_ONLY; NOT INDEPENDENTLY VERIFIED")
    # Unit contribution excludes startup/launch capital; even exact unit
    # cost agreement cannot establish local setup, collateral or financing.
    # Preserve every declaration, including items dropped from startup_of's
    # priced subtotal, in the explicit translation path.
    if packet['model'].get('startup'):
        return dict(out,reason='SOURCE_STARTUP_DECLARATIONS_REQUIRE_EXPLICIT_LOCAL_CASH_AND_CAPITAL_TRANSLATION')
    # Additive per-settled-unit source costs are not equivalent to a charge
    # per attempted contact; actual conversion and distinct cost scope matter.
    if 'standing_cost_contract' in terms:
        return dict(out,reason='STANDING_COST_SCHEDULE_REQUIRES_EXPLICIT_DISJOINT_SOURCE_TO_LOCAL_TRANSLATION')
    if Decimal(str(terms.get('acquisition_cost_per_contact',0)))>0:
        return dict(out,reason='PAID_CONTACT_COST_REQUIRES_EXPLICIT_DISJOINT_SOURCE_TO_LOCAL_TRANSLATION')
    components=scalar_components(packet)
    if components is None:return out
    price_name,cost_names,vals,findings=components
    price=vals[price_name]; cost=sum((vals[n] for n in cost_names),Decimal(0))
    proposed_price=Decimal(str(terms['price']))
    proposed_cost=Decimal(str(terms['cost_per_sale']))+proposed_price*Decimal(str(terms['fee_rate']))
    mismatches=[name for name,a,b in [('price',price,proposed_price),('total_unit_cost',cost,proposed_cost)] if a!=b]
    return dict(out,status='DIFFERS_FROM_DOSSIER' if mismatches else 'EXACT_ARITHMETIC_MATCH_ONLY',
                dossier_price=str(price),dossier_total_unit_cost=str(cost),
                proposal_price=str(proposed_price),proposal_total_unit_cost=str(proposed_cost),
                mismatched_terms=mismatches,finding_ids=findings,
                limitation='Combined costs alone do not match the cost breakdown, acquisition cohort, settlement dates, currency, geography, tax or obligations. Review these separately.')


def source_term_manifest(model,computed,findings):
    """Preserve explicit formula participation and evidence *scope*.

    Reuses canonical model/compute data; it neither evaluates another model
    nor proves equivalence of a rate, allocated cost, quantity or period to
    an actual local cash event. Also usable on recorded failed dossiers for
    diagnostics, without turning them into candidates.
    """
    formulas={k:model.get(k) for k in ('revenue','direct_costs','contribution')}
    used={}; malformed=[]
    for role,expr in formulas.items():
        try:
            if not isinstance(expr,str) or not expr.strip():raise ValueError("missing expression")
            used[role]=names_in(expr.lower())
        except (ValueError,TypeError,SyntaxError):
            malformed.append(role);used[role]=set()
    entries={str(row['name']).lower():row for row in model.get('inputs',[])
             if isinstance(row,dict) and isinstance(row.get('name'),str)}
    computed_present=isinstance(computed,dict)
    computed=computed if computed_present else {}
    known=computed.get('known',{}); assumed=set(computed.get('assumed',[]))
    unknown=set(computed.get('unknown',[])); dropped=computed.get('dropped',{})
    covers=model.get('covers',{}) or {}
    by_id={f['id']:f for f in findings if isinstance(f,dict) and f.get('id')}
    all_names=set(entries)|set(known)|set().union(*used.values())|unknown|set(dropped)|assumed
    terms={}
    for name in sorted(all_names):
        row=entries.get(name)
        refs=(row.get('finding_ids') or []) if row else []
        refs=refs if isinstance(refs,list) else []
        refs=[x for x in refs if isinstance(x,str)]
        if name in assumed:state='ASSUMED_NOT_SOURCE_PROOF'
        elif name in unknown or name in dropped or name not in known:state='UNRESOLVED_OR_UNCOMPUTED'
        elif row is None:state='COMPUTED_WITHOUT_DECLARED_LOCAL_TERM'
        else:state='DOSSIER_COMPUTED_RANGE_NOT_LOCAL_TERMS'
        terms[name]={'declared_input':row,'computed_range':known.get(name),
            'source_state':state,'expression_roles':[r for r,rs in used.items() if name in rs],
            'coverage_categories':[k for k,v in covers.items() if isinstance(v,list) and name in v],
            'finding_ids':refs,'retained_findings':[by_id[x] for x in refs if x in by_id],
            'missing_finding_ids':[x for x in refs if x not in by_id],
            'dropped_reason':dropped.get(name),'widened_from':computed.get('widened',{}).get(name),
            'local_allocation_and_payment_timing':'NOT_ESTABLISHED'}
    # Preserve the exact cited support groups as distinct source declarations.
    # Older dossiers use a list; some generated fixtures and versions use a
    # structured support row. Neither shape establishes contract identity.
    support={}
    raw_support=model.get('support')
    for key,raw in (raw_support.items() if isinstance(raw_support,dict) else ()):
        refs=raw.get('finding_ids',[]) if isinstance(raw,dict) else raw
        refs=[x for x in refs if isinstance(x,str)] if isinstance(refs,list) else []
        support[key]={'declared_support':raw,'finding_ids':refs,
                      'retained_findings':[by_id[x] for x in refs if x in by_id],
                      'missing_finding_ids':[x for x in refs if x not in by_id]}
    return {'protocol':'gb1_source_term_manifest_v2','source_support':support,
            'unparsed_source_support':raw_support if raw_support is not None and not isinstance(raw_support,dict) else None,
            'authority':'INPUT-DIAGNOSTIC ONLY; NO TRANSACTION QUALIFICATION OR LOCAL TERM PROOF',
            'unit':model.get('unit'),'original_formulas':formulas,'unreadable_or_missing_formulas':malformed,
            'terms':terms,'computed_result_present':computed_present,'source_startup_declarations':model.get('startup',[]),
            'source_coverage':covers,'local_translation_verified':False,
            'required_translation':['Reconcile buyer/operator, exact transaction unit, date, geography and currency.',
                'Map each used expression, rate, quantity, whole-batch or standing cost, cost allocation, unused input and startup item to actual local obligations; no missing cost becomes zero.',
                'Separate disjoint fixed, per-contact (including unsuccessful contacts) and per-settled-unit costs. An allocated lead cost per job and a separate acquisition share may overlap; verify actual payment units, unique eligible contacts and full acquisition cash before transfer.',
                'Disaggregate recurring fees into exact incurred commitment, dated payments and supported cancellation/obligation horizon. Do not allocate one assumed month to a sale unless equivalent and verified.',
                'Reconcile demand/unique cohort, supplier delivery, commitment and clearing dates, taxes, fees, refunds, capital and downside.']}



SOURCE_CONTRACT_COHERENCE_PROOF=(
    'Independently reconcile all cited revenue and support terms as a coherent local transaction: '
    'identify the exact payer, operator, supplier/program and beneficiary, eligibility, offer/unit, '
    'first vs repeat or renewal rate, actual payment trigger/clearance, permissions and obligations. '
    'Account for each cited finding as supportive or contrary and resolve different contracts/venues '
    'explicitly; a matching numeric rate or total is not interchangeable scope. '
    'Separate alternatives rather than combining incompatible terms, and identify disjoint source '
    'cost allocations, each incurred local cash event and any overlap or non-applicability. '
    'Require independently verified local receipts; no source-domain heuristic or generic approval.')

def source_contract_binding_ids(manifest, packet_support=None):
    """Exact candidate citations that must be addressed together, not evidence admission."""
    ids={i for term in manifest['terms'].values() if 'revenue' in term['expression_roles']
         for i in term['finding_ids']}
    ids.update(i for group in manifest['source_support'].values() for i in group['finding_ids'])
    # The canonical qualification packet can establish additional support
    # references beyond the model-authored declaration. Keep both.
    if isinstance(packet_support,dict):
        for group in packet_support.values():
            refs=group.get('finding_ids',[]) if isinstance(group,dict) else []
            if isinstance(refs,list):ids.update(i for i in refs if isinstance(i,str))
    return sorted(ids)


ACQUISITION_COHORT_TERMS=("reply_rate","close_rate","sales_days","contacts_per_day","market_sales")
ACQUISITION_COHORT_PROOF=(
    "Independently reconcile one current exact offer, price, currency, buyer, channel and observation window "
    "to deduplicated eligible contacted prospects, distinct replies, linked distinct paid orders among replies "
    "and actual delivery/settlement/refund receipts; keep bookings, clicks, opens, unanswered deliveries and "
    "repeat buyers separate. Compare exact denominators and paid-order/reply fractions to modeled rates, "
    "including uncertainty, censoring and time from contact to sale. Reconcile exact transaction/period and original role lines for booking, commitment, paid order, acceptance, restricted deposit, own fee, principal recovery, payout, cancellation and refund; compare only matching model clock and cash role; never infer missing stages or substitute a deposit for payout, a payment for booking or an absence of refund for closure. Reconcile reachable unique contacts/day "
    "and paid-demand ceiling for the exact remaining objective horizon; cite separate exact per-buyer dated availability records; do not extrapolate total market size, "
    "annual throughput or a different price/cohort. Cite the exact receipts supporting every local acquisition "
    "term jointly; benchmark or a matched numeric rate alone is not scope or forecast proof.")

def acquisition_cohort_descriptor(request):
    """Bind the local modeled funnel and remaining horizon to one proof check."""
    if request["protocol"]==FIT_REVIEW_PROTOCOL:
        terms=request["supplied_terms"];packet=request["review_dossier"]["candidate_packet"]
        audit=request["review_dossier"]["objective_plan_audit"]
    else:
        audit=request["local_plan_audit"];terms=audited_translation_terms(audit);packet=request["candidate_packet"]
    mode=("payer_route_one_off" if "conditional_payer_route_audit" in audit else
          "joint_batch" if "conditional_batch_audit" in audit else
          "recurring_initial_cohort" if "conditional_recurring_audit" in audit else "one_off")
    # Read the EXISTING operating-plan projection; do not turn modeled
    # maximum contact throughput (or market_sales paid-unit ceiling) into a
    # required number of actual buyers. Fixed pilot and conditional joined
    # scale schedules are separate policy requirements.
    stages={v["id"]:v for v in audit.get("conditional_operating_plan",{}).get("stages",[])}
    acq=stages.get("acquisition",{});scale=stages.get("scale",{})
    remaining_requirement=dict(
        minimum_required_contacts_at_assumed_conversion=acq.get("required_contacts_at_assumed_conversion"),
        fixed_pilot_contact_schedule=acq.get("fixed_pilot_contact_schedule"),
        conditional_post_review_contact_schedule=scale.get("conditional_post_review_schedule"),
        assumed_booking_window_days=acq.get("assumed_booking_window_days"),
        modeled_contact_purchase_window=acq.get("modeled_contact_purchase_window"),
        conditional_acquisition_window_days=acq.get("conditional_window_days"))
    return dict(cohort_term_names=list(ACQUISITION_COHORT_TERMS),
        cohort_scope=dict(buyer=terms["buyer"],offer=terms["offer"],price=terms["price"],
            channel=terms["acquisition"],transaction_unit=packet["model"]["unit"],
            declared_local_scope=terms.get("local_scope"),objective_scope=request["objective"].get("objective_scope"),
            deadline_days=request["objective"]["deadline_days"],setup_days=terms["setup_days"],collection_days=terms["collection_days"],
            model_mode=mode,stage_timing_terms={k:terms[k] for k in (
                "customer_prepay","delivery_contract","payer_route_contract.scope","payer_route_contract.route",
                "payer_route_contract.reimbursement_lag_days","payer_route_contract.vendor_amount_per_sale","payer_adverse_contract",
                "recurring_contract.periods","batch_contract.booking_cutoff_day","batch_contract.fulfillment_days",
                "batch_contract.minimum_paid_units","batch_contract.maximum_paid_units","batch_contract.delivery_capacity_units",
                "batch_contract.shared_fulfillment_cost","batch_contract.refund_days","batch_contract.partial_refund_contract.partial_refund_days",
                "batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff",
                "batch_contract.partial_refund_contract.scope","batch_contract.partial_refund_contract.refund_fee_per_unit",
                "batch_contract.payout_contract.scope","batch_contract.payout_contract.post_acceptance_payout_days") if k in terms},
            acquisition_window_terms={k:terms[k] for k in ("recurring_contract.acquisition_days","batch_contract.booking_cutoff_day","pilot_design_contract") if k in terms},
            remaining_contact_requirement=remaining_requirement,
            values={k:terms[k] for k in ACQUISITION_COHORT_TERMS}),
        required_treatment=ACQUISITION_COHORT_PROOF,cohort_export_contract=json.loads(json.dumps(ACQUISITION_EXPORT_CONTRACT)))

def fit_required_proofs(audit):
    return {**{k:v['requirement'] for k,v in audit['plan_defensibility']['required_receipts'].items()},
            'source_contract_coherence':SOURCE_CONTRACT_COHERENCE_PROOF,'acquisition':ACQUISITION_COHORT_PROOF}

def objective_construction_blocked(result):
    """Reuse the structural objective gate; candidate review is independent."""
    return bool(result['missing_objective_inputs'] or result['unmodeled_goal_terms'] or any(
        result.get(k) for k in ('objective_scope_error','objective_funding_basis_error',
                               'owner_time_budget_error','objective_peak_funding_error')))


def construction_worksheet(goal, result, packet, ledger_sha256, *, disposition=None, held_review_set=None):
    """Create objective-specific, inspectable partial inputs without asserting fit.

    A canonical review-due packet, not an arbitrary caller number, is the source.
    Never fill a local operational proposal from these cross-scope values. The
    optional arithmetic screen is only a fixed-source-cost scenario and cannot
    reject a candidate or establish cash timing, expense allocation or demand.
    """
    frame={key:packet['frame'][source] for key,source in FRAME_FIELDS.items()}
    model=packet['model']
    binding={'candidate':packet['candidate'],'packet_fingerprint':packet['fingerprint'],
             'transaction_unit':model.get('unit')}
    template={**{k:None for k in (*FIELDS,*STRUCTURAL_INPUTS,*LOCAL_SCOPE_FIELDS)},**frame,'gb2_binding':binding}
    owner_terms=OWNER_LABOR_FIELDS if 'owner_time_budget' in goal else {}
    template.update({k:None for k in owner_terms})
    economy={'status':'TRANSLATION_REQUIRED','authority':'SOURCE_DOSSIER_NOT_LOCAL_OFFER_PROOF'}
    scenario=None
    try:
        parts=scalar_components(packet)
    except (ValueError,TypeError,KeyError,AttributeError,InvalidOperation):
        parts=None
    if parts is not None:
        price_name,cost_names,vals,findings=parts
        price=vals[price_name]; cost=sum((vals[n] for n in cost_names),Decimal(0))
        unit=price-cost
        def component(n):return {'name':n,'point_value':str(vals[n]),'finding_ids':findings[n]}
        economy=dict(economy,status='SOURCE_POINT_ARITHMETIC_ONLY',unit_price=str(price),
                     combined_unit_cost=str(cost),unit_contribution=str(unit),
                     revenue_component=component(price_name),cost_components=[component(n) for n in cost_names])
        goal_scope=result['objective_contract'].get('scope')
        declared_currency=declared_source_currency(packet)
        if goal_scope:economy.update(declared_source_currency=declared_currency,declared_objective_currency=goal_scope['currency'],currency_authority='DECLARATION_ONLY_NOT_VERIFIED')
        if (not result['missing_objective_inputs'] and not result['unmodeled_goal_terms'] and not result.get('objective_scope_error') and not result.get('objective_funding_basis_error') and not result.get('owner_time_budget_error') and not result.get('objective_peak_funding_error')
                and (not goal_scope or declared_currency==goal_scope['currency'])):
            L=contract(goal)
            # Fixed source arithmetic only, no invented setup cost, fee split,
            # expense allocation, local currency equivalence or conversion rate.
            denominator=price if L['mode']=='collected_cash' else unit
            if denominator>0:
                n=ceil(L['target']/denominator)
                component_cost=cost*n
                scenario={'authority':'FIXED_SOURCE_ARITHMETIC_SCENARIO_NOT_FORECAST_OR_REJECTION',
                          'target_kind':L['mode'],'target':str(L['target']),
                          'required_settled_units':n,'component_cost_for_required_units':str(component_cost),
                          'component_cost_above_cap':str(max(Decimal(0),component_cost-L['cap'])),
                          'preconditions':['Same local transaction unit, currency, prices and cost amounts for every unit.',
                                           'No additional setup or other costs in this arithmetic scenario; not an assertion that these are absent.',
                                           'The combined cost must be translated into actual itemized expense, commitment and payment terms before testing the spending cap.',
                                           'All indicated units settle before the objective deadline; neither demand, owner labor availability nor timing is established.'],
                          'limitation':'Cost allocations may differ from actual cash payments. Treat this as an objective-specific question, not a feasible plan or a candidate discard.'}
    out={'protocol':'gb1_candidate_construction_v2','status':'WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW_AND_LOCAL_TERMS',
         'candidate':packet['candidate'],'candidate_packet_fingerprint':packet['fingerprint'],
         'ledger_sha256':ledger_sha256,'objective':goal,
         'missing_objective_inputs':result['missing_objective_inputs'],
         'unmodeled_goal_terms':result['unmodeled_goal_terms'],
         'transaction_frame':frame,'transaction_unit':model.get('unit'),
         'source_model':model,'source_term_manifest':source_term_manifest(model,packet['computed'],packet['findings']),
         'source_economics':economy,'source_arithmetic_scenario':scenario,
         'support_context':packet['support'],'source_startup_items':packet['startup']['items'],
         'source_startup_authority':{'status':'STARTUP_AND_CAPITAL_TRANSLATION_REQUIRED' if model.get('startup') else 'NO_DECLARED_STARTUP_NOT_PROOF_OF_ZERO',
             'raw_declarations':model.get('startup',[]),'priced_subset_only':True,
             'limitation':'Quote-priced subset is not a complete expense schedule or funding bound. Independently distinguish costs, bond face values, restricted/refundable capital, facility principal and local obligations; do not assume unknown rows are zero.'},
         'findings':packet['findings'],'proposal_template':template,
         'local_term_requirements':{**STRUCTURAL_INPUTS,**ACQUISITION_FIELDS,**STANDING_FIELDS,**LOCAL_SCOPE_FIELDS,**owner_terms,'fulfillment':'Exact supplier/owner arrangement and delivery obligations'},
         'scope_requirements':['Actual payer, collecting and fulfilling entities and matched geography, currency, offer and dates.',
                               'Full acquisition/fulfillment/payment/overhead/obligation costs, each once, including startup and cost timing.',
                               'Real paid cohort, unique eligible denominator, delivery throughput, exact payment/clearance and refund terms.',
                               'No translation from non-equivalent units or hypothetical values; no authorization to act.'],
         'independently_verified':False,'execution_authorized':False,
         'next_action':'Authenticate independent review of this exact packet, reconcile local terms and supply a completed proposal for the existing structural audit. Do not use the template as an executable plan.'}
    # The worksheet is an input route, not simply a source snapshot. Bind it
    # to attach's authenticated disposition (never a caller-supplied review).
    # A held set cannot silently dispatch either approved or unresolved work.
    if held_review_set is not None:
        out.update(status='HOLD_UNRESOLVED_PROTECTED_REVIEW_REFERENCE_SET',
                   candidate_review_set_sha256=fingerprint(held_review_set),
                   candidate_qualification_authenticated=False,proposal_template=None,
                   next_action='Resolve the complete submitted candidate review reference set before routing any local construction. No construction or plan review dispatch.')
    elif disposition is not None:
        decision=disposition['status']
        passed=decision=='AUTHENTICATED_PACKET_REVIEW_PASS'
        rejected=decision=='AUTHENTICATED_PACKET_REVIEW_REJECT'
        out.update(candidate_review_receipt_sha256=fingerprint(disposition),
                   candidate_qualification_authenticated=passed,
                   status=('AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_TERMS' if passed else
                           'HOLD_CANDIDATE_REJECTED' if rejected else 'HOLD_CANDIDATE_NEEDS_EVIDENCE'),
                   next_action=('Reconcile exact local transaction terms and run the structural audit; independent local evidence and whole-plan review remain required.' if passed else
                                'Stop this packet-bound construction; preserve contrary evidence and restart only from a revised independently reviewed packet.' if rejected else
                                'Obtain missing candidate evidence identified by the independent review before constructing a local plan.'))
        if passed and objective_construction_blocked(result):
            out.update(status='HOLD_OBJECTIVE_INPUTS',proposal_template=None,
                next_action='Resolve the existing objective contract omissions or errors before local plan construction. Candidate qualification does not resolve objective constraints.')
        elif not passed:out['proposal_template']=None
    retrieval_errors=packet_retrieval_errors(goal,packet)
    if retrieval_errors:
        out.update(source_arithmetic_scenario=None,packet_retrieval_errors=retrieval_errors)
        # Preserve a candidate rejection, unresolved review set or invalid
        # objective; timestamp scope cannot turn those into a weaker hold.
        if out['status'] in ('WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW_AND_LOCAL_TERMS',
                             'AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_TERMS'):
            out.update(status='HOLD_PACKET_RETRIEVAL_SCOPE',proposal_template=None,
                next_action='Resolve explicitly later or invalid packet retrieval dates for this objective. Preserve all findings; use a later objective date or independently recover contemporaneous originals. No local review dispatch.')
    out['fingerprint']=fingerprint(out)
    return out



def local_evidence_links(binding,proposal,terms,retained_context,claims,*,translation=False,objective_scope=None):
    """Check exact admission digest and asserted scope; not semantic proof.

    This explicitly cannot certify who paid, the observed date, currency,
    location, price or acquisition/fulfillment terms. The exact admitted
    excerpt is review context, even if a literal number appears in it.
    """
    # The reference scope is a caller assertion. Even an unbound cited
    # excerpt can enter the objective-specific review dossier, so compare its
    # recorded retrieval clock to the explicit objective's date before
    # preparing the review. This is not the source observation/date of sale.
    retrieval_errors=[]
    if objective_scope:
        for cid in sorted(set(proposal.get('evidence_ids',[]))&set(retained_context)):
            try:
                _,retrieved=retained_context_fields(cid,retained_context[cid])
                if retrieval_calendar_day(retrieved)>date.fromisoformat(objective_scope['as_of']):
                    retrieval_errors.append(cid+': retained source retrieved after the objective as-of date; revise the reference date or recover a contemporaneous original')
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
                retrieval_errors.append(cid+': retained source retrieval time or exact excerpt invalid for the objective as-of check')
    if retrieval_errors:return {},retrieval_errors
    if 'local_term_refs' not in binding:return {},[]
    raw=binding['local_term_refs']
    if not isinstance(raw,dict) or set(raw)-set(terms):
        return {},['local_term_refs must map only modeled proposal terms']
    links={};errors=[];scope_pairs=set()
    for term,refs in raw.items():
        accepted=[];seen=set()
        if not isinstance(refs,list) or not 1<=len(refs)<=16:
            errors.append(term+': provide one to sixteen exact source references');continue
        for ref in refs:
            if not isinstance(ref,dict) or set(ref)!={'source_id','source_sha256','scope'}:
                errors.append(term+': malformed reference');continue
            cid=ref['source_id']; scope=ref['scope']
            if not isinstance(cid,str) or cid in seen or cid not in proposal.get('evidence_ids',[]):
                errors.append(term+': duplicate, malformed or uncited reference');continue
            seen.add(cid); source=retained_context.get(cid)
            if not source or ref['source_sha256']!=source['admission_manifest']['sha256']:
                errors.append(term+': source not currently admitted or excerpt digest stale');continue
            if not isinstance(scope,dict) or set(scope)!={'buyer','transaction_unit','currency','geography','as_of'} or any(not isinstance(v,str) or not v.strip() for v in scope.values()):
                errors.append(term+': incomplete asserted local scope');continue
            distinct_unit=normalized(scope['transaction_unit'])!=normalized(binding['transaction_unit'])
            translation_cost_term=(term.startswith('batch_contract.') or term in ('acquisition_cost_per_contact','standing_cost_contract'))
            if (normalized(scope['buyer'])!=normalized(proposal['buyer']) or
                (distinct_unit and not (translation and translation_cost_term))):
                errors.append(term+': asserted buyer or transaction unit conflicts with bound offer');continue
            try:
                day=date.fromisoformat(scope['as_of'])
                if day.isoformat()!=scope['as_of'] or not re.fullmatch(r'[A-Z]{3}',scope['currency']):
                    raise ValueError('invalid scope')
            except ValueError:
                errors.append(term+': invalid asserted date or currency identifier');continue
            if objective_scope and (scope["currency"]!=objective_scope["currency"] or normalized(scope["geography"])!=normalized(objective_scope["geography"])
                                    or not objective_scope["evidence_not_before"]<=scope["as_of"]<=objective_scope["as_of"]):
                errors.append(term+": asserted currency, geography or as-of date falls outside explicit objective scope/window");continue
            scope_pairs.add((scope['currency'],normalized(scope['geography'])))
            literal=None
            if term not in FIELDS and term not in ('customer_prepay','inventory_required','acquisition_cost_scope','standing_cost_contract','local_scope'):
                try:literal=states(claims[cid]['quote'],float(terms[term]))
                except (KeyError,ValueError,TypeError,OverflowError):literal=None
            accepted.append({'source_id':cid,'source_sha256':ref['source_sha256'],
                'asserted_scope':scope,'asserted_objective_scope_match':True if objective_scope else None,'local_scope_verified':False,
                'unit_relation':'DISTINCT_COST_PAYMENT_UNIT_REQUIRES_TRANSLATION' if distinct_unit else 'ASSERTED_SAME_UNIT_NOT_VERIFIED',
                'literal_numeric_match':literal,'authority':'RETAINED_CONTEXT_ONLY; literal number, asserted scope or retrieval date cannot prove the local term'})
        links[term]=accepted
    if len(scope_pairs)>1:errors.append('conflicting asserted local currency or geography across term references')
    return links,errors



def matching_pilot_design(goal, audited):
    """Recompute fixed design from exact declared inputs; no receipt authority."""
    try:
        terms=audited['supplied_terms']
        raw=terms.get('pilot_design_contract')
        experiment=audited['conditional_execution_sequence']['proof_gate']['validation_experiment']
        if raw is None:return False
        L=contract(goal);peak=peak_funding_terms(goal,L)
        if peak is not None:L['peak_funding']=peak
        budget=owner_time_terms(goal['owner_time_budget'],L['deadline']) if 'owner_time_budget' in goal else None
        labor=owner_labor_terms(terms['owner_labor_contract'],L) if budget is not None else None
        p=candidate(terms,{},lambda *_:False)
        expected=pilot_design_audit(p,L,raw,budget=budget,labor=labor)
        plan=audited['conditional_operating_plan']
        stages={row['id']:row for row in plan['stages']}
        joined=expected.get('joined_threshold_path')
        terminal=scalar_fixed_pilot_terminal_stages(expected)
        if ('requires' in stages['proof_review']
            or any(stages[stage].get(field)!=value for stage,fields in terminal.items() for field,value in fields.items())):
            return False
        if (not joined or any(plan['modeled_outcome'].get(k)!=v for k,v in scalar_fixed_path_outcome(expected).items())
            or stages['pilot_design'].get('fixed_design_audit')!=expected
            or stages['acquisition'].get('fixed_pilot_contact_schedule')!=raw['contact_schedule']
            or stages['proof_review'].get('conditional_review_day')!=raw['review_day']
            or stages['scale'].get('conditional_post_review_schedule')!=joined['scale_contact_schedule']
            or 'proof_review' not in stages['scale']['depends_on']
            or plan['execution_authorized'] is not False):
            return False
        return (expected['fits'] and raw==expected['contract']
            and experiment.get('fixed_design_audit')==expected
            and experiment.get('predeclared_design',{}).get('sample_size')==expected['sample_size']
            and experiment.get('predeclared_design',{}).get('statistical_acceptance_rule')==expected['statistical_rule']
            and experiment.get('status')=='BOUNDED_DESIGN_CONDITIONAL_NOT_AUTHORIZED')
    except (ValueError,KeyError,TypeError,InvalidOperation,OverflowError):
        return False


def matching_structural_plan(goal,audit,proposal,admitted,allowed_verdicts):
    """Replay the exact existing GB1 audit for every supported cash model.

    IDs reproduce only the original context accounting. No source or
    commercial authority comes from this deterministic replay. Exact
    protected input/response bytes and independently verified receipts
    remain necessary before a commercial judgment can be admitted.
    """
    try:
        if not isinstance(proposal,dict):return False
        ids=proposal.get('evidence_ids',[])
        if (not isinstance(ids,list) or any(not isinstance(i,str) for i in ids)
            or not set(admitted)<=set(ids)):return False
        index=audit['index']
        if type(index) is not int or index<0:return False
        generated=structural_guidance(goal,[proposal],{i:{} for i in ids},
                                    lambda *_:False,admitted_source_ids=admitted)
        rows=generated.get('proposals',[])
        if len(rows)!=1 or rows[0].get('verdict') not in allowed_verdicts:return False
        return fingerprint(dict(rows[0],index=index))==fingerprint(audit)
    except (ValueError,KeyError,TypeError,InvalidOperation,OverflowError):
        return False


def matching_scalar_plan(goal,audit,proposal=None):
    """Reconstruct source-context membership, then use the exact audit owner."""
    try:
        context=audit['plan_defensibility']['source_context']
        admitted,unadmitted=context['admitted_reference_ids'],context['unadmitted_reference_ids']
        if (not isinstance(admitted,list) or not isinstance(unadmitted,list)
            or any(not isinstance(x,str) for x in admitted+unadmitted)
            or set(admitted)&set(unadmitted)):return False
        if proposal is None:proposal=dict(audit['supplied_terms'],evidence_ids=admitted+unadmitted)
        if not isinstance(proposal,dict) or 'batch_contract' in proposal or 'recurring_contract' in proposal:return False
        return matching_structural_plan(goal,audit,proposal,admitted,
            ('CONDITIONAL_ARITHMETIC_PASS','STRUCTURAL_CORRECTION_REQUIRED'))
    except (ValueError,KeyError,TypeError,InvalidOperation,OverflowError):
        return False


def matching_complex_plan(goal,audit,proposal,retained,*,batch):
    """Joint and renewal audits must reproduce the entire row, not selected
    duplicated outputs. The own structural audit handles model overlap,
    opening funding, scope, unknown inputs, chronology, fixed pilot and any
    owner workload/peak contract. No automatic fit for complex cash models.
    """
    if not isinstance(proposal,dict) or not isinstance(retained,dict):return False
    expected='batch_contract' if batch else 'recurring_contract'
    other='recurring_contract' if batch else 'batch_contract'
    if expected not in proposal or other in proposal:return False
    verdict='BATCH_CONDITIONAL_AUDIT_NOT_FIT_VERIFIED' if batch else 'RECURRING_CONDITIONAL_AUDIT_NOT_FIT_VERIFIED'
    return matching_structural_plan(goal,audit,proposal,retained,(verdict,))


def fit_admission_prerequisites(goal, audited):
    """Declared-input gate for a future trusted fit intake, never authentication.

    Legacy unscoped or unreconciled arithmetic may be inspected, but cannot
    become a commercial fit even if a response claims every check passed.
    Derive from exact audited terms and objective, not a reviewer assertion.
    """
    L=contract(goal)
    scoped=scope_match(L,audited['supplied_terms'])
    missing=[]
    if scoped['status']!='ASSERTED_SCOPE_MATCH_NOT_VERIFIED' or audited.get('scope_contract')!=scoped:
        missing.append('MATCHED_OBJECTIVE_LOCAL_SCOPE')
    funding=L['funding']
    if funding['status']!='ASSERTED_INCREMENTAL_FUNDING_NOT_VERIFIED' or audited.get('objective_funding_basis')!=funding:
        missing.append('RECONCILED_OPENING_FUNDING')
    pilot_matches=matching_pilot_design(goal,audited)
    if 'peak_funding_contract' in goal:
        try:
            peak=peak_funding_terms(goal,L)
            expected=peak_funding_audit(peak,L,audited)
            # Keep exact comparator integrity, but use the recomputed joined
            # peak allocation when a fixed design is the declared policy.
            if 'pilot_design_contract' in audited['supplied_terms']:
                fixed=audited['conditional_execution_sequence']['proof_gate']['validation_experiment']['fixed_design_audit']
                joined=fixed.get('joined_threshold_path')
                path_fits=pilot_matches and bool(joined and joined['peak_funding_check']['fits'])
            else:
                path_fits=expected['base']['fits']
            if audited.get('conditional_peak_funding_audit')!=expected or not path_fits:
                missing.append('MATCHED_PEAK_FUNDING_PATH')
        except (ValueError,KeyError,TypeError,InvalidOperation):
            missing.append('MATCHED_PEAK_FUNDING_PATH')
    if not pilot_matches:missing.append('BOUNDED_FIXED_PILOT_DESIGN')
    return {'missing_declared_inputs':missing,'declared_inputs_complete':not missing,
            'candidate_qualification_authenticated':False,'objective_evidence_authenticated':False,
            'whole_plan_review_authenticated':False,'can_admit':False,
            'authority':'DECLARATIONS_ONLY; CURRENT AUTHENTICATED CANDIDATE QUALIFICATION, EXACT LOCAL/FUNDING RECEIPTS AND INDEPENDENT WHOLE-PLAN REVIEW STILL REQUIRED'}


def objective_fit_request(goal, packet, proposal, audited, binding, ledger_sha256, retained_context):
    """Separate review job, not a receipt or permission to execute.

    Its result must come from an authenticated reviewer through a trusted
    provenance boundary outside this proposal. Do not accept an authority
    field or a review-shaped object supplied by the proposal author.
    """
    review_audit={k:v for k,v in audited.items() if k!='gb2_binding'}
    manifest=source_term_manifest(packet['model'],packet['computed'],packet['findings'])
    local={k:{'proposed_value':audited['supplied_terms'].get(k),
              'required_receipt':req,'verified_receipt':None,
              'submitted_source_context':binding.get('local_evidence_links',{}).get(k,[]),
              'status':'LOCAL_PROOF_REQUIRED'}
           for k,req in {**{k:'Verify the exact local '+k+' and its transaction scope' for k in FIELDS},
                         **audited['evidence_required']}.items()}
    request={
        'protocol':FIT_REVIEW_PROTOCOL,
        'proposed_local_inputs':ledger_proposals([proposal])[0],
        'local_reference_binding':local_reference_binding(proposal),
        'fit_admission_prerequisites':fit_admission_prerequisites(goal,review_audit),'review_dossier':{
            'candidate_packet':packet,'objective_plan_audit':review_audit,
            'source_term_manifest':manifest,'local_term_evidence':local,
            'retained_source_context':{cid:retained_context[cid] for cid in audited['plan_defensibility']['source_context']['admitted_reference_ids'] if cid in retained_context},
            'independently_verified':False,
            'authority':'EXACT REVIEW INPUTS ONLY; NOT AN INDEPENDENT REVIEW OR LOCAL EVIDENCE'},
        'stage':'WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW',
        'candidate':packet['candidate'],
        'candidate_packet_fingerprint':packet['fingerprint'],
        'ledger_sha256':ledger_sha256,
        'objective_proposal_fingerprint':binding['objective_proposal_fingerprint'],
        'conditional_sequence_sha256':fingerprint(audited['conditional_execution_sequence']),
        'conditional_audit_sha256':fingerprint(review_audit),
        'objective':goal,'supplied_terms':audited['supplied_terms'],
        'conditional_cash':audited['conditional_cash'],
        'validation_experiment':audited['conditional_execution_sequence']['proof_gate']['validation_experiment'],
        'required_thresholds':audited['required_thresholds'],
        'required_term_evidence':audited['evidence_required'],
        'required_proofs':fit_required_proofs(review_audit),
        'authority_requirement':{
            'candidate_review':'Authenticate independent review of the exact current GB2 packet first.',
            'fit_review':'Authenticate a separate review of this exact request, including the task and response digests, independent author/reviewer session lineage, and actual evidence references verified outside the proposal.',
            'scope':'No cross-buyer, unit, currency, geography, date, or payment-order substitution. Verify current local observations, obligations, delivery and downside.',
            'decision':'Return concrete supporting and contradictory evidence for each material term; reject or require decisive additional validation if missing, stale or conflicting. A candidate review PASS is not a fit PASS.'},
        'independently_verified':False,'execution_authorized':False,
        'limitation':'Exact arithmetic is conditional. This request cannot establish local fit, source freshness, commercial feasibility, reviewer identity, or approval.'}
    request['review_response_schema']=plan_review_response_schema(request)
    request['fingerprint']=fingerprint(request)
    return request


def audited_translation_terms(audited):
    """Only exact auditable inputs; batch subterms keep their own payment unit."""
    if 'conditional_payer_route_audit' in audited:
        route=audited['conditional_payer_route_audit']
        supported={*FIELDS,*STRUCTURAL_INPUTS,*ACQUISITION_FIELDS,*STANDING_FIELDS,*LOCAL_SCOPE_FIELDS,"delivery_contract"}
        terms={k:v for k,v in route['supplied_terms'].items() if k in supported}
        terms.update({'payer_route_contract.'+k:v for k,v in route['contract'].items()})
        if route.get('fixed_pilot_design_audit'):
            terms['pilot_design_contract']=route['fixed_pilot_design_audit']['contract']
        if 'fixed_pilot_owner_labor_contract' in route:
            terms['owner_labor_contract']=route['fixed_pilot_owner_labor_contract']
        if 'payer_adverse_contract' in route['supplied_terms']:
            terms['payer_adverse_contract']=route['supplied_terms']['payer_adverse_contract']
        return terms
    if 'conditional_recurring_audit' in audited:
        cohort=audited['conditional_recurring_audit']
        supported={*FIELDS,*STRUCTURAL_INPUTS,*ACQUISITION_FIELDS,*STANDING_FIELDS,*LOCAL_SCOPE_FIELDS}
        terms={k:v for k,v in cohort['supplied_unit_terms'].items() if k in supported}
        terms.update({'recurring_contract.'+k:v for k,v in cohort['supplied_recurring_terms'].items()})
        if 'conditional_recurring_pilot_audit' in audited:
            fixed=audited['conditional_recurring_pilot_audit']
            terms['pilot_design_contract']=fixed['contract']
            if 'owner_time' in fixed:terms['owner_labor_contract']=fixed['owner_time']['labor']
        return terms
    if 'conditional_batch_audit' not in audited:
        return audited.get('supplied_terms')
    batch=audited['conditional_batch_audit']
    supported={*FIELDS,*STRUCTURAL_INPUTS,*ACQUISITION_FIELDS,*STANDING_FIELDS,*LOCAL_SCOPE_FIELDS}
    terms={k:v for k,v in batch['supplied_unit_terms'].items() if k in supported}
    for name,value in batch['supplied_batch_terms'].items():
        if isinstance(value,dict):
            terms.update({'batch_contract.'+name+'.'+k:v for k,v in value.items()})
        else:
            terms['batch_contract.'+name]=value
    if 'conditional_batch_pilot_audit' in audited:
        fixed=audited['conditional_batch_pilot_audit']
        terms['pilot_design_contract']=fixed['contract']
        if 'owner_time' in fixed:terms['owner_labor_contract']=fixed['owner_time']['labor']
    return terms


def specialized_translation_proofs(audit):
    """Extra independent commercial proofs are derived from the audited model."""
    checks={}
    if 'conditional_batch_audit' in audit:
        checks['delivery_rejection']=(
            'Verify exact joint supplier commitment, delivery rejection/inspection and remedy terms, retained expense, '
            'full remaining gross refunds, separate nonrecoverable fees, actual refund deadlines and available own cash '
            'without escrow release. Challenge the dated post-commitment full-rejection sensitivity and all reserves, '
            'including any additional liabilities, recovery costs or owner work. No payout or proof on rejected delivery.')
    if 'conditional_batch_pilot_audit' in audit:
        checks['fixed_pilot']=(
            'Independently verify the exact distinct-contact joint cohort, fixed dates, retained paid-unit threshold '
            'and full all-outcome preproof own-cash envelope; distinguish gross refundable escrow, cancellation and '
            'partial/full refunds, accepted joint delivery, unrestricted post-acceptance payout, actual fees and '
            'failed-order and standing liabilities. No deposit-only proof, cross-cohort transfer or second batch.')
        if 'owner_time' in audit['conditional_batch_pilot_audit']:
            checks['owner_time']=(
                'Independently authenticate net dated daily, total and supplied weekly remaining owner time and all disjoint '
                'fixed, per-unit and once-per-batch work for cutoff failure, post-commitment rejection and acceptance, mixed deposit/refund/payout delays, '
                'accepted delivery, final review even on cancellation, all standing and exception work and no overlap. '
                'Check full-cohort all-outcome capacity, not only the minimum successful scenario.')
    if 'conditional_recurring_audit' in audit:
        checks['service_rejection']=(
            'Independently verify exact commitment, failed or rejected service, nonrecoverable supplier cost, '
            'contingent versus incurred fees, remedies and remaining liabilities. Check dated first and renewal '
            'rejection paths, prior cleared receipts, no new commitment after rejection, no imputed payment, '
            'and actual additional owner workload before reliance. No first-period success is renewal proof.')
        checks['renewal']=(
            'Establish distinct original eligible buyers, initial paid and accepted service, and separate voluntary '
            'renewal denominators, accepted units and cleared receipts per period for this offer, local scope and dates. '
            'Reconcile complete per-period cost, fee, unpaid/refund obligations and actual capacity; no inference from first sale.')
    if 'conditional_recurring_pilot_audit' in audit:
        checks['fixed_pilot']=(
            'Independently verify the exact fixed distinct-contact cohort and dates, per-period integer thresholds and '
            'separate acceptance/clearance receipts, all-outcome gross own-cash funding and caps before proof, adverse '
            'clearance and intermediate review before next commitment, final cutoff and actual stopped-cohort liabilities. '
            'No first-clearance release, cohort replacement or transfer to scale.')
        if 'owner_time' in audit['conditional_recurring_pilot_audit']:
            checks['owner_time']=(
                'Authenticate exact net total, dated daily and supplied weekly remaining owner capacity and disjoint fixed, '
                'every attempted contact, each period commitment, acceptance and clearance, review and every previous '
                'cleared buyer eligibility check. Verify all-outcome capacity including failed/no-renewal attempts, '
                'reserved review work even on stop, actual exception/standing/reconciliation obligations and no overlapping owner time.')
    return checks


def translation_required_checks(audit):
    checks={
            'identity':'Authenticate exact candidate and separate translation reviewer session, request bytes, response bytes, exact original source and counterevidence.',
            'scope':'Reconcile buyer/operator, offer, currency, geography, dates, transaction vs per-contact, whole-batch, standing payment, finite initial/renewal cohort and settlement units.',
            'costs':'Each source expression and local obligation must map exactly once or be explicitly non-applicable with evidence; resolve overlap, unused terms, range, tax, refund, failed contacts, timing and capital.',
            'cash':'Verify exact dated commitments, all reserves, actual unrestricted cash, earned-but-unpaid escrow and clearing/refund. Independently reconcile opening goal/project scope, remaining target, lifetime spending cap (not peak capital), already incurred spend and held/unpaid obligations against the existing funding owner; avoid counting any amount twice. No amortization or allocated cost stands in for actual cash.',
            'labor':'Where an owner time budget is declared, match all fixed and per-event work to net available dated time; no implicit free or duplicated owner labor.',
            'rejection':'If a term is unsupported, contradictory or scope-mismatched, identify decisive validation or refuse; do not select or approve the plan. An authority-authenticated translation is not candidate qualification or objective fit.'}
    checks['source_contract_coherence']=SOURCE_CONTRACT_COHERENCE_PROOF
    checks['acquisition']=ACQUISITION_COHORT_PROOF
    checks.update(specialized_translation_proofs(audit))
    return checks


def source_to_local_translation_request(goal,packet,proposal,audited,binding,ledger_sha256,retained_context,terms):
    """Exact independent translation-review input, not a fit request or proof.

    Requires a current canonical candidate review packet and auditable local
    hypothesis. Source terms and local terms are separate; only authenticated
    reviewer evidence from the existing authority can establish equivalence.
    """
    manifest=source_term_manifest(packet['model'],packet['computed'],packet['findings'])
    audit={k:v for k,v in audited.items() if k!='gb2_binding'}
    ids=proposal.get('evidence_ids',[])
    required_fields={*FIELDS,*STRUCTURAL_INPUTS,*ACQUISITION_FIELDS,*STANDING_FIELDS,*LOCAL_SCOPE_FIELDS}
    request={
        'protocol':TRANSLATION_REVIEW_PROTOCOL,
        'local_reference_binding':local_reference_binding(proposal),
        'status':'WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW_AND_TRANSLATION',
        'candidate':packet['candidate'],'candidate_packet_fingerprint':packet['fingerprint'],
        'candidate_packet':packet,'ledger_sha256':ledger_sha256,
        'objective_proposal_fingerprint':binding['objective_proposal_fingerprint'],
        'objective':goal,'local_plan_audit':audit,'local_plan_audit_sha256':fingerprint(audit),
        'proposed_local_inputs':{k:v for k,v in proposal.items() if k!='gb2_binding'},
        'numeric_reconciliation':binding['numeric_reconciliation'],
        'source_term_manifest':manifest,
        'source_terms':{name:{'source_term':row,'verified_local_equivalence':None,
            'required_mapping':'Identify exact local term(s), cash event, unit and time scope or prove a non-applicable term with independent supporting and contrary evidence.',
            'status':'TRANSLATION_REQUIRED'} for name,row in manifest['terms'].items()},
        'local_terms':{name:{'proposed_value':terms.get(name),
            'submitted_source_context':binding.get('local_evidence_links',{}).get(name,[]),
            'verified_source_mapping':None,
            'status':'TRANSLATION_REQUIRED' if name in terms else 'LOCAL_TERM_NOT_SUPPLIED'}
            for name in sorted(required_fields|set(terms))},
        'retained_source_context':{cid:retained_context[cid] for cid in ids if cid in retained_context},
        'unadmitted_context_ids':sorted(set(ids)-set(retained_context)),
        'required_independent_checks':translation_required_checks(audit),
        'authority':'REVIEW INPUT ONLY; NO AUTHENTICATED REVIEW, TRANSLATION, OBJECTIVE FIT OR AUTHORIZATION',
        'independently_verified':False,'translation_verified':False,'objective_fit_verified':False,'execution_authorized':False}
    request['review_response_schema']=plan_review_response_schema(request)
    request['fingerprint']=fingerprint(request)
    return request


PLAN_REVIEW_RESPONSE_PROTOCOL="gb1_plan_review_response_v15"
FIT_REVIEW_PROTOCOL="gb1_objective_fit_review_v22"
TRANSLATION_REVIEW_PROTOCOL="gb1_source_to_local_translation_review_v19"
REVIEW_RESPONSE_CHECK_STATUSES=("SUPPORTED","NOT_APPLICABLE","UNRESOLVED","CONTRADICTED")
SHA256_HEX=re.compile(r"[0-9a-f]{64}")


def complex_local_cash_contract(request):
    """Exact modeled monetary terms, not an additive source-revenue model.

    Conditional local cash events have different payment units. Keep the
    amount, basis and exact asserted timing/scope together. A document proving
    a charge per contact does not establish a per-sale or per-period charge.
    Future terms are claims about obligations, never actual paid receipts.
    """
    audit=request["local_plan_audit"];terms=audited_translation_terms(audit)
    unit=request["candidate_packet"]["model"]["unit"]
    declared=terms.get("local_scope") or {}
    batch="conditional_batch_audit" in audit
    recurring="conditional_recurring_audit" in audit
    payer=audit.get("conditional_payer_route_audit")
    mode="payer_route_one_off" if payer else "joint_batch" if batch else "recurring_period" if recurring else "one_off"
    timing_terms={k:v for k,v in terms.items() if k in ("setup_days","sales_days","collection_days","customer_prepay",
        "recurring_contract.acquisition_days","recurring_contract.periods","batch_contract.booking_cutoff_day",
        "batch_contract.fulfillment_days","batch_contract.refund_days","batch_contract.partial_refund_contract.partial_refund_days",
        "batch_contract.payout_contract.post_acceptance_payout_days")}
    timing_terms["deadline_days"]=request["objective"]["deadline_days"]
    if payer:
        # Asserted relative-to-booking rules, never actual payment dates.
        timing_terms["payer_route_contract"]=payer["contract"]
        timing_terms["delivery_contract"]=terms.get("delivery_contract")
        timing_terms["pilot_design_contract"]=terms.get("pilot_design_contract")
        if "payer_adverse_contract" in terms:
            timing_terms["payer_adverse_contract"]=terms["payer_adverse_contract"]
    if terms.get("standing_cost_contract"):
        timing_terms["standing_payment_dates"]=[{k:row[k] for k in ("id","due_day")}
                         for row in terms["standing_cost_contract"]["payments"]]
    common={"buyer":terms["buyer"],"candidate_transaction_unit":unit,
        "currency":declared.get("currency"),"geography":declared.get("geography"),"as_of":declared.get("as_of"),
        "model_mode":mode,"timing_terms_sha256":fingerprint(timing_terms)}
    if payer:
        common.update(offer=terms["offer"],fulfillment=terms["fulfillment"],
                      payer_route=payer["contract"]["route"])
    # The request's exact audit binds the full chronological event schedule,
    # including stress/cancellation branches; these rows establish local
    # unit/contract obligations, not that any future event occurred.
    events={}
    def add(event_id,local_term,value,basis,due_day=None,**role):
        if value is None:return
        events[event_id]={"local_term":local_term,"amount":format(Decimal(str(value)),"f"),
            "event_scope":dict(common,basis=basis,due_day=due_day,**role)}
    if payer:
        advance=payer["contract"]["route"]=="COORDINATOR_ADVANCES_REIMBURSED"
        direct=payer["contract"]["route"]=="BUYER_PAYS_VENDOR_DIRECT"
        vendor=payer["contract"]["vendor_amount_per_sale"]
        delivery=terms.get("delivery_contract")
        add("price","price",terms.get("price"),"cleared_own_fee_per_accepted_engagement",
            terms["collection_days"],payer_role="BUYER",payee_role="COORDINATOR",
            economic_effect="OWN_EARNED_FEE",timing_rule="DAYS_AFTER_BOOKING_NOT_BEFORE_ACCEPTANCE")
        add("vendor_payment","payer_route_contract.vendor_amount_per_sale",vendor,
            "separate_vendor_obligation_per_engagement",None if direct else 0,
            payer_role="BUYER" if direct else "COORDINATOR",payee_role="VENDOR",
            economic_effect="OUTSIDE_OPERATOR_CASH" if direct else "OPERATOR_PRINCIPAL_DISBURSEMENT" if advance else "OPERATOR_EXPENSE",
            timing_rule="DIRECT_VENDOR_TIMING_UNESTABLISHED" if direct else "DAYS_AFTER_BOOKING")
        if advance:
            add("vendor_principal_clearance","payer_route_contract.vendor_amount_per_sale",vendor,
                "cleared_reimbursement_of_advanced_principal_per_engagement",
                payer["contract"]["reimbursement_lag_days"],payer_role="REIMBURSING_PARTY",payee_role="COORDINATOR",
                economic_effect="PRINCIPAL_RECOVERY_NOT_EARNED_REVENUE",timing_rule="DAYS_AFTER_BOOKING")
        unresolved=[]
        if vendor is None:unresolved.append("vendor_payment")
        if direct:unresolved.append("vendor_payment_timing")
        if delivery is None:unresolved.append("delivery_acceptance_timing")
        if "payer_adverse_contract" in terms:
            # These are mutually exclusive conditional liabilities, not
            # simultaneous physical receipts for a successful unit.
            unresolved.append("adverse_obligation_scope")
        if not declared or not request["objective"].get("objective_scope"):unresolved.append("local_objective_scope")
    else:
        add("price","price",terms.get("price"),"gross_customer_payment_per_unit_not_necessarily_unrestricted")
    if payer:
        add("cost_per_sale","cost_per_sale",terms.get("cost_per_sale"),
            "disjoint_nonvendor_expense_per_committed_engagement",0,payer_role="COORDINATOR",
            payee_role="NONVENDOR_COST_RECIPIENT",economic_effect="OPERATOR_EXPENSE",timing_rule="DAYS_AFTER_BOOKING")
    else:
        add("cost_per_sale","cost_per_sale",terms.get("cost_per_sale"),
            "expense_per_committed_service_period_unit" if recurring else
            "expense_per_retained_committed_batch_unit" if batch else "expense_per_modeled_sale")
    add("fee_rate","fee_rate",Decimal(str(terms["price"]))*Decimal(str(terms["fee_rate"])),
        "monetary_processor_fee_per_modeled_customer_payment")
    add("setup_cost","setup_cost",terms.get("setup_cost"),"one_time_setup_expense")
    add("acquisition_cost_per_contact","acquisition_cost_per_contact",terms.get("acquisition_cost_per_contact"),
        "expense_per_distinct_eligible_contact_including_unsuccessful")
    for key,basis in (("batch_contract.shared_fulfillment_cost","expense_once_per_committed_joint_batch"),
        ("batch_contract.partial_refund_contract.refund_fee_per_unit","additional_expense_per_fully_refunded_unit")):
        add(key,key,terms.get(key),basis)
    standing=terms.get("standing_cost_contract")
    if standing:
        for row in standing["payments"]:
            add("standing:"+row["id"],"standing_cost_contract",row["amount"],
                "one_noncancellable_standing_payment",row["due_day"])
    # A funding principal is NOT a financing fee or operating expense.
    # No unsupported loan/facility or principal flow is inferred from these rows.
    result={"check_id":"translation:costs","events":events,"timing_terms":timing_terms,
        "authority":"ASSERTED_LOCAL_PAYMENT_TERMS_ONLY; NO SOURCE ADDITIVITY, ACTUAL PAYMENT, OR FUNDING FACILITY ESTABLISHED",
        "row_fields":["event_id","amount","receipt","line_locator","event_scope"]}
    if payer:
        result.update(unresolved_events=unresolved,
            payer_role_authority="DECLARED ROLE ONLY; ACTUAL LEGAL COUNTERPARTIES, OBLIGATIONS, EVENT DATES AND SETTLEMENT UNVERIFIED",
            principal_rule="Vendor principal disbursement included in gross BOOK commitment; recovery is separate cash, never earned fee. Direct buyer/vendor money is outside operator cash. Do not sum these different roles as expenses or revenue.")
    return result


def cash_allocation_contract(request):
    """Exact claimed allocations for scalar FIT and opening-funding proofs.

    The source amounts and local fee converted to money are conditional
    numbers already present in the exact audit; no receipt or authority is
    created. Complex source translation has no deterministic one-unit sum.
    """
    fit=request["protocol"]==FIT_REVIEW_PROTOCOL
    audit=request["review_dossier"]["objective_plan_audit"] if fit else request["local_plan_audit"]
    result={"receipt_line_locator_contract":RECEIPT_LINE_LOCATOR_CONTRACT}
    if fit:
        packet=request["review_dossier"]["candidate_packet"]
        rev,costs,vals,_=scalar_components(packet)
        terms=audit["supplied_terms"]
        scoped=terms.get("local_scope") or {}
        scope=dict(buyer=terms["buyer"],transaction_unit=packet["model"]["unit"],
                   currency=scoped.get("currency"),geography=scoped.get("geography"),as_of=scoped.get("as_of"))
        result["scalar_source"]={
            "source_amounts":{k:format(vals[k],"f") for k in [rev,*costs]},
            "local_unit_amounts":{"price":format(Decimal(str(terms["price"])),"f"),
                 "cost_per_sale":format(Decimal(str(terms["cost_per_sale"])),"f"),
                 "fee_rate":format(Decimal(str(terms["price"]))*Decimal(str(terms["fee_rate"])),"f")},
            "scope":scope,
            "scope_authority":"Exact asserted scope only; fee_rate allocation is MONEY per transaction, not a percentage.",
            "row_fields":["local_term","amount","receipt","line_locator","scope"]}
    if not fit:
        result["complex_local"]=complex_local_cash_contract(request)
        if request["source_term_manifest"].get("source_startup_declarations"):
            events=result["complex_local"]["events"]
            result["startup_source"]={
                "event_ids":sorted(k for k,v in events.items() if v["local_term"] in
                    {"setup_cost","acquisition_cost_per_contact","standing_cost_contract"}),
                "row_fields":result["complex_local"]["row_fields"],
                "authority":"CLAIMED STARTUP SUBALLOCATIONS OF EXISTING EXACT LOCAL EXPENSE EVENTS; NO NEW SOURCE PRICE OR PAYMENT AUTHORITY",
                "rule":"Supported source startup checks allocate disjoint receipt lines and amounts to existing local events; aggregate claims never exceed modeled event amounts. If translation:costs is supported, each startup row must be an exact constituent of that local reconciliation, not a new charge."}
    funding=audit.get("objective_funding_basis") or {}
    if funding.get("status")=="ASSERTED_INCREMENTAL_FUNDING_NOT_VERIFIED":
        result["opening_funding"]={
            "check_id":"proof:opening_funding" if fit else "translation:cash",
            "amounts":{k:format(Decimal(funding[k]),"f") for k in ("supplied_current_cash","prior_goal_spent","prior_goal_held_unpaid",
                "other_unavailable_cash_excluding_goal_held_unpaid") if funding.get(k) is not None},
            "scope":{k:funding[k] for k in ("goal_id","project_id","currency","as_of")},
            "cash_basis":funding["cash_basis"],
            "row_fields":["funding_term","amount","posting_id","receipt","line_locator","effective_date","scope"],
            "scope_authority":"Exact asserted snapshot scope, not proof of underlying paid/held postings or other-account attribution."}
    return result


RECEIPT_LINE_LOCATOR_CONTRACT={
    "syntax":"lines:<first>-<last>",
    "indexing":"One-based inclusive LF-delimited physical lines in exact SHA-256 UTF-8 receipt bytes. Even a single line uses lines:27-27.",
    "limits":"Positive canonical decimal integers, maximum 10,000,000 line index and 1,000 lines per span.",
    "overlap":"No intersecting line spans for the same receipt content digest in the same monetary reconciliation, including distinct address aliases.",
    "recovery":"Recover original exact bytes through authorized transport. For nontext originals require separately authenticated extraction lineage to exact text artifact; do not invent lines.",
    "authority":"Claimed physical span only; matching bytes/spans do not prove independent origin, amount, scope, date, settlement, disjoint economic postings or completeness."}


def receipt_line_span(locator):
    """Canonical declared line range, not a receipt or proof of payment."""
    m=re.fullmatch(r"lines:([1-9][0-9]{0,7})-([1-9][0-9]{0,7})",locator) if isinstance(locator,str) else None
    if not m:raise ValueError("receipt locator must be canonical lines:<first>-<last>")
    first,last=map(int,m.groups())
    if last<first or last>10_000_000 or last-first>=1000:
        raise ValueError("invalid or excessive receipt line span")
    return first,last


def receipt_span_bytes(data,expected_sha256,locator):
    """Pure deterministic binding on already recovered bytes. No IO/authority.

    Does not authenticate a receipt transport, resolve PDF extraction lineage,
    determine whether a line is a transaction, or interpret its economics.
    """
    first,last=receipt_line_span(locator)
    if not isinstance(data,bytes) or not data or len(data)>32*1024*1024:
        raise ValueError("exact bounded receipt bytes required")
    if not isinstance(expected_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",expected_sha256) or hashlib.sha256(data).hexdigest()!=expected_sha256:
        raise ValueError("receipt content digest mismatch")
    try:data.decode("utf-8","strict")
    except UnicodeDecodeError as exc:raise ValueError("receipt requires exact UTF-8 text artifact and extraction lineage") from exc
    if b"\x00" in data or b"\r" in data.replace(b"\r\n",b""):
        raise ValueError("unsupported receipt text line encoding")
    end_lf=data.endswith(b"\n")
    lines=data.split(b"\n")
    if end_lf:lines.pop()
    if last>len(lines):raise ValueError("receipt span outside recovered document")
    chosen=b"\n".join(lines[first-1:last])
    if last<len(lines) or end_lf:chosen+=b"\n"
    if not chosen.strip():raise ValueError("blank receipt span")
    return {"receipt_sha256":expected_sha256,"line_locator":locator,"first_line":first,"last_line":last,
            "span_sha256":hashlib.sha256(chosen).hexdigest(),"span_byte_count":len(chosen),
            "exact_bytes_match":True,"receipt_authenticated":False,"semantic_scope_verified":False,
            "independent_lineage_verified":False,"execution_authorized":False,
            "authority":"BYTE_INTEGRITY_ONLY; ORIGINAL_TRANSPORT_AND_COMMERCIAL_LINE_SCOPE_UNVERIFIED"}


def validate_cash_allocations(schema,response):
    """Reconcile submitted line claims without accessing a receipt.

    Same document may support multiple checks or distinct lines. The same
    content digest/locator cannot be reused for a second monetary allocation
    in either reconciliation. Distinct labels are not proof of disjointness;
    trusted receipt resolution must independently inspect actual line bytes,
    posting identity, attribution, date, settlement state and completeness.
    """
    contracts=schema["cash_allocation_contract"]
    scalar=contracts.get("scalar_source")
    funding=contracts.get("opening_funding")
    complex_local=contracts.get("complex_local")
    startup_source=contracts.get("startup_source")
    startup_totals={k:Fraction(0) for k in startup_source["event_ids"]} if startup_source else {}
    startup_counts={k:0 for k in startup_totals}
    startup_rows=set();local_rows=set()
    totals={k:Fraction(0) for k in scalar["local_unit_amounts"]} if scalar else {}
    opening={k:Fraction(0) for k in funding["amounts"]} if funding else {}
    seen={};postings=set()
    scalar_complete=True
    def amount(raw):
        if not isinstance(raw,str) or len(raw)>80 or not re.fullmatch(r"\d+(?:\.\d+)?",raw):
            raise ValueError("cash allocation requires exact nonnegative decimal text")
        v=Decimal(raw)
        if not v.is_finite() or v<0 or v>Decimal("1000000000000"):
            raise ValueError("cash allocation outside numeric contract")
        return Fraction(v)
    def exact_id(v):
        return isinstance(v,str) and bool(v) and len(v)<=256 and v==v.strip()
    def row_reference(row,check,category):
        ref=row["receipt"]
        if (not isinstance(ref,dict) or ref.get("kind")!="external_receipt"
            or ref not in check["support_evidence"] or not exact_id(row["line_locator"])):
            raise ValueError("allocation must identify an exact supported receipt and line locator")
        # Physical ranges declared within the same document must be disjoint
        # in one monetary reconciliation. Distinct URLs are not distinct bytes.
        first,last=receipt_line_span(row["line_locator"])
        seen.setdefault((category,ref["sha256"]),[]).append((first,last))
    for key,check in response["checks"].items():
        rows=check["cash_allocations"];term=key.removeprefix("source:")
        is_source=bool(scalar and key.startswith("source:") and term in scalar["source_amounts"])
        is_funding=bool(funding and key==funding["check_id"])
        is_complex=bool(complex_local and key==complex_local["check_id"])
        is_startup=bool(startup_source and schema["checks"][key]["item_kind"]=="source_startup")
        if not isinstance(rows,list) or len(rows)>(8192 if is_complex else 256):
            raise ValueError(key+": invalid or excessive cash allocation rows")
        if check["status"]!="SUPPORTED" or not (is_source or is_funding or is_complex or is_startup):
            if rows:raise ValueError(key+": cash claims only allowed for supported allocated checks")
            if is_source:scalar_complete=False
            continue
        if is_source:
            subtotal=Fraction(0);mapped=set();expected=amount(scalar["source_amounts"][term])
            for row in rows:
                if not isinstance(row,dict) or set(row)!=set(scalar["row_fields"]) or row["scope"]!=scalar["scope"]:
                    raise ValueError(key+": allocation scope or fields differ from exact local transaction")
                local=row["local_term"]
                if local not in check["mapped_local_terms"]:raise ValueError(key+": allocation outside mapped local terms")
                v=amount(row["amount"])
                if v==0 and expected!=0:raise ValueError(key+": zero padding of positive source allocation")
                row_reference(row,check,"scalar");subtotal+=v;totals[local]+=v;mapped.add(local)
            if not rows or subtotal!=expected or mapped!=set(check["mapped_local_terms"]):
                raise ValueError(key+": source amount must allocate exactly once to its mapped local terms")
        elif is_startup:
            events=complex_local["events"];mapped=set()
            for row in rows:
                if not isinstance(row,dict) or set(row)!=set(startup_source["row_fields"]):
                    raise ValueError(key+": invalid startup expense allocation fields")
                ident=row["event_id"]
                if ident not in startup_totals:
                    raise ValueError(key+": startup allocation outside existing startup expense events")
                event=events[ident];term=event["local_term"]
                if term not in check["mapped_local_terms"] or row["event_scope"]!=event["event_scope"]:
                    raise ValueError(key+": startup expense mapping, timing or local scope mismatch")
                local_check=response["checks"]["local:"+term]
                if local_check["status"]!="SUPPORTED" or row["receipt"] not in local_check["support_evidence"]:
                    raise ValueError(key+": startup allocation not linked to exact supported local term")
                v=amount(row["amount"]);expected=amount(event["amount"])
                if v==0 and expected!=0:
                    raise ValueError(key+": zero padding of positive startup expense")
                row_reference(row,check,"startup_source")
                startup_totals[ident]+=v;startup_counts[ident]+=1
                mapped.add(term);startup_rows.add(fingerprint(row))
            if not rows or mapped!=set(check["mapped_local_terms"]):
                raise ValueError(key+": supported startup expense must have disjoint monetary allocations for all mapped local terms")
        elif is_complex:
            if complex_local.get("unresolved_events"):
                raise ValueError(key+": unresolved payer amount, timing or scope prevents complete local reconciliation")
            events=complex_local["events"]
            summed={k:Fraction(0) for k in events};counts={k:0 for k in events}
            for row in rows:
                if not isinstance(row,dict) or set(row)!=set(complex_local["row_fields"]):
                    raise ValueError(key+": invalid local event allocation fields")
                ident=row["event_id"];event=events.get(ident)
                if event is None or row["event_scope"]!=event["event_scope"]:
                    raise ValueError(key+": local event payment unit, timing or scope mismatch")
                local_check=response["checks"]["local:"+event["local_term"]]
                if local_check["status"]!="SUPPORTED" or row["receipt"] not in local_check["support_evidence"]:
                    raise ValueError(key+": allocation not linked to the exact supported local term")
                v=amount(row["amount"]);expected=amount(event["amount"])
                if v==0 and expected!=0:raise ValueError(key+": zero padding of positive obligation")
                row_reference(row,check,"complex_local");summed[ident]+=v;counts[ident]+=1
                local_rows.add(fingerprint(row))
            if any(v!=amount(events[k]["amount"]) or not counts[k] or v==0 and counts[k]!=1 for k,v in summed.items()):
                raise ValueError(key+": distinct local event amounts must reconcile exactly, including asserted zeros")
        else:
            order=[]
            for row in rows:
                if not isinstance(row,dict) or set(row)!=set(funding["row_fields"]) or row["scope"]!=funding["scope"]:
                    raise ValueError(key+": posting scope or fields differ from exact opening snapshot")
                term=row["funding_term"]
                posting=row["posting_id"];when=row["effective_date"]
                if (term not in opening or not exact_id(posting) or normalized(posting) in postings
                    or not isinstance(when,str) or date.fromisoformat(when).isoformat()!=when
                    or when>funding["scope"]["as_of"]):
                    raise ValueError(key+": duplicate, unknown, future or invalid opening posting")
                if term=="supplied_current_cash" and when!=funding["scope"]["as_of"]:
                    raise ValueError(key+": current balance must be at the opening snapshot date")
                v=amount(row["amount"])
                if v<=0:raise ValueError(key+": zero or missing posting does not establish funding")
                row_reference(row,check,"funding");postings.add(normalized(posting))
                opening[term]+=v;order.append((when,posting))
            if order!=sorted(order):raise ValueError(key+": opening postings must be in effective-date/ID order")
            if any(v!=amount(funding["amounts"][k]) for k,v in opening.items()):
                raise ValueError(key+": opening cash, paid and held postings do not reconcile exactly")
    for ranges in seen.values():
        ranges.sort()
        if any(b[0]<=a[1] for a,b in zip(ranges,ranges[1:])):
            raise ValueError("overlapping receipt content line spans in monetary reconciliation")
    if startup_source:
        for k,v in startup_totals.items():
            expected=amount(complex_local["events"][k]["amount"])
            if v>expected or expected==0 and startup_counts[k]>1:
                raise ValueError("startup source allocations exceed the modeled local expense or repeat an explicit zero")
        if response["checks"][complex_local["check_id"]]["status"]=="SUPPORTED" and not startup_rows<=local_rows:
            raise ValueError("startup source allocations are not exact constituent rows of the complete local expense reconciliation")
    if scalar:
        for k,v in totals.items():
            expected=amount(scalar["local_unit_amounts"][k])
            if v>expected or scalar_complete and v!=expected:
                raise ValueError("source allocations do not reconcile exact local price, direct cost and monetary fee")
    return {"authority":"CLAIM_RECONCILIATION_ONLY; RECEIPT BYTES, SCOPE AND DISJOINT POSTINGS REQUIRE INDEPENDENT RESOLUTION",
            "scalar_claims_complete":scalar is not None and scalar_complete,
            "opening_claims_complete":funding is not None and response["checks"][funding["check_id"]]["status"]=="SUPPORTED",
            "complex_local_claims_complete":complex_local is not None and response["checks"][complex_local["check_id"]]["status"]=="SUPPORTED",
            "startup_source_claims_count":len(startup_rows),
            "receipt_lines_verified":False}


def plan_review_response_schema(request):
    """Enumerate exact check IDs and source context available to a reviewer.

    External receipts are deliberately NOT admitted here. A local proof or
    source-to-local equivalence needs actual receipt bytes recovered and
    verified by the existing independent authority, not a quote or ID pasted
    by a response author.
    """
    checks={};context={}
    def add(prefix,term,kind,allow_na=False,ids=()):
        checks[prefix+":"+term]={"item_kind":kind,"term":term,"allow_not_applicable":allow_na,
            "candidate_finding_ids":sorted(set(ids)),"external_receipt_required_for_resolved_status":True}
    if request["protocol"]==FIT_REVIEW_PROTOCOL:
        dossier=request["review_dossier"]
        packet=dossier["candidate_packet"];retained=dossier["retained_source_context"]
        for k,v in dossier["local_term_evidence"].items():
            add("local",k,"local_term",v["proposed_value"] is None)
            checks["local:"+k]["allow_supported"]=v["proposed_value"] is not None
        # An exact aggregate amount is not a source-to-local mapping.
        parts=scalar_components(packet)
        if parts is None:raise ValueError("fit requires exact scalar source components")
        revenue,costs,_,_=parts
        manifest=dossier["source_term_manifest"]
        for k,v in manifest["terms"].items():
            used=k==revenue or k in costs
            add("source",k,"source_term",not used,v["finding_ids"])
            if used:
                checks["source:"+k]["allowed_local_terms"]=["price"] if k==revenue else ["cost_per_sale","fee_rate"]
                checks["source:"+k]["require_all_candidate_findings_addressed"]=True
            restrict_source_mapping(checks["source:"+k],k,v,["cost_per_sale","fee_rate"],manifest["original_formulas"])
        for k in request["required_proofs"]:add("proof",k,"objective_proof")
        key="proof:source_contract_coherence"
        if key in checks:
            checks[key]["candidate_finding_ids"]=source_contract_binding_ids(manifest,packet.get("support"))
            checks[key]["require_all_candidate_findings_addressed"]=True
            checks[key]["coherence_check"]=True
    elif request["protocol"]==TRANSLATION_REVIEW_PROTOCOL:
        packet=request["candidate_packet"];retained=request["retained_source_context"]
        local_cost_terms=sorted({x["local_term"] for x in complex_local_cash_contract(request)["events"].values()
                                 if x["local_term"]!="price"})
        for k,v in request["source_terms"].items():
            source=v["source_term"];declared=source.get("declared_input") or {}
            # Pure monetary roles used in the relevant expression must
            # preserve their financial meaning. Rates, quantities, and
            # explicit non-applicability of other source cost terms need
            # separate independent scope evidence; no source sum assumed.
            is_revenue=declared.get("role")=="revenue" and "revenue" in source["expression_roles"]
            is_cost=declared.get("role")=="cost" and "direct_costs" in source["expression_roles"]
            sole_revenue=is_revenue and normalized(request["source_term_manifest"]["original_formulas"]["revenue"])==k
            add("source",k,"source_term",not sole_revenue,source["finding_ids"])
            if source["expression_roles"]:
                checks["source:"+k]["require_all_candidate_findings_addressed"]=True
            if is_revenue:checks["source:"+k]["allowed_local_terms"]=["price"]
            if is_cost:checks["source:"+k]["allowed_local_terms"]=local_cost_terms
            restrict_source_mapping(checks["source:"+k],k,source,local_cost_terms,request["source_term_manifest"]["original_formulas"])
        for k,v in request["local_terms"].items():
            add("local",k,"local_term",v["status"]=="LOCAL_TERM_NOT_SUPPLIED")
            checks["local:"+k]["allow_supported"]=(v["status"]!="LOCAL_TERM_NOT_SUPPLIED" and v["proposed_value"] is not None)
        # All source startup declarations need individual adjudication, not
        # merely the quote-priced subset in packet.startup. A refundable
        # deposit, bond face value or borrowing principal is not an expense.
        raw_startup=request["source_term_manifest"]["source_startup_declarations"]
        declarations=raw_startup if isinstance(raw_startup,list) else [raw_startup] if raw_startup else []
        holding={f["id"] for f in packet["findings"]}
        expense_terms=sorted(set(local_cost_terms)&{"setup_cost","standing_cost_contract","acquisition_cost_per_contact"})
        for i,row in enumerate(declarations):
            refs=row.get("finding_ids",[]) if isinstance(row,dict) else []
            refs=[r for r in refs if isinstance(r,str)] if isinstance(refs,list) else []
            ident=str(i)
            add("startup",ident,"source_startup",True,set(refs)&holding)
            checks["startup:"+ident].update(
                source_declaration=row,
                source_declaration_sha256=fingerprint(row),
                missing_candidate_finding_ids=sorted(set(refs)-holding),
                allowed_local_terms=expense_terms,
                require_all_candidate_findings_addressed=True,
                required_treatment="Prove the actual local startup expense, its payment timing, disjoint amount and mapped expense event, or show with independent receipts that this source obligation is not applicable locally. Do not equate a face-value bond, restricted capital, refundable deposit, borrowed principal, credit facility or receivable advance with an operating expense or earned revenue; if required and not represented by this cash model, leave UNRESOLVED or CONTRADICTED. A missing source amount is not zero.")
            basis=startup_non_cash_basis(row)
            if basis is not None:
                checks["startup:"+ident].update(source_mapping_basis=basis,allowed_local_terms=[],
                    required_treatment=checks["startup:"+ident]["required_treatment"]+
                        " This declaration identifies a capital balance, bond amount, financing rate or undecomposed deposit/mixed cash; no direct expense mapping is permitted. Keep unresolved or contradicted until separate actual local expense and capital/refund treatment are supplied, or demonstrate genuine nonapplicability.")
        # Reviewer identity is deliberately NOT something the reviewer can
        # assert as a passing check. The authenticated authority must prove
        # it independently from exact orchestration/task/artifact lineage.
        for k in ("scope","costs","cash","source_contract_coherence","acquisition",*specialized_translation_proofs(request["local_plan_audit"])):
            add("translation",k,"translation_proof")
        checks["translation:source_contract_coherence"]["candidate_finding_ids"]=source_contract_binding_ids(request["source_term_manifest"],packet.get("support"))
        checks["translation:source_contract_coherence"]["require_all_candidate_findings_addressed"]=True
        checks["translation:source_contract_coherence"]["coherence_check"]=True
    else:raise ValueError("unsupported current plan review request protocol")
    acquisition_check=("proof:" if request["protocol"]==FIT_REVIEW_PROTOCOL else "translation:")+"acquisition"
    checks[acquisition_check].update(acquisition_cohort_descriptor(request))
    for finding in packet["findings"]:
        ident=finding["id"]
        context["packet_finding:"+ident]={"sha256":fingerprint(finding),"authority":"CURRENT_CANDIDATE_CONTEXT_ONLY"}
    for ident,row in retained.items():
        context["retained_excerpt:"+ident]={"sha256":row["admission_manifest"]["sha256"],"authority":"CURRENT_ADMITTED_CONTEXT_ONLY"}
    return {"response_protocol":PLAN_REVIEW_RESPONSE_PROTOCOL,"checks":checks,
            "cash_allocation_contract":cash_allocation_contract(request),
            "context_references":context,
            "decisions":["PASS","NEEDS_EVIDENCE","REJECT"],"check_statuses":list(REVIEW_RESPONSE_CHECK_STATUSES),
            "response_fields":["protocol","request_fingerprint","candidate_packet_fingerprint","ledger_sha256",
                "objective_proposal_fingerprint","decision","checks","cheapest_real_world_test"],
            "check_fields":["status","reason","support_evidence","counterevidence","counterevidence_resolution",
                "mapped_local_terms","decisive_next_check","cash_allocations"],
            "reference_format":{"kind":"packet_finding|retained_excerpt|external_receipt","id":"exact source or artifact ID, no leading or trailing whitespace","sha256":"exact lowercase SHA-256 digest"},
            "rules":["A response is not independent evidence. Return all named checks, exact current request/candidate/ledger/objective digests, concrete supporting and contrary references and reason. A resolved local proof must identify an actual external receipt; packet snippets and claimed scope alone do not establish it.",
                "Every supported source term maps to one or more modeled local terms that are themselves supported; an exact fit component cannot be declared non-applicable or mapped outside its price/cost scope. All marked bound findings must be addressed as support or resolved counterevidence. A non-applicable term must have evidence and explicit justification. No duplicated or omitted source costs.",
                "For supported scalar FIT source terms, allocate the exact source amount in money to each mapped local term; the total must match local price, direct cost and price-times-fee. Cite the external receipt with canonical physical lines:<first>-<last> locator and current asserted scope; no overlapping content/line allocation within a reconciliation. For nontext original receipts, provide authenticated extraction lineage in separate proof; no arbitrary line labels. For opening funding (fit or translation), enumerate disjoint signed-off snapshot posting claims using the supplied fields, effective-date/ID order, exact amounts and current cash balance date. Do not count a paid posting again as held/unpaid. Supported startup source checks must allocate exact disjoint receipt lines to existing startup local expense events without exceeding their modeled amounts; when translation:costs is supported the startup allocations are exact constituent rows, not extra charges. Unknown allocations remain unresolved; use an empty list on other or unresolved checks. Shared documents may have distinct independently verifiable lines. These are claims, not proof.",
                "Within one check, the same external receipt content digest cannot be cited as both support and counterevidence using address aliases. Different checks may cite the same document in different roles; if one document contains conflicting passages for one check, keep that check unresolved and obtain disambiguated scoped evidence rather than use aliases to assert resolution.",
                "PASS requires every check supported or legitimately not applicable, with no unaddressed counterevidence. Unresolved or contradicted checks name the decisive next validation. A source reference must match the exact current manifest; external receipt IDs remain unresolved until the trusted authority recovers and verifies bytes and semantic scope.",
                "The reviewer must not assert authority, authorization, verified identity, completed payment or blanket evidence strength. Actual author/reviewer session separation, exact task/result bytes, receipt retrieval and independent commercial adjudication belong to the existing authenticated authority outside this proposal."],
            "authority":"RESPONSE SHAPE CONTRACT ONLY; NEVER AUTHENTICATION OR PLAN APPROVAL"}


def local_reference_binding(proposal):
    raw=proposal['gb2_binding']
    return {'transaction_unit':raw['transaction_unit'],'local_term_refs':raw.get('local_term_refs',{})}


def bound_proposal_fingerprint(goal,proposal,packet,refs):
    return fingerprint({'protocol':PROTOCOL,'goal':goal,'proposal':proposal,
        'candidate':packet['candidate'],'packet_fingerprint':packet['fingerprint'],
        'transaction_unit':refs['transaction_unit'],'local_term_refs':refs['local_term_refs']})


# Parse the exact excerpt produced by brain_handoff.prepare. The record is
# still only context; checksum agreement cannot authenticate its origin.
_EXCERPT_HEADER="# Public commercial research source excerpt\n\n"
_EXCERPT_BOUNDARY=("\nStatus: retained source excerpt; independent provider verification not "
    "established. Not approved as a numeric planning input.\n\nSource excerpt:\n\n")


def retrieval_calendar_day(value):
    # Exact offset-bearing recorded clock; no guessed local timezone. The
    # objective is date-granular: compare the calendar day as recorded, not
    # an inferred transaction date or an intra-day order of knowledge.
    if not isinstance(value,str) or re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)',value) is None:
        raise ValueError('missing exact offset-bearing retrieval timestamp')
    timestamp=datetime.fromisoformat(value.replace('Z','+00:00'))
    return timestamp.date()


def packet_retrieval_errors(goal,packet):
    # Do not reinterpret missing dates as a date or reject GB2's independent
    # qualification. Explicit conflicting acquisition clocks prevent a
    # local objective review; unknown dates still need original evidence.
    scope=goal.get('objective_scope')
    if not isinstance(scope,dict):return []
    try:cutoff=date.fromisoformat(scope['as_of'])
    except (KeyError,TypeError,ValueError):return [] # structural objective gate owns this
    errors=[]
    for finding in packet['findings']:
        recorded=finding.get('retrieved_at')
        if recorded is None:continue
        ident=finding['id']
        try:
            if retrieval_calendar_day(recorded)>cutoff:
                errors.append(ident+': packet finding retrieved after the objective as-of date')
        except (TypeError,ValueError,OverflowError):
            errors.append(ident+': invalid recorded packet finding retrieval time')
    return errors


def retained_context_fields(cid,row):
    if not isinstance(row,dict) or set(row)!={'excerpt','admission_manifest'}:raise ValueError('invalid retained context')
    body,manifest=row['excerpt'],row['admission_manifest']
    if not isinstance(body,str) or not isinstance(manifest,dict) or set(manifest)!={
        'scope','source_id','source_url','sha256','verification','numeric_input_ready','brain_delivery_verified'}:
        raise ValueError('invalid retained excerpt manifest')
    if (manifest['scope']!='PROJECT_SOURCE' or manifest['source_id']!=cid
        or manifest['verification']!='source_only_not_independently_verified'
        or manifest['numeric_input_ready'] is not False or manifest['brain_delivery_verified'] is not False
        or hashlib.sha256(body.encode('utf-8')).hexdigest()!=manifest['sha256']):
        raise ValueError('retained excerpt bytes or context authority mismatch')
    url=urlsplit(manifest['source_url'])
    if url.scheme!='https' or not url.hostname or url.username or url.password:raise ValueError('invalid source URL')
    prefix=_EXCERPT_HEADER+'Source: '+manifest['source_url']+'\nRetrieved: '
    if not body.startswith(prefix) or not body.endswith('\n'):raise ValueError('invalid excerpt body')
    # Split only a unique exact formatting boundary. A quote or research
    # question containing the same marker is ambiguous, not numeric proof.
    header,sep,tail=body.partition(_EXCERPT_BOUNDARY)
    if not sep or _EXCERPT_BOUNDARY in tail:raise ValueError('ambiguous excerpt boundary')
    pattern=r'([^\n]+)\nGB2 reference: '+re.escape(cid)+r'\nGB2 cycle: [^\n]+\nResearch question: [\s\S]*?\nEvidence character span: (\d+)–(\d+)'
    match=re.fullmatch(pattern,header[len(prefix):])
    if not match:raise ValueError('excerpt source identity/span mismatch')
    quote=tail[:-1]
    if not quote or int(match[3])-int(match[2])!=len(quote):raise ValueError('excerpt quote/span mismatch')
    return quote,match[1]


def retained_context_quote(cid,row):
    return retained_context_fields(cid,row)[0]


def review_context_matches(local,retained,refs,proposal,terms,goal,*,translation):
    """Re-run the original scope/conflict/numeric-context owner, not trust
    duplicated flags. The raw exact proposal/ref envelope is digest-bound,
    but still needs protected origin bytes and independent source review.
    """
    if not isinstance(retained,dict):return False
    ids=proposal.get('evidence_ids',[])
    if not isinstance(ids,list) or any(not isinstance(i,str) for i in ids) or not set(retained)<=set(ids):return False
    claims={cid:{'quote':retained_context_quote(cid,row)} for cid,row in retained.items()}
    expected,errors=local_evidence_links(refs,proposal,terms,retained,claims,
        translation=translation,objective_scope=goal.get('objective_scope'))
    if errors or not set(expected)<=set(local):return False
    return all(fingerprint(row['submitted_source_context'])==fingerprint(expected.get(k,[]))
               for k,row in local.items())


def exact_review_inputs_match(request,packet):
    """Reject inconsistent duplicate review inputs even after self-rehash.

    This is a consistency check against the supplied current generated
    dossier, not proof that a caller-supplied dossier is authentic. The
    protected authority must still recover the original task/audit bytes.
    """
    if packet_retrieval_errors(request['objective'],packet):return False
    manifest=source_term_manifest(packet['model'],packet['computed'],packet['findings'])
    if request.get('candidate')!=packet['candidate']:
        return False
    proposal=request['proposed_local_inputs']
    if not isinstance(proposal,dict) or 'gb2_binding' in proposal:return False
    refs=request['local_reference_binding']
    if not isinstance(refs,dict) or set(refs)!={'transaction_unit','local_term_refs'}:return False
    if not isinstance(refs['transaction_unit'],str) or not normalized(refs['transaction_unit']):return False
    if not normalized(packet['model'].get('unit')) or normalized(refs['transaction_unit'])!=normalized(packet['model']['unit']):return False
    if any(not normalized(proposal.get(p)) or normalized(proposal.get(p))!=normalized(packet['frame'].get(f)) for p,f in FRAME_FIELDS.items()):return False
    if request.get('objective_proposal_fingerprint')!=bound_proposal_fingerprint(request['objective'],proposal,packet,refs):return False
    if request['protocol']==FIT_REVIEW_PROTOCOL:
        dossier=request['review_dossier'];audit=dossier['objective_plan_audit']
        if not matching_scalar_plan(request['objective'],audit,proposal):return False
        if audit['verdict']!='CONDITIONAL_ARITHMETIC_PASS' or reconcile(packet,audit['supplied_terms'])['status']!='EXACT_ARITHMETIC_MATCH_ONLY':return False
        if (dossier.get('independently_verified') is not False
            or dossier.get('source_term_manifest')!=manifest
            or request.get('validation_experiment')!=audit['conditional_execution_sequence']['proof_gate']['validation_experiment']
            or request.get('required_thresholds')!=audit['required_thresholds']
            or request.get('required_term_evidence')!=audit['evidence_required']):
            return False
        experiment=audit['conditional_execution_sequence']['proof_gate']['validation_experiment']
        if ('pilot_design_contract' in audit['supplied_terms'] or 'fixed_design_audit' in experiment) and not matching_pilot_design(request['objective'],audit):return False
        required={**{k:'Verify the exact local '+k+' and its transaction scope' for k in FIELDS},**audit['evidence_required']}
        local=dossier['local_term_evidence'];retained=dossier['retained_source_context']
        if set(retained)!=set(audit['plan_defensibility']['source_context']['admitted_reference_ids']):return False
        if not isinstance(local,dict) or set(local)!=set(required):return False
        if not review_context_matches(local,retained,refs,proposal,audit['supplied_terms'],request['objective'],translation=False):return False
        for k,requirement in required.items():
            row=local[k]
            if (not isinstance(row,dict) or set(row)!={'proposed_value','required_receipt','verified_receipt','submitted_source_context','status'}
                or row['proposed_value']!=audit['supplied_terms'].get(k) or row['required_receipt']!=requirement
                or row['verified_receipt'] is not None or row['status']!='LOCAL_PROOF_REQUIRED'):
                return False
    elif request['protocol']==TRANSLATION_REVIEW_PROTOCOL:
        audit=request['local_plan_audit']
        if (request.get('local_plan_audit_sha256')!=fingerprint(audit)
            or request.get('source_term_manifest')!=manifest
            or request.get('translation_verified') is not False or request.get('objective_fit_verified') is not False):
            return False
        batch_path=('conditional_batch_audit' in audit or 'conditional_batch_pilot_audit' in audit or 'batch_contract' in proposal)
        recurring_path=('conditional_recurring_audit' in audit or 'recurring_contract' in proposal or 'conditional_recurring_pilot_audit' in audit)
        if batch_path and recurring_path:return False
        if batch_path:
            if not matching_complex_plan(request['objective'],audit,proposal,request['retained_source_context'],batch=True):return False
        elif recurring_path:
            if not matching_complex_plan(request['objective'],audit,proposal,request['retained_source_context'],batch=False):return False
        elif not matching_scalar_plan(request['objective'],audit,proposal):return False
        proof_descriptions=request.get('required_independent_checks')
        if proof_descriptions!=translation_required_checks(audit):
            return False
        source=request['source_terms']
        if not isinstance(source,dict) or set(source)!=set(manifest['terms']):return False
        for k,term in manifest['terms'].items():
            row=source[k]
            if (not isinstance(row,dict) or set(row)!={'source_term','verified_local_equivalence','required_mapping','status'}
                or row['source_term']!=term or row['verified_local_equivalence'] is not None
                or row['status']!='TRANSLATION_REQUIRED'
                or row['required_mapping']!='Identify exact local term(s), cash event, unit and time scope or prove a non-applicable term with independent supporting and contrary evidence.'):
                return False
        terms=audited_translation_terms(audit)
        if not isinstance(terms,dict):return False
        numeric=numeric_reconciliation(packet,terms,batch=batch_path,recurring=recurring_path)
        if (numeric['status'] not in ('TRANSLATION_REQUIRED','DIFFERS_FROM_DOSSIER')
                or request.get('numeric_reconciliation')!=numeric):
            return False
        required={*FIELDS,*STRUCTURAL_INPUTS,*ACQUISITION_FIELDS,*STANDING_FIELDS,*LOCAL_SCOPE_FIELDS}|set(terms)
        local=request['local_terms'];retained=request['retained_source_context']
        ids=set(request['proposed_local_inputs'].get('evidence_ids',[]))
        if not set(retained)<=ids or request.get('unadmitted_context_ids')!=sorted(ids-set(retained)):return False
        if not isinstance(local,dict) or set(local)!=required:return False
        if not batch_path and not recurring_path and set(retained)!=set(audit['plan_defensibility']['source_context']['admitted_reference_ids']):return False
        if not review_context_matches(local,retained,refs,proposal,terms,request['objective'],translation=True):return False
        for k in required:
            row=local[k]
            if (not isinstance(row,dict) or set(row)!={'proposed_value','submitted_source_context','verified_source_mapping','status'}
                or row['proposed_value']!=terms.get(k) or row['verified_source_mapping'] is not None
                or row['status']!=('TRANSLATION_REQUIRED' if k in terms else 'LOCAL_TERM_NOT_SUPPLIED')):
                return False
    else:return False
    return (audit.get('execution_authorized') is False and audit.get('commercially_supported') is False
            and audit.get('conditional_operating_plan',{}).get('objective')==request['objective'])


def validate_plan_review_response(current_request,response):
    """Fail-closed response-format check for the *current generated request*.

    This is not an intake path from a proposal and confers no authority,
    even for a complete claimed PASS. No external receipt is verified by
    accepting its ID/digest; the authenticated review authority must resolve
    it, bind request/result bytes and verify actual independent lineage.
    """
    denied={"valid_response":False,"independently_verified":False,"evidence_verified":False,
            "objective_fit_verified":False,"translation_verified":False,"execution_authorized":False}
    def reject(detail):return dict(denied,reason=detail)
    def explanation(v):return isinstance(v,str) and 3<=len(v.split()) and len(v)<=12000
    def digest(v):return isinstance(v,str) and SHA256_HEX.fullmatch(v) is not None
    try:
        if not isinstance(current_request,dict) or not isinstance(response,dict):
            return reject("current generated request and structured response required")
        request=current_request
        if request.get("independently_verified") is not False or request.get("execution_authorized") is not False:
            return reject("review request cannot contain authority or approval")
        if request.get("fingerprint")!=fingerprint({k:v for k,v in request.items() if k!="fingerprint"}):
            return reject("request content digest is stale or invalid")
        schema=plan_review_response_schema(request)
        if request.get("review_response_schema")!=schema:
            return reject("request schema does not match current review protocol")
        preconditions=None
        if request["protocol"]==FIT_REVIEW_PROTOCOL:
            audit=request["review_dossier"]["objective_plan_audit"]
            preconditions=fit_admission_prerequisites(request["objective"],audit)
            if (request.get("fit_admission_prerequisites")!=preconditions or
                request.get("conditional_audit_sha256")!=fingerprint(audit) or
                request.get("conditional_sequence_sha256")!=fingerprint(audit["conditional_execution_sequence"]) or
                request.get("conditional_cash")!=audit["conditional_cash"] or
                request.get("supplied_terms")!=audit["supplied_terms"] or
                request.get("required_proofs")!=fit_required_proofs(audit)):
                return reject("fit admission prerequisites or exact linked audit do not match")
        packet=request["review_dossier"]["candidate_packet"] if request["protocol"]==FIT_REVIEW_PROTOCOL else request["candidate_packet"]
        packet_digest=hashlib.sha256(json.dumps({k:v for k,v in packet.items() if k!="fingerprint"},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if packet_digest!=packet.get("fingerprint") or packet_digest!=request.get("candidate_packet_fingerprint"):
            return reject("candidate packet digest mismatch")
        if not exact_review_inputs_match(request,packet):
            return reject("review input manifest, local checks, objective or exact linked audit do not match")
        keys=("candidate_packet_fingerprint","ledger_sha256","objective_proposal_fingerprint")
        if not all(digest(request.get(k)) for k in keys):
            return reject("current candidate, ledger and objective digests required")
        if set(response)!=set(schema["response_fields"]) or response["protocol"]!=schema["response_protocol"]:
            return reject("response has missing, extra or unsupported fields")
        if response["request_fingerprint"]!=request["fingerprint"] or any(response[k]!=request[k] for k in keys):
            return reject("response references a different or stale request, candidate, ledger or objective")
        if response["decision"] not in schema["decisions"] or not explanation(response["cheapest_real_world_test"]):
            return reject("explicit decision and concrete cheapest validation required")
        if not isinstance(response["checks"],dict) or set(response["checks"])!=set(schema["checks"]):
            return reject("all and only current source, local and proof checks are required")
        external={}
        def refs(items):
            if not isinstance(items,list) or len(items)>64:raise ValueError("malformed or excessive evidence references")
            seen=set()
            for ref in items:
                if not isinstance(ref,dict) or set(ref)!={"kind","id","sha256"}:raise ValueError("malformed evidence reference")
                kind,ident,sha=ref["kind"],ref["id"],ref["sha256"]
                if not isinstance(kind,str) or not isinstance(ident,str) or not ident.strip() or ident!=ident.strip() or len(ident)>256 or not digest(sha):
                    raise ValueError("invalid evidence identity or digest")
                key=kind+":"+ident
                if key in seen:raise ValueError("duplicate evidence reference")
                seen.add(key)
                if kind=="external_receipt":
                    # Record only unresolved content addresses; do not read
                    # arbitrary paths/URLs or equate a claimed digest with bytes.
                    if ident in external and external[ident]!=sha:raise ValueError("conflicting receipt digests")
                    external[ident]=sha
                elif schema["context_references"].get(key,{}).get("sha256")!=sha:
                    raise ValueError("unknown or stale exact source context reference")
            return seen
        local={v["term"] for v in schema["checks"].values() if v["item_kind"]=="local_term"}
        statuses=[]
        for key,descriptor in schema["checks"].items():
            check=response["checks"][key]
            if not isinstance(check,dict) or set(check)!=set(schema["check_fields"]):
                return reject(key+": malformed result fields")
            status=check["status"];statuses.append(status)
            if status not in REVIEW_RESPONSE_CHECK_STATUSES or not explanation(check["reason"]):
                return reject(key+": invalid check status or reason")
            if status=="NOT_APPLICABLE" and not descriptor["allow_not_applicable"]:
                return reject(key+": supplied material term or proof cannot be declared non-applicable")
            if status=="SUPPORTED" and descriptor["item_kind"]=="local_term" and not descriptor["allow_supported"]:
                return reject(key+": local value or obligation is not represented by the current plan; "
                              "prove non-applicability if allowed, or amend the proposal and recompute before support")
            positive=refs(check["support_evidence"]);negative=refs(check["counterevidence"])
            if positive&negative:return reject(key+": same evidence presented as both support and counterevidence")
            # Address aliases do not make the same exact external bytes two
            # independent evidentiary objects for this check. Preserve
            # cross-check mixed roles and distinct contrary documents.
            support_digests={r["sha256"] for r in check["support_evidence"] if r["kind"]=="external_receipt"}
            contrary_digests={r["sha256"] for r in check["counterevidence"] if r["kind"]=="external_receipt"}
            if support_digests&contrary_digests:
                return reject(key+": same external receipt content presented in opposing roles through address aliases")
            resolved=status in ("SUPPORTED","NOT_APPLICABLE")
            if resolved:
                if not any(ref.startswith("external_receipt:") for ref in positive):
                    return reject(key+": resolved check needs external receipt; context is not local proof")
                required={"packet_finding:"+i for i in descriptor["candidate_finding_ids"]}
                if required and not descriptor.get("coherence_check") and not required&positive:
                    return reject(key+": source mapping lacks its own current candidate finding")
                if descriptor.get("require_all_candidate_findings_addressed") and not required<=positive|negative:
                    return reject(key+": every bound candidate finding must be addressed")
                if check["decisive_next_check"] is not None:
                    return reject(key+": resolved check cannot have an unresolved decisive question")
                if negative and not explanation(check["counterevidence_resolution"]):
                    return reject(key+": counterevidence is not addressed")
                if not negative and check["counterevidence_resolution"] is not None:
                    return reject(key+": counterevidence resolution has no cited counterevidence")
            else:
                if not explanation(check["decisive_next_check"]) or check["counterevidence_resolution"] is not None:
                    return reject(key+": unresolved or contradicted check must name the decisive question")
                if status=="CONTRADICTED" and not negative:
                    return reject(key+": contradiction needs a cited contrary reference")
            if status=="SUPPORTED" and descriptor.get("cohort_term_names"):
                # A pile of individually plausible rate assertions is not a
                # joint cohort review. Require exact receipt addresses from
                # each of the local checks in the independent proof claim.
                # Byte retrieval and actual cohort reconciliation are still
                # required by the authenticated authority.
                cohort_refs={(r["id"],r["sha256"]) for r in check["support_evidence"] if r["kind"]=="external_receipt"}
                for term in descriptor["cohort_term_names"]:
                    local_check=response["checks"]["local:"+term]
                    term_refs={(r["id"],r["sha256"]) for r in local_check["support_evidence"] if r["kind"]=="external_receipt"}
                    if local_check["status"]!="SUPPORTED" or not cohort_refs&term_refs:
                        return reject(key+": joint acquisition proof lacks exact supported local receipt for "+term)
            mapping=check["mapped_local_terms"]
            if not isinstance(mapping,list) or any(not isinstance(x,str) or x not in local for x in mapping) or len(mapping)!=len(set(mapping)):
                return reject(key+": invalid local term mapping")
            if descriptor["item_kind"] not in ("source_term","source_startup") and mapping:
                return reject(key+": mapping belongs only to source-term or source-startup translation")
            if descriptor["item_kind"] in ("source_term","source_startup"):
                allowed=descriptor.get("allowed_local_terms")
                if (allowed is not None and not set(mapping)<=set(allowed)
                        or set(mapping)&set(descriptor.get("forbidden_local_terms",[]))):
                    return reject(key+": source component maps outside its local financial role")
                if status=="SUPPORTED" and (not mapping or any(response["checks"].get("local:"+m,{}).get("status")!="SUPPORTED" for m in mapping)):
                    return reject(key+": supported source term requires modeled, supported local mapping")
                if status=="NOT_APPLICABLE" and mapping:
                    return reject(key+": non-applicable source term cannot also assert local equivalence")
                if descriptor["item_kind"]=="source_startup" and status=="SUPPORTED":
                    # The claimed startup-to-expense translation must cite
                    # the exact same claimed receipt as each mapped local
                    # term, not an unrelated reference or aggregate total.
                    startup_refs={tuple((r["id"],r["sha256"])) for r in check["support_evidence"] if r["kind"]=="external_receipt"}
                    for m in mapping:
                        local_refs={tuple((r["id"],r["sha256"])) for r in response["checks"]["local:"+m]["support_evidence"] if r["kind"]=="external_receipt"}
                        if not startup_refs&local_refs:
                            return reject(key+": startup mapping lacks shared exact local receipt identity")
        try:allocation_validation=validate_cash_allocations(schema,response)
        except (ValueError,TypeError,KeyError,InvalidOperation,OverflowError) as exc:
            return reject("cash allocation reconciliation failed: "+str(exc))
        all_resolved=all(s in ("SUPPORTED","NOT_APPLICABLE") for s in statuses)
        if (response["decision"]=="PASS")!=all_resolved or response["decision"]=="REJECT" and "CONTRADICTED" not in statuses:
            return reject("decision conflicts with named check outcomes")
        return dict(denied,valid_response=True,admission_status="UNVERIFIED_RESPONSE_SHAPE_ONLY",claimed_decision=response["decision"],
                    response_fingerprint=fingerprint(response),request_fingerprint=request["fingerprint"],
                    cash_allocation_validation=allocation_validation,
                    **({"fit_admission_prerequisites":preconditions} if preconditions is not None else {}),
                    unresolved_external_receipts=[{"id":i,"sha256":s} for i,s in sorted(external.items())],
                    authority="RESPONSE_SHAPE_AND_CURRENT_CONTEXT_ONLY; AUTHENTICATED_AUTHORITY_AND_RECEIPT_RESOLUTION_REQUIRED")
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError,InvalidOperation):
        return reject("invalid request, check or evidence reference")


def numeric_reconciliation(packet,terms,*,batch=False,recurring=False):
    """Same source/local arithmetic in generation and response validation."""
    numeric=({'status':'TRANSLATION_REQUIRED','authority':'BATCH_SCOPE_REQUIRES_SEPARATE_TRANSLATION',
                  'reason':'Single-unit source arithmetic is not equivalent to a shared batch or refund and payout contract.'}
                 if batch else {'status':'TRANSLATION_REQUIRED','authority':'COHORT_SCOPE_REQUIRES_SEPARATE_TRANSLATION',
                                 'reason':'One paid service unit is not evidence of a recurring buyer cohort, renewal terms, full dated service obligations or repeat paid demand.'}
                 if recurring else reconcile(packet,terms))
    if (batch or recurring) and terms.get("local_scope"):
        numeric.update(declared_source_currency=declared_source_currency(packet),
                       declared_local_currency=terms["local_scope"]["currency"],
                       currency_authority="DECLARATIONS ONLY; COMPLEX STRUCTURE REQUIRES EXACT SOURCE AND LOCAL TRANSLATION")
    return numeric


def work_at_risk_hold(audited):
    """Route the existing structural diagnostic, never translate it to sale economics.

    A candidate review authenticates only its packet. A local work-at-risk
    scenario has separate commitments and an intentionally incomplete model;
    even a positive conditional deadline metric must not generate a fit task.
    """
    envelope=audited['conditional_preproof_work_audit']
    dated=audited.get('conditional_dated_work_audit')
    d=dated or {}
    check_names=('before_cleared_threshold_cap_fits','no_proof_release_cap_fits',
                 'total_expense_cap_fits','cash_backing_fits','owner_time_fits')
    checks={k:d.get(k) for k in check_names}
    if d.get('peak_funding_check') is not None:
        checks['peak_funding_check.fits']=d['peak_funding_check']['fits']
    envelope_checks={k:envelope.get(k) for k in
                     ('preproof_cap_fits','total_cap_fits','cash_backing_fits','peak_funding_cap_fits')}
    checks.update({'preproof_envelope.'+k:v for k,v in envelope_checks.items()})
    failed=[k for k,v in checks.items() if v is False]
    unresolved=[k for k,v in checks.items() if v is None]
    metric=d.get('conditional_objective_check')
    breach=(bool(failed) or d.get('status')=='HOLD_DATED_LIMIT_OR_CONTRACT_BREACH'
            or envelope['status'] in ('HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH',
               'HOLD_PEAK_FUNDING_EXCEEDS_LIMIT','HOLD_PROOF_THRESHOLD_EXCEEDS_INTAKE_BOUND'))
    if breach:
        status='HOLD_LOCAL_WORK_AT_RISK_LIMIT_OR_CONTRACT_BREACH'
        action='Revise or stop this declared local path at its exact budget, cash, capacity or contract breach; no plan review dispatch.'
    elif audited.get('unmodeled_proposal_terms'):
        status='HOLD_LOCAL_WORK_AT_RISK_DECLARATIONS_OR_MODEL'
        action=('Reconcile additional declared terms ('+', '.join(sorted(audited['unmodeled_proposal_terms']))+
                ') into nonduplicated, bounded dated economics and capacity, or establish they have no effect. '
                'Retain modeled-subset arithmetic; no combined target comparison or plan review dispatch.')
    elif metric is not None and metric['target_met_on_declared_path'] is False:
        status='HOLD_LOCAL_WORK_AT_RISK_DECLARED_PATH_MISSES_GOAL'
        action='This declared path misses the objective; revise the dated economics or stop it, without rejecting the candidate on this arithmetic alone; no plan review dispatch.'
    elif metric is not None and metric['target_met_on_declared_path'] is None:
        status='HOLD_LOCAL_WORK_AT_RISK_DECLARATIONS_OR_MODEL'
        action='Declare whether the financial target is collected_cash or net_cash; retain cash and obligation diagnostics without comparing an inferred metric. No plan review dispatch.'
    elif (metric is not None and d['at_objective_deadline']['cleared_distinct_unrefunded_payers']
            < d['proof_threshold_basis']['minimum_distinct_payers']
            <= d['final']['cleared_distinct_unrefunded_payers']):
        status='HOLD_LOCAL_WORK_AT_RISK_DECLARATIONS_OR_MODEL'
        action='The modeled qualifying cleared-payer threshold is missing at the objective deadline; late reconciliation or replacement cannot backfill that proof. Retain outstanding obligations, revise the bounded plan or stop. No plan review dispatch.'
    elif d.get('postdeadline_owner_capacity',{}).get('status')=='UNRESOLVED_OUTSIDE_DECLARED_WINDOW':
        status='HOLD_LOCAL_WORK_AT_RISK_DECLARATIONS_OR_MODEL'
        action='Establish actual post-deadline owner capacity for the retained dated work and reconciliation obligations, or revise the path without dropping those obligations. No plan review dispatch.'
    else:
        status='HOLD_LOCAL_WORK_AT_RISK_DECLARATIONS_OR_MODEL'
        action='Resolve missing bounded declarations, local transaction evidence and complete joint work-at-risk model; no plan review dispatch on conditional arithmetic.'
    return {**({k:d[k] for k in ('postdeadline_owner_capacity','physical_owner_day_violations') if k in d}),
            'status':status,'authority':'DECLARED_LOCAL_DIAGNOSTIC_ONLY_NOT_PACKET_REJECTION_OR_FIT',
            'preproof_envelope_status':envelope['status'],'preproof_envelope_sha256':fingerprint(envelope),
            'dated_status':d.get('status'),'dated_audit_sha256':None if dated is None else fingerprint(dated),
            'conditional_operating_plan_sha256':fingerprint(audited['conditional_operating_plan']) if 'conditional_operating_plan' in audited else None,
            'conditional_objective_check':metric,'failed_limit_checks':failed,'unresolved_limit_checks':unresolved,
            'unresolved_envelope_inputs':envelope['unresolved'],'missing_dated_basis':d.get('missing',[]),
            'declared_preproof_term_violations':d.get('declared_preproof_term_violations',[]),
            'unassessed_proposal_fields':audited['unassessed_proposal_fields'],
            'missing_whole_plan_proofs':['actual matched local terms','source-bound economics and complete operational model',
                                        'measured paid demand and fulfillment capacity','independent whole-plan review and separate authorization'],
            'next_action':action,'evidence_verified':False,'independent_lineage_verified':False,'execution_authorized':False}


def work_evidence_contract(goal,packet,proposal,audited,ledger_sha256,retained_context,claims):
    """Exact evidence-recovery address for held work, not a fit request.

    Reuse admitted source/context and proposal identity mechanisms. A work
    commitment, failed attempt, capture and bank payout are different units;
    do not flatten the dated ledger into scalar price/cost/fee allocation.
    """
    envelope=audited["conditional_preproof_work_audit"]
    dated=audited.get("conditional_dated_work_audit") or {}
    worksheet=audited["conditional_operating_plan"]
    terms={"preproof_work_contract."+k:v for k,v in envelope["contract"].items()}
    # If the dated basis was unbounded/incomplete, raw events were not
    # audited; retain them in the proposal fingerprint but not as modeled
    # reference targets. Never turn an unmodeled scalar into a valid target.
    terms.update({"dated_work_contract."+k:v for k,v in dated.get("contract",{}).items()})
    if "standing_cost_contract" in envelope:
        terms["standing_cost_contract"]=envelope["standing_cost_contract"]
    if "local_scope" in proposal:
        terms["local_scope"]=proposal["local_scope"]
    refs=local_reference_binding(proposal)
    links,errors=local_evidence_links(proposal["gb2_binding"],proposal,terms,retained_context,claims,
                                    translation=True,objective_scope=goal.get("objective_scope"))
    retained={}
    for rows in links.values():
        for row in rows:
            cid=row["source_id"]
            try:retained_context_quote(cid,retained_context[cid])
            except (KeyError,ValueError,TypeError,AttributeError):
                errors.append(cid+": retained excerpt bytes or context invalid")
                continue
            retained[cid]=retained_context[cid]
    # Keep references and errors even on a mixed invalid set, with the entire
    # route held. No verified local numbers or executable cash allocations.
    status=("INVALID_LOCAL_TERM_REFERENCES" if errors else
            "RETAINED_CONTEXT_ONLY" if links else "NO_REFERENCES_SUBMITTED")
    result={"protocol":"gb1_held_work_at_risk_evidence_v1","candidate":packet["candidate"],
            "candidate_packet_fingerprint":packet["fingerprint"],"ledger_sha256":ledger_sha256,
            "objective":goal,"declared_local_scope":proposal.get("local_scope"),
            "objective_proposal_fingerprint":bound_proposal_fingerprint(goal,ledger_proposals([proposal])[0],packet,refs),
            "preproof_envelope_sha256":fingerprint(envelope),
            "dated_audit_sha256":fingerprint(dated) if dated else None,
            "conditional_operating_plan_sha256":fingerprint(worksheet),
            "source_term_manifest":source_term_manifest(packet["model"],packet["computed"],packet["findings"]),
            "local_modeled_terms":terms,"local_reference_binding":refs,"local_evidence_links":links,
            "local_reference_errors":errors,"retained_source_context":retained,"reference_status":status,
            "unmodeled_proposal_terms":audited.get("unmodeled_proposal_terms",{}),
            "evidence_requirements":audited["plan_defensibility"]["required_receipts"],
            "cash_allocation_status":"WORK_EVENT_RECEIPT_SEMANTICS_UNPROVEN; NO SCALAR EQUIVALENCE",
            "authority":"HELD RECOVERY CONTEXT ONLY; NO REVIEW REQUEST, RECEIPT SEMANTICS, COMMERCIAL APPROVAL OR AUTHORIZATION",
            "evidence_verified":False,"independent_lineage_verified":False,"execution_authorized":False}
    from work_event_receipts import requirements, reconcile as reconcile_event_receipt_claims
    event_contract=requirements(goal,proposal,audited,{k:result[k] for k in
        ("candidate_packet_fingerprint","ledger_sha256","objective_proposal_fingerprint",
         "dated_audit_sha256","conditional_operating_plan_sha256")},retained_context)
    result["work_event_receipt_contract"]=event_contract
    b=proposal["gb2_binding"]
    result["work_event_receipt_claim_audit"]=reconcile_event_receipt_claims(
        event_contract,b.get("work_event_receipt_claims"),provided="work_event_receipt_claims" in b)
    result["fingerprint"]=fingerprint(result)
    return result


def payer_route_evidence_contract(goal,packet,proposal,audited,ledger_sha256,retained_context,claims):
    """Held projection of the existing source/cash allocation contract.

    Bind the candidate, objective, scope, retained sources and monetary terms
    without dispatching a review. Actual contract and settled transaction
    lines must still be recovered, interpreted and authenticated.
    """
    terms=audited_translation_terms(audited)
    manifest=source_term_manifest(packet["model"],packet["computed"],packet["findings"])
    links,errors=local_evidence_links(proposal["gb2_binding"],proposal,terms,retained_context,claims,
                                    translation=True,objective_scope=goal.get("objective_scope"))
    request={"protocol":TRANSLATION_REVIEW_PROTOCOL,"local_plan_audit":audited,
             "candidate_packet":packet,"objective":goal,"source_term_manifest":manifest}
    route=audited["conditional_payer_route_audit"]["contract"]["route"]
    allocation=cash_allocation_contract(request)
    requirements={
        "payer_roles":"Actual legal buyer, coordinator, supplier and beneficiary identities, exact offer/unit/location/date and service obligation; no regulator or vendor price inferred as own fee.",
        "earned_fee":"Separate accepted own-fee contract, invoice/cleared payment and acceptance receipt; quote or vendor fee alone cannot prove earnings.",
        "vendor_payment":"Separate vendor agreement, due obligation and original dated payment by the declared payer; direct buyer/vendor money is not operator cost or revenue.",
        "delivery_acceptance":"Exact completed service and customer acceptance on the same eligible transaction and actual dates; no paid/successful delivery inferred from booking.",
        "other_costs":"Disjoint operator unit, setup, contact, fees, standing and any collection costs including failed contacts, refund/obligations and timing; no duplicated vendor amount.",
        "receipt_integrity":"Use existing canonical disjoint physical receipt lines and exact byte digests; separate amounts, parties, dates and monetary postings; independent original retrieval and semantic adjudication still required."}
    if "payer_adverse_contract" in terms:
        requirements["adverse_obligations"]="Independent original supplier rejection/remedy, own-fee full-refund and processor obligations, disjoint amounts and actual due dates; each observed adverse transaction separately reconciled, no presumed recovery or proof. Do not require mutually exclusive adverse receipts on a successful unit."
    if "owner_labor_contract" in terms:
        requirements["owner_work"]="Independently authenticate exact net dated owner availability, all disjoint fixed/contact/booking/vendor/accepted fee work and clear-or-miss principal workload. When adverse liability is declared, verify separate rejection assessment/remedy and refund work, actual due windows and mixed outcome capacity; reconcile all incurred obligations on stop, including further recovery or disputes."
    if route=="COORDINATOR_ADVANCES_REIMBURSED":
        requirements["principal_recovery"]="Authorized actual advance and independent dated repayment/clearance tied to that advance; not an earned fee, no assumed recovery on nonpayment or cap recycling."
    result={"protocol":"gb1_held_payer_route_evidence_v1","candidate":packet["candidate"],
            "candidate_packet_fingerprint":packet["fingerprint"],"ledger_sha256":ledger_sha256,
            "objective_proposal_fingerprint":bound_proposal_fingerprint(goal,ledger_proposals([proposal])[0],packet,local_reference_binding(proposal)),
            "local_audit_sha256":fingerprint(audited["conditional_payer_route_audit"]),
            "source_term_manifest":manifest,"local_reference_binding":local_reference_binding(proposal),
            "local_evidence_links":links,"local_reference_errors":errors,
            "reference_status":"INVALID_LOCAL_TERM_REFERENCES" if errors else "RETAINED_CONTEXT_ONLY",
            "cash_allocation_contract":allocation,"evidence_requirements":requirements,
            "authority":"HELD LOCAL EVIDENCE REQUIREMENTS ONLY; NO REVIEW REQUEST, RECEIPT SEMANTICS OR COMMERCIAL AUTHORIZATION",
            "evidence_verified":False,"independent_lineage_verified":False,"execution_authorized":False}
    result["fingerprint"]=fingerprint(result)
    return result


def retained_dossier_address(name, reference, dossiers):
    """Disambiguate exact historical bytes from challenge and packet addresses.

    The caller is already on the non-current-packet path. This is a
    read-only diagnosis within the named candidate's retained ledger history,
    not a recomputed verdict, proof of a packet or a new research decision.
    In particular challenge fingerprints can recur across different verdicts.
    """
    out={'address':reference,'authority':'RETAINED_REFERENCE_CONTEXT_ONLY_NOT_A_CURRENT_PACKET',
         'candidate_packet_authenticated':False,'execution_authorized':False,
         'matched_dossier':None}
    try:
        if not isinstance(dossiers,list) or any(not isinstance(d,dict) for d in dossiers):
            raise ValueError('Invalid retained dossier list')
        refs=[(i,d,fingerprint(d)) for i,d in enumerate(dossiers)]
        exact=[(i,d,digest) for i,d,digest in refs if digest==reference]
        challenge=[d for d in dossiers if d.get('challenge_fingerprint')==reference]
        out['matching_dossier_rows']=len(exact)
        out['matching_challenge_rows']=len(challenge)
        if len(exact)>1 or (exact and challenge):
            return dict(out,status='AMBIGUOUS_RETAINED_DOSSIER_ADDRESS')
        if not exact:
            return dict(out,status='RETAINED_CHALLENGE_DIGEST_ONLY' if challenge else
                        'UNRESOLVED_NONCURRENT_PACKET_OR_DOSSIER_ADDRESS')
        i,d,digest=exact[0]
        embedded=d.get('candidate')
        # Some legacy ledgers omit this nested identity. Never resolve an
        # explicitly contradictory one, even at an exact byte address.
        if embedded is not None and (embedded.get('name') if isinstance(embedded,dict) else embedded)!=name:
            return dict(out,status='RETAINED_DOSSIER_SCOPE_CONFLICT')
        latest=dossiers[-1]
        return dict(out,status='EXACT_RETAINED_DOSSIER_DIGEST_NOT_PACKET',
                    matched_dossier={'dossier_sha256':digest,'ledger_position':i,
                        'recorded_version':d.get('version'),'recorded_verdict':d.get('verdict'),
                        'recorded_reason':d.get('reason'),'recorded_finished_at':d.get('finished_at'),
                        'is_latest_record':i==len(dossiers)-1,
                        'recorded_label_differs_from_latest':d.get('verdict')!=latest.get('verdict')})
    except (ValueError,TypeError,AttributeError,OverflowError,RecursionError,UnicodeError):
        return dict(out,status='RETAINED_REFERENCE_CONTEXT_UNAVAILABLE')


def current_candidate_hold(binding, state, by_name, ledger_sha256):
    """Explain an explicit non-current binding without creating a review packet.
 
    Recorded dossier statements are historical research context, not validated
    economics, a current decision or substitutes for G1's recomputation gate.
    """
    name=binding['candidate']
    out={'candidate':name,'referenced_packet_fingerprint':binding['packet_fingerprint'],
         'ledger_sha256':ledger_sha256,'authority':'RECORDED_RESEARCH_CONTEXT_ONLY',
         'candidate_qualification_authenticated':False,'execution_authorized':False}
    book=state.get('investigations',{})
    # Diagnose the supplied address separately from the latest recorded
    # dossier. The current packet and existing G1 recheck policy still own
    # the next action, even when the old reference cannot be resolved.
    dossiers=book.get('dossiers',{}).get(name,[])
    if name in book.get('candidates',{}) and dossiers:
        out['recorded_reference']=retained_dossier_address(name,binding['packet_fingerprint'],dossiers)
    packet=by_name.get(name)
    if packet is not None:
        return dict(out,status='STALE_PACKET_REFERENCE',current_packet_fingerprint=packet['fingerprint'],
                    next_action='Authenticate review of the current packet and rebuild the binding; do not reuse old approval or terms.')
    if name not in book.get('candidates',{}):
        return dict(out,status='CANDIDATE_NOT_IN_LEDGER',
                    next_action='Identify the exact retained candidate before requesting construction.')
    if not dossiers:
        return dict(out,status='CURRENT_CANDIDATE_NOT_INVESTIGATED',
                    next_action='Await G1 investigation and current review-ready evidence for this candidate.')
    d=dossiers[-1]
    model=d.get('model') or {}
    # G1 already distinguishes incompatible/old evidence and invalidated
    # historic rejections. Preserve its actual recheck reason on this
    # explicit held address; do not reimplement its qualification, research
    # priority, or dispatch policy. The historical label remains untouched.
    import investigation as inv
    context={'authority':'G1_EXISTING_RECHECK_CONTEXT_ONLY_NOT_QUALIFICATION_OR_DISPATCH',
             'candidate_qualification_authenticated':False,'execution_authorized':False}
    try:
        candidate=book['candidates'][name]
        compatible=inv.compatible_dossiers(candidate,dossiers)
        current=inv.current(compatible)
        reopen=inv.reopen_reason(candidate,compatible,book.get('standing'))
        latest=compatible[-1] if compatible else None
        context.update(compatible_dossier_sha256=fingerprint(latest) if latest else None,
                       current_compatible_dossier_count=len(current),reopen_reason=reopen)
        if reopen:
            status='G1_HISTORICAL_REJECTION_RECHECK_REQUIRED'
            action='Give the exact recorded rejection and existing integrity-recheck reason to G1; do not treat the historical rejection as a current commercial verdict or reopen research yourself. Await a revised review-ready packet.'
        elif not compatible or not current or latest is not d:
            status='G1_HISTORICAL_PROFILE_OR_VERSION_RECHECK_REQUIRED'
            action='Give G1 the incompatible or historical dossier and retained findings; the existing G1 policy must reconcile the applicable transaction profile/version before any construction.'
        elif latest.get('verdict')=='ABANDONED':
            status='G1_RECORDED_ABANDONMENT_NO_KNOWN_REOPEN'
            action='Stop this current proposal path; preserve the recorded rejection. G1 may reopen on new evidence or an integrity correction, not on an assumed margin. No independent market rejection is inferred.'
        elif latest.get('verdict')=='PARKED':
            status='G1_RECORDED_PARKED'
            action='Keep this path parked; give the exact recorded gap to G1 for its bounded decision on new decisive evidence. Do not equate missing source results with lack of demand or repeat the original investigation.'
        else:
            status='G1_CURRENT_DOSSIER_UNQUALIFIED'
            action='Refer the exact current G1 dossier and recorded gaps to its owner; await a newly recomputed review-ready packet. Do not construct from these statements.'
        context['status']=status
    except (ValueError,TypeError,KeyError,AttributeError,InvalidOperation,OverflowError,RecursionError,SyntaxError):
        context.update(status='G1_RECHECK_CONTEXT_UNAVAILABLE',compatible_dossier_sha256=None,
                       current_compatible_dossier_count=None,reopen_reason=None)
        action='Hold this path and refer invalid or incomplete recheck context to G1; do not infer current viability or rejection.'
    # Preserve recorded statements verbatim, not inferred or newly vetted
    # numbers. A historical READY label never overrides review_packets().
    return dict(out,status='CURRENT_DOSSIER_NOT_REVIEW_READY',
                latest_dossier_sha256=fingerprint(d),recorded_dossier_version=d.get('version'),
                recorded_verdict=d.get('verdict'),recorded_reason=d.get('reason'),
                recorded_decisive_gap=model.get('decisive_gap') if isinstance(model,dict) else None,
                recorded_strongest_objection=model.get('strongest_objection') if isinstance(model,dict) else None,
                g1_recheck_context=context,next_action=action)


def binding_audit(goal, proposal, audited, by_name, ledger_sha256=None, *, retained_context=None, claims=None, objective_blocked=False):
    out={'status':'NO_PACKET_BINDING','independently_verified':False,'objective_fit_verified':False,
         'economic_input_verified':False,'execution_authorized':False}
    if not isinstance(proposal,dict) or 'gb2_binding' not in proposal:
        return out
    b=proposal['gb2_binding']
    if not isinstance(b,dict) or set(b)-BINDING_KEYS or any(not isinstance(b.get(k),str) or not b[k].strip() for k in ('candidate','packet_fingerprint','transaction_unit')):
        return dict(out,status='INVALID_BINDING')
    packet=by_name.get(b['candidate'])
    if not packet or packet['fingerprint']!=b['packet_fingerprint']:
        return dict(out,status='PACKET_NOT_CURRENT')
    out.update(candidate=packet['candidate'],packet_fingerprint=packet['fingerprint'])
    if objective_blocked:
        # Address only: invalid/missing objective terms cannot be used to
        # evaluate local transaction scope, economics or dispatch a review.
        return dict(out,status='CURRENT_PACKET_ADDRESS_ONLY_OBJECTIVE_BLOCKED')
    scope_errors=[p for p,f in FRAME_FIELDS.items() if not normalized(proposal.get(p)) or normalized(proposal.get(p))!=normalized(packet['frame'].get(f))]
    if not normalized(packet['model'].get('unit')) or normalized(b['transaction_unit'])!=normalized(packet['model']['unit']):
        scope_errors.append('transaction_unit')
    if scope_errors:
        return dict(out,status='SCOPE_MISMATCH',mismatched_fields=scope_errors)
    retrieval_errors=packet_retrieval_errors(goal,packet)
    if retrieval_errors:
        return dict(out,status='PACKET_RETRIEVAL_SCOPE_INVALID',packet_retrieval_errors=retrieval_errors,
                    next_action='Reconcile the exact packet retrieval dates and objective as-of date; preserve all findings, no local review dispatch.')
    if 'work_event_receipt_claims' in b and audited['verdict']!='PREPROOF_WORK_DIAGNOSTIC_ONLY':
        return dict(out,status='INVALID_WORK_EVENT_RECEIPT_BINDING')
    if audited['verdict']=='PREPROOF_WORK_DIAGNOSTIC_ONLY':
        hold=work_at_risk_hold(audited)
        try:
            evidence_contract=work_evidence_contract(goal,packet,proposal,audited,ledger_sha256,retained_context or {},claims or {})
        except (ValueError,KeyError,TypeError,AttributeError,InvalidOperation,OverflowError):
            evidence_contract={"status":"INVALID_WORK_EVIDENCE_CONTRACT","reference_status":"INVALID_LOCAL_TERM_REFERENCES",
                "local_reference_errors":["Unable to bind exact canonical work evidence declarations."],
                "evidence_verified":False,"independent_lineage_verified":False,"execution_authorized":False}
        hold["work_evidence_contract"]=evidence_contract
        return dict(out,status='LOCAL_WORK_AT_RISK_DIAGNOSTIC_ONLY',work_at_risk_hold=hold,
                    scope_authority='EXACT_LABEL_LINK_ONLY; scenario terms NOT mapped to dossier',
                    missing=['authenticated independent candidate review',*hold['missing_whole_plan_proofs']])
    if audited['verdict']=='PAYER_ROUTE_CONDITIONAL_AUDIT_NOT_FIT_VERIFIED':
        route=audited['conditional_payer_route_audit']
        try:
            evidence_contract=payer_route_evidence_contract(goal,packet,proposal,audited,ledger_sha256,retained_context or {},claims or {})
        except (ValueError,KeyError,TypeError,AttributeError,InvalidOperation,OverflowError):
            evidence_contract={"status":"INVALID_PAYER_EVIDENCE_CONTRACT","reference_status":"INVALID_LOCAL_TERM_REFERENCES",
                "local_reference_errors":["Unable to bind exact canonical payer evidence declarations."],
                "evidence_verified":False,"independent_lineage_verified":False,"execution_authorized":False}
        hold={'status':route['status'],'authority':route['authority'],'audit_sha256':fingerprint(route),
              'payer_route_evidence_contract':evidence_contract,
              'missing_whole_plan_proofs':route['missing_whole_plan_proofs'],
              'next_action':'Resolve the exact payer, separate own fee and vendor obligation, bounded joint cash/operating model and local evidence; revise or stop on a declared limit or goal miss. No plan review dispatch.',
              'evidence_verified':False,'independent_lineage_verified':False,'execution_authorized':False}
        return dict(out,status='LOCAL_PAYER_ROUTE_DIAGNOSTIC_ONLY',payer_route_hold=hold,
                    scope_authority='EXACT_LABEL_LINK_ONLY; separate vendor and coordinator economics NOT mapped to dossier',
                    missing=['authenticated independent candidate review',*hold['missing_whole_plan_proofs']])
    batch='conditional_batch_audit' in audited
    recurring='conditional_recurring_audit' in audited
    terms=audited_translation_terms(audited)
    if not terms:
        return dict(out,status='PROPOSAL_NOT_AUDITABLE')
    retained_context=retained_context or {}
    try:
        numeric=numeric_reconciliation(packet,terms,batch=batch,recurring=recurring)
    except (ValueError,KeyError,TypeError,AttributeError,InvalidOperation):
        return dict(out,status='TRANSLATION_REQUIRED')
    links,errors=local_evidence_links(b,proposal,terms,retained_context,claims or {},translation=numeric['status']!='EXACT_ARITHMETIC_MATCH_ONLY',objective_scope=goal.get('objective_scope'))
    if errors:
        return dict(out,status='LOCAL_TERM_REFERENCE_INVALID',local_reference_errors=errors)
    out['local_evidence_links']=links
    try:
        # Case-normalized labels alone are only a conservative link guard, not proof of commercial identity.
        out['objective_proposal_fingerprint']=bound_proposal_fingerprint(
            goal,ledger_proposals([proposal])[0],packet,local_reference_binding(proposal))
        out['numeric_reconciliation']=numeric
    except (ValueError,KeyError,TypeError,AttributeError,InvalidOperation):
        return dict(out,status='TRANSLATION_REQUIRED')
    if 'review_response' in b:
        out['review_response']=qualification.validate_review_response(packet,b['review_response'])
    out.update(status='BATCH_TRANSLATION_REQUIRED' if batch else 'RECURRING_TRANSLATION_REQUIRED' if recurring else 'CURRENT_PACKET_REVIEW_REQUIRED',
               scope_authority='EXACT_LABEL_LINK_ONLY; currency, geography, dates, payer, provider and local fulfillment require independent validation',
               missing=['authenticated independent candidate review','offer-specific source-bound numeric mapping and cost timing',
                        'objective-specific independent fit and counterevidence review','real validation stop/go and owner authorization'])
    if numeric['status'] in ('TRANSLATION_REQUIRED','DIFFERS_FROM_DOSSIER') and ledger_sha256:
        out['source_to_local_translation_request']=source_to_local_translation_request(
            goal,packet,proposal,audited,out,ledger_sha256,retained_context,terms)
    # Do not ask an independent reviewer to approve known inconsistent or
    # infeasible arithmetic. This is preparation only, not queue dispatch.
    if (out['numeric_reconciliation']['status']=='EXACT_ARITHMETIC_MATCH_ONLY'
            and audited['verdict']=='CONDITIONAL_ARITHMETIC_PASS' and ledger_sha256):
        out['objective_fit_review_request']=objective_fit_request(goal,packet,proposal,audited,out,ledger_sha256,retained_context)
    return out


def protected_review_timestamp(identity):
    """Validate the protected adapter's metadata without creating authority.
    Legacy adapters may omit the original-body digest; a present malformed
    digest is not equivalent to a missing optional field.
    """
    if not isinstance(identity,dict):raise ValueError('invalid review identity')
    stamp=identity.get('created_at')
    if not isinstance(stamp,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z',stamp):
        raise ValueError('invalid review timestamp')
    if 'comment_body_sha256' in identity:
        digest=identity['comment_body_sha256']
        if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):
            raise ValueError('invalid original comment digest')
    return datetime.fromisoformat(stamp[:-1]+'+00:00')


def candidate_review_receipts(packets,requested_refs):
    """Use only G1's protected verifier, by exact CURRENT packet/comment.

    The caller may specify comment addresses, never receipt bodies or
    authority. The current G1 module/its protected environment are the
    sole authentication owner. No request means no network. No separate
    identity implementation or commercial fit/permission is created here.
    A supplied set is atomic for candidate qualification: a missing, invalid
    or misaddressed receipt might conceal a conflicting disposition. Preserve
    valid individual receipts, but do not activate a favorable subset.
    """
    if not requested_refs:return [],{}
    denied=lambda reason:([{'status':reason,'candidate_qualification_authenticated':False}],{})
    if not isinstance(requested_refs,list) or len(requested_refs)>64:return denied('INVALID_REVIEW_REFERENCE_SET')
    parsed=[];seen_packets=set();seen_comments=set()
    for ref in requested_refs:
        match=re.fullmatch(r'([0-9a-f]{64}):([1-9][0-9]{0,19})',ref) if isinstance(ref,str) else None
        if not match:return denied('INVALID_REVIEW_REFERENCE_SET')
        digest=match[1];ident=int(match[2])
        if digest in seen_packets or ident in seen_comments:return denied('DUPLICATE_OR_CONFLICTING_REVIEW_REFERENCE')
        seen_packets.add(digest);seen_comments.add(ident);parsed.append((digest,ident))
    by_digest={p['fingerprint']:p for p in packets}
    if len(by_digest)!=len(packets) or any(d not in by_digest for d,_ in parsed):
        return denied('REVIEW_PACKET_NOT_CURRENT')
    verifier=getattr(qualification,'verify_independent_review',None)
    records=[];qualified={}
    for digest,ident in parsed:
        packet=by_digest[digest]
        row={'candidate':packet['candidate'],'candidate_packet_fingerprint':digest,'comment_id':ident,
             'candidate_qualification_authenticated':False}
        if not callable(verifier):
            records.append(dict(row,status='PROTECTED_VERIFIER_UNAVAILABLE'));continue
        try:
            receipt=verifier(packet,ident,issue_number=2)
        except (ValueError,TypeError,KeyError,AttributeError,OSError,ImportError,RuntimeError,OverflowError):
            records.append(dict(row,status='PROTECTED_REVIEW_UNAVAILABLE_OR_NOT_AUTHENTICATED'));continue
        if not isinstance(receipt,dict) or receipt.get('valid_response') is not True:
            records.append(dict(row,status='PROTECTED_RESPONSE_NOT_VALID'));continue
        identity=receipt.get('review_identity')
        if (receipt.get('authority')!='AUTHENTICATED_PACKET_BOUND_INDEPENDENT_REVIEW'
            or receipt.get('fingerprint')!=digest or not isinstance(identity,dict)
            or type(identity.get('comment_id')) is not int or identity['comment_id']!=ident
            or type(identity.get('issue_number')) is not int or identity['issue_number']!=2
            or type(identity.get('reviewer_id')) is not int or identity['reviewer_id']<=0):
            records.append(dict(row,status='PROTECTED_RECEIPT_IDENTITY_OR_PACKET_MISMATCH'));continue
        try:protected_review_timestamp(identity)
        except (ValueError,TypeError,OverflowError):
            records.append(dict(row,status='PROTECTED_RECEIPT_IDENTITY_OR_PACKET_MISMATCH'));continue
        decision=receipt.get('decision')
        if decision not in ('PASS','NEEDS_EVIDENCE','REJECT') or receipt.get('independently_verified') is not (decision=='PASS'):
            records.append(dict(row,status='PROTECTED_RECEIPT_DECISION_INVALID'));continue
        # Preserve G1's exact outcome and identity. This qualifies only
        # the candidate under G1's gate; no local evidence or plan review.
        row.update(status='AUTHENTICATED_PACKET_REVIEW_'+decision,
                   candidate_qualification_authenticated=decision=='PASS',
                   g1_review_receipt=receipt)
        records.append(row)
        if decision=='PASS':qualified[digest]=row
    if any('g1_review_receipt' not in row for row in records):
        # A caller-supplied digest cannot certify which packet the comment
        # actually reviews. Until every supplied reference resolves, a valid
        # PASS may be contradicted by an unresolved/misaddressed comment.
        # Keep exact per-reference evidence and failures, but keep all rows
        # out of active dispositions and clear the downstream qualified map.
        for row in records:
            row['candidate_review_set_status']='HOLD_UNRESOLVED_PROTECTED_REVIEW_REFERENCE_SET'
            row['candidate_qualification_authenticated']=False
            if 'g1_review_receipt' in row:
                row['individual_authenticated_review_status']=row['status']
                row['status']='AUTHENTICATED_PACKET_REVIEW_HELD_INVALID_REFERENCE_SET'
        qualified={}
    return records,qualified



def protected_plan_review_request(request, candidate_receipt):
    """Bind the generated diagnostic request to the exact authenticated G1 result.

    Only attach's internally recovered candidate receipt is used here. Neither
    this wrapper nor a comment on it proves the external evidence or V5
    independent task/artifact lineage. Any candidate approval revision changes
    the wrapper digest, even if the underlying proposal is unchanged.
    """
    receipt=candidate_receipt['g1_review_receipt']
    identity=receipt['review_identity']
    fit=request['protocol']==FIT_REVIEW_PROTOCOL
    prerequisites=request['fit_admission_prerequisites'] if fit else None
    missing=prerequisites['missing_declared_inputs'] if fit else None
    complete=fit and prerequisites['declared_inputs_complete'] is True
    # Complete declarations do not make a staged threshold path eligible for
    # final fit review. The current whole-plan gate deliberately requires the
    # exact no-release path; classify the bounded pilot before dispatch.
    operating=request['review_dossier']['objective_plan_audit'].get('conditional_operating_plan',{}) if fit else {}
    staged=(complete and operating.get('status')=='HYPOTHETICAL_PROOF_RELEASE_REQUIRED'
            and operating.get('modeled_outcome',{}).get('no_proof_release_meets_target') is False)
    purpose=('DIAGNOSTIC_POST_PROOF_RECONSTRUCTION_REQUIRED' if staged else
             'WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY' if complete else
             'DIAGNOSTIC_INCOMPLETE_FIT_DECLARATIONS') if fit else 'SOURCE_TO_LOCAL_TRANSLATION_REVIEW_ONLY'
    envelope={
        'protocol':'gb1_protected_plan_review_request_v2',
        'review_purpose':purpose,
        'missing_declared_inputs':missing,
        'declared_inputs_complete_for_final_fit_check':complete and not staged,
        'candidate_review_comment_id':candidate_receipt['comment_id'],
        'candidate_review_receipt_sha256':fingerprint(candidate_receipt),
        'candidate_review_identity':identity,
        'current_request':request,
        'response_fields':['protocol','protected_request_fingerprint','plan_review_response'],
        'response_protocol':'gb1_protected_plan_review_response_v1',
        'authority':'EXACT_GENERATED_REQUEST_AND_G1_RECEIPT_BINDING_ONLY; EXTERNAL_RECEIPTS_AND_INDEPENDENT_LINEAGE_REQUIRED',
        'evidence_verified':False,'execution_authorized':False}
    envelope['fingerprint']=fingerprint(envelope)
    return envelope


def protected_plan_review_receipts(targets, requested_refs, candidate_records):
    """Re-use G1's read-only authority, never a proposal-supplied response.

    Retain a current identity-bound *claim*, not an independent plan decision.
    Validate every address before any plan-review read. An unresolved or
    misaddressed item can conceal a conflicting claim; preserve valid
    individual comments but never route a favorable/partial subset from the
    same submitted reference set. The canonical response digest is not a
    digest of the original comment bytes or a V5 artifact.
    """
    if not requested_refs:return []
    denied={'review_identity_authenticated':False,'independent_lineage_verified':False,
            'evidence_verified':False,'translation_verified':False,
            'objective_fit_verified':False,'execution_authorized':False}
    def reject(reason):return [dict(denied,status=reason)]
    if not isinstance(requested_refs,list) or len(requested_refs)>64:
        return reject('INVALID_PLAN_REVIEW_REFERENCE_SET')
    by_digest={t['fingerprint']:t for t in targets}
    if len(by_digest)!=len(targets):return reject('AMBIGUOUS_PLAN_REVIEW_TARGET')
    candidate_comments={r.get('comment_id') for r in candidate_records}
    seen_requests=set();seen_comments=set();parsed=[]
    for ref in requested_refs:
        match=re.fullmatch(r'([0-9a-f]{64}):([1-9][0-9]{0,19})',ref) if isinstance(ref,str) else None
        if not match:return reject('INVALID_PLAN_REVIEW_REFERENCE_SET')
        digest,ident=match[1],int(match[2])
        if digest in seen_requests or ident in seen_comments or ident in candidate_comments:
            return reject('DUPLICATE_OR_CANDIDATE_PLAN_REVIEW_REFERENCE')
        if digest not in by_digest:return reject('PROTECTED_PLAN_REQUEST_NOT_CURRENT_OR_CANDIDATE_NOT_QUALIFIED')
        seen_requests.add(digest);seen_comments.add(ident);parsed.append((digest,ident))
    try:
        from review_authority import authenticated_response
    except (ImportError,AttributeError):
        return reject('PROTECTED_REVIEW_AUTHORITY_UNAVAILABLE')
    # A local review must be strictly after the candidate approval.
    records=[]
    for digest,ident in parsed:
        target=by_digest[digest]
        row=dict(denied,protected_request_fingerprint=digest,comment_id=ident,
                 candidate_review_comment_id=target['candidate_review_comment_id'],
                 request_protocol=target['current_request']['protocol'])
        try:
            response,identity=authenticated_response(ident,issue_number=2)
            if (not isinstance(identity,dict) or type(identity.get('comment_id')) is not int or identity['comment_id']!=ident
                or type(identity.get('issue_number')) is not int or identity['issue_number']!=2
                or type(identity.get('reviewer_id')) is not int or identity['reviewer_id']<=0
                or protected_review_timestamp(identity)<=protected_review_timestamp(target['candidate_review_identity'])):
                raise ValueError('review identity or chronology mismatch')
        except (ValueError,TypeError,KeyError,AttributeError,OSError,ImportError,RuntimeError,OverflowError):
            records.append(dict(row,status='PROTECTED_PLAN_REVIEW_UNAVAILABLE_OR_NOT_AUTHENTICATED'));continue
        if (not isinstance(response,dict) or set(response)!=set(target['response_fields'])
            or response.get('protocol')!=target['response_protocol']
            or response.get('protected_request_fingerprint')!=digest):
            records.append(dict(row,status='PROTECTED_PLAN_RESPONSE_NOT_BOUND'));continue
        validation=validate_plan_review_response(target['current_request'],response['plan_review_response'])
        if validation.get('valid_response') is not True:
            records.append(dict(row,status='PROTECTED_PLAN_RESPONSE_NOT_VALID',validation=validation));continue
        records.append(dict(row,status='AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED',
            review_identity_authenticated=True,review_identity=identity,
            review_response=response,response_fingerprint=fingerprint(response),
            claimed_decision=validation['claimed_decision'],validation=validation,
            authority='COMMENT_IDENTITY_AND_CURRENT_REQUEST_BINDING_ONLY; EXACT_ORIGINAL_BYTES_EXTERNAL_RECEIPTS_AND_INDEPENDENT_LINEAGE_REQUIRE_SEPARATE_PROOF'))
    if any(row['status']!='AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED' for row in records):
        # Hold resolution for the submitted set, without changing the status
        # of the independent candidate reviews or discarding any exact valid
        # plan-comment identity, claim, validation or invalid-ref diagnostic.
        for row in records:
            row['plan_review_set_status']='HOLD_UNRESOLVED_PROTECTED_PLAN_REVIEW_REFERENCE_SET'
            if row['status']=='AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED':
                row['individual_authenticated_claim_status']=row['status']
                row['status']='AUTHENTICATED_COMMENT_CLAIM_HELD_INVALID_REFERENCE_SET'
    return records


def plan_review_resolution(target, receipt):
    """Route verified-identity claims to checks; never verify receipt semantics.

    Use the current generated request and the already validated nested
    response, not a caller-selected route or a scalar PASS. Group unresolved
    addresses by exact ID/digest while retaining every check and evidence role.
    A claimed contradiction is reason to hold/revise, not market truth.
    """
    response=receipt['review_response']['plan_review_response']
    descriptors=target['current_request']['review_response_schema']['checks']
    counts={status:0 for status in REVIEW_RESPONSE_CHECK_STATUSES}
    checks={};external={}
    for key,c in response['checks'].items():
        status=c['status'];counts[status]+=1
        checks[key]={'check_id':key,'descriptor':descriptors[key],'claimed_status':status,
                     'reason':c['reason'],'decisive_next_check':c['decisive_next_check'],
                     'support_evidence':c['support_evidence'],'counterevidence':c['counterevidence'],
                     'counterevidence_resolution':c['counterevidence_resolution'],
                     'mapped_local_terms':c['mapped_local_terms'],'cash_allocations':c['cash_allocations'],'verified':False}
        for role in ('support_evidence','counterevidence'):
            for ref in c[role]:
                if ref['kind']!='external_receipt':continue
                address=(ref['id'],ref['sha256'])
                row=external.setdefault(address,{'id':ref['id'],'sha256':ref['sha256'],
                    'verified':False,'check_roles':[]})
                row['check_roles'].append({'check_id':key,'role':role})
                for allocation in c['cash_allocations']:
                    if role=='support_evidence' and allocation['receipt']==ref:
                        first,last=receipt_line_span(allocation['line_locator'])
                        entry={'check_id':key,'claim':allocation,
                            'declared_physical_line_span':{'first':first,'last':last},
                            'receipt_byte_resolution_status':'PENDING_AUTHORIZED_ORIGINAL_BYTES_AND_LINEAGE'}
                        if descriptors[key]['item_kind']=='source_startup':
                            entry['allocation_role']='STARTUP_SOURCE_SUBALLOCATION_NOT_ADDITIONAL_COST'
                        row.setdefault('unverified_cash_allocations',[]).append(entry)
    decisive=sorted((c for c in checks.values() if c['claimed_status'] in ('CONTRADICTED','UNRESOLVED')),
                    key=lambda c:(c['claimed_status']!='CONTRADICTED',c['check_id']))
    if counts['CONTRADICTED']:
        status='HOLD_CONTRADICTION_REVISE_OR_STOP'
        action='Hold this plan; recover and independently challenge cited contrary receipts, revise or stop. Do not treat the claim as observed fact.'
    elif target['missing_declared_inputs']:
        status='HOLD_MISSING_DECLARED_PLAN_INPUTS'
        action='Complete the named objective scope, funding and bounded validation declarations as applicable; regenerate the exact request before final fit review. Retain claimed evidence as unverified context.'
    elif counts['UNRESOLVED']:
        status='HOLD_DECISIVE_EVIDENCE_REQUIRED'
        action='Resolve the named decisive checks and obtain exact independently validated evidence before a new review. Do not execute.'
    elif target['review_purpose']=='DIAGNOSTIC_POST_PROOF_RECONSTRUCTION_REQUIRED':
        status='HOLD_STAGED_PROOF_AND_RECONSTRUCTION'
        action='Recover and independently verify the bounded pilot evidence, exact original costs and cash/obligations. The target depends on separately authorized scale; reconstruct against observed outcomes and remaining resources before any final fit review. No proof release or execution.'
    else:
        status='HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF'
        action='Recover exact cited receipt bytes and verify each check scope, counterevidence, original task/result and independent lineage. Comment PASS is not fit or permission.'
    return {'status':status,'protected_request_fingerprint':target['fingerprint'],
            'review_purpose':target['review_purpose'],'missing_declared_inputs':target['missing_declared_inputs'],
            'declared_inputs_complete_for_final_fit_check':target['declared_inputs_complete_for_final_fit_check'],
            'candidate_packet_fingerprint':target['current_request']['candidate_packet_fingerprint'],
            'objective_proposal_fingerprint':target['current_request']['objective_proposal_fingerprint'],
            'ledger_sha256':target['current_request']['ledger_sha256'],
            'review_comment_id':receipt['comment_id'],'response_fingerprint':receipt['response_fingerprint'],
            'review_receipt_fingerprint':fingerprint(receipt),
            'claimed_decision':response['decision'],'claim_counts':counts,'checks':checks,
            'decisive_checks':decisive,'external_receipt_requirements':[external[k] for k in sorted(external)],
            'cheapest_real_world_test_claim':response['cheapest_real_world_test'],
            'next_action':action,'authority':'CURRENT_IDENTITY_BOUND_UNVERIFIED_CLAIM_ROUTING_ONLY',
            'evidence_verified':False,'independent_lineage_verified':False,'execution_authorized':False}



def bind_plan_review_receipt_bytes(target, receipt, resolution, recovered):
    """Bind already supplied original bytes to the exact current review route.

    No IO, no proposal intake, no authentication of the byte supplier. The
    protected transport must supply these independently; matching a hash is
    deliberately not proof of transaction identity, semantics or permission.
    Call with the freshly generated current target and retained protected
    comment receipt, not a cached request chosen by the byte supplier.
    """
    denied={'evidence_verified':False,'receipt_authenticated':False,
            'semantic_scope_verified':False,'independent_lineage_verified':False,
            'objective_fit_verified':False,'translation_verified':False,
            'execution_authorized':False,
            'authority':'EXACT_BYTE_INTEGRITY_ONLY; ORIGINAL_TRANSPORT_AND_INDEPENDENT_SEMANTIC_REVIEW_UNPROVEN'}
    def hold(status,reason):return dict(denied,status=status,reason=reason)
    invalid='HOLD_INVALID_CURRENT_REVIEW_BINDING'
    try:
        digest=target['fingerprint'];response=receipt['review_response']
        if (target['protocol']!='gb1_protected_plan_review_request_v2'
            or digest!=fingerprint({k:v for k,v in target.items() if k!='fingerprint'})
            or target['evidence_verified'] is not False or target['execution_authorized'] is not False
            or receipt['status']!='AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED'
            or receipt.get('plan_review_set_status') is not None
            or receipt['review_identity_authenticated'] is not True
            or receipt['protected_request_fingerprint']!=digest
            or receipt['candidate_review_comment_id']!=target['candidate_review_comment_id']
            or receipt['request_protocol']!=target['current_request']['protocol']
            or receipt['review_identity']['comment_id']!=receipt['comment_id']
            or receipt['response_fingerprint']!=fingerprint(response)
            or set(response)!=set(target['response_fields'])
            or response['protocol']!=target['response_protocol']
            or response['protected_request_fingerprint']!=digest):
            return hold(invalid,'Protected target or retained response is not current and intact.')
        validation=validate_plan_review_response(target['current_request'],response['plan_review_response'])
        if validation.get('valid_response') is not True or validation!=receipt['validation'] or receipt['claimed_decision']!=validation['claimed_decision']:
            return hold(invalid,'Current nested response validation changed.')
        canonical=plan_review_resolution(target,receipt)
        core={k:v for k,v in resolution.items() if k!='receipt_byte_binding'}
        if core!=canonical:
            return hold(invalid,'Resolved checks or receipt roles differ from regenerated current route.')
        if 'receipt_byte_binding' in resolution and resolution['receipt_byte_binding']!=bind_plan_review_receipt_bytes(target,receipt,canonical,[]):
            return hold(invalid,'The input must be the initial unmodified recovery route.')
        required={(row['id'],row['sha256']):row for row in canonical['external_receipt_requirements']}
        if not isinstance(recovered,list) or len(recovered)>len(required):
            return hold('HOLD_INVALID_RECOVERY_SET','Unexpected number or type of recovered receipts.')
        supplied={};size=0
        for row in recovered:
            if not isinstance(row,dict) or set(row)!={'id','sha256','data'} or not isinstance(row['id'],str) or not isinstance(row['sha256'],str):
                return hold('HOLD_INVALID_RECOVERY_SET','Exact receipt address and bytes required.')
            key=(row['id'],row['sha256'])
            if key not in required or key in supplied:
                return hold('HOLD_INVALID_RECOVERY_SET','Unrequested or duplicate recovered receipt address.')
            raw=row['data']
            if not isinstance(raw,bytes) or not raw or len(raw)>32*1024*1024:
                return hold('HOLD_INVALID_RECOVERY_SET','Bounded nonempty exact bytes required.')
            size+=len(raw)
            if size>64*1024*1024:return hold('HOLD_INVALID_RECOVERY_SET','Aggregate recovery exceeds byte bound.')
            supplied[key]=raw
        rows=[];matched=missing=bad=0
        for key,requirement in sorted(required.items()):
            a={k:requirement[k] for k in ('id','sha256','check_roles')}
            a.update(exact_bytes_match=False,allocation_spans=[],receipt_authenticated=False,semantic_scope_verified=False)
            raw=supplied.get(key)
            if raw is None:
                missing+=1;a['status']='MISSING_ORIGINAL_BYTES'
            elif hashlib.sha256(raw).hexdigest()!=key[1]:
                bad+=1;a['status']='RECEIPT_DIGEST_MISMATCH'
            else:
                a['exact_bytes_match']=True;a['byte_count']=len(raw);errors=0
                for allocation in requirement.get('unverified_cash_allocations',[]):
                    claim=allocation['claim']
                    entry={'check_id':allocation['check_id'],'declared_physical_line_span':allocation['declared_physical_line_span'],
                           'allocation_claim_fingerprint':fingerprint(claim),'line_locator':claim['line_locator']}
                    try:entry.update(status='SPAN_MATCH_ONLY',span=receipt_span_bytes(raw,key[1],claim['line_locator']))
                    except ValueError as exc:
                        errors+=1;entry.update(status='SPAN_UNRESOLVED',reason=str(exc))
                    a['allocation_spans'].append(entry)
                if errors:
                    bad+=1;a['status']='ALLOCATION_SPAN_UNRESOLVED'
                else:
                    matched+=1;a['status']='EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY'
            rows.append(a)
        status=('HOLD_NO_EXTERNAL_RECEIPTS_REQUESTED' if not required else
                'HOLD_MISSING_OR_INVALID_RECEIPT_BYTES' if missing or bad else 'ALL_REQUESTED_BYTES_MATCH_ONLY')
        return dict(denied,status=status,protected_request_fingerprint=digest,
                    response_fingerprint=receipt['response_fingerprint'],review_comment_id=receipt['comment_id'],
                    review_receipt_fingerprint=fingerprint(receipt),
                    resolution_fingerprint=fingerprint(canonical),required_count=len(required),matched_count=matched,
                    missing_count=missing,invalid_count=bad,receipts=rows,
                    acquisition_cohort_arithmetic=audit_acquisition_cohort_recovered(canonical,supplied,
                        {(r['id'],r['sha256']) for r in rows if r['status']=='EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY'},receipt_line_span))
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,InvalidOperation):
        return hold(invalid,'Malformed current review or receipt recovery input.')


RECOVERY_PROTOCOL='gb1_plan_receipt_recovery_v1'
RECOVERY_TOTAL_BYTES=64*1024*1024
RECOVERY_MANIFEST_BYTES=90*1024*1024


def read_recovery_manifest(path):
    """Explicit coordinator-local input only: no URL or receipt-defined path IO."""
    try:
        with open(path,'rb') as stream:
            raw=stream.read(RECOVERY_MANIFEST_BYTES+1)
        if len(raw)>RECOVERY_MANIFEST_BYTES:return {}
        doc=strict_plan_json(raw)
        # Distinguish explicit malformed/null input from absent CLI option.
        return doc if isinstance(doc,dict) else {}
    except (OSError,ValueError,UnicodeError,RecursionError):
        return {}


def decode_receipt_recovery_rows(rows,required,remaining):
    """Shared bounded coordinator-local receipt byte decoding; no IO."""
    if not isinstance(rows,list) or len(rows)>len(required):
        raise ValueError("unexpected recovery rows")
    seen=set();docs=[];total=0
    for row in rows:
        if (not isinstance(row,dict) or set(row)!={"id","sha256","data_base64"}
                or not all(isinstance(row[k],str) for k in row)):
            raise ValueError("malformed receipt recovery row")
        addr=(row["id"],row["sha256"]);encoded=row["data_base64"]
        if addr not in required or addr in seen or len(encoded)>4*((32*1024*1024+2)//3):
            raise ValueError("unknown, duplicate or excessive receipt")
        raw=base64.b64decode(encoded,validate=True)
        if not raw or len(raw)>32*1024*1024:
            raise ValueError("invalid receipt bytes")
        total+=len(raw)
        if total>remaining:raise ValueError("aggregate recovery exceeds byte bound")
        seen.add(addr);docs.append(dict(id=addr[0],sha256=addr[1],data=raw))
    return docs,total


def apply_current_receipt_recovery(routes, manifest):
    """Bind the complete supplied set to fresh internally generated routes.

    Bytes are claims from the caller, not authenticated originals. Stale,
    duplicate or unrequested addresses invalidate the entire supplied set.
    Missing or hash-discrepant bytes remain visible as per-route holds.
    Never expose the supplied raw data in the planning output.
    """
    invalid={'status':'HOLD_INVALID_RECEIPT_RECOVERY_SET','execution_authorized':False}
    try:
        if (not isinstance(manifest,dict) or set(manifest)!={'protocol','routes'}
            or manifest['protocol']!=RECOVERY_PROTOCOL or not isinstance(manifest['routes'],list)
            or not manifest['routes'] or len(manifest['routes'])>len(routes)):
            return invalid,{}
        supplied={};total=0
        for entry in manifest['routes']:
            if (not isinstance(entry,dict) or set(entry)!={'protected_request_fingerprint','review_receipt_fingerprint','response_fingerprint','receipts'}
                or not isinstance(entry['protected_request_fingerprint'],str) or not isinstance(entry['receipts'],list)):
                return invalid,{}
            key=entry['protected_request_fingerprint']
            if key not in routes or key in supplied:return invalid,{}
            target,receipt,route=routes[key]
            if (entry['review_receipt_fingerprint']!=fingerprint(receipt)
                or entry['response_fingerprint']!=receipt['response_fingerprint']):
                return invalid,{}
            required={(row['id'],row['sha256']) for row in route['external_receipt_requirements']}
            docs,size=decode_receipt_recovery_rows(entry['receipts'],required,RECOVERY_TOTAL_BYTES-total)
            total+=size;supplied[key]=docs
        bindings={key:bind_plan_review_receipt_bytes(*routes[key],docs) for key,docs in supplied.items()}
        if any(b['status'] in ('HOLD_INVALID_CURRENT_REVIEW_BINDING','HOLD_INVALID_RECOVERY_SET') for b in bindings.values()):
            return invalid,{}
        return {'status':'CURRENT_RECOVERY_ADDRESSES_BOUND_ONLY','supplied_route_count':len(bindings),
                'current_route_count':len(routes),'execution_authorized':False},bindings
    except (ValueError,TypeError,KeyError,AttributeError,binascii.Error,OverflowError):
        return invalid,{}


def whole_plan_review_preparation(target,receipt,route,recovery_set):
    """Expose the earliest unresolved gate, not a whole-plan approval.

    A byte match alone can coexist with an invalid cohort, cash-role mismatch,
    insufficient reachability or timing. Retain those current deterministic
    holds before an independent whole-plan assessment is prepared.
    """
    binding=route['receipt_byte_binding']
    cohort=binding.get('acquisition_cohort_arithmetic',{})
    paths=[('acquisition',cohort)]
    for key in ('stage_timing','occurrence_lineage','remaining_horizon','dated_availability','transaction_role_timing'):
        value=cohort.get(key,{})
        paths.append(('acquisition.'+key,value))
        for sub in ('lineage','cash_reconciliation','batch_scope_reconciliation'):
            if sub in value:paths.append(('acquisition.'+key+'.'+sub,value[sub]))
    # The generic cohort diagnostics deliberately leave future reachability
    # and transaction clock roles unproven. Exact typed date/role comparisons
    # can discharge the *deterministic comparison* prerequisite, never the
    # truth of the originals or the independent semantic review. Preserve
    # these original statuses as mandatory challenges instead of making the
    # independent review input unreachable. Only the exact positive sibling
    # states from the current recovery computation may do so.
    semantic_challenges=[]
    if (binding['status']=='ALL_REQUESTED_BYTES_MATCH_ONLY'
        and cohort.get('status')=='POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY'):
        occurrence=cohort.get('occurrence_lineage',{})
        timing=cohort.get('stage_timing',{})
        roles=cohort.get('transaction_role_timing',{})
        role_lineage=roles.get('lineage',{})
        cash=roles.get('cash_reconciliation',{})
        batch_scope=roles.get('batch_scope_reconciliation',{})
        def full_lines(value,status=None):
            n=value.get('required_count')
            return ((status is None or value.get('status')==status)
                    and type(n) is int and n>0 and value.get('matched_count')==n
                    and value.get('unresolved')==[])
        if (timing.get('status')=='HOLD_STAGE_CLOCK_MAPPING_UNPROVEN'
            and full_lines(occurrence,'ALL_DECLARED_OCCURRENCE_LINES_MATCH_ONLY')
            and roles.get('status')=='DECLARED_ROLE_CLOCK_COMPARISON_ONLY'
            and (not batch_scope or (batch_scope.get('status')=='DECLARED_BATCH_SCOPE_COMPARISON_ONLY'
                and full_lines(batch_scope.get('lineage',{})) and batch_scope.get('issues')==[]))
            and full_lines(role_lineage) and roles.get('required_original_receipts')
            and roles.get('clock_checks') and roles.get('unresolved_clocks')==[]
            and roles.get('role_discrepancies')==[]
            and cash.get('status')=='DECLARED_GROSS_ROLE_COMPARISON_ONLY'
            and cash.get('amount_checks') and cash.get('issues')==[] and cash.get('unresolved_roles')==[]):
            semantic_challenges.append(dict(path='acquisition.stage_timing',
                status=timing['status'],comparison='EXACT_DECLARED_ROLE_AND_GROSS_CLOCK_COMPARISONS_ONLY',
                required_original_receipts=roles['required_original_receipts'],
                required='Independently authenticate the original role/date/amount lines and verify actual booking, obligations, completion, unrestricted cleared cash, refund tails and modeled clocks.'))
            if batch_scope:
                semantic_challenges.append(dict(path='acquisition.transaction_role_timing.batch_scope_reconciliation',
                    status=batch_scope['status'],comparison='EXACT_DECLARED_SINGLE_BATCH_SCOPE_ONLY',
                    required_original_receipts=roles['required_original_receipts'],
                    required='Independently authenticate one original supplier commitment, complete and unique batch funded membership at the actual contractual cutoff, actual escrow/restrictions, one shared cost and all outstanding liabilities, joint acceptance and cleared payout; no unit-to-batch inference or actual authorization.'))
        horizon=cohort.get('remaining_horizon',{})
        dated=cohort.get('dated_availability',{})
        fixed=horizon.get('fixed_pilot_contacts')
        joined=horizon.get('conditional_joined_path_contacts')
        def exact_assignment(value,count):
            return (type(count) is int and count>0 and value.get('required_contacts')==count
                    and value.get('matched_contacts')==count and value.get('shortfall')==0)
        if (horizon.get('status')=='HOLD_DATED_REACHABILITY_UNPROVEN'
            and horizon.get('contact_requirement_authority')=='EXACT_FIXED_CONDITIONAL_SCHEDULE_NOT_ASSUMED_CONVERSION'
            and horizon.get('minimum_contact_shortfall')==0
            and dated.get('status')=='DECLARED_DATED_MATCH_ONLY' and dated.get('required_original_receipts')
            and full_lines(dated.get('lineage',{}),'ALL_DECLARED_AVAILABILITY_LINES_MATCH_ONLY')
            and dated['lineage']['required_count']==dated.get('declared_dated_id_count')==horizon.get('declared_remaining_contact_count')
            and exact_assignment(dated.get('fixed_pilot',{}),fixed)
            and (joined is None or (horizon.get('conditional_joined_path_contact_shortfall')==0
                 and exact_assignment(dated.get('conditional_joined_path',{}),joined)))):
            semantic_challenges.append(dict(path='acquisition.remaining_horizon',
                status=horizon['status'],comparison='EXACT_DECLARED_DATED_FIXED_CONTACT_ASSIGNMENT_ONLY',
                required_original_receipts=dated['required_original_receipts'],
                required='Independently authenticate original availability lines and confirm current eligible unique buyers, actual date-specific reachability, capacity and acquisition permission; no forecast or demand proof.'))
    challenged_paths={r['path'] for r in semantic_challenges}
    holds=[{'path':path,'status':value['status']} for path,value in paths
           if value.get('status','').startswith('HOLD_') and path not in challenged_paths]
    audit=target['current_request'].get('review_dossier',{}).get('objective_plan_audit',{})
    operating_status=audit.get('conditional_operating_plan',{}).get('status')
    # Fixed threshold and generic assumed conversion are different paths.
    # Only the recomputed no-scale fixed path can enter this next gate;
    # an unobserved cohort still cannot supply review or execution authority.
    if 'pilot_design_contract' in audit.get('supplied_terms',{}):
        target_path_fits=(matching_pilot_design(target['current_request']['objective'],audit)
                          and audit['conditional_operating_plan']['modeled_outcome']['no_proof_release_meets_target'] is True)
    else:
        target_path_fits=audit.get('conditional_cash',{}).get('meets_target') is True
    if recovery_set['status']=='HOLD_INVALID_RECEIPT_RECOVERY_SET':
        status='HOLD_RECEIPT_RECOVERY_SET'
    # A diagnostic purpose describes the path, not the disposition of a
    # current review. Recovery must not replace a contradicting or unresolved
    # local review with advice to continue a pilot/reconstruct the plan.
    # Preserve the exact named review hold (and its unverified claims).
    elif route['status'] in ('HOLD_CONTRADICTION_REVISE_OR_STOP',
                             'HOLD_DECISIVE_EVIDENCE_REQUIRED'):
        status=route['status']
    elif target['review_purpose']=='DIAGNOSTIC_POST_PROOF_RECONSTRUCTION_REQUIRED':
        status='HOLD_POST_PROOF_RECONSTRUCTION_REQUIRED'
    elif target['review_purpose']!='WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY':
        status='HOLD_NOT_WHOLE_PLAN_REVIEW'
    elif route['status']!='HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF' or route['claimed_decision']!='PASS':
        status='HOLD_REVIEW_CLAIM_OR_DECLARATIONS'
    elif (audit.get('verdict')!='CONDITIONAL_ARITHMETIC_PASS'
          or operating_status!='CONDITIONAL_FEASIBLE_PENDING_EVIDENCE'
          or not target_path_fits):
        status='HOLD_CONDITIONAL_PLAN_INFEASIBLE'
    elif binding['status']!='ALL_REQUESTED_BYTES_MATCH_ONLY':
        status='HOLD_RECEIPT_BYTES'
    elif holds:
        status='HOLD_DETERMINISTIC_RECONCILIATION'
    else:
        status='INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY'
    actions={
        'HOLD_CONTRADICTION_REVISE_OR_STOP':route['next_action'],
        'HOLD_DECISIVE_EVIDENCE_REQUIRED':route['next_action'],
        'HOLD_RECEIPT_RECOVERY_SET':'Recover the exact current protected address set; do not reuse stale or invalid receipt bindings.',
        'HOLD_NOT_WHOLE_PLAN_REVIEW':'Finish translation or missing objective-specific declarations; regenerate the current request.',
        'HOLD_POST_PROOF_RECONSTRUCTION_REQUIRED':'Independently verify bounded pilot evidence and actual remaining funding, demand and capacity. Reconstruct the current objective path and obtain separate authorization before scale; no current final fit review.',
        'HOLD_REVIEW_CLAIM_OR_DECLARATIONS':'Resolve the current review contradictions or missing checks; revise or stop.',
        'HOLD_CONDITIONAL_PLAN_INFEASIBLE':'Revise infeasible conditional economics and operating sequence before requesting fit approval.',
        'HOLD_RECEIPT_BYTES':'Recover every exact required original receipt; retain missing and mismatched addresses.',
        'HOLD_DETERMINISTIC_RECONCILIATION':'Resolve the named deterministic holds using current exact observations; revise or stop.',
        'INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY':'Independently challenge the exact full objective, audit, receipts, counterevidence and reviewer lineage; no approval.'}
    packet={'protocol':'gb1_whole_plan_review_preparation_v1','status':status,'next_action':actions[status],
        'conditional_operating_status':operating_status,
        'protected_request_fingerprint':target['fingerprint'],'review_receipt_fingerprint':fingerprint(receipt),
        'response_fingerprint':receipt['response_fingerprint'],'receipt_binding_fingerprint':fingerprint(binding),
        'ledger_sha256':route['ledger_sha256'],'objective_proposal_fingerprint':route['objective_proposal_fingerprint'],
        'deterministic_holds':holds,'whole_plan_review_verified':False,'evidence_verified':False,
        'independent_lineage_verified':False,'execution_authorized':False,
        'authority':'CURRENT_DIAGNOSTIC_INPUT_ONLY; ORIGINAL_RECEIPT_AUTHORITY_AND_INDEPENDENT_WHOLE_PLAN_CHALLENGE_REQUIRED'}
    if semantic_challenges:
        packet['mandatory_independent_semantic_challenges']=semantic_challenges
    packet['fingerprint']=fingerprint(packet)
    return packet


WHOLE_CHALLENGE_PROTOCOL='gb1_whole_objective_challenge_manifest_v1'


def no_action_comparison(goal,current_contract):
    """Conditional no-new-plan comparator, not a forecast of existing business.

    Derive only from the exact explicit incremental objective/funding contract.
    Existing cash, expenses and held commitments are not released, repeated as
    fresh costs, or counted as new receipts. Existing obligations and future
    balances still require their own cash-owner reconciliation.
    """
    L=contract(goal)
    f=L['funding'];peak=peak_funding_terms(goal,L)
    if (any(L[k] for k in ('default_cash','default_preproof','default_target_kind'))
        or not L['scope'] or f['status']!='ASSERTED_INCREMENTAL_FUNDING_NOT_VERIFIED'):
        raise ValueError('exact declared incremental funding is required')
    expected={'target':str(L['target']),'target_kind':L['mode'],'deadline_days':L['deadline'],
              'starting_cash':str(L['cash']),'spending_cap':str(L['cap']),
              'preproof_cap':str(L['preproof']),'scope':L['scope'],
              'funding_basis':f,'peak_funding_contract':peak}
    if not isinstance(current_contract,dict) or any(k not in current_contract or current_contract[k]!=v for k,v in expected.items()):
        raise ValueError('objective/funding snapshot mismatch')
    return {'protocol':'gb1_no_new_commitment_comparison_v1',
        'status':'CONDITIONAL_INCREMENTAL_NO_NEW_PLAN_ONLY',
        'objective_sha256':fingerprint(goal),'objective_contract_sha256':fingerprint(current_contract),
        'scope':L['scope'],'target_kind':L['mode'],'remaining_incremental_target':str(L['target']),
        'deadline_days':L['deadline'],
        'new_plan_collected_cash':'0','new_plan_committed_expense':'0','new_plan_spend':'0',
        'new_plan_net_cash':'0','new_plan_peak_funding':'0',
        'remaining_incremental_target_gap':str(L['target']),'incremental_target_met':False,
        'cash_basis':f['cash_basis'],'prior_goal_spent_snapshot':f['prior_goal_spent'],
        'prior_goal_held_unpaid_snapshot':f['prior_goal_held_unpaid'],
        'other_unavailable_cash_snapshot':f['other_unavailable_cash_excluding_goal_held_unpaid'],
        'deployable_starting_cash_snapshot':f['deployable_starting_cash'],
        'remaining_spending_cap_snapshot':f['remaining_spending_cap'],
        'remaining_preproof_cap_snapshot':f['remaining_preproof_cap'],
        'existing_inflight_peak_funding_snapshot':peak['existing_inflight_peak_funding'] if peak else None,
        'remaining_new_plan_peak_funding_snapshot':peak['remaining_new_plan_peak_funding'] if peak else None,
        'prior_commitment_release_assumed':False,'actual_future_cash_balance':None,
        'existing_obligations_reconciled':False,'funding_verified':False,
        'execution_authorized':False,
        'authority':'No new plan activity assumed; positive incremental objective remains unmet by this comparator. Existing commitments, revenues, standing liabilities and balances continue to require separate current reconciliation. No release, payment, forecast, permission or verified cash.'}


def whole_plan_challenge_manifest(goal,proposals,result):
    """Bind the ENTIRE current objective decision input, not just one fit.

    Only called at the coordinator-local end of attach, after the existing
    exact review and receipt-recovery owners have run. The canonical result
    digest covers the actual audit, all review claims, counterevidence,
    deterministic byte/role checks and conditional comparison. Original
    proposals are separately hashed, including rejected/unmodelled alternatives.
    No raw receipt data, external lookup, preference ranking or authorization.
    The independent review consumer must regenerate this snapshot on change,
    obtain the original input/output and actual independent lineage separately.
    """
    integration=result['gb2_integration']
    denied={'protocol':WHOLE_CHALLENGE_PROTOCOL,'selected_alternative':None,
            'whole_plan_review_verified':False,'independent_lineage_verified':False,
            'evidence_verified':False,'execution_authorized':False,
            'authority':'EXACT_CURRENT_WHOLE_OBJECTIVE_INPUT_MANIFEST_ONLY; NO INDEPENDENT DECISION OR APPROVAL'}
    try:
        if not isinstance(proposals,list):raise ValueError('proposal list required')
        audited={}
        for item in result['proposals']:
            index=item['index']
            if type(index) is not int or index<0 or index>=len(proposals) or index in audited:
                raise ValueError('invalid alternative audit index')
            audited[index]=item
        rows=[];ready=[]
        for index,raw in enumerate(proposals):
            item=audited.get(index,{})
            link=item.get('gb2_binding',{})
            target=link.get('protected_plan_review_request',{})
            route=link.get('plan_review_resolution',{})
            stage=link.get('whole_plan_review_preparation',{})
            preparation=stage.get('status')
            if route.get('status')=='HOLD_CONTRADICTION_REVISE_OR_STOP':
                disposition='HOLD_REVIEW_CONTRADICTION'
            elif preparation=='INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY':
                disposition=preparation
                ready.append(index)
            elif preparation:
                disposition=preparation
            else:
                disposition='HOLD_NO_CURRENT_WHOLE_PLAN_REVIEW'
            binding=route.get('receipt_byte_binding')
            external=[{k:r[k] for k in ('id','sha256','check_roles')}
                      for r in route.get('external_receipt_requirements',[])]
            # A held work path is an alternative, not invisible counterevidence.
            # Its current exact claimed originals and unresolved roles must join
            # the same whole-objective review without creating a fit target.
            from work_event_receipts import whole_comparison_requirements
            held=whole_comparison_requirements(link)
            if held:
                if external:raise ValueError('held work cannot also have a protected fit route')
                external=held['external_receipt_addresses']
            rows.append({'index':index,'proposal_sha256':fingerprint(raw),
                'audit_sha256':fingerprint(item) if item else None,
                'audit_verdict':item.get('verdict','NOT_AUDITED'),
                'conditional_operating_status':item.get('conditional_operating_plan',{}).get('status'),
                'binding_status':link.get('status'),'candidate_packet_fingerprint':link.get('packet_fingerprint'),
                'protected_request_fingerprint':target.get('fingerprint'),
                'review_receipt_fingerprint':route.get('review_receipt_fingerprint'),
                'response_fingerprint':route.get('response_fingerprint'),
                'review_resolution_sha256':fingerprint(route) if route else None,
                'receipt_binding_sha256':fingerprint(binding) if binding is not None else None,
                'preparation_fingerprint':stage.get('fingerprint'),'preparation_status':preparation,
                'external_receipt_addresses':external,
                **({'held_work_semantic_challenges':held['semantic_challenges']} if held else {}),
                'disposition':disposition})
        # Global invalid-set holds override an apparently favorable alternative.
        # Individual route dispositions remain visible, but nothing is ready
        # from a stale/incomplete supplied reference set.
        recovery=integration.get('receipt_recovery_set',{})
        work_recovery=integration.get('work_event_receipt_recovery_set',{})
        invalid=(recovery.get('status')=='HOLD_INVALID_RECEIPT_RECOVERY_SET'
            or work_recovery.get('status')=='HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET'
            or integration.get('candidate_review_reference_set_status') is not None
            or integration.get('plan_review_reference_set_status') is not None
            or any(r.get('status')!='AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED'
                    for r in integration['plan_review_receipts']))
        qualified=integration['authenticated_qualified_count']
        # A ready local route is not the whole objective if another current
        # authenticated candidate disappeared from the submitted comparison.
        # Exact-scope incomplete alternatives are sufficient for review as
        # holds; do not demand invented numbers or complete every candidate.
        represented={r['candidate_packet_fingerprint'] for r in rows
                     if r['candidate_packet_fingerprint'] is not None
                     and r['binding_status']!='SCOPE_MISMATCH'}
        unrepresented=[{'candidate':r['candidate'],'packet_fingerprint':r['candidate_packet_fingerprint']}
                       for r in integration['candidate_review_receipts']
                       if r['status']=='AUTHENTICATED_PACKET_REVIEW_PASS'
                       and r['candidate_packet_fingerprint'] not in represented]
        if not qualified:
            status='HOLD_NO_AUTHENTICATED_QUALIFIED_CANDIDATE'
        elif invalid:
            status='HOLD_INVALID_CURRENT_REVIEW_OR_RECOVERY_SET'
        elif not ready:
            status='HOLD_NO_CHALLENGE_READY_ALTERNATIVE'
        elif unrepresented:
            status='HOLD_UNREPRESENTED_AUTHENTICATED_CANDIDATE'
        else:
            status='INDEPENDENT_WHOLE_OBJECTIVE_CHALLENGE_INPUT_ONLY'
        packet=dict(denied,status=status,ledger_sha256=integration['ledger_sha256'],
            objective_sha256=fingerprint(goal),objective_contract_sha256=fingerprint(result.get('objective_contract')),
            all_proposals_sha256=fingerprint(proposals),submitted_alternative_count=len(rows),
            distinct_proposal_count=len({r['proposal_sha256'] for r in rows}),
            alternatives=rows,authenticated_qualified_count=qualified,
            challenge_ready_alternative_indices=ready if status=='INDEPENDENT_WHOLE_OBJECTIVE_CHALLENGE_INPUT_ONLY' else [],
            candidate_packet_set_sha256=fingerprint(integration['review_packets']),
            candidate_review_set_sha256=fingerprint(integration['candidate_review_receipts']),
            plan_review_set_sha256=fingerprint(integration['plan_review_receipts']),
            recovery_set_sha256=fingerprint(recovery),
            conditional_comparison_sha256=fingerprint(result.get('conditional_approach_comparison')),
            current_result_sha256=fingerprint(result),
            no_action_alternative='RETAIN_NO_NEW_COMMITMENT_AS_COMPARATOR',
            independent_task_requirement={
                'input':'Exact original objective, ordered proposal input and entire coordinator-recomputed result excluding this manifest; each digest must match. Obtain original evidence bytes and producer lineage separately.',
                'challenge':'Compare every alternative separately, including held, unauditable and no-action choices; test complete economics, timing, reachable demand, remaining capacity, obligations, downside, counterevidence and minimal validation value. No unsupported transfer, combined cash, or invented alternative.',
                'response':'Require authenticated independent task and response artifacts and reviewer lineage bound to this exact manifest; explain each alternative and unresolved checks, with actual source and contrary receipts. Any changed input requires regeneration and challenge. No response shape constitutes permission.'})
        if status=='HOLD_UNREPRESENTED_AUTHENTICATED_CANDIDATE':
            packet['unrepresented_qualified_candidates']=unrepresented
        # Material only when a whole-objective challenge can be prepared. The
        # real unqualified/held snapshots do not acquire a fabricated forecast.
        if status=='INDEPENDENT_WHOLE_OBJECTIVE_CHALLENGE_INPUT_ONLY':
            packet['no_action_comparison']=no_action_comparison(goal,result.get('objective_contract'))
        packet['fingerprint']=fingerprint(packet)
        return packet
    except (ValueError,InvalidOperation,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        # Noncanonical or unaddressable input cannot be a trusted challenge.
        return dict(denied,status='HOLD_INVALID_WHOLE_OBJECTIVE_INPUT',fingerprint=None,
                    challenge_ready_alternative_indices=[])


def whole_plan_challenge_matches_current(expected_fingerprint,current_result):
    """Integrity/staleness check ONLY on a freshly coordinator-recomputed
    current result. Never use it to authenticate a caller-supplied snapshot,
    reviewer, original bytes, decision, or permission.
    """
    try:
        if not isinstance(expected_fingerprint,str) or not SHA256_HEX.fullmatch(expected_fingerprint):return False
        integration=current_result['gb2_integration']
        current=integration['whole_plan_challenge_manifest']
        core={k:v for k,v in current.items() if k!='fingerprint'}
        sibling=dict(current_result,gb2_integration={k:v for k,v in integration.items()
                     if k!='whole_plan_challenge_manifest'})
        return (current['protocol']==WHOLE_CHALLENGE_PROTOCOL
            and current['fingerprint']==expected_fingerprint==fingerprint(core)
            and current['current_result_sha256']==fingerprint(sibling)
            and current['execution_authorized'] is False and current['whole_plan_review_verified'] is False)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):return False


def whole_plan_challenge_matches_inputs(expected_fingerprint,goal,proposals,current_result):
    """Verify the independently supplied original objective/proposals against
    the freshly recomputed complete result. Integrity only, not attestation.
    """
    if not whole_plan_challenge_matches_current(expected_fingerprint,current_result):return False
    integration=current_result['gb2_integration']
    sibling=dict(current_result,gb2_integration={k:v for k,v in integration.items()
                 if k!='whole_plan_challenge_manifest'})
    return whole_plan_challenge_manifest(goal,proposals,sibling)==integration['whole_plan_challenge_manifest']


def route_current_construction(result, qualified):
    """Expose the existing earliest relevant action without reopening completed stages.

    No new evidence or authority. Keep unrelated/unrepresented candidate work
    available; whole-objective readiness is separately decided by its manifest.
    """
    i=result['gb2_integration']
    if objective_construction_blocked(result):
        action='Resolve the named missing, unmodeled or invalid objective inputs before local plan construction. Candidate qualification is separate; no plan selected.'
        if not qualified:
            action+=' No authenticated qualified candidate is available; obtain independently accepted current evidence through G1 in parallel.'
        i.update(next_action_code='RESOLVE_OBJECTIVE_INPUTS',next_action=action)
        return
    if not qualified:return
    recovery=i.get('receipt_recovery_set',{})
    work=i.get('work_event_receipt_recovery_set',{})
    if (i.get('candidate_review_reference_set_status') or i.get('plan_review_reference_set_status')
        or recovery.get('status')=='HOLD_INVALID_RECEIPT_RECOVERY_SET'
        or work.get('status')=='HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET'):
        i.update(next_action_code='RESOLVE_CURRENT_REVIEW_OR_RECOVERY_SET',
            next_action='Resolve the invalid current review or recovery address set before routing further construction or whole-plan work; preserve each exact hold. No plan selected.')
        return

    if all(w['status']=='HOLD_PACKET_RETRIEVAL_SCOPE' for w in i['construction_worksheets']
           if w['candidate_packet_fingerprint'] in qualified):
        i.update(next_action_code='RESOLVE_PACKET_RETRIEVAL_SCOPE',
                 next_action='All authenticated candidates have an explicit retrieval-date conflict for this objective. Resolve the exact date/scope or recover contemporaneous originals before local review. No plan selected.')
        return

    links={k:[] for k in qualified}
    for item in result['proposals']:
        link=item.get('gb2_binding',{})
        key=link.get('packet_fingerprint')
        if key in links:links[key].append((item['index'],link))

    complete='WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY'
    incomplete='DIAGNOSTIC_INCOMPLETE_FIT_DECLARATIONS'
    translation='SOURCE_TO_LOCAL_TRANSLATION_REVIEW_ONLY'
    staged='DIAGNOSTIC_POST_PROOF_RECONSTRUCTION_REQUIRED'
    actions=[];pending={};fully_routed=set()
    # Route independently per candidate, even when another qualified packet
    # has no proposal yet. Partition submitted paths by the exact stage, so
    # one pending or unauditable alternative cannot reopen completed work.
    for w in i['construction_worksheets']:
        key=w['candidate_packet_fingerprint']
        paths=links.get(key,[])
        if not paths:continue
        reviewed=[];requests=[];unconstructed=[]
        for index,link in paths:
            target=link.get('protected_plan_review_request')
            route=link.get('plan_review_resolution',{})
            if not target:
                unconstructed.append(index)
                continue
            if route.get('review_receipt_fingerprint'):
                stage=link.get('whole_plan_review_preparation',{})
                row=dict(protected_request_fingerprint=target['fingerprint'],
                    review_receipt_fingerprint=route['review_receipt_fingerprint'],
                    resolution_status=route['status'],preparation_status=stage.get('status'),
                    next_action=stage.get('next_action',route['next_action']))
                reviewed.append(row);actions.append(row['next_action'])
            else:
                row={k:target[k] for k in ('review_purpose','missing_declared_inputs',
                                          'declared_inputs_complete_for_final_fit_check')}
                row['protected_request_fingerprint']=target['fingerprint']
                pending[target['fingerprint']]=row
                requests.append(row)
        if not reviewed and not requests:continue
        if reviewed:w['current_local_review_routes']=reviewed
        if requests:w['current_local_review_requests']=requests
        purposes={r['review_purpose'] for r in requests}
        if unconstructed:
            w.update(unresolved_local_alternative_indices=unconstructed,
                next_action='Construct or correct only the named unresolved local alternatives; follow existing exact review routes and pending requests without repeating their construction.')
        elif not requests:
            fully_routed.add(key)
            w.update(status='AUTHENTICATED_CANDIDATE_CURRENT_LOCAL_REVIEW_ROUTED',proposal_template=None,
                next_action='Follow the exact existing local review routes for these submitted alternatives; revise named evidence or terms rather than repeating initial construction.')
        elif reviewed:
            w.update(status='AUTHENTICATED_CANDIDATE_CURRENT_LOCAL_REVIEW_MIXED',
                next_action='Follow the existing local review holds and each distinct pending request by its purpose. Do not reconstruct already-addressed paths or treat diagnostic requests as fit.')
            if purposes<= {complete,staged}:w['proposal_template']=None
        elif purposes in ({complete},{staged}):
            w.update(status='AUTHENTICATED_CANDIDATE_STAGED_PILOT_REVIEW_INPUT_ONLY' if purposes=={staged}
                     else 'AUTHENTICATED_CANDIDATE_CURRENT_LOCAL_REVIEW_REQUEST_READY',proposal_template=None,
                next_action='Review the bounded pilot diagnostic; do not request final fit or repeat initial construction before actual proof and reconstruction.' if purposes=={staged}
                else 'Use these exact current local evidence-review requests; no initial construction or final approval.')
        elif purposes<= {complete,staged}:
            w.update(status='AUTHENTICATED_CANDIDATE_CURRENT_LOCAL_REVIEW_MIXED',proposal_template=None,
                next_action='Follow each exact current request by its purpose; distinguish bounded pilot diagnostics from final-fit review input. Do not repeat initial construction.')
        # Pure incomplete/translation diagnostic still has its existing
        # template for addressing missing local terms, but explicit requests
        # identify the exact work already prepared.
        w['fingerprint']=fingerprint({k:v for k,v in w.items() if k!='fingerprint'})

    if actions and fully_routed==set(qualified):
        unique=list(dict.fromkeys(actions))
        i.update(next_action_code='FOLLOW_CURRENT_LOCAL_REVIEW_ROUTES',
                 next_action=unique[0] if len(unique)==1 else
                    'Follow each exact current local review route and its named deterministic hold; revise or stop individual alternatives without repeating initial candidate construction. No plan selected.')
        return

    # The global construction action remains available if any qualified
    # candidate or submitted path is unconstructed. Per-candidate routing
    # above still preserves already-addressed paths independently.
    if any(not paths or any(not p.get('protected_plan_review_request') for _,p in paths)
           for paths in links.values()):
        if actions or pending:
            i['next_action']+=' Retain the existing exact local review routes/requests in the candidate worksheets; construct only the unresolved alternatives or unrepresented candidates.'
        return
    if not pending:return
    rows=[pending[k] for k in sorted(pending)]
    purposes={r['review_purpose'] for r in rows}
    if purposes=={complete}:
        code='AUTHENTICATE_CURRENT_LOCAL_REVIEW'
        action='Use the exact current local evidence-review request(s) and protected independent reviewer; recover actual original evidence. Do not repeat initial construction or treat review input as fit.'
    elif purposes=={incomplete}:
        code='RESOLVE_CURRENT_LOCAL_DECLARATIONS'
        action='Complete the named local objective, funding and bounded validation declarations; regenerate the exact request. Existing diagnostic request is not final fit.'
    elif purposes=={staged}:
        code='REVIEW_BOUNDED_PILOT_BEFORE_RECONSTRUCTION'
        action='Review only the exact bounded pilot diagnostic, not final fit. Obtain independently verified original pilot outcomes and actual remaining resources through separately authorized validation; reconstruct the objective path before any scale or final fit request.'
    elif purposes=={translation}:
        code='RESOLVE_CURRENT_SOURCE_TRANSLATION'
        action='Use the exact current source-to-local translation request to resolve transaction-specific economics and evidence; it is not a whole-plan fit review.'
    else:
        code='FOLLOW_CURRENT_LOCAL_REVIEW_REQUESTS'
        action='Follow each exact pending request by its declared purpose; complete missing local declarations or translation rather than requesting premature final fit.'
    if actions:action+=' Also retain and follow already reviewed local paths and their existing holds.'
    i.update(next_action_code=code,next_action=action,next_action_review_requests=rows)


def attach(goal, proposals, state, result, ledger_sha256, *, retained_context=None,candidate_review_refs=None,plan_review_refs=None,receipt_recovery_manifest=None,work_receipt_recovery_manifest=None):
    if result['verdict']=='OUT_OF_SCOPE':
        return result
    packets=qualification.review_packets(state)
    by_name={p['candidate']:p for p in packets}
    # The exact ledger digest proves which bytes were evaluated, not that
    # they are the current protected coordinator's ledger. The coordinator
    # owns choosing the current snapshot; do not fetch on no exact ledger.
    if ledger_sha256 is None and candidate_review_refs:
        records,qualified=[{'status':'EXACT_LEDGER_REQUIRED','candidate_qualification_authenticated':False}],{}
    else:
        records,qualified=candidate_review_receipts(packets,candidate_review_refs)
    dispositions={r['candidate_packet_fingerprint']:r for r in records
                  if r.get('status') in ('AUTHENTICATED_PACKET_REVIEW_PASS','AUTHENTICATED_PACKET_REVIEW_REJECT','AUTHENTICATED_PACKET_REVIEW_NEEDS_EVIDENCE')}
    held_review_set=records if any(r.get('status') not in
        ('AUTHENTICATED_PACKET_REVIEW_PASS','AUTHENTICATED_PACKET_REVIEW_REJECT','AUTHENTICATED_PACKET_REVIEW_NEEDS_EVIDENCE')
        for r in records) else None
    rejected=sum(r['status']=='AUTHENTICATED_PACKET_REVIEW_REJECT' for r in dispositions.values())
    need_evidence=sum(r['status']=='AUTHENTICATED_PACKET_REVIEW_NEEDS_EVIDENCE' for r in dispositions.values())
    pending=len(packets)-len(dispositions)
    result['gb2_integration']={'protocol':PROTOCOL,'ledger_sha256':ledger_sha256,
        'review_packets':packets,'review_pending_count':pending,'authenticated_qualified_count':len(qualified),
        'authenticated_rejected_count':rejected,'authenticated_needs_evidence_count':need_evidence,
        'candidate_review_receipts':records,
        'construction_worksheets':[construction_worksheet(goal,result,p,ledger_sha256,
            disposition=dispositions.get(p['fingerprint']),held_review_set=held_review_set) for p in packets],
        'selected_plan':None,'status':'AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_AND_WHOLE_PLAN_PROOF' if qualified else 'NO_AUTHENTICATED_QUALIFIED_CANDIDATE',
        'authority':'GB2 dossiers are independent money research; packets pending review are not qualified opportunities or objective fit.',
        'next_action':('Bind the authenticated candidate to exact current local transaction receipts, validate feasibility, and authenticate a separate whole-plan review. No plan selected.' if qualified else
        'Authenticate independent review of a current packet, then bind every proposed term to the exact local transaction and independently validate objective fit.' if packets else
        'No current review-ready GB2 packet in the supplied ledger. Do not promote a proposal or infer economics from generic knowledge.')}
    if held_review_set is not None:
        result['gb2_integration']['candidate_review_reference_set_status']='HOLD_UNRESOLVED_PROTECTED_REVIEW_REFERENCE_SET'
        result['gb2_integration']['next_action']='Resolve the invalid, misaddressed or unavailable supplied review references and revalidate the complete current set, preserving all dispositions. Do not request plan approval.'
    if packets and not qualified and not pending:
        result['gb2_integration']['next_action']='No candidate PASS. Hold reviewed candidates; stop rejected packets and obtain missing candidate evidence before reviewing changed packets. Do not request plan approval.'
    # Structural guidance deliberately does not audit most alternatives when
    # the objective is incomplete or invalid. Preserve their exact submitted
    # addresses and independent GB2 holds without fabricating a financial
    # audit or silently treating discarded alternatives as absent.
    if isinstance(proposals,list) and objective_construction_blocked(result):
        audited_indices={item['index'] for item in result['proposals']}
        held=[]
        for index,proposal in enumerate(proposals):
            if index in audited_indices:continue
            link=binding_audit(goal,proposal,{},by_name,ledger_sha256,objective_blocked=True)
            if link['status']=='PACKET_NOT_CURRENT':
                link['current_candidate_hold']=current_candidate_hold(
                    proposal['gb2_binding'],state,by_name,ledger_sha256)
            held.append({'index':index,'proposal_sha256':fingerprint(proposal),
                         'audit_status':'NOT_AUDITED_OBJECTIVE_HOLD',
                         'objective_verdict':result['verdict'],'gb2_binding':link,
                         'commercially_supported':False,'execution_authorized':False})
        if held:
            result['gb2_integration']['objective_blocked_alternatives']=held
    targets=[]
    if isinstance(proposals,list):
        for item in result['proposals']:
            item['gb2_binding']=binding_audit(goal,proposals[item['index']],item,by_name,ledger_sha256,retained_context=retained_context,claims=state.get('claims',{}))
            link=item['gb2_binding']
            if link['status']=='PACKET_NOT_CURRENT':
                link['current_candidate_hold']=current_candidate_hold(
                    proposals[item['index']]['gb2_binding'],state,by_name,ledger_sha256)
            disposition=dispositions.get(link.get('packet_fingerprint'))
            # A scoped diagnostic is linked to the packet only, not a
            # source-to-local numeric reconciliation or fit target.
            linked=('objective_proposal_fingerprint' in link or 'work_at_risk_hold' in link or 'payer_route_hold' in link)
            if disposition and disposition['status']!='AUTHENTICATED_PACKET_REVIEW_PASS' and linked:
                is_rejected=disposition['status']=='AUTHENTICATED_PACKET_REVIEW_REJECT'
                link['plan_review_resolution']={'status':'HOLD_CANDIDATE_REJECTED' if is_rejected else 'HOLD_CANDIDATE_NEEDS_EVIDENCE',
                    'candidate_packet_fingerprint':link['packet_fingerprint'],'candidate_review_comment_id':disposition['comment_id'],
                    'candidate_review_receipt_sha256':fingerprint(disposition),
                    'next_action':'Stop this candidate-bound path; preserve contrary evidence and restart only on a revised independently reviewed packet.' if is_rejected else
                    'Recover the candidate-specific missing evidence from G1 before a new candidate review; no plan review dispatch.',
                    'evidence_verified':False,'independent_lineage_verified':False,'execution_authorized':False}
            verified=qualified.get(link.get('packet_fingerprint'))
            if verified and linked:
                link['candidate_qualification_authenticated']=True
                link['authenticated_candidate_review']=verified
                link['missing']=[x for x in link['missing'] if x!='authenticated independent candidate review']
                if 'work_at_risk_hold' in link:
                    link['plan_review_resolution']=link['work_at_risk_hold']
                if 'payer_route_hold' in link:
                    link['plan_review_resolution']=link['payer_route_hold']
                # Fit-review prerequisites intentionally remain independent,
                # source and receipt proof still absent. Never flip approval.
                request=link.get('objective_fit_review_request') or link.get('source_to_local_translation_request')
                if request:
                    target=protected_plan_review_request(request,verified)
                    link['protected_plan_review_request']=target
                    targets.append(target)
    # Only override the generic candidate next action if every qualified
    # packet has a local diagnostic path and no alternative qualified path
    # is currently linked. Do not suppress investigation of other proposals.
    qualified_links=[item['gb2_binding'] for item in result['proposals']
                     if item.get('gb2_binding',{}).get('packet_fingerprint') in qualified]
    if (qualified and not targets and qualified_links
            and {link['packet_fingerprint'] for link in qualified_links}==set(qualified)
            and all('work_at_risk_hold' in link or 'payer_route_hold' in link for link in qualified_links)):
        result['gb2_integration']['next_action']='Resolve or stop the exact current local diagnostic holds; no plan review dispatch until a complete auditable alternative is constructed. No plan selected.'
    review_records=protected_plan_review_receipts(targets,plan_review_refs,records)
    result['gb2_integration']['plan_review_receipts']=review_records
    if any(r.get('plan_review_set_status')=='HOLD_UNRESOLVED_PROTECTED_PLAN_REVIEW_REFERENCE_SET' for r in review_records):
        result['gb2_integration']['plan_review_reference_set_status']='HOLD_UNRESOLVED_PROTECTED_PLAN_REVIEW_REFERENCE_SET'
        result['gb2_integration']['next_action']='Resolve the invalid, misaddressed or unavailable supplied plan-review references and revalidate the complete current set, preserving all claims. Do not route external receipt work from a partial set.'
    by_target={r['protected_request_fingerprint']:r for r in review_records
               if r.get('status')=='AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED'}
    current_routes={}
    for item in result.get('proposals',[]):
        link=item.get('gb2_binding',{})
        target=link.get('protected_plan_review_request')
        if target and target['fingerprint'] in by_target:
            receipt=by_target[target['fingerprint']]
            route=plan_review_resolution(target,receipt)
            current_routes[target['fingerprint']]=(target,receipt,route)
    recovery_set,bindings=None,{}
    if receipt_recovery_manifest is not None:
        recovery_set,bindings=apply_current_receipt_recovery(current_routes,receipt_recovery_manifest)
        result['gb2_integration']['receipt_recovery_set']=recovery_set
        if recovery_set['status']=='HOLD_INVALID_RECEIPT_RECOVERY_SET':
            result['gb2_integration']['next_action']='Resolve the stale or invalid complete recovery address set against current protected reviews. No plan selected.'
    for item in result.get('proposals',[]):
        link=item.get('gb2_binding',{})
        target=link.get('protected_plan_review_request')
        if target and target['fingerprint'] in current_routes:
            _,receipt,core=current_routes[target['fingerprint']]
            route=dict(core)
            binding=bindings.get(target['fingerprint'])
            route['receipt_byte_binding']=binding if binding is not None else bind_plan_review_receipt_bytes(target,receipt,core,[])
            link['plan_review_resolution']=route
            if recovery_set is not None:
                link['whole_plan_review_preparation']=whole_plan_review_preparation(target,receipt,route,recovery_set)
    from work_event_receipts import apply_current_work_recovery
    apply_current_work_recovery(result,proposals,work_receipt_recovery_manifest)
    route_current_construction(result,qualified)
    if recovery_set is not None:
        i=result['gb2_integration']
        manifest=whole_plan_challenge_manifest(goal,proposals,result)
        if manifest['status']=='INDEPENDENT_WHOLE_OBJECTIVE_CHALLENGE_INPUT_ONLY':
            i.update(next_action_code='PREPARE_CURRENT_WHOLE_OBJECTIVE_TASK',
                next_action='Prepare the exact current whole-objective review request and private task (--gb1-whole-review-request --gb1-whole-review-task); independently challenge every alternative and no action. No plan selected or execution authorized.')
            # The action is part of the entire current result. Recompute the
            # manifest after adding it, never patch a signed/hash-bound result.
            manifest=whole_plan_challenge_manifest(goal,proposals,result)
        elif manifest['status']=='HOLD_UNREPRESENTED_AUTHENTICATED_CANDIDATE':
            i.update(next_action_code='ACCOUNT_FOR_UNREPRESENTED_QUALIFIED_CANDIDATES',
                next_action='Retain the existing ready local route. Include each named current authenticated candidate in the comparison using its exact scope and packet; an explicit incomplete held alternative is acceptable. Do not fabricate economics or repeat already-reviewed work.')
            manifest=whole_plan_challenge_manifest(goal,proposals,result)
        i['whole_plan_challenge_manifest']=manifest
    return result
