"""Offline native closeout timing: retain observed generations across reports.
No network/model calls. Receipt-marker consistency is not authentication, and
lease occupancy is not inference or billable time. Missing history stays unknown.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

TS = r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z'
TOKEN = r'\S+'


def ms(value):
    if value == '—':
        return None
    if not re.fullmatch(TS, value):
        raise ValueError('invalid receipt timestamp: ' + value)
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    return int(dt.timestamp()) * 1000 + dt.microsecond // 1000


def one(pattern, body):
    matches = re.findall(pattern, body, flags=re.M)
    if len(matches) != 1:
        raise ValueError('expected exactly one receipt field: ' + pattern)
    return matches[0]


def parse_report(body):
    rev = one(r'^SERVING_REVISION ([a-f0-9]{40})$', body)
    packet = one(r'^  id +([^\s]+)$', body)
    key, marker_rev, marker_packet, run, attempt = one(
        r'^CLOSEOUT-OBSERVATION: OK key=([a-f0-9]{64}) revision=([a-f0-9]{40}) packet=(\S+) run=(\d+) attempt=(\d+)$', body)
    if (rev, packet) != (marker_rev, marker_packet):
        raise ValueError('observation marker does not bind packet/revision')
    status = one(r'^  status +([A-Z_]+) +pass .*$', body)
    complete = ms(one(r'^  completed +([^\s]+)$', body))
    shown, omitted, live_omitted, sample = one(
        rf'^      producer queue receipts (\d+) shown, (\d+) omitted \((\d+) live omitted\) · sampled ({TS})$', body)
    sample = ms(sample)
    if complete is not None and complete > sample:
        raise ValueError('completion after sample')
    if (complete is not None) != (status in ('COMPLETE', 'COMPLETE_WITH_GAPS')):
        raise ValueError('terminal marker inconsistent')
    producers, leases = {}, {}
    current = None
    for line in body.splitlines():
        q = re.fullmatch(rf'      producer queue (\S+) (\S+) · queue ready (yes|no) · created ({TS}) · available ({TS})', line)
        if q:
            item, state, ready, created, available = q.groups()
            if item in producers:
                raise ValueError('duplicate producer item')
            c, a = ms(created), ms(available)
            if not c <= a or c > sample or (ready == 'yes' and a > sample):
                raise ValueError('invalid producer chronology')
            producers[item] = dict(state=state, created=c, available=a, ready=ready == 'yes')
        header = re.match(r'^      (producer|verifier) lease (\S+) item generation (\d+) · ', line)
        if header:
            if current is not None:
                raise ValueError('missing latest lease row')
            current = header.groups()
            continue
        if line.startswith('        latest lease generation '):
            if current is None:
                raise ValueError('unbound lease row')
            row = re.fullmatch(r'        latest lease generation (\d+) worker (\S+) claimed (\S+) · heartbeat (\S+) count (\d+) expires (\S+) · ended (\S+) outcome (\S+)', line)
            if not row:
                raise ValueError('invalid lease row')
            kind, item, item_gen = current
            gen, worker, claimed, heartbeat, n, expires, ended, outcome = row.groups()
            current = None
            ident = kind, item, int(gen)
            c, h, e, end = map(ms, (claimed, heartbeat, expires, ended))
            if ident in leases or int(gen) > int(item_gen) or not c <= sample or not c <= e or (h is not None and not c <= h <= min(e, sample)) or (end is not None and not c <= end <= sample) or (end is None) != (outcome == '—'):
                raise ValueError('invalid or duplicate lease generation')
            if outcome == 'EXPIRED' and end < e:
                raise ValueError('expired before expiry')
            leases[ident] = dict(worker=worker, claimed=c, heartbeat=h, heartbeat_count=int(n), expires=e, ended=end, outcome=outcome)
    if current is not None or int(shown) != len(producers) or any(k[0] == 'producer' and k[1] not in producers for k in leases):
        raise ValueError('incomplete producer receipt framing')
    if int(live_omitted) > int(omitted):
        raise ValueError('inconsistent omissions')
    for k, v in leases.items():
        if k[0] == 'producer' and v['claimed'] < producers[k[1]]['created']:
            raise ValueError('lease before item creation')
    gap = re.search(r'^  gap policy +RECORD_GAPS — by \S+ at (' + TS + r')$', body, re.M)
    phase = {name: ms(t) for name, t in re.findall(r'^      (SYNTHESIS|PRIMARY|ADVERSARIAL|JUDGE) +(?:\(author\) +)?COMPLETE +attempt \d+ (' + TS + r')$', body, re.M)}
    return dict(packet=packet, revision=rev, run=run, attempt=attempt, key=key,
                hash=hashlib.sha256(body.encode()).hexdigest(), sample=sample, complete=complete,
                status=status, producers=producers, leases=leases, omitted=int(omitted),
                gap=ms(gap.group(1)) if gap else None, phases=phase)


def union(intervals):
    out = []
    for a, b in sorted(intervals):
        if b < a:
            raise ValueError('negative interval')
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out


def duration(intervals):
    return sum(b-a for a, b in union(intervals))


def merge_reports(reports):
    # Duplicate downloads are idempotent. Same observation identity with different
    # content is an error; snapshots cannot be stitched across packets.
    unique = {}
    for r in reports:
        identity = r['run'], r['attempt']
        if identity in unique and unique[identity]['hash'] != r['hash']:
            raise ValueError('conflicting observation content')
        unique[identity] = r
    rs = sorted(unique.values(), key=lambda r: r['sample'])
    if not rs or len({r['packet'] for r in rs}) != 1 or len({r['sample'] for r in rs}) != len(rs):
        raise ValueError('missing, cross-packet or ambiguous observations')
    items, generations, ready = {}, {}, {}
    for r in rs:
        for item, p in r['producers'].items():
            if item in items and items[item]['created'] != p['created']:
                raise ValueError('item creation changed')
            items[item] = p
        for ident, v in r['leases'].items():
            old = generations.get(ident)
            if old and (old['worker'] != v['worker'] or old['claimed'] != v['claimed'] or old['expires'] > v['expires'] or old['heartbeat_count'] > v['heartbeat_count'] or (old['ended'] is not None and old != v)):
                raise ValueError('conflicting lease history')
            generations[ident] = v
            if ident[0] == 'producer':
                a = r['producers'][ident[1]]['available']
                # Released generation's own availability can be the *next* ready
                # time. Only bind a ready->claim interval when it precedes claim.
                if a <= v['claimed']:
                    if ident in ready and ready[ident] != a:
                        raise ValueError('conflicting observed availability')
                    ready[ident] = a
    last = rs[-1]
    if not items:
        raise ValueError('no producers observed')
    start = min(p['created'] for p in items.values())
    ended = {k: v for k, v in generations.items() if k[0] == 'producer' and v['ended'] is not None}
    producer_end = max((v['ended'] for v in ended.values()), default=start)
    complete = last['complete']
    # A complete packet with omitted item history is not a complete producer span.
    terminal_producer_boundary = (complete is not None and not any(r['omitted'] for r in rs)
        and set(items) == set(last['producers'])
        and all(p['state'] in ('FAILED', 'SUCCEEDED') for p in items.values())
        and all(any(k[0] == 'producer' and k[1] == item and v['ended'] is not None
                    and ((p['state'] == 'SUCCEEDED' and v['outcome'] == 'SUCCEEDED')
                         or (p['state'] == 'FAILED' and v['outcome'] in ('FAILED', 'EXPIRED')))
                    for k,v in last['leases'].items()) for item,p in items.items()))
    boundary = producer_end if terminal_producer_boundary else last['sample']
    lease_intervals = [(v['claimed'], v['ended']) for v in ended.values()]
    ready_intervals = [(a, generations[k]['claimed']) for k, a in ready.items() if k in ended]
    expiry = [(v['expires'], v['ended']) for v in ended.values() if v['outcome'] == 'EXPIRED']
    # Count observed union only. An overlapping queue and lease is not additive.
    known = duration(lease_intervals + ready_intervals)
    if any(a < start or b > boundary for a, b in lease_intervals + ready_intervals) or known > boundary-start:
        raise ValueError('interval outside observed producer span')
    latest_ids = set(last['leases'])
    recovered = {k: v for k, v in ended.items() if k not in latest_ids}
    phases = last['phases']
    tail = None
    if terminal_producer_boundary and last['gap'] is not None:
        stamps = [producer_end, last['gap']] + [phases[p] for p in ('SYNTHESIS', 'PRIMARY', 'ADVERSARIAL', 'JUDGE') if p in phases] + [complete]
        if stamps != sorted(stamps):
            raise ValueError('invalid terminal phase chronology')
        tail = dict(producer_end_to_gap_authorization_ms=last['gap']-producer_end, gap_to_complete_ms=complete-last['gap'],
                    phase_completion_offsets_ms={p: t-last['gap'] for p, t in phases.items()})
    return dict(packet=last['packet'], observations=[{k:r[k] for k in ('revision','run','attempt','hash','sample')} for r in rs],
                status=last['status'], producer_items=len(items), producer_item_states=dict(Counter(p['state'] for p in items.values())),
                observed_closed_producer_generations=len(ended), observed_producer_generation_outcomes=dict(Counter(v['outcome'] for v in ended.values())),
                recovered_prior_closed_generations=len(recovered), recovered_prior_occupancy_ms=duration([(v['claimed'],v['ended']) for v in recovered.values()]),
                producer_span_basis='first_item_to_last_observed_producer_end' if terminal_producer_boundary else 'first_item_to_latest_sample_NOT_TERMINAL',
                producer_span_ms=boundary-start, closed_lease_occupancy_union_ms=duration(lease_intervals), observed_ready_to_claim_union_ms=duration(ready_intervals),
                overlap_ms=duration(lease_intervals)+duration(ready_intervals)-known, observed_combined_union_ms=known,
                expiry_to_ended_subset_ms=duration(expiry), unclassified_span_ms=boundary-start-known, uncovered_generations_possible=True,
                observed_closed_verifier_generations=sum(k[0]=='verifier' and v['ended'] is not None for k,v in generations.items()),
                first_observed_producer_to_packet_complete_ms=complete-start if complete is not None else None,
                packet_complete_to_observation_ms=last['sample']-complete if complete is not None else None,
                terminal_tail=tail, model_inference_ms=None, paid_cost=None, qualified_candidate_count=None,
                authority='observed native timing lower-bound only; not complete lease history, inference, market evidence or rental authorization')


def read_report(path):
    with ZipFile(path) as z:
        body = z.read('closeout-report.txt').decode()
    return parse_report(body)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('reports', nargs='+', type=Path)
    args = p.parse_args()
    print(json.dumps(merge_reports([read_report(p) for p in args.reports]), indent=2, sort_keys=True))
