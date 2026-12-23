"""Bounded public source collection, independent of model inference.

The cache is run-local, not accepted knowledge. Only the existing GB2 extraction
and review may promote evidence. Catalog records are metadata, not numeric facts.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urldefrag, urlsplit
from urllib.request import Request, urlopen

MAX_DOCUMENTS = 20
WORKERS = 4
MAX_CATALOG_BYTES = 24_000_000
CATALOG = 'https://api.census.gov/data.json'


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(value, f, ensure_ascii=False)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def cache_for(root, url):
    return Path(root) / ('source-' + digest(url) + '.json')


def read_cached(root, url):
    try:
        doc = json.loads(cache_for(root, url).read_text())
        if (doc['url'] == url and isinstance(doc['text'], str)
                and doc['text'] and doc['sha256'] == digest(doc['text'])):
            return doc['text']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def collect(sources, root, fetch, seen=()):
    """Fetch a bounded batch in parallel; isolate bad URLs and corrupt cache."""
    root = Path(root)
    known = set(seen)
    urls = []
    for row in sources:
        if not isinstance(row, dict) or not isinstance(row.get('url'), str):
            continue
        url = urldefrag(row['url'])[0]
        u = urlsplit(url)
        if u.scheme != 'https' or not u.hostname or u.username or u.password:
            continue
        if url not in urls:
            urls.append(url)
    urls.sort(key=lambda url: url in known)
    urls = urls[:MAX_DOCUMENTS]

    def stage(url):
        try:
            text = read_cached(root, url)
            reused = text is not None
            if not reused:
                text = fetch(url)
                if not isinstance(text, str) or not text.strip():
                    raise ValueError('empty document')
                atomic_json(cache_for(root, url), {
                    'url': url, 'retrieved_at': datetime.now(timezone.utc).isoformat(),
                    'sha256': digest(text), 'text': text,
                    'status': 'unverified_source',
                })
            return {'url': url, 'status': 'staged', 'sha256': digest(text),
                    'characters': len(text), 'cache_hit': reused}
        except Exception as exc:
            return {'url': url, 'status': 'unavailable', 'error': str(exc)[:240]}

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        rows = list(pool.map(stage, urls))
    receipt = {'documents_requested': len(urls),
               'documents_staged': sum(r['status'] == 'staged' for r in rows),
               'workers': WORKERS, 'verified_claims_added': 0,
               'brain_delivery_verified': False, 'sources': rows}
    atomic_json(root / 'intake-receipt.json', receipt)
    return receipt


def index_census(root):
    """Index official public datasets without bulk downloading their tables."""
    root = Path(root)
    path = root / 'census-catalog.json'
    try:
        value = json.loads(path.read_text())
        if (len(value['catalog_sha256']) == 64 and value['retrieved_at']
                and value['catalog_entries'] >= value['commercial_entries'] > 0
                and len(value['datasets']) == value['commercial_entries']
                and all(row.get('source') == CATALOG and row.get('status') == 'catalog_metadata_only'
                        for row in value['datasets'])):
            return {k: v for k, v in value.items() if k != 'datasets'} | {'cache_hit': True}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    with urlopen(Request(CATALOG, headers={'User-Agent': 'V4 public research intake'}), timeout=20) as response:
        raw = response.read(MAX_CATALOG_BYTES + 1)
    if len(raw) > MAX_CATALOG_BYTES:
        raise ValueError('catalog exceeds bounded transfer')
    data = json.loads(raw)
    matches = []
    for d in data.get('dataset', []):
        title = d.get('title', '')
        description = d.get('description', '')
        if not isinstance(title, str) or not isinstance(description, str):
            continue
        if not any(term in title.lower() for term in (
            'economic census', 'business patterns', 'nonemployer', 'business survey',
            'economic indicators', 'retail trade', 'wholesale trade', 'manufacturing',
            'business formation', 'business dynamics', 'service annual', 'services survey',
            'international trade', 'construction spending', 'merchant wholesalers')):
            continue
        links = [r.get('accessURL') for r in d.get('distribution', [])
                 if isinstance(r, dict) and isinstance(r.get('accessURL'), str)]
        matches.append({'title': title, 'description': description[:2000],
                        'vintage': d.get('c_vintage'), 'access_urls': links,
                        'variables_url': d.get('c_variablesLink'),
                        'source': CATALOG, 'status': 'catalog_metadata_only'})
    # No inferred or fabricated measurements; separately identify the actual
    # source that must be retrieved before trusting any figures from its tables.
    value = {'catalog_sha256': hashlib.sha256(raw).hexdigest(),
             'retrieved_at': datetime.now(timezone.utc).isoformat(),
             'catalog_entries': len(data.get('dataset', [])),
             'commercial_entries': len(matches), 'datasets': matches}
    atomic_json(path, value)
    return {k: v for k, v in value.items() if k != 'datasets'} | {'cache_hit': False}


def main():
    from runtime import retrieve_live, mechanism_frontier, source_identity
    p = argparse.ArgumentParser()
    p.add_argument('--sources', required=True)
    p.add_argument('--state', required=True)
    p.add_argument('--cache', required=True)
    p.add_argument('--catalog', action='store_true')
    a = p.parse_args()
    sources = json.loads(Path(a.sources).read_text())['sources']
    state = json.loads(Path(a.state).read_text())
    seen = {c.get('url') for c in state['claims'].values()}
    for c in state['cycles']:
        seen.update((c.get('source_url'),c.get('attempted_url'),(c.get('discovery_receipt') or {}).get('selected_url')))
    _,frontier=mechanism_frontier(state,sources,autonomous=True)
    if frontier:
        selected={r['root'] for r in frontier['selected']}
        focus=set(frontier['focus_candidates'])
        identities={source_identity(u) for u in seen}-{None}
        # Cheap retrieval is a distinct lane. Never spend a fresh prefetch on
        # archived/rejected catalog entries or a previously attempted document.
        sources=[v['row'] for v in frontier['catalog_leads'].values() if v['disposition'] in {'RETAINED_CATALOG_LEAD','ESTABLISHED_REFINEMENT'} and not v['row'].get('public_discovery') and source_identity(v['row'].get('url')) not in identities]
        sources.sort(key=lambda r:(r.get('url') not in selected,r.get('business_model') not in focus))
    result = collect(sources, a.cache, lambda url: retrieve_live(url, timeout=8), seen)
    if a.catalog:
        try:
            result['catalog'] = index_census(a.cache)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            result['catalog_error'] = str(exc)[:240]
    atomic_json(Path(a.cache) / 'intake-receipt.json', result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
