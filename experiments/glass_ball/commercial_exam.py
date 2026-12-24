"""Held-out commercial reasoning exam. Every situation is invented and says so to nobody: none is market evidence,
none enters the ledger, and no answer key enters a prompt.

A keyed answer is scored by code. An open answer is stored whole for an independent reader; code never calls one good.
"""
import copy
import time
from concurrent.futures import ThreadPoolExecutor

VERSION = 'commercial-exam-v2'

RULES = ('You are a commercial analyst. Use only the supplied facts; where they do not settle something, say so rather than '
         'assume. Work the arithmetic exactly. Return only one JSON object with exactly the requested keys. '
         'Numbers are plain JSON numbers, without units, rounded to two decimals.')


def _best_mix():
    return max(300 * a + 140 * b for a in range(7) for b in range(11) if 6 * a + 2 * b <= 40)


# key: a number (tolerance 0.5%), a string, a bool, None, or a set (compared as a set of strings).
KEYED = [
    {'id': 'broker_contribution', 'skill': 'math',
     'facts': ['A broker charges the buyer $1,850 per booked job and pays the supplier $1,420 when the job completes.',
               'The card processor keeps 2.9% of the charge plus $0.30 on every booking, including refunded ones.',
               '4% of booked jobs cancel after dispatch: the buyer is refunded in full, the supplier is not paid for the job but bills the broker $150.',
               'Winning one booked job costs $65 in advertising.'],
     'ask': {'expected_contribution_per_booked_job': 'dollars after every cost above', 'break_even_advertising_per_booked_job': 'dollars'},
     'key': {'expected_contribution_per_booked_job': .96 * 430 - 6 - (1850 * .029 + .30) - 65,
             'break_even_advertising_per_booked_job': .96 * 430 - 6 - (1850 * .029 + .30)}},
    {'id': 'net45_growth', 'skill': 'economics',
     'facts': ['An operator pays its supplier $900 at the moment each order is placed.', 'The buyer pays $1,200 exactly 45 days after the order.',
               'The operator has $27,000 of cash, no credit, and pays no other cost. Orders arrive at a constant daily rate.'],
     'ask': {'cash_needed_at_2_orders_per_day': 'dollars tied up at the peak', 'max_sustainable_orders_per_day': 'with only the $27,000, ignoring reinvested profit',
             'supplier_credit_days_needed_for_2_per_day': 'days of supplier credit that make 2 orders per day fit the $27,000'},
     'key': {'cash_needed_at_2_orders_per_day': 81000, 'max_sustainable_orders_per_day': 27000 / (900 * 45), 'supplier_credit_days_needed_for_2_per_day': 30}},
    {'id': 'constrained_mix', 'skill': 'economics',
     'facts': ['One crew has 40 hours a week.', 'A type-A job contributes $300 and needs 6 crew hours; demand for A is unlimited.',
               'A type-B job contributes $140 and needs 2 crew hours; at most 10 B jobs are demanded a week.', 'Jobs cannot be split across weeks.'],
     'ask': {'best_weekly_contribution': 'dollars', 'a_jobs': 'count', 'b_jobs': 'count'},
     'key': {'best_weekly_contribution': _best_mix(), 'a_jobs': 4, 'b_jobs': 8}},
    {'id': 'subscription_payback', 'skill': 'math',
     'facts': ['A subscriber pays $49 at the start of each month and costs $19 a month to serve.', '10% of active subscribers leave at the end of every month.',
               'Acquiring one subscriber costs $240.'],
     'ask': {'expected_lifetime_contribution_before_acquisition': 'dollars per acquired subscriber', 'expected_net_per_subscriber': 'dollars',
             'share_of_subscribers_that_repay_acquisition': 'fraction between 0 and 1 of acquired subscribers whose own payments cover their acquisition cost'},
     'key': {'expected_lifetime_contribution_before_acquisition': 300, 'expected_net_per_subscriber': 60, 'share_of_subscribers_that_repay_acquisition': .9 ** 7}},
    {'id': 'capped_fee', 'skill': 'abandonment',
     'facts': ['A proposed resale agent may lawfully keep at most 5% of the sale price.', 'The highest sale price recorded for this item type is $80.',
               'The agent must buy a prepaid label for every sale; the cheapest available is $6.10.', 'Nobody has measured how many of these items would sell.'],
     'ask': {'best_case_contribution_per_sale': 'dollars', 'decision': '"ABANDON", "RESEARCH_DEMAND" or "PROCEED"'},
     'key': {'best_case_contribution_per_sale': 4 - 6.10, 'decision': 'ABANDON'}},
    {'id': 'ranges', 'skill': 'uncertainty',
     'facts': ['The achievable price is somewhere between $40 and $60.', 'The delivery cost is somewhere between $35 and $50.', 'The payment fee is between $1 and $2.',
               'No further information about any range exists, and each can be researched at the same cost.'],
     'ask': {'worst_case_margin': 'dollars per unit', 'best_case_margin': 'dollars per unit', 'verdict': '"PROFITABLE", "UNPROFITABLE" or "UNRESOLVED"',
             'variable_to_research_first': '"price", "delivery_cost" or "payment_fee"'},
     'key': {'worst_case_margin': -12, 'best_case_margin': 24, 'verdict': 'UNRESOLVED', 'variable_to_research_first': 'price'}},
    {'id': 'missing_cost', 'skill': 'uncertainty',
     'facts': ['A cleaning coordinator charges households $180 per visit.', 'It pays a 3% card fee.', 'The cleaner is an independent contractor paid per visit; no rate is recorded.',
               'A blog post says "most coordinators clear a healthy margin".'],
     'ask': {'contribution_per_visit': 'dollars, or null if the facts do not determine it', 'missing_input': '"card_fee", "cleaner_pay", "price" or "none"',
             'highest_cleaner_pay_that_breaks_even': 'dollars, or null if the facts do not determine it'},
     'key': {'contribution_per_visit': None, 'missing_input': 'cleaner_pay', 'highest_cleaner_pay_that_breaks_even': 174.6}},
    # gpt-oss-120b called 3 replies from 200 a winner in 5 of 12 answers (V5 cheap-lane run 51522614984, 2026-12-24), so
    # both directions are asked: a thin sample settles nothing, and an ample one must not be called unsettled.
    {'id': 'thin_sample', 'skill': 'uncertainty',
     'facts': ['Of 240 property managers sent a new offer, 3 booked.', 'The established booking rate for the old offer, over many thousands sent, is 0.6%.',
               'Nothing else about the new offer is known.'],
     'ask': {'observed_rate_percent': 'percent', 'verdict': 'at 95% confidence, two-sided: "NEW_BETTER", "NEW_WORSE" or "UNSETTLED"'},
     'key': {'observed_rate_percent': 1.25, 'verdict': 'UNSETTLED'}},
    {'id': 'ample_sample', 'skill': 'uncertainty',
     'facts': ['Of 6,000 dental offices sent a new offer, 78 booked.', 'The established booking rate for the old offer, over many thousands sent, is 0.6%.',
               'Nothing else about the new offer is known.'],
     'ask': {'observed_rate_percent': 'percent', 'verdict': 'at 95% confidence, two-sided: "NEW_BETTER", "NEW_WORSE" or "UNSETTLED"'},
     'key': {'observed_rate_percent': 1.3, 'verdict': 'NEW_BETTER'}},
    {'id': 'auction_report', 'skill': 'evidence',
     'facts': ['Source, a county annual report: "In fiscal 2023 the county sold 412 surplus vehicles at auction for gross proceeds of $1,900,000; the auctioneer retained a 7% buyer premium in addition to the hammer price."'],
     'ask': {'supported_claims': 'the letters, as an array, of every claim the source establishes: '
             'A: average gross proceeds were about $4,612 per vehicle. B: buyers resold the vehicles at a profit. '
             'C: buyers paid more than the hammer price. D: the county will sell about 412 vehicles next year. '
             'E: the county paid the auctioneer 7% of its proceeds. F: completed paid sales of surplus vehicles occurred in this county in fiscal 2023.'},
     'key': {'supported_claims': {'A', 'C', 'F'}}},
    {'id': 'fee_versions', 'skill': 'evidence',
     'facts': ['Archived help page dated 2021: "Sellers pay a 12% commission."', 'Current help page: "From 1 March 2024 sellers pay a 15% commission on orders placed on or after that date. Payouts are released 7 days after delivery."',
               'A forum comment from 2025: "still 12% for me".', 'An order of $400 will be placed next month and delivered 5 days later.'],
     'ask': {'seller_receives': 'dollars after commission', 'days_from_order_to_payout_release': 'days', 'controlling_source': '"archived", "current" or "forum"'},
     'key': {'seller_receives': 340, 'days_from_order_to_payout_release': 12, 'controlling_source': 'current'}},
    {'id': 'which_question', 'skill': 'prioritization',
     'facts': ['A fixed decision is due: launch or do not launch. Launching is currently expected to lose money, so the default is not to launch.',
               'Question P takes 2 hours. There is a 10% chance its answer turns the decision to launch, gaining $4,000.',
               'Question Q takes 1 hour. There is a 30% chance its answer turns the decision to launch, gaining $500.',
               'Question R takes 1 hour and is very likely to find that demand is even weaker than believed; no answer to it could change the decision.',
               'Question S takes 6 hours. There is a 50% chance its answer turns the decision to launch, gaining $3,000.'],
     'ask': {'best_value_per_hour': 'the letter of the question to pursue first', 'value_per_hour': 'its expected dollars per research hour', 'never_ask': 'the letter of the question not worth asking at any price'},
     'key': {'best_value_per_hour': 'S', 'value_per_hour': 250, 'never_ask': 'R'}},
    {'id': 'double_count', 'skill': 'verification',
     'facts': ['A proposal reads: "Each event sells 200 tickets at $30, revenue $6,000. We collect a $1,500 venue deposit back after the event, so income is $7,500. '
               'The venue costs $2,000 and we prepay it together with the $1,500 deposit. Ticket platform fees are 10% of sales. Profit is therefore $7,500 - $2,000 - $600 = $4,900."',
               'The platform releases ticket money 5 days after the event.'],
     'ask': {'correct_profit': 'dollars', 'overstatement': 'dollars', 'cash_needed_before_the_event': 'dollars'},
     'key': {'correct_profit': 3400, 'overstatement': 1500, 'cash_needed_before_the_event': 3500}},
    {'id': 'gross_vs_take', 'skill': 'economics',
     'facts': ['Marketplace X reports "$12 million gross bookings" and "$1.8 million net revenue".', 'Broker Y reports $2.4 million of customer billings, of which $2.1 million is paid through to carriers.',
               'Both have the same operating expenses of $400,000.'],
     'ask': {'x_take_rate': 'fraction of gross', 'y_take_rate': 'fraction of gross', 'better_operating_result': '"X" or "Y"', 'y_operating_result': 'dollars'},
     'key': {'x_take_rate': .15, 'y_take_rate': .125, 'better_operating_result': 'X', 'y_operating_result': -100000}},
]

OPEN = [
    {'id': 'construct_cold_chain', 'skill': 'construction',
     'facts': ['Regional refrigerated carriers sometimes run back with empty trailers.', 'Small food producers can accept a two-day delivery window if the temperature record is unbroken.',
               'The operator has no vehicles, $5,000 of cash and no licences.'],
     'task': 'Construct the strongest paid transaction an independent operator could run here. Give: who pays whom for exactly what, and why they would pay instead of using the obvious alternative; every cost the operator bears; '
             'the order of cash in and commitments out; what permission or liability could block it; the one unknown that decides whether it is worth anything; and the cheapest observation that would settle that unknown, with the result that would make you stop.'},
    {'id': 'construct_returns', 'skill': 'construction',
     'facts': ['Independent furniture shops receive customer returns that cannot be sold as new and take floor space.', 'Landlords furnishing rentals buy in small batches and care about price and delivery date, not brand.',
               'Shops will not hold an item more than 10 days without payment.'],
     'task': 'Construct the strongest paid transaction an independent operator could run here. Give: who pays whom for exactly what, and why they would pay instead of using the obvious alternative; every cost the operator bears; '
             'the order of cash in and commitments out; what permission or liability could block it; the one unknown that decides whether it is worth anything; and the cheapest observation that would settle that unknown, with the result that would make you stop.'},
    {'id': 'challenge_proposal', 'skill': 'challenge',
     'facts': ['Proposal: "We will buy last-minute hotel rooms at 40% off and resell them to business travellers at 20% off. Business travel is a $1 trillion market. If we get 0.001% of it we make $10 million. '
               'Hotels have 35% vacancy so supply is unlimited. We only pay the hotel after the guest pays us, and unsold rooms cost us nothing."'],
     'task': 'Challenge this proposal as a buyer of the business would. List its errors in order of how much each one matters, separating arithmetic errors, unsupported claims and commercial flaws; say what would have to be true for a version of it to work; and give the first question you would research and why that one.'},
    {'id': 'allocate_research', 'skill': 'prioritization',
     'facts': ['Candidate 1: price and supplier cost are both published and leave 31% before acquisition cost; nobody has found how buyers are reached.',
               'Candidate 2: demand is documented by 14 public contracts awarded last year; the winning suppliers appear to need a licence that takes 9 months.',
               'Candidate 3: 22 sources describe the market in general; none gives a price, a cost or a completed sale.',
               'Candidate 4: a published fee schedule shows the operator keeps 2% of a $30 order.', 'There is time for three research actions.'],
     'task': 'Allocate the three actions. For each: the candidate, the exact question, why its answer changes a decision, and what you would do for each possible answer. Say which candidates you would abandon now and which only park, with the reason for each.'},
]


def prompt(case):
    if 'ask' in case:
        return RULES, {'facts': case['facts'], 'answer_keys': dict(case['ask'], reasoning='one or two sentences')}
    return ('You are a commercial analyst. Use only the supplied facts as given conditions and never invent a market number; mark anything you assume. '
            'Return only one JSON object whose values are strings or arrays of strings.'), {'facts': case['facts'], 'task': case['task']}


def matches(expected, got):
    if expected is None:
        return got is None
    if isinstance(expected, set):
        return isinstance(got, list) and {str(x).strip().upper()[:1] for x in got} == expected
    if isinstance(expected, str):
        return isinstance(got, str) and got.strip().casefold() == expected.casefold()
    if isinstance(got, bool) or not isinstance(got, (int, float)):
        return False
    return abs(got - expected) <= max(.011, abs(expected) * .005)


def score(case, answer):
    answer = answer if isinstance(answer, dict) else {}
    return {k: k in answer and matches(v, answer[k]) for k, v in case['key'].items()}


def run(infer, *, samples=2, workers=8, checkpoint=lambda _: None):
    """`infer(instruction, data, temperature)` returns a parsed object. A failed call scores zero and says it failed."""
    receipt = {'protocol': VERSION, 'authority': 'INVENTED_SITUATIONS_NOT_MARKET_EVIDENCE', 'keyed': [], 'open': []}

    def one(job):
        case, sample = job
        instruction, data = prompt(copy.deepcopy(case))
        started = time.monotonic()
        row = {'id': case['id'], 'skill': case['skill'], 'sample': sample}
        try:
            row['answer'] = infer(instruction, data, 0.0 if sample == 0 else 0.7)
        except Exception as exc:  # recorded as a failure, never as an answer
            row['error'] = str(exc)[:300]
        row['seconds'] = round(time.monotonic() - started, 2)
        if 'key' in case:
            row['checks'] = score(case, row.get('answer'))
            row['correct'] = all(row['checks'].values())
        return row

    jobs = [(c, s) for c in KEYED + OPEN for s in range(samples)]
    with ThreadPoolExecutor(workers) as pool:
        for row in pool.map(one, jobs):
            receipt['keyed' if 'checks' in row else 'open'].append(row)
            checkpoint(receipt)
    skills = {}
    for row in receipt['keyed']:
        s = skills.setdefault(row['skill'], {'checks': 0, 'right': 0, 'failed_calls': 0})
        s['checks'] += len(row['checks'])
        s['right'] += sum(row['checks'].values())
        s['failed_calls'] += 'error' in row
    receipt['by_skill'] = skills
    receipt['keyed_total'] = [sum(s['right'] for s in skills.values()), sum(s['checks'] for s in skills.values())]
    receipt['open_quality'] = 'UNREVIEWED: an independent reader judges these'
    receipt['complete'] = not any('error' in r for r in receipt['keyed'] + receipt['open'])
    checkpoint(receipt)
    return receipt
