#!/usr/bin/env python3
"""Erzeugt QUELLEN.md aus sources.json: alle Quellen zum Abhaken, nach Kategorie."""
import json, os
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
c = json.load(open(os.path.join(ROOT, "sources.json"), encoding="utf-8"))
lines = ["# Quellen zum Abhaken", "",
         "Angehakt = in der App standardmäßig an. Du kannst jede Quelle in der App selbst an- und abschalten (Profil → Quellen).",
         "Änderungen am Standard: Häkchen hier setzen oder entfernen und mir sagen, oder `\"on\"` in `sources.json` ändern.",
         "Diese Datei wird aus `sources.json` erzeugt (`python3 tools/quellen_liste.py`).", ""]
for cat in c["categories"]:
    src = [s for s in c["sources"] if s["cat"] == cat["id"]]
    if not src:
        continue
    lines += ["## %s (%d von %d an)" % (cat["name"], sum(1 for s in src if s.get("on")), len(src)), ""]
    for s in src:
        name = s["name"] + (" · " + s["section"] if s.get("section") else "")
        extra = [s["type"], s["country"], "frei" if s["pay"] == "frei" else ("teils Abo" if s["pay"] == "teilweise" else "meist Abo")]
        if s.get("lang", "de") != "de":
            extra.append("Englisch")
        if s.get("kind") == "local":
            extra.append("über Google/Bing News")
        lines.append("- [%s] **%s** — %s (%s)" % ("x" if s.get("on") else " ", name, s["about"], ", ".join(extra)))
    lines.append("")
open(os.path.join(ROOT, "QUELLEN.md"), "w", encoding="utf-8").write("\n".join(lines))
print("QUELLEN.md:", len(c["sources"]), "Quellen")
