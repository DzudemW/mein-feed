#!/usr/bin/env python3
"""Mein Feed: holt Meldungen, Fußballtabellen und Wissenskarten und schreibt docs/feed.json.

Läuft in GitHub Actions, braucht nur die Python-Standardbibliothek.
Quellen und Ligen stehen in sources.json.

Umgebungsvariablen (optional):
  FEED_CONFIG  Pfad zur Konfiguration (Standard: sources.json neben diesem Skript)
  FEED_OUT     Ausgabeordner (Standard: docs)
  PREV_URL     Adresse des zuletzt veröffentlichten feed.json. Fällt eine Quelle aus,
               werden ihre letzten Meldungen übernommen, und schon geladene Bilder
               müssen nicht neu gesucht werden.
"""
import base64
import hashlib
import html
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:  # pragma: no cover
    BERLIN = timezone(timedelta(hours=1))

ROOT = os.path.dirname(os.path.abspath(__file__))
CONF_PATH = os.environ.get("FEED_CONFIG", os.path.join(ROOT, "sources.json"))
OUT = os.environ.get("FEED_OUT", os.path.join(ROOT, "docs"))
PREV_URL = os.environ.get("PREV_URL", "")

UA_BROWSER = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0 Safari/537.36")
UA_WIKI = "MeinFeed/2.0 (privater Nachrichtenleser auf GitHub Actions)"
NOW = datetime.now(timezone.utc)
ENRICH_LIMIT = 180          # höchstens so viele Artikelseiten pro Lauf nach Bild/Teaser durchsuchen
PER_FEED = 25               # höchstens so viele Meldungen pro Feed


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ───────────────────────── HTTP ─────────────────────────

def get(url, limit=4_000_000, timeout=20, ua=None, accept=None):
    req = urllib.request.Request(url, headers={
        "User-Agent": ua or UA_BROWSER,
        "Accept": accept or "*/*",
        "Accept-Language": "de-DE,de;q=0.9,en;q=0.5",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit)
        return data, r.headers.get("Content-Type", ""), r.geturl()


def as_text(data, ctype=""):
    m = re.search(r"charset=([\w-]+)", ctype or "", re.I)
    enc = m.group(1) if m else None
    if not enc:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", data[:5000], re.I)
        enc = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    try:
        return data.decode(enc, "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


# ───────────────────────── Text ─────────────────────────

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
TAIL_RE = re.compile(r"\s*(\[\s*(…|\.\.\.)\s*\]|\(\s*mehr\s*\)|mehr\s*(»|>>|…|\.\.\.)?|weiterlesen\s*(»|>>|…)?)\s*$", re.I)


def clean(t, n=None):
    if not t:
        return ""
    t = html.unescape(t)
    t = TAG_RE.sub(" ", t)
    t = html.unescape(t)
    t = WS_RE.sub(" ", t).strip()
    t = TAIL_RE.sub("", t).strip()
    if n and len(t) > n:
        t = t[:n].rsplit(" ", 1)[0].rstrip(",;:–-") + " …"
    return t


def when(s):
    s = (s or "").strip()
    if not s:
        return None
    d = None
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d is None:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


STOP = set("""
aber alle allem allen aller alles also auch auf aus bei beim bin bis bist dabei damit dann darf darum das dass
dem den denen der des dessen die dies diese diesem diesen dieser dieses doch dort durch ein eine einem einen
einer eines er es etwa euch für gegen gibt hab habe haben hat hatte hier hin hinter ihm ihn ihr ihre im in ins
ist ja jetzt kann kein keine können man mehr mit muss nach nicht noch nun nur ob oder ohne schon sehr sein
seine sich sie sind so soll sollen über um und uns unser unter vom von vor war waren was weil welche wenn wer
werden wie wieder will wir wird wo zu zum zur zwei drei neue neuer neues neuen erste ersten jahr jahre jahren
heute gestern morgen woche wochen sagt sagte laut wegen trotz sowie bereits immer einmal viele mehrere
the and for with from that this you are was
""".split())
TOKEN_RE = re.compile(r"[a-zäöüß0-9]+")


def tokens(text):
    out = set()
    for w in TOKEN_RE.findall((text or "").lower()):
        if len(w) < 4 or w in STOP or w.isdigit():
            continue
        out.add(w[:7])
    return out


# ───────────────────────── Feeds lesen ─────────────────────────

IMG_EXT = re.compile(r"\.(jpe?g|png|webp|gif|avif)(\?|$)", re.I)
IMG_IN_HTML = re.compile(r"<img[^>]+?src=[\"']([^\"']+)[\"']", re.I)


def ln(tag):
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _media(c, it):
    """media:content / media:thumbnail / enclosure → Bild (größtes bis 1600 px)."""
    url = c.get("url") or c.get("href")
    if not url:
        return
    typ = (c.get("type") or "").lower()
    medium = (c.get("medium") or "").lower()
    if not (typ.startswith("image") or medium == "image" or IMG_EXT.search(url)):
        return
    try:
        w = int(c.get("width") or 0)
    except ValueError:
        w = 0
    if not it["img"] or (w > it["_imgw"] and w <= 1600):
        it["img"], it["_imgw"] = url, w


def parse_feed(raw):
    head = raw[:6000].lower()
    if b"<!entity" in head:
        raise ValueError("Feed mit DTD-Entities abgelehnt")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return parse_feed_lenient(raw)
    items = []
    for el in root.iter():
        if ln(el.tag) not in ("item", "entry"):
            continue
        it = {"title": "", "link": "", "desc": "", "body": "", "date": "", "img": "", "_imgw": 0,
              "source": "", "source_url": ""}
        for c in el:
            cn = ln(c.tag)
            txt = (c.text or "").strip()
            if cn == "title":
                it["title"] = "".join(c.itertext()).strip() if len(c) else txt
            elif cn == "link":
                href = c.get("href")
                if href:
                    rel = c.get("rel", "alternate")
                    if rel == "alternate" and not it["link"]:
                        it["link"] = href
                    elif rel == "enclosure":
                        _media(c, it)
                elif txt and not it["link"]:
                    it["link"] = txt
            elif cn in ("content", "thumbnail") and (c.get("url") or c.get("href")):
                _media(c, it)
            elif cn == "group":
                for g in c:
                    if ln(g.tag) in ("content", "thumbnail"):
                        _media(g, it)
            elif cn == "enclosure":
                _media(c, it)
            elif cn in ("description", "summary", "abstract"):
                if not it["desc"]:
                    it["desc"] = "".join(c.itertext()) if len(c) else (c.text or "")
            elif cn in ("encoded", "content"):
                it["body"] = "".join(c.itertext()) if len(c) else (c.text or "")
            elif cn in ("pubdate", "published", "updated", "date", "issued", "modified"):
                if not it["date"]:
                    it["date"] = txt
            elif cn == "source":
                it["source"] = txt
                it["source_url"] = c.get("url", "")
            elif cn == "image" and not it["img"]:
                u = c.get("href") or c.get("url") or txt
                if u and u.startswith("http"):
                    it["img"] = u
        if not it["desc"] and it["body"]:
            it["desc"] = it["body"]
        if not it["img"]:
            m = IMG_IN_HTML.search(it["desc"] or "") or IMG_IN_HTML.search(it["body"] or "")
            if m:
                it["img"] = m.group(1)
        items.append(it)
    return items


def _cdata(s):
    s = s.strip()
    m = re.match(r"<!\[CDATA\[(.*)\]\]>$", s, re.S)
    return m.group(1) if m else s


def parse_feed_lenient(raw):
    """Für fehlerhaftes XML: Meldungen per Mustersuche herauslösen."""
    s = raw.decode("utf-8", "replace")
    out = []
    for m in re.finditer(r"<(item|entry)\b.*?</\1>", s, re.S | re.I):
        b = m.group(0)

        def tag(name):
            t = re.search(r"<%s\b[^>]*>(.*?)</%s>" % (name, name), b, re.S | re.I)
            return _cdata(t.group(1)) if t else ""
        link = tag("link")
        if not link:
            h = re.search(r"<link\b[^>]*href=[\"']([^\"']+)", b, re.I)
            link = h.group(1) if h else ""
        desc = tag("description") or tag("summary") or tag("content:encoded") or tag("content")
        img = ""
        for pat in (r"<media:content[^>]+url=[\"']([^\"']+)", r"<media:thumbnail[^>]+url=[\"']([^\"']+)",
                    r"<enclosure[^>]+url=[\"']([^\"']+\.(?:jpe?g|png|webp)[^\"']*)"):
            h = re.search(pat, b, re.I)
            if h:
                img = h.group(1)
                break
        if not img:
            h = IMG_IN_HTML.search(html.unescape(desc))
            img = h.group(1) if h else ""
        src = re.search(r"<source\b([^>]*)>(.*?)</source>", b, re.S | re.I)
        src_url = re.search(r"url=[\"']([^\"']+)", src.group(1)).group(1) if src and "url=" in src.group(1) else ""
        out.append({"title": tag("title"), "link": html.unescape(link.strip()), "desc": desc, "body": "",
                    "date": tag("pubDate") or tag("published") or tag("updated") or tag("dc:date"),
                    "img": html.unescape(img), "_imgw": 0,
                    "source": clean(src.group(2)) if src else "", "source_url": src_url})
    if not out:
        raise ValueError("Kein gültiger Feed")
    return out


def discover_feeds(site):
    """Sucht RSS/Atom-Links auf der Startseite einer Zeitung."""
    data, ctype, final = get(site, limit=1_500_000, timeout=20)
    page = as_text(data, ctype)
    found = []
    for m in re.finditer(r"<link\b[^>]+>", page, re.I):
        tag = m.group(0)
        if not re.search(r"type=[\"']application/(rss|atom)\+xml", tag, re.I):
            continue
        h = re.search(r"href=[\"']([^\"']+)", tag, re.I)
        if h:
            found.append(urllib.parse.urljoin(final, html.unescape(h.group(1))))
    for path in ("/feed/", "/rss", "/index.rss", "/rss.xml", "/feed.rss"):
        found.append(urllib.parse.urljoin(final, path))
    seen, out = set(), []
    for u in found:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


# ───────────────────────── Einordnung ─────────────────────────

PATH_RULES = [
    ("/ausland", "welt"), ("/international", "welt"), ("/schweiz", "welt"), ("/politik/europa", "welt"),
    ("/netzwelt", "tech"), ("/digital", "tech"), ("/technologie", "tech"), ("/technik", "tech"), ("/tech/", "tech"),
    ("/wissenschaft", "wissen"), ("/wissen", "wissen"), ("/gesundheit", "wissen"), ("/geschichte", "wissen"),
    ("/klima", "wissen"),
    ("/wirtschaft", "wirtschaft"), ("/finanzen", "wirtschaft"), ("/unternehmen", "wirtschaft"), ("/boerse", "wirtschaft"),
    ("/geld", "wirtschaft"),
    ("/sport", "sport"), ("/fussball", "sport"),
    ("/kultur", "kultur"), ("/feuilleton", "kultur"),
    ("/panorama", "panorama"), ("/gesellschaft", "panorama"), ("/vermischtes", "panorama"), ("/leben", "panorama"),
    ("/inland", "politik"), ("/politik", "politik"), ("/deutschland", "politik"),
]
KEYWORDS = {
    "tech": ["künstliche intelligenz", " ki ", "ki-", "openai", "anthropic", "chatgpt", "nvidia", "software", "cyber",
             "hacker", "apple", "google", "microsoft", "smartphone", "internet", "chip", "linux", "datenschutz",
             "digital", "roboter"],
    "wirtschaft": ["börse", "dax", "aktie", "inflation", "zins", "konjunktur", "konzern", "bank", "wirtschaft",
                   "handel", "zoll", "gewinn", "umsatz", "arbeitsmarkt", "insolvenz", "ezb", "milliarden"],
    "welt": ["usa", "trump", "china", "russland", "ukraine", "israel", "gaza", "iran", "nato", "eu-", "brüssel",
             "frankreich", "großbritannien", "präsident", "un-"],
    "politik": ["bundestag", "bundesregierung", "kanzler", "merz", "koalition", "spd", "cdu", "csu", "grüne", "afd",
                "linke", "minister", "haushalt", "landtag", "wahl"],
    "sport": ["bundesliga", "fußball", "dfb", "champions league", "tennis", "formel 1", "olympia", "handball",
              "trainer", "tor ", "spieltag"],
    "wissen": ["forscher", "studie", "wissenschaft", "klima", "nasa", "medizin", "gesundheit", "weltraum",
               "evolution", "archäolog", "physik"],
    "kultur": ["film", "buch", "roman", "theater", "museum", "musik", "konzert", "ausstellung", "serie"],
}
DEPTH_RE = re.compile(
    r"\b(analyse|hintergrund|erklärt|erklärung|erklärstück|faq|fragen und antworten|was bedeutet|was steckt|"
    r"was ist(?! neu)|wie funktioniert|so funktioniert|warum|weshalb|wieso|faktencheck|faktenfinder|einordnung|"
    r"überblick|das müssen sie wissen|was sie wissen müssen|interview|essay)\b", re.I)


def classify(url, text, default, fixed=False):
    if fixed:
        return default
    path = urllib.parse.urlsplit(url).path.lower()
    for frag, topic in PATH_RULES:
        if frag in path:
            return topic
    t = " " + text.lower() + " "
    best, n = default, 0
    for topic, words in KEYWORDS.items():
        c = sum(1 for w in words if w in t)
        if c > n:
            best, n = topic, c
    return best


def domain_of(url):
    host = urllib.parse.urlsplit(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def norm_url(u):
    try:
        p = urllib.parse.urlsplit(u.strip())
    except ValueError:
        return u
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith(("utm_", "wt_", "xtor"))]
    return urllib.parse.urlunsplit((p.scheme, p.netloc.lower(), p.path, urllib.parse.urlencode(q), ""))


def norm_img(u, base=""):
    if not u:
        return ""
    u = html.unescape(u.strip())
    if u.startswith("//"):
        u = "https:" + u
    if base:
        u = urllib.parse.urljoin(base, u)
    if not u.startswith(("http://", "https://")):
        return ""
    name = urllib.parse.urlsplit(u).path.lower()
    if re.search(r"(1x1|spacer|pixel|blank|transparent|placeholder|/logo|logo[-_.])", name):
        return ""
    if u.startswith("http://"):
        u = "https://" + u[7:]
    return u


def item_id(url):
    return hashlib.sha1(norm_url(url).encode("utf-8")).hexdigest()[:12]


# ───────────────────────── Quellen abrufen ─────────────────────────

def fetch_source(src):
    """Gibt (Rohmeldungen, verwendete Feed-Adresse) zurück oder wirft den letzten Fehler."""
    last = None
    cands = list(src.get("feeds") or [])
    for attempt in range(2):
        for url in cands:
            try:
                data, _, _ = get(url, timeout=25)
                rows = parse_feed(data)
                if rows:
                    return rows, url
                last = ValueError("Feed leer")
            except Exception as e:  # noqa: BLE001
                last = e
        if attempt == 0 and src.get("site"):
            try:
                cands = [u for u in discover_feeds(src["site"]) if u not in cands]
            except Exception as e:  # noqa: BLE001
                last = e
                break
    raise last or ValueError("keine Feed-Adresse")


def build_items(src, rows, kind, max_age_h, gn=None, allowed=None):
    items = []
    for r in rows[:PER_FEED * (3 if gn else 1)]:
        link = (r["link"] or "").strip()
        if not link.startswith(("http://", "https://")):
            continue
        title = clean(r["title"], 220)
        if not title:
            continue
        source, domain = src.get("name", ""), domain_of(link)
        if gn is not None:
            source = clean(r.get("source")) or ""
            domain = domain_of(r.get("source_url") or "")
            if not domain or not any(domain == d or domain.endswith("." + d) for d in allowed):
                continue
            if source and title.endswith(" - " + source):
                title = title[: -len(source) - 3].strip()
            elif " - " in title:
                head, tail = title.rsplit(" - ", 1)
                if len(tail) < 45:
                    title = head.strip()
            source = source or domain
        d = when(r["date"])
        if d and NOW - d > timedelta(hours=max_age_h):
            continue
        if d and d - NOW > timedelta(hours=2):
            d = NOW
        summary = "" if gn is not None else clean(r["desc"], 340)
        if summary and summary.lower()[:60] == title.lower()[:60]:
            summary = ""
        text = title + " " + summary
        topic_default = (gn or src).get("topic", "politik")
        topic = classify(link, text, topic_default, fixed=bool(gn is not None or src.get("fixed_topic")))
        depth = bool(src.get("depth")) or bool(DEPTH_RE.search(title)) or bool(
            re.search(r"/(analyse|hintergrund|faktenfinder|faq|erklaer)", link.lower()))
        items.append({
            "id": item_id(link), "source": source, "domain": domain, "topic": topic,
            "league": (gn or {}).get("league", ""), "kind": kind,
            "title": title, "summary": summary, "url": norm_url(link) if "news.google." not in link else link,
            "img": norm_img(r.get("img"), link),
            "ts": int((d or NOW).timestamp() * 1000), "dated": bool(d),
            "depth": depth,
        })
    return items


def google_news_url(q, days):
    query = "%s when:%dd" % (q, max(1, days))
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query, "hl": "de", "gl": "DE", "ceid": "DE:de"})


def gn_decode(link):
    """Ältere Google-News-Links enthalten die Zieladresse base64-kodiert."""
    m = re.search(r"/articles/([A-Za-z0-9_-]+)", link)
    if not m:
        return ""
    s = m.group(1)
    try:
        raw = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except Exception:  # noqa: BLE001
        return ""
    h = re.search(rb"https?://[\x21-\x7e]+", raw)
    if not h:
        return ""
    u = h.group(0).decode("ascii", "ignore")
    u = re.split(r"[\x00-\x20\"'<>]", u)[0]
    return u if "news.google." not in u else ""


# ───────────────────────── Bilder und Teaser nachladen ─────────────────────────

META_PATS = {
    "img": [r'<meta[^>]+(?:property|name)=["\'](?:og:image|og:image:url|twitter:image|twitter:image:src)["\'][^>]*?content=["\']([^"\']+)',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*?(?:property|name)=["\'](?:og:image|twitter:image)["\']'],
    "desc": [r'<meta[^>]+(?:property|name)=["\'](?:og:description|description)["\'][^>]*?content=["\']([^"\']+)',
             r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*?(?:property|name)=["\'](?:og:description|description)["\']'],
}


def enrich_one(it):
    url = it["url"]
    try:
        if "news.google." in url:
            real = gn_decode(url)
            if not real:
                data, ctype, final = get(url, limit=200_000, timeout=12)
                if "news.google." in final:
                    return it
                real = final
            url = real
        data, ctype, final = get(url, limit=500_000, timeout=12)
        if "html" not in (ctype or "html"):
            return it
        page = as_text(data, ctype)
        if "news.google." in it["url"]:
            it["gid"] = it["id"]
            it["url"] = final
            it["id"] = item_id(final)
        if not it["img"]:
            for p in META_PATS["img"]:
                m = re.search(p, page, re.I)
                if m:
                    it["img"] = norm_img(m.group(1), final)
                    break
        if not it["summary"]:
            for p in META_PATS["desc"]:
                m = re.search(p, page, re.I)
                if m:
                    s = clean(m.group(1), 340)
                    if s and s.lower()[:60] != it["title"].lower()[:60]:
                        it["summary"] = s
                    break
    except Exception:  # noqa: BLE001
        pass
    it["enriched"] = True
    return it


# ───────────────────────── Gleiche Geschichte, mehrere Zeitungen ─────────────────────────

def cluster(items):
    toks = [tokens(i["title"]) for i in items]
    parent = list(range(len(items)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    index = {}
    for i, ts in enumerate(toks):
        for t in ts:
            index.setdefault(t, []).append(i)
    for i, ts in enumerate(toks):
        if len(ts) < 2:
            continue
        cand = {}
        for t in ts:
            for j in index[t]:
                if j > i:
                    cand[j] = cand.get(j, 0) + 1
        for j, shared in cand.items():
            if shared < 2 or items[i]["source"] == items[j]["source"]:
                continue
            if abs(items[i]["ts"] - items[j]["ts"]) > 36 * 3600 * 1000:
                continue
            jac = shared / len(ts | toks[j])
            if jac >= 0.4 or (shared >= 3 and jac >= 0.3):
                parent[find(j)] = find(i)
    for i, it in enumerate(items):
        it["cluster"] = items[find(i)]["id"]


# ───────────────────────── Fußball (hessenschau.de) ─────────────────────────

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.stack, self.row, self.cell, self.skip = [], [], None, None, 0
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        elif tag == "table":
            self.stack.append([])
        elif tag == "tr" and self.stack:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.skip = max(0, self.skip - 1)
        elif tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(WS_RE.sub(" ", "".join(self.cell)).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None and self.stack:
            if any(self.row):
                self.stack[-1].append(self.row)
            self.row = None
        elif tag == "table" and self.stack:
            self.tables.append(self.stack.pop())

    def handle_data(self, d):
        if self.skip:
            return
        if self.cell is not None:
            self.cell.append(d)
        self.text.append(d)


SCORE_RE = re.compile(r"^(\d+|-)\s*:\s*(\d+|-)")
DATE_RE = re.compile(r"(\d{2}\.\d{2}\.\d{4})(?:\s+(\d{1,2}:\d{2}))?")


def parse_hessenschau(page):
    p = TableParser()
    p.feed(page)
    text = WS_RE.sub(" ", " ".join(p.text))
    md = re.search(r"Spielplan[^:]*:\s*(\d+)\.\s*Spieltag", text) or re.search(r"(\d+)\.\s*Spieltag", text)
    season = re.search(r"(\d{4}/\d{4})", text)
    fixtures, table = [], []
    last_date = ""
    for tbl in p.tables:
        for row in tbl:
            cells = [c for c in row if c != ""] or row
            score_i = next((i for i, c in enumerate(cells) if SCORE_RE.match(c) and ":" in c and i > 0), None)
            if score_i is not None and len(cells) <= 5:
                teams = cells[score_i - 1]
                if ":" not in teams:
                    continue
                home, away = [x.strip() for x in teams.split(":", 1)]
                if not home or not away:
                    continue
                dm = next((DATE_RE.search(c) for c in cells[:score_i - 1] if DATE_RE.search(c)), None)
                if dm:
                    last_date = dm.group(1) + (" " + dm.group(2) if dm.group(2) else "")
                sm = SCORE_RE.match(cells[score_i])
                score = "%s:%s" % (sm.group(1), sm.group(2))
                fixtures.append({"d": last_date, "h": home, "g": away, "s": score if "-" not in score else ""})
                continue
            if len(cells) >= 8 and re.fullmatch(r"\d{1,2}\.?", cells[0]) and any(
                    re.fullmatch(r"\d+:\d+", c) for c in cells):
                row = cells
                nums = row[2:]
                goals = next((c for c in nums if re.fullmatch(r"\d+:\d+", c)), "")
                ints = [c for c in nums if re.fullmatch(r"-?\d+", c)]
                if len(ints) < 4:
                    continue
                table.append({"p": int(row[0].rstrip(".")), "t": row[1], "sp": int(ints[0]),
                              "s": int(ints[1]) if len(ints) > 1 else 0,
                              "u": int(ints[2]) if len(ints) > 2 else 0,
                              "n": int(ints[3]) if len(ints) > 3 else 0,
                              "tore": goals, "diff": int(ints[-2]) if len(ints) >= 6 else 0, "pkt": int(ints[-1])})
    # doppelte Tabellen (z. B. Heim/Auswärts) entfernen: nur die erste vollständige behalten
    seen, uniq = set(), []
    for r in table:
        if r["p"] in seen:
            break
        seen.add(r["p"])
        uniq.append(r)
    return {"md": int(md.group(1)) if md else 0, "season": season.group(1) if season else "",
            "fixtures": fixtures, "table": uniq}


def matchday_url(base, n):
    return re.sub(r"(~_matchday-\d+)?\.html$", "~_matchday-%d.html" % n, base)


def fetch_league(lg):
    base = lg.get("hessenschau")
    out = {"id": lg["id"], "name": lg["name"], "short": lg.get("short", lg["name"]),
           "url": base or lg.get("link", ""), "results": [], "next": [], "table": [], "md_results": 0, "md_next": 0}
    if not base:
        out["ok"] = None
        return out
    data, ctype, _ = get(base, timeout=25)
    cur = parse_hessenschau(as_text(data, ctype))
    if not cur["fixtures"] and not cur["table"]:
        raise ValueError("Keine Tabelle/Spiele erkannt")
    out["season"], out["table"] = cur["season"], cur["table"]
    played = [f for f in cur["fixtures"] if f["s"]]
    open_ = [f for f in cur["fixtures"] if not f["s"]]
    md = cur["md"]
    if played:
        out["results"], out["md_results"] = played, md
    if open_:
        out["next"], out["md_next"] = open_, md
    try:
        if not played and md > 1:
            prev = parse_hessenschau(as_text(*get(matchday_url(base, md - 1), timeout=25)[:2]))
            out["results"] = [f for f in prev["fixtures"] if f["s"]]
            out["md_results"] = md - 1
        if not open_ and md:
            nxt = parse_hessenschau(as_text(*get(matchday_url(base, md + 1), timeout=25)[:2]))
            out["next"] = [f for f in nxt["fixtures"] if not f["s"]]
            out["md_next"] = md + 1 if out["next"] else 0
    except Exception as e:  # noqa: BLE001
        log("  Nebenspieltag", lg["id"], e)
    out["ok"] = True
    return out


def team_words(leagues):
    """Ortsnamen aus den Tabellen, um Lokalsport-Artikel einer Liga zuzuordnen."""
    generic = {"olympia", "eintr", "eintracht", "alemannia", "starkenburgia", "germania", "viktoria", "union",
               "sportfreunde", "spvgg", "tvgg", "fortuna", "borussia"}
    out = {}
    for lg in leagues:
        words = set()
        for r in lg.get("table", []):
            for w in re.split(r"[\s/]+", r["t"]):
                w2 = w.strip(".").lower()
                if len(w2) >= 5 and not w.endswith(".") and w2 not in generic and not w2.isdigit():
                    words.add(w2)
        out[lg["id"]] = words
    return out


# ───────────────────────── Wissenskarten (Wikipedia) ─────────────────────────

def wiki_json(url):
    data, _, _ = get(url, ua=UA_WIKI, accept="application/json", timeout=20)
    return json.loads(data.decode("utf-8"))


def page_info(p):
    url = ((p.get("content_urls") or {}).get("mobile") or {}).get("page") or \
          ((p.get("content_urls") or {}).get("desktop") or {}).get("page") or ""
    img = ((p.get("thumbnail") or {}).get("source")) or ""
    title = (p.get("titles") or {}).get("normalized") or p.get("normalizedtitle") or p.get("title", "").replace("_", " ")
    return title, url, img


def knowledge():
    today = NOW.astimezone(BERLIN)
    cards = []
    j = None
    for u in ("https://de.wikipedia.org/api/rest_v1/feed/featured/%s" % today.strftime("%Y/%m/%d"),
              "https://api.wikimedia.org/feed/v1/wikipedia/de/featured/%s" % today.strftime("%Y/%m/%d")):
        try:
            j = wiki_json(u)
            break
        except Exception as e:  # noqa: BLE001
            log("  Wikipedia featured:", e)
    if j:
        tfa = j.get("tfa")
        if tfa:
            t, url, img = page_info(tfa)
            cards.append({"type": "tfa", "kicker": "Artikel des Tages", "title": t, "desc": tfa.get("description", ""),
                          "text": clean(tfa.get("extract"), 700), "img": img, "url": url})
        im = j.get("image")
        if im:
            desc = clean((im.get("description") or {}).get("text") or "", 400)
            title = clean(im.get("title", "").replace("File:", "").replace("Datei:", ""))
            title = re.sub(r"\.(jpe?g|png|tiff?|webp|svg)$", "", title, flags=re.I)
            cards.append({"type": "bild", "kicker": "Bild des Tages", "title": desc[:120] or title, "text": desc if len(desc) > 120 else "",
                          "img": (im.get("thumbnail") or {}).get("source", ""), "url": im.get("file_page", "")})
        mr = (j.get("mostread") or {}).get("articles") or []
        top = []
        for a in mr:
            t, url, img = page_info(a)
            if ":" in t or t.lower() in ("wikipedia", "hauptseite"):
                continue
            top.append({"title": t, "desc": a.get("description", ""), "url": url, "img": img})
            if len(top) == 6:
                break
        if top:
            cards.append({"type": "gefragt", "kicker": "Gerade viel nachgeschlagen", "title": "Was Deutschland gerade auf Wikipedia liest",
                          "list": top, "url": "https://de.wikipedia.org/wiki/Wikipedia:Hauptseite"})
    events = (j or {}).get("onthisday") or []
    if not events:
        try:
            events = wiki_json("https://de.wikipedia.org/api/rest_v1/feed/onthisday/events/%02d/%02d"
                               % (today.month, today.day)).get("events", [])
        except Exception as e:  # noqa: BLE001
            log("  Wikipedia onthisday:", e)
    picks = []
    for e in events:
        y = e.get("year")
        if not isinstance(y, int) or y >= today.year:
            continue
        ago = today.year - y
        pages = e.get("pages") or []
        p = next((x for x in pages if x.get("thumbnail")), pages[0] if pages else None)
        if not p:
            continue
        t, url, img = page_info(p)
        prio = (2 if ago % 50 == 0 else 1.5 if ago % 25 == 0 else 1 if ago % 10 == 0 else 0) + (0.5 if img else 0)
        picks.append((prio, ago, {"type": "heute", "kicker": "Heute vor %d Jahren" % ago, "year": y,
                                  "title": t, "text": clean(e.get("text"), 400), "img": img, "url": url,
                                  "extract": clean(p.get("extract"), 500)}))
    picks.sort(key=lambda x: (-x[0], x[1]))
    cards += [c for _, _, c in picks[:4]]
    return cards


# ───────────────────────── Hauptablauf ─────────────────────────

def load_prev():
    if PREV_URL:
        try:
            data, _, _ = get(PREV_URL + ("&" if "?" in PREV_URL else "?") + "t=%d" % time.time(), timeout=20)
            return json.loads(data.decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            log("Vorheriger Feed nicht geladen:", e)
    path = os.path.join(OUT, "feed.json")
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    return {}


def diagnose(items, football, cards):
    """Kurze Auswertung fürs Protokoll: Bilder, Teaser, Zuordnung, Tabellen."""
    by = {}
    for i in items:
        n = by.setdefault(i["source"], [0, 0, 0])
        n[0] += 1
        n[1] += bool(i["img"])
        n[2] += bool(i["summary"])
    log("── Diagnose ──")
    log("Meldungen %d · mit Bild %d · mit Teaser %d · Google-Links offen %d" % (
        len(items), sum(1 for i in items if i["img"]), sum(1 for i in items if i["summary"]),
        sum(1 for i in items if "news.google." in i["url"])))
    for src, (n, im, su) in sorted(by.items(), key=lambda x: -x[1][0]):
        log("  %-28s %3d  Bild %3d  Teaser %3d" % (src[:28], n, im, su))
    topics = {}
    for i in items:
        topics[i["topic"]] = topics.get(i["topic"], 0) + 1
    log("Themen:", json.dumps(topics, ensure_ascii=False))
    groups = {}
    for i in items:
        groups[i["cluster"]] = groups.get(i["cluster"], 0) + 1
    log("Geschichten mit mehreren Quellen:", sum(1 for v in groups.values() if v > 1))
    for f in football:
        log("Liga %s: Saison %s, Ergebnisse %s. Spieltag (%d), nächste %s. Spieltag (%d), Tabelle %d" % (
            f["id"], f.get("season", ""), f.get("md_results", 0), len(f.get("results", [])), f.get("md_next", 0),
            len(f.get("next", [])), len(f.get("table", []))))
        for r in f.get("table", [])[:3]:
            log("   ", json.dumps(r, ensure_ascii=False))
        for r in (f.get("results") or [])[:2] + (f.get("next") or [])[:1]:
            log("   ", json.dumps(r, ensure_ascii=False))
    for i in [x for x in items if x["topic"] == "amateur"][:12]:
        log("  Amateur [%s] %s: %s | %s" % (i["league"] or "-", i["source"][:22], i["title"][:70], i["url"][:70]))
    for i in [x for x in items if x["topic"] == "region"][:5]:
        log("  Region %s: %s" % (i["source"][:22], i["title"][:70]))
    log("Wissen:", " | ".join("%s: %s" % (c["type"], c["title"][:40]) for c in cards))


def main():
    conf = json.load(open(CONF_PATH, encoding="utf-8"))
    ages = conf.get("max_age_hours", {})
    age_news, age_local = ages.get("news", 72), ages.get("local", 336)
    prev = load_prev()
    prev_items = {}
    for i in prev.get("items", []):
        if isinstance(i, dict) and i.get("id"):
            prev_items[i["id"]] = i
            if i.get("gid"):
                prev_items.setdefault(i["gid"], i)
    status, items = [], []

    def job_source(src):
        label = src.get("label") or src["name"]
        try:
            rows, used = fetch_source(src)
            got = build_items(src, rows, "news", age_news)
            return src, got, {"name": label, "ok": True, "n": len(got), "feed": used}
        except Exception as e:  # noqa: BLE001
            return src, [], {"name": label, "ok": False, "n": 0, "err": str(e)[:160]}

    gn = conf.get("google_news") or {}
    allowed = [d.lower() for d in gn.get("domains", [])]

    def job_gn(q):
        url = google_news_url(q["q"], age_local // 24)
        try:
            data, _, _ = get(url, timeout=25)
            rows = parse_feed(data)
            got = build_items({"name": "Google News"}, rows, "local", age_local, gn=q, allowed=allowed)
            return q, got, {"name": "Suche: " + q["q"], "ok": True, "n": len(got)}
        except Exception as e:  # noqa: BLE001
            return q, [], {"name": "Suche: " + q["q"], "ok": False, "n": 0, "err": str(e)[:160]}

    leagues_conf = conf.get("leagues", [])

    def job_league(lg):
        try:
            return lg, fetch_league(lg), None
        except Exception as e:  # noqa: BLE001
            return lg, None, str(e)[:160]

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=10) as ex:
        f_src = [ex.submit(job_source, s) for s in conf.get("sources", [])]
        f_gn = [ex.submit(job_gn, q) for q in gn.get("queries", [])]
        f_lg = [ex.submit(job_league, lg) for lg in leagues_conf]
        f_wk = ex.submit(knowledge) if conf.get("wikipedia", True) else None

        for f in f_src + f_gn:
            src, got, st = f.result()
            if not st["ok"]:
                # Ausfall: letzte Meldungen dieser Quelle behalten
                old = [dict(i) for i in prev_items.values()
                       if i.get("feedname") == st["name"] and NOW.timestamp() * 1000 - i.get("ts", 0)
                       < (age_local if i.get("kind") == "local" else age_news) * 3.6e6]
                st["kept"] = len(old)
                got = old
                log("FEHLER", st["name"], st.get("err"), "→ behalte", len(old))
            else:
                log("ok", st["name"], st["n"])
            for g in got:
                g["feedname"] = st["name"]
            items += got
            status.append(st)

        football = []
        prev_fb = {f.get("id"): f for f in prev.get("football", []) if isinstance(f, dict)}
        for f in f_lg:
            lg, res, err = f.result()
            if res is None:
                old = prev_fb.get(lg["id"])
                if old:
                    old["stale"] = True
                    football.append(old)
                else:
                    football.append({"id": lg["id"], "name": lg["name"], "short": lg.get("short", lg["name"]),
                                     "url": lg.get("hessenschau") or lg.get("link", ""), "results": [], "next": [],
                                     "table": [], "ok": False})
                status.append({"name": "Tabelle " + lg["name"], "ok": False, "n": 0, "err": err})
                log("FEHLER Tabelle", lg["name"], err)
            else:
                football.append(res)
                if res.get("ok"):
                    status.append({"name": "Tabelle " + lg["name"], "ok": True, "n": len(res["table"])})
                    log("ok Tabelle", lg["name"], len(res["table"]), "Teams,", len(res["results"]), "Ergebnisse")

        cards = []
        if f_wk:
            try:
                cards = f_wk.result()
                status.append({"name": "Wikipedia", "ok": bool(cards), "n": len(cards)})
            except Exception as e:  # noqa: BLE001
                status.append({"name": "Wikipedia", "ok": False, "n": 0, "err": str(e)[:160]})
        if not cards:
            today = NOW.astimezone(BERLIN).strftime("%Y-%m-%d")
            if prev.get("knowledge_day") == today:
                cards = prev.get("knowledge", [])
    log("Abruf: %.1fs, %d Meldungen" % (time.time() - t0, len(items)))

    # Doppelte entfernen (gleiche Adresse oder gleiche Überschrift)
    seen_url, seen_title, uniq = set(), set(), []
    items.sort(key=lambda i: (i["kind"] != "news", -i["ts"]))
    for it in items:
        k1, k2 = norm_url(it["url"]), (it["source"].lower(), it["title"].lower())
        if k1 in seen_url or k2 in seen_title:
            continue
        seen_url.add(k1)
        seen_title.add(k2)
        uniq.append(it)
    items = uniq

    # Lokalsport: Liga anhand von Ligennamen oder Ortsnamen zuordnen
    words = team_words(football)
    kw = {lg["id"]: re.compile(r"\b(" + "|".join(re.escape(k) for k in lg.get("keywords", [])) + r")\b")
          for lg in leagues_conf if lg.get("keywords")}
    for it in items:
        text = (it["title"] + " " + it["summary"]).lower()
        if it["kind"] == "local" or it["topic"] == "amateur":
            for lid, rx in kw.items():
                if rx.search(text):
                    it["league"] = lid
                    break
            if not it["league"] and it["topic"] == "amateur":
                hits = {lid: sum(1 for w in ws if w in text) for lid, ws in words.items()}
                best = max(hits.items(), key=lambda x: x[1], default=(None, 0))
                if best[1] >= 1:
                    it["league"] = best[0]
            if it["league"] and it["topic"] == "region":
                it["topic"] = "amateur"
            if it["topic"] == "region" and re.search(
                    r"\b(fußball\w*|kreisliga|kreisoberliga|gruppenliga|spieltag\w*|tabellenführer\w*)\b", text):
                it["topic"] = "amateur"

    # Bilder und Teaser: aus dem letzten Lauf übernehmen oder von der Artikelseite holen
    todo = []
    for it in items:
        old = prev_items.get(it["id"])
        if old:
            it["img"] = it["img"] or old.get("img", "")
            it["summary"] = it["summary"] or old.get("summary", "")
            if old.get("enriched"):
                it["enriched"] = True
            if not it.get("dated", True) and old.get("ts"):
                it["ts"] = old["ts"]
            if "news.google." in it["url"] and old.get("url") and "news.google." not in old["url"]:
                it["gid"] = it["id"]
                it["url"] = old["url"]
                it["id"] = old["id"]
        if (not it["img"] or not it["summary"]) and not it.get("enriched"):
            todo.append(it)
    todo.sort(key=lambda i: -i["ts"])
    todo = todo[:ENRICH_LIMIT]
    t1 = time.time()
    with ThreadPoolExecutor(max_workers=12) as ex:
        list(ex.map(enrich_one, todo))
    log("Nachgeladen: %d Seiten in %.1fs" % (len(todo), time.time() - t1))

    # Nach dem Nachladen kann sich die Adresse (Google News) geändert haben → nochmal entdoppeln
    seen, uniq = set(), []
    for it in items:
        if it["id"] in seen:
            continue
        seen.add(it["id"])
        uniq.append(it)
    items = uniq

    cluster(items)
    items.sort(key=lambda i: -i["ts"])
    items = items[:400]
    for it in items:
        it.pop("dated", None)

    if not items:
        sys.exit("Keine einzige Meldung geladen – feed.json bleibt unverändert.")

    os.makedirs(OUT, exist_ok=True)
    out = {
        "v": 2, "updated": int(NOW.timestamp() * 1000),
        "items": items, "football": football, "knowledge": cards,
        "knowledge_day": NOW.astimezone(BERLIN).strftime("%Y-%m-%d"),
        "leagues": [{"id": lg["id"], "name": lg["name"], "short": lg.get("short", lg["name"])} for lg in leagues_conf],
        "status": status,
    }
    with open(os.path.join(OUT, "feed.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    diagnose(items, football, cards)
    ok = sum(1 for s in status if s["ok"])
    log("Fertig: %d Meldungen, %d/%d Quellen ok, %d Wissenskarten" % (len(items), ok, len(status), len(cards)))


if __name__ == "__main__":
    main()
