"""A candidate's official website (Wikidata "official website", P856): paragraphs from its issues or priorities page,
quoted word for word as "Stated plan". This mainly helps governors and people who never served in Congress.

Polite and quiet: robots.txt is read first and obeyed, pages go through the shared fetcher (cached for a week, at
least 3 s between requests to a host), at most three pages are read per site, and any problem just means no quotes."""
from __future__ import annotations

import re
import time
from typing import Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from .. import issues as I
from .base import FetchError, fetch, min_gap, user_agent

SOURCE_ID = "official_site"
WEEK = 7 * 86400
ISSUE_LINK = re.compile(r"\b(issues?|priorit(y|ies)|platform|agenda|plans?|polic(y|ies)|vision|where .{0,20} stands?|on the issues)\b", re.I)
PLAN_WORDS = re.compile(r"\b(will|plan|plans|fight|fighting|fought|protect|protecting|believe|believes|committed|working|signed|"
                        r"passed|expand|expanded|cut|cutting|invest|invested|investing|secure|securing|ban|banned|support|supports|"
                        r"oppose|opposes|defend|defending|led|delivered|ensure|ensuring|must|priority)\b", re.I)
NOT_ISSUES = re.compile(r"privacy|terms|cookie|legal|disclaimer|donat|contribut|contact|shop|store|volunteer|press|news|login|careers?|jobs", re.I)
BOILERPLATE = re.compile(r"\b(we are required|not responsible|submissions?|cookies?|personal (data|information)|terms of (use|service)|"
                         r"federal election commission|paid for by|all rights reserved|opt[- ]out|unsubscribe|message and data rates)\b", re.I)
MAX_PAGES = 2          # issue pages read per site, after the home page
PER_ISSUE = 2


def host(url: str) -> str:
    return re.sub(r"^www\.", "", urlparse(url).netloc.lower())


def _robots(url: str) -> Optional[RobotFileParser]:
    """The site's robots.txt rules. No robots.txt (404/410) means no rules (an empty parser); any other trouble
    reading it means stay away (None)."""
    p = urlparse(url)
    rp = RobotFileParser()
    try:
        r = fetch(f"{p.scheme}://{p.netloc}/robots.txt", source_id=SOURCE_ID, cache_s=WEEK, retries=[])
    except FetchError as e:
        if e.status in (404, 410):
            rp.parse([])
            return rp
        return None
    rp.parse(r.text.splitlines())
    return rp


def _allowed(url: str) -> bool:
    rp = _robots(url)
    return rp is not None and rp.can_fetch(user_agent(), url)


def _soup(url: str) -> tuple[Optional[BeautifulSoup], str]:
    """(page, final URL after redirects). Checks robots.txt before fetching and again on the page a redirect lands on,
    and honours a Crawl-delay longer than the usual per-host gap."""
    rp = _robots(url)
    if rp is None or not rp.can_fetch(user_agent(), url):
        return None, url
    delay = rp.crawl_delay(user_agent())
    if delay and float(delay) > min_gap(urlparse(url).netloc):
        time.sleep(float(delay) - min_gap(urlparse(url).netloc))
    r = fetch(url, source_id=SOURCE_ID, cache_s=WEEK, retries=[])
    final = r.url or url
    if final != url and not _allowed(final):
        return None, final
    if "html" not in r.headers.get("Content-Type", "html"):
        return None, final
    return BeautifulSoup(r.text, "lxml"), final


def _issue_links(soup: BeautifulSoup, base: str) -> list[str]:
    out: list[str] = []
    for a in soup.find_all("a", href=True):
        href = urljoin(base, a["href"]).split("#")[0]
        label = a.get_text(" ", strip=True)
        if urlparse(href).netloc != urlparse(base).netloc or href.rstrip("/") == base.rstrip("/"):
            continue
        if re.search(r"\.(pdf|jpg|png|zip)$", href, re.I) or NOT_ISSUES.search(urlparse(href).path) or NOT_ISSUES.search(label):
            continue
        if (ISSUE_LINK.search(label) and len(label) < 40) or ISSUE_LINK.search(urlparse(href).path.replace("-", " ").replace("/", " ")):
            if href not in out:
                out.append(href)
    return out[:MAX_PAGES]


def _blocks(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """(nearest heading above, paragraph text) for every paragraph and list item in the page body."""
    for tag in soup(["script", "style", "nav", "footer", "header", "form", "noscript", "aside"]):
        tag.decompose()
    out, heading = [], ""
    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        text = re.sub(r"\s+", " ", el.get_text(" ", strip=True))
        if el.name in ("h1", "h2", "h3", "h4"):
            heading = text[:120]
        elif 60 <= len(text) <= 900:
            out.append((heading, text))
    return out


def extract(soup: BeautifulSoup, url: str, label: str) -> dict[str, list[dict]]:
    """Paragraphs filed under issues: by the heading above them, or by the words in them. Quoted verbatim (the first
    one or two sentences), never rewritten."""
    from ..autoprofile import _clean_quote, split_sentences
    out: dict[str, list[dict]] = {}
    seen: set[str] = set()
    for heading, text in _blocks(soup):
        if not PLAN_WORDS.search(text) or I.skip_sentences().search(text) or BOILERPLATE.search(text):
            continue
        sents = [s for s in (_clean_quote(x) for x in split_sentences(text)) if s]
        if not sents:
            continue
        quote = sents[0] if len(sents) == 1 or len(sents[0]) + len(sents[1]) > 320 else f"{sents[0]} {sents[1]}"
        if quote in seen:
            continue
        for iss in I.all_issues():
            if not iss.text or len(out.get(iss.id, [])) >= PER_ISSUE:
                continue
            by_heading = bool(heading and iss.headings is not None and iss.headings.search(heading))
            by_words = bool(iss.sentences is not None and iss.sentences.search(quote))
            if by_heading or by_words:
                seen.add(quote)
                out.setdefault(iss.id, []).append({"kind": "stated_plan", "text": quote, "source": label, "url": url,
                                                   "sub": iss.sub_for(quote) or iss.sub_for(heading), "rank": 0})
                break
    return out


def plans(site_url: str) -> dict[str, list[dict]]:
    """{issue id: [stated-plan quotes]} from one official site. Empty when nothing usable is found."""
    home, home_url = _soup(site_url)
    if home is None:
        return {}
    label = host(home_url)
    out: dict[str, list[dict]] = {}
    for url in _issue_links(home, home_url):
        try:
            page, page_url = _soup(url)
        except FetchError:
            continue
        if page is None:
            continue
        for iid, items in extract(page, page_url, label).items():
            have = out.setdefault(iid, [])
            have.extend(items[:max(0, PER_ISSUE - len(have))])
    return out
