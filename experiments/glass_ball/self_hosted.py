"""Transport to the open-weight model GB2 rents for itself (a temporary vLLM pod).

Not a hosted inference API: the only address accepted is one RunPod pod's own proxy, serving weights this
project loaded. The one-run key comes from the environment and is never logged, stored or put in a URL.

Two facts about that proxy shape this file. It cuts a request that sends no bytes for about 100 seconds, so the
answer is streamed. And the model reasons before it answers, so the caller's max_tokens is the size of the
ANSWER; reasoning gets its own allowance here.
"""
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

POD_HOST = re.compile(r'[a-z0-9]{8,32}-8000\.proxy\.runpod\.net')
REASONING_TOKENS = 12000
ATTEMPTS = 3
# Greedy decoding sent this model round the same sentence until its allowance ran out: 9 of 40 live calls, 26 minutes
# of a rented GPU. It is sampled a little instead, and a loop is cut the moment it shows.
TEMPERATURE = 0.6
# With the tail left in, one long answer in six held a stray token that broke its JSON, and nothing says the reasoning
# before it was spared.
TOP_P = 0.9
# Each model answers best as its maker sampled it, and knows its own words for how hard to think.
MODELS = {'mistralai/NemoChonk-Nano-95B-A7B-Preview': {'sampling': {'temperature': 1.0, 'top_p': 1.0, 'min_p': 0.005}, 'effort': {'medium': 'high'}}}
_LOG = threading.Lock()


def looping(text, unit=60, times=5, window=6000):
    tail = text[-window:]
    return len(tail) == window and tail.count(tail[-unit:]) >= times


def is_pod_url(endpoint):
    try:
        u = urlsplit(endpoint)
        return (u.scheme == 'https' and bool(POD_HOST.fullmatch(u.hostname or '')) and u.port is None
                and u.path == '/v1/chat/completions' and not (u.username or u.password or u.query or u.fragment))
    except (ValueError, TypeError):
        return False


def _record(row):
    path = os.environ.get('GB2_LLM_LOG')
    if path:
        with _LOG, Path(path).open('a', encoding='utf8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')


def _stream(endpoint, body, key, timeout):
    request = Request(endpoint, data=json.dumps(body).encode('utf8'), headers={
        'Content-Type': 'application/json', 'Accept': 'text/event-stream',
        'Authorization': 'Bearer ' + key, 'User-Agent': 'gb2-research/1'})
    until = time.monotonic() + timeout
    text, thought, finish, usage, model, pieces = [], [], None, {}, None, 0
    with urlopen(request, timeout=min(timeout, 120)) as response:
        if response.geturl() != endpoint:
            raise ValueError('unexpected self-hosted model redirect')
        for raw in response:
            if time.monotonic() > until:
                raise TimeoutError('self-hosted model exceeded its time budget')
            line = raw.decode('utf8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            payload = line[5:].strip()
            if payload == '[DONE]':
                break
            part = json.loads(payload)
            if part.get('error'):
                raise ValueError('self-hosted model error: ' + str(part['error'])[:200])
            model = part.get('model') or model
            usage = part.get('usage') or usage
            for choice in part.get('choices', []):
                delta = choice.get('delta') or {}
                text.append(delta.get('content') or '')
                thought.append(delta.get('reasoning_content') or delta.get('reasoning') or '')
                finish = choice.get('finish_reason') or finish
            pieces += 1
            if pieces % 400 == 0 and (looping(''.join(thought)) or looping(''.join(text))):
                finish = 'looped'
                break
    return {'model': model, 'content': ''.join(text), 'reasoning': ''.join(thought), 'finish': finish, 'usage': usage}


def complete(endpoint, model, instruction, input_data, *, max_tokens, timeout, parse, effort=None, temperature=TEMPERATURE, trace=None):
    """One parsed answer. A broken transport or an unreadable answer is asked again; a readable one never is."""
    if not is_pod_url(endpoint):
        raise ValueError('only this project\'s own self-hosted pod is permitted')
    key = os.environ.get('GB2_LLM_KEY')
    if not key:
        raise ValueError('GB2_LLM_KEY is required for the self-hosted model')
    effort = effort or os.environ.get('GB2_REASONING_EFFORT', 'high')
    until = time.monotonic() + timeout
    failure, own = None, MODELS.get(model, {})
    call_id = uuid.uuid4().hex
    for attempt in range(ATTEMPTS):
        left = until - time.monotonic()
        if left < 5:
            break
        body = {'model': model, 'stream': True, 'stream_options': {'include_usage': True},
                'messages': [{'role': 'system', 'content': instruction},
                             {'role': 'user', 'content': json.dumps(input_data, ensure_ascii=False)}],
                'temperature': temperature if attempt == 0 else max(temperature, 0.8), 'top_p': TOP_P,
                'max_tokens': REASONING_TOKENS + 4 * max_tokens, 'reasoning_effort': own.get('effort', {}).get(effort, effort), **own.get('sampling', {})}
        started = time.monotonic_ns()
        row = {'attempt': attempt + 1, 'model': model, 'effort': effort, 'instruction': instruction, 'input': input_data,
               'logical_call_id': call_id, 'clock_version': 'attempt-v1', 'attempt_started_monotonic_ns': started,
               'attempt_started_epoch_ns': time.time_ns(), 'trace': dict(trace or {})}
        def record_attempt():
            end = time.monotonic_ns()
            _record(dict(row, attempt_finished_monotonic_ns=end, attempt_finished_epoch_ns=time.time_ns(),
                         seconds=round((end-started)/1e9,2)))
        try:
            got = _stream(endpoint, body, key, left)
            row.update(got)
            if got['model'] != model:
                raise ValueError('unexpected self-hosted model identity')
            if got['finish'] != 'stop':
                raise ValueError('self-hosted model output truncated: ' + str(got['finish']))
            result = parse(got['content'])
            record_attempt()
            return result
        except HTTPError as exc:
            failure = ValueError(f'self-hosted model HTTP {exc.code}: ' + exc.read(300).decode('utf8', 'replace'))
            permanent = 400 <= exc.code < 500 and exc.code not in (408, 429)
        except (ValueError, OSError) as exc:
            failure, permanent = exc, False
        row['error'] = str(failure)[:400]
        record_attempt()
        if permanent:
            break
        time.sleep(min(5 * (attempt + 1), max(0, until - time.monotonic())))
    raise failure or TimeoutError('no time left for the self-hosted model')
