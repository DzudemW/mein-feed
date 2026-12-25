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
import http.cookiejar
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
PER_FEED = 20               # höchstens so viele Meldungen pro Feed (pro Quelle mit per_feed änderbar)
ALIASES = {}                # andere Schreibweisen von Zeitungsnamen (aus sources.json)


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ───────────────────────── HTTP ─────────────────────────

def get(url, limit=4_000_000, timeout=20, ua=None, accept=None):
    """Lädt eine Adresse. Eigene Cookie-Ablage je Abruf, damit Umleitungen über Cookie-Seiten (z. B. FAZ) gelingen."""
    req = urllib.request.Request(url, headers={
        "User-Agent": ua or UA_BROWSER,
        "Accept": accept or "*/*",
        "Accept-Language": "de-DE,de;q=0.9,en;q=0.5",
    })
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    with opener.open(req, timeout=timeout) as r:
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
the and for with from that this you are was quiz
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
                    elif ln(g.tag) == "description" and not it["desc"]:  # YouTube: media:group/media:description
                        it["desc"] = "".join(g.itertext())
            elif cn == "videoid" and txt:  # YouTube: yt:videoId
                it["vid"] = txt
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
            elif cn in ("imagemaxwidth", "imagemaxheight") and txt.isdigit():  # Bing: Größe des Vorschaubilds
                it["_bw" if cn.endswith("width") else "_bh"] = int(txt)
            elif cn == "image" and not it["img"]:
                u = c.get("href") or c.get("url") or txt
                if not u:
                    u = next(("".join(x.itertext()).strip() for x in c if ln(x.tag) == "url"), "")
                if u and u.startswith("http"):
                    it["img"] = u
        if "bing.com/th" in it["img"] and "&w=" not in it["img"]:  # Bing liefert sonst nur ein Mini-Bild
            w = min(640, it.pop("_bw", 0) or 400)
            h = min(it.pop("_bh", 0) or w, round(w * 9 / 16))
            it["img"] += "&w=%d&h=%d&c=14" % (w, h)
        it.pop("_bw", None), it.pop("_bh", None)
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
    ("/world", "welt"), ("/business", "wirtschaft"), ("/technology", "tech"), ("/science", "wissen"),
    ("/environment", "wissen"), ("/culture", "kultur"), ("/politics", "welt"),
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
    last = name.rsplit("/", 1)[-1]
    if re.search(r"(1x1|spacer|pixel|blank\.|transparent|placeholder|sendungslogo|das-logo|/logos?/)", name) or last.startswith("logo"):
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


def newest(rows):
    """Zeitpunkt der neuesten Rohmeldung in ms (None ohne Datum). Zukunftsdaten zählen nicht."""
    d = [x for x in (when(r.get("date")) for r in rows) if x and x <= NOW + timedelta(hours=1)]
    return int(max(d).timestamp() * 1000) if d else None


# Ab so vielen Tagen ohne neue Meldung gilt eine Quelle als still (je Quelle überschreibbar mit "still_tage")
STILL_TAGE = {"news": 7, "local": 28, "deep": 28, "video": 45}
GESTOERT_TAGE = 3


def still(src, st):
    """Text, wenn eine Quelle nichts Neues mehr liefert oder lange ausfällt, sonst "". Anlass 25.12.: Deutschlandfunk
    „Hintergrund“ war umbenannt worden, die alte Adresse antwortete weiter, nur ohne neue Beiträge – vier Wochen unbemerkt."""
    tag = lambda ms: datetime.fromtimestamp(ms / 1000, BERLIN).strftime("%d.%m.%Y")  # noqa: E731
    jetzt = NOW.timestamp() * 1000
    if not st["ok"]:
        return ("nicht erreichbar seit %s (%s)" % (tag(st["seit"]), st.get("err", "")[:60])
                if st.get("seit") and jetzt - st["seit"] >= GESTOERT_TAGE * 8.64e7 else "")
    art = "deep" if src.get("deep") else src.get("kind", "news")
    if st.get("neu") and jetzt - st["neu"] > src.get("still_tage", STILL_TAGE.get(art, 7)) * 8.64e7:
        return "nichts Neues seit %s" % tag(st["neu"])
    return ""


def wacht(catalog, status):
    """Merkt stille Quellen im Status und liefert den Text fürs GitHub-Issue (nur Quellen, die standardmäßig an sind)."""
    je = {c["id"]: c for c in catalog}
    zeilen = []
    for st in status:
        src = je.get(st.get("id"))
        text = still(src, st) if src else ""
        if not text:
            continue
        st["still"] = text
        if src.get("on"):
            zeilen.append("- **%s**: %s  \n  Adresse: %s" % (st["name"], text, (src.get("feeds") or ["?"])[0]))
    if not zeilen:
        return ""
    return ("Diese Quellen liefern nichts Neues mehr:\n\n" + "\n".join(sorted(zeilen))
            + "\n\nFür Claude: Skill „feed-quellenpflege“, Abschnitt „Quelle abschalten oder reparieren“. "
              "Dieses Issue schließt sich von selbst, sobald alles wieder läuft.\n")


VID_DROP = re.compile(r"abonnier|mehr infos?|folgt uns|folge uns|follow|newsletter|impressum|datenschutz|instagram|tiktok|whatsapp|facebook|\bkanal\b|mitglied|spotify|podcast.?app|©", re.I)
VID_URL = re.compile(r"https?://\S+|www\.\S+")
VID_HASH = re.compile(r"(?:^|\s)#[\w-]+")
VID_ID = re.compile(r"(?:v=|/shorts/|/embed/)([\w-]{11})")


def video_teaser(desc, n=200):
    """Teaser aus der YouTube-Beschreibung: ohne Links, Hashtags und Werbezeilen („Abonnieren“, „Mehr Infos“ …)."""
    out = []
    for line in html.unescape(desc or "").splitlines():
        line = line.strip()
        if not line or VID_DROP.search(line):
            continue
        line = VID_HASH.sub(" ", VID_URL.sub(" ", line)).strip(" -–|:▶►➡👉")
        if len(line) >= 8:
            out.append(line)
    return clean(" ".join(out), n)


def build_items(src, rows, kind, max_age_h, gn=None, allowed=None, by_domain=None):
    items = []
    per = src.get("per_feed", PER_FEED)
    if gn is None:  # neueste zuerst: manche Feeds (z. B. tagesschau Gesundheit) sind nicht nach Datum sortiert
        stamp = {id(r): when(r["date"]) for r in rows}
        rows = sorted(rows, key=lambda r: -(stamp[id(r)] or NOW).timestamp())
    for r in rows[:per * (3 if gn is not None else 1)]:
        link = (r["link"] or "").strip()
        if not link.startswith(("http://", "https://")):
            continue
        title = clean(r["title"], 220)
        if not title:
            continue
        if "bing.com/news/apiclick" in link:
            real = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query).get("url", [""])[0]
            if real.startswith("http"):
                link = real
        source, domain, sid, cat = src.get("name", ""), domain_of(link), src.get("id", ""), src
        if gn is not None:
            source = clean(r.get("source")) or ""
            domain = domain_of(r.get("source_url") or "") or domain_of(link)
            if not domain or not any(domain == d or domain.endswith("." + d) for d in allowed):
                continue
            cat = next((c for d, c in (by_domain or {}).items() if domain == d or domain.endswith("." + d)), None)
            if not cat:
                continue
            sid = cat["id"]
            if source and title.endswith(" - " + source):
                title = title[: -len(source) - 3].strip()
            elif " - " in title:
                head, tail = title.rsplit(" - ", 1)
                if len(tail) < 45:
                    title = head.strip()
            source = cat.get("name") or ALIASES.get(source, source) or domain
        d = when(r["date"])
        if d and NOW - d > timedelta(hours=max_age_h):
            continue
        if d and d - NOW > timedelta(hours=2):
            d = NOW
        summary = "" if gn is not None and "news.google." in link else clean(r["desc"], 340)
        if summary and summary.lower()[:60] == title.lower()[:60]:
            summary = ""
        text = title + " " + summary
        topic_default = (gn or src).get("topic", "politik")
        topic = classify(link, text, topic_default, fixed=bool(gn is not None or src.get("fixed_topic")))
        if src.get("lang", "de") != "de" and topic == "politik":
            topic = "welt"
        depth = bool(src.get("deep") or src.get("depth")) or bool(DEPTH_RE.search(title)) or bool(
            re.search(r"/(analyse|hintergrund|faktenfinder|faq|erklaer)", link.lower()))
        it = {
            "id": item_id(link), "sid": sid, "source": source, "domain": domain, "topic": topic,
            "league": (gn or {}).get("league", ""), "kind": kind,
            "q_topic": (gn or {}).get("topic", ""), "q_league": (gn or {}).get("league", ""),
            "q_precise": gn is not None and "site:" not in gn.get("q", ""),
            "title": title, "summary": summary, "url": norm_url(link) if "news.google." not in link else link,
            "img": norm_img(r.get("img"), link),
            "ts": int((d or NOW).timestamp() * 1000), "dated": bool(d),
            "depth": depth,
        }
        if src.get("section"):
            it["sec"] = src["section"]
        if src.get("lang", "de") != "de":
            it["lang"] = src["lang"]
        if kind == "video":  # YouTube: nur Titel, Teaser, Vorschaubild-Link und Video-ID (keine Videodateien)
            m = VID_ID.search(link)
            vid = r.get("vid") or (m.group(1) if m else "")
            if not vid:
                continue
            it.update(vid=vid, short="/shorts/" in link, img="https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid,
                      summary=video_teaser(r["desc"]), depth=False, enriched=True)
        items.append(it)
    return items


def google_news_url(q, days):
    query = "%s when:%dd" % (q, max(1, days))
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query, "hl": "de", "gl": "DE", "ceid": "DE:de"})


def bing_news_url(q):
    return "https://www.bing.com/news/search?" + urllib.parse.urlencode(
        {"q": q, "format": "rss", "setlang": "de", "cc": "DE", "mkt": "de-DE", "qft": "sortbydate=\"1\""})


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


# ───────────────────────── Google-News-Links auflösen ─────────────────────────

def gn_params(link):
    m = re.search(r"/articles/([A-Za-z0-9_-]+)", link)
    if not m:
        return None
    aid = m.group(1)
    for u in ("https://news.google.com/articles/%s?hl=de&gl=DE&ceid=DE:de" % aid,
              "https://news.google.com/rss/articles/%s" % aid):
        req = urllib.request.Request(u, headers={"User-Agent": UA_BROWSER, "Accept-Language": "de-DE,de;q=0.9",
                                                 "Cookie": "CONSENT=YES+cb; SOCS=CAESEwgDEgk0ODE3Nzk3MjQaAmRlIAEaBgiA_LyaBg"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                page, final = r.read(800_000).decode("utf-8", "replace"), r.geturl()
        except Exception as e:  # noqa: BLE001
            GN_DEBUG.append("GET %s: %s" % (u[:60], e))
            continue
        sg = re.search(r'data-n-a-sg="([^"]+)"', page)
        ts = re.search(r'data-n-a-ts="([^"]+)"', page)
        if sg and ts:
            return aid, ts.group(1), sg.group(1)
        GN_DEBUG.append("ohne Signatur: %s → %s (%d Zeichen, c-wiz=%s, Titel=%s)" % (
            u[:50], final[:70], len(page), "c-wiz" in page,
            (re.search(r"<title>([^<]*)", page) or [None, "-"])[1][:50]))
    return None


def gn_batch(params):
    """Löst Google-News-Links auf. Antworten werden über ihre Kennung (1, 2, …) zugeordnet, nicht über die Reihenfolge."""
    reqs = [["Fbv4je", '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
             '"X","X",1,[1,1,1],1,1,null,0,0,null,0],"%s",%s,"%s"]' % (aid, ts, sg), None, str(k + 1)]
            for k, (aid, ts, sg) in enumerate(params)]
    body = ("f.req=" + urllib.parse.quote(json.dumps([reqs]))).encode()
    req = urllib.request.Request("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=body, headers={
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "User-Agent": UA_BROWSER,
        "Referer": "https://news.google.com/"})
    with urllib.request.urlopen(req, timeout=25) as r:
        text = r.read().decode("utf-8", "replace")
    arr = json.loads(text.split("\n\n")[1])
    urls = [""] * len(params)
    for e in arr:
        if isinstance(e, list) and len(e) > 6 and e[0] == "wrb.fr" and e[1] == "Fbv4je" and e[2]:
            try:
                k = int(e[6]) - 1
                if 0 <= k < len(params):
                    urls[k] = json.loads(e[2])[1]
            except Exception:  # noqa: BLE001
                pass
    if len(params) > 1 and not any(urls):
        raise ValueError("Antwort ohne Kennungen")
    return urls


GN_DEBUG = []


def resolve_google_links(items, limit=90):
    todo = [i for i in items if "news.google." in i["url"]][:limit]
    if not todo:
        return 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        params = list(ex.map(lambda i: _safe(gn_params, i["url"]), todo))
    pairs = [(i, p) for i, p in zip(todo, params) if p]
    done = 0
    for k in range(0, len(pairs), 10):
        chunk = pairs[k:k + 10]
        try:
            urls = gn_batch([p for _, p in chunk])
        except Exception as e:  # noqa: BLE001
            log("  Google-Auflösung:", e)
            urls = []
        if not urls:
            for _, p in chunk:
                try:
                    u = gn_batch([p])
                    urls.append(u[0] if u else "")
                except Exception:  # noqa: BLE001
                    urls.append("")
        for (it, _), u in zip(chunk, urls):
            if u and u.startswith("http") and "news.google." not in u:
                it["gid"], it["url"], it["gv"] = it["id"], norm_url(u), 2
                it["id"] = item_id(u)
                done += 1
    log("Google-Links aufgelöst: %d von %d (Parameter für %d)" % (done, len(todo), len(pairs)))
    for line in GN_DEBUG[:3]:
        log("  ", line)
    return done


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception:  # noqa: BLE001
        return None


# ───────────────────────── Bilder und Teaser nachladen ─────────────────────────

ENRICH_ERR = {}
NOIMG_DEBUG = {}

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
            if not it["img"]:
                d = domain_of(final)
                if d not in NOIMG_DEBUG:
                    tag = re.search(r"<meta[^>]+og:image[^>]*>", page, re.I)
                    NOIMG_DEBUG[d] = (tag.group(0)[:160] if tag else "kein og:image, %d Zeichen, Titel %s" % (
                        len(page), (re.search(r"<title>([^<]{0,60})", page) or [None, "-"])[1]))
        if not it["summary"]:
            for p in META_PATS["desc"]:
                m = re.search(p, page, re.I)
                if m:
                    s = clean(m.group(1), 340)
                    if s and s.lower()[:60] != it["title"].lower()[:60]:
                        it["summary"] = s
                    break
    except Exception as e:  # noqa: BLE001
        d = domain_of(url)
        ENRICH_ERR.setdefault(d, [0, str(e)[:80]])[0] += 1
    it["enriched"] = True
    it["tries"] = it.get("tries", 0) + 1
    return it


# ───────────────────────── Gleiche Geschichte, mehrere Zeitungen ─────────────────────────

TEASER_JAC = 0.20   # Teaser-Regel: Anteil gemeinsamer Wörter in Überschrift + Teaser
SELTEN_COS = 0.26   # Regel „selten“: Ähnlichkeit mit nach Seltenheit gewichteten Wörtern
TEASER_MIN = 5      # … und mindestens so viele gemeinsame Wörter


def cluster(items, rule="selten"):
    """Gleiche Geschichte aus mehreren Redaktionen bündeln (Union-Find über Wort-Überschneidungen).
    Regel „titel“: nur Überschriften. Regel „teaser“: zusätzlich Überschrift und Teaser zusammen, wenn
    mindestens ein Überschriftenwort gemeinsam ist (fängt unterschiedlich formulierte Überschriften).
    Regel „selten“ (Standard, 26.12. an 956 echten Meldungen verglichen): dazu Paare mit gemeinsamen seltenen Wörtern."""
    toks = [tokens(i["title"]) for i in items]
    full = [toks[k] | tokens(i.get("summary", "")) for k, i in enumerate(items)]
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
            if items[i]["source"] == items[j]["source"]:
                continue
            if abs(items[i]["ts"] - items[j]["ts"]) > 36 * 3600 * 1000:
                continue
            jac = shared / len(ts | toks[j])
            if shared >= 2 and (jac >= 0.4 or (shared >= 3 and jac >= 0.3)):
                parent[find(j)] = find(i)
            elif rule != "titel" and len(full[i]) >= 8 and len(full[j]) >= 8:
                both = len(full[i] & full[j])
                if both >= TEASER_MIN and both / len(full[i] | full[j]) >= TEASER_JAC:
                    parent[find(j)] = find(i)
    if rule == "selten":
        _cluster_selten(items, toks, full, find, parent)
    for i, it in enumerate(items):
        it["cluster"] = items[find(i)]["id"]


def _cluster_selten(items, toks, full, find, parent):
    """Seltene Wörter zählen mehr: „Bundesregierung“ steht überall, ein Ortsname oder Nachname verrät die Geschichte.
    Ähnlichste Paare zuerst; ein Paar verbindet zwei Bündel nur, wenn beide im Mittel zusammenpassen (keine Ketten)."""
    n = len(items)
    df = {}
    for ts in full:
        for w in ts:
            df[w] = df.get(w, 0) + 1
    idf = {w: math.log(n / c) for w, c in df.items()}
    # Wörter der Überschrift zählen anderthalbfach
    vec = [{w: idf[w] * (1.5 if w in toks[i] else 1) for w in full[i]} for i in range(n)]
    norm = [math.sqrt(sum(v * v for v in x.values())) or 1 for x in vec]

    def cos(i, j):
        a, b = (vec[i], vec[j]) if len(vec[i]) < len(vec[j]) else (vec[j], vec[i])
        return sum(v * b[w] for w, v in a.items() if w in b) / (norm[i] * norm[j])
    index = {}
    for i, ts in enumerate(toks):
        for w in ts:
            if df[w] <= max(8, n * 0.03):
                index.setdefault(w, []).append(i)
    pairs = set()
    for l in index.values():
        for a in range(len(l)):
            for b in range(a + 1, len(l)):
                pairs.add((l[a], l[b]))
    cand = []
    for i, j in pairs:
        if items[i]["source"] == items[j]["source"] or abs(items[i]["ts"] - items[j]["ts"]) > 36 * 3600 * 1000:
            continue
        if len(full[i] & full[j]) < 3:
            continue
        c = cos(i, j)
        if c >= SELTEN_COS:
            cand.append((c, i, j))
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    for c, i, j in sorted(cand, reverse=True):
        a, b = find(i), find(j)
        if a == b:
            continue
        ga, gb = groups[a], groups[b]
        if len(ga) * len(gb) > 1:
            mean = sum(cos(x, y) for x in ga for y in gb) / (len(ga) * len(gb))
            if mean < SELTEN_COS * 0.7:
                continue
        parent[b] = a
        ga.extend(groups.pop(b))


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


def fetch_league(lg, hint=0):
    """Tabelle, letzter gespielter Spieltag und nächster Spieltag einer Liga."""
    base = lg.get("hessenschau")
    out = {"id": lg["id"], "name": lg["name"], "short": lg.get("short", lg["name"]),
           "url": base or lg.get("link", ""), "link_label": "" if base else lg.get("link_label", ""), "results": [], "next": [], "table": [], "md_results": 0, "md_next": 0}
    if not base:
        out["ok"] = None
        return out
    pages = {}

    def page(n):
        if n not in pages:
            try:
                data, ctype, _ = get(base if n == 0 else matchday_url(base, n), timeout=25)
                p = parse_hessenschau(as_text(data, ctype))
            except Exception:  # noqa: BLE001
                p = {"md": -1, "fixtures": [], "table": [], "season": ""}
            pages[n] = p
            if n == 0 and p["md"] > 0:
                pages.setdefault(p["md"], p)
        return pages[n]

    def share(n):
        p = page(n)
        if p["md"] != n or not p["fixtures"]:
            return -1
        return sum(1 for f in p["fixtures"] if f["s"]) / len(p["fixtures"])

    cur = page(0)
    if not cur["fixtures"] and not cur["table"]:
        raise ValueError("Keine Tabelle/Spiele erkannt")
    out["season"], out["table"] = cur["season"], cur["table"]
    start = max(cur["md"], hint or 0) or 1
    expect = max(2, len(cur["table"]) // 2)
    res_md = next_md = 0
    extra = []
    k, steps = start, 0
    while steps < 26:
        sh = share(k)
        steps += 1
        if sh < 0:
            break
        if len(page(k)["fixtures"]) < 0.6 * expect:  # unvollständiger Spieltag (nur Nachholspiele)
            extra += [dict(f, md=k) for f in page(k)["fixtures"] if not f["s"]]
            k += 1
            continue
        if sh >= 0.5:
            res_md, k = k, k + 1
            continue
        next_md = k
        break
    if not res_md:
        k = start - 1
        while k >= 1 and steps < 24:
            steps += 1
            if share(k) >= 0.5:
                res_md = k
                break
            k -= 1
    if res_md:
        out["results"] = [f for f in page(res_md)["fixtures"] if f["s"]]
        out["md_results"] = res_md
    if next_md:
        out["next"] = [f for f in page(next_md)["fixtures"] if not f["s"]]
        out["md_next"] = next_md
    elif res_md:
        rest = [f for f in page(res_md)["fixtures"] if not f["s"]]
        if rest:
            out["next"], out["md_next"] = rest, res_md
    if res_md:  # offene Spiele älterer Spieltage = Nachholspiele
        for kk, p in pages.items():
            if kk and kk < res_md and p["md"] == kk:
                extra += [dict(f, md=kk) for f in p["fixtures"] if not f["s"]]
    seen = set()
    out["catchup"] = [f for f in extra if not (f["h"] + f["g"] in seen or seen.add(f["h"] + f["g"]))][:10]
    out["ok"] = True
    log("  %s: Spieltage %s → Ergebnisse %d, nächster %d" % (lg["id"], ", ".join(
        "%d:%d/%d%s" % (k, sum(1 for f in p["fixtures"] if f["s"]), len(p["fixtures"]), "" if p["md"] == k else "(md%d)" % p["md"])
        for k, p in sorted(pages.items()) if k), res_md, next_md))
    return out


STRONG_RE = re.compile(r"(fußball|kreisoberliga|kreisliga|gruppenliga|verbandsliga|hessenliga|\b[a-d]-liga\b|"
                       r"\bfsv\b|\bvfl\b|\bvfr\b|\bfc\b \w+ \d+:\d+)", re.I)
FOOT_RE = re.compile(r"(sieg\b|siege\b|\bsieg|niederlage|derby|\bduell|trainer|abstieg|aufstieg|spieltag|\btabelle|"
                     r"elfmeter|torjäger|\bremis\b|unentschieden|ungeschlagen|auswärtsspiel|heimspiel|winterpause|"
                     r"hinrunde|rückrunde|keeper|torwart|stürmer|\btore?\b|\btreffer\b)", re.I)
OTHER_SPORT_RE = re.compile(
    r"\b(tischtennis|handball\w*|basketball|volleyball|tennis|badminton|leichtathletik|crossrad\w*|radsport|"
    r"radrennen|ringen|ringer|turnen|turner\w*|schach|eishockey|hockey|schwimm\w*|reit\w*|kegel\w*|judo|karate|"
    r"boxen|triathlon|marathon|golf|faustball|darts|ski\w*|hsg|lg|leichtathlet\w*|korbjäger\w*|baskets|punkte gegen)\b", re.I)
HIGHSCORE_RE = re.compile(r"\b(1[2-9]|[2-9]\d|\d{3})\s?:\s?\d+|\b\d+\s?:\s?(1[2-9]|[2-9]\d|\d{3})\b")
SCORE2_RE = re.compile(r"\b\d{1,2}\s?:\s?\d{1,2}\b")


KREIS_LEAGUES = {"kol", "kla"}   # Kreisligen gelten nur für den Fußballkreis Bergstraße
OTHER_DISTRICT_RE = re.compile(r"/fussball-(odenwald|darmstadt|dieburg|gross-gerau|ruesselsheim|offenbach|main|frankfurt|wiesbaden|mainz|worms)")
TABLE_PAGE_RE = re.compile(r"/(ergebnisse-tabellen|tabelle|spielplan)(?:[/.\-?]|$)|/fussball-\d+\.html")


def local_topic(it, kw, words):
    """Lokale Treffer nach Inhalt einordnen: Amateurfußball (mit Liga, wenn erkennbar) oder Region."""
    text = (it["title"] + " " + it["summary"]).lower()
    q_topic, q_league, precise = it.get("q_topic", it["topic"]), it.get("q_league", it["league"]), it.get("q_precise", False)
    league = next((lid for lid, rx in kw.items() if rx.search(text)), "")
    url = it["url"].lower()
    if "news.google." not in url:  # Rubrik der Zeitung ist das sicherste Signal
        path = urllib.parse.urlsplit(url).path
        if "fussball" in path or "fußball" in path:
            hits = {lid: sum(1 for ws in teams if any(re.search(r"\b" + re.escape(w) + r"s?\b", text) for w in ws))
                    for lid, teams in words.items()}
            team, n = max(hits.items(), key=lambda x: x[1], default=("", 0))
            league = league or (team if n else "")
            if league in KREIS_LEAGUES and OTHER_DISTRICT_RE.search(path):  # z. B. Kreisliga A Odenwald
                league = ""
            return "amateur", league
        if "sport" not in path:
            return ("amateur", league) if league else ("region", "")
    if league:
        return "amateur", league
    if (OTHER_SPORT_RE.search(text) or HIGHSCORE_RE.search(text)) and "fußball" not in text:
        return "region", ""
    hits = {}
    for lid, teams in words.items():  # Anzahl verschiedener Vereine dieser Liga im Text
        hits[lid] = sum(1 for ws in teams if any(re.search(r"\b" + re.escape(w) + r"s?\b", text) for w in ws))
    team, n = max(hits.items(), key=lambda x: x[1], default=("", 0))
    if STRONG_RE.search(text):
        return "amateur", team if n else (q_league if precise else "")
    if n >= 2:
        return "amateur", team
    if n and (FOOT_RE.search(text) or SCORE2_RE.search(text)):
        return "amateur", team
    if FOOT_RE.search(text) and q_topic == "amateur" and precise:
        return "amateur", q_league
    return "region", ""


def team_words(leagues):
    """Ortsnamen je Verein aus den Tabellen, um Lokalsport-Artikel einer Liga zuzuordnen."""
    generic = {"olympia", "eintr", "eintracht", "alemannia", "starkenburgia", "germania", "viktoria", "union",
               "sportfreunde", "spvgg", "tvgg", "fortuna", "borussia", "unter", "ober"}
    out = {}
    for lg in leagues:
        teams = []
        for r in lg.get("table", []):
            ws = set()
            for w in re.split(r"[\s/]+", r["t"]):
                w2 = w.strip(".-").lower()
                if len(w2) >= 5 and not w.endswith(".") and w2 not in generic and not w2.isdigit():
                    ws.add(w2)
            if ws:
                teams.append(ws)
        out[lg["id"]] = teams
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
    try:
        cards += did_you_know()
    except Exception as e:  # noqa: BLE001
        log("  Wikipedia Schon gewusst:", e)
    return cards


def wiki_plain(t):
    """Wikitext in lesbaren Text umwandeln (Links, Fett, Vorlagen, Dateien)."""
    t = re.sub(r"\[\[(?:Datei|File|Bild|Image):[^\]]*\]\]", "", t, flags=re.I)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t).replace("'''", "").replace("''", "")
    return WS_RE.sub(" ", html.unescape(t).replace("\xad", "").replace("\xa0", " ")).strip(" *:")


def did_you_know():
    """„Schon gewusst?“ der deutschsprachigen Wikipedia, aus dem Quelltext der Hauptseiten-Vorlage."""
    wd = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][NOW.astimezone(BERLIN).weekday()]
    for title in ("Wikipedia:Hauptseite/Schon gewusst/" + wd,):
        u = "https://de.wikipedia.org/w/index.php?" + urllib.parse.urlencode({"title": title, "action": "raw"})
        try:
            data, _, _ = get(u, ua=UA_WIKI, timeout=20)
        except Exception as e:  # noqa: BLE001
            log("  Schon gewusst:", title, e)
            continue
        raw = data.decode("utf-8", "replace")
        out = []
        body = raw.split("<onlyinclude>", 1)[-1].split("</onlyinclude>", 1)[0]
        for line in re.split(r"\n|<br\s*/?>|</p>|</li>", body):
            if not line.lstrip().startswith("*") or "[[" not in line:
                continue
            bold = re.search(r"'''\s*\[\[([^\]|#]+)(?:\|([^\]]*))?\]\]", line) or re.search(r"\[\[([^\]|#]+)(?:\|([^\]]*))?\]\]", line)
            text = wiki_plain(line)
            if not bold or len(text) < 30:
                continue
            target = bold.group(1).strip()
            out.append({"type": "wusstest", "kicker": "Schon gewusst?", "title": wiki_plain(target),
                        "text": clean(text, 400), "img": "",
                        "url": "https://de.m.wikipedia.org/wiki/" + urllib.parse.quote(target.replace(" ", "_"))})
        if out:
            return out[:4]
        log("  Schon gewusst: nichts erkannt in", title, re.sub(r"\s+", " ", body[:900]))
    return []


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
    ALIASES.update(conf.get("aliases", {}))
    ages = conf.get("max_age_hours", {})
    age_news, age_local, age_deep = ages.get("news", 72), ages.get("local", 336), ages.get("deep", 504)
    age_video = ages.get("video", 120)
    catalog = conf.get("sources", [])
    by_domain = {}
    for c in sorted(catalog, key=lambda c: c.get("kind") != "local"):  # Lokalquellen zuerst
        for d in c.get("domains", []):
            by_domain.setdefault(d, c)
    prev = load_prev()
    prev_items = {}
    for i in prev.get("items", []):
        if isinstance(i, dict) and i.get("id"):
            prev_items[i["id"]] = i
            if i.get("gid"):
                prev_items.setdefault(i["gid"], i)
    status, items = [], []
    prev_st = {x["id"]: x for x in prev.get("status", []) if isinstance(x, dict) and x.get("id")}

    def job_source(src):
        label = src["name"] + (" · " + src["section"] if src.get("section") else "")
        try:
            rows, used = fetch_source(src)
            kind = src.get("kind", "news")
            age = age_deep if src.get("deep") else (age_local if kind == "local" else age_video if kind == "video" else age_news)
            got = build_items(src, rows, kind, age)
            return src, got, {"id": src["id"], "name": label, "ok": True, "n": len(got), "feed": used, "neu": newest(rows)}
        except Exception as e:  # noqa: BLE001
            alt = prev_st.get(src["id"]) or {}
            seit = alt.get("seit") if alt.get("ok") is False else None      # erster Ausfall aus dem letzten Lauf
            return src, [], {"id": src["id"], "name": label, "ok": False, "n": 0, "err": str(e)[:160],
                             "seit": seit or int(NOW.timestamp() * 1000)}

    gn = conf.get("google_news") or {}
    allowed = [d.lower() for d in gn.get("domains", [])]

    def job_gn(q, engine="Google"):
        url = google_news_url(q["q"], age_local // 24) if engine == "Google" else bing_news_url(q["q"])
        name = "%s: %s" % (engine, q["q"])
        try:
            data, _, _ = get(url, timeout=25)
            rows = parse_feed(data)
            got = build_items({"name": engine}, rows, "local", age_local, gn=q, allowed=allowed, by_domain=by_domain)
            return q, got, {"name": name, "ok": True, "n": len(got), "raw": len(rows)}
        except Exception as e:  # noqa: BLE001
            return q, [], {"name": name, "ok": False, "n": 0, "err": str(e)[:160]}

    leagues_conf = conf.get("leagues", [])

    prev_fb = {f.get("id"): f for f in prev.get("football", []) if isinstance(f, dict)}

    def job_league(lg):
        try:
            return lg, fetch_league(lg, (prev_fb.get(lg["id"]) or {}).get("md_results", 0)), None
        except Exception as e:  # noqa: BLE001
            return lg, None, str(e)[:160]

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=10) as ex:
        f_src = [ex.submit(job_source, s) for s in catalog if s.get("feeds")]
        f_gn = [ex.submit(job_gn, q) for q in gn.get("queries", [])]
        if gn.get("bing", True):
            f_gn += [ex.submit(job_gn, q, "Bing") for q in gn.get("queries", [])]
        f_lg = [ex.submit(job_league, lg) for lg in leagues_conf]
        f_wk = ex.submit(knowledge) if conf.get("wikipedia", True) else None

        for f in f_src + f_gn:
            src, got, st = f.result()
            if not st["ok"]:
                # Ausfall: letzte Meldungen dieser Quelle behalten
                old = [dict(i) for i in prev_items.values()
                       if i.get("feedname") == st["name"] and NOW.timestamp() * 1000 - i.get("ts", 0)
                       < (age_deep if i.get("depth") else age_local if i.get("kind") == "local" else age_video if i.get("kind") == "video" else age_news) * 3.6e6]
                st["kept"] = len(old)
                got = old
                log("FEHLER", st["name"], st.get("err"), "→ behalte", len(old))
            else:
                log("ok", st["name"], st["n"], "(roh %d)" % st.pop("raw") if "raw" in st else "")
            for g in got:
                g["feedname"] = st["name"]
            items += got
            status.append(st)

        football = []
        for f in f_lg:
            lg, res, err = f.result()
            if res is None:
                old = prev_fb.get(lg["id"])
                if old:
                    old["stale"] = True
                    football.append(old)
                else:
                    football.append({"id": lg["id"], "name": lg["name"], "short": lg.get("short", lg["name"]),
                                     "url": lg.get("hessenschau") or lg.get("link", ""), "link_label": "" if lg.get("hessenschau") else lg.get("link_label", ""), "results": [], "next": [],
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
    keep = {}
    for it in items:
        k1, k2 = norm_url(it["url"]), re.sub(r"\W+", " ", it["title"].lower()).strip()
        if it["kind"] == "video":  # Videos nie mit Meldungen gleicher Überschrift verschmelzen
            k2 = k1
        first = keep.get(k1) or keep.get(k2)
        if first:  # gleiche Meldung aus zweiter Quelle: fehlende Teile übernehmen
            for f in ("img", "summary"):
                if not first[f] and it[f]:
                    first[f] = it[f]
            if "news.google." in first["url"] and "news.google." not in it["url"]:
                first["url"], first["id"] = it["url"], it["id"]
            continue
        keep[k1] = keep[k2] = it
        uniq.append(it)
    items = uniq

    # Lokalsport: Liga anhand von Ligennamen oder Ortsnamen zuordnen
    words = team_words(football)
    kw = {lg["id"]: re.compile(r"\b(" + "|".join(re.escape(k) for k in lg.get("keywords", [])) + r")\b")
          for lg in leagues_conf if lg.get("keywords")}
    items = [i for i in items if not (i["kind"] == "local" and TABLE_PAGE_RE.search(i["url"]))]  # Tabellenseiten sind keine Berichte
    for it in items:
        if it["kind"] == "local":
            it["topic"], it["league"] = local_topic(it, kw, words)

    # Bilder und Teaser: aus dem letzten Lauf übernehmen oder von der Artikelseite holen
    todo = []
    for it in items:
        old = prev_items.get(it["id"])
        if old and "news.google." in it["url"] and old.get("gv") != 2:
            old = None  # Auflösung aus älterer Version, möglicherweise falsch zugeordnet
        if old:
            it["img"] = it["img"] or old.get("img", "")
            it["summary"] = it["summary"] or old.get("summary", "")
            it["tries"] = old.get("tries", 1 if old.get("enriched") else 0)
            if old.get("enriched") and (it["tries"] >= 2 or (it["img"] and it["summary"])):
                it["enriched"] = True
            if not it.get("dated", True) and old.get("ts"):
                it["ts"] = old["ts"]
            if "news.google." in it["url"] and old.get("url") and "news.google." not in old["url"]:
                it["gid"], it["gv"] = it["id"], 2
                it["url"] = old["url"]
                it["id"] = old["id"]
        if (not it["img"] or not it["summary"]) and not it.get("enriched"):
            todo.append(it)
    resolve_google_links([i for i in items if not i.get("enriched")])
    todo = [i for i in items if (not i["img"] or not i["summary"]) and not i.get("enriched")]
    todo.sort(key=lambda i: -i["ts"])
    todo = todo[:ENRICH_LIMIT]
    t1 = time.time()
    with ThreadPoolExecutor(max_workers=12) as ex:
        list(ex.map(enrich_one, todo))
    log("Nachgeladen: %d Seiten in %.1fs" % (len(todo), time.time() - t1))
    for d, (n, err) in sorted(ENRICH_ERR.items(), key=lambda x: -x[1][0])[:8]:
        log("  Nachladen fehlgeschlagen bei %s: %dx (%s)" % (d, n, err))
    for d, info in list(NOIMG_DEBUG.items())[:6]:
        log("  Kein Bild bei %s: %s" % (d, info))

    # Nach dem Nachladen kann sich die Adresse (Google News) geändert haben → nochmal entdoppeln
    seen, uniq = {}, []
    for it in items:
        first = seen.get(it["id"])
        if first:  # z. B. Google- und Bing-Treffer zum selben Artikel: Bild und Teaser zusammenführen
            for f in ("img", "summary"):
                if not first[f] and it[f]:
                    first[f] = it[f]
            continue
        seen[it["id"]] = it
        uniq.append(it)
    items = uniq
    log("Bing-Vorschaubilder:", sum(1 for i in items if "bing.com/th" in i["img"]))

    items = [i for i in items if not (i["kind"] == "local" and TABLE_PAGE_RE.search(i["url"]))]  # Google-Links sind jetzt aufgelöst
    for it in items:  # nach dem Nachladen gibt es Teaser: nochmal einordnen
        if it["kind"] == "local":
            it["topic"], it["league"] = local_topic(it, kw, words)

    news_items = [i for i in items if i["kind"] != "video"]
    cluster(news_items)  # Videos nicht bündeln: jedes bleibt seine eigene Geschichte
    for it in items:
        if it["kind"] == "video":
            it["cluster"] = it["id"]
    vids = [i for i in items if i["kind"] == "video"]
    log("Videos: %d (%d Shorts) aus %d Kanälen" % (len(vids), sum(1 for v in vids if v.get("short")), len({v["sid"] for v in vids})))
    items.sort(key=lambda i: -i["ts"])
    deep = [i for i in items if i["depth"]][:220]
    rest = [i for i in items if not i["depth"]][:1000]
    items = sorted(deep + rest, key=lambda i: -i["ts"])
    for it in items:
        for k in ("dated", "q_topic", "q_league", "q_precise"):
            it.pop(k, None)

    if not items:
        sys.exit("Keine einzige Meldung geladen – feed.json bleibt unverändert.")

    meldung = wacht(catalog, status)
    with open(os.path.join(ROOT, "wacht.md"), "w", encoding="utf-8") as fh:
        fh.write(meldung)
    for st in status:
        if st.get("still"):
            log("STILL", st["name"], st["still"])

    os.makedirs(OUT, exist_ok=True)
    out = {
        "v": 2, "updated": int(NOW.timestamp() * 1000),
        "items": items, "football": football, "knowledge": cards,
        "knowledge_day": NOW.astimezone(BERLIN).strftime("%Y-%m-%d"),
        "leagues": [{"id": lg["id"], "name": lg["name"], "short": lg.get("short", lg["name"])} for lg in leagues_conf],
        "categories": conf.get("categories", []),
        "sources": [{k: v for k, v in c.items() if k not in ("feeds", "site", "domains", "per_feed", "fixed_topic", "still_tage")}
                    for c in catalog],
        "status": status,
    }
    with open(os.path.join(OUT, "feed.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    diagnose(items, football, cards)
    ok = sum(1 for s in status if s["ok"])
    log("Fertig: %d Meldungen, %d/%d Quellen ok, %d Wissenskarten" % (len(items), ok, len(status), len(cards)))


if __name__ == "__main__":
    main()
