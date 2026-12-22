#!/usr/bin/env python3
"""Kontrasttest der Farbdesigns: liest docs/app.css und prüft WCAG-Kontrast (≥ 4,5 : 1) für jede Akzentfarbe
gegen alle passenden Hintergründe sowie --brand-ink gegen --brand. Aufruf: python3 tools/test_farben.py"""
import os
import re
import sys

CSS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "app.css"), encoding="utf-8").read()


def block(selector):
    m = re.search(re.escape(selector) + r"\{([^}]*)\}", CSS)
    if not m:
        raise SystemExit("Selektor fehlt: " + selector)
    return dict(re.findall(r"(--[\w-]+):([^;]+)", m.group(1)))


def lum(h):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + .05) / (lb + .05)


root, dark = block(":root"), block(":root[data-dark]")
light_bgs = [(root["--bg"], root["--surface"]), tuple(block(':root[data-bg="papier"]:not([data-dark])')[k] for k in ("--bg", "--surface"))]
dark_bgs = [(dark["--bg"], dark["--surface"]), tuple(block(':root[data-dark][data-bg="schwarz"]')[k] for k in ("--bg", "--surface"))]
accents = {"indigo": (root, dark)}
for k in ("ozean", "smaragd", "bordeaux", "bernstein", "graphit"):
    accents[k] = (block(':root[data-accent="%s"]' % k), block(':root[data-dark][data-accent="%s"]' % k))
fails = 0
for name, (lt, dk) in accents.items():
    for mode, vals, bgs, ink in (("hell", lt, light_bgs, root["--brand-ink"]), ("dunkel", dk, dark_bgs, dark["--brand-ink"])):
        brand = vals["--brand"]
        checks = [("Akzent auf " + b, ratio(brand, b)) for pair in bgs for b in pair] + [("Schrift auf Akzent", ratio(ink, brand))]
        checks.append(("Akzent auf weicher Fläche", ratio(brand, vals["--brand-soft"])))
        if mode == "dunkel":  # Knöpfe mit Verlauf; Nebentext auf allen Ebenen
            checks.append(("Schrift auf Verlaufsende", ratio(ink, vals["--brand-2"])))
            checks += [("Nebentext auf " + k, ratio(dark["--text-3"], dark[k])) for k in ("--bg", "--surface", "--surface-2")]
        for what, r in checks:
            if r < 4.5:
                fails += 1
                print("FEHL %s %s: %s %.2f" % (name, mode, what, r))
print("ok   Kontrast aller Akzentfarben ≥ 4,5" if not fails else "%d Kontraste zu niedrig" % fails)
sys.exit(1 if fails else 0)
