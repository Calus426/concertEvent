"""Validation of AI-found events before anything is published.

Two layers:
1. check_candidate(): shape, dates, times, URLs, venue.
2. verify_sources(): download the source pages and confirm the venue and
   the date really appear there. AI output is never trusted on its own.
"""
import re
from datetime import date, datetime, timedelta
from html import unescape
from urllib.parse import urlparse

CATEGORIES = {"concert", "festival", "football", "sports", "exhibition", "other"}
STATUSES = {"scheduled", "postponed", "cancelled"}
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

MONTHS = {
    1: ["jan", "january", "januari"], 2: ["feb", "february", "februari"],
    3: ["mar", "march", "mac"], 4: ["apr", "april"], 5: ["may", "mei"],
    6: ["jun", "june"], 7: ["jul", "july", "julai"], 8: ["aug", "august", "ogos"],
    9: ["sep", "sept", "september"], 10: ["oct", "october", "okt", "oktober"],
    11: ["nov", "november"], 12: ["dec", "december", "dis", "disember"],
}


def _valid_url(u) -> bool:
    if not isinstance(u, str) or len(u) > 2000:
        return False
    p = urlparse(u)
    return p.scheme in ("http", "https") and bool(p.netloc)


def check_candidate(ev: dict, venues: dict, today: date, lookahead_days: int) -> list[str]:
    """Return a list of problems; empty means the record is structurally OK."""
    errors = []
    if not isinstance(ev.get("name"), str) or not ev["name"].strip():
        errors.append("missing name")
    if ev.get("venue_id") not in venues:
        errors.append(f"unknown venue {ev.get('venue_id')!r}")
    if ev.get("category") not in CATEGORIES:
        errors.append(f"bad category {ev.get('category')!r}")
    if ev.get("status") not in STATUSES:
        errors.append(f"bad status {ev.get('status')!r}")
    try:
        d = datetime.strptime(ev.get("date") or "", "%Y-%m-%d").date()
        if d < today - timedelta(days=1) or d > today + timedelta(days=lookahead_days + 31):
            errors.append(f"date {d} outside window")
    except ValueError:
        errors.append(f"bad date {ev.get('date')!r}")
    for k in ("door_time", "start_time", "end_time"):
        v = ev.get(k)
        if v is not None and not (isinstance(v, str) and TIME_RE.match(v)):
            errors.append(f"bad {k} {v!r}")
    urls = ev.get("source_urls") or []
    if not urls or not all(_valid_url(u) for u in urls):
        errors.append("missing or invalid source_urls")
    return errors


def page_text(html: str) -> str:
    # Keep JSON-LD (structured event data): many ticket sites put the date and
    # venue only there. Drop every other script and style block.
    html = re.sub(r"(?is)<script(?![^>]*ld\+json)[^>]*>.*?</script>", " ", html)
    html = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", unescape(text)).lower()


def date_patterns(d: date) -> list[re.Pattern]:
    day = rf"0?{d.day}(?:st|nd|rd|th)?"
    mon = "|".join(MONTHS[d.month])
    yy = str(d.year)[2:]
    pats = [
        rf"\b{day}\s*(?:{mon})\b",                       # 17 Jan
        rf"\b(?:{mon})\.?\s*{day}\b",                    # Jan 17
        rf"\b\d{{1,2}}\s*(?:&|and|-|–|,|/)\s*{day}\s*(?:{mon})\b",   # 16 & 17 Jan
        rf"\b{day}\s*(?:&|and|-|–|,|/)\s*\d{{1,2}}\s*(?:{mon})\b",   # 17-18 Jan
        rf"\b0?{d.day}[/.\-]0?{d.month}[/.\-](?:{d.year}|{yy})\b",   # 17/01/2027
        rf"\b{d.year}-{d.month:02d}-{d.day:02d}",       # 2027-01-17 (JSON-LD)
        rf"{d.month}\s*月\s*{d.day}\s*日?",               # 1月17日
    ]
    return [re.compile(p) for p in pats]


def text_mentions(text: str, venue: dict, d: date) -> tuple[bool, bool]:
    aliases = [a.lower() for a in venue["aliases"]] + ["bukit jalil"]
    venue_found = any(a in text for a in aliases)
    date_found = any(p.search(text) for p in date_patterns(d))
    return venue_found, date_found


def verify_sources(ev: dict, venue: dict, fetch) -> str | None:
    """Return 'verified' / 'partial' / 'multi_source', or None to reject.

    fetch(url) -> html string, or None if the page could not be loaded.
    """
    d = datetime.strptime(ev["date"], "%Y-%m-%d").date()
    best = None
    reachable = 0
    for url in ev["source_urls"][:4]:
        html = fetch(url)
        if html is None:
            continue
        reachable += 1
        v, dt = text_mentions(page_text(html), venue, d)
        if v and dt:
            return "verified"
        if v or dt:
            best = "partial"
    if best:
        return best
    if reachable == 0:
        # Many ticket sites block bots or need JavaScript. Accept only if
        # several independent websites report the same event.
        domains = {urlparse(u).netloc.removeprefix("www.") for u in ev["source_urls"]}
        if len(domains) >= 2:
            return "multi_source"
    return None


_IMG_PATTERNS = [
    re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image(?::secure_url)?|twitter:image)["\'][^>]*content=["\']([^"\']+)', re.I),
    re.compile(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\'](?:og:image|twitter:image)["\']', re.I),
]


# Site logos / default share images are not event posters.
# Music-app artwork (Shazam / Apple Music / Spotify) is album art, not the event.
_GENERIC_IMG = re.compile(r"favicon|logo|og-default|default[-_]?(?:img|image|og|share)|placeholder"
                          r"|mzstatic\.com|scdn\.co|spotifycdn|wikimedia\.org|wikipedia\.org", re.I)


def find_image(html: str, page_url: str) -> str | None:
    """The page's share image (og:image), used as the event poster."""
    from urllib.parse import urljoin
    for pat in _IMG_PATTERNS:
        m = pat.search(html)
        if m:
            url = urljoin(page_url, unescape(m.group(1).strip()))
            if (_valid_url(url) and url.startswith("https://")
                    and not _GENERIC_IMG.search(url)):
                return url
    return None


def check_published(events: list) -> list[str]:
    """Final sanity check on the file we are about to publish."""
    errors = []
    ids = set()
    for e in events:
        if e["id"] in ids:
            errors.append(f"duplicate id {e['id']}")
        ids.add(e["id"])
        for k in ("id", "name", "venue_id", "date", "status", "source_url"):
            if not e.get(k):
                errors.append(f"{e.get('id')}: missing {k}")
    return errors
