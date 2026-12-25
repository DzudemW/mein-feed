#!/usr/bin/env python3
"""Vergleicht Bündel-Regeln (gleiche Geschichte aus mehreren Redaktionen) am echten, veröffentlichten feed.json.
Zeigt je Einstellung die Zahl der Geschichten mit mehreren Quellen, die größten Bündel und die Bündel,
die eine Einstellung gegenüber der vorigen zusätzlich bildet (zum Prüfen auf Fehlgriffe)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fetch  # noqa: E402

feed = json.loads(fetch.get(fetch.PREV_URL or "https://dzudemw.github.io/mein-feed/feed.json")[0])
items = [i for i in feed["items"] if i.get("kind") != "local"]
print("Meldungen:", len(items))


def run(rule, jac=0.25, mn=6):
    fetch.TEASER_JAC, fetch.TEASER_MIN = (0.2, 5) if rule == "selten" else (jac, mn)
    fetch.SELTEN_COS = jac
    for i in items:
        i.pop("cluster", None)
    fetch.cluster(items, rule)
    groups = {}
    for i in items:
        groups.setdefault(i["cluster"], []).append(i)
    multi = [g for g in groups.values() if len({x["source"] for x in g}) > 1]
    return {i["id"]: i["cluster"] for i in items}, multi


prev = None
for rule, jac, mn in (("teaser", 0.2, 5), ("selten", 0.40, 0), ("selten", 0.32, 0), ("selten", 0.26, 0), ("selten", 0.21, 0)):
    assign, multi = run(rule, jac, mn)
    print("\n== %s %.2f/%d: %d Geschichten mit mehreren Quellen, größte %s" % (rule, jac, mn, len(multi), sorted((len(g) for g in multi), reverse=True)[:8]))
    if prev:
        shown = 0
        for g in sorted(multi, key=len, reverse=True):
            if len({prev[x["id"]] for x in g}) > 1 and shown < 25:
                shown += 1
                print("  NEU:")
                for x in g[:7]:
                    print("     %-22s %s" % (x["source"][:22], x["title"][:90]))
    prev = assign
