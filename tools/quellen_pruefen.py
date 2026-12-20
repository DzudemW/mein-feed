#!/usr/bin/env python3
"""Prüft Kandidaten-Quellen: Feed erreichbar? Wie viele Meldungen, wie frisch, mit Bild und Teaser?"""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fetch  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
cands = json.load(open(os.path.join(ROOT, "kandidaten.json"), encoding="utf-8"))


def probe(c):
    t0 = time.time()
    try:
        rows, used = fetch.fetch_source({"name": c["id"], "feeds": c.get("feeds", []), "site": c.get("site")})
    except Exception as e:  # noqa: BLE001
        return c["id"], {"ok": False, "err": str(e)[:90], "s": round(time.time() - t0, 1)}
    dates = [fetch.when(r["date"]) for r in rows]
    dates = [d for d in dates if d]
    newest = min(((fetch.NOW - d).total_seconds() / 3600 for d in dates), default=None)
    day = sum(1 for d in dates if (fetch.NOW - d).total_seconds() < 86400)
    return c["id"], {"ok": True, "feed": used, "n": len(rows), "24h": day,
                     "neu_h": round(newest, 1) if newest is not None else None,
                     "bild": sum(1 for r in rows if r.get("img")), "teaser": sum(1 for r in rows if fetch.clean(r.get("desc"))),
                     "titel": fetch.clean(rows[0]["title"], 70) if rows else "", "s": round(time.time() - t0, 1)}


def kette(url, n=8):
    """Zeigt die Umleitungskette einer Adresse (ohne automatisches Folgen)."""
    import urllib.request, urllib.error
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    op = urllib.request.build_opener(NoRedirect)
    out = []
    for _ in range(n):
        try:
            r = op.open(urllib.request.Request(url, headers={"User-Agent": fetch.UA_BROWSER}), timeout=15)
            out.append("%s → %s" % (url, r.status))
            break
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            out.append("%s → %s %s | Set-Cookie: %s" % (url, e.code, loc, (e.headers.get("Set-Cookie") or "")[:60]))
            if not loc:
                break
            url = urllib.parse.urljoin(url, loc)
        except Exception as e:  # noqa: BLE001
            out.append("%s → %s" % (url, e))
            break
    return out


import urllib.parse  # noqa: E402

if "--roh" in sys.argv:  # Rohdaten eines Feeds ansehen: erste Einträge als XML-Ausschnitt und so, wie fetch.py sie liest
    url = sys.argv[sys.argv.index("--roh") + 1]
    data, ctype, final = fetch.get(url)
    print("Adresse:", final, "|", ctype, "|", len(data), "Bytes")
    text = data.decode("utf-8", "replace")
    i = max(text.find("<item"), text.find("<entry"))
    print(text[i:i + 2500] if i >= 0 else text[:2500])
    for r in fetch.parse_feed(data)[:5]:
        print(json.dumps({k: (v[:120] if isinstance(v, str) else v) for k, v in r.items()}, ensure_ascii=False))
    sys.exit(0)

if "--youtube" in sys.argv:  # YouTube-Kanäle prüfen: Handle → Kanal-ID → Feed (Einträge, neuestes Datum, Anteil Shorts)
    import re, urllib.request
    handles = [h for a in sys.argv[sys.argv.index("--youtube") + 1:] for h in a.split() if h]
    for h in handles:
        h = "@" + h.lstrip("@")
        try:
            req = urllib.request.Request("https://www.youtube.com/%s" % h, headers={"User-Agent": fetch.UA_BROWSER, "Accept-Language": "de-DE,de;q=0.9", "Cookie": "CONSENT=YES+1; SOCS=CAI"})
            page = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace")
            ids = (re.findall(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', page) or re.findall(r'"externalId":"(UC[\w-]{22})"', page)
                   or re.findall(r'"channelId":"(UC[\w-]{22})"', page) or re.findall(r'channel_id=(UC[\w-]{22})', page))
            if not ids:
                print("%-18s NEIN keine Kanal-ID gefunden (%d Bytes)" % (h, len(page)))
                continue
            cid = max(set(ids), key=ids.count)
            name = (re.search(r'<title>([^<]*)</title>', page) or [0, ""])[1].replace(" - YouTube", "").strip()
            data, _, _ = fetch.get("https://www.youtube.com/feeds/videos.xml?channel_id=" + cid, timeout=25)
            rows = fetch.parse_feed(data)
            dates = [d for d in (fetch.when(r["date"]) for r in rows) if d]
            neu = min(((fetch.NOW - d).total_seconds() / 86400 for d in dates), default=None)
            shorts = sum(1 for r in rows if "/shorts/" in (r["link"] or ""))
            vid = sum(1 for r in rows if r.get("vid"))
            print("%-18s %s  %-28s Einträge %2d  neuestes vor %s Tagen  Shorts %d/%d  videoId %d  Bild %d  Text %d | %s" % (
                h, cid, name[:28], len(rows), "%.1f" % neu if neu is not None else "?", shorts, len(rows), vid,
                sum(1 for r in rows if r.get("img")), sum(1 for r in rows if fetch.clean(r.get("desc"))), fetch.clean(rows[0]["title"], 60) if rows else ""))
        except Exception as e:  # noqa: BLE001
            print("%-18s NEIN %s" % (h, str(e)[:120]))
    sys.exit(0)

with ThreadPoolExecutor(max_workers=12) as ex:
    res = dict(ex.map(probe, cands))
print("%-20s %-4s %4s %4s %6s %4s %4s  %s" % ("Quelle", "ok", "n", "24h", "neu_h", "Bild", "Text", "Feed / Fehler"))
for c in cands:
    r = res[c["id"]]
    if r["ok"]:
        print("%-20s %-4s %4d %4d %6s %4d %4d  %s | %s" % (c["id"], "ja", r["n"], r["24h"], r["neu_h"], r["bild"], r["teaser"], r["feed"], r["titel"]))
    else:
        print("%-20s %-4s %s" % (c["id"], "NEIN", r["err"]))
        for f in c.get("feeds", [])[:2]:
            for line in kette(f):
                print("      ", line)
json.dump(res, open(os.path.join(ROOT, "pruefung.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
