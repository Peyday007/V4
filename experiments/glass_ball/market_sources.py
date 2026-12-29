"""Where the numbers of ordinary businesses are published, and how GB2 finds the right page without a paid search key.

Web search answers a long question with a dictionary ("how much ..." returns the definition of "much"), so a
candidate's price or cost was almost never found. Four public routes are used instead, and the model chooses among
what they return by title:

  guide      pages listed in the sitemaps that price-guide, trade and small-business publishers offer to automated readers
  web        Bing's public feed, which is good for a short trade phrase ending in "cost" or "price"
  wage       the U.S. Bureau of Labor Statistics' own national table: hourly pay by occupation
  contracts  USAspending's API: public award commitments (not verified payments)
  filing     SEC full-text search (public_discovery)

Everything returned is an untrusted lead until its page is read. A site whose robots.txt refuses this reader is not read.
"""
import gzip
import hashlib
import html
from http.client import HTTPException
import json
import math
import os
import re
import threading
import time
import uuid
import urllib.robotparser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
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

def transport_error_text(exc, limit):
    # HTTP parser exceptions can include arbitrary partial remote bytes or
    # status text. Preserve the failure class, not that untrusted payload.
    return (f'HTTP_TRANSPORT_FAILURE: {type(exc).__name__}' if isinstance(exc, HTTPException)
            else str(exc))[:limit]


class Index:
    """The publishers' own lists of their pages, read once a session and matched on the words of each address."""

    def __init__(self, fetch=web.fetch, sitemaps=SITEMAPS):
        self.pages, self.errors, seen = [], [], set()

        def read(url):
            try:
                raw = fetch(url, timeout=60, source=True)
                raw = gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw
                return re.findall(r'<loc>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</loc>', raw.decode('utf8', 'replace'))
            except (OSError, ValueError, HTTPException, EOFError) as exc:
                self.errors.append({'sitemap': url, 'error': transport_error_text(exc,160)})
                return []
        with ThreadPoolExecutor(6) as pool:
            for urls in pool.map(read, sitemaps):
                for url in urls:
                    path = urlsplit(url).path.rstrip('/')
                    if url in seen or not path or re.search(r'(?:names|slogans|quotes|app)$', path) or not web.public_url(url):
                        continue
                    seen.add(url)
                    self.pages.append((url, frozenset(words(path))))
        self.count = {}
        for _, terms in self.pages:
            for w in terms:
                self.count[w] = self.count.get(w, 0) + 1

    def search(self, phrase, limit=8):
        wanted = set(words(phrase))
        subject = wanted - FILLER
        if not subject or not self.pages:
            return []
        weight = {w: math.log(len(self.pages) / (1 + self.count.get(w, 0))) * (1 if w in subject else 0.35) for w in wanted}
        def matching(least):
            return [(sum(weight[w] for w in wanted & terms) - 0.15 * len(terms - wanted), url)
                    for url, terms in self.pages if len(terms & subject) >= least]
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
    for item in ET.fromstring(raw).findall('.//item'):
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
    return [dict(r, kind='filing', snippet=f'annual report or registration containing {query}') for r in web.parse_filings(raw)[:limit]]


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
    """One public award per attributable record; award amount is not proof of payment."""
    end = today or time.strftime('%Y-%m-%d', time.gmtime())
    start = f'{int(end[:4]) - 2}{end[4:]}'
    got = post('https://api.usaspending.gov/api/v2/search/spending_by_award/', {
        'filters': {'keywords': [phrase], 'award_type_codes': ['A', 'B', 'C', 'D'], 'time_period': [{'start_date': start, 'end_date': end}]},
        'fields': ['Award ID', 'Recipient Name', 'Award Amount', 'Description', 'Start Date', 'Awarding Agency'], 'limit': 10})
    out, seen = [], set()
    for r in got.get('results', []):
        identifier = r.get('generated_internal_id')
        amount = r.get('Award Amount')
        if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',identifier) or identifier in seen:
            continue
        if type(amount) not in (int,float) or not math.isfinite(amount) or amount <= 0:
            continue
        if not all(r.get(k) for k in ('Awarding Agency','Recipient Name','Description','Award ID')):
            continue
        seen.add(identifier)
        text = f"{r['Awarding Agency']} awarded {r['Recipient Name']} ${amount:,.2f} starting {r.get('Start Date')} for: {' '.join(str(r['Description']).split())[:500]} (award {r['Award ID']}). Award commitment, not verified payment or private buyer price."
        out.append({'kind':'contracts','url':'https://www.usaspending.gov/award/'+identifier,'title':str(r['Award ID'])+' federal contract award','snippet':text[:300],'text':text})
    return out


class Sources:
    def __init__(self, index=None, fetch=web.fetch, post=post_json, prepared=None, reviewed=None):
        self.reviewed = reviewed
        self.fetch, self.post = fetch, post
        self.index = index if index is not None else Index(fetch)
        self.lock, self.robots, self.cache, self.errors = threading.Lock(), {}, {}, []
        self._search_diagnostics = {}
        self._search_acquisitions = {}
        # Only active/queued exact search keys own a lock. Never hold the
        # global cache lock while invoking a provider or waiting for a key.
        self._search_key_locks = {}
        self._robots_key_locks = {}
        self._robots_provider_holds = {}
        self.prepared_pages = {}
        if isinstance(prepared, dict):
            for row in prepared.get('search_cache',[]):
                if isinstance(row,dict) and isinstance(row.get('hits'),list) and row['hits']:
                    self.cache[(row.get('kind'),str(row.get('phrase','')).lower())]=row['hits']
            for row in prepared.get('pages',[]):
                body=row.get('text') if isinstance(row,dict) else None
                if isinstance(body,str) and hashlib.sha256(body.encode()).hexdigest()==row.get('text_sha256'):
                    self.prepared_pages[(row.get('kind'),row.get('url'))]=body

    def prepared_page(self,item):
        return self.prepared_pages.get((item.get('kind'),item.get('url')))


    def search(self, request):
        """`request` is {"kind": web|filing|wage|contracts, "phrase"}. "web" asks the publishers' lists as well."""
        return self._search(request, retry_failed_empty=False)[0]

    def search_with_diagnostics(self, request):
        """Return (untrusted hits, bounded failure marker), permitting a real failed-empty retry.

        Legacy search and its raw-list cache stay compatible; partial hits
        remain usable leads, and a cache hit preserves known route failures.
        This does not establish source freshness or absence of demand.
        """
        return self._search(request, retry_failed_empty=True)[:2]

    def search_with_acquisition(self, request):
        """Untrusted route-invocation lineage, not authenticated source freshness.

        One ID per invocation of configured search routes; a cache replay
        preserves that ID. Prepared/external cache entries have no observed ID.
        """
        return self._search(request, retry_failed_empty=True)

    def refresh_search_with_acquisition(self, request):
        """Explicit exact-query route invocation, bypassing this result cache."""
        return self._search(request, retry_failed_empty=True, force_refresh=True)

    @staticmethod
    def _search_cache_digest(rows):
        # The legacy list is intentionally exposed and mutable. A changed
        # cache entry must not borrow an old route ID or clean diagnostic.
        try:
            return hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=True,allow_nan=False,
                                             separators=(',',':')).encode()).hexdigest()
        except (TypeError,ValueError,RecursionError):
            return None

    def _search_cache_lineage(self,key,rows):
        previous=self._search_acquisitions.get(key)
        if (previous and previous[0] is rows and previous[2] is not None
                and previous[2]==self._search_cache_digest(rows)):
            return self._search_diagnostics[key],previous[1]
        return 'SEARCH_CACHE_COMPLETENESS_UNKNOWN',None

    def _search(self, request, *, retry_failed_empty, force_refresh=False):
        kind, phrase = request.get('kind'), ' '.join(str(request.get('phrase', '')).split())[:80]
        key = (kind, phrase.lower())
        # Deliberately requested refresh is its own invocation, even when
        # an ordinary acquisition is pending. Retain the established guard
        # against late failed-empty responses replacing usable cache entries.
        if force_refresh:
            return self._search_exact_key(kind, phrase, key,
                retry_failed_empty=retry_failed_empty, force_refresh=True)
        with self.lock:
            entry = self._search_key_locks.get(key)
            if entry is None:
                entry = [threading.Lock(), 0]
                self._search_key_locks[key] = entry
            entry[1] += 1
        try:
            # Recheck the cache after the previous same-key invocation has
            # completed. A concurrent clean/usable acquisition is reusable;
            # failed-empty diagnostic retries remain available.
            with entry[0]:
                return self._search_exact_key(kind, phrase, key,
                    retry_failed_empty=retry_failed_empty, force_refresh=force_refresh)
        finally:
            with self.lock:
                entry[1] -= 1
                if not entry[1]:
                    del self._search_key_locks[key]

    def _search_exact_key(self, kind, phrase, key, *, retry_failed_empty, force_refresh):
        provider_key = {"kind": kind, "phrase": key[1]}
        with self.lock:
            if not force_refresh and key in self.cache:
                rows = self.cache[key]
                diagnostic,acquisition_id = self._search_cache_lineage(key,rows)
                if not (retry_failed_empty and not rows and diagnostic):
                    return rows, diagnostic, {"id": acquisition_id, "mode": "CACHE_REPLAY" if acquisition_id else "CACHE_UNOBSERVED",
                                              "provider_key": provider_key}
        rows = []
        failed = 0
        jobs = {'web': (lambda: self.index.search(phrase), lambda: web_search(phrase, self.fetch)), 'filing': (lambda: filings(phrase, self.fetch),),
                'wage': (lambda: wage(phrase, self.fetch),), 'contracts': (lambda: contracts(phrase, self.post),)}.get(kind, ())
        acquisition_id = uuid.uuid4().hex if jobs else None
        for job in jobs:
            try:
                rows += job()
            except (OSError, ValueError, KeyError, TypeError, ET.ParseError, HTTPException) as exc:
                failed += 1
                with self.lock:
                    self.errors.append({'kind': kind, 'phrase': phrase, 'error': transport_error_text(exc,200)})
        markers = []
        if failed:
            markers.append(f'SEARCH_PROVIDER_FAILURE: {failed}/{len(jobs)} routes failed')
        if not jobs:
            markers.append('UNKNOWN_SEARCH_KIND')
        if kind == 'web' and getattr(self.index, 'errors', ()):
            # The index is constructed once per instance; its retained
            # sitemap failures are distinct from this query's route failures.
            markers.append('SEARCH_INDEX_INCOMPLETE')
        diagnostic = '; '.join(markers) or None
        with self.lock:
            # A failed refresh/retry must not evict an already cached usable
            # or successfully empty result. Return this exact
            # invocation's result and marker, not another query's diagnostics.
            if not (not rows and diagnostic and key in self.cache and
                    (self.cache[key] or self._search_cache_lineage(key,self.cache[key])[0] is None)):
                self.cache[key] = rows
                self._search_diagnostics[key] = diagnostic
                self._search_acquisitions[key] = (rows, acquisition_id, self._search_cache_digest(rows))
        return rows, diagnostic, {"id": acquisition_id, "mode": "ACQUIRED" if jobs else "NO_ROUTE",
                                  "provider_key": provider_key}

    def allowed(self, url):
        host = urlsplit(url).hostname
        with self.lock:
            entry = self._robots_key_locks.get(host)
            if entry is None:
                entry = [threading.Lock(), 0]
                self._robots_key_locks[host] = entry
            entry[1] += 1
        try:
            # Within this reader, concurrent exact-host reads share a
            # completed policy; other hosts remain independent.
            with entry[0]:
                with self.lock:
                    rules = self.robots.get(host)
                    hold = self._robots_provider_holds.get(host)
                if hold:
                    raise OSError(hold)
                if rules is None:
                    rules = urllib.robotparser.RobotFileParser()
                    try:
                        # A partial native robots response cannot establish
                        # permission: a disallow may have been omitted.
                        policy_kwargs = {'require_complete': True} if self.fetch is web.fetch else {}
                        policy = self.fetch(f'https://{host}/robots.txt', **policy_kwargs).decode('utf-8-sig', 'replace')
                        # Successful HTTP status alone is not a usable robots
                        # file. Recognize common HTML challenge/error pages.
                        if re.match(r'\s*<(?:!doctype\s+html\b|html\b|head\b|body\b)', policy, re.I):
                            raise ValueError('HTML response instead of robots policy')
                        rules.parse(policy.splitlines())
                    except web.HTTPError as exc:
                        marker = f'ROBOTS_POLICY_UNAVAILABLE: HTTP {exc.code}'
                        # A rate limit or explicit Retry-After takes priority
                        # over status inference. Do not automatically retry.
                        if exc.code == 429 or (exc.headers and exc.headers.get('Retry-After') is not None):
                            with self.lock:
                                self._robots_provider_holds[host] = marker
                            raise OSError(marker) from None
                        if exc.code in (404, 410):
                            rules.parse([])
                        elif exc.code in (401, 403):
                            rules.parse(['User-agent: *', 'Disallow: /'])
                        else:
                            raise OSError(marker) from None
                    except HTTPException:
                        # The existing collection path preserves this exact
                        # bounded transport failure class, never page content.
                        raise
                    except (OSError, ValueError) as exc:
                        # DNS, timeout, bounded-response and similar failures
                        # cannot establish permission or an explicit opt-out.
                        raise OSError(f'ROBOTS_POLICY_UNAVAILABLE: {type(exc).__name__}') from None
                    with self.lock:
                        self.robots[host] = rules
                # Match the user agent emitted by public_discovery.fetch.
                return rules.can_fetch(os.environ.get('GB2_USER_AGENT') or web.CLIENT, url)
        finally:
            with self.lock:
                entry[1] -= 1
                if not entry[1]:
                    del self._robots_key_locks[host]

    def read(self, item, parse, *, require_complete=False):
        """The page's text, or a stated reason it could not be read. API answers carry their own text."""
        if item.get('text'):
            return item['text']
        if prepared := self.prepared_page(item):
            return prepared
        if not self.allowed(item['url']):
            raise ValueError('the site asks automated readers not to read this page')
        # The built-in transport can enforce policy before every redirect.
        # Preserve the existing injected-reader signature: caller-supplied
        # transports remain responsible for their own redirect enforcement.
        kwargs = {'timeout': 45, 'source': True}
        if self.fetch is web.fetch:
            kwargs['redirect_allowed'] = self.allowed
            if require_complete:
                kwargs['require_complete'] = True
        text = parse(self.fetch(item['url'], **kwargs).decode('utf8', 'replace'))
        if len(text) < 400:
            raise ValueError('the page has no readable text')
        return text
