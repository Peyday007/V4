"""Four authenticated-workflow captured ZIPs supplied locally; controlled mutations only.
Run: python goal4_native_generation_attribution_replay.py SNAP1 SNAP2 SNAP3 FINAL
"""
import copy
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile
from goal4_native_generation_attribution import parse_report, read_report, merge_reports, duration

paths = [Path(x) for x in sys.argv[1:]]
assert len(paths) == 4
expected = ['ff7e3f5f9ff35dffdfa204282aa8ea07997c09154cd3d6ff5494c299976cc16c',
    'f0f06b01b0eea8a4984266b30883a2f746e1c7d582880b330d710615d2bfbd8b',
    '62b1b5a2e55f4f2b8de73b33951550d8ec7ac6dc46d745e1cd41fff99ceee1b6',
    'e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8']
reports = [read_report(p) for p in paths]
assert [r['hash'] for r in reports] == expected
single = merge_reports(reports[-1:]); paired = merge_reports(reports)
assert single['observed_closed_producer_generations'] == 6
assert single['closed_lease_occupancy_union_ms'] == 7283729
assert paired['observed_closed_producer_generations'] == 7
assert paired['closed_lease_occupancy_union_ms'] == 8032822
assert paired['observed_ready_to_claim_union_ms'] == 3425328
assert paired['recovered_prior_occupancy_ms'] == 749093
assert paired['unclassified_span_ms'] == 31862465
assert paired['expiry_to_ended_subset_ms'] == 2498867
assert paired['producer_span_ms'] == 43320615
assert paired['first_observed_producer_to_packet_complete_ms'] == 46071341
assert paired['packet_complete_to_observation_ms'] == 3078160
assert paired['terminal_tail']['producer_end_to_gap_authorization_ms'] == 2504884
assert paired['terminal_tail']['gap_to_complete_ms'] == 245842
assert paired['observed_closed_verifier_generations'] == 1
assert paired['model_inference_ms'] is paired['paid_cost'] is paired['qualified_candidate_count'] is None
assert paired == merge_reports(list(reversed(reports)) + reports)
assert merge_reports(reports[:2])['first_observed_producer_to_packet_complete_ms'] is None
assert merge_reports(reports[:2])['producer_span_basis'].endswith('NOT_TERMINAL')
assert duration([(0,10),(5,15),(20,21)]) == 16

passed = []
def rejects(name, fn):
    try: fn()
    except ValueError: passed.append(name)
    else: raise AssertionError(name+' failed open')

with ZipFile(paths[-1]) as z: body = z.read('closeout-report.txt').decode()
rejects('wrong marker revision', lambda: parse_report(body.replace('SERVING_REVISION 56b95c53e2ce08a266beea23020175855351e2ff','SERVING_REVISION '+ 'a'*40)))
rejects('missing producer line', lambda: parse_report(body.replace('producer queue receipts 6 shown','producer queue receipts 7 shown')))
rejects('expired before expiry', lambda: parse_report(body.replace('ended 2026-12-29T07:59:39.107Z outcome EXPIRED','ended 2026-12-29T07:33:39.107Z outcome EXPIRED')))
rejects('bad phase order', lambda: merge_reports(reports[:-1]+[parse_report(body.replace('10:00:34.887Z','10:02:30.887Z'))]))
rejects('conflicting observation', lambda: merge_reports(reports+[parse_report(body.replace('Commercial knowledge v1E —','Commercial knowledge v1E changed —'))]))
mut = copy.deepcopy(reports[-1]); mut['packet']='orc_other'
rejects('cross packet', lambda: merge_reports(reports[:-1]+[mut]))
mut = copy.deepcopy(reports[-1]); g=next(iter(mut['leases']));mut['leases'][g]['claimed']+=1
rejects('changed lease identity', lambda: merge_reports(reports[:-1]+[mut]))
mut=copy.deepcopy(reports[-1]);mut['omitted']=1
assert merge_reports(reports[:-1]+[mut])['producer_span_basis'].endswith('NOT_TERMINAL')
mut=copy.deepcopy(reports[-1]);mut['leases'].pop(next(iter(mut['leases'])))
assert merge_reports(reports[:-1]+[mut])['producer_span_basis'].endswith('NOT_TERMINAL')
print('PASS actual latest-only 6 -> cross-snapshot 7 generations; recovered 749093 ms; 4 report digests, idempotence, open/omitted/terminal bounds, overlap and 7 rejection controls:', ', '.join(passed))
