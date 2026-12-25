"""CPU-only focus dispatch priority and complete accounting.

Use only ReviewedSources from the already authenticated protected gate.
Readiness is exact source/question routing, never commercial qualification.
Do not drop an unreviewed candidate: keep it in complete accounting for free
source preparation and independent review.
"""
from reviewed_source_priority import ReviewedSources, flat


class FocusDispatch:
    def __init__(self, names, rows, reviewed):
        if len(names) != len(set(names)) or set(names) != set(rows):
            raise ValueError('ambiguous prepared focused queue')
        self.ids = {}
        for name in names:
            row = rows[name]
            question = row.get('focus_question') or {}
            frame = row.get('frame') or row.get('focus_research_frame') or {}
            supplied = row.get('focus_research_frame') or frame
            # A conflicting explicit hypothesis cannot inherit a reviewed
            # prior payer/transaction; retain it for a newly scoped review.
            if any(flat(supplied.get(k)) != flat(frame.get(k)) for k in ('customer','job')):
                self.ids[name] = []
                continue
            ids = set()
            if (isinstance(reviewed, ReviewedSources)
                and flat(frame.get('customer')) and flat(frame.get('job'))
                and question.get('kind') and flat(question.get('phrase'))
                and question.get('decision_target') and flat(question.get('to_learn'))):
                matches = reviewed.matching(name, [question], frame)
                matching_ids = {p['_review_routing']['question_sha256'] for p in matches}
                # A changed research question is not ready even when its
                # search phrase, buyer, and decision dimension are identical.
                ids = {r['question_sha256'] for q, _, r in reviewed.rows
                       if r['question_sha256'] in matching_ids
                       and flat(q.get('question')) == flat(question['to_learn'])}
            self.ids[name] = sorted(ids)
        self.order = sorted(names, key=lambda n: not bool(self.ids[n]))

    def receipt(self, dispatched, results, *, stop=None):
        if list(dispatched) != self.order[:len(dispatched)] or len(set(dispatched)) != len(dispatched):
            raise ValueError('dispatch is not an exact prefix of the focused queue')
        completed = {}
        for row in results:
            name = row['name']
            if name not in dispatched or name in completed:
                raise ValueError('unexpected or duplicate focused result')
            completed[name] = row
        items = []
        for name in self.order:
            result = completed.get(name)
            status = ('ERROR' if 'error' in result else 'COMPLETED') if result is not None else (
                'RUNNING' if name in dispatched else 'NOT_DISPATCHED')
            item = {'name': name, 'reviewed_question_ids': self.ids[name],
                    'readiness': 'EXACT_SOURCE_ROUTE' if self.ids[name] else 'NEEDS_SOURCE_REVIEW',
                    'status': status}
            if result is not None:
                item.update({k: result[k] for k in ('verdict', 'error', 'seconds', 'findings') if k in result})
            elif status == 'NOT_DISPATCHED' and stop:
                item['stop_reason'] = stop
            items.append(item)
        return {'authority': 'FOCUS_ROUTING_ACCOUNTING_ONLY_NOT_QUALIFICATION',
                'planned_count': len(items), 'ready_count': sum(bool(self.ids[n]) for n in self.order),
                'dispatched_count': len(dispatched),
                'completed_count': sum(i['status'] == 'COMPLETED' for i in items),
                'error_count': sum(i['status'] == 'ERROR' for i in items),
                'running_count': sum(i['status'] == 'RUNNING' for i in items),
                'not_dispatched_count': sum(i['status'] == 'NOT_DISPATCHED' for i in items),
                'stop_reason': stop, 'items': items}
