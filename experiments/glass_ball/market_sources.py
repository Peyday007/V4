"""Where the numbers of ordinary businesses are published, and how GB2 finds the right page without a paid search key.

Web search answers a long question with a dictionary ("how much ..." returns the definition of "much"), so a
candidate's price or cost was almost never found. Four public routes are used instead, and the model chooses among
what they return by title:

  guide      pages listed in the sitemaps that price-guide, trade and small-business publishers offer to automated readers
  web        Bing's public feed, which is good for a short trade phrase ending in "cost" or "price"
  wage       the U.S. Bureau of Labor Statistics' own national table: hourly pay by occupation
  contracts  USAspending's API: what public buyers actually paid, and to whom
  filing     SEC full-text search (public_discovery)

Everything returned is an untrusted lead until its page is read. A site whose robots.txt refuses this reader is not read.
"""
import gzip
import hashlib
import html
import json
import math
import re
import threading
import time
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

import public_discovery as web

SITEMAPS = (
    'https://homeguide.com/costguide_sitemap.xml',
    'https://www.costowl.com/sitemap.xml',
    'https://www.projectionhub.com/sitemap.xml',
    'https://financialmodelslab.com/sitemap-guides.xml',
    'https://www.housecallpro.com/post-sitemap.xml',
    'https://www.thisoldhouse.com/sitemaps/stories/0.xml',
    'https://www.thisoldhouse.com/sitemaps/stories/1.xml',
    'https://www.starterstory.com/sitemap.xml',
) + tuple(f'https://www.freightwaves.com/post-sitemap{n}.xml' for n in ('6', '7', '8', '9', '10', '11')) + (
    # Added 2026-12-24: what trades, landlords, builders, shippers and advertisers pay and charge each other.
    'https://www.thumbtack.com/sitemap_cost.xml.gz',
    'https://www.thumbtack.com/sitemap_contentful_guide_pages.xml.gz',
    'https://www.fixr.com/costs-sitemap.xml',
    'https://www.inchcalculator.com/post-sitemap.xml',
    'https://www.remodelingcalculator.org/wp-sitemap-posts-post-1.xml',
    'https://www.servicetitan.com/sitemap.xml',
    'https://www.fieldroutes.com/sitemap.xml',
    'https://fieldedge.com/post-sitemap.xml',
    'https://www.fieldpulse.com/articles/post-sitemap.xml',
    'https://www.lawnandlandscape.com/sitemap.xml',
    'https://www.pctonline.com/sitemap.xml',
    'https://www.levelset.com/post-sitemap.xml',
    'https://www.levelset.com/post-sitemap2.xml',
    'https://www.constructconnect.com/sitemap.xml',
    'https://www.bigrentz.com/post-sitemap1.xml',
    'https://www.buildium.com/post-sitemap.xml',
    'https://www.buildium.com/post-sitemap2.xml',
    'https://www.doorloop.com/sitemap.xml',
    'https://www.landlordstudio.com/sitemap.xml',
    'https://www.biggerpockets.com/blog/post-sitemap1.xml',
    'https://www.dat.com/blog/post-sitemap.xml',
    'https://www.dat.com/resources/post-sitemap.xml',
    'https://truckstop.com/post-sitemap.xml',
    'https://www.webfx.com/post-sitemap.xml',
    'https://www.webfx.com/page-sitemap.xml',
    'https://www.shipbob.com/blog-sitemap.xml',
    'https://www.businessnewsdaily.com/bdc_article-sitemap.xml',
)

CATALOGUE = Path(__file__).resolve().parent / 'price-catalogue.json'

# Who buys and how it is measured ranks a page; it does not make one about the job ("HOA boards" found board meetings).
FILLER = {'hoa', 'board', 'homeowner', 'landlord', 'property', 'manager', 'management', 'facility', 'facilitie', 'homebuilder', 'multifamily', 'owner', 'buyer', 'standalone',
          'install', 'installed', 'installation', 'commercial', 'residential', 'sqft', 'sf', 'square', 'foot', 'feet', 'unit', 'contract', 'paid', 'actual', 'or', 'of', 'the', 'and', 'for', 'with', 'from', 'how', 'much', 'does', 'what', 'your', 'you', 'are', 'average', 'typical', 'per', 'service', 'services', 'company', 'business', 'cost', 'costs', 'price', 'prices', 'pricing', 'rate', 'rates', 'guide'}


def words(text):
    return [w[:-1] if len(w) > 3 and w.endswith('s') and not w.endswith('ss') else w for w in re.findall(r'[a-z0-9]{2,}', str(text).lower())]


class Index:
    """The publishers' own lists of their pages, read once a session and matched on the words of each address."""

    def __init__(self, fetch=web.fetch, sitemaps=SITEMAPS):
        self.pages, self.errors, seen = [], [], set()
        sitemaps = tuple(sitemaps)

        def read(url):
            try:
                raw = fetch(url, timeout=60, source=True)
                raw = gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw
                locs = re.findall(r'<loc>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</loc>', raw.decode('utf8', 'replace'))
                if not locs:
                    # A valid empty sitemap is different from an HTML gateway
                    # or truncated/malformed response masquerading as no hits.
                    root = ET.fromstring(raw)
                    if root.tag.rsplit('}', 1)[-1] not in ('urlset', 'sitemapindex'):
                        raise ValueError('not a sitemap document')
                return locs, None, False
            except (OSError, ValueError, EOFError, ET.ParseError) as exc:
                # Retry the exact failed transport once. Do not hammer a
                # rate-limited/denied/absent host or a malformed body. A
                # timeout/temporary network error may recover without
                # discarding the pages from successful publishers.
                retryable = (isinstance(exc, (OSError, EOFError)) and
                             (not isinstance(exc, web.HTTPError) or exc.code in (500, 502, 504)))
                return [], {'sitemap': url, 'error': str(exc)[:160]}, retryable
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(read, sitemaps))
            retries = [i for i, (_, error, retryable) in enumerate(results) if error and retryable]
            self.retry_errors = [results[i][1] for i in retries]
            for i, result in zip(retries, pool.map(read, (sitemaps[i] for i in retries))):
                results[i] = result
        self.retry_attempts = len(retries)
        self.recovered_sitemaps = sum(results[i][1] is None for i in retries)
        for urls, error, _ in results:
            if error is not None:
                self.errors.append(error)
            for url in urls:
                path = urlsplit(url).path.rstrip('/')
                if url in seen or not path or re.search(r'(?:names|slogans|quotes|app)$', path) or not web.public_url(url):
                    continue
                seen.add(url)
                self.pages.append((url, frozenset(words(path))))
        self.attempted_sitemaps = len(sitemaps) + self.retry_attempts
        self.count, self.postings = {}, {}
        for position, (_, terms) in enumerate(self.pages):
            for w in terms:
                self.count[w] = self.count.get(w, 0) + 1
                self.postings.setdefault(w, []).append(position)

    def search(self, phrase, limit=8):
        wanted = set(words(phrase))
        subject = wanted - FILLER
        if not subject or not self.pages:
            return []
        weight = {w: math.log(len(self.pages) / (1 + self.count.get(w, 0))) * (1 if w in subject else 0.35) for w in wanted}
        # Every eligible page must occur in at least one subject posting. Count
        # exact overlaps once, then retain the existing scoring/thresholds/ties.
        overlap = {}
        for word in subject:
            for position in self.postings.get(word, ()):
                overlap[position] = overlap.get(position, 0) + 1
        def matching(least):
            rows = []
            for position, occurrences in overlap.items():
                if occurrences < least:
                    continue
                url, terms = self.pages[position]
                rows.append((sum(weight[w] for w in wanted & terms) - 0.15 * len(terms - wanted), url))
            return rows
        # A phrase that names the buyer as well as the job has words no address carries: two of its own still make a lead.
        rows = matching((len(subject) + 1) // 2) or (matching(2) if len(subject) > 4 else [])
        rows.sort(key=lambda r: (-r[0], r[1]))
        out, hosts = [], {}
        for _, url in rows:
            host = urlsplit(url).hostname
            if hosts.get(host, 0) >= 3:
                continue
            hosts[host] = hosts.get(host, 0) + 1
            out.append({'kind': 'guide', 'url': url, 'title': urlsplit(url).path.strip('/').replace('-', ' ').replace('/', ' > ')[-140:], 'snippet': ''})
            if len(out) == limit:
                break
        return out


MONEY = re.compile(r'\$\s?(\d[\d,]*(?:\.\d+)?)')
HOURS = re.compile(r'\b(?:takes?|requires?|needs?|spend|within|crew|workers?|labor time|time to|complete[sd]?|finish\w*)\b[^.]{0,90}?\b\d+(?:\.\d+)?(?:\s*(?:to|-|\u2013)\s*\d+(?:\.\d+)?)?\s*(?:man[- ]|labor )?(?:hours?|days?|minutes)\b', re.I)
LABOUR = re.compile(r'\blabou?r\b[^.]{0,120}\$\s?\d|\$\s?\d[^.]{0,80}\b(?:for|in) labou?r\b|\$\s?\d[^.]{0,40}(?:per hour|hourly|an hour)', re.I)


def job_facts(text):
    """What a price page says a job costs its buyer and how much work it is, in the page's own words and in short."""
    lines = [' '.join(x.split()) for x in re.split(r'(?<=[.!?])\s+(?=[A-Z$])', text)]
    lines = [x for x in lines if 20 < len(x) < 700 and not re.search(r'free estimates|\bSave\b.*\bApp\b', x)] or lines
    priced = [x for x in lines if MONEY.search(x) and re.search(r'average|cost|charge|price|pay', x, re.I)]
    price = next((x for x in priced if re.search(r'average|costs? (?:about |around |between )?\$|\bis \$|ranges?', x, re.I) and not re.search(r'\bDIY\b|per hour|yourself|saves?\b', x, re.I)), priced[0] if priced else '')
    if len(price) > 230:
        at = MONEY.search(price).start()
        price = price[max(0, at - 90):at + 140]
    work = []
    for pattern in (HOURS, LABOUR):
        for x in lines:
            m = pattern.search(x)
            if m and not re.search(r'24 hours|business days|hours a day|dry(?:s|ing)?\b|cure', x):
                work.append(x[max(0, m.start() - 60):m.end() + 60].strip())
                break
    return {'price': price.strip(), 'labour': ' | '.join(work)}


def dear_enough(price, floor=600):
    """Below this a separately won job is gone before the work starts; repeat work is priced per visit and stays."""
    seen = [float(x.replace(',', '')) for x in MONEY.findall(price)]
    return bool(seen) and (max(seen) >= floor or bool(re.search(r'per (?:month|week|visit|square|sq|linear|foot|hour|unit|window|room)', price, re.I)))


def catalogue(path=CATALOGUE):
    return json.loads(path.read_text())['jobs'] if path.is_file() else {}


def priced_jobs(index, skip=(), turn=0, limit=170, facts=None):
    """Pages of the price guides that state what buyers pay for a job, a different slice of the list each turn. With
    `facts` (the catalogue) each carries its figures, unpriced and hopelessly small jobs are left out, and those whose
    page also says how much work the job is come first: they are the ones public figures can decide."""
    rows, facts = {}, facts or {}
    for url, _ in index.pages:
        parts = urlsplit(url)
        path = parts.path.strip('/')
        if url in skip or not (parts.hostname == 'homeguide.com' and path.startswith('costs/') or parts.hostname == 'www.costowl.com' and re.match(r'(?:b2b|home-improvement|rental|automotive)/', path) and path.count('/') >= 2):
            continue
        if NOT_A_JOB.search(path):
            continue
        title = re.sub(r'\b(?:costs?|prices?|to|of|how|much|does|average|it)\b', ' ', path.split('/')[-1].replace('-', ' '))
        told = facts.get(url)
        if told is not None and not dear_enough(told['price']):
            continue
        rows.setdefault(' '.join(sorted(words(title))), {**(told or {}), 'url': url, 'title': ' '.join(path.replace('costs/', '').replace('/', ' > ').replace('-', ' ').split())})
    rows = sorted(rows.values(), key=lambda r: (not r.get('labour'), hashlib.sha256(r['url'].encode()).hexdigest()))
    # Only jobs whose page says how much work they are, while any are left: without it the hours were guessed, badly.
    rows = [r for r in rows if r.get('labour')] or rows
    if not rows:
        return []
    start = turn * limit % len(rows)
    return (rows[start:] + rows[:start])[:limit]


NOT_A_JOB = re.compile(r'(?:^|[-/])diy-|-rfq|raleigh|software|phone-system|copier|franchise|payroll|lawyer|insurance|new-cost|used-cost|call-center|per-square-foot|house-cost|home-cost|-homes?-|build-a-house|school|surgery|web-design|-vs-|crm|emr|golf-cart|deere|kubota|bobcat|caterpillar|hitachi|office-furniture|-pos\b|merchant|credit-card|-(?:atlanta|austin|chicago|dallas|denver|houston|miami|phoenix|seattle|tampa|orlando|charlotte|portland|sacramento|diego|antonio|vegas|angeles|york|francisco|philadelphia|boston|nashville|columbus|jacksonville|indianapolis|worth|jose|minneapolis|baltimore|detroit)$')


def answers(phrase, row):
    """Whether a search hit is about what was asked. The public feed answers a phrase it does not know with whatever is
    popular: over sessions 4 to 9 it offered Disney, Zillow and Microsoft support for contract prices, and the model,
    offered nothing else, chose nothing in half of its searches."""
    subject = set(words(phrase)) - FILLER
    said = set(words(' '.join((row.get('title', ''), row.get('snippet', ''), urlsplit(row['url']).path))))
    return not subject or 2 * len(subject & said) > len(subject) or len(subject) == 2 and subject <= said


def web_search(phrase, fetch=web.fetch, limit=8):
    raw = fetch('https://www.bing.com/search?' + urlencode({'q': phrase, 'cc': 'US', 'setlang': 'en'}) + '&format=rss')
    rows = []
    for item in web.rss_document(raw).findall('.//item'):
        url = item.findtext('link', '')
        if web.public_url(url) and not web.reference_trivia(url) and 'wikipedia.org' not in url and 'yelp.com' not in url:
            rows.append({'kind': 'web', 'url': url, 'title': item.findtext('title', '')[:140], 'snippet': (item.findtext('description') or '')[:300]})
    return [r for r in rows if answers(phrase, r)][:limit]


def filings(phrase, fetch=web.fetch, limit=5):
    query = '"' + ' '.join(re.findall(r'[A-Za-z0-9%-]+', phrase)[:5]) + '"'
    raw = None
    for attempt in range(3):
        try:
            raw = fetch('https://efts.sec.gov/LATEST/search-index?' + urlencode({'q': query, 'forms': '10-K,S-1'}))
            break
        except web.HTTPError as exc:
            if exc.code != 500 or attempt == 2:
                raise
            time.sleep(1.5)
    def leads(rows):
        return [dict(r, kind='filing', snippet=f'annual report or registration containing {query}') for r in rows[:limit]]
    try:
        return leads(web.parse_filings(raw))
    except web.IncompleteSearchResponse as exc:
        raise web.IncompleteSearchResponse(str(exc), leads(exc.leads)) from exc


def post_json(url, body, timeout=30):
    if not web.public_url(url, resolve=True):
        raise ValueError('public HTTPS URL required')
    request = Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'User-Agent': web.CLIENT})
    with build_opener(web.Redirect()).open(request, timeout=timeout) as r:
        return json.loads(r.read(web.MAX_BYTES))


WAGE_TABLE = 'https://www.bls.gov/news.release/ocwage.t01.htm'


def wage(phrase, fetch=web.fetch, limit=2):
    """Hourly pay for an occupation, from the Bureau's own national table. Hired pay is the honest cost of labour even
    when the operator would do the work: an hour spent is an hour paid for."""
    page = html.unescape(fetch(WAGE_TABLE, timeout=60, source=True).decode('utf8', 'replace'))
    year = re.search(r'May (20\d\d)', page)
    wanted, rows = set(words(phrase)), []
    for title, employed, mean, _, median in re.findall(r'^\s*([A-Z][^\n]*?)\.{2,}\s+([\d,]+)\s+([\d.]+)\s+([\d,]+)\s+([\d.]+)\s*$', page, re.M):
        hit = wanted & set(words(title))
        if hit:
            rows.append((-len(hit) / len(wanted), len(words(title)), title, employed, mean, median))
    out = []
    for _, _, title, employed, mean, median in sorted(rows)[:limit]:
        text = f'{title}: national hourly wage, median ${median}, mean ${mean}; {employed} employed. U.S. Bureau of Labor Statistics{", May " + year.group(1) if year else ""}. This is pay before the employer\'s payroll taxes and insurance.'
        out.append({'kind': 'wage', 'url': WAGE_TABLE, 'title': 'BLS hourly wage: ' + title, 'snippet': text, 'text': text})
    return out


def contracts(phrase, post=post_json, today=None):
    """What public buyers paid for this, by award. A paid order from a named buyer, not interest."""
    end = today or time.strftime('%Y-%m-%d', time.gmtime())
    start = f'{int(end[:4]) - 2}{end[4:]}'
    got = post('https://api.usaspending.gov/api/v2/search/spending_by_award/', {
        'filters': {'keywords': [phrase], 'award_type_codes': ['A', 'B', 'C', 'D'], 'time_period': [{'start_date': start, 'end_date': end}]},
        'fields': ['Award ID', 'Recipient Name', 'Award Amount', 'Description', 'Start Date', 'Awarding Agency'], 'limit': 10})
    if not isinstance(got, dict) or not isinstance(got.get('results'), list) or any(not isinstance(r, dict) for r in got['results']):
        raise ValueError('USAspending response missing a valid results list')
    rows = [r for r in got['results'] if isinstance(r.get('Award Amount'), (int, float)) and r['Award Amount'] > 0]
    if not rows:
        return []
    text = ' '.join(f"{r.get('Awarding Agency')} awarded {r.get('Recipient Name')} ${r['Award Amount']:,.0f} starting {r.get('Start Date')} for: {' '.join(str(r.get('Description')).split())[:160]} (award {r.get('Award ID')})." for r in rows)
    return [{'kind': 'contracts', 'url': 'https://www.usaspending.gov/award/' + str(rows[0].get('generated_internal_id', '')), 'title': f'Federal contract awards mentioning "{phrase}" ({len(rows)} largest since {start})', 'snippet': text[:300], 'text': text}]


class Sources:
    def __init__(self, index=None, fetch=web.fetch, post=post_json, prepared=None, reviewed=None):
        self.fetch, self.post = fetch, post
        # Native decisive direct/source-search and prepared-cache paths do
        # not consult the generic price-guide index. Building it eagerly
        # schedules the entire sitemap catalogue even for two exact URLs.
        # Keep the same full index when ordinary web work (or an explicit
        # consumer) needs it, once per session, without blocking other reads.
        self._index, self._index_lock = index, threading.Lock()
        self._index_builds, self._index_build_seconds = 0, 0.0
        self._index_sitemap_requests = 0
        self.lock, self.robots, self.cache, self.errors = threading.Lock(), {}, {}, []
        # One confirmed robots policy per host/session, not one HTTP request
        # per simultaneously scheduled URL. Waiters still test their own path.
        self._robots_inflight = {}
        self._robots_metrics = {'rule_fetches':0,'cache_hits':0,'coalesced_waits':0,
                                'failed_rule_fetches':0,'rule_fetch_seconds':0.0,
                                'coalesced_wait_seconds':0.0}
        self.prepared_pages = {}
        # Ordinary web pages must remain fresh across sequential reads. Share
        # only an identical URL and parser while the same GET is in progress.
        self._web_read_inflight = {}
        self._web_read_metrics = {'retrieval_attempts':0, 'coalesced_waits':0,
                                  'failed_fetches':0, 'retrieval_elapsed_seconds':0.0,
                                  'coalesced_wait_seconds':0.0}
        self._web_status, self._web_hits, self._web_attempts = {}, {}, {}
        self._web_prepared_leads, self._web_pending, self._web_seconds = {}, {}, {}

        # Share only the exact dated official table bytes, within this one
        # Sources session and a bounded refresh window. Every query still
        # runs its own occupation matching and semantic/quote admission.
        self._wage_snapshot, self._wage_inflight = None, None
        self._wage_metrics = {'fetches': 0, 'snapshot_hits': 0, 'coalesced_waits': 0,
                              'unusable_bodies': 0, 'failed_fetches': 0,
                              'transport_seconds': 0.0, 'coalesced_wait_seconds': 0.0}
        self.reviewed = reviewed
        # Read-only price-guide body snapshots for THIS Sources instance (one
        # coordinator/preflight session), never persisted across runs. The raw
        # body, not any question-specific interpretation, is reused.
        self._guide_snapshots, self._guide_inflight = OrderedDict(), {}
        self._guide_bytes = 0
        self._read_metrics = {'live_fetches':0, 'snapshot_hits':0, 'coalesced_waits':0,
                              'prepared_hits':0, 'failed_fetches':0, 'evictions':0,
                              'source_fetch_seconds':0.0, 'coalesced_wait_seconds':0.0}
        if isinstance(prepared, dict):
            for row in prepared.get('search_cache',[]):
                if isinstance(row,dict) and isinstance(row.get('hits'),list) and (row['hits'] or isinstance(row.get('web_search_receipt'),dict) or isinstance(row.get('record_search_receipt'),dict)):
                    key = (row.get('kind'),str(row.get('phrase','')).lower())
                    receipt = row.get('web_search_receipt') if key[0]=='web' else row.get('record_search_receipt')
                    if key[0] in ('web','filing','contracts') and isinstance(receipt,dict):
                        key=(key[0],' '.join(str(row.get('phrase','')).split())[:80].lower())
                        names=('publisher_index','public_web') if key[0]=='web' else (key[0],)
                        providers=receipt.get('providers')
                        valid=(receipt.get('query_key')==key[1] and (key[0]=='web' or receipt.get('kind')==key[0]) and isinstance(providers,dict) and set(providers)==set(names)
                               and all(v in ('RETURNED','FAILED','NOT_RUN') for v in providers.values()))
                        if (valid and receipt.get('status')=='COMPLETE'
                                and all(v=='RETURNED' for v in providers.values())):
                            self.cache[key]=row['hits']
                            self._web_status[key]=dict(providers)
                        else:
                            # Incomplete/malformed transport observations cannot
                            # turn partial leads into a completed cache hit.
                            partial=(valid and receipt.get('status')=='INCOMPLETE'
                                     and any(v!='RETURNED' for v in providers.values()))
                            self._web_status[key]={n:'RETURNED' if partial and providers[n]=='RETURNED' else 'NOT_RUN'
                                                   for n in names}
                            self._web_prepared_leads[key]=row['hits']
                    elif row['hits']:
                        self.cache[key]=row['hits']
            for row in prepared.get('pages',[]):
                body=row.get('text') if isinstance(row,dict) else None
                # A bare wage table URL cannot identify a selected occupation
                # row. The exact inline bodies remain in the query hit cache.
                if isinstance(body,str) and row.get('kind')!='wage' and hashlib.sha256(body.encode()).hexdigest()==row.get('text_sha256'):
                    self.prepared_pages[(row.get('kind'),row.get('url'))]=body

    @property
    def index(self):
        # One construction for concurrent independent ordinary queries.
        # An injected index retains its exact identity. A construction
        # exception is never cached as a successful empty catalogue.
        # Fast path: the fully built reference is published once; do not
        # serialize all subsequent independent queries behind its build lock.
        if self._index is not None:
            return self._index
        with self._index_lock:
            if self._index is None:
                self._index_builds += 1
                started = time.monotonic()
                try:
                    built = Index(self.fetch)
                    self._index_sitemap_requests += built.attempted_sitemaps
                    self._index = built
                finally:
                    self._index_build_seconds += time.monotonic()-started
            return self._index

    def index_snapshot_metrics(self):
        with self._index_lock:
            return {'catalogue_available':self._index is not None,
                    'build_attempts':self._index_builds,
                    'completed_build_sitemap_requests':self._index_sitemap_requests,
                    'sitemap_retry_attempts':getattr(self._index,'retry_attempts',0),
                    'recovered_sitemaps':getattr(self._index,'recovered_sitemaps',0),
                    'unresolved_sitemaps':len(getattr(self._index,'errors',())),
                    'build_wall_seconds':round(self._index_build_seconds,6),
                    'authority':'SESSION_GENERIC_INDEX_TRANSPORT_NOT_COMMERCIAL_READINESS'}

    def prepared_page(self,item):
        return self.prepared_pages.get((item.get('kind'),item.get('url')))


    def wage_snapshot_metrics(self):
        with self.lock:
            return dict(self._wage_metrics, authority='SESSION_OFFICIAL_TABLE_BYTES_ONLY_NOT_WAGE_ADMISSION')

    def _fetch_wage_table(self, url, *, timeout, source):
        if url != WAGE_TABLE or not source:
            return self.fetch(url, timeout=timeout, source=source)
        with self.lock:
            snapshot = self._wage_snapshot
            # Bound the freshness of new occupation queries even in a long
            # research session; do not persist provider data across sessions.
            if snapshot is not None and time.monotonic() - snapshot[0] < 600:
                self._wage_metrics['snapshot_hits'] += 1
                return snapshot[1]
            self._wage_snapshot = None
            pending = self._wage_inflight
            owner = pending is None
            if owner:
                pending = self._wage_inflight = Future()
                self._wage_metrics['fetches'] += 1
            else:
                self._wage_metrics['coalesced_waits'] += 1
        started = time.monotonic()
        if not owner:
            try:
                return pending.result()
            finally:
                with self.lock:
                    self._wage_metrics['coalesced_wait_seconds'] += time.monotonic() - started
        try:
            try:
                raw = self.fetch(url, timeout=timeout, source=source)
            finally:
                with self.lock:
                    self._wage_metrics['transport_seconds'] += time.monotonic() - started
            text = html.unescape(raw.decode('utf8', 'replace'))
            # Reuse only a dated table-shaped response, never an HTTP error,
            # access page or undated/empty response. This is transport
            # identity, not proof that any occupation is the right one.
            dated = bool(re.search(r'May (20\d\d)', text))
            row = bool(re.search(r'^\s*[A-Z][^\n]*?\.{2,}\s+[\d,]+\s+[\d.]+\s+[\d,]+\s+[\d.]+\s*$', text, re.M))
            with self.lock:
                if dated and row:
                    self._wage_snapshot = (time.monotonic(), raw)
                else:
                    self._wage_metrics['unusable_bodies'] += 1
            pending.set_result(raw)
            return raw
        except BaseException as exc:
            with self.lock:
                self._wage_metrics['failed_fetches'] += 1
            pending.set_exception(exc)
            raise
        finally:
            with self.lock:
                self._wage_inflight = None


    def web_search_observation(self, request):
        """Transport only. A successful empty adapter is not market proof."""
        if request.get('kind') != 'web':
            return None
        return self._adapter_search_observation(request)

    def record_search_observation(self, request):
        if request.get('kind') not in ('filing','contracts'):
            return None
        observed = self._adapter_search_observation(request)
        return dict(observed, kind=request['kind']) if observed is not None else None

    def _adapter_search_observation(self, request):
        key = (request.get('kind'), ' '.join(str(request.get('phrase', '')).split())[:80].lower())
        with self.lock:
            state = self._web_status.get(key)
            if state is None:
                return None
            return {'query_key': key[1], 'status': 'COMPLETE' if all(x == 'RETURNED' for x in state.values()) else 'INCOMPLETE',
                    'providers': dict(state), 'attempts_this_session': dict(self._web_attempts.get(key, {})),
                    'adapter_seconds_this_session': dict(self._web_seconds.get(key, {})), 'authority': 'ADAPTER_RETURN_ONLY_NOT_EVIDENCE'}

    def search_preflight(self, request):
        """One CPU-only repair pass for a known adapter failure, never for
        successful empty results. Other adapters are not rerun."""
        rows = self.search(request)
        observed = self.web_search_observation(request) or self.record_search_observation(request)
        if observed and observed['status'] == 'INCOMPLETE':
            rows = self.search(request)
        return rows

    def _search_publisher(self, phrase):
        index = self.index
        leads = index.search(phrase)
        if getattr(index, 'errors', ()):
            # The immutable session catalogue exhausted its bounded source
            # attempts. Preserve ranked partial leads, not a completed search.
            raise web.IncompleteSearchResponse('publisher catalogue has unresolved sitemap failures', leads)
        return leads

    def _search_web(self, key, phrase):
        providers = {'publisher_index': lambda: self._search_publisher(phrase),
                     'public_web': lambda: web_search(phrase, self.fetch)}
        return self._search_adapters(key, phrase, providers)

    def _search_adapters(self, key, phrase, providers):
        # State is keyed by (kind, normalized phrase), including single public
        # record adapters. Failed transport is never a completed empty cache.
        with self.lock:
            if key in self.cache:
                return self.cache[key]
            pending = self._web_pending.get(key)
            owner = pending is None
            if owner:
                pending = self._web_pending[key] = Future()
                status = dict(self._web_status.get(key, {p:'NOT_RUN' for p in providers}))
                hits = dict(self._web_hits.get(key, {}))
                attempts = dict(self._web_attempts.get(key, {}))
                seed = self._web_prepared_leads.get(key, [])
                seconds = dict(self._web_seconds.get(key, {}))
        if not owner:
            return pending.result()
        try:
            for name, job in providers.items():
                if status[name] == 'RETURNED' or attempts.get(name, 0) >= 2:
                    continue
                # A failed immutable publisher catalogue already exhausted its
                # per-sitemap retries. The second per-query preflight pass
                # can repair another provider, not rescore the same index.
                if name == 'publisher_index' and status[name] == 'FAILED' and getattr(self._index, 'errors', ()):
                    continue
                attempts[name] = attempts.get(name, 0) + 1
                began = time.monotonic()
                try:
                    got = job()
                    if not isinstance(got, list):
                        raise ValueError('source adapter did not return a list')
                    retained = hits.get(name, [])
                    hits[name] = retained + [r for r in got if r not in retained]
                    status[name] = 'RETURNED'
                except web.IncompleteSearchResponse as exc:
                    retained = hits.get(name, [])
                    hits[name] = retained + [r for r in exc.leads if r not in retained]
                    status[name] = 'FAILED'
                    with self.lock:
                        self.errors.append({'kind':key[0],'phrase':phrase,'provider':name,'error':str(exc)[:200]})
                except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
                    status[name] = 'FAILED'
                    with self.lock:
                        self.errors.append({'kind':key[0],'phrase':phrase,'provider':name,'error':str(exc)[:200]})
                finally:
                    seconds[name] = seconds.get(name, 0.0) + time.monotonic() - began
            rows = [r for name in providers for r in hits.get(name, [])]
            if seed:
                # Keep the exact already-prepared leads (including curated
                # direct URLs). Only append new distinct rows on recovery.
                rows = seed + [r for r in rows if r not in seed]
            with self.lock:
                self._web_status[key] = status
                self._web_hits[key] = hits
                self._web_attempts[key] = attempts
                self._web_seconds[key] = seconds
                if all(x == 'RETURNED' for x in status.values()):
                    self.cache[key] = rows
            pending.set_result(rows)
            return rows
        except BaseException as exc:
            pending.set_exception(exc)
            raise
        finally:
            with self.lock:
                self._web_pending.pop(key, None)

    def search(self, request):
        """`request` is {"kind": web|filing|wage|contracts, "phrase"}. "web" asks the publishers' lists as well."""
        kind, phrase = request.get('kind'), ' '.join(str(request.get('phrase', '')).split())[:80]
        key = (kind, phrase.lower())
        if kind == 'web':
            return self._search_web(key, phrase)
        if kind in ('filing','contracts'):
            job = (lambda: filings(phrase, self.fetch)) if kind=='filing' else (lambda: contracts(phrase, self.post))
            return self._search_adapters(key, phrase, {kind: job})
        with self.lock:
            if key in self.cache:
                return self.cache[key]
        rows = []
        jobs = {'wage': (lambda: wage(phrase, self._fetch_wage_table),)}.get(kind, ())
        for job in jobs:
            try:
                rows += job()
            except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
                with self.lock:
                    self.errors.append({'kind': kind, 'phrase': phrase, 'error': str(exc)[:200]})
        with self.lock:
            # Transport failure (or a temporarily empty wage answer) is not
            # an exhausted occupation. Permit a later source attempt. All
            # other existing query-cache behavior stays unchanged.
            if kind != 'wage' or rows and all(re.search(r'U\.S\. Bureau of Labor Statistics, May 20\d\d\.', row.get('text', '')) for row in rows):
                self.cache[key] = rows
        return rows

    def robots_snapshot_metrics(self):
        with self.lock:
            return dict(self._robots_metrics, cached_hosts=len(self.robots),
                        authority='SESSION_HOST_RULE_TRANSPORT_ONLY_AGGREGATE_NOT_WALL_TIME')

    def allowed(self, url):
        host = urlsplit(url).hostname
        with self.lock:
            rules = self.robots.get(host)
            if rules is not None:
                self._robots_metrics['cache_hits'] += 1
                return rules.can_fetch(web.CLIENT, url)
            pending = self._robots_inflight.get(host)
            owner = pending is None
            if owner:
                pending = self._robots_inflight[host] = Future()
                self._robots_metrics['rule_fetches'] += 1
            else:
                self._robots_metrics['coalesced_waits'] += 1
        started = time.monotonic()
        if not owner:
            try:
                return pending.result().can_fetch(web.CLIENT, url)
            finally:
                with self.lock:
                    self._robots_metrics['coalesced_wait_seconds'] += time.monotonic()-started
        try:
            rules = urllib.robotparser.RobotFileParser()
            try:
                rules.parse(self.fetch(f'https://{host}/robots.txt').decode('utf8', 'replace').splitlines())
            except web.HTTPError as exc:
                # Preserve the existing explicit absent/denied HTTP policy.
                rules.parse([] if exc.code in (404, 410) else ['User-agent: *', 'Disallow: /'])
            # An unobserved policy (timeout, invalid/blocked URL, etc.) is
            # not an empty allow-all file. Let the existing transport error
            # path hold each caller, without caching a permissive guess.
            with self.lock:
                self.robots[host] = rules
            pending.set_result(rules)
            return rules.can_fetch(web.CLIENT, url)
        except BaseException as exc:
            with self.lock:
                self._robots_metrics['failed_rule_fetches'] += 1
            pending.set_exception(exc)
            raise
        finally:
            with self.lock:
                self._robots_metrics['rule_fetch_seconds'] += time.monotonic()-started
                self._robots_inflight.pop(host,None)

    def _retrieve(self, item, parse):
        if not self.allowed(item['url']):
            raise ValueError('the site asks automated readers not to read this page')
        text = parse(self.fetch(item['url'], timeout=45, source=True).decode('utf8', 'replace'))
        if len(text) < 400:
            raise ValueError('the page has no readable text')
        return text

    def read_snapshot_metrics(self):
        with self.lock:
            return dict(self._read_metrics, cached_pages=len(self._guide_snapshots),
                        cached_body_bytes=self._guide_bytes,
                        authority='SESSION_GUIDE_RETRIEVAL_ONLY_NOT_SEMANTIC_ADMISSION_OR_GPU_WALL_TIME')

    def web_read_metrics(self):
        with self.lock:
            return dict(self._web_read_metrics, inflight=len(self._web_read_inflight),
                        authority='OVERLAPPING_WEB_RETRIEVAL_ONLY_NOT_ADMISSION_OR_WALL_TIME')

    def _read_overlapping_web(self, item, parse):
        # Parser identity, not equality (custom callable equality is not proof
        # that two parsers behave identically). Owner retains parse while open.
        key = (item['url'], id(parse))
        with self.lock:
            pending = self._web_read_inflight.get(key)
            owner = pending is None
            if owner:
                pending = self._web_read_inflight[key] = Future()
                self._web_read_metrics['retrieval_attempts'] += 1
            else:
                self._web_read_metrics['coalesced_waits'] += 1
        started = time.monotonic()
        if not owner:
            try:
                return pending.result()
            finally:
                with self.lock:
                    self._web_read_metrics['coalesced_wait_seconds'] += time.monotonic()-started
        try:
            text = self._retrieve(item, parse)
        except BaseException as exc:
            with self.lock:
                self._web_read_metrics['failed_fetches'] += 1
                self._web_read_metrics['retrieval_elapsed_seconds'] += time.monotonic()-started
                self._web_read_inflight.pop(key)
            pending.set_exception(exc)
            raise
        else:
            # Remove before publishing the result: a subsequent caller must
            # do a fresh GET; only already-attached waiters share these bytes.
            with self.lock:
                self._web_read_metrics['retrieval_elapsed_seconds'] += time.monotonic()-started
                self._web_read_inflight.pop(key)
            pending.set_result(text)
            return text

    def read(self, item, parse):
        """Reuse one successful guide snapshot in the same session. Each actual
        question still gets its own extraction and source/quote admission. Ordinary
        web reads share only concurrent transport; API and filing are unchanged.
        Neither inline bodies nor authenticated preflight snapshots are replaced.
        """
        if item.get('text'):
            return item['text']
        if prepared := self.prepared_page(item):
            with self.lock:
                self._read_metrics['prepared_hits'] += 1
            return prepared
        if item.get('kind') == 'web':
            return self._read_overlapping_web(item, parse)
        if item.get('kind') != 'guide':
            return self._retrieve(item, parse)
        key = (item['url'], parse)
        try:
            hash(key)
        except TypeError:
            return self._retrieve(item, parse)
        with self.lock:
            if key in self._guide_snapshots:
                text, size = self._guide_snapshots[key]
                self._guide_snapshots.move_to_end(key)
                self._read_metrics['snapshot_hits'] += 1
                return text
            pending = self._guide_inflight.get(key)
            owner = pending is None
            if owner:
                pending = self._guide_inflight[key] = Future()
                self._read_metrics['live_fetches'] += 1
            else:
                self._read_metrics['coalesced_waits'] += 1
        started = time.monotonic()
        if not owner:
            try:
                return pending.result()
            finally:
                with self.lock:
                    self._read_metrics['coalesced_wait_seconds'] += time.monotonic()-started
        try:
            text = self._retrieve(item, parse)
            size = len(text.encode('utf8'))
            with self.lock:
                # Bound resource use without truncating the source.
                if size <= 64 * 1024 * 1024:
                    while self._guide_snapshots and (len(self._guide_snapshots) >= 256 or
                            self._guide_bytes + size > 64 * 1024 * 1024):
                        _, (_, old_size) = self._guide_snapshots.popitem(last=False)
                        self._guide_bytes -= old_size
                        self._read_metrics['evictions'] += 1
                    self._guide_snapshots[key] = (text,size)
                    self._guide_bytes += size
            pending.set_result(text)
            return text
        except BaseException as exc:
            with self.lock:
                self._read_metrics['failed_fetches'] += 1
            pending.set_exception(exc)
            raise
        finally:
            with self.lock:
                self._read_metrics['source_fetch_seconds'] += time.monotonic()-started
                self._guide_inflight.pop(key,None)
