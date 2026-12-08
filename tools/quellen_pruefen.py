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


with ThreadPoolExecutor(max_workers=12) as ex:
    res = dict(ex.map(probe, cands))
print("%-20s %-4s %4s %4s %6s %4s %4s  %s" % ("Quelle", "ok", "n", "24h", "neu_h", "Bild", "Text", "Feed / Fehler"))
for c in cands:
    r = res[c["id"]]
    if r["ok"]:
        print("%-20s %-4s %4d %4d %6s %4d %4d  %s | %s" % (c["id"], "ja", r["n"], r["24h"], r["neu_h"], r["bild"], r["teaser"], r["feed"], r["titel"]))
    else:
        print("%-20s %-4s %s" % (c["id"], "NEIN", r["err"]))
json.dump(res, open(os.path.join(ROOT, "pruefung.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
