#!/usr/bin/env python3
"""Vergleicht Bündel-Regeln (gleiche Geschichte aus mehreren Redaktionen) am echten, veröffentlichten feed.json.
Zeigt Anzahl der Geschichten mit mehreren Quellen, größte Bündel und Beispiele, die nur die neue Regel zusammenlegt."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fetch  # noqa: E402

feed = json.loads(fetch.get(fetch.PREV_URL or "https://dzudemw.github.io/mein-feed/feed.json")[0])
items = [i for i in feed["items"] if i.get("kind") != "local"]
print("Meldungen:", len(items))


def run(rule):
    for i in items:
        i.pop("cluster", None)
    fetch.cluster(items, rule)
    groups = {}
    for i in items:
        groups.setdefault(i["cluster"], []).append(i)
    multi = [g for g in groups.values() if len({x["source"] for x in g}) > 1]
    return groups, multi


base_groups, base_multi = run("titel")
print("Regel titel: %d Geschichten mit mehreren Quellen, größte %s" % (len(base_multi), sorted((len(g) for g in base_multi), reverse=True)[:8]))
base = {i["id"]: i["cluster"] for i in items}
for rule in ("teaser",):
    groups, multi = run(rule)
    print("Regel %s: %d Geschichten mit mehreren Quellen, größte %s" % (rule, len(multi), sorted((len(g) for g in multi), reverse=True)[:8]))
    for g in sorted(multi, key=len, reverse=True)[:3]:
        print("  Größtes Bündel (%d):" % len(g))
        for x in g[:12]:
            print("     %-22s %s" % (x["source"][:22], x["title"][:90]))
    shown = 0
    for g in multi:
        old = {base[x["id"]] for x in g}
        if len(old) > 1 and shown < 25:
            shown += 1
            print("  NEU zusammen:")
            for x in g[:5]:
                print("     %-22s %s" % (x["source"][:22], x["title"][:90]))
