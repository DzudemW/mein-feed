# CLAUDE.md – Mein Feed

Persönlicher, lernender Nachrichtenfeed wie Google News: nur renommierte Quellen, Amateurfußball Bergstraße,
Wissenskarten von Wikipedia. Ziel des Nutzers: Doomscrolling in etwas verwandeln, das klüger macht.
Live: Web https://dzudemw.github.io/mein-feed/ · Android-APK https://github.com/DzudemW/mein-feed/releases/latest

## Aufbau

| Pfad | Zweck |
| --- | --- |
| `fetch.py` | Baut `docs/feed.json`: Feeds, Google-/Bing-News für Lokalsport, hessenschau-Tabellen, Wikipedia. Nur Python-Standardbibliothek. Einstieg `main()` (ca. Zeile 1120) |
| `sources.json` | Quellenkatalog: `categories`, `sources` (80, `on` = standardmäßig aktiv), `aliases`, `google_news`, `leagues`, `max_age_hours`, `wikipedia` |
| `docs/` | Die App (statisch, ohne Build-Schritt): `index.html`, `app.js` (Logik, Lernen, localStorage-Schlüssel `meinfeed-v2`), `app.css`, `sw.js`, `manifest.json` |
| `android-app/` | Capacitor-7-Hülle; lädt die Oberfläche live von GitHub Pages |
| `tools/` | `quellen_pruefen.py` + `kandidaten.json` (neue Quellen testen), `quellen_liste.py` (erzeugt `QUELLEN.md`), `ligen_suchen.py` (hessenschau-Ligaseiten schonend suchen), `test_fetch.py` (Abruf mit Testserver), `test_app.py` (App headless in Chrome), `test_farben.py` (Kontrast der Farbdesigns); `quellen_pruefen.py --youtube @handle` prüft YouTube-Kanäle (Workflow-Eingabe `youtube`) |
| `ANLEITUNG-AKTUALITAET.md` | Klick-Anleitung für Dominik: Wartezeit für den stündlichen Takt einstellen |
| `QUELLEN.md` | Quellenliste zum Abhaken, aus `sources.json` erzeugt – nicht von Hand pflegen |
| `.github/workflows/feed.yml` | Feed bauen und auf Pages veröffentlichen (Zeitplan 06–24 Uhr stündlich, bei Push, auf Abruf) |
| `.github/workflows/takt.yml` | Startet den Feed stündlich und sich selbst neu; wartet kostenlos über den Wait timer der Umgebung `takt` (muss Dominik einmal einstellen) |
| `.github/workflows/android.yml` | APK bauen, signieren, als Release veröffentlichen (bei Änderung in `android-app/`) |
| `.github/workflows/quellen-pruefen.yml` | Kandidaten testen (bei Änderung an Kandidaten, Prüf- oder Liga-Skript) |
| `.github/workflows/tests.yml` | Tests bei jedem Push (alle Branches, auch Dependabot) |
| `.github/workflows/lighthouse.yml` | Lighthouse-Messung der Seite (montags früh, auf Abruf), Ergebnis in der Lauf-Zusammenfassung |

## Befehle

```bash
python3 -m py_compile fetch.py tools/quellen_pruefen.py      # Syntax prüfen
python3 -m json.tool sources.json > /dev/null                # JSON prüfen
node --check docs/app.js && node --check docs/sw.js          # JS-Syntax prüfen
python3 tools/test_fetch.py                                  # Abruf-Tests mit lokalem Testserver (ohne Internet)
python3 tools/test_app.py                                    # App in Chrome headless, alle Ansichten
python3 tools/quellen_liste.py                               # QUELLEN.md nach Änderung an sources.json neu erzeugen
grep -n '^def ' fetch.py                                     # Funktionsübersicht statt ganze Datei lesen
gh workflow run feed.yml -R DzudemW/mein-feed                # Feed sofort neu bauen
gh run list -R DzudemW/mein-feed -L 5                        # letzte Läufe
gh run view <id> -R DzudemW/mein-feed --log | grep -E 'FEHLER|ok ' | tail -40   # Abruf-Status je Quelle
```

Der Feed-Abruf braucht Internet. In der Claude-Arbeitsumgebung ist das meist gesperrt: dann nicht lokal
`fetch.py` laufen lassen, sondern pushen bzw. `feed.yml` starten und das Protokoll lesen.

## Harte Regeln

1. **Repo ist öffentlich.** Keine persönlichen Daten, Tokens, Schlüssel oder Bewertungen einchecken. Alles
   Persönliche (Bewertungen, Quellenauswahl, Gelerntes) bleibt im Gerät (localStorage).
2. **Nur renommierte Quellen.** Neue Quelle erst in `tools/kandidaten.json` eintragen und mit „Quellen prüfen“
   testen, dann in `sources.json` aufnehmen.
3. **Keine Abhängigkeiten:** Python nur Standardbibliothek, App ohne Framework und ohne Build-Schritt.
4. **`main` muss immer laufen:** jeder Push auf `main` startet `feed.yml` (außer `tools/**`, `android-app/**`,
   `*.md`) und veröffentlicht sofort. Vor jedem Push die Prüfbefehle und Tests oben ausführen.
5. **Keine Commits aus dem Feed-Lauf.** `docs/feed.json`, `docs/capacitor.js`, `docs/fonts/` sind in `.gitignore`.
   Einzige Ausnahme: leerer Keep-alive-Commit alle 45 Tage (sonst pausiert GitHub den Zeitplan).
6. **`__BUILD__` nicht ersetzen** (in `index.html`, `app.js`, `sw.js`): setzt der Workflow (Prüfsumme der App-Dateien, auch als `build` in `app.json`).
   `checkShell()` in `app.js` vergleicht beides beim Start und beim Zurückkehren und lädt eine neue Oberfläche selbst nach.
7. **Android-Signierschlüssel** liegt nur im Actions-Cache `android-signing-v1`. Cache-Key nie ändern, Schlüssel nie
   neu erzeugen, Schritt „Signierschlüssel aktiv halten“ in `feed.yml` nicht entfernen: sonst lassen sich
   App-Updates nicht mehr installieren.
8. **Parallele Sessions möglich:** vor jedem Push `git pull --rebase`; kleine Commits, deutsche Commit-Texte.
9. **Kein Claude-Kontingent im Betrieb:** keine Claude-Zeitpläne für den Feed; alles läuft auf GitHub.
10. Sprache in App, Doku und Commits: Deutsch.

## Gut zu wissen

- GitHub führt den stündlichen Zeitplan oft nur 2–3× am Tag aus. Für Aktualität sorgt `takt.yml` (seit 23.12.), sobald in
  den Repo-Einstellungen der Wait timer der Umgebung `takt` auf 50 Minuten steht; ohne ihn bricht die Kette sofort ab.
- Videos: Kategorie `videos` in `sources.json` (YouTube-Feeds, `kind: video`, `max_age_hours.video`). `fetch.py` liefert je Video `vid`, `short`,
  Bild `i.ytimg.com/vi/<vid>/hqdefault.jpg`; nicht bündeln, nicht anreichern. Die App (`videoCard`, `videoSheet`) hält sie aus dem
  Nachrichtenstrom heraus und lädt den Player (youtube-nocookie) erst beim Antippen.
- App-Zustand (localStorage `meinfeed-v3`): `ui.accent`/`ui.bg` (Farbdesigns, Attribute `data-accent`/`data-bg`), `track` (verfolgte Geschichten, 14 Tage, höchstens 20).
- **Stille Quellen (seit 25.12.):** liefert eine Quelle wochenlang nichts Neues oder fällt länger als 3 Tage aus, legt `feed.yml` das Issue
  „Stille Quellen“ an und schließt es wieder (`still()`, `wacht()` in `fetch.py`; Schonfrist je Quelle mit `"still_tage"` in `sources.json`).
- Fällt eine Quelle aus, übernimmt `fetch.py` ihre letzten Meldungen aus dem veröffentlichten `feed.json` (`PREV_URL`).
- Fußball: hessenschau.de-Tabellen für Kreisoberliga Bergstraße und Gruppenliga Darmstadt (`leagues`);
  Kreisliga A nur über Berichte.
- Große Dateien gezielt lesen: `fetch.py` 59 KB, `docs/app.js` 78 KB, `sources.json` 27 KB.
