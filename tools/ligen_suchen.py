#!/usr/bin/env python3
"""Sucht auf hessenschau.de die Tabellenseite einer Liga (z. B. Kreisliga A Bergstraße).

Schonend: beachtet robots.txt, liest zuerst die Liga-Navigation einer bekannten Seite und
prüft danach höchstens wenige Seiten nacheinander mit Pause.
Aufruf: python3 tools/ligen_suchen.py "Kreisliga A" Bergstraße
"""
import os, re, sys, time, urllib.robotparser
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fetch  # noqa: E402

BASE = "https://www.hessenschau.de/sport/ergebnisse-tabellen/"
START = BASE + "fussball-124.html"
want = [w.lower() for w in (sys.argv[1:] or ["Kreisliga A", "Bergstraße"])]

rp = urllib.robotparser.RobotFileParser()
rp.parse(fetch.get("https://www.hessenschau.de/robots.txt")[0].decode("utf-8", "replace").splitlines())
print("robots.txt erlaubt Tabellenseiten:", rp.can_fetch("*", START))
if not rp.can_fetch("*", START):
    sys.exit(0)


def title(html):
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    return fetch.clean(m.group(1)) if m else ""


html = fetch.get(START)[0].decode("utf-8", "replace")
links = {}
for href, label in re.findall(r'href="([^"]*fussball-\d+\.html)"[^>]*>(.*?)</a>', html, re.S):
    links[re.search(r"fussball-\d+", href).group(0)] = fetch.clean(re.sub("<[^>]+>", " ", label))
print("Ligen in der Navigation:", len(links))
for k, v in sorted(links.items(), key=lambda kv: int(kv[0].split("-")[1])):
    print("  ", k, v)
hits = [k for k, v in links.items() if all(w in v.lower() for w in want)]
print("Treffer in der Navigation:", hits or "keine")
if hits:
    sys.exit(0)

# Keine Navigation: Nachbarseiten der Kreisoberliga prüfen (höchstens 80, 1 s Pause)
seen = set()
for n in list(range(125, 165)) + list(range(105, 124)) + list(range(165, 186)):
    url = BASE + "fussball-%d.html" % n
    try:
        t = title(fetch.get(url, limit=300_000)[0].decode("utf-8", "replace"))
    except Exception as e:  # noqa: BLE001
        t = "FEHLER " + str(e)[:60]
    print("  fussball-%d" % n, t)
    if all(w in t.lower() for w in want):
        print("GEFUNDEN:", url)
        break
    time.sleep(1)
