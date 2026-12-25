"""Replay a curated free-work triage on the exact preserved G1 run, not a reviewer.
Paraphrases describe the source's stated terms only, not actual paid demand.
Inputs are retained protected artifacts; this is not new authorization.
Run with focus, request, response and summary JSON paths in that order.
"""
import json
import sys
from pathlib import Path
from exclusive_task_review import stage, fingerprint

# Each observation binds to the independently reviewed question/hash, never
# to a different payer or a new numeric model. Questions are the next cheap
# decisions, not an exhaustive research assignment or automatic rejection.
ROUTES = {
    'certified_skill_transfer_platform': (
        ['1fe1faa1dd|Training-suite minimum $3k/year; $5/user/month annual billing plus $1k implementation; not the hands-on mentor offer.'],
        ['Compare contracted mentoring subscription with training-suite alternative','Hold if matched buyer scope/capacity cannot be evidenced'],
        'Find actual buyer requirement, mentor labor/availability and competing hands-on program terms; do not infer willingness to pay from LMS list price.'),
    'consignment_risk_transfer': (
        ['77f42558fa|One shop advertises consignor 65% of agreed sale price.','9185c05a41|Another shop advertises 50% to consignor after sale.'],
        ['Store-held consignment','In-home consignment without operator storage'],
        'Match operator contract, sold-price evidence, paid transport/storage, damage/returns and remittance; do not combine two shops or assume listed sofas sell.'),
    'underutilized_specialized_equipment_sharing': (
        ['710ff362d8|Source charges delivery and pickup on top of base rental.'],
        ['Owner-to-renter sharing','Direct delivered rental'],
        'Resolve three-day same-lift base and roundtrip delivery/waiver quote, owner permission and responsibility; utilization/demand unproven.'),
    'tool_sharing_with_guaranteed_payment_for_logistics': (
        ['a1c0297373|Breaker attachment alone $200/day with compatible machine; loader delivery/collection $150 inside 30-minute area.','f02d1e7dc0|Another estimate excludes sales tax, delivery and other fees.'],
        ['Attachment-only direct rental','Complete loader/attachment/transport arrangement'],
        'Obtain same-transaction machine compatibility, loader/operator, delivery and risk costs; verify contract and net-30 payer before guarantee.'),
    'freight_brokerage': (
        ['791253e0b8|One funding provider advertises 2.25–3% per 30 days.','c18344492f|Another financing description requires invoices and signed PODs for delivery/billing review.'],
        ['Broker paying carrier before collection','Use contractually matched factoring/quick-pay terms'],
        'Recover same-scenario gross margin/payroll/overhead and exact factoring basis/recourse; actual shipper-carrier terms, licensing and acquisition remain open. Do not combine unrelated per-load models.'),
    'independent_service_delivery': (
        ['6963654f65|MovingHelp charges a 15% marketplace share of customer payment.','816475d498|Customer code releases prepaid funds after job completion.'],
        ['Registered service provider delivers labor','Independent coordinator only if platform permits that role'],
        'Replace TaskRabbit rate proxy with matched MovingHelp booking price, operator eligibility, labor, cancellations and payout timing. 85% conditional provider share is not cleared net.'),
    'franchise_brokerage': (
        ['5bfbb546de|Named program says independent brokers may earn franchisor-paid referral fees upon awarded franchise.'],
        ['Join exact franchise referral program','Hold or compare a different verified contract separately'],
        'Verify program eligibility and amount/timing for the same award and territory, conversion cycle and clawbacks; no payout inferred from another operator.'),
    'equipment_rental_intermediation': (
        ['6816c74e84|ShareGrid rentals require a coverage type; several options exist.','9fa3357fb9|Owners need not carry insurance merely to list gear.'],
        ['Rent assets legitimately controlled by owner','Intermediary listing only if expressly permitted'],
        'Confirm right to list third-party equipment, same gear hold/coverage/deductible and fees/payout terms, utilization and loss responsibility.'),
    'furniture_assembly_services': (
        ['5731ee6021|Taskrabbit assistants must be registered and follow identity rules.','9c87b6affd|Additional personnel require advance customer approval in task chat.'],
        ['Registered worker performs jobs','Permitted team with advance customer consent'],
        'Match booking price, allowable assistant arrangements, worker wages/insurance, approval friction and exact payout; no unapproved labor-broker assumption.'),
    'recurring_residential_cleaning': (
        ['d70b692e19|Named provider advertises 10% commission after each completed referred cleaning.'],
        ['Provider affiliate/referral program (outside existing owner scope)','Genuine independent contracted coordination or direct service'],
        'Preserve advertised provider referral evidence as excluded owner scope; investigate only a distinct independently negotiated coordination/service contract, matched fee, fulfillment, paid retention and acquisition.'),
    'fire_extinguisher_inspection_refill': (
        ['7d311cc609|One provider says routine 5–10-unit inspection visit $175–$300.'],
        ['Routine inspection only','Separately triggered refill/other work when required'],
        'Confirm licensed operator access and matched scope, separate recharge incidence, actual price and labor/travel/parts; no universal refill assumption.'),
    'access_control_system_install': (
        ['77b0b7d1f6|New cloud-managed professional install $3k–$4k per door plus $10–$30 per door/month software.'],
        ['New hardware install','Existing hardware takeover if compatible'],
        'Match ten-door project configuration, access/permissions, parts, labor, recurring licensing and actual buyer contract; price is not margin.'),
    'security_camera_install': (
        ['396a61da05|Provider excludes enterprise VMS, special cameras, lifts and trenching.','d62bcc914c|A different provider advertises $3k–$7.5k typical 4–8-camera office/retail system.'],
        ['Standard package','Complex install separately scoped'],
        'Match camera count, wiring/network and exclusions plus legitimate installation rights and subcontractor quote; do not use all-in headline as operator margin.'),
    'restaurant_hood_cleaning_coordination': (
        ['1c8ed2fb48|Direct provider starts at $540 one hood/fan or $640 two.'],
        ['Direct certified cleaning','Separate coordination if buyer value and subcontract terms support it'],
        'Match hood/fan and duct scope, certified fulfillment, recurring interval, actual buyer acquisition and coordinator compensation.'),
    'solar_panel_cleaning': (
        ['99285f8cc3|Commercial service starts at $1.65 per panel; site factors alter cost.'],
        ['Direct utility-scale cleaning','Subcontract/coordination'],
        'Check 5,000-panel volume tier, water, site access, safety/mobilization and labor; headline start not a contracted 5,000-panel price.'),
    'kiosk_touch_screen_installation': (
        ['1ccb06cb16|Advertised package includes one year cloud CMS licence.'],
        ['Configured hardware package','Turnkey installation with independently priced service'],
        'Match exact screen/player/enclosure/CMS bundle, freight/installation and renewal; quote buyer price and obligations separately.'),
    'lab_equipment_calibration': (
        ['eee3f1b96a|Lab explains quotes vary by accredited scope, points, records, adjustment, pickup/delivery and turnaround.'],
        ['Direct accredited lab','Coordination within exact accredited scope'],
        'Match instrument list, accredited scope, actual quotes, logistics/turnaround and contractual liability; distinguish sales fee from full calibration invoice.'),
    'backflow_device_testing': (
        ['87f81d47da|Advertised $90/device starting annual test; portfolio pricing at 10+ devices.'],
        ['Direct certified testing','Portfolio coordination with actual wholesale terms'],
        'Verify jurisdiction certification, device/access/portfolio terms and actual contractor price, report and failed-test remediation; demand unproven.'),
    'grease_trap_quarterly_cleaning': (
        ['03cdb32064|Direct restaurant pumping roughly $0.40/gallon measured by manifest.','36d5d4869c|Separate listing says line total includes pump-out and permitted disposal fee.'],
        ['Direct pumping price/fulfillment','Hauler contract plus separately justified coordination fee'],
        'Compare same location/volume and included pump-out/disposal; no subtraction of unrelated tipping price. Confirm licensed disposal/manifest and customer terms.'),
    'sprinkler_system_flow_test': (
        ['325594ca23|Advertised starting price assumes normal hours and standard devices/risers.'],
        ['Direct compliant testing','Portfolio schedule/report arrangement if permitted'],
        'Obtain exact riser/device scope, local certification, normal-hours price and correction obligations, then matched payer/contract.'),
    'emergency_generator_monthly_test': (
        ['8debac7fc9|Load bank testing applies an artificial electrical load to a generator.'],
        ['Routine monthly exercise','Load-bank test if exact applicable requirement calls for it'],
        'Verify applicable hospital requirement and generator configuration before pricing, qualified labor/equipment and required report.'),
    'venue_rental_coordination': (
        ['10919067f6|One program pays within 30 days after completed event and final payment.','ea7d1287fd|Another pays commission as client payments are collected.'],
        ['Genuine independent event brokerage if eligible','Provider affiliate program (excluded owner scope)'],
        'Preserve provider affiliate terms as out of scope; determine whether a genuine independently negotiated event-broker contract exists. Match each contract, payment timing, cancellation, attribution and paid acquisition separately.'),
    'junk_removal_coordination': (
        ['00dfc3980f|Marketplace advertises average worker earnings $72 for 1–3 items.','7d74847360|Another marketplace connects buyers and independent haul companies through quote comparison.'],
        ['Direct licensed hauler','Separate coordinator with proven buyer or hauler fee'],
        'Match one dresser retail price, actual hauler payout/disposal/load costs and permissions; worker earnings across mixed jobs not buyer price.'),
    'commercial_hvac_filter_replacement': (
        ['f2c62ff728|Direct provider advertises $3.75 per additional filter including inspection, labor and materials.'],
        ['Direct all-inclusive changeout','Multi-site route coordination or delivery'],
        'Verify minimum/base and exact twelve 20x20x2 filters, exclusions and territory; obtain same-visit filter/worker/travel cost and buyer terms.'),
    'septic_tank_pumping_service': (
        ['1e2b983ec7|Provider starts pumping at $325 subject to size/access/condition.','6f54b02b30|Separate direct service states disposal/fuel/weekend surcharges absent.','6fe49dce60|Third advertised pump-out starts at $299.'],
        ['Licensed pump truck operator','Referral or coordination under matched actual agreement'],
        'Retain all three sources, including previously omitted packet; compare exact 1000-gallon service, access/disposal, truck capital, license, routes and operator compensation.'),
    'window_replacement': (
        ['49eb1de3a8|Installer confirms installation warranty terms.','f52d405c5e|Provider includes product and its identified standard installation scope.'],
        ['Material-only supply','Same Marvin collection installed with explicit warranty/scope'],
        'Match material/installation configurations, quantities, warranty, permits and site terms before testing prior negative economics.'),
    'water_heater_flush': (
        ['587ad8a9e8|One provider quotes $99–$150 standard tank flush plus safety inspection.','6a2a3dca15|Another provider advertises $129 flush for sediment removal.','8d5617442d|Another quotes $100–$200 standard annual maintenance, not necessarily flush only.'],
        ['Residential flush','Matched apartment portfolio service'],
        'Retain all three sources including omitted packet; establish exact 50-gallon route/scope, materials/travel/labor and property-manager contract, not generic residential revenue.'),
    'business_license_renewal_assistance': (
        ['3335f4eed5|Professional service advertises business-license renewal $169–$199.'],
        ['Owner self-files exact applicable renewal','Authorized professional assistance where filing is actually required'],
        'Verify actual Austin coffee-shop annual permit/license and official fee, authority to file and exclusions. Generic advertised renewal rate not matched Austin demand.'),
    'septic_system_inspection_coordination': (
        ['c4ac895c01|Inspection service schedules independent septic inspector; client pays inspector directly.'],
        ['Direct inspector booking','Independent scheduler only if separate compensation established'],
        'Verify actual jurisdiction inspection frequency, scheduler revenue and legal/report responsibilities; full inspector invoice not coordinator revenue.'),
}
def replay(focus, request, response, summary):
    expected = ('1acecba44585c2a87a8d0a47e22f07c09bcea0504b779fd4abb77af76d77bc54', '99ade488bc2eb471e26da38972d59db7912e47c613c387bd5b922677bd63936f', '1c5f30c461b2b497f29c1e6c5d1816c571301cd98934c93c302ac628720814a4', '56f5d651020d33df67c390efbb49cf2767727f9411801da0f67c2b264f47908f')
    if tuple(fingerprint(x) for x in (focus,request,response,summary)) != expected:
        raise ValueError('not the exact preserved run artifacts')
    packet = stage(focus, request, response, summary, {})
    proposed = {}
    receipt = {}
    for item in packet['items']:
        name = item['candidate']
        sources = item['reviewed_source_receipts']
        if not sources:
            if name in ROUTES:
                raise ValueError('curated source disappeared: '+name)
            receipt[name] = {'route':'FREE_SOURCE_OR_SCOPE_RECOVERY',
                             'reason':'No accepted matched quote; preserve original question',
                             'unanswered_source_ids':item['unanswered_source_question_ids']}
            continue
        observations, alternatives, next_question = ROUTES[name]
        bound = {r['question_id'][:10]:r for r in sources}
        if len(bound)!=len(sources):
            raise ValueError('ambiguous prefix')
        facts=[]
        for observation in observations:
            prefix, text=observation.split('|',1)
            r=bound[prefix]
            facts.append({'question_id':r['question_id'],'quote_sha256':r['quote_sha256'],
                          'finding':text,'role':'USED'})
        if {x['question_id'] for x in facts}!={r['question_id'] for r in sources}:
            raise ValueError('unaccounted accepted source: '+name)
        ids=[x['question_id'] for x in facts]
        first=sources[0]
        proposed[name]={'buyer':first['buyer'],'transaction':first['transaction'],
            'focus_question':item['focus_question'],'decision_options':alternatives,
            'required_output':'Source-bound commercial comparison with unresolved constraints retained',
            'why_not_free':'No exclusive paid judgment justified until cheap factual prerequisites are resolved.',
            'literal_facts':facts,
            'prerequisites':[
                {'name':'scope','status':'MISSING','source_question_ids':ids,'result':'Question scope is bound; transaction comparability of advertised offer to own operating terms not yet independently established.'},
                {'name':'literal_fact_extraction','status':'SATISFIED','source_question_ids':ids,'result':'All admitted quote observations paraphrased and bound; full-page/additional facts not automatically verified.'},
                {'name':'deterministic_calculation','status':'MISSING','source_question_ids':ids,'result':'Matched own economics and outstanding cost/cash terms not proved; do not impute missing inputs.'},
                {'name':'decision_prerequisites','status':'MISSING','source_question_ids':ids,'result':'Objective-fit and demand/access/fulfillment prerequisites remain unresolved.'}],
            'unresolved':[{'kind':'FREE_FACT','question':next_question,'decision_effect':'Could change mechanism viability or ranking; complete available cheap evidence before judgment.'}],
            'unaccepted_source_dispositions':[{'question_id':q,'status':'UNRESOLVED','reason':'Not independently accepted; scope and materiality must remain explicit.'} for q in item['unanswered_source_question_ids']]}
        receipt[name]={'source_observations':[dict(f,source_sha256=bound[f['question_id'][:10]]['source_sha256'],
                                  source_url=bound[f['question_id'][:10]]['source_url']) for f in facts],
                       'decision_options':alternatives,'next_free_research':next_question,
                       'unanswered_source_ids':item['unanswered_source_question_ids']}
    if set(proposed)!=set(ROUTES):
        raise ValueError('unexpected focus set')
    staged=stage(focus,request,response,summary,proposed)
    # Do not publish page bodies or full quote-bearing task packet.
    for item in staged['items']:
        receipt[item['candidate']].update(task_id=item['task_id'],route=item['route'],deferred_reasons=item['deferred_reasons'])
    return {'authority':'CURATED_LITERAL_OBSERVATIONS_AND_FREE_RESEARCH_ONLY_NOT_INDEPENDENT_QUALIFICATION_OR_PAID_ADMISSION',
            'context':staged['context'],'source_request_fingerprint':staged['source_request_fingerprint'],
            'source_response_fingerprint':staged['source_response_fingerprint'],'source_summary_fingerprint':staged['source_summary_fingerprint'],
            'focus_fingerprint':staged['focus_fingerprint'],'staged_packet_fingerprint':fingerprint(staged),
            'counts':dict(staged['counts'],observations=sum(len(x.get('source_observations',[])) for x in receipt.values()),explicit_prerequisite_packets=len(proposed)),
            'records':receipt,'outside_focus':staged['outside_focus'],
            'commercial_qualification':False,'rental_authorized':False}

if __name__=='__main__':
    result=replay(*(json.loads(Path(x).read_text()) for x in sys.argv[1:]))
    print(json.dumps(result,indent=2,ensure_ascii=False))
